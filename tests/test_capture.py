import time
from slidestudio.capture import Session
from slidestudio.media import probe


def test_simulated_input(tmp_path):
    session = Session(tmp_path)
    session.start("Audio", ["-re", "-f", "lavfi", "-i", "sine"])
    time.sleep(0.65)
    session.stop()
    session.jobs[0][1].wait(timeout=5)
    assert session.done() and probe(session.jobs[0][2])["audio"]
