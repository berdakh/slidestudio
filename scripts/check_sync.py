"""Decode the flash and tone track from full_hd.py and check every onset."""

import subprocess
import sys
import numpy as np


def verify_sync(path, count=600):
    def decode(*options):
        return subprocess.check_output(
            ["ffmpeg", "-v", "error", "-xerror", "-i", str(path), *options, "-"]
        )

    video = np.frombuffer(
        decode(
            "-map",
            "0:v:0",
            "-vf",
            "crop=32:32:24:24,scale=1:1,format=gray",
            "-f",
            "rawvideo",
        ),
        np.uint8,
    )
    audio = np.frombuffer(
        decode("-map", "0:a:0", "-ac", "1", "-ar", "3000", "-f", "s16le"), "<i2"
    )
    assert len(video) == count * 180 and abs(len(audio) - count * 18000) < 100
    worst = 0
    for i, frames in enumerate(video.reshape(count, 180)):
        lit = np.flatnonzero(frames > 180)
        samples = audio[i * 18000 : (i + 1) * 18000]
        tone = np.flatnonzero(np.abs(samples.astype(np.int32)) > 500)
        assert np.array_equal(lit, np.arange(30, 60)), (i, lit)
        assert len(tone) and tone[-1] - tone[0] < 400, (i, len(tone))
        drift = abs(int(tone[0]) - int(lit[0]) * 100)
        assert drift <= 100, (i, drift / 3, "ms")
        worst = max(worst, drift)
    print(f"{count} sync markers passed, maximum onset difference {worst / 3:.2f} ms")


if __name__ == "__main__":
    verify_sync(sys.argv[1])
