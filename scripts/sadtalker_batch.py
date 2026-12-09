#!/usr/bin/env python3
"""
Anita - Otimizador de Batch Inference para SadTalker na GPU NVIDIA RTX 5060.
Carrega os modelos neurais uma única vez na VRAM, extrai os coeficientes 3DMM da foto
uma única vez, e anima sequencialmente múltiplos ficheiros de áudio em alta velocidade.

Inclui salvaguardas explícitas para GPUs de 8 GB VRAM (ex.: RTX 5060 Blackwell sm_120):
- Transferência imediata de cada frame gerado para CPU (_make_animation_low_vram)
- Limite automático de batch_size para size=512 quando a VRAM <= 8.5 GiB
- Execução estrita em FP32 (evita bug de workspace de 18.76 GiB em Conv3d com autocast)
- Pós-processamento paste_pic multi-thread seguro para Python 3.13
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import glob
import logging
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("PYTORCH_ALLOC_CONF", "expandable_segments:True")

# Compatibilidade com Pillow >= 10 (SadTalker croper.py usa Image.ANTIALIAS)
import PIL.Image

if not hasattr(PIL.Image, "ANTIALIAS"):
    PIL.Image.ANTIALIAS = PIL.Image.Resampling.LANCZOS

# Adiciona o repositório SadTalker ao sys.path
SADTALKER_ROOT = Path(os.environ.get("SADTALKER_ROOT", Path.home() / "ai_tools" / "SadTalker")).expanduser()
if str(SADTALKER_ROOT) not in sys.path:
    sys.path.insert(0, str(SADTALKER_ROOT))

import cv2  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402
from tqdm import tqdm  # noqa: E402

import src.facerender.animate as _sd_animate  # noqa: E402
from src.facerender.animate import AnimateFromCoeff  # noqa: E402
from src.facerender.modules.make_animation import keypoint_transformation  # noqa: E402
from src.generate_batch import get_data  # noqa: E402
from src.generate_facerender_batch import get_facerender_data  # noqa: E402
from src.test_audio2coeff import Audio2Coeff  # noqa: E402
from src.utils.init_path import init_path  # noqa: E402
from src.utils.preprocess import CropAndExtract  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("anita.sadtalker_batch")


def _make_animation_low_vram(
    source_image,
    source_semantics,
    target_semantics,
    generator,
    kp_detector,
    he_estimator,
    mapping,
    yaw_c_seq=None,
    pitch_c_seq=None,
    roll_c_seq=None,
    use_exp=True,
    use_half=False,
):
    """
    Versão low-VRAM de make_animation em FP32 estrito: transfere cada frame predito
    para CPU RAM imediatamente, evitando acumular centenas de frames na VRAM.

    IMPORTANTE: Não envolver em torch.amp.autocast(float16/bfloat16). Em PyTorch 2.10+cu130
    sobre Blackwell (sm_120), Conv3d em dense_motion.py (self.mask) tenta alocar um workspace
    cuDNN de 18.76 GiB em meia precisão e falha com OOM em GPUs de 8 GB mesmo com batch_size=1.
    """
    with torch.no_grad():
        predictions = []
        kp_canonical = kp_detector(source_image)
        he_source = mapping(source_semantics)
        kp_source = keypoint_transformation(kp_canonical, he_source)

        for frame_idx in tqdm(range(target_semantics.shape[1]), "Face Renderer:"):
            target_semantics_frame = target_semantics[:, frame_idx]
            he_driving = mapping(target_semantics_frame)
            if yaw_c_seq is not None:
                he_driving["yaw_in"] = yaw_c_seq[:, frame_idx]
            if pitch_c_seq is not None:
                he_driving["pitch_in"] = pitch_c_seq[:, frame_idx]
            if roll_c_seq is not None:
                he_driving["roll_in"] = roll_c_seq[:, frame_idx]

            kp_driving = keypoint_transformation(kp_canonical, he_driving)
            out = generator(source_image, kp_source=kp_source, kp_driving=kp_driving)
            predictions.append(out["prediction"].detach().cpu())

        return torch.stack(predictions, dim=1)


def _paste_pic_multithreaded(video_path, pic_path, crop_info, new_audio_path, full_video_path, extended_crop=False):
    """
    Substituto multi-thread para paste_pic com codificação via FFmpeg (NVENC com fallback libx264).
    Fecha o pipe de forma segura para Python 3.13 (flush+close antes de wait, sem communicate).
    """
    if not os.path.isfile(pic_path):
        raise ValueError("pic_path must be a valid path to video/image file")
    if pic_path.lower().endswith((".jpg", ".png", ".jpeg")):
        full_img = cv2.imread(pic_path)
    else:
        vs = cv2.VideoCapture(pic_path)
        ok, frame = vs.read()
        vs.release()
        if not ok:
            raise RuntimeError(f"Falha ao ler frame de {pic_path}")
        full_img = frame

    frame_h, frame_w = full_img.shape[:2]

    vs = cv2.VideoCapture(video_path)
    fps = vs.get(cv2.CAP_PROP_FPS) or 25.0
    crop_frames = []
    while True:
        ok, frame = vs.read()
        if not ok:
            break
        crop_frames.append(frame)
    vs.release()

    if len(crop_info) != 3:
        return

    clx, cly, crx, cry = crop_info[1]
    lx, ly, rx, ry = [int(v) for v in crop_info[2]]
    if extended_crop:
        oy1, oy2, ox1, ox2 = cly, cry, clx, crx
    else:
        oy1, oy2, ox1, ox2 = cly + ly, cly + ry, clx + lx, clx + rx

    target_w = max(1, ox2 - ox1)
    target_h = max(1, oy2 - oy1)
    location = ((ox1 + ox2) // 2, (oy1 + oy2) // 2)
    mask = 255 * np.ones((target_h, target_w, 3), dtype=np.uint8)

    def _blend_one(cf: np.ndarray) -> bytes:
        p = cv2.resize(cf.astype(np.uint8), (target_w, target_h))
        dst = full_img.copy()
        gen_img = cv2.seamlessClone(p, dst, mask, location, cv2.NORMAL_CLONE)
        return gen_img.tobytes()

    workers = min(12, os.cpu_count() or 8)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        blended_frames = list(
            tqdm(pool.map(_blend_one, crop_frames, chunksize=4), total=len(crop_frames), desc="seamlessClone MT:")
        )

    for codec_args in (
        ["-c:v", "h264_nvenc", "-preset", "p4", "-rc", "vbr", "-cq", "16", "-b:v", "0"],
        ["-c:v", "libx264", "-preset", "fast", "-crf", "16"],
    ):
        cmd = [
            "ffmpeg",
            "-y",
            "-nostats",
            "-loglevel",
            "error",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "bgr24",
            "-s",
            f"{frame_w}x{frame_h}",
            "-r",
            f"{fps:.3f}",
            "-i",
            "pipe:0",
            "-i",
            str(new_audio_path),
            "-map",
            "0:v",
            "-map",
            "1:a",
            *codec_args,
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-shortest",
            str(full_video_path),
        ]
        with tempfile.TemporaryFile() as err_f:
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=err_f)
            assert proc.stdin is not None
            try:
                for fb in blended_frames:
                    proc.stdin.write(fb)
                proc.stdin.flush()
            except BrokenPipeError:
                pass
            finally:
                proc.stdin.close()
            rc = proc.wait()
            if rc == 0:
                return
            err_f.seek(0)
            err_msg = err_f.read().decode(errors="ignore")
            logger.warning(f"Falha no muxing ({codec_args[1]}), a tentar fallback: {err_msg[:200]}")

    raise RuntimeError("FFmpeg paste_pic MT falhou em ambos os encoders (h264_nvenc e libx264).")


_sd_animate.make_animation = _make_animation_low_vram
_sd_animate.paste_pic = _paste_pic_multithreaded


def _clamp_batch_size_for_vram(size: int, requested_batch: int, device: str) -> int:
    """Garante que batch_size respeita os limites empíricos de VRAM da GPU (ex.: RTX 5060 8 GB)."""
    if device != "cuda":
        return requested_batch
    vram_gib = torch.cuda.get_device_properties(0).total_memory / (1024**3)
    if size >= 512 and vram_gib <= 8.5 and requested_batch > 2:
        logger.warning(
            f"GPU com {vram_gib:.1f} GiB VRAM: a limitar batch_size de {requested_batch} para 2 "
            f"em size={size} (FP32) para evitar OOM em Conv3d."
        )
        return 2
    return requested_batch


def run_batch_inference(
    photo_path: str | Path,
    audio_files: list[str | Path],
    output_dir: str | Path,
    size: int = 256,
    batch_size: int = 8,
    still: bool = True,
    preprocess: str = "crop",
) -> list[Path]:
    """
    Executa a inferência batch de alta velocidade carregando os modelos na GPU uma única vez.
    """
    device = "cuda" if torch.cuda.is_available() else "cpu"
    safe_batch_size = _clamp_batch_size_for_vram(size=size, requested_batch=batch_size, device=device)
    logger.info(
        f"Dispositivo selecionado: {device} ({torch.cuda.get_device_name(0) if device == 'cuda' else 'CPU'}) "
        f"| size={size} | preprocess={preprocess} | batch_size={safe_batch_size}"
    )

    photo = Path(photo_path).resolve()
    out_dir = Path(output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp_work = out_dir / "sadtalker_tmp"
    tmp_work.mkdir(parents=True, exist_ok=True)

    # 1. Carregamento dos modelos uma única vez na VRAM
    logger.info("A inicializar caminhos e modelos SadTalker...")
    checkpoints_dir = str(SADTALKER_ROOT / "checkpoints")
    config_dir = str(SADTALKER_ROOT / "src/config")
    sadtalker_paths = init_path(checkpoints_dir, config_dir, size, False, preprocess)

    preprocess_model = CropAndExtract(sadtalker_paths, device)
    audio_to_coeff = Audio2Coeff(sadtalker_paths, device)
    animate_from_coeff = AnimateFromCoeff(sadtalker_paths, device)

    # 2. Extração dos coeficientes 3DMM da foto UMA ÚNICA VEZ
    first_frame_dir = tmp_work / "first_frame_dir"
    first_frame_dir.mkdir(parents=True, exist_ok=True)
    logger.info(f"A extrair coeficientes 3DMM de {photo.name} (uma única vez)...")
    first_coeff_path, crop_pic_path, crop_info = preprocess_model.generate(
        str(photo), str(first_frame_dir), preprocess, source_image_flag=True, pic_size=size
    )

    if first_coeff_path is None:
        raise RuntimeError("Não foi possível extrair coeficientes 3DMM da foto de entrada.")

    if device == "cuda":
        torch.cuda.empty_cache()

    logger.info(f"Coeficientes 3DMM extraídos com sucesso. A processar {len(audio_files)} áudios...")
    generated_videos: list[Path] = []

    for idx, audio_p in enumerate(audio_files, start=1):
        audio_file = Path(audio_p).resolve()
        final_clip = out_dir / f"avatar_{idx:03d}.mp4"

        # Se já existir em cache e for válido, reutiliza
        if final_clip.exists() and final_clip.stat().st_size > 5000:
            logger.info(f"[{idx}/{len(audio_files)}] Clipe já existente em cache: {final_clip.name}")
            generated_videos.append(final_clip)
            continue

        logger.info(f"[{idx}/{len(audio_files)}] A gerar Lip-Sync para {audio_file.name}...")

        slide_dir = tmp_work / f"slide_{idx:03d}"
        slide_dir.mkdir(parents=True, exist_ok=True)

        with torch.no_grad():
            # Audio -> Coeff
            batch = get_data(first_coeff_path, str(audio_file), device, None, still=still)
            coeff_path = audio_to_coeff.generate(batch, str(slide_dir), 0, None)

            # Coeff -> Face Render Data
            data = get_facerender_data(
                coeff_path,
                crop_pic_path,
                first_coeff_path,
                str(audio_file),
                safe_batch_size,
                still_mode=still,
                preprocess=preprocess,
                size=size,
            )

            # Face Render
            raw_result = animate_from_coeff.generate(
                data,
                str(slide_dir),
                str(photo),
                crop_info,
                enhancer=None,
                background_enhancer=None,
                preprocess=preprocess,
                img_size=size,
            )

        shutil.copy(raw_result, final_clip)
        if device == "cuda":
            torch.cuda.empty_cache()
        generated_videos.append(final_clip)

    logger.info(f"Concluída a geração de {len(generated_videos)} clipes de Lip-Sync com SadTalker neural!")
    return generated_videos


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Anita - SadTalker Batch Inference")
    parser.add_argument("--photo", required=True, help="Caminho para a foto do professor/professora")
    parser.add_argument("--audio-dir", help="Diretório contendo ficheiros de áudio")
    parser.add_argument("--audios", nargs="+", help="Lista de ficheiros de áudio")
    parser.add_argument("--output-dir", required=True, help="Diretório de saída para os clipes de avatar")
    parser.add_argument("--batch-size", type=int, default=8, help="Batch size para facerender (limitado automaticamente a 2 para size=512 em GPUs <=8.5 GiB)")
    parser.add_argument("--size", type=int, default=256, choices=[256, 512], help="Resolução interna do SadTalker (256 ou 512)")
    parser.add_argument(
        "--preprocess",
        default="crop",
        choices=["crop", "extcrop", "full", "extfull"],
        help="Modo de recorte/composição SadTalker (crop por omissão; extfull recomendado para PiP com ombros)",
    )

    args = parser.parse_args()

    audio_list = []
    if args.audio_dir:
        audio_list = sorted(glob.glob(os.path.join(args.audio_dir, "*.mp3")) + glob.glob(os.path.join(args.audio_dir, "*.wav")))
    elif args.audios:
        audio_list = [Path(a) for a in args.audios]

    if not audio_list:
        print("Erro: nenhum ficheiro de áudio fornecido.")
        sys.exit(1)

    run_batch_inference(
        photo_path=args.photo,
        audio_files=audio_list,
        output_dir=args.output_dir,
        batch_size=args.batch_size,
        size=args.size,
        preprocess=args.preprocess,
    )
