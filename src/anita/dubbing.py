"""
Módulo de re-narração e dobragem de vídeos existentes (anita dub-video).
"""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path
from typing import Optional

from anita.avatar import generate_avatar_clip
from anita.subtitles import run_whisper_subtitles
from anita.tts import generate_tts, get_audio_duration

logger = logging.getLogger("anita.dubbing")


def dub_video(
    video_path: str | Path,
    output_path: str | Path,
    script_text: Optional[str] = None,
    script_file: Optional[str | Path] = None,
    photo_path: Optional[str | Path] = None,
    voice: str = "pt-PT-DuarteNeural",
    mode: str = "replace",  # "replace" ou "duck"
    use_nvenc: bool = True,
) -> Path:
    """
    Dobra ou re-narra um vídeo existente com voz em PT-PT e PiP opcional.
    """
    in_video = Path(video_path).resolve()
    out_video = Path(output_path).resolve()
    out_video.parent.mkdir(parents=True, exist_ok=True)

    if not in_video.exists():
        raise FileNotFoundError(f"Vídeo de entrada não encontrado: {in_video}")

    text_to_narrate = ""
    if script_text:
        text_to_narrate = script_text.strip()
    elif script_file and Path(script_file).exists():
        text_to_narrate = Path(script_file).read_text(encoding="utf-8").strip()
    else:
        # Extrai e transcreve áudio com Whisper local
        logger.info("Nenhum guião fornecido. A transcrever áudio com Whisper local...")
        srt_file = run_whisper_subtitles(in_video, output_format="txt")
        text_to_narrate = srt_file.read_text(encoding="utf-8").strip()

    # Gera TTS para a narração
    tmp_audio = out_video.parent / "dub_tts.mp3"
    _, duration = generate_tts(text_to_narrate, tmp_audio, voice=voice)

    encoder = "h264_nvenc" if use_nvenc else "libx264"
    preset = "p4" if use_nvenc else "fast"

    cmd = ["ffmpeg", "-y", "-i", str(in_video)]

    if photo_path and Path(photo_path).exists():
        # Gera badge circular
        badge_png = out_video.parent / "dub_avatar.badge.png"
        generate_avatar_clip(
            photo_path=photo_path,
            audio_path=tmp_audio,
            output_clip_path=badge_png,
            duration=duration,
        )
        cmd.extend(["-loop", "1", "-i", str(badge_png), "-i", str(tmp_audio)])

        if mode == "duck":
            filter_complex = (
                "[0:v][1:v]overlay=W-w-44:H-h-44:format=auto[v];"
                "[0:a]volume=0.15[bg_a];"
                "[bg_a][2:a]amix=inputs=2:duration=first[a]"
            )
            audio_map = "[a]"
        else:  # replace
            filter_complex = "[0:v][1:v]overlay=W-w-44:H-h-44:format=auto[v]"
            audio_map = "2:a"

        cmd.extend([
            "-filter_complex", filter_complex,
            "-map", "[v]",
            "-map", audio_map,
        ])
    else:
        cmd.extend(["-i", str(tmp_audio)])
        if mode == "duck":
            cmd.extend([
                "-filter_complex", "[0:a]volume=0.15[bg_a];[bg_a][1:a]amix=inputs=2:duration=first[a]",
                "-map", "0:v",
                "-map", "[a]",
            ])
        else:
            cmd.extend([
                "-map", "0:v",
                "-map", "1:a",
            ])

    cmd.extend([
        "-c:v", encoder,
        "-preset", preset,
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        str(out_video),
    ])

    logger.info(f"A compilar vídeo dobrado em {out_video}...")
    try:
        subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    except subprocess.CalledProcessError as e:
        if use_nvenc:
            logger.warning("Falha com NVENC. Tentando fallback para libx264...")
            return dub_video(
                video_path=video_path,
                output_path=output_path,
                script_text=script_text,
                script_file=script_file,
                photo_path=photo_path,
                voice=voice,
                mode=mode,
                use_nvenc=False,
            )
        raise

    return out_video
