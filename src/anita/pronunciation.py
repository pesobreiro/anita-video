"""
Módulo de normalização fonética PT-PT para síntese de voz (TTS).

REGRA DE OURO:
  A normalização fonética definida neste módulo aplica-se EXCLUSIVAMENTE ao
  texto enviado ao motor TTS (``anita.tts.generate_tts``). As legendas ``.srt``,
  os relatórios e os guiões originais mantêm 100% intacta a grafia técnica
  original em inglês.
"""

from __future__ import annotations

import functools
import json
import re
from pathlib import Path
from typing import Any, Mapping

import yaml

DEFAULT_DICT_PATH = Path(__file__).resolve().with_name("pronunciation_pt.yaml")

_EXT_PHONETIC: dict[str, str] = {
    "puml": "pê u éme éle",
    "md": "éme dê",
    "py": "pái",
    "pdf": "pê dê éfe",
    "txt": "tê xis tê",
    "csv": "cê ésse vê",
    "json": "djeissone",
    "yaml": "iámel",
    "yml": "iámel",
    "srt": "ésse érre tê",
    "mp4": "éme pê quatro",
    "mp3": "éme pê três",
    "png": "pê éne gê",
    "jpg": "jota pê gê",
    "ipynb": "nôutebuque",
}


def _load_yaml_or_json(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        data = json.loads(text)
    else:
        data = yaml.safe_load(text) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Dicionário de pronúncia inválido em {path}: esperado mapeamento YAML/JSON.")
    return data


@functools.lru_cache(maxsize=8)
def load_pronunciation_dict(dict_path: str | Path | None = None) -> dict[str, dict[str, str]]:
    """Carrega e normaliza as secções do dicionário fonético PT-PT."""
    path = Path(dict_path).expanduser().resolve() if dict_path else DEFAULT_DICT_PATH
    raw = _load_yaml_or_json(path)
    return {
        "code_and_symbols": {str(k): str(v) for k, v in (raw.get("code_and_symbols") or {}).items()},
        "multiword_phrases": {str(k): str(v) for k, v in (raw.get("multiword_phrases") or {}).items()},
        "acronyms_case_sensitive": {str(k): str(v) for k, v in (raw.get("acronyms_case_sensitive") or {}).items()},
        "single_words_case_insensitive": {
            str(k): str(v) for k, v in (raw.get("single_words_case_insensitive") or {}).items()
        },
    }


def _merge_custom_map(
    base: dict[str, dict[str, str]],
    custom_map: Mapping[str, Any] | None,
) -> dict[str, dict[str, str]]:
    """Funde um dicionário personalizado (estruturado ou plano) garantindo precedência sobre a base."""
    merged = {sec: dict(entries) for sec, entries in base.items()}
    if not custom_map:
        return merged

    def _remove_overridden(key: str, target_sec: str) -> None:
        key_l = key.lower()
        for sec, entries in merged.items():
            if sec == target_sec:
                continue
            for existing_k in list(entries.keys()):
                if existing_k == key or (sec in ("multiword_phrases", "single_words_case_insensitive") and existing_k.lower() == key_l):
                    del entries[existing_k]

    structured_keys = set(merged.keys())
    if any(k in structured_keys for k in custom_map):
        for sec in structured_keys:
            sec_val = custom_map.get(sec)
            if isinstance(sec_val, Mapping):
                for k, v in sec_val.items():
                    ks = str(k)
                    _remove_overridden(ks, sec)
                    merged[sec][ks] = str(v)
        return merged

    # Dicionário plano {termo: fonetica}
    for raw_k, raw_v in custom_map.items():
        k = str(raw_k).strip()
        v = str(raw_v)
        if not k:
            continue
        if any(ch in k for ch in (" ", "-", "/", "+", "<", ">", "«", "»", ".")):
            target = "multiword_phrases"
        elif k.isupper() and len(k) >= 2:
            target = "acronyms_case_sensitive"
        else:
            target = "single_words_case_insensitive"
        _remove_overridden(k, target)
        merged[target][k] = v
    return merged


def _should_apply_pt_pt(voice: str | None, lang: str | None = None) -> bool:
    if lang and lang.strip().lower().startswith("pt-pt"):
        return True
    if voice and voice.strip().lower().startswith("pt-pt"):
        return True
    return False


def _clean_technical_token(raw_token: str) -> str:
    """Limpa caminhos, extensões, parênteses de chamadas e underscores para leitura fluida."""
    token = raw_token.strip()
    if not token:
        return ""

    # Remove parênteses de chamadas de método/função no fim (ex.: json.loads() -> json.loads)
    token = re.sub(r"\(\)\s*$", "", token)
    # Remove barras finais de diretórios
    token = token.rstrip("/")

    # Substitui extensões conhecidas por " ponto <fonetica>"
    def _ext_repl(m: re.Match[str]) -> str:
        ext = m.group(1).lower()
        phon = _EXT_PHONETIC.get(ext, ext)
        return f" ponto {phon}"

    token = re.sub(
        r"\.(" + "|".join(re.escape(k) for k in _EXT_PHONETIC) + r")\b",
        _ext_repl,
        token,
        flags=re.IGNORECASE,
    )

    # Pontos entre número de pasta e nome (ex.: 04.diagramaClasses -> 04 diagramaClasses)
    token = re.sub(r"\b(\d+)\.([A-Za-zÀ-ÿ])", r"\1 \2", token)
    # Pontos de acesso entre objetos/módulos (ex.: doc.ents, json.loads -> doc ents, json loads)
    token = re.sub(r"([A-Za-zÀ-ÿ0-9_])\.([A-Za-zÀ-ÿ])", r"\1 \2", token)
    # Barras de caminhos/repositórios (ex.: diagrams/classes -> diagrams classes)
    token = token.replace("\\", " ").replace("/", " ")
    # Underscores em identificadores (ex.: guardrail_entrada -> guardrail entrada)
    token = re.sub(r"_+", " ", token)
    # Chavetas em templates (ex.: {Item_Pedido} -> Item Pedido)
    token = token.replace("{", "").replace("}", "")
    return re.sub(r"\s{2,}", " ", token).strip()


def _clean_markdown_and_paths(text: str, protected_lower: set[str]) -> str:
    """Remove backticks, limpa caminhos/identificadores técnicos e separa CamelCase desconhecido."""
    # 1. Conteúdo dentro de crases (`...`) — só limpa se não contiver placeholders
    def _backtick_repl(m: re.Match[str]) -> str:
        inner = m.group(1)
        if "\x00__PH_" in inner:
            return inner
        return _clean_technical_token(inner)

    text = re.sub(r"`([^`]+)`", _backtick_repl, text)

    # 2. Caminhos de ficheiros fora de crases (ex.: diagrams/classes.puml, docs/relatorio.md)
    def _path_repl(m: re.Match[str]) -> str:
        val = m.group(0)
        if "\x00__PH_" in val:
            return val
        return _clean_technical_token(val)

    text = re.sub(
        r"(?<![A-Za-z0-9:/\x00])"
        r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)+/?",
        lambda m: _path_repl(m)
        if (
            re.search(r"[A-Za-z]", m.group(0))
            and not re.fullmatch(r"\d+(?:/\d+)+", m.group(0))
            and not re.fullmatch(r"[A-Z](?:/[A-Z])+", m.group(0))
        )
        else m.group(0),
        text,
    )

    # 3. Ficheiros soltos com extensão conhecida fora de crases (ex.: relatorio.md, casos_uso.puml)
    ext_union = "|".join(re.escape(k) for k in _EXT_PHONETIC)
    text = re.sub(
        rf"\b([A-Za-z0-9_.-]+)\.({ext_union})\b",
        lambda m: _clean_technical_token(m.group(0)) if "\x00__PH_" not in m.group(0) else m.group(0),
        text,
        flags=re.IGNORECASE,
    )

    # 4. Identificadores snake_case fora de crases (ex.: guardrail_entrada -> guardrail entrada)
    text = re.sub(
        r"\b([A-Za-zÀ-ÿ0-9]+(?:_[A-Za-zÀ-ÿ0-9]+)+)\b",
        lambda m: m.group(1).replace("_", " ") if "\x00__PH_" not in m.group(1) else m.group(1),
        text,
    )

    # 5. Remove marcadores simples de ênfase Markdown (**texto**) preservando o conteúdo
    text = re.sub(r"\*\*([^*]+)\*\*", r"\1", text)

    # 6. Separa CamelCase apenas quando não é um termo conhecido do dicionário
    def _split_camel(m: re.Match[str]) -> str:
        word = m.group(0)
        if word.lower() in protected_lower:
            return word
        parts = re.sub(r"([a-zà-ÿ])([A-ZÀ-Ý])", r"\1 \2", word)
        parts = re.sub(r"([A-ZÀ-Ý]+)([A-ZÀ-Ý][a-zà-ÿ])", r"\1 \2", parts)
        return parts

    text = re.sub(r"\b[A-Za-zÀ-ÿ]{3,}\b", _split_camel, text)
    return text


