"""
Módulo de análise e extração de slides e notas de orador para Slidev.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional


@dataclass
class SlideNotes:
    """Representa a informação extraída de um slide do Slidev."""
    index: int  # 1-indexed (slide 1, 2, ...)
    title: str
    speech_text: str
    raw_notes: str
    has_avatar: bool = True
    avatar_pos: str = "right"  # "right" ou "left"
    voice: Optional[str] = None  # Nome da voz TTS (ex: pt-PT-DuarteNeural)
    custom_duration: Optional[float] = None  # Segundos manuais se aplicável
    clip: Optional[str] = None  # Vídeo animado que substitui a imagem do slide (diretiva [clip:...])


_CLIP_RE = re.compile(r"\[clip:\s*([^\]\s]+)\s*\]", re.IGNORECASE)


def _extract_clip_directive(raw_notes: str) -> Optional[str]:
    """
    Extrai o caminho do clip animado da diretiva ``[clip:caminho/para/video.mp4]``.
    O caminho é relativo ao ficheiro Markdown do Slidev (resolvido no pipeline).
    """
    m = _CLIP_RE.search(raw_notes or "")
    return m.group(1) if m else None


def _split_into_slides(markdown_text: str) -> List[str]:
    """
    Divide o markdown do Slidev em slides individuais, ignorando
    separadores '---' que estejam dentro de blocos de código (```...```).
    Lida adequadamente com o frontmatter inicial e frontmatters por slide.
    """
    lines = markdown_text.splitlines()
    slides_raw: List[List[str]] = []
    current_slide_lines: List[str] = []
    in_code_block = False
    fence_char = ""

    i = 0
    total_lines = len(lines)

    # Tratar frontmatter global inicial, se existir
    if total_lines > 0 and lines[0].strip() == "---":
        # Consome linhas até ao próximo '---'
        header_lines = [lines[0]]
        i = 1
        while i < total_lines and lines[i].strip() != "---":
            header_lines.append(lines[i])
            i += 1
        if i < total_lines and lines[i].strip() == "---":
            header_lines.append(lines[i])
            i += 1
        # O cabeçalho global pertence ao Slide 1
        current_slide_lines.extend(header_lines)

    while i < total_lines:
        line = lines[i]
        stripped = line.strip()

        # Deteção de abertura/fecho de blocos de código
        if stripped.startswith("```") or stripped.startswith("~~~"):
            tag = stripped[:3]
            if not in_code_block:
                in_code_block = True
                fence_char = tag
            elif fence_char == tag:
                in_code_block = False
                fence_char = ""
            current_slide_lines.append(line)
            i += 1
            continue

        if not in_code_block and stripped == "---":
            # Verificamos se este '---' é o início de um frontmatter por slide:
            # Exemplo:
            # ---
            # layout: two-cols
            # ---
            # Se for o caso, '---' marca o início de um novo slide!
            if current_slide_lines:
                slides_raw.append(current_slide_lines)
                current_slide_lines = []

            # Se a linha seguinte e imediatas formarem um frontmatter YAML do novo slide
            # (ex.: `layout: section` fechado por `---`), consumimo-las sem engolir corpo normal.
            current_slide_lines.append(line)
            i += 1
            yaml_key_re = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]*\s*:")
            has_closing = False
            has_yaml_key = False
            lookahead = i
            while lookahead < total_lines:
                raw_l = lines[lookahead]
                l_strip = raw_l.strip()
                if l_strip == "---":
                    has_closing = has_yaml_key
                    break
                if not l_strip:
                    if lookahead == i:
                        break
                    lookahead += 1
                    continue
                if l_strip.startswith("#") and not yaml_key_re.match(l_strip):
                    if not re.match(r"^#\s+", l_strip):
                        lookahead += 1
                        continue
                    break
                if yaml_key_re.match(l_strip):
                    has_yaml_key = True
                    lookahead += 1
                    continue
                if raw_l.startswith((" ", "\t")) and has_yaml_key:
                    lookahead += 1
                    continue
                break

            if has_closing:
                # É um frontmatter de slide (layout, class, etc.)
                while i <= lookahead:
                    current_slide_lines.append(lines[i])
                    i += 1
            continue

        current_slide_lines.append(line)
        i += 1

    if current_slide_lines:
        slides_raw.append(current_slide_lines)

    # Filtrar blocos vazios residuais
    slides_text: List[str] = []
    for s in slides_raw:
        content = "\n".join(s).strip()
        if content:
            slides_text.append(content)

    return slides_text


def _extract_slide_title(slide_content: str, default_title: str) -> str:
    """Extrai o título do slide a partir de cabeçalhos markdown (# Título ou ## Subtítulo)."""
    for line in slide_content.splitlines():
        line_clean = line.strip()
        # Ignora linhas dentro de frontmatter ou tags HTML
        if line_clean.startswith("# ") and not line_clean.startswith("###"):
            return line_clean.lstrip("#").strip()
        if line_clean.startswith("## "):
            return line_clean.lstrip("#").strip()
    return default_title


def _extract_speaker_notes(slide_content: str) -> tuple[str, str, bool, str, Optional[str]]:
    """
    Extrai o comentário HTML de orador do slide (geralmente o último comentário <!-- ... -->).
    Processa e limpa prefixos 'GUIÃO (X-Y min):' e diretivas especiais:
      - [sem-avatar]
      - [avatar-esq] ou [pos:left]
      - [avatar-dir] ou [pos:right]
      - [voz:raquel] ou [voz:duarte] ou [voz:qualquer-voz]
      - [clip:caminho/video.mp4] (removida do texto falado; ver _extract_clip_directive)

    Retorna:
      (speech_text, raw_notes, has_avatar, avatar_pos, voice_override)
    """
    # Encontra todos os blocos de comentários HTML <!-- ... -->
    comment_pattern = re.compile(r"<!--(.*?)-->", re.DOTALL)
    matches = comment_pattern.findall(slide_content)

    raw_notes = ""
    if matches:
        # Procurar prioritariamente um comentário que contenha GUIÃO ou guião
        guiao_comments = [m for m in matches if re.search(r"\bgui[ãa]o\b", m, re.IGNORECASE)]
        if guiao_comments:
            raw_notes = guiao_comments[-1].strip()
        else:
            # Caso contrário, usa o último comentário HTML do slide
            raw_notes = matches[-1].strip()

    has_avatar = True
    avatar_pos = "right"
    voice_override = None

    text = raw_notes

    # 1. Deteção de [sem-avatar]
    if re.search(r"\[sem[-_]avatar\]", text, re.IGNORECASE):
        has_avatar = False
        text = re.sub(r"\[sem[-_]avatar\]", "", text, flags=re.IGNORECASE)

    # 2. Deteção de posição de avatar
    if re.search(r"\[(?:avatar[-_]esq|pos:left)\]", text, re.IGNORECASE):
        avatar_pos = "left"
        text = re.sub(r"\[(?:avatar[-_]esq|pos:left)\]", "", text, flags=re.IGNORECASE)
    elif re.search(r"\[(?:avatar[-_]dir|pos:right)\]", text, re.IGNORECASE):
        avatar_pos = "right"
        text = re.sub(r"\[(?:avatar[-_]dir|pos:right)\]", "", text, flags=re.IGNORECASE)

    # 3. Deteção de voz
    voz_match = re.search(r"\[voz:([a-zA-Z0-9_-]+)\]", text, re.IGNORECASE)
    if voz_match:
        voz_val = voz_match.group(1).lower()
        if voz_val == "raquel":
            voice_override = "pt-PT-RaquelNeural"
        elif voz_val == "duarte":
            voice_override = "pt-PT-DuarteNeural"
        else:
            voice_override = voz_match.group(1)
        text = re.sub(r"\[voz:[a-zA-Z0-9_-]+\]", "", text, flags=re.IGNORECASE)

    # 3b. Remoção da diretiva [clip:...] (tratada em parse_speaker_notes; nunca é falada)
    text = _CLIP_RE.sub("", text)

    # 4. Limpeza de prefixos como:
    # "GUIÃO (0–3 min): "
    # "GUIÃO (10-15 min): "
    # "Guião: "
    # "Notas do Orador:" ou "Notas de Orador:"
    text = re.sub(
        r"^\s*(?:gui[ãa]o\s*(?:\([^)]*\))?|notas?\s+d[oe]\s+orador)\s*:\s*",
        "",
        text,
        flags=re.IGNORECASE,
    )

    # 5. Converter linhas com tópicos ('- ' ou '* ') em frases articuladas
    lines = [re.sub(r"^\s*[-*]\s+", "", l).strip() for l in text.splitlines() if l.strip()]
    speech_text = " ".join(lines).strip()
    speech_text = " ".join(speech_text.split())

    return speech_text, raw_notes, has_avatar, avatar_pos, voice_override


def parse_speaker_notes(
    markdown_path_or_content: str | Path,
    default_voice: str = "pt-PT-DuarteNeural",
) -> List[SlideNotes]:
    """
    Lê o ficheiro Markdown do Slidev e devolve a lista de SlideNotes
    com os textos de fala limpos e as configurações de cada slide.
    """
    if isinstance(markdown_path_or_content, Path) or (
        isinstance(markdown_path_or_content, str) and "\n" not in markdown_path_or_content and Path(markdown_path_or_content).exists()
    ):
        path = Path(markdown_path_or_content)
        content = path.read_text(encoding="utf-8")
    else:
        content = str(markdown_path_or_content)

    slides_content = _split_into_slides(content)
    slides: List[SlideNotes] = []

    for idx, slide_raw in enumerate(slides_content, start=1):
        title = _extract_slide_title(slide_raw, f"Slide {idx}")
        speech_text, raw_notes, has_avatar, avatar_pos, voice_override = _extract_speaker_notes(slide_raw)

        slide_voice = voice_override if voice_override else default_voice

        slides.append(
            SlideNotes(
                index=idx,
                title=title,
                speech_text=speech_text,
                raw_notes=raw_notes,
                has_avatar=has_avatar,
                avatar_pos=avatar_pos,
                voice=slide_voice,
                clip=_extract_clip_directive(raw_notes),
            )
        )

    return slides
