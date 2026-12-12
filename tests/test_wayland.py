import os, asyncio, subprocess, time
from types import SimpleNamespace
import pytest
from dbus_next import MessageType, Variant
from slidestudio import capture, wayland as wl, media


class Bus:
    unique_name = ":1.543"

    def __init__(self, deny="", serial=True):
        self.deny = deny
        self.serial = serial
        self.calls = []
        self.disconnected = False

    def add_message_handler(self, handler):
        self.receive = handler

    def disconnect(self):
        self.disconnected = True

    async def call(self, m):
        self.calls.append(m.member)
        m._marshall(negotiate_unix_fd=True)
        reply = SimpleNamespace(
            sender=":1.23", message_type=MessageType.METHOD_RETURN, body=[]
        )
        if m.member == "GetAll":
            reply.body = [
                {
                    "AvailableSourceTypes": Variant("u", 3),
                    "AvailableCursorModes": Variant("u", 3),
                }
            ]
        elif m.member in ("CreateSession", "SelectSources", "Start"):
            opts = m.body[-1]
            if m.member == "SelectSources":
                assert opts["types"].value == 3 and opts["cursor_mode"].value == 2
            path = wl.ROOT + "/request/1_543/" + opts["handle_token"].value
            reply.body = [path]
            values = {}
            if m.member == "CreateSession":
                values["session_handle"] = Variant("s", "/example/session")
            if m.member == "Start":
                values["streams"] = Variant(
                    "a(ua{sv})",
                    [
                        [
                            34,
                            {"pipewire-serial": Variant("t", 617)}
                            if self.serial
                            else {},
                        ]
                    ],
                )
            signal = SimpleNamespace(
                sender=":1.23",
                message_type=MessageType.SIGNAL,
                interface=wl.REQ,
                member="Response",
                path=path,
                body=[int(m.member == self.deny), values],
            )
            self.receive(signal)
        elif m.member == "OpenPipeWireRemote":
            reply.unix_fds = [os.open("/dev/null", os.O_RDONLY)]
            reply.body = [0]
        return reply


@pytest.mark.parametrize("serial", [True, False])
def test_portal(serial):
    async def exercise():
        bus = Bus(serial=serial)
        portal = wl.Portal(bus)
        source = await portal.open()
        assert ("target-object=617" if serial else "path=34") in source
        assert bus.calls == [
            "GetAll",
            "CreateSession",
            "SelectSources",
            "Start",
            "OpenPipeWireRemote",
        ]
        fd = portal.fd
        assert "fd=" + str(fd) in source
        await portal.close()
        assert bus.disconnected and bus.calls[-1] == "Close"
        with pytest.raises(OSError):
            os.fstat(fd)

    asyncio.run(exercise())


@pytest.mark.parametrize("step", ["CreateSession", "SelectSources", "Start"])
def test_denial(step):
    async def exercise():
        bus = Bus(step)
        portal = wl.Portal(bus)
        with pytest.raises(PermissionError):
            await portal.open()
        await portal.close()
        assert bus.disconnected and "OpenPipeWireRemote" not in bus.calls

    asyncio.run(exercise())


def test_wayland_no_xwayland(monkeypatch):
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-test")
    monkeypatch.setenv("DISPLAY", ":2")
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", "test")
    monkeypatch.setattr(wl, "missing", lambda: [])
    assert list(capture.devices("640x360")["Screen"].values()) == ["portal"]
    monkeypatch.setattr(wl, "missing", lambda: ["pipewiresrc"])
    assert not capture.devices("640x360")["Screen"]


def test_x11(monkeypatch):
    monkeypatch.setenv("DISPLAY", ":9")
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.setenv("XDG_SESSION_TYPE", "x11")
    sources = capture.devices("640x360")["Screen"]
    assert "x11grab" in list(sources.values())[0]


@pytest.mark.skipif(bool(wl.missing()), reason="GStreamer PipeWire stack unavailable")
def test_media_pipeline(tmp_path):
    proc = subprocess.Popen(
        wl.pipeline(
            ["videotestsrc", "is-live=true", "!", "video/x-raw,width=320,height=180"]
        ),
        cwd=tmp_path,
    )
    try:
        time.sleep(1.6)
    finally:
        wl.finish(proc)
    path = tmp_path / "Screen.mkv"
    meta = media.probe(path)
    assert meta["width"] == 320 and meta["frames"] >= 12
    assert not media.Decoder()(path, 6).isNull()


def test_permission_cancel(tmp_path, monkeypatch):
    class Waiting(Bus):
        async def call(self, m):
            reply = await super().call(m)
            return reply

    async def exercise():
        bus = Waiting()
        portal = wl.Portal(bus)
        handler = bus.receive
        bus.receive = lambda message: None
        task = asyncio.create_task(portal.open())
        for i in range(25):
            await asyncio.sleep(0.005)
            if "CreateSession" in bus.calls:
                break
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert "Close" in bus.calls and not portal.waiters
        await portal.close()

    asyncio.run(exercise())


def test_live_check_unavailable(monkeypatch):
    from types import SimpleNamespace

    errors = []
    monkeypatch.setattr(capture, "is_wayland", lambda: False)
    capture.check_wayland(SimpleNamespace(error=errors.append))
    assert "Wayland desktop" in errors[0]


@pytest.mark.skipif(bool(wl.missing()), reason="Requires GStreamer")
def test_pipeline_handshake(tmp_path, monkeypatch):
    class TestPortal:
        def __init__(self, bus):
            self.fd = os.open("/dev/null", os.O_RDONLY)
            self.closed = False

        async def open(self):
            return ["videotestsrc", "is-live=true"]

        async def close(self):
            os.close(self.fd)
            self.closed = True

    class TestBus:
        def __init__(self, **kwargs):
            pass

        async def connect(self):
            return self

    monkeypatch.setattr(wl, "MessageBus", TestBus)
    monkeypatch.setattr(wl, "Portal", TestPortal)

    async def exercise():
        task = asyncio.create_task(wl.run(tmp_path))
        await asyncio.sleep(0.18)
        assert (tmp_path / "ready").exists() and not (tmp_path / "Screen.mkv").exists()
        (tmp_path / "go").touch()
        await asyncio.sleep(1.25)
        (tmp_path / "stop").touch()
        await asyncio.wait_for(task, 12)

    asyncio.run(exercise())
    assert media.probe(tmp_path / "Screen.mkv")["frames"] > 10


def test_desktop_check_with_synthetic_video(qtbot, monkeypatch):
    from slidestudio.studio import Studio
    from PySide6.QtWidgets import QMessageBox

    w = Studio()
    qtbot.addWidget(w)
    w.error = lambda message: pytest.fail(message)
    reports = []
    paths = []

    def synthetic(take):
        paths.append(take.folder)
        take.start("Screen", ["-re", "-f", "lavfi", "-i", "testsrc2=s=320x180:r=30"])
        (take.folder / "ready").touch()

    monkeypatch.setattr(capture, "is_wayland", lambda: True)
    monkeypatch.setattr(wl, "missing", lambda: [])
    monkeypatch.setattr(capture.Session, "portal", synthetic)
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.No)
    capture.check_wayland(w)
    assert not paths
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.Yes)
    monkeypatch.setattr(
        QMessageBox, "information", lambda *args: reports.append(args[-1])
    )
    capture.check_wayland(w)
    assert reports and "320 × 180" in reports[0]
    assert not paths[0].exists() and not w.dirty
