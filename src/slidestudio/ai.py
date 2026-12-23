"""Offline inference in a separate process. Communication stays in a private temporary directory."""

import json, os, sys, wave
from pathlib import Path

os.environ["HF_HUB_OFFLINE"] = "1"
root = Path(
    os.getenv("SLIDESTUDIO_MODELS", Path.home() / ".local/share/slidestudio/models")
)
effects = {
    "fade": "fade in gradually appear slowly become visible dissolve from transparent",
    "left": "slide in from the left left edge",
    "right": "slide in from the right right edge",
    "rise": "rise up float upward from the bottom",
    "pulse": "pulse heartbeat bounce repeatedly grow and shrink for emphasis",
    "zoom": "zoom in enlarge grow from small to full size",
    "spin": "spin turn rotate in a circle",
}


def session(path):
    import onnxruntime as ort

    ort.disable_telemetry_events()
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = min(4, os.cpu_count() or 1)
    opts.enable_cpu_mem_arena = False
    cpu = "CPUExecutionProvider"
    gpu = "CUDAExecutionProvider"
    if (
        os.getenv("SLIDESTUDIO_AI", "auto") != "cpu"
        and gpu in ort.get_available_providers()
    ):
        try:
            return ort.InferenceSession(
                str(path), sess_options=opts, providers=[gpu, cpu]
            )
        except (RuntimeError, ValueError):
            pass
    return ort.InferenceSession(str(path), sess_options=opts, providers=[cpu])


def animate(prompt, choices=effects):
    import numpy as np, onnxruntime as ort

    ort.disable_telemetry_events()
    from tokenizers import Tokenizer

    tok = Tokenizer.from_file(str(root / "tokenizer.json"))
    tok.enable_padding()
    tok.enable_truncation(max_length=128)
    batch = tok.encode_batch([prompt, *choices.values()])
    ids = np.array([e.ids for e in batch], dtype=np.int64)
    mask = np.array([e.attention_mask for e in batch], dtype=np.int64)
    out = session(root / "mini.onnx").run(
        None,
        dict(input_ids=ids, attention_mask=mask, token_type_ids=np.zeros_like(ids)),
    )[0]
    vectors = (out * mask[:, :, None]).sum(axis=1)
    vectors /= np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-9)
    return list(choices)[int(np.argmax(vectors[1:] @ vectors[0]))]


from functools import lru_cache


@lru_cache(maxsize=1)
def synthesizer():
    import onnxruntime as ort

    ort.disable_telemetry_events()
    from kokoro_onnx import Kokoro

    return Kokoro.from_session(session(root / "kokoro.onnx"), str(root / "voices.bin"))


def narrate(
    text, voice, path, speed=1.0, terms="", index=0, overrides=None, reference=None,
    **pauses,
):
    from .speech import parts, academic, paced, expand
    from . import speakable

    from .delivery import opening

    from . import expression, natural, pocket_voice

    lively = expression.active(pauses) and not reference
    text = expand(text, pauses)
    human = natural.active(pauses)
    intro = opening(text, pauses, voice, index, overrides)
    if human:
        speed = natural.rate(pauses, voice, bool(reference))
        pauses = natural.resolve(pauses)
    chunks = list(parts((intro + " " + paced(text, pauses, voice)).strip(), terms))
    if human:
        spoken = []
        for chunk in chunks:
            if isinstance(chunk, float):
                spoken.append(chunk)
                continue
            for phrase, silence in natural.phrases(chunk, pauses):
                spoken += [phrase, silence] if silence else [phrase]
        chunks = spoken
    pocket = voice in pocket_voice.SPEAKERS and not reference
    model = None if reference or pocket else synthesizer()
    lang = {"e": "es", "f": "fr-fr", "i": "it", "p": "pt-br", "b": "en-gb"}.get(
        voice[0], "en-us"
    )
    with wave.open(str(path), "wb") as f:
        f.setparams((1, 2, 24000, 0, "NONE", "NONE"))
        for chunk in chunks:
            if isinstance(chunk, float):
                f.writeframes(bytes(2 * round(24000 * chunk)))
            else:
                import re

                if voice[0] in "ab":
                    chunk = academic(speakable.english(chunk) if human else chunk)
                for j, part in enumerate(re.split(r"\*\*([^*]+)\*\*", chunk)):
                    if not part.strip() or not any(c.isalnum() for c in part):
                        continue
                    rate_multiplier = speed * (0.84 if j % 2 else 1)
                    if reference:
                        from .personal_voice import audio_chunk

                        f.writeframes(
                            audio_chunk(
                                part.strip(), reference, rate_multiplier,
                                1.18 if j % 2 else 1,
                            )
                        )
                        continue
                    if pocket:
                        f.writeframes(
                            pocket_voice.audio_chunk(
                                voice, part.strip(), rate_multiplier, 1.18 if j % 2 else 1
                            )
                        )
                        continue
                    audio, rate = model.create(
                        part.strip(),
                        voice=voice,
                        lang=lang,
                        speed=rate_multiplier,
                    )
                    if rate != 24000:
                        raise ValueError("Unexpected Kokoro sample rate")
                    if j % 2:
                        audio = audio * 1.18
                    f.writeframes((audio.clip(-1, 1) * 32767).astype("<i2").tobytes())
    if lively:
        expression.liven(path)


