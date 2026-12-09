"""
Utilitário para descoberta, inspeção e compilação de cursos e aulas Slidev
disponíveis na pasta de cursos (variável ANITA_COURSES_DIR, por omissão ~/cursos).
Estrutura esperada: <pasta de cursos>/<UC>/<ano>/slidev/*.md
Otimizado para operações FUSE / rclone em rede.
"""

from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

from anita.parser import parse_speaker_notes
from anita.pipeline import build_lecture_pipeline

logger = logging.getLogger("anita.courses")

DEFAULT_COURSES_DIR = Path(os.environ.get("ANITA_COURSES_DIR", Path.home() / "cursos")).expanduser()


@dataclass
class SlidevLessonInfo:
    uc: str
    year: str
    filename: str
    filepath: Path
    total_slides: int
    slides_with_guiao: int
    total_words: int
    estimated_duration_min: float


def scan_slidev_courses(
    base_dir: Optional[Path | str] = None,
    target_uc: Optional[str] = None,
) -> List[SlidevLessonInfo]:
    """
    Percorre as pastas de cursos à procura de ficheiros .md em diretórios 'slidev'.
    Otimizado para evitar chamadas lentas à API de mounts rclone.
    """
    root = Path(base_dir) if base_dir else DEFAULT_COURSES_DIR
    if not root.exists():
        logger.warning(f"Diretório de cursos não encontrado: {root}")
        return []

    ucs_to_check = (
        [target_uc]
        if target_uc
        else sorted(d.name for d in root.iterdir() if d.is_dir() and not d.name.startswith("."))
    )
    lessons: List[SlidevLessonInfo] = []

    for uc_name in ucs_to_check:
        uc_path = root / uc_name
        if not uc_path.exists():
            continue

        # Procura pastas 'slidev' até 2 níveis (ex: MINHA_UC/2026_2027/slidev)
        slidev_dirs = list(uc_path.glob("*/slidev")) + list(uc_path.glob("slidev"))
        for s_dir in slidev_dirs:
            # Obtém o ano relativo
            try:
                rel = s_dir.relative_to(uc_path)
                year = rel.parts[0] if len(rel.parts) > 1 else "Geral"
            except Exception:
                year = "Geral"

            for md_file in sorted(s_dir.glob("*.md")):
                # Ignora ficheiros de suporte como CLAUDE.md ou README.md
                if md_file.name.startswith((".", "_")) or md_file.name.upper().startswith(("CLAUDE", "README", "TEMPLATE")):
                    continue

                try:
                    slides = parse_speaker_notes(md_file)
                    total_slides = len(slides)
                    with_guiao = sum(1 for s in slides if s.speech_text and len(s.speech_text) > 10)
                    total_words = sum(len(s.speech_text.split()) for s in slides if s.speech_text)
                    est_minutes = round(total_words / 130.0, 1)

                    lessons.append(
                        SlidevLessonInfo(
                            uc=uc_name,
                            year=year,
                            filename=md_file.name,
                            filepath=md_file,
                            total_slides=total_slides,
                            slides_with_guiao=with_guiao,
                            total_words=total_words,
                            estimated_duration_min=est_minutes,
                        )
                    )
                except Exception as e:
                    logger.debug(f"Erro ao analisar {md_file}: {e}")

    return lessons


def find_course_lesson(
    uc: str,
    semana: int | str,
    base_dir: Optional[Path | str] = None,
) -> Optional[Path]:
    """
    Encontra o caminho do ficheiro .md de uma semana específica de uma UC.
    Exemplo: find_course_lesson('MINHA_UC', 1) -> .../semana_01_minha_uc.md
    """
    root = Path(base_dir) if base_dir else DEFAULT_COURSES_DIR
    uc_path = root / uc
    if not uc_path.exists():
        # Tenta pesquisa case-insensitive nas pastas de primeiro nível
        for p in root.iterdir():
            if p.is_dir() and p.name.lower() == uc.lower():
                uc_path = p
                break

    if not uc_path.exists():
        return None

    sem_num = int(semana) if str(semana).isdigit() else 1
    pattern = f"semana_{sem_num:02d}*.md"

    # Procura na pasta slidev da UC
    for s_dir in list(uc_path.glob("*/slidev")) + [uc_path / "slidev"]:
        if s_dir.exists():
            matches = list(s_dir.glob(pattern))
            if matches:
                # Prioriza teórica se houver tp
                teorica = [m for m in matches if "_tp_" not in m.name]
                return teorica[0] if teorica else matches[0]

    return None