def normalize_for_tts(
    text: str,
    voice: str = "pt-PT-RaquelNeural",
    custom_map: dict[str, Any] | None = None,
    *,
    custom_dict_path: str | Path | None = None,
    lang: str | None = None,
) -> str:
    """
    Converte termos técnicos em inglês, expressões compostas e siglas para
    ortografia fonética PT-PT natural antes do envio ao motor Edge-TTS.

    Aplica-se apenas quando ``voice`` começa por ``pt-PT`` (case-insensitive)
    ou ``lang="pt-PT"``. Para outras vozes/idiomas devolve ``text`` inalterado.
    """
    if not text or not _should_apply_pt_pt(voice=voice, lang=lang):
        return text

    base_dict = load_pronunciation_dict()
    if custom_dict_path:
        extra_raw = _load_yaml_or_json(Path(custom_dict_path).expanduser().resolve())
        base_dict = _merge_custom_map(base_dict, extra_raw)
    merged = _merge_custom_map(base_dict, custom_map)

    placeholders: list[str] = []

    def _hold(replacement: str) -> str:
        idx = len(placeholders)
        placeholders.append(replacement)
        return f"\x00__PH_{idx}__\x00"

    out = text

    # Passo 1a: Símbolos de código/UML e expressões exatas especiais (ex.: <<include>>, pt_core_news_sm)
    code_entries = sorted(merged["code_and_symbols"].items(), key=lambda kv: len(kv[0]), reverse=True)
    if code_entries:
        code_re = re.compile("|".join(re.escape(k) for k, _ in code_entries))
        code_lookup = dict(code_entries)
        out = code_re.sub(lambda m: _hold(code_lookup[m.group(0)]), out)

    # Passo 1b: Limpeza de Markdown, caminhos, snake_case e CamelCase desconhecido
    protected_lower = {
        k.lower()
        for sec in ("multiword_phrases", "acronyms_case_sensitive", "single_words_case_insensitive")
        for k in merged[sec]
    }
    out = _clean_markdown_and_paths(out, protected_lower=protected_lower)

    # Passo 2: Expressões multi-palavra e compostos (longest-match first, case-insensitive)
    mw_entries = sorted(merged["multiword_phrases"].items(), key=lambda kv: len(kv[0]), reverse=True)
    if mw_entries:
        mw_lookup = {k.lower(): v for k, v in mw_entries}
        mw_pattern = r"(?<![A-Za-zÀ-ÿ0-9_])(?:" + "|".join(re.escape(k) for k, _ in mw_entries) + r")(?![A-Za-zÀ-ÿ0-9_])"
        mw_re = re.compile(mw_pattern, re.IGNORECASE)
        out = mw_re.sub(lambda m: _hold(mw_lookup[m.group(0).lower()]), out)

    # Passo 3: Siglas estritamente case-sensitive com fronteiras de palavra
    acr_entries = sorted(merged["acronyms_case_sensitive"].items(), key=lambda kv: len(kv[0]), reverse=True)
    if acr_entries:
        acr_lookup = dict(acr_entries)
        acr_pattern = r"(?<![A-Za-zÀ-ÿ0-9_])(?:" + "|".join(re.escape(k) for k, _ in acr_entries) + r")(?![A-Za-zÀ-ÿ0-9_])"
        acr_re = re.compile(acr_pattern)
        out = acr_re.sub(lambda m: _hold(acr_lookup[m.group(0)]), out)

    # Passo 4: Termos técnicos simples em inglês (longest-match first, case-insensitive)
    sw_entries = sorted(merged["single_words_case_insensitive"].items(), key=lambda kv: len(kv[0]), reverse=True)
    if sw_entries:
        sw_lookup = {k.lower(): v for k, v in sw_entries}
        sw_pattern = r"(?<![A-Za-zÀ-ÿ0-9_])(?:" + "|".join(re.escape(k) for k, _ in sw_entries) + r")(?![A-Za-zÀ-ÿ0-9_])"
        sw_re = re.compile(sw_pattern, re.IGNORECASE)
        out = sw_re.sub(lambda m: _hold(sw_lookup[m.group(0).lower()]), out)

    # Restaura placeholders pela ordem (não há aninhamento pois cada match substitui por um único placeholder)
    if placeholders:
        out = re.sub(r"\x00__PH_(\d+)__\x00", lambda m: placeholders[int(m.group(1))], out)

    # Limpa espaços redundantes preservando quebras de linha se existirem
    out = re.sub(r"[ \t]{2,}", " ", out).strip()
    return out
