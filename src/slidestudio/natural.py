"""The Natural reading paces: an optional way to phrase and time the narration, chosen under "Reading pace".

Without the "pacing" setting nothing here is used, and narration is made exactly as before. With it, the voice reads a
sentence at a time, rests after every sentence, and keeps an ordinary speaking pace whichever voice is chosen. A pause
written in the script always wins.
"""

import hashlib
import re

from . import speakable

MANUAL = "Manual (settings below)"
# name: (rate, after a sentence, before a paragraph, before a point), the last three in seconds
PACES = {
    "Natural": (1.00, 0.45, 1.20, 0.70),
    "Natural, calm": (0.92, 0.60, 1.30, 0.90),
    "Natural, slow": (0.85, 0.80, 1.60, 1.10),
}
WORDS_PER_MINUTE = 155
# What each Kokoro voice's own speed is multiplied by to read at that pace. Left alone they read 190-230 words a minute.
# Measured on short passages; no voice is hurried (Nicole, a whisper, stays slower).
VOICE_PACE = {
    "af_alloy": 0.92, "af_aoede": 0.87, "af_bella": 0.93, "af_heart": 0.89, "af_jessica": 0.81, "af_kore": 0.98,
    "af_nicole": 1.00, "af_nova": 0.89, "af_river": 0.79, "af_sarah": 0.88, "af_sky": 0.87, "am_adam": 0.86,
    "am_echo": 0.89, "am_eric": 0.79, "am_fenrir": 0.90, "am_liam": 0.81, "am_michael": 1.00, "am_onyx": 0.91,
    "am_puck": 0.92, "am_santa": 0.99, "bf_alice": 0.90, "bf_emma": 0.82, "bf_isabella": 0.83, "bf_lily": 0.87,
    "bm_daniel": 0.84, "bm_fable": 0.91, "bm_george": 1.00, "bm_lewis": 0.97,
}
# Not measured to match: Natural, calm is these voices' own unaltered speed.
VOICE_PACE.update(ap_alba=1.087, ap_stuart=1.087)
VOICE_PACE_DEFAULT = 0.89          # voices for other languages, not measured
SHORT, FULL = 45, 170                # characters: a shorter sentence is read together with its neighbor, up to FULL
CUE = re.compile(r"\[(?:pause\s+[\d.]+|think|ask)\]\s*$")


def active(settings):
    return (settings or {}).get("pacing") in PACES


def setting(name):
    """What to store for a choice in the Reading pace list. Manual stores nothing, so older takes stay current."""
    return {"pacing": name} if name in PACES else {}


def resolve(settings):
    """The settings with the chosen pace's pauses filled in."""
    if not active(settings):
        return settings
    _rate, _sentence, paragraph, point = PACES[settings["pacing"]]
    return dict(settings, paragraph_pause=paragraph, point_pause=point)


def rate(settings, voice, personal=False):
    """The speed to ask the voice for. ``rate`` in the settings is a retake's own speed, 1 being the chosen pace."""
    value = PACES[settings["pacing"]][0] * settings.get("rate", 1)
    if not personal:                 # a cloned voice keeps the pace it was recorded at
        value *= VOICE_PACE.get(voice, VOICE_PACE_DEFAULT)
    return round(max(0.5, min(2.0, value)), 3)


def rest(text, settings):
    """Seconds of silence after a sentence: a little more after a long one or a question, and never quite the same
    twice. The same words always get the same silence, so a retake keeps the timing."""
    base = PACES[settings["pacing"]][1]
    text = text.strip()
    drift = (int(hashlib.sha1(text.encode()).hexdigest()[:6], 16) % 1000 / 999 - 0.5) * 0.24
    asks = 0.1 if text.rstrip("”\"'’)").endswith(("?", "!")) else 0
    return round(base * (0.85 + 0.3 * min(len(text), 200) / 200 + asks + drift), 3)


def after(previous, following, settings):
    """The silence between two neighboring pieces of a line. None after "Dr." or after a written pause."""
    if not active(settings) or CUE.search(previous) or len(speakable.sentences(previous + " " + following)) < 2:
        return 0
    return rest(previous, settings)


def phrases(text, settings):
    """A stretch of script as [(what to read in one breath, silence after it)]. Emphasis marks are kept in pairs."""
    found = speakable.sentences(text)
    groups = []
    for i, sentence in enumerate(found):
        last = groups[-1] if groups else ""
        few = groups and (len(last) < SHORT or i == len(found) - 1 and len(sentence) < SHORT)
        if groups and (last.count("**") % 2 or few and len(last) + len(sentence) < FULL):
            groups[-1] += " " + sentence
        else:
            groups.append(sentence)
    return [(g, rest(g, settings) if i < len(groups) - 1 else 0) for i, g in enumerate(groups)]


def seconds(words, settings):
    """About how long a script takes, for the word count under the script."""
    return words / (WORDS_PER_MINUTE * PACES[settings["pacing"]][0]) * 60
