"""
Testes da diretiva [clip:...] — slides animados (Manim, HyperFrames, etc.).
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from anita.composer import compose_slide_segment
from anita.parser import SlideNotes, parse_speaker_notes
from anita.pipeline import _resolve_clip

HAS_FFMPEG = shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None


# --------------------------------------------------------------------------- parser


def test_parse_clip_directive_is_extracted_and_not_spoken():
    md = """---
theme: default
---

# Valor-p
<!-- GUIÃO (3–5 min): [clip:animacoes/valor_p.mp4] [sem-avatar] O valor-p é a área na cauda. -->

---

# Slide normal
<!-- GUIÃO: Sem animação. -->
"""
    slides = parse_speaker_notes(md)
    assert slides[0].clip == "animacoes/valor_p.mp4"
    assert slides[0].has_avatar is False
    assert slides[0].speech_text == "O valor-p é a área na cauda."
    assert "clip" not in slides[0].speech_text
    assert slides[1].clip is None


def test_parse_clip_directive_case_insensitive_with_spaces():
    md = "---\n# T\n<!-- GUIÃO: [CLIP: clips/normal.webm] Texto. -->\n"
    slides = parse_speaker_notes(md)
    assert slides[0].clip == "clips/normal.webm"
    assert slides[0].speech_text == "Texto."


# --------------------------------------------------------------------------- pipeline helper


def test_resolve_clip_relative_to_markdown(tmp_path: Path):
    (tmp_path / "animacoes").mkdir()
    clip = tmp_path / "animacoes" / "a.mp4"
    clip.write_bytes(b"x")
    slide = SlideNotes(index=1, title="t", speech_text="", raw_notes="", clip="animacoes/a.mp4")
    assert _resolve_clip(slide, tmp_path) == clip.resolve()


def test_resolve_clip_missing_falls_back_to_none(tmp_path: Path):
    slide = SlideNotes(index=1, title="t", speech_text="", raw_notes="", clip="nao_existe.mp4")
    assert _resolve_clip(slide, tmp_path) is None
    assert _resolve_clip(SlideNotes(1, "t", "", ""), tmp_path) is None


# --------------------------------------------------------------------------- composer (FFmpeg real)


def _run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def _probe(path: Path) -> dict:
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,r_frame_rate,width,height",
         "-of", "json", str(path)],
        check=True, stdout=subprocess.PIPE, text=True,
    )
    return json.loads(res.stdout)


@pytest.fixture
def media(tmp_path: Path):
    if not HAS_FFMPEG:
        pytest.skip("ffmpeg/ffprobe não disponíveis")
    slide = tmp_path / "slide.png"
    clip = tmp_path / "clip.mp4"
    audio_long = tmp_path / "fala_3s.m4a"
    audio_short = tmp_path / "fala_1s.m4a"
    _run(["ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=white:s=1920x1080", "-frames:v", "1", str(slide)])
    # Clip de 2 s a 30 fps (diferente dos 25 fps dos segmentos), com áudio próprio que deve ser ignorado
    _run(["ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc=size=1280x720:rate=30:duration=2",
          "-f", "lavfi", "-i", "sine=frequency=880:duration=2", "-shortest",
          "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(clip)])
    _run(["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=3", "-c:a", "aac", str(audio_long)])
    _run(["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=1", "-c:a", "aac", str(audio_short)])
    return {"slide": slide, "clip": clip, "audio_long": audio_long, "audio_short": audio_short, "dir": tmp_path}


def _check_segment(path: Path, expected_duration: float, w: int = 1920, h: int = 1080):
    info = _probe(path)
    streams = {s["codec_type"]: s for s in info["streams"]}
    assert set(streams) == {"video", "audio"}
    assert streams["video"]["r_frame_rate"] == "25/1"
    assert (streams["video"]["width"], streams["video"]["height"]) == (w, h)
    assert abs(float(info["format"]["duration"]) - expected_duration) < 0.25


def test_clip_shorter_than_speech_freezes_last_frame(media):
    out = media["dir"] / "seg_long.mp4"
    compose_slide_segment(
        slide_image=media["slide"], audio_path=media["audio_long"], output_segment_path=out,
        duration=3.0, use_nvenc=False, clip_video=media["clip"],
    )
    _check_segment(out, 3.0)


def test_clip_longer_than_speech_pads_audio(media):
    out = media["dir"] / "seg_short.mp4"
    compose_slide_segment(
        slide_image=media["slide"], audio_path=media["audio_short"], output_segment_path=out,
        duration=2.0, use_nvenc=False, clip_video=media["clip"],
    )
    _check_segment(out, 2.0)


def test_clip_with_static_avatar_and_vertical_format(media):
    from PIL import Image

    avatar = media["dir"] / "avatar.png"
    Image.new("RGBA", (268, 268), (200, 50, 50, 255)).save(avatar)
    out = media["dir"] / "seg_916.mp4"
    compose_slide_segment(
        slide_image=media["slide"], audio_path=media["audio_long"], output_segment_path=out,
        duration=3.0, avatar_asset=avatar, aspect_ratio="9:16", use_nvenc=False, clip_video=media["clip"],
    )
    _check_segment(out, 3.0, w=1080, h=1920)


def test_missing_clip_keeps_static_slide(media):
    out = media["dir"] / "seg_static.mp4"
    compose_slide_segment(
        slide_image=media["slide"], audio_path=media["audio_long"], output_segment_path=out,
        duration=3.0, use_nvenc=False, clip_video=media["dir"] / "nao_existe.mp4",
    )
    _check_segment(out, 3.0)
