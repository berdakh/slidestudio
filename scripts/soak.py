"""Real-time synthetic capture check. Does not open any hardware."""

from pathlib import Path
import tempfile, time
from slidestudio.capture import Session
from slidestudio.media import probe

with tempfile.TemporaryDirectory() as folder:
    s = Session(Path(folder))
    try:
        for kind, src in [
            ("Screen", "testsrc2=size=640x360:rate=30"),
            ("Camera", "testsrc2=size=320x180:rate=30"),
            ("Audio", "sine=frequency=440:sample_rate=48000"),
        ]:
            s.start(kind, ["-re", "-f", "lavfi", "-i", src])
        time.sleep(180)
    finally:
        s.stop()
    ends = []
    for kind, p, path, start in s.jobs:
        assert p.wait(timeout=15) == 0, path.with_suffix(".log").read_text()
        frames = probe(path)["frames"]
        print(kind, start, frames)
        ends.append(start + frames)
    print("End spread in frames:", max(ends) - min(ends))
    assert all(abs(x - 5400) < 30 for x in ends)
    assert max(ends) - min(ends) <= 6
