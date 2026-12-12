"""Verify unique chapter samples and audio levels for scripts/endurance15.py output."""

from slidestudio.offline import offline

offline()
import av, hashlib, sys, numpy as np

path = sys.argv[1]
with av.open(path) as container:
    stream = container.streams.video[0]
    hashes = set()
    for n in range(100):
        t = n * 72 + 5
        container.seek(int(t / stream.time_base), stream=stream)
        frame = next(f for f in container.decode(stream) if f.pts * f.time_base >= t)
        assert frame.pts * frame.time_base == t
        pixels = frame.to_ndarray(format="gray")
        assert pixels.std() > 1
        hashes.add(hashlib.sha256(pixels).digest())
    print(len(hashes), "distinct chapter images", flush=True)
    assert len(hashes) == 100
with av.open(path) as container:
    stream = container.streams.audio[0]
    levels = np.zeros(100)
    for frame in container.decode(stream):
        j = int(frame.time // 72)
        if j < 100:
            levels[j] = max(levels[j], np.abs(frame.to_ndarray()).max())
    print("minimum chapter audio peak", levels.min(), "max", levels.max(), flush=True)
    assert np.min(levels) > 0.01
