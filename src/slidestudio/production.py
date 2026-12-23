"""Sentence audio, semantic targeting and frame-accurate production layers."""

import re
import wave
import textwrap
from .domain import layer


def read_math(text):
    names = {
        "alpha": "alpha",
        "beta": "beta",
        "gamma": "gamma",
        "delta": "delta",
        "theta": "theta",
        "pi": "pi",
        "omega": "omega",
        "mu": "mu",
        "sigma": "sigma",
        "lambda": "lambda",
        "Delta": "delta",
        "times": "times",
        "cdot": "times",
        "leq": "less than or equal to",
        "geq": "greater than or equal to",
        "pm": "plus or minus",
        "approx": "approximately",
        "infty": "infinity",
        "sum": "sum",
        "int": "integral",
    }
    text = text.strip().strip("$")
    for _ in range(12):
        last = text
        text = re.sub(
            r"\\frac\s*\{([^{}]+)\}\s*\{([^{}]+)\}",
            r" the fraction \1 over \2 end fraction ",
            text,
        )
        text = re.sub(r"\\sqrt\{([^{}]+)\}", r" the square root of \1 end root ", text)
        text = re.sub(r"\^\{([^{}]+)\}", r" to the power of \1 ", text)
        text = re.sub(r"_\{([^{}]+)\}", r" subscript \1 ", text)
        if last == text:
            break
    text = re.sub(r"\\([a-zA-Z]+)", lambda m: " " + names.get(m[1], m[0]) + " ", text)
    text = re.sub(r"\^2(?!\d)|²", " squared ", text)
    text = re.sub(r"\^3(?!\d)|³", " cubed ", text)
    for symbol, word in [
        ("<=", "less than or equal to"),
        (">=", "greater than or equal to"),
        ("=", "equals"),
        ("+", "plus"),
        ("-", "minus"),
        ("−", "minus"),
        ("*", "times"),
        ("×", "times"),
        ("/", "divided by"),
        ("^", "to the power of"),
        ("_", "subscript"),
        ("<", "less than"),
        (">", "greater than"),
        ("π", "pi"),
        ("α", "alpha"),
        ("β", "beta"),
        ("Δ", "delta"),
        ("ω", "omega"),
        ("±", "plus or minus"),
        ("≤", "less than or equal to"),
        ("≥", "greater than or equal to"),
        ("∞", "infinity"),
        ("≈", "approximately"),
        ("√", "square root of"),
    ]:
        text = text.replace(symbol, " " + word + " ")
    return " ".join(text.split())


def sentence_plan(text, settings):
    from .speech import blocks, POINT
    from . import natural

    result = []
    for line, pause in blocks(text, natural.resolve(settings)):
        marker = POINT.match(line)
        prefix = marker[0] if marker else ""
        pieces = re.split(
            r"(?<=[.!?。！？])\s+(?!\[(?:pause\s|think\]|ask\]))|(?<=\[think\])\s+|(?<=\[ask\])\s+",
            line[len(prefix) :],
        )
        for i, piece in enumerate(pieces):
            if piece.strip():
                result.append(
                    (
                        (prefix if i == 0 else "") + piece.strip(),
                        pause if i == 0 else natural.after(pieces[i - 1], piece, settings),
                    )
                )
    return result


def sentences(text):
    return [line for line, _ in sentence_plan(text, {})]


def replace_sentence(script, index, replacement):
    # Keep paragraph and bullet boundaries when a single phrase is re-recorded.
    pos = 0
    for i, line in enumerate(sentences(script)):
        match = re.compile(r"\s+".join(map(re.escape, line.split()))).search(
            script, pos
        )
        if not match:
            raise ValueError("Produce this slide again before retaking this sentence.")
        if i == index:
            return script[: match.start()] + replacement + script[match.end() :]
        pos = match.end()
    raise ValueError("Missing sentence")


