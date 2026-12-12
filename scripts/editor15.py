"""Measure offscreen editor responsiveness on 100 slides with 178 layers each."""

from slidestudio.offline import offline

offline()
from slidestudio.studio import Studio, QApplication
from slidestudio import domain
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from statistics import median
from resource import getrusage, RUSAGE_SELF

app = QApplication([])
w = Studio()
w.resize(1440, 900)
w.show()
data = domain.project()
data["slides"] = []
for i in range(100):
    s = dict(domain.slide(), title=f"Lecture {i + 1}", frames=2160)
    s["layers"] = [
        dict(domain.layer(text=f"Build {j + 1}"), start=j * 12, length=12)
        for j in range(178)
    ]
    data["slides"].append(s)
with TemporaryDirectory() as folder:
    start = perf_counter()
    w.reset(data, Path(folder), True)
    app.processEvents()
    print("Load seconds", perf_counter() - start, flush=True)
    times = []
    for i in range(100):
        start = perf_counter()
        w.nav.setCurrentRow(i)
        w.seek(i * 13)
        app.processEvents()
        assert w.i == i and w.t == i * 13
        times.append((perf_counter() - start) * 1000)
    print("Slide switch and seek ms", median(times), sorted(times)[94], flush=True)
    times = []
    for t in range(0, 2150, 10):
        start = perf_counter()
        w.seek(t)
        app.processEvents()
        assert w.t == t
        times.append((perf_counter() - start) * 1000)
    print("Seek ms", median(times), sorted(times)[203], flush=True)
    for j in range(4):
        w.before()
        w.s["title"] = str(j)
    assert len(w.undo_stack) == 2
    w.history(False)
    assert w.s["title"] == "2"
    w.history(True)
    assert w.s["title"] == "3"
    print("Peak process RSS KiB", getrusage(RUSAGE_SELF).ru_maxrss, flush=True)
    w.dirty = False
    w.close()
