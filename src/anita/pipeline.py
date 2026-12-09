"""
Orquestrador central do pipeline Anita: Slidev (.md) + Foto -> Vídeo Final.
"""

from __future__ import annotations

import argparse
import logging
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, List, Optional

from PIL import Image, ImageDraw

from anita.avatar import generate_avatar_clip
from anita.composer import compose_slide_segment, concat_video_segments, format_srt_time
from anita.parser import SlideNotes, parse_speaker_notes
from anita.tts import generate_tts, get_audio_duration

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("anita.pipeline")


def _find_slide_image(slides_dir: Path, slide_index: int) -> Optional[Path]:
    """
    Procura a imagem correspondente ao índice do slide (1-indexed) com suporte
    a várias convenções comuns de exportação do Slidev:
      - 1.png, 01.png, 001.png
      - slide-1.png, slide-01.png, slide_1.png
      - Ou ordem natural se os ficheiros forem nomeados sequencialmente.
    """
    candidates = [
        f"{slide_index}.png",
        f"{slide_index:02d}.png",
        f"{slide_index:03d}.png",
        f"slide-{slide_index}.png",
        f"slide-{slide_index:02d}.png",
        f"slide_{slide_index}.png",
        f"slide_{slide_index:02d}.png",
    ]
    for c in candidates:
        p = slides_dir / c
        if p.exists():
            return p

    pngs = sorted(slides_dir.glob("*.png"))
    if 0 <= (slide_index - 1) < len(pngs):
        return pngs[slide_index - 1]

    return None