@lru_cache(maxsize=1)
def whisper_engine(size):
    from faster_whisper import WhisperModel

    if os.getenv("SLIDESTUDIO_AI", "auto") != "cpu":
        import ctranslate2

        try:
            if ctranslate2.get_cuda_device_count():
                return WhisperModel(
                    str(root / size),
                    device="cuda",
                    compute_type="float16",
                    local_files_only=True,
                )
        except (RuntimeError, ValueError, OSError):
            pass
    return cpu_whisper(size)


@lru_cache(maxsize=1)
def cpu_whisper(size):
    from faster_whisper import WhisperModel

    return WhisperModel(
        str(root / size),
        device="cpu",
        compute_type="int8",
        local_files_only=True,
        cpu_threads=4,
    )


def transcribe(path, offset, frames, size="whisper", terms=""):
    if frames <= 0:
        raise ValueError("No audio in this interval")
    model = whisper_engine(size)
    result = []
    for base in range(0, frames, 1800):
        length = min(1800, frames - base)
        try:
            pieces = window(model, path, offset + base, length, terms)
        except RuntimeError:
            if getattr(getattr(model, "model", None), "device", None) != "cuda":
                raise
            model = cpu_whisper(size)
            pieces = window(model, path, offset + base, length, terms)
        for start, end, text in pieces:
            if min(end, length) > max(start, 0):
                result.append([base + max(start, 0), base + min(end, length), text])
    return result


def window(model, path, offset, frames, terms, *, individual=False):
    import av, numpy as np

    with av.open(path) as c:
        # Decode only the selected section into mono PCM.
        stream = c.streams.audio[0]
        start = offset / 30
        end = (offset + frames) / 30
        if start:
            c.seek(int(start / stream.time_base), stream=stream)
        resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
        chunks = []
        for frame in c.decode(stream):
            if frame.time is not None and frame.time >= end:
                break
            for a in resampler.resample(frame):
                t = a.time or 0
                left = max(0, round((start - t) * 16000))
                right = max(0, round((end - t) * 16000))
                if left < min(a.samples, right):
                    chunks.append(a.to_ndarray().ravel()[left:right].copy())
    if not chunks:
        raise ValueError("No audio in this interval")
    samples = np.concatenate(chunks).astype("float32")
    chunks.clear()
    samples /= 32768
    segments, _ = model.transcribe(
        samples,
        beam_size=3,
        initial_prompt=terms or None,
        word_timestamps=True,
        condition_on_previous_text=False,
    )
    result = []
    for seg in segments:
        words = seg.words or [seg]
        if individual:
            for word in words:
                a, b = round(word.start * 30), round(word.end * 30)
                if min(b, frames) > max(a, 0):
                    result.append(
                        [max(0, a), min(frames, b), getattr(word, "word", seg.text).strip()]
                    )
            continue
        pending = ""
        for j, word in enumerate(words):
            if not pending:
                begin = word.start
            pending += getattr(word, "word", seg.text)
            if len(pending) >= 55 or word.end - begin >= 4 or j == len(words) - 1:
                result.append(
                    [round(begin * 30), round(word.end * 30), pending.strip()]
                )
                pending = ""
    return result


def worker(folder):
    from .platform_support import LINUX, LINUX_ONLY, PORTABLE_TASKS

    folder = Path(folder)
    req = json.loads((folder / "request.json").read_text())
    mode = req.pop("mode")
    if LINUX:
        from .offline import offline

        offline()
    elif mode not in PORTABLE_TASKS:
        raise RuntimeError(LINUX_ONLY)
    if mode == "voice":
        result = narrate(**req, path=folder / "Narration.wav")
    elif mode == "motion":
        result = animate(**req)
    elif mode == "captions":
        result = transcribe(**req)
    else:
        from .tools import process

        result = process(mode, folder, **req)
    (folder / "result.json").write_text(json.dumps(result), encoding="utf-8")


if __name__ == "__main__":
    worker(sys.argv[1])
