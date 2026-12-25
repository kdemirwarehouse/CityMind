"""Depodaki README GIF'leri istenen sınırlarda ve README'de kullanılıyor."""

from pathlib import Path

import pytest

Image = pytest.importorskip("PIL.Image")

ROOT = Path(__file__).resolve().parents[1]
GIFS = ("gif-tekrar-oynatma", "gif-isik", "gif-ambulans", "gif-ring")


@pytest.mark.parametrize("name", GIFS)
def test_gif_limits_and_readme(name):
    path = ROOT / "docs" / "images" / f"{name}.gif"
    assert path.stat().st_size <= 5 * 1024 * 1024
    with Image.open(path) as image:
        milliseconds = 0
        for index in range(image.n_frames):
            image.seek(index)
            milliseconds += image.info["duration"]
    assert 8000 <= milliseconds <= 15000
    assert f"docs/images/{name}.gif" in (ROOT / "README.md").read_text(encoding="utf-8")
