from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PySide6.QtWidgets import QMessageBox

from slidestudio import models, setup_ui
from slidestudio import setup_engine as engine
from slidestudio.studio import Studio


@pytest.fixture
def system(monkeypatch, tmp_path):
    fake = SimpleNamespace()
    for name in ("hardware", "system_install", "install_python", "inference"):
        check = Mock()
        setattr(fake, name, check)
        monkeypatch.setattr(engine, name, check)
    fake.fetch = Mock()
    monkeypatch.setattr(models, "fetch", fake.fetch)
    monkeypatch.setattr(models, "root", tmp_path)
    monkeypatch.setattr(engine, "missing_system", list)
    monkeypatch.setattr(engine, "missing_python", lambda pins: [])
    monkeypatch.setattr(
        engine.subprocess, "run", Mock(return_value=SimpleNamespace(returncode=0))
    )
    return fake


def test_scan_read_only(system, tmp_path):
    assert engine.run("scan", tmp_path / "stop") == 0
    system.hardware.assert_called_once()
    for f in (
        system.system_install,
        system.install_python,
        system.fetch,
        system.inference,
    ):
        f.assert_not_called()


@pytest.mark.parametrize("mode", ["install", "test"])
def test_run(system, tmp_path, mode):
    assert engine.run(mode, tmp_path / "stop") == 0
    assert [c.args[0] for c in system.inference.call_args_list] == [
        "Runtime",
        *engine.ORDER,
    ]
    assert {c.args[0] for c in system.fetch.call_args_list} == set(models.GROUPS)
    assert all(
        c.kwargs["verify"] == (mode == "test") for c in system.fetch.call_args_list
    )
    system.install_python.assert_not_called()
    system.system_install.assert_not_called()


def test_missing(system, monkeypatch, tmp_path):
    monkeypatch.setattr(
        engine,
        "missing_system",
        Mock(side_effect=[["pciutils", "pkg-config"], ["pciutils"]]),
    )
    monkeypatch.setattr(engine, "missing_python", lambda pins: list(pins))
    assert engine.run("install", tmp_path / "stop", ["pkg-config"]) == 1
    system.system_install.assert_called_once_with(["pkg-config"])
    assert [c.args[0] for c in system.install_python.call_args_list] == [
        models.AI_PACKAGES,
        engine.MANIM,
    ]


def test_reject_unlisted():
    with pytest.raises(ValueError):
        engine.system_install(["--other"])


def test_checksum_failure_keeps_going(system, tmp_path):
    system.fetch.side_effect = [
        ValueError("Checksum mismatch"),
        None,
        None,
        None,
        None,
        None,
    ]
    assert engine.run("install", tmp_path / "stop") == 1
    names = [c.args[0] for c in system.inference.call_args_list]
    assert "Kokoro" not in names and "Manim" in names


def test_cancel(system, tmp_path):
    stop = tmp_path / "stop"
    stop.touch()
    with pytest.raises(InterruptedError):
        engine.run("test", stop)
    system.fetch.assert_not_called()


def test_sysfs(tmp_path, monkeypatch):
    monkeypatch.setattr(engine.shutil, "which", lambda _: None)
    dev = tmp_path / "renderD128" / "device"
    dev.mkdir(parents=True)
    (dev / "vendor").write_text("0x8086")
    (dev / "device").write_text("0x1234")
    (dev / "driver").symlink_to("i915")
    assert engine.adapters(tmp_path) == ["Intel 0x1234 • i915 • renderD128"]


def test_settings(qtbot, monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    w = Studio()
    qtbot.addWidget(w)
    assert "Settings" in [a.text() for a in w.menuBar().actions()]
    dialog = setup_ui.Setup(w)
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitUntil(lambda: dialog.actions[0].isEnabled(), timeout=60000)
    assert "Kokoro" in dialog.log.toPlainText()
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.No)
    dialog.launch("install")
    assert dialog.mode == "scan"
    dialog.reject()
    w.confirm = lambda: True
