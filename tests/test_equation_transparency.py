import os

import pytest
from PIL import Image
from PySide6.QtGui import QImage

from slidestudio import domain, media, persistence, render, slide_io, tools
from slidestudio.export import export


@pytest.mark.parametrize("mode", ["math", "latex"])
def test_equation_on_colored_slides(mode, tmp_path, qapp):
    if mode == "latex" and not os.getenv("TEST_LATEX"):
        pytest.skip("Optional TeX Live")
    formula = r"E=hf"
    tools.process(mode, tmp_path, formula=formula)
    path = tmp_path / "formula.png"
    with Image.open(path) as png:
        assert png.getchannel("A").getextrema() == (0, 255)
        assert png.getpixel((0, 0))[3] == 0
        size = png.size
    data = domain.project()
    key = persistence.ingest(tmp_path, path, data, {})
    slide = data["slides"][0]
    obj = domain.layer("Image", "Equation")
    obj.update(
        asset=key,
        formula=formula,
        latex=mode == "latex",
        x=300,
        y=300,
        w=size[0],
        h=size[1],
        length=9,
    )
    slide.update(layers=[obj], frames=9)
    for bg, ink in [("#8ff0a4", 0), ("#111526", 255)]:
        slide["bg"] = bg
        out = tmp_path / "result.png"
        slide_io.snapshots(data, tmp_path, out, 0)
        image = QImage(str(out))
        assert image.pixelColor(300, 300).name() == bg
        with Image.open(out) as result:
            assert result.getchannel("R").getextrema()[ink == 255] == ink
    video = tmp_path / "out.mp4"
    export(data, tmp_path, video, 720)
    frame = media.Decoder()(video, 3)
    assert frame.pixelColor(201, 201).red() < 50
    assert any(
        frame.pixelColor(x, y).red() > 200
        for x in range(200, 200 + size[0] * 2 // 3, 2)
        for y in range(200, 200 + size[1] * 2 // 3, 2)
    )


@pytest.mark.parametrize("mode", ["RGB", "RGBA"])
def test_legacy_equations_preserve_source_and_normal_images(mode, tmp_path):
    path = tmp_path / "old.png"
    im = Image.new(mode, (3, 1), "white")
    im.putpixel((1, 0), (128, 128, 128))
    im.putpixel((2, 0), (0, 0, 0))
    im.save(path)
    original = path.read_bytes()
    cache = render.ImageCache()
    for ink in (0, 255):
        result = cache(path, ink)
        assert [result.pixelColor(i, 0).alpha() for i in range(3)] == [0, 127, 255]
        assert result.pixelColor(2, 0).red() == ink
        assert cache(path, ink) is result
    assert cache(path).pixelColor(0, 0).alpha() == 255
    assert path.read_bytes() == original
