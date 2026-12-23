"""Livelier pitch: widen the rise and fall of a generated voice without changing its words or its timing.

Uses the WORLD vocoder. Without the pyworld package the narration is left as the voice made it.
"""

from importlib.util import find_spec
import wave

STANDARD = "Standard"
LIVELIER = "Livelier"
AMOUNT = 1.3  # pitch distance from the phrase's own middle, in semitones, is multiplied by this
LOWEST, HIGHEST = 60, 400  # Hz


def active(settings):
    return (settings or {}).get("expression") == LIVELIER


def setting(name):
    """What to store for the choice. Standard stores nothing, so older takes stay current."""
    return {"expression": LIVELIER} if name == LIVELIER else {}


def available():
    return find_spec("pyworld") is not None


def liven(path, amount=AMOUNT):
    """Rewrite a mono 16-bit WAV in place, with the same number of samples. Returns False if nothing was changed."""
    if not available():
        print("Livelier pitch needs the pyworld package. Kept the standard pitch.", flush=True)
        return False
    import numpy as np
    import pyworld

    with wave.open(str(path), "rb") as f:
        params = f.getparams()
        if params[:2] != (1, 2):
            raise ValueError("Livelier pitch needs mono 16-bit narration.")
        rate = params.framerate
        samples = np.frombuffer(f.readframes(params.nframes), dtype="<i2")
    voice = samples.astype(np.float64) / 32768
    if len(voice) < rate // 10 or not voice.any():
        return False
    pitch, times = pyworld.harvest(voice, rate, f0_floor=LOWEST, f0_ceil=HIGHEST)
    pitch = pyworld.stonemask(voice, pitch, times, rate)
    voiced = pitch > 0
    if voiced.sum() < 5:
        return False
    envelope = pyworld.cheaptrick(voice, pitch, times, rate)
    noise = pyworld.d4c(voice, pitch, times, rate)
    middle = np.median(pitch[voiced])
    wider = pitch.copy()
    wider[voiced] = np.clip(
        middle * (pitch[voiced] / middle) ** amount, LOWEST, HIGHEST
    )
    result = pyworld.synthesize(wider, envelope, noise, rate)[: len(voice)]
    result = np.pad(result, (0, len(voice) - len(result)))
    result *= min(1, 0.97 / max(np.abs(result).max(), 1e-9))
    with wave.open(str(path), "wb") as f:
        f.setparams((1, 2, rate, 0, "NONE", "NONE"))
        f.writeframes((result * 32767).astype("<i2").tobytes())
    return True
