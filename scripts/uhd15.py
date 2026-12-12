"""Export and decode the animated first slide of the supplied signal example."""

from slidestudio.offline import offline

offline()
from pathlib import Path
import json, subprocess, sys, time
from PySide6.QtWidgets import QApplication
from slidestudio import persistence as db
from slidestudio.export import export

app = QApplication([])
root = Path("signal-example")
d = db.read(root / "manifest.json")
d["slides"] = d["slides"][:1]
out = Path(sys.argv[1]).resolve()
start = time.monotonic()
export(d, root, out, 2160, status=print)
v, a = json.loads(
    subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(out)]
    )
)["streams"][:2]
frames = d["slides"][0]["frames"]
assert (v["width"], v["height"], int(v["nb_frames"]), v["avg_frame_rate"]) == (
    3840,
    2160,
    frames,
    "30/1",
)
assert a["codec_type"] == "audio" and abs(float(a["duration"]) - frames / 30) < 0.034
subprocess.run(
    ["ffmpeg", "-v", "error", "-xerror", "-i", str(out), "-f", "null", "-"], check=True
)
print(
    "Decoded",
    frames,
    "frames",
    a["duration"],
    "seconds with audio in",
    time.monotonic() - start,
)
