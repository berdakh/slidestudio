"""Build the editable EEG example with installed offline Kokoro weights."""

from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from slidestudio.offline import offline

offline()
from slidestudio import course, lab, domain

base = Path(sys.argv[1]).resolve()
base.mkdir(exist_ok=True)
data = domain.project()
data.update(
    title="Exploring EEG rhythms",
    slides=[lab.create(name, 12) for name in ("Alpha band extraction", "Beta rhythm")],
)
data["slides"][0]["notes"] = (
    "Here is a simulated EEG signal. Its spectrum shows a peak at ten hertz. We keep the 8–12 Hz band. The reconstructed signal shows a clear alpha rhythm."
)
data["slides"][1]["notes"] = (
    "Now look at this faster oscillation. Its spectrum peaks at twenty hertz. A narrow passband isolates this component. Compare the result with the slower alpha rhythm."
)
with TemporaryDirectory() as folder:
    result = course.produce_course(
        Path(folder),
        [dict(path=str(base / "manifest.json"), data=data)],
        base,
        ["af_sky"],
        speech_settings={"speed": 0.99},
        focus=False,
        zoom=False,
        moodle=True,
        height=720,
    )[0]
    if "error" in result:
        raise RuntimeError(result["error"])
    print(result["path"])
