from pathlib import Path
from copy import deepcopy
import os, subprocess, zipfile, wave
import pytest
from PySide6.QtWidgets import QDialog, QTreeWidget
from PySide6.QtCore import QTimer, Qt
from slidestudio import (
    domain,
    course,
    director,
    finishing,
    finishing_ui,
    ai_studio,
    media,
    ai,
    welcome,
)
from slidestudio.studio import Studio
from slidestudio.ink import annotation


def test_camera():
    laser = dict(annotation("Laser", 10, 200, 300), auto=True, length=40)
    s = dict(domain.slide(), layers=[laser])
    director.direct(s)
    for t in (9, 10, 49, 50):
        assert director.camera(s, t) == (1, 0, 0)
    z, x, y = director.camera(s, 25)
    assert z > 1 and abs(200 * z + x - 200) < 0.001 and abs(300 * z + y - 300) < 0.001


def test_edit_undo(qtbot):
    w = Studio()
    qtbot.addWidget(w)
    w.s["frames"] = 300
    w.layers[0].update(kind="Audio", offset=7)
    original = deepcopy(w.s)

    def check():
        from PySide6.QtWidgets import QApplication

        dialog = QApplication.activeModalWidget()
        tree = dialog.findChild(QTreeWidget)
        for i in range(2):
            tree.topLevelItem(i).setCheckState(0, Qt.Checked)
        dialog.accept()

    QTimer.singleShot(50, check)
    finishing_ui.review(w, w.layers[0], [[20, 40, "first"], [80, 90, "second"]])
    assert w.s["frames"] == 270 and w.layers[-1]["offset"] == 97
    w.history(False)
    assert w.s == original
    w.dirty = False


def test_atomic_cut():
    s = dict(domain.slide(), layers=[dict(domain.layer(), locked=True)])
    with pytest.raises(ValueError):
        finishing.cut(s, [(30, 50)])
    assert s["frames"] == 300
    s["layers"][0]["locked"] = False
    assert finishing.cut(s, [(30, 50), (40, 60)])["frames"] == 270


@pytest.mark.parametrize(
    "name", ["EEG alpha burst", "Event-related potential", "Frequency response"]
)
def test_anim(name):
    label, layers = course.diagram(name, 120)
    assert (
        label == name
        and len(layers[-1]["points"]) == 481
        and layers[-1]["points"][-1][0] < 120
    )


@pytest.mark.parametrize("name", ["Neuroscience", "Engineering"])
def test_templates(qtbot, name):
    w = Studio()
    qtbot.addWidget(w)
    w.confirm = lambda: True
    welcome.template(w, False, name)
    assert len(w.slides) == 4 and w.data["title"] == name
    w.dirty = False


def test_audio(tmp_path):
    path = tmp_path / "test.wav"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "sine=d=3",
            "-af",
            "volume=0:enable='between(t,1,2)'",
            str(path),
        ],
        check=True,
    )
    segments = finishing.pauses(path, 0, 90)
    assert len(segments) == 1 and 30 <= segments[0][0] < segments[0][1] <= 61
    assert finishing.enhance(tmp_path, path, 0, 90)["frames"] == 90


@pytest.mark.skipif(os.getenv("TEST_AI") != "1", reason="MODNet")
def test_presenter(tmp_path):
    import matplotlib

    path = tmp_path / "input.mp4"
    image = Path(matplotlib.get_data_path()) / "sample_data/grace_hopper.jpg"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-loop",
            "1",
            "-i",
            str(image),
            "-f",
            "lavfi",
            "-i",
            "sine=d=1",
            "-t",
            "1",
            "-r",
            "30",
            "-pix_fmt",
            "yuv420p",
            str(path),
        ],
        check=True,
    )
    meta = finishing.presenter(tmp_path, path, 3, 10)
    assert meta["audio"] and meta["frames"] == 10
    decoder = media.Decoder()
    im = decoder(tmp_path / "presenter.mkv", 2)
    decoder.clear()
    assert im.pixelColor(192, 192).alpha() > 160 and im.pixelColor(0, 0).alpha() < 60


@pytest.mark.skipif(os.getenv("TEST_AI") != "1", reason="Local models")
def test_full_delivery(tmp_path, qtbot):
    w = Studio()
    qtbot.addWidget(w)
    w.layers[0]["text"] = "Electrical activity"
    w.s["notes"] = "Electrical activity [pause 0.3] is measured with **electrodes**."
    d = ai_studio.StudioDialog(w)
    qtbot.addWidget(d)
    d.output.setText(str(tmp_path))
    d.zoom.setChecked(True)
    d.moodle.setChecked(True)
    d.quality.setCurrentIndex(1)
    d.build()
    assert d.results and "error" not in d.results[0], d.results
    root = Path(d.results[0]["path"])
    assert "**" not in (root / "transcript.txt").read_text()
    assert "electrodes" in (root / "transcript.txt").read_text()
    with zipfile.ZipFile(root / "Moodle-SCORM.zip") as z:
        assert z.testzip() is None and "imsmanifest.xml" in z.namelist()
        assert (
            "lesson-001/lecture.vtt" in z.namelist()
            and "scripts.txt" not in z.namelist()
        )
