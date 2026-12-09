"""
Módulo de legendas para Anita: geração com Whisper local ou conversão de tempos TTS.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
from pathlib import Path
from typing import Optional

logger = logging.getLogger("anita.subtitles")

# Executável do Whisper: variável ANITA_WHISPER_BIN ou, na falta dela, `whisper` no PATH.
DEFAULT_WHISPER_PATH = Path(os.environ.get("ANITA_WHISPER_BIN", "whisper"))


def run_whisper_subtitles(
    media_path: str | Path,
    output_dir: Optional[str | Path] = None,
    language: str = "pt",
    model: str = "base",
    whisper_bin: Optional[str | Path] = None,
    output_format: str = "srt",
) -> Path:
    """
    Executa a transcrição com o Whisper local para produzir legendas sincronizadas.
    """
    media_file = Path(media_path).resolve()
    if not media_file.exists():
        raise FileNotFoundError(f"Ficheiro de média não encontrado: {media_file}")

    out_d = Path(output_dir).resolve() if output_dir else media_file.parent
    out_d.mkdir(parents=True, exist_ok=True)

    w_bin = Path(whisper_bin) if whisper_bin else DEFAULT_WHISPER_PATH
    if not w_bin.exists():
        sys_whisper = shutil.which("whisper")
        if sys_whisper:
            w_bin = Path(sys_whisper)
        else:
            raise FileNotFoundError(
                f"Executável do Whisper não encontrado em {w_bin} nem no PATH do sistema."
            )

    cmd = [
        str(w_bin),
        str(media_file),
        "--model", model,
        "--language", language,
        "--output_dir", str(out_d),
        "--output_format", output_format,
    ]

    logger.info(f"A executar Whisper ({model}) para {media_file.name}...")
    subprocess.run(cmd, check=True)

    expected_output = out_d / f"{media_file.stem}.{output_format}"
    if not expected_output.exists():
        # Whisper pode por vezes nomear com maiúsculas ou extensões alternativas
        for f in out_d.glob(f"{media_file.stem}*.{output_format}"):
            return f
    return expected_output


def format_srt_block(index: int, start_s: float, end_s: float, text: str) -> str:
    """Formata um bloco individual de legenda SRT."""
    from anita.composer import format_srt_time
    return f"{index}\n{format_srt_time(start_s)} --> {format_srt_time(end_s)}\n{text.strip()}\n"