def regions(slide):
    result = []
    for j, o in enumerate(
        item
        for item in slide["layers"]
        if not item.get("auto") and not item.get("narration")
    ):
        if (
            o["hidden"]
            or o.get("caption")
            or o.get("auto")
            or o["kind"] not in ("Image", "Text")
        ):
            continue
        if o.get("regions"):
            for label, x, y, *_ in o["regions"]:
                result.append(
                    [
                        label,
                        j,
                        -1,
                        round(o["x"] + x * o["w"]),
                        round(o["y"] + y * o["h"]),
                    ]
                )
        elif o["kind"] == "Text":
            lines = o["text"].splitlines()
            for i, label in enumerate(lines):
                if label.strip():
                    result.append(
                        [
                            label,
                            j,
                            i,
                            o["x"],
                            round(
                                o["y"]
                                + o["h"] / 2
                                + (i - (len(lines) - 1) / 2) * o["size"] * 1.17
                            ),
                        ]
                    )
        elif not o.get("deck") or not o["locked"]:
            result.append(
                [o.get("formula", o["text"]), j, -1, o["x"], o["y"] + o["h"] // 2]
            )
    return result


def matching(lines, labels):
    if not labels:
        return []
    import numpy as np
    import onnxruntime as ort
    from tokenizers import Tokenizer
    from .ai import root

    ort.disable_telemetry_events()
    if not hasattr(matching, "session"):
        tok = Tokenizer.from_file(str(root / "tokenizer.json"))
        tok.enable_padding()
        tok.enable_truncation(max_length=96)
        matching.tok = tok
        from .ai import session

        matching.session = session(root / "mini.onnx")
    vectors = []
    texts = lines + labels
    for i in range(0, len(texts), 16):
        batch = matching.tok.encode_batch(texts[i : i + 16])
        ids = np.array([x.ids for x in batch], dtype=np.int64)
        mask = np.array([x.attention_mask for x in batch], dtype=np.int64)
        result = matching.session.run(
            None,
            dict(input_ids=ids, attention_mask=mask, token_type_ids=np.zeros_like(ids)),
        )[0]
        v = (result * mask[:, :, None]).sum(axis=1)
        vectors.append(v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9))
    matrix = np.concatenate(vectors)
    from .pointer import refine

    return refine(matrix[: len(lines)] @ matrix[len(lines) :].T, lines, labels)


def question_index(script, settings, voice):
    from .speech import question_pause

    delay = question_pause(script, settings, voice)
    if delay:
        for i, line in enumerate(sentences(script)):
            if line.endswith("?"):
                return i, delay
    return None, 0


def produce(folder, pages, voice, speech, focus=True, **options):
    from .ai import narrate
    from . import expression, natural
    from .speech import plain, split_mark

    results = []
    missing = [page for page in pages if not page["script"].strip()]
    if missing:
        from .writer import draft

        drafts = iter(draft(folder, missing, **options))
    for n, page in enumerate(pages, 1):
        print(f"Producing slide {n} of {len(pages)}", flush=True)
        script = page["script"]
        if not script.strip():
            script = next(drafts)
        from .delivery import opening

        intro = opening(
            script, speech, voice, page.get("index", n - 1), page.get("overrides")
        )
        plan = sentence_plan(script, speech)
        lines = [line for line, _ in plan]
        manual = sentence_plan(script, {})
        if not lines:
            raise ValueError("Missing script")
        anchors = page["anchors"]
        picks = matching([plain(x) for x in lines], [a[0] for a in anchors]) if focus else []
        if focus and page.get("targets") and anchors:
            from .pointer import recall

            picks = recall(page["targets"], lines, anchors, picks)
        timings = []
        old = page.get("old")
        # A sentence retake must not rewrite the opening based on new keywords.
        if old and old.get("opening") is not None:
            intro = old["opening"]
        question, delay = question_index(script, speech, voice)
        if old and "script" in old:
            previous, _ = question_index(old["script"], speech, voice)
            if question != previous and any(
                j is not None and j != page["retake"] for j in (question, previous)
            ):
                raise ValueError("Question pause moved. Produce this slide again.")
        with wave.open(str(folder / f"Voice-{n}.wav"), "wb") as f:
            f.setparams((1, 2, 24000, 0, "NONE", "NONE"))
            # A fresh synthesis can change samples even for identical text.
            reuse_intro = old and old.get("opening")
            if reuse_intro:
                end = old["times"][0][0]
                with wave.open(old["path"], "rb") as source:
                    if (
                        source.getparams()[:3] != (1, 2, 24000)
                        or not 0 < end <= source.getnframes()
                    ):
                        raise ValueError("Invalid take")
                    f.writeframes(source.readframes(end))
            elif intro:
                tmp = folder / "opening.wav"
                narrate(
                    intro,
                    voice,
                    tmp,
                    speed=speech.get("speed", 1),
                    terms=speech.get("terms", ""),
                    **natural.setting(speech.get("pacing")),
                    **expression.setting(speech.get("expression")),
                )
                with wave.open(str(tmp), "rb") as source:
                    f.writeframes(source.readframes(source.getnframes()))
            for i, line in enumerate(lines):
                pause = plan[i][1]
                if natural.active(speech) and i and i - 1 == question and not manual[i][1]:
                    pause = 0  # the question's own silence is enough
                if pause and not (i == 0 and reuse_intro):
                    f.writeframes(bytes(2 * round(24000 * pause)))
                line, silence = split_mark(line, speech)
                start = f.getnframes()
                if old and i != page["retake"]:
                    a, b = old["times"][i]
                    with wave.open(old["path"], "rb") as source:
                        if (
                            source.getparams()[:3] != (1, 2, 24000)
                            or not 0 <= a < b <= source.getnframes()
                        ):
                            raise ValueError("Invalid take")
                        source.setpos(a)
                        f.writeframes(source.readframes(b - a))
                else:
                    tmp = folder / "sentence.wav"
                    spoken = (
                        re.sub(r"\$([^$]+)\$", lambda m: read_math(m[1]), line)
                        if voice[0] in "ab"
                        else line
                    )
                    prefs = dict(speech)
                    prefs.pop("style", None)
                    prefs.pop("teaching", None)
                    if i == question:
                        spoken += f" [pause {delay}]"
                    if i == page.get("retake") and page.get("sentence_speed"):
                        prefs["rate" if natural.active(speech) else "speed"] = page["sentence_speed"]
                    narrate(spoken, voice, tmp, **prefs)
                    with wave.open(str(tmp), "rb") as source:
                        f.writeframes(source.readframes(source.getnframes()))
                timings.append([start, f.getnframes()])
                # Outside the sentence's own time, so captions stay in step with the words.
                if silence:
                    f.writeframes(bytes(2 * round(24000 * silence)))
        results.append(
            dict(
                script=script,
                times=timings,
                anchors=anchors,
                picks=picks,
                opening=intro,
            )
        )
    return results


