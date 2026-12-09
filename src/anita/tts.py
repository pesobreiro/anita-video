"""
Módulo de síntese de voz (TTS) para Anita com suporte a Edge-TTS (PT-PT) e F5-TTS CLI.
Inclui normalização fonética PT-PT para o motor TTS e retry com backoff exponencial.
"""

from __future__ import annotations

import asyncio
import logging
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Optional, Tuple

from anita.pronunciation import normalize_for_tts

logger = logging.getLogger("anita.tts")


def get_audio_duration(audio_path: str | Path) -> float:
    """Obtém a duração exata do ficheiro de áudio em segundos via ffprobe."""
    path = str(audio_path)
    cmd = [
        "ffprobe",
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        path,
    ]
    try:
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
        return float(res.stdout.strip())
    except Exception as e:
        logger.warning(f"Erro ao medir duração com ffprobe para {path}: {e}. Assumindo 2.0s.")
        return 2.0


def create_silence_audio(output_path: str | Path, duration_seconds: float = 2.0) -> float:
    """Gera um ficheiro de áudio silencioso via FFmpeg."""
    out_str = str(output_path)
    Path(out_str).parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y",
        "-f", "lavfi",
        "-i", "anullsrc=r=24000:cl=mono",
        "-t", f"{duration_seconds:.2f}",
        "-c:a", "libmp3lame",
        "-b:a", "64k",
        out_str,
    ]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    return duration_seconds


async def _synthesize_edge_tts_async(
    text: str,
    output_audio: str | Path,
    voice: str = "pt-PT-DuarteNeural",
    output_vtt: Optional[str | Path] = None,
) -> None:
    """Usa a biblioteca edge_tts em Python para gerar o ficheiro de áudio e legendas."""
    import edge_tts

    communicate = edge_tts.Communicate(text, voice)
    audio_path_str = str(output_audio)
    Path(audio_path_str).parent.mkdir(parents=True, exist_ok=True)

    if output_vtt:
        vtt_str = str(output_vtt)
        Path(vtt_str).parent.mkdir(parents=True, exist_ok=True)
        submaker = edge_tts.SubMaker()
        with open(audio_path_str, "wb") as file:
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    file.write(chunk["data"])
                elif chunk["type"] == "WordBoundary":
                    submaker.feed(chunk)
        with open(vtt_str, "w", encoding="utf-8") as f:
            f.write(submaker.get_srt())
    else:
        await communicate.save(audio_path_str)


def _prepare_tts_text(
    text_clean: str,
    voice: str,
    apply_pronunciation: bool,
    custom_pronunciation_dict: Optional[str | Path | dict[str, Any]],
) -> str:
    if not apply_pronunciation:
        return text_clean
    if isinstance(custom_pronunciation_dict, dict):
        return normalize_for_tts(text_clean, voice=voice, custom_map=custom_pronunciation_dict)
    if custom_pronunciation_dict is not None:
        return normalize_for_tts(text_clean, voice=voice, custom_dict_path=custom_pronunciation_dict)
    return normalize_for_tts(text_clean, voice=voice)


def generate_tts(
    text: str,
    output_path: str | Path,
    voice: str = "pt-PT-DuarteNeural",
    engine: str = "edge-tts",
    ref_audio: Optional[str | Path] = None,
    ref_text: Optional[str] = None,
    output_subtitles: Optional[str | Path] = None,
    use_cache: bool = True,
    apply_pronunciation: bool = True,
    custom_pronunciation_dict: Optional[str | Path | dict[str, Any]] = None,
    max_retries: int = 6,
    polite_delay: float = 0.3,
) -> Tuple[Path, float]:
    """
    Gera o ficheiro de áudio para o texto fornecido.

    A normalização fonética PT-PT é aplicada exclusivamente ao texto enviado ao
    motor TTS (quando ``apply_pronunciation=True`` e a voz começa por ``pt-PT``).
    As legendas geradas pelo pipeline preservam sempre o texto original.

    Retorna:
      (caminho_do_audio, duracao_em_segundos)
    """
    out_path = Path(output_path).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    text_clean = text.strip()
    if not text_clean:
        dur = create_silence_audio(out_path, 2.5)
        return out_path, dur

    if use_cache and out_path.exists() and out_path.stat().st_size > 100:
        dur = get_audio_duration(out_path)
        if dur > 0.1:
            return out_path, dur

    # Limpar eventual ficheiro parcial anterior
    if out_path.exists() and out_path.stat().st_size <= 100:
        out_path.unlink()

    tts_text = _prepare_tts_text(
        text_clean=text_clean,
        voice=voice,
        apply_pronunciation=apply_pronunciation,
        custom_pronunciation_dict=custom_pronunciation_dict,
    )

    if engine == "f5":
        f5_cli = shutil.which("f5-tts_infer-cli")
        if f5_cli and ref_audio:
            cmd = [
                f5_cli,
                "--ref_audio", str(ref_audio),
                "--gen_text", tts_text,
                "--output_file", str(out_path),
            ]
            if ref_text:
                cmd.extend(["--ref_text", ref_text])
            logger.info("A invocar F5-TTS CLI para clonagem de voz...")
            subprocess.run(cmd, check=True)
            dur = get_audio_duration(out_path)
            return out_path, dur
        logger.warning("F5-TTS CLI não encontrado ou ref_audio ausente. A recorrer ao Edge-TTS.")

    # Edge-TTS com retry + backoff exponencial e pausa educada contra rate-limits
    attempts = max(1, max_retries)
    last_err: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            asyncio.run(
                _synthesize_edge_tts_async(
                    text=tts_text,
                    output_audio=out_path,
                    voice=voice,
                    output_vtt=output_subtitles,
                )
            )
            dur = get_audio_duration(out_path)
            if out_path.exists() and out_path.stat().st_size > 100 and dur > 0.1:
                if polite_delay > 0:
                    time.sleep(polite_delay)
                return out_path, dur
            size_b = out_path.stat().st_size if out_path.exists() else 0
            raise RuntimeError(f"Áudio Edge-TTS inválido ({size_b} B, dur={dur:.2f}s)")
        except Exception as exc:
            last_err = exc
            if out_path.exists() and out_path.stat().st_size <= 100:
                out_path.unlink()
            if attempt < attempts:
                wait_s = min(60.0, 2.0 * (2 ** (attempt - 1)))
                logger.warning(
                    f"Tentativa {attempt}/{attempts} Edge-TTS falhou ({exc}); "
                    f"a aguardar {wait_s:.1f}s (backoff exponencial)..."
                )
                time.sleep(wait_s)

    logger.error(f"Edge-TTS Python falhou após {attempts} tentativas ({last_err}). A tentar fallback CLI 'edge-tts'...")
    cmd = [
        "edge-tts",
        "--voice", voice,
        "--text", tts_text,
        "--write-media", str(out_path),
    ]
    if output_subtitles:
        cmd.extend(["--write-subtitles", str(output_subtitles)])
    subprocess.run(cmd, check=True)

    dur = get_audio_duration(out_path)
    if polite_delay > 0:
        time.sleep(polite_delay)
    return out_path, dur
