"""
Módulo de composição de vídeo com FFmpeg (NVENC acelerado por hardware GPU RTX 5060,
com fallback para libx264), montagem PiP, diferentes rácios e concatenação final.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
from pathlib import Path
from typing import List, Optional

logger = logging.getLogger("anita.composer")


def format_srt_time(seconds: float) -> str:
    """Converte segundos em formato de tempo SRT (HH:MM:SS,mmm)."""
    hrs = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millis = int(round((seconds - int(seconds)) * 1000))
    if millis >= 1000:
        millis = 999
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{millis:03d}"


def compose_slide_segment(
    slide_image: str | Path,
    audio_path: str | Path,
    output_segment_path: str | Path,
    duration: float,
    avatar_asset: Optional[str | Path] = None,
    avatar_pos: str = "right",
    aspect_ratio: str = "16:9",
    use_nvenc: bool = True,
    clip_video: Optional[str | Path] = None,
) -> Path:
    """
    Renderiza um segmento de vídeo de um único slide com áudio e avatar PiP opcional.

    Se ``clip_video`` for indicado (diretiva ``[clip:...]``), o clip animado
    (ex.: Manim, HyperFrames) substitui a imagem estática do slide: é normalizado
    para 25 fps, a última imagem fica congelada até ``duration`` e o áudio da
    narração é completado com silêncio quando o clip é mais longo do que a fala.
    O áudio original do clip é ignorado.
    """
    out_path = Path(output_segment_path).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    use_clip = clip_video is not None and Path(clip_video).exists()
    slide_str = str(Path(clip_video if use_clip else slide_image).resolve())
    audio_str = str(Path(audio_path).resolve())

    # Determinar dimensões de destino
    if aspect_ratio == "9:16":
        target_w, target_h = 1080, 1920
    elif aspect_ratio == "1:1":
        target_w, target_h = 1080, 1080
    else:  # 16:9 por omissão
        target_w, target_h = 1920, 1080

    encoder = "h264_nvenc" if use_nvenc else "libx264"
    preset = "p4" if use_nvenc else "fast"

    # Construção do filter_complex
    # 1. Ajustar imagem do slide para o rácio de aspeto pretendido
    if aspect_ratio == "16:9":
        base_filter = f"[0:v]scale={target_w}:{target_h}:force_original_aspect_ratio=decrease,pad={target_w}:{target_h}:(ow-iw)/2:(oh-ih)/2,format=yuv420p[base];"
    else:
        # Para 9:16 e 1:1, cria fundo desfocado a partir do próprio slide
        base_filter = (
            f"[0:v]split[bg][fg];"
            f"[bg]scale={target_w}:{target_h}:force_original_aspect_ratio=increase,crop={target_w}:{target_h},boxblur=25:5[bgblur];"
            f"[fg]scale={target_w}:-1:force_original_aspect_ratio=decrease[fgscaled];"
            f"[bgblur][fgscaled]overlay=(W-w)/2:(H-h)/2,format=yuv420p[base];"
        )

    if use_clip:
        # Normaliza o clip (fps igual aos restantes segmentos para a concatenação sem
        # recompressão) e congela a última imagem até ao fim da narração.
        clip_prep = (
            f"[0:v]fps=25,setsar=1,"
            f"tpad=stop_mode=clone:stop_duration={duration:.3f}[src];"
        )
        base_filter = clip_prep + base_filter.replace("[0:v]", "[src]", 1)
        cmd = ["ffmpeg", "-y", "-i", slide_str]
    else:
        cmd = [
            "ffmpeg", "-y",
            "-loop", "1", "-t", f"{duration:.3f}", "-i", slide_str,
        ]

    has_avatar = avatar_asset is not None and Path(avatar_asset).exists()

    if has_avatar:
        avatar_path = Path(avatar_asset).resolve()
        is_video_avatar = avatar_path.suffix.lower() in [".mp4", ".mov", ".mkv", ".webm"]

        margin = 44
        if avatar_pos == "left":
            overlay_coords = f"{margin}:H-h-{margin}"
        else:  # right
            overlay_coords = f"W-w-{margin}:H-h-{margin}"

        if is_video_avatar:
            # Gera anel exterior branco antialiased para o avatar vídeo
            ring_badge_path = out_path.parent / "badge_ring_white.png"
            if not ring_badge_path.exists():
                from PIL import Image, ImageDraw
                total_dim = 268
                diam = 260
                bw = 4
                ring = Image.new("RGBA", (total_dim, total_dim), (0, 0, 0, 0))
                dr = ImageDraw.Draw(ring)
                dr.ellipse((0, 0, total_dim - 1, total_dim - 1), fill=(255, 255, 255, 255))
                dr.ellipse((bw, bw, bw + diam - 1, bw + diam - 1), fill=(0, 0, 0, 0))
                ring.save(ring_badge_path, format="PNG")

            cmd.extend([
                "-i", str(avatar_path),
                "-loop", "1", "-i", str(ring_badge_path),
                "-i", audio_str,
            ])
            filter_complex = (
                base_filter +
                "[1:v]scale=260:260,format=yuva420p,geq=lum='p(X,Y)':a='st(1,pow(X-130,2)+pow(Y-130,2));if(lte(ld(1),pow(130,2)),255,0)'[face];"
                "[face][2:v]overlay=-4:-4:shortest=1[pip];"
                f"[base][pip]overlay={overlay_coords}[v]"
            )
            audio_map = "3:a"
        else:
            cmd.extend([
                "-loop", "1", "-t", f"{duration:.3f}", "-i", str(avatar_path),
                "-i", audio_str,
            ])
            filter_complex = base_filter + f"[base][1:v]overlay={overlay_coords}:format=auto[v]"
            audio_map = "2:a"
    else:
        cmd.extend(["-i", audio_str])
        filter_complex = base_filter.rstrip(";")
        # Retira o nome da tag do final se terminar em [base]
        if filter_complex.endswith("[base]"):
            filter_complex = filter_complex[:-6] + "[v]"
        else:
            filter_complex = filter_complex + f"[0:v]scale={target_w}:{target_h}[v]"
        audio_map = "1:a"

    if use_clip:
        # Completa a narração com silêncio e corta tudo exatamente em `duration`
        filter_complex = filter_complex + f";[{audio_map}]apad[aout]"
        audio_map = "[aout]"
        length_args = ["-t", f"{duration:.3f}"]
    else:
        length_args = ["-shortest"]

    cmd.extend([
        "-filter_complex", filter_complex,
        "-map", "[v]",
        "-map", audio_map,
        "-c:v", encoder,
        "-preset", preset,
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        *length_args,
        str(out_path),
    ])

    try:
        subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    except subprocess.CalledProcessError as e:
        if use_nvenc:
            logger.warning(f"Falha com NVENC no slide. A tentar fallback com libx264: {e.stderr.decode()[:200]}")
            return compose_slide_segment(
                slide_image=slide_image,
                audio_path=audio_path,
                output_segment_path=output_segment_path,
                duration=duration,
                avatar_asset=avatar_asset,
                avatar_pos=avatar_pos,
                aspect_ratio=aspect_ratio,
                use_nvenc=False,
                clip_video=clip_video,
            )
        raise

    return out_path


def concat_video_segments(
    segment_paths: List[Path],
    output_file: str | Path,
    subtitles_srt: Optional[str | Path] = None,
) -> Path:
    """
    Concatena uma lista de segmentos de vídeo num único ficheiro final.
    Usa o demuxer concat para máxima velocidade sem recompressão.
    """
    out_final = Path(output_file).resolve()
    out_final.parent.mkdir(parents=True, exist_ok=True)

    concat_list_file = out_final.parent / "concat_list.txt"
    with open(concat_list_file, "w", encoding="utf-8") as f:
        for seg in segment_paths:
            f.write(f"file '{seg.resolve()}'\n")

    cmd = [
        "ffmpeg", "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", str(concat_list_file),
    ]

    # Se houver legendas SRT, embute como faixa de legendas no MP4
    if subtitles_srt and Path(subtitles_srt).exists():
        cmd.extend([
            "-i", str(Path(subtitles_srt).resolve()),
            "-c:v", "copy",
            "-c:a", "copy",
            "-c:s", "mov_text",
            "-metadata:s:s:0", "language=por",
        ])
    else:
        cmd.extend([
            "-c", "copy",
        ])

    cmd.append(str(out_final))

    logger.info(f"A concatenar {len(segment_paths)} segmentos em {out_final}...")
    subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    return out_final
