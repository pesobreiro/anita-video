#!/usr/bin/env python3
"""
Anita - Entry point direto para compilar Slidev em vídeo com voz PT-PT e avatar PiP.

Uso típico:
    uv run --with edge-tts build_lecture.py --md slides.md --photo professor.png [--fast-static | --lipsync]
"""

import sys
from pathlib import Path

# Garante que o pacote em src/ é acessível diretamente
root_dir = Path(__file__).resolve().parent
src_dir = root_dir / "src"
if str(src_dir) not in sys.path:
    sys.path.insert(0, str(src_dir))

from anita.pipeline import main_cli

if __name__ == "__main__":
    main_cli()
