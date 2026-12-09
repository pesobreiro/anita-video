"""
Testes unitários para o módulo de avatar e lip-sync.
"""

from pathlib import Path
from anita.avatar import create_circular_avatar_badge, generate_avatar_clip
from anita.tts import create_silence_audio


def test_circular_badge_creation(tmp_path: Path):
    from PIL import Image

    # Cria imagem de teste
    test_photo = tmp_path / "test_face.png"
    Image.new("RGB", (200, 200), color=(100, 150, 200)).save(test_photo)

    badge_path = tmp_path / "badge.png"
    create_circular_avatar_badge(test_photo, badge_path, diameter=100, border_width=2)

    assert badge_path.exists()
    img = Image.open(badge_path)
    assert img.size == (104, 104)
    assert img.mode == "RGBA"


def test_avatar_clip_generation(tmp_path: Path):
    prof_img = Path(__file__).resolve().parent.parent / "examples" / "demo_aula" / "professora.png"
    test_audio = tmp_path / "test_audio.mp3"
    create_silence_audio(test_audio, duration_seconds=1.0)

    out_clip = tmp_path / "avatar_clip"

    # Teste de modo fast-static
    res_path = generate_avatar_clip(
        photo_path=prof_img if prof_img.exists() else tmp_path / "test_face.png",
        audio_path=test_audio,
        output_clip_path=out_clip,
        duration=1.0,
        mode="fast-static",
    )

    assert res_path.exists()
    assert res_path.suffix.lower() == ".png"
