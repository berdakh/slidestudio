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


def test_progress(qtbot, monkeypatch):
    import json
    import time

    monkeypatch.setattr(setup_ui.QProcess, "start", lambda *a: None)
    panel = setup_ui.Setup(None)
    qtbot.addWidget(panel)
    panel.consume("› Qwen3 VL files\n".encode())
    raw = (
        engine.PROGRESS
        + json.dumps(["Downloading", "writer/qwen.gguf", 1, 3, 1000000, 4000000])
        + "\n"
    ).encode()
    panel.consume(raw[:20])
    panel.consume(raw[20:])
    panel.start_file = time.monotonic() - 5
    panel.tick()
    assert panel.progress.value() == 250
    assert "File ETA" in panel.stats.text()
    assert "Qwen3 VL" in panel.activity.text()
    assert "PROGRESS" not in panel.log.toPlainText()
    panel.last_change -= 20
    panel.tick()
    assert "No new data" in panel.stats.text() and "ETA" not in panel.stats.text()
    panel.transfer("Downloading", "writer/qwen.gguf", 1, 3, 1100000, 0)
    assert panel.progress.maximum() == 0 and "ETA" not in panel.stats.text()
    panel.transfer("Verifying", "writer/qwen.gguf", 1, 3, 0, 0)
    assert "MiB" not in panel.stats.text()
    panel.finish(0)
    assert not panel.timer.isActive() and panel.progress.isHidden()


def test_transfer_cancel_and_retry(tmp_path, monkeypatch):
    import hashlib
    import io

    stop = tmp_path / "stop"
    monkeypatch.setattr(models, "root", tmp_path)
    monkeypatch.setattr(models.shutil, "which", lambda _: None)
    monkeypatch.setitem(models.GROUPS, "Tiny", ("tiny", "", ["test.bin"], ""))
    payload = b"abc" * 200000
    monkeypatch.setitem(
        models.CATALOG,
        "test.bin",
        ("https://example.invalid", hashlib.sha256(payload).hexdigest()),
    )

    def source(*args, **kwargs):
        stream = io.BytesIO(payload)
        stream.headers = {"Content-Length": str(len(payload))}
        return stream

    monkeypatch.setattr(models.urllib.request, "urlopen", source)

    def cancel(stage, file, index, count, done, total):
        if done:
            stop.touch()

    with pytest.raises(InterruptedError):
        models.fetch("Tiny", stop=stop, progress=cancel)
    assert list(tmp_path.iterdir()) == [stop]
    stop.unlink()
    events = []
    models.fetch("Tiny", stop=stop, progress=lambda *args: events.append(args))
    assert events[-2][-2:] == (len(payload), len(payload))
    assert events[-1][0] == "Verifying"
    assert (tmp_path / "test.bin").read_bytes() == payload


def test_curl_transfer(tmp_path, monkeypatch):
    headers = tmp_path / "headers"
    headers.write_bytes(
        b"HTTP/1.1 302 Found\r\nContent-Length: 1\r\n\r\nHTTP/2 200\r\n"
    )
    assert models.response_size(headers) == 0
    headers.write_bytes(
        b"HTTP/2 302\r\nx-linked-size: 7\r\n\r\nHTTP/2 200\r\ntransfer-encoding: chunked\r\n"
    )
    assert models.response_size(headers) == 7
    fake = tmp_path / "curl"
    fake.write_text("""#!/bin/sh
while [ "$#" -gt 0 ]; do
    case "$1" in
        --dump-header) shift; printf 'HTTP/2 200\\r\\ncontent-length: 6\\r\\n\\r\\n' > "$1" ;;
        -o) shift; printf abc > "$1"; sleep 1; printf def >> "$1" ;;
    esac
    shift
done
""")
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin")
    out = tmp_path / "part"
    events = []
    models.download("https://example.invalid", out, lambda *args: events.append(args))
    assert (3, 6) in events and events[-1] == (6, 6)
    assert out.read_bytes() == b"abcdef"


def test_manim_uses_system_build_tools(tmp_path, monkeypatch):
    monkeypatch.setattr(engine.sys, "prefix", str(tmp_path))
    monkeypatch.setattr(engine.metadata, "version", lambda name: "1")
    monkeypatch.setattr(engine.os, "access", lambda path, mode: True)
    monkeypatch.setattr(
        engine.sysconfig,
        "get_config_var",
        lambda name: (
            "clang -pthread -shared" if name.startswith("LD") else "clang -pthread"
        ),
    )
    monkeypatch.setenv("CC", "clang")
    run = Mock()
    monkeypatch.setattr(engine.subprocess, "run", run)
    engine.install_python(engine.MANIM)
    env = run.call_args.kwargs["env"]
    assert env["CC"] == "/usr/bin/gcc -pthread"
    assert env["CXX"] == "/usr/bin/g++ -pthread"
    assert env["LDSHARED"] == "/usr/bin/gcc -pthread -shared"
    assert env["LDCXXSHARED"] == "/usr/bin/g++ -pthread -shared"
    assert engine.os.environ["CC"] == "clang"
