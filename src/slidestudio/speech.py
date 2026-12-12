import re


def glossary(text):
    terms = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        word, _, spoken = line.partition("=")
        if not word.strip() or not spoken.strip():
            raise ValueError("Use term = pronunciation on each line.")
        terms[word.strip()] = spoken.strip()
    return terms


def parts(text, terms=""):
    mapping = glossary(terms)
    pattern = (
        r"(?<!\w)(?:"
        + "|".join(map(re.escape, sorted(mapping, key=len, reverse=True)))
        + r")(?!\w)"
    )
    items = re.split(r"\[pause\s+(\d+(?:\.\d+)?)\]", text)
    if not any(x.strip() for x in items[::2]):
        raise ValueError("Enter some speech before generating narration.")
    for i, s in enumerate(items):
        if i % 2:
            if float(s) > 10:
                raise ValueError("Each pause can be at most 10 seconds.")
            yield float(s)
        elif s.strip():
            yield (
                re.sub(pattern, lambda m: mapping[m[0]], s.strip())
                if mapping
                else s.strip()
            )


def outdated(o, s, data):
    return o.get("narration") and (
        o.get("script") != s.get("notes", "")
        or o.get("speech", {}) != data.get("speech", {})
    )