def _create_fallback_slide_image(
    slide_notes: SlideNotes,
    output_path: Path,
    width: int = 1920,
    height: int = 1080,
) -> Path:
    """
    Gera uma imagem de slide de fallback limpa e profissional com Pillow
    caso os PNGs do Slidev não tenham sido exportados previamente.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (width, height), color=(15, 23, 42))
    draw = ImageDraw.Draw(img)

    for y in range(height // 2):
        ratio = y / (height / 2)
        r = int(15 + (30 - 15) * ratio)
        g = int(23 + (58 - 23) * ratio)
        b = int(42 + (138 - 42) * ratio)
        draw.line([(0, y), (width, y)], fill=(r, g, b))

    margin_left = 120
    draw.text((margin_left, 100), f"Slide {slide_notes.index}", fill=(14, 165, 233))
    draw.text((margin_left, 160), slide_notes.title, fill=(255, 255, 255))
    draw.line([(margin_left, 240), (width - margin_left, 240)], fill=(51, 65, 85), width=2)

    lines = [slide_notes.speech_text[i:i + 90] for i in range(0, min(len(slide_notes.speech_text), 360), 90)]
    y_pos = 300
    for l in lines:
        draw.text((margin_left, y_pos), l, fill=(203, 213, 225))
        y_pos += 45

    draw.text((margin_left, height - 90), "Anita · Autonomous Lecture Producer", fill=(100, 116, 139))
    img.save(output_path, format="PNG")
    return output_path


def _get_pdf_page_count(pdf_path: Path) -> Optional[int]:
    """Obtém o número de páginas de um PDF via pdfinfo, se disponível."""
    if not shutil.which("pdfinfo"):
        return None
    try:
        res = subprocess.run(
            ["pdfinfo", str(pdf_path)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=True,
        )
        m = re.search(r"^Pages:\s*(\d+)", res.stdout, re.MULTILINE)
        return int(m.group(1)) if m else None
    except Exception:
        return None


def export_pdf_slides(
    pdf_path: str | Path,
    output_dir: str | Path,
    expected_count: int,
    dpi: int = 150,
    force: bool = False,
) -> bool:
    """
    Converte um PDF já validado do Slidev para imagens PNG 1:1 (``1.png``..``N.png``)
    usando ``pdftoppm`` numa diretoria temporária em ``/tmp/`` para nunca escrever
    temporários em pastas sincronizadas (Google Drive).
    """
    pdf_file = Path(pdf_path).resolve()
    out_dir = Path(output_dir).resolve()
    if not pdf_file.exists() or expected_count <= 0:
        return False

    out_dir.mkdir(parents=True, exist_ok=True)
    expected_pngs = [out_dir / f"{i}.png" for i in range(1, expected_count + 1)]
    if not force and all(p.exists() and p.stat().st_size > 1000 for p in expected_pngs):
        logger.info(f"PNGs 1:1 já em cache ({expected_count}) em {out_dir}")
        return True

    if not shutil.which("pdftoppm"):
        logger.warning("Comando 'pdftoppm' não encontrado; a recorrer ao Slidev export.")
        return False

    page_count = _get_pdf_page_count(pdf_file)
    if page_count is not None and page_count != expected_count:
        logger.warning(
            f"Mismatch entre páginas do PDF ({page_count}) e slides Markdown ({expected_count}) em {pdf_file.name}."
        )
        return False

    with tempfile.TemporaryDirectory(prefix="anita_pdftoppm_", dir="/tmp") as tmp_dir_str:
        tmp_dir = Path(tmp_dir_str)
        prefix = tmp_dir / "slide_raw"
        try:
            subprocess.run(
                ["pdftoppm", "-png", "-r", str(dpi), str(pdf_file), str(prefix)],
                check=True,
            )
        except Exception as e:
            logger.warning(f"Falha ao executar pdftoppm em {pdf_file.name}: {e}")
            return False

        raw_pngs = list(tmp_dir.glob("slide_raw-*.png"))
        raw_pngs.sort(key=lambda p: int(re.search(r"-(\d+)\.png$", p.name).group(1)))
        if len(raw_pngs) != expected_count:
            logger.warning(
                f"Mismatch após pdftoppm ({len(raw_pngs)} PNGs vs {expected_count} slides) em {pdf_file.name}."
            )
            return False

        for old_png in out_dir.glob("*.png"):
            old_png.unlink()

        for idx, src in enumerate(raw_pngs, start=1):
            shutil.copy2(src, out_dir / f"{idx}.png")

    logger.info(f"Exportação PDF -> PNG 1:1 concluída ({expected_count} slides) para {out_dir}")
    return True


def export_slidev_slides(markdown_file: str | Path, output_dir: str | Path) -> bool:
    """
    Invoca o Slidev via npx para exportar os slides como imagens PNG.
    """
    md_path = Path(markdown_file).resolve()
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    logger.info(f"A exportar slides via Slidev para {out_dir}...")
    cmd = [
        "npx", "slidev", "export",
        str(md_path),
        "--format", "png",
        "--output", str(out_dir),
    ]
    try:
        subprocess.run(cmd, check=True)
        return True
    except Exception as e:
        logger.warning(f"Não foi possível exportar via Slidev: {e}.")
        return False


def _resolve_clip(slide: SlideNotes, md_dir: Path) -> Optional[Path]:
    """
    Resolve o caminho da diretiva ``[clip:...]`` (relativo ao ficheiro Markdown).
    Devolve ``None`` (com aviso) se o clip não existir, mantendo a imagem do slide.
    """
    if not slide.clip:
        return None
    clip_path = Path(slide.clip).expanduser()
    if not clip_path.is_absolute():
        clip_path = (md_dir / clip_path).resolve()
    if not clip_path.exists():
        logger.warning(
            f"Slide {slide.index}: clip '{slide.clip}' não encontrado ({clip_path}). A usar a imagem do slide."
        )
        return None
    return clip_path


def _resolve_work_dir(md_file: Path, out_video: Path, temp_dir: Optional[str | Path]) -> Path:
    if temp_dir is not None:
        return Path(temp_dir).resolve()
    # Evita criar ficheiros temporários pesados dentro de pastas sincronizadas na cloud
    # (Google Drive, OneDrive, Dropbox, rclone). Marcadores extra via ANITA_SYNCED_MARKERS.
    markers = ["google_drive", "googledrive", "onedrive", "dropbox"] + [
        m.strip().lower() for m in os.environ.get("ANITA_SYNCED_MARKERS", "").split(",") if m.strip()
    ]
    paths = (out_video.as_posix().lower(), md_file.as_posix().lower())
    if any(m in p for m in markers for p in paths):
        return (Path("/tmp") / "anita_build" / out_video.stem).resolve()
    return (out_video.parent / "build_temp").resolve()


def build_lecture_pipeline(
    md_path: str | Path,
    photo_path: str | Path,
    output_path: str | Path = "aula_final.mp4",
    avatar_mode: str = "fast-static",
    default_voice: str = "pt-PT-DuarteNeural",
    aspect_ratio: str = "16:9",
    slides_dir: Optional[str | Path] = None,
    export_slides: bool = False,
    max_slides: Optional[int] = None,
    use_nvenc: bool = True,
    temp_dir: Optional[str | Path] = None,
    pronunciation_dict: Optional[str | Path | dict[str, Any]] = None,
    sadtalker_size: int = 256,
    sadtalker_preprocess: str = "extfull",
    sadtalker_batch_size: int = 8,
) -> Path:
    """
    Executa o pipeline completo:
      1. Parse dos slides e notas de orador
      2. Exportação 1:1 de PDF irmão via pdftoppm (com fallback para npx slidev export)
      3. Síntese TTS (Edge-TTS PT-PT com dicionário fonético e backoff exponencial)
      4. Geração de Avatar (fast-static ou lipsync em batch SadTalker)
      5. Composição com NVENC e máscara circular PiP
      6. Geração de legendas SRT sincronizadas (preservando grafia original)
      7. Concatenação do vídeo final
    """
    md_file = Path(md_path).resolve()
    photo_file = Path(photo_path).resolve()
    out_video = Path(output_path).resolve()

    if not md_file.exists():
        raise FileNotFoundError(f"Ficheiro de slides não encontrado: {md_file}")
    if not photo_file.exists():
        raise FileNotFoundError(f"Foto do professor não encontrada: {photo_file}")

    work_dir = _resolve_work_dir(md_file, out_video, temp_dir)
    work_dir.mkdir(parents=True, exist_ok=True)

    # 1. Parse dos slides
    slides = parse_speaker_notes(md_file, default_voice=default_voice)
    if max_slides is not None and max_slides > 0:
        slides = slides[:max_slides]
        logger.info(f"Modo de teste: a compilar apenas os primeiros {len(slides)} slides.")

    total_slides = len(slides)
    logger.info(f"Total de slides a processar: {total_slides}")

    # Determinar diretório de imagens dos slides (prioriza PDF irmão 1:1 -> fallback Slidev export)
    slides_img_dir: Path
    if slides_dir and Path(slides_dir).exists():
        slides_img_dir = Path(slides_dir).resolve()
    else:
        slides_img_dir = work_dir / "slides_png"
        slides_img_dir.mkdir(parents=True, exist_ok=True)
        needs_export = export_slides or not all(
            (slides_img_dir / f"{i}.png").exists() for i in range(1, total_slides + 1)
        )
        if needs_export:
            sibling_pdf = md_file.with_suffix(".pdf")
            ok_pdf = False
            if sibling_pdf.exists():
                ok_pdf = export_pdf_slides(
                    sibling_pdf,
                    slides_img_dir,
                    expected_count=total_slides,
                    force=export_slides,
                )
            if not ok_pdf and (export_slides or not any(slides_img_dir.glob("*.png"))):
                export_slidev_slides(md_file, slides_img_dir)

    segment_videos: List[Path] = []
    srt_entries: List[str] = []
    current_time_offset = 0.0

    audio_dir = work_dir / "audio"
    segments_dir = work_dir / "segments"
    avatars_dir = work_dir / "avatars"
    audio_dir.mkdir(parents=True, exist_ok=True)
    segments_dir.mkdir(parents=True, exist_ok=True)
    avatars_dir.mkdir(parents=True, exist_ok=True)

    # 2. Geração antecipada de TTS para todos os slides
    slide_durations: dict[int, float] = {}
    audio_paths: dict[int, Path] = {}
    for slide in slides:
        audio_file = audio_dir / f"slide_{slide.index:03d}.mp3"
        _, duration = generate_tts(
            text=slide.speech_text,
            output_path=audio_file,
            voice=slide.voice or default_voice,
            custom_pronunciation_dict=pronunciation_dict,
        )
        slide_durations[slide.index] = duration
        audio_paths[slide.index] = audio_file

    # 3. Modo lipsync com SadTalker batch (carrega pesos na GPU uma única vez)
    if avatar_mode == "lipsync":
        slides_with_avatar = [s for s in slides if s.has_avatar]
        if slides_with_avatar:
            all_cached = all(
                (avatars_dir / f"avatar_slide_{s.index:03d}.mp4").exists()
                and (avatars_dir / f"avatar_slide_{s.index:03d}.mp4").stat().st_size > 5000
                for s in slides_with_avatar
            )
            if all_cached:
                logger.info(f"{len(slides_with_avatar)} clipes SadTalker já em cache em {avatars_dir}")
            else:
                logger.info(f"A executar SadTalker batch inference para {len(slides_with_avatar)} slides com orador...")
                from anita.avatar import LIPSYNC_PYTHON
                lipsync_py = LIPSYNC_PYTHON
                batch_script = Path(__file__).resolve().parent.parent.parent / "scripts" / "sadtalker_batch.py"
                if lipsync_py.exists() and batch_script.exists():
                    audios_to_render = [str(audio_paths[s.index]) for s in slides_with_avatar]
                    cmd_batch = [
                        str(lipsync_py), str(batch_script),
                        "--photo", str(photo_file),
                        "--size", str(sadtalker_size),
                        "--preprocess", sadtalker_preprocess,
                        "--batch-size", str(sadtalker_batch_size),
                        "--output-dir", str(avatars_dir),
                        "--audios", *audios_to_render,
                    ]
                    try:
                        subprocess.run(cmd_batch, check=True)
                        for idx_gen, s in enumerate(slides_with_avatar, start=1):
                            clip_src = avatars_dir / f"avatar_{idx_gen:03d}.mp4"
                            clip_dest = avatars_dir / f"avatar_slide_{s.index:03d}.mp4"
                            if clip_src.exists():
                                shutil.copy2(clip_src, clip_dest)
                    except Exception as e:
                        logger.warning(f"Erro na batch inference do SadTalker: {e}. Fallback por slide.")

    for i, slide in enumerate(slides, start=1):
        duration = slide_durations[slide.index]
        audio_file = audio_paths[slide.index]

        # Diretiva [clip:...]: o segmento dura o máximo entre a fala e o clip animado
        clip_path = _resolve_clip(slide, md_file.parent)
        if clip_path is not None:
            clip_duration = get_audio_duration(clip_path)
            if clip_duration > duration:
                logger.info(
                    f"Slide {slide.index}: clip ({clip_duration:.2f}s) mais longo do que a fala "
                    f"({duration:.2f}s); a narração é completada com silêncio."
                )
                duration = clip_duration

        logger.info(f"--- Processando Slide {slide.index}/{total_slides}: '{slide.title}' ({duration:.2f}s) ---")

        slide_img = _find_slide_image(slides_img_dir, slide.index)
        if slide_img is None:
            fallback_img = work_dir / f"fallback_slide_{slide.index:03d}.png"
            slide_img = _create_fallback_slide_image(slide, fallback_img)

        avatar_asset = None
        if slide.has_avatar:
            batch_clip = avatars_dir / f"avatar_slide_{slide.index:03d}.mp4"
            if batch_clip.exists() and batch_clip.stat().st_size > 5000:
                avatar_asset = batch_clip
            else:
                avatar_clip = avatars_dir / f"avatar_{slide.index:03d}"
                avatar_asset = generate_avatar_clip(
                    photo_path=photo_file,
                    audio_path=audio_file,
                    output_clip_path=avatar_clip,
                    duration=duration,
                    mode=avatar_mode,
                    use_nvenc=use_nvenc,
                )

        segment_file = segments_dir / f"segment_{slide.index:03d}.mp4"
        compose_slide_segment(
            slide_image=slide_img,
            audio_path=audio_file,
            output_segment_path=segment_file,
            duration=duration,
            avatar_asset=avatar_asset,
            avatar_pos=slide.avatar_pos,
            aspect_ratio=aspect_ratio,
            use_nvenc=use_nvenc,
            clip_video=clip_path,
        )
        segment_videos.append(segment_file)

        # Legendas preservam SEMPRE a grafia técnica original em inglês
        start_srt = format_srt_time(current_time_offset)
        end_srt = format_srt_time(current_time_offset + duration)
        entry_text = slide.speech_text if slide.speech_text else f"[{slide.title}]"
        srt_entry = f"{i}\n{start_srt} --> {end_srt}\n{entry_text}\n"
        srt_entries.append(srt_entry)

        current_time_offset += duration

    final_srt_path = out_video.with_suffix(".srt")
    final_srt_path.parent.mkdir(parents=True, exist_ok=True)
    with open(final_srt_path, "w", encoding="utf-8") as f:
        f.write("\n".join(srt_entries) + "\n")
    logger.info(f"Legendas sincronizadas gravadas em {final_srt_path}")

    out_video.parent.mkdir(parents=True, exist_ok=True)
    concat_video_segments(
        segment_paths=segment_videos,
        output_file=out_video,
        subtitles_srt=final_srt_path,
    )

    logger.info(f"Vídeo de aula concluído com sucesso em: {out_video}")
    logger.info(f"Duração total: {current_time_offset:.2f}s (~{current_time_offset / 60:.1f} min)")
    return out_video


def main_cli() -> None:
    """Entrada CLI direta para build_lecture."""
    parser = argparse.ArgumentParser(
        description="Anita: Compilador de apresentações Slidev em vídeo com voz PT-PT e avatar PiP"
    )
    parser.add_argument("--md", required=True, help="Caminho para o ficheiro de slides markdown do Slidev")
    parser.add_argument("--photo", required=True, help="Caminho para a foto do professor (PNG ou JPG)")
    parser.add_argument("--output", default="aula_final.mp4", help="Ficheiro de vídeo final (omissão: aula_final.mp4)")
    parser.add_argument(
        "--lipsync",
        action="store_true",
        help="Ativa sincronização labial (SadTalker/MuseTalk) em vez de fast-static",
    )
    parser.add_argument(
        "--fast-static",
        action="store_true",
        default=True,
        help="Usa avatar com máscara circular e aro elegante (rápido e leve)",
    )
    parser.add_argument(
        "--voice",
        default="pt-PT-DuarteNeural",
        help="Voz padrão do TTS (ex: pt-PT-DuarteNeural ou pt-PT-RaquelNeural)",
    )
    parser.add_argument(
        "--aspect",
        choices=["16:9", "9:16", "1:1"],
        default="16:9",
        help="Rácio de aspeto (16:9 YouTube/Moodle, 9:16 Shorts/TikTok, 1:1 LinkedIn)",
    )
    parser.add_argument("--slides-dir", help="Diretório onde já se encontram os PNGs exportados dos slides")
    parser.add_argument("--export-slides", action="store_true", help="Força exportação com pdftoppm / npx slidev export")
    parser.add_argument("--max-slides", type=int, help="Número máximo de slides a compilar (para testes rápidos)")
    parser.add_argument("--no-nvenc", action="store_true", help="Desativa aceleração NVENC e usa libx264")
    parser.add_argument("--temp-dir", help="Diretório temporário de build (recomendado em /tmp/)")
    parser.add_argument("--pronunciation-dict", help="Ficheiro YAML/JSON extra com regras de pronúncia PT-PT por UC")

    args = parser.parse_args()

    avatar_mode = "lipsync" if args.lipsync else "fast-static"
    use_nvenc = not args.no_nvenc

    build_lecture_pipeline(
        md_path=args.md,
        photo_path=args.photo,
        output_path=args.output,
        avatar_mode=avatar_mode,
        default_voice=args.voice,
        aspect_ratio=args.aspect,
        slides_dir=args.slides_dir,
        export_slides=args.export_slides,
        max_slides=args.max_slides,
        use_nvenc=use_nvenc,
        temp_dir=args.temp_dir,
        pronunciation_dict=args.pronunciation_dict,
    )


if __name__ == "__main__":
    main_cli()
