#!/usr/bin/env python3
"""
Anita - Benchmarks Reais de Hardware na NVIDIA GeForce RTX 5060 (8GB VRAM) + Host CPU
Mede os tempos reais de:
1. Síntese de Áudio (Edge-TTS Neural PT-PT)
2. Transcrição Áudio -> Texto (Whisper local GPU CUDA vs CPU)
3. Composição de Vídeo Full HD (Fast-Static NVENC vs Lip-Sync Neural SadTalker)
"""

import time
import asyncio
import subprocess
import json
import shutil
import os
from pathlib import Path

async def async_tts(text: str, out_path: Path, voice: str = "pt-PT-RaquelNeural"):
    import edge_tts
    comm = edge_tts.Communicate(text, voice)
    await comm.save(str(out_path))

def benchmark_tts():
    print("=== [1] Benchmark TTS Neural PT-PT (Edge-TTS) ===")
    sample_text_1min = (
        "Bem-vindos à sessão sobre Value Stream Mapping. O mapeamento do fluxo de valor é uma ferramenta "
        "fundamental da metodologia Lean que permite visualizar o estado atual dos processos produtivos e "
        "de serviços. Através da identificação de desperdícios como esperas, retrabalho e movimentos desnecessários, "
        "as organizações conseguem otimizar os seus tempos de ciclo e aumentar significativamente a eficiência operacional. "
        "Nesta aula iremos analisar exemplos práticos e construir diagramas BPMN para modelar a transformação."
    )
    out_mp3 = Path("/tmp/bench_tts_1min.mp3")
    
    t0 = time.time()
    asyncio.run(async_tts(sample_text_1min, out_mp3))
    t_tts = time.time() - t0
    
    p = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(out_mp3)])
    dur = float(json.loads(p)["format"]["duration"])
    print(f"Áudio gerado: {dur:.2f}s em {t_tts:.2f}s de processamento (Velocidade: {dur/t_tts:.1f}x tempo real).")
    return dur, t_tts

def benchmark_whisper():
    print("\n=== [2] Benchmark Whisper Transcrição ===")
    whisper_bin = Path(os.environ.get("ANITA_WHISPER_BIN") or shutil.which("whisper") or "whisper")
    # Amostra: variável ANITA_BENCH_AUDIO ou o áudio gerado no benchmark de TTS.
    sample_audio = Path(os.environ.get("ANITA_BENCH_AUDIO", "/tmp/bench_tts_1min.mp3"))
        
    p = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(sample_audio)])
    dur = float(json.loads(p)["format"]["duration"])
    out_dir = Path("/tmp/whisper_bench")
    out_dir.mkdir(exist_ok=True)
    
    # 2.1 Whisper base GPU (CUDA)
    t0 = time.time()
    cmd_gpu = [
        str(whisper_bin),
        str(sample_audio),
        "--model", "base",
        "--device", "cuda",
        "--language", "pt",
        "--output_dir", str(out_dir),
    ]
    subprocess.run(cmd_gpu, check=True)
    t_whisper_base_gpu = time.time() - t0
    print(f"Whisper 'base' GPU (CUDA RTX 5060): {dur:.2f}s de áudio transcrito em {t_whisper_base_gpu:.2f}s (Speedup: {dur/t_whisper_base_gpu:.1f}x).")
    
    # 2.2 Whisper small GPU (CUDA)
    t0 = time.time()
    cmd_small_gpu = [
        str(whisper_bin),
        str(sample_audio),
        "--model", "small",
        "--device", "cuda",
        "--language", "pt",
        "--output_dir", str(out_dir),
    ]
    subprocess.run(cmd_small_gpu, check=True)
    t_whisper_small_gpu = time.time() - t0
    print(f"Whisper 'small' GPU (CUDA RTX 5060): {dur:.2f}s de áudio transcrito em {t_whisper_small_gpu:.2f}s (Speedup: {dur/t_whisper_small_gpu:.1f}x).")

    # 2.3 Whisper base CPU
    t0 = time.time()
    cmd_cpu = [
        str(whisper_bin),
        str(sample_audio),
        "--model", "base",
        "--device", "cpu",
        "--language", "pt",
        "--output_dir", str(out_dir),
    ]
    subprocess.run(cmd_cpu, check=True)
    t_whisper_base_cpu = time.time() - t0
    print(f"Whisper 'base' CPU: {dur:.2f}s de áudio transcrito em {t_whisper_base_cpu:.2f}s (Speedup: {dur/t_whisper_base_cpu:.1f}x).")

    return dur, t_whisper_base_gpu, t_whisper_small_gpu, t_whisper_base_cpu

if __name__ == "__main__":
    dur_tts, t_tts = benchmark_tts()
    dur_w, t_w_base_gpu, t_w_small_gpu, t_w_base_cpu = benchmark_whisper()
    print("\nBenchmark concluído com sucesso!")
