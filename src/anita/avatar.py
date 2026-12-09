"""
Módulo de processamento de avatar: fast-static com máscara circular e aro branco,
e suporte a lip-sync neural realista (SadTalker na GPU NVIDIA RTX 5060).
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional, Tuple

from PIL import Image, ImageDraw

logger = logging.getLogger("anita.avatar")

# Diretório do SadTalker: variável SADTALKER_ROOT ou ~/ai_tools/SadTalker.
DEFAULT_SADTALKER_DIR = Path(os.environ.get("SADTALKER_ROOT", Path.home() / "ai_tools" / "SadTalker")).expanduser()
# Python do ambiente com PyTorch + SadTalker: variável ANITA_LIPSYNC_PYTHON ou o interpretador atual.
LIPSYNC_PYTHON = Path(os.environ.get("ANITA_LIPSYNC_PYTHON", sys.executable)).expanduser()


def create_circular_avatar_badge(
    photo_path: str | Path,
    output_badge_path: str | Path,
    diameter: int = 260,
    border_width: int = 4,
    border_color: Tuple[int, int, int, int] = (255, 255, 255, 255),
) -> Path:
    """
    Cria uma imagem PNG circular de alta qualidade com aro branco e canal alfa (transparente)
    a partir da foto do orador.
    """
    in_path = Path(photo_path).resolve()
    out_path = Path(output_badge_path).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    img = Image.open(in_path).convert("RGBA")

    # Crop central quadrado
    w, h = img.size
    min_dim = min(w, h)
    left = (w - min_dim) // 2
    top = (h - min_dim) // 4
    if top + min_dim > h:
        top = (h - min_dim) // 2
    img_cropped = img.crop((left, top, left + min_dim, top + min_dim))

    # Redimensionamento com supersampling (4x)
    scale = 4
    super_diam = diameter * scale
    super_border = border_width * scale
    total_super = super_diam + 2 * super_border

    img_resized = img_cropped.resize((super_diam, super_diam), Image.Resampling.LANCZOS)

    mask = Image.new("L", (super_diam, super_diam), 0)
    draw_mask = ImageDraw.Draw(mask)
    draw_mask.ellipse((0, 0, super_diam - 1, super_diam - 1), fill=255)

    badge = Image.new("RGBA", (total_super, total_super), (0, 0, 0, 0))
    draw_badge = ImageDraw.Draw(badge)
    draw_badge.ellipse((0, 0, total_super - 1, total_super - 1), fill=border_color)
    badge.paste(img_resized, (super_border, super_border), mask=mask)

    final_size = diameter + 2 * border_width
    badge_final = badge.resize((final_size, final_size), Image.Resampling.LANCZOS)
    badge_final.save(out_path, format="PNG")
    return out_path


def run_sadtalker_lipsync(
    photo_path: str | Path,
    audio_path: str | Path,
    output_video_path: str | Path,
    sadtalker_dir: Optional[str | Path] = None,
    size: int = 256,
) -> bool:
    """
    Executa a inferência de lip-sync neural realista com SadTalker na GPU NVIDIA RTX 5060
    utilizando o ambiente definido em ANITA_LIPSYNC_PYTHON (PyTorch + SadTalker).
    """
    if sadtalker_dir is None:
        sadtalker_dir = DEFAULT_SADTALKER_DIR
    else:
        sadtalker_dir = Path(sadtalker_dir)

    inference_script = sadtalker_dir / "inference.py"
    if not inference_script.exists():
        logger.warning(f"SadTalker não encontrado em {sadtalker_dir}.")
        return False

    python_bin = LIPSYNC_PYTHON if LIPSYNC_PYTHON.exists() else Path("python3")
    out_path = Path(output_video_path).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_results = out_path.parent / "sadtalker_single_tmp"
    tmp_results.mkdir(parents=True, exist_ok=True)

    cmd = [
        str(python_bin),
        str(inference_script),
        "--driven_audio", str(Path(audio_path).resolve()),
        "--source_image", str(Path(photo_path).resolve()),
        "--result_dir", str(tmp_results),
        "--still",
        "--preprocess", "crop",
        "--size", str(size),
        "--batch_size", "8",
    ]

    try:
        logger.info(f"A executar SadTalker neural na GPU para {Path(audio_path).name}...")
        subprocess.run(cmd, check=True, cwd=str(sadtalker_dir), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        mp4_files = sorted(tmp_results.glob("*.mp4"), key=os.path.getmtime, reverse=True)
        if mp4_files:
            shutil.move(str(mp4_files[0]), str(out_path))
            return True
        return False
    except Exception as e:
        logger.warning(f"Falha na execução do SadTalker: {e}.")
        return False


def generate_avatar_clip(
    photo_path: str | Path,
    audio_path: str | Path,
    output_clip_path: str | Path,
    duration: float,
    mode: str = "fast-static",
    diameter: int = 260,
    border_width: int = 4,
    use_nvenc: bool = True,
) -> Path:
    """
    Gera o clipe ou badge circular para o avatar.

    - Se mode == 'lipsync': executa SadTalker neural real na GPU.
    - Se mode == 'fast-static': gera o badge PNG estático circular com aro branco (limpo, sem artefatos).
    """
    out_clip = Path(output_clip_path).resolve()
    out_clip.parent.mkdir(parents=True, exist_ok=True)

    if mode == "lipsync":
        lipsync_video = out_clip.with_suffix(".sadtalker.mp4")
        if lipsync_video.exists() and lipsync_video.stat().st_size > 5000:
            logger.info(f"Reutilizando avatar lip-sync em cache: {lipsync_video.name}")
            return lipsync_video
        if run_sadtalker_lipsync(photo_path, audio_path, lipsync_video):
            return lipsync_video
        logger.warning("SadTalker não disponível. Fallback para avatar estático de alta definição.")

    # Modo fast-static limpo
    badge_png = out_clip.with_suffix(".badge.png")
    create_circular_avatar_badge(
        photo_path=photo_path,
        output_badge_path=badge_png,
        diameter=diameter,
        border_width=border_width,
    )
    return badge_png
