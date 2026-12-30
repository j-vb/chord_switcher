"""Checks that the logo stays sharp: every pixel of the drawing is one flat square, also in the sizes Windows uses."""
from pathlib import Path

from PIL import Image

ASSETS = Path(__file__).resolve().parent.parent / "src" / "assets"


def enlarged(image, grid):
    return image.resize((grid, grid), Image.Resampling.NEAREST).resize(image.size, Image.Resampling.NEAREST)


def test_logo_is_sharp():
    logo = Image.open(ASSETS / "logo.png").convert("RGBA")
    assert logo.size == (1024, 1024)
    assert enlarged(logo, 32).tobytes() == logo.tobytes()
    assert logo.getpixel((0, 0))[3] == 0  # Rounded corners


def test_windows_icon_has_every_size():
    icon = Image.open(ASSETS / "logo.ico")
    assert icon.info["sizes"] == {(n, n) for n in (16, 32, 48, 64, 128, 256)}
    for size in icon.info["sizes"]:
        image = icon.ico.getimage(size).convert("RGBA")
        assert enlarged(image, 16 if size[0] in (16, 48) else 32).tobytes() == image.tobytes()
