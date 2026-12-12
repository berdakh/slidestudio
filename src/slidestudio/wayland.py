"""One consent-scoped ScreenCast session per recording segment."""

import asyncio, os, signal, sys, subprocess, shutil, uuid
from pathlib import Path
from dbus_next import Message, MessageType, Variant
from dbus_next.aio import MessageBus

DEST = "org.freedesktop.portal.Desktop"
ROOT = "/org/freedesktop/portal/desktop"
CAST = "org.freedesktop.portal.ScreenCast"
REQ = "org.freedesktop.portal.Request"
SESSION = "org.freedesktop.portal.Session"


def missing():
    tools = ["gst-launch-1.0", "gst-inspect-1.0"]
    absent = [tool for tool in tools if not shutil.which(tool)]
    if absent:
        return absent
    for element in (
        "pipewiresrc",
        "videoconvert",
        "videorate",
        "vp8enc",
        "matroskamux",
    ):
        try:
            if subprocess.run(
                ["gst-inspect-1.0", element], capture_output=True, timeout=5
            ).returncode:
                absent.append(element)
        except (OSError, subprocess.TimeoutExpired):
            absent.append(element)
    return absent


def pipeline(source):
    return [
        "gst-launch-1.0",
        "-q",
        "-e",
        *source,
        "!",
        "queue",
        "max-size-buffers=4",
        "leaky=downstream",
        "!",
        "videoconvert",
        "!",
        "videorate",
        "!",
        "video/x-raw,format=I420,framerate=30/1",
        "!",
        "vp8enc",
        "deadline=1",
        "cpu-used=8",
        "threads=4",
        "target-bitrate=6000000",
        "keyframe-max-dist=60",
        "!",
        "matroskamux",
        "!",
        "filesink",
        "location=Screen.mkv",
    ]


class Portal:
    def __init__(self, bus):
        self.bus = bus
        self.session = None
        self.fd = None
        self.closed = False
        self.waiters = {}
        self.owner = None
        bus.add_message_handler(self.receive)

    def receive(self, m):
        if (
            m.message_type != MessageType.SIGNAL
            or not self.owner
            or m.sender != self.owner
        ):
            return
        if m.interface == SESSION and m.member == "Closed" and m.path == self.session:
            self.closed = True
        if m.interface == REQ and m.member == "Response":
            waiter = self.waiters.get(m.path)
            if waiter and not waiter.done():
                waiter.set_result(m.body)

    async def call(self, member, sig="", body=None, path=ROOT, interface=CAST):
        msg = Message(
            destination=DEST,
            path=path,
            interface=interface,
            member=member,
            signature=sig,
            body=body or [],
        )
        result = await asyncio.wait_for(self.bus.call(msg), 15)
        if result.message_type == MessageType.ERROR:
            raise RuntimeError(
                str(result.body[0] if result.body else result.error_name)
            )
        if self.owner and self.owner != result.sender:
            raise RuntimeError("Desktop portal restarted")
        self.owner = result.sender
        return result

    async def request(self, method, sig, args, opts):
        token = "studio" + uuid.uuid4().hex
        opts["handle_token"] = Variant("s", token)
        path = (
            ROOT
            + "/request/"
            + self.bus.unique_name[1:].replace(".", "_")
            + "/"
            + token
        )
        future = asyncio.get_running_loop().create_future()
        self.waiters[path] = future
        try:
            reply = await self.call(method, sig, args + [opts])
            if reply.body[0] != path:
                self.waiters.pop(path)
                path = reply.body[0]
                self.waiters[path] = future
            try:
                code, result = await asyncio.wait_for(future, 120)
            except (asyncio.CancelledError, asyncio.TimeoutError):
                await self.call("Close", path=path, interface=REQ)
                raise
            if code:
                raise PermissionError(
                    "Screen sharing cancelled or denied"
                    if code == 1
                    else "Screen sharing failed in desktop portal"
                )
            return result
        finally:
            self.waiters.pop(path, None)

    async def open(self):
        props = (
            await self.call(
                "GetAll", "s", [CAST], interface="org.freedesktop.DBus.Properties"
            )
        ).body[0]
        mask = props.get("AvailableSourceTypes", Variant("u", 1)).value & 3
        if not mask:
            raise RuntimeError("Portal offers no screen or window sources")
        opts = {"types": Variant("u", mask), "multiple": Variant("b", False)}
        if props.get("AvailableCursorModes", Variant("u", 0)).value & 2:
            opts["cursor_mode"] = Variant("u", 2)
        result = await self.request(
            "CreateSession",
            "a{sv}",
            [],
            {"session_handle_token": Variant("s", "studio" + uuid.uuid4().hex)},
        )
        self.session = result["session_handle"].value
        await self.request("SelectSources", "oa{sv}", [self.session], opts)
        result = await self.request("Start", "osa{sv}", [self.session, ""], {})
        streams = result["streams"].value
        if len(streams) != 1:
            raise RuntimeError("Choose exactly one source")
        node, properties = streams[0]
        reply = await self.call("OpenPipeWireRemote", "oa{sv}", [self.session, {}])
        self.fd = reply.unix_fds[reply.body[0]]
        serial = properties.get("pipewire-serial")
        target = f"target-object={int(serial.value)}" if serial else f"path={int(node)}"
        source = ["pipewiresrc", f"fd={self.fd}", target, "do-timestamp=true"]
        if shutil.which("gst-inspect-1.0"):
            info = subprocess.check_output(
                ["gst-inspect-1.0", "pipewiresrc"], text=True, timeout=5
            )
            if "keepalive-time" in info:
                source.append("keepalive-time=100")
        return source

    async def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None
        if self.session and not self.closed:
            try:
                await self.call("Close", path=self.session, interface=SESSION)
            except Exception:
                pass
        self.closed = True
        self.bus.disconnect()


def finish(p):
    if p.poll() is None:
        p.send_signal(signal.SIGINT)
        try:
            p.wait(timeout=8)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
            raise RuntimeError("Screen capture did not finalize")
    if p.returncode:
        raise RuntimeError("GStreamer capture failed. See Screen.log")


async def run(folder):
    parent = os.getppid()

    def stop_requested():
        return os.getppid() != parent or (folder / "stop").exists()

    bus = await MessageBus(negotiate_unix_fd=True).connect()
    portal = Portal(bus)
    proc = None
    try:
        task = asyncio.create_task(portal.open())
        while not task.done():
            if stop_requested():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
                return
            await asyncio.sleep(0.05)
        source = await task
        (folder / "ready").touch()
        while not (folder / "go").exists():
            if stop_requested() or portal.closed:
                return
            await asyncio.sleep(0.025)
        if stop_requested() or portal.closed:
            return
        proc = subprocess.Popen(
            pipeline(source),
            cwd=folder,
            pass_fds=(portal.fd,),
            stdin=subprocess.DEVNULL,
        )
        while not stop_requested():
            if portal.closed or proc.poll() is not None:
                raise RuntimeError("Desktop stopped screen sharing")
            await asyncio.sleep(0.05)
    finally:
        try:
            if proc:
                finish(proc)
        finally:
            await portal.close()


if __name__ == "__main__":
    try:
        asyncio.run(run(Path(sys.argv[1]).resolve()))
    except Exception as e:
        print("Wayland:", str(e) or type(e).__name__, file=sys.stderr)
        sys.exit(1)
