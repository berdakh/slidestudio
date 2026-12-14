"""English teaching openings. Keep the authored content separate from delivery."""

import re

DEFAULT = "University Professor"
STYLES = (
    "Professional",
    DEFAULT,
    "Conversational",
    "Storytelling",
    "Interactive Tutor",
)
FREQUENCIES = {"Every slide": 1, "Occasional": 2, "Sparse": 3, "Off": 0}
HESITATION = re.compile(r"\b(?:[Hh]mm+|[Uu]m+|[Uu]h+|[Ee]rm+|[Aa]h+)\b")
PAUSES = {
    DEFAULT: 0.55,
    "Conversational": 0.4,
    "Storytelling": 0.7,
    "Interactive Tutor": 2.5,
}

# Each row has a subject-specific opening and two alternatives for later slides.
OPENINGS = {
    DEFAULT: (
        "Let's identify the main idea.",
        "Pay close attention to this next point.",
        "Let's think about what this means.",
        "Let's separate the observation from its interpretation.",
        "Keep the central question in mind.",
        "Consider how this relates to what we just discussed.",
        "Let's pause to examine the reasoning.",
    ),
    "Conversational": (
        "How would you explain this in your own words?",
        "Here's a useful way to think about it.",
        "Let's take a closer look together.",
        "Can you think of an example?",
        "Here's something to keep in mind.",
        "How does this fit with what we've seen so far?",
        "Let's put this in everyday terms.",
    ),
    "Storytelling": (
        "Imagine encountering this for the first time.",
        "Now the story takes a turn.",
        "Let's follow the next clue.",
        "Picture yourself explaining this discovery to a colleague.",
        "Let's step back and look at the bigger picture.",
        "Imagine trying to solve this puzzle for yourself.",
        "What would you expect to happen next?",
    ),
    "Interactive Tutor": (
        "What would you predict? Take a moment to decide.",
        "Can you recall the key idea before we continue?",
        "What would you look for first?",
        "Can you think of a way to test this idea?",
        "How would you check your answer?",
        "Which details do you think matter most?",
        "What would you ask a classmate about this?",
    ),
}
TOPICS = [
    (
        r"^(?=.*\balpha waves?\b)(?=.*\bamplitude\b)(?=.*\bclos(?:e|ed|ing)\b)(?=.*\beyes?\b)",
        (
            "As you listen, distinguish the frequency of the alpha waves from their amplitude.",
            "Have you ever wondered what changes in your brain when you close your eyes?",
            "Imagine watching a brain recording as a volunteer gently closes their eyes.",
            "When the eyes close, what do you predict will happen to the amplitude of the alpha waves?",
        ),
    ),
    (
        r"\$[^$]+\$|=|\bequation\b",
        (
            "Let's identify the variables before we interpret the equation.",
            "What do these symbols tell us?",
            "Imagine discovering this relationship from a set of measurements.",
            "Can you explain the relationship in words before we work through it?",
        ),
    ),
    (
        r"\b(graph|plot|chart|curve|diagram)\b",
        (
            "First, notice how the figure is organized.",
            "What catches your eye in this figure?",
            "Imagine seeing this figure for the first time.",
            "Which feature of the figure stands out to you, and why?",
        ),
    ),
    (
        r"\b(Hz|hertz|percent|milliseconds)\b|\d%",
        (
            "Pay attention to both the value and its units.",
            "What does this number mean in practice?",
            "Imagine taking this measurement yourself.",
            "Which quantity are we measuring, and in what units?",
        ),
    ),
]


def opening(text, settings, voice, index=0, overrides=None):
    style = settings.get("teaching", "Professional")
    step = FREQUENCIES.get(settings.get("frequency", "Occasional"), 2)
    if (
        not voice.startswith(("a", "b"))
        or style not in OPENINGS
        or not step
        or not text.strip()
    ):
        return ""
    if isinstance(overrides, dict) and style in overrides:
        phrase = str(overrides[style]).strip()
    else:
        if index % step or re.match(
            r"\s*(let['’]s|imagine|consider|notice|take a moment|\[pause)\b", text, re.I
        ):
            return ""
        turn = (index // step) % len(OPENINGS[style])
        phrase = OPENINGS[style][turn]
        if turn % 3 == 0:
            for pattern, options in TOPICS:
                if re.search(pattern, text, re.I | re.S):
                    phrase = options[STYLES.index(style) - 1]
                    break
    if not phrase or phrase.casefold() in text.casefold():
        return ""
    if HESITATION.search(phrase):
        return ""
    return f"{phrase} [pause {PAUSES[style]}]"


def context(data, slide):
    return dict(
        index=next((i for i, s in enumerate(data["slides"]) if s is slide), 0),
        overrides=slide.get("teaching_openings", {}),
    )
