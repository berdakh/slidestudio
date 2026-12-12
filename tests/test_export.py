from slidestudio.export import export
from slidestudio.domain import project, slide
from slidestudio.media import Decoder, probe
import pytest


def test_order(qapp, tmp_path):
    d = project()
    d["slides"] = []
    for color in ["#ff0000", "#00ff00", "#0000ff"]:
        d["slides"].append(dict(slide(), bg=color, frames=10))
    path = tmp_path / "lecture.mp4"
    export(d, tmp_path, path, 720)
    assert probe(path)["frames"] == 30
    decode = Decoder()
    for i in range(3):
        assert decode(path, 10 * i + 4).pixelColor(20, 20).getRgb()[i] > 240
    with pytest.raises(FileExistsError):
        export(d, tmp_path, path)
    with pytest.raises(RuntimeError):
        export(d, tmp_path, tmp_path / "cancel.mp4", cancel=lambda: True)
    assert not (tmp_path / "cancel.mp4").exists()
