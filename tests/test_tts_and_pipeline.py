"""
Testes unitários offline para TTS (pronúncia + retry backoff) e pipeline (PDF->PNG, SadTalker batch, SRT original).
"""

from __future__ import annotations

from pathlib import Path

from anita import pipeline as pipeline_mod
from anita import tts as tts_mod


def test_generate_tts_applies_pronunciation_and_exponential_backoff(tmp_path: Path, monkeypatch):
    seen_texts: list[str] = []
    sleeps: list[float] = []
    attempts = {"count": 0}

    async def fake_async_tts(text: str, output_audio, voice: str = "pt-PT-DuarteNeural", output_vtt=None):
        seen_texts.append(text)
        attempts["count"] += 1
        if attempts["count"] < 3:
            Path(output_audio).write_bytes(b"")  # ficheiro vazio inválido
            raise RuntimeError("NoAudioReceived")
        Path(output_audio).write_bytes(b"ID3" + b"\x00" * 512)

    monkeypatch.setattr(tts_mod, "_synthesize_edge_tts_async", fake_async_tts)
    monkeypatch.setattr(tts_mod, "get_audio_duration", lambda p: 3.5)
    monkeypatch.setattr(tts_mod.time, "sleep", lambda s: sleeps.append(s))

    out_mp3 = tmp_path / "slide_001.mp3"
    original = "Hoje testamos pipeline e prompt injection com NER."
    path_res, dur = tts_mod.generate_tts(
        text=original,
        output_path=out_mp3,
        voice="pt-PT-RaquelNeural",
        use_cache=False,
        max_retries=5,
        polite_delay=0.3,
    )

    assert path_res == out_mp3.resolve()
    assert dur == 3.5
    assert attempts["count"] == 3
    # O texto enviado ao motor TTS foi foneticamente normalizado
    assert all("páipe-láine" in t and "prômpte injécchone" in t and "Éne É Érre" in t for t in seen_texts)
    # Backoff exponencial: 2.0s (tentativa 1), 4.0s (tentativa 2), pausa educada 0.3s no sucesso
    assert sleeps == [2.0, 4.0, 0.3]


def test_export_pdf_slides_1_to_1_and_mismatch(tmp_path: Path, monkeypatch):
    pdf = tmp_path / "aula.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    out_dir = tmp_path / "slides_png"

    monkeypatch.setattr(pipeline_mod.shutil, "which", lambda cmd: f"/usr/bin/{cmd}")
    monkeypatch.setattr(pipeline_mod, "_get_pdf_page_count", lambda p: 2)

    def fake_run(cmd, check=False, **kwargs):
        if cmd[0] == "pdftoppm":
            prefix = Path(cmd[-1])
            (prefix.parent / "slide_raw-1.png").write_bytes(b"PNGDATA" * 200)
            (prefix.parent / "slide_raw-2.png").write_bytes(b"PNGDATA" * 200)

        class Res:
            returncode = 0

        return Res()

    monkeypatch.setattr(pipeline_mod.subprocess, "run", fake_run)
    assert pipeline_mod.export_pdf_slides(pdf, out_dir, expected_count=2) is True
    assert (out_dir / "1.png").exists()
    assert (out_dir / "2.png").exists()

    # Mismatch de contagem devolve False para acionar fallback
    monkeypatch.setattr(pipeline_mod, "_get_pdf_page_count", lambda p: 3)
    assert pipeline_mod.export_pdf_slides(pdf, out_dir, expected_count=2, force=True) is False


def test_pipeline_preserves_original_english_in_srt_and_calls_sadtalker_batch(tmp_path: Path, monkeypatch):
    md = tmp_path / "semana_01.md"
    pdf = tmp_path / "semana_01.pdf"
    photo = tmp_path / "prof.png"
    out_mp4 = tmp_path / "out.mp4"
    work_dir = tmp_path / "work"

    md.write_text(
        "---\ntheme: default\n---\n\n# Intro\n<!-- GUIÃO: Testar pipeline com Hugging Face e NER. -->\n",
        encoding="utf-8",
    )
    pdf.write_bytes(b"%PDF")
    photo.write_bytes(b"PNG")

    tts_payloads: list[str] = []

    def fake_generate_tts(text, output_path, voice="pt-PT-DuarteNeural", custom_pronunciation_dict=None, **kwargs):
        from anita.pronunciation import normalize_for_tts

        tts_payloads.append(normalize_for_tts(text, voice=voice))
        Path(output_path).write_bytes(b"MP3" * 100)
        return Path(output_path), 2.0

    batch_cmds: list[list[str]] = []

    def fake_export_pdf(pdf_path, output_dir, expected_count, **kwargs):
        Path(output_dir).mkdir(parents=True, exist_ok=True)
        for i in range(1, expected_count + 1):
            (Path(output_dir) / f"{i}.png").write_bytes(b"PNG" * 400)
        return True

    def fake_subprocess_run(cmd, check=False, **kwargs):
        batch_cmds.append([str(c) for c in cmd])
        if any("sadtalker_batch.py" in str(c) for c in cmd):
            out_idx = cmd.index("--output-dir") + 1
            out_d = Path(cmd[out_idx])
            out_d.mkdir(parents=True, exist_ok=True)
            (out_d / "avatar_001.mp4").write_bytes(b"MP4" * 2500)

        class Res:
            returncode = 0

        return Res()

    def fake_compose(slide_image, audio_path, output_segment_path, **kwargs):
        Path(output_segment_path).write_bytes(b"SEG" * 500)
        return Path(output_segment_path)

    def fake_concat(segment_paths, output_file, subtitles_srt=None):
        Path(output_file).write_bytes(b"FINAL" * 500)
        return Path(output_file)

    monkeypatch.setattr(pipeline_mod, "generate_tts", fake_generate_tts)
    monkeypatch.setattr(pipeline_mod, "export_pdf_slides", fake_export_pdf)
    monkeypatch.setattr(pipeline_mod.subprocess, "run", fake_subprocess_run)
    monkeypatch.setattr(pipeline_mod, "compose_slide_segment", fake_compose)
    monkeypatch.setattr(pipeline_mod, "concat_video_segments", fake_concat)

    pipeline_mod.build_lecture_pipeline(
        md_path=md,
        photo_path=photo,
        output_path=out_mp4,
        avatar_mode="lipsync",
        default_voice="pt-PT-RaquelNeural",
        temp_dir=work_dir,
    )

    # Verifica parâmetros SadTalker batch
    assert len(batch_cmds) == 1
    cmd_str = " ".join(batch_cmds[0])
    assert "--size 256" in cmd_str
    assert "--preprocess extfull" in cmd_str
    assert "--batch-size 8" in cmd_str

    # TTS recebeu pronúncia fonética; SRT preservou grafia original!
    assert "páipe-láine" in tts_payloads[0]
    assert "Ráguingue Feice" in tts_payloads[0]

    srt_content = out_mp4.with_suffix(".srt").read_text(encoding="utf-8")
    assert "Testar pipeline com Hugging Face e NER." in srt_content
    assert "páipe-láine" not in srt_content
    assert "Ráguingue Feice" not in srt_content