def decorate(s, clip, result, captions=True, reveal=True):
    from . import pointer
    from .speech import plain

    lines = sentences(result["script"])
    times = result["times"]
    # Map each trace to a spoken sentence, or divide shorter scripts evenly.
    if times:
        for o in s["layers"]:
            if "lab_panel" not in o or o["locked"]:
                continue
            panel = o["lab_panel"]
            if len(times) >= 4:
                first = times[panel * len(times) // 4][0]
                last = times[(panel + 1) * len(times) // 4 - 1][1]
            else:
                first, last = [times[-1][1] * j / 4 for j in (panel, panel + 1)]
            points = o["points"]
            x0 = points[0][1]
            width = max(1, points[-1][1] - x0)
            o["points"] = [
                [round((first + (last - first) * (x - x0) / width) / 800), x, y]
                for _, x, y in points
            ]
    anchors = result["anchors"]
    picks = result["picks"]
    clip.update(
        times=times,
        produced=True,
        focus=bool(picks),
        picks=picks,
        subtitled=captions,
        revealed=reveal,
    )
    intervals = list(enumerate(zip(lines, times, strict=True)))
    if result.get("opening") and times:
        intervals.insert(0, (-1, (result["opening"], (0, times[0][0]))))
    for i, (line, (first, last)) in intervals:
        a = round(first / 800)
        b = min(clip["length"], round(last / 800))
        if a >= b:
            continue
        if captions:
            clean = plain(line)
            chunks = textwrap.wrap(clean, 60)
            for j, chunk in enumerate(chunks):
                start = a + (b - a) * j // len(chunks)
                end = a + (b - a) * (j + 1) // len(chunks)
                if end > start:
                    s["layers"].append(
                        dict(
                            layer("Text", chunk),
                            caption=True,
                            auto=True,
                            start=start,
                            length=end - start,
                            x=105,
                            y=883,
                            w=1710,
                            h=152,
                            size=44,
                            color="#ffffff",
                        )
                    )
    if picks:
        pointer.place(s, clip, times, picks, anchors)
    if reveal:
        rows = [
            (k, r)
            for k, r in enumerate(anchors)
            if r[2] >= 0 and not s["layers"][r[1]]["locked"]
        ]
        for rank, (k, (_, j, row, _, _)) in enumerate(rows):
            o = s["layers"][j]
            starts = o.setdefault("reveals", [0] * len(o["text"].splitlines()))
            idx = (
                picks.index(k)
                if k in picks
                else min(len(lines) - 1, rank * len(lines) // len(rows))
            )
            starts[row] = max(0, round(times[idx][0] / 800) - o["start"] + o["offset"])
