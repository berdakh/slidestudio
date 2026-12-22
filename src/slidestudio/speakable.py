"""English as a person says it, for the Natural reading paces (see natural.py). No Qt, no model.

A plain respelling of the text sent to the voice: "Dr. Smith" is read as Doctor, "in 1984" as nineteen eighty-four,
"Type II" as type two, and "he read it" with the right vowel. Scripts and captions are never changed. Quantities and
units stay with speech.academic, so a number is only read as a year where the words around it say so.
"""
from __future__ import annotations

import re

# ----------------------------------------------------------------------------- where a sentence ends
# An abbreviation's full stop is not the end of a sentence when more of the sentence follows.
_ABBR = ("Dr", "Mr", "Mrs", "Ms", "Messrs", "Prof", "Rev", "Fr", "Hon", "Gen", "Col", "Capt", "Cpt", "Lt", "Sgt", "Maj",
         "Gov", "Sen", "Rep", "Pres", "St", "Ste", "Mt", "vs", "cf", "viz", "e.g", "i.e", "ca", "approx", "pp", "p", "No",
         "Nos", "Vol", "vol", "Ch", "ch", "Fig", "fig", "Sec", "sec", "Eq", "eq", "ed", "eds", "trans")
_NOT_END = re.compile(r"(?:(?<![\w.])(?:" + "|".join(re.escape(a) for a in _ABBR) + r"))\.$")
_LONE = re.compile(r"(?:^|(\S+)\s+)[“\"'‘(]*([A-Z])\.$")                       # "John C." but not "vitamin C."
_INITIALS_END = re.compile(r"(?<![\w.])(?:[A-Za-z]\.){2,}$")                  # "U.S." "p.m." "B.C."
_SPLIT = re.compile(r"(?<=[.!?…।])[”\"'’)\]]*\s+(?=[“\"'‘(¿¡«\w])|(?<=[。！？])(?=\S)")


def _initial(left: str) -> bool:
    """Does the text end in a person's initial ("John C.", "J.")? Not in "not I." or "vitamin C."."""
    m = _LONE.search(left)
    if not m:
        return False
    before = m.group(1) or ""
    return not before or before[:1].isupper() and (m.group(2) != "I" or before.endswith(".") and len(before) == 2)


def sentences(text: str) -> list[str]:
    """Split a paragraph into sentences, not after "Dr.", "J. S." or "at 5 p.m. on"."""
    out, start = [], 0
    for m in _SPLIT.finditer(text):
        left, right = text[start:m.end()].rstrip(), text[m.end():]
        bare = left.rstrip("”\"'’)]")
        word = re.match(r"[“\"'‘(]*(\w*)", right)
        follows = word.group(1) if word else ""
        if bare.endswith(".") and not bare.endswith(".."):
            if _INITIALS_END.search(bare):
                if not follows[:1].isupper():
                    continue
            elif _NOT_END.search(bare) and not (bare.endswith("No.") and follows[:1].isupper()):
                continue
            elif _initial(bare):
                continue
            elif re.search(r"\betc\.$", bare) and follows[:1].islower():
                continue
        if (bare.endswith(("...", "…")) or bare != left) and follows[:1].islower():
            continue                                    # “Why?” she asked.
        if left:
            out.append(left)
        start = m.end()
    if text[start:].strip():
        out.append(text[start:].strip())
    return out


# ----------------------------------------------------------------------------- numbers in words
_ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
         "seventeen eighteen nineteen").split()
_TENS = "x x twenty thirty forty fifty sixty seventy eighty ninety".split()
_ORD = {"one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth", "nine": "ninth",
        "twelve": "twelfth"}


def two_digits(n: int) -> str:
    if n < 20:
        return _ONES[n]
    return _TENS[n // 10] + ("-" + _ONES[n % 10] if n % 10 else "")


def ordinal(n: int) -> str:
    head, _, last = two_digits(n).rpartition("-")
    last = _ORD.get(last) or (last[:-1] + "ieth" if last.endswith("y") else last + "th")
    return f"{head}-{last}" if head else last


def year(n: int) -> str:
    """1984 → nineteen eighty-four; 1905 → nineteen oh five; 1900 → nineteen hundred; 2005 → two thousand five."""
    hi, lo = divmod(n, 100)
    if 2000 <= n <= 2009:
        return "two thousand" + (f" {_ONES[lo]}" if lo else "")
    if lo == 0:
        return f"{two_digits(hi)} hundred"
    return f"{two_digits(hi)} " + (f"oh {_ONES[lo]}" if lo < 10 else two_digits(lo))


def decade(n: int) -> str:
    words = year(n)
    return words[:-1] + "ies" if words.endswith("y") else words + "s"


_ROMAN = re.compile(r"M{0,3}(?:CM|CD|D?C{0,3})(?:XC|XL|L?X{0,3})(?:IX|IV|V?I{0,3})$")


def roman(s: str) -> int:
    """The value of a Roman numeral, or 0 when it isn't one."""
    if not s or not _ROMAN.match(s):
        return 0
    val = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
    return sum(-val[a] if val[a] < val.get(b, 0) else val[a] for a, b in zip(s, s[1:] + " ", strict=True))


# ----------------------------------------------------------------------------- the rules
_TITLES = {"Dr": "Doctor", "Mr": "Mister", "Mrs": "Missus", "Ms": "Miz", "Messrs": "Messers", "Prof": "Professor",
           "Rev": "Reverend", "Fr": "Father", "Hon": "Honorable", "Gen": "General", "Col": "Colonel", "Capt": "Captain",
           "Cpt": "Captain", "Lt": "Lieutenant", "Sgt": "Sergeant", "Maj": "Major", "Gov": "Governor",
           "Sen": "Senator", "Rep": "Representative", "Pres": "President", "Mt": "Mount"}
_TITLE = re.compile(r"\b(?:(" + "|".join(_TITLES) + r")\.(?=\s+[A-Z]|$)|(Dr|Mr|Mrs|Ms|Prof)(?=\s+[A-Z]))")
_NUMBERED = {"No": "number", "Nos": "numbers", "Vol": "volume", "vol": "volume", "Ch": "chapter", "ch": "chapter",
             "Fig": "figure", "fig": "figure", "Sec": "section", "sec": "section", "Eq": "equation", "eq": "equation",
             "p": "page", "pp": "pages"}
_LATIN = [(r"\be\.\s?g\.(,?)", r"for example\1"), (r"\bi\.\s?e\.(,?)", r"that is\1"), (r"\bviz\.", "namely"),
          (r"\bcf\.", "compare"), (r"\bvs\.?(?=\s)", "versus"), (r"\b(?:ca|approx)\.\s?(?=\d|[a-z])", "around "),
          (r"\bc\.\s?(?=1\d\d\d\b)", "around "), (r"\bet al\.?", "and others"),
          (r"\betc\.(?=\s*$|[”\"'’)]*\s*$)", "et cetera."), (r"\betc\b\.?", "et cetera")]
_SECTION = (r"(?:chapter|book|part|volume|vol|act|scene|section|canto|letter|lecture|essay|appendix|figure|table|war|"
            r"number|phase|type|stage|class|level|grade|article|psalm|sonnet)")
_KINGS = ("Henry Louis George Charles Edward Richard James William Elizabeth Philip Frederick Napoleon Catherine "
          "Peter Paul Pius John Benedict Leo Gregory Clement Innocent Alexander Ptolemy Ramses Ferdinand Francis "
          "Joseph Leopold Maximilian Nicholas Ivan Urban Boniface Julius Constantine Christian Gustav Mary Otto").split()
_MONTH = (r"(?:January|February|March|April|May|June|July|August|September|October|November|December|Jan\.?|Feb\.?|"
          r"Aug\.?|Sept?\.?|Oct\.?|Nov\.?|Dec\.?)")
_UNITS = {"km/h": "kilometers per hour", "m/s": "meters per second", "mph": "miles per hour"}
_FRACTIONS = {"1/2": "one half", "1/3": "one third", "2/3": "two thirds", "1/4": "one quarter", "3/4": "three quarters",
              "1/5": "one fifth", "1/8": "one eighth", "1/10": "one tenth"}
_GLYPHS = {"½": "1/2", "⅓": "1/3", "⅔": "2/3", "¼": "1/4", "¾": "3/4", "⅛": "1/8"}
_COINS = {"$": ("dollar", "cent"), "£": ("pound", "p"), "€": ("euro", "cent")}
_IRREGULAR = {"p": "pence"}
_NOT_PLURAL = {"was", "is", "his", "as", "this", "has", "its", "us", "does", "perhaps", "always", "thus", "yes", "plus",
               "across", "towards", "besides", "sometimes", "afterwards", "unless", "whereas", "versus"}


def _money(m: re.Match) -> str:
    unit, small = _COINS[m.group(1)]
    whole, cents, scale = m.group(2), m.group(3), m.group(4)
    if scale:
        return f"{whole}{'.' + cents if cents else ''} {scale} {unit}s"
    out = f"{whole} {unit}" + ("" if whole == "1" else "s")
    if cents and len(cents) == 2 and int(cents):
        n = int(cents)
        out += f" and {n} " + (small if n == 1 and small != "p" else _IRREGULAR.get(small, small + "s"))
    return out


_YEAR = re.compile(
    rf"(?P<before>\b(?:[Ii]n|[Ss]ince|[Uu]ntil|[Dd]uring|[Yy]ear|[Ee]arly|[Ll]ate|{_MONTH}(?: \d{{1,2}}(?:st|nd|rd|th)?,?)?) )"
    r"(?P<year>1[1-9]\d\d|20\d\d)\b(?=[;:!?)]|[.,](?!\d)|$|\s+(?:the|a|an|and|by|when|was|were|he|she|they|we|it|his|her|"
    r"with|as|but|for|at|[A-Z][a-z]{2,})\b)")
_CITED = re.compile(r"(?<=\()(19\d\d|20\d\d)[a-z]?(?=\))|(?<=[a-z.], )(19\d\d|20\d\d)[a-z]?(?=[);])")


def _king(m: re.Match) -> str:
    n = roman(m.group(2))
    if not n or n > 40:
        return m.group(0)
    if m.group(2) == "I" and not re.match(r"\s*(?:[,.;:)’']|of\b|was\b|and\b|$)", m.string[m.end():]):
        return m.group(0)                               # "said Henry I will"
    return f"{m.group(1)} the {ordinal(n)}"


def _numbered_part(m: re.Match) -> str:
    n = roman(m.group(2))
    return f"{m.group(1)} {two_digits(n) if 0 < n < 100 else n}" if n else m.group(0)


# ----------------------------------------------------------------------------- one spelling, two sounds
_HELPERS = r"(?:to|will|would|can|could|shall|should|may|might|must|do|does|did|don['’]t|doesn['’]t|didn['’]t|" \
           r"won['’]t|can['’]t|cannot|couldn['’]t|wouldn['’]t|shouldn['’]t|let['’]s|let|please|never|not)"
_PAST = re.compile(r"\b(?:was|were|had|did|didn['’]t|went|came|said|took|gave|made|found|thought|knew|saw|sat|stood|"
                   r"yesterday|ago|\w{3,}ed)\b", re.I)


_ASKS = (r"(?:did|does|do|will|would|can|could|shall|should|may|might|must|let|make|made|help|helped|hear|heard|"
         r"watch|watched)")


def _read(m: re.Match) -> str:
    before, after = m.string[:m.start()], m.string[m.end():]
    word = m.group(0)
    if word[0].isupper() or re.search(_HELPERS + r"(?:\s+(?:also|only|just|now|even|often|always))?\s+$", before, re.I):
        # "had never read", "was not read" are past all the same
        if not re.search(r"\b(?:have|has|had|having|was|were|been|be|is|are|['’]ve)\s+(?:never|not)\s+$", before, re.I):
            return word
    if re.search(r"\b(?:have|has|had|having|been|be|being|was|were|is|are|['’]ve|well|widely)\s+(?:\w+ly\s+|never\s+|"
                 r"not\s+|once\s+|already\s+|just\s+|ever\s+|since\s+)?$", before, re.I):
        return "red"
    if re.search(rf"\b{_ASKS}\s+(?:the\s+|an?\s+|his\s+|her\s+)?\w+\s+$", before, re.I):
        return word                                     # "Did he read it?"
    if re.search(r"\bas\s+(?:I|we|you)\s+$", before, re.I):
        return word                                     # "as we read in Homer"
    if re.search(r"(?<!\bto )(?<!\band )\b(?!I\b|We\b|You\b|They\b|And\b|Or\b|But\b|Then\b|Now\b|So\b|If\b|When\b|"
                 r"Please\b|People\b|Children\b|First\b|Next\b|Finally\b|Just\b|Also\b|Never\b|Before\b|After\b|"
                 r"Once\b|Students?\b|\w+ly\b)[A-Z][a-z]*[a-rt-z]\s+$", before):
        return "red"                                    # "Seneca read it": the present would be "reads"
    if re.search(r"\b(?:he|she|it|who)\s+(?:\w+ly\s+|once\s+|then\s+|also\s+)?$", before, re.I):
        return "red"                                    # the present would be "reads"
    if re.search(r"\b(?:I|we|they|you|and)\s+(?:\w+ly\s+|once\s+|then\s+|also\s+)?$", before) and (
            _PAST.search(before) or re.search(r"\b(?:yesterday|ago|last (?:night|week|month|year|summer|winter))\b", after)):
        return "red"
    return word


_CLOSE_VERB = re.compile(
    r"(?:(?<=\bto )|(?<=\bwill )|(?<=\bwould )|(?<=\bcan )|(?<=\bcould )|(?<=\bmust )|(?<=\bshould )|(?<=\bnot )|"
    r"(?<=n['’]t ))close\b(?!\s+(?:to|by|friends?|relatives?|relations?|quarters|contact|attention|range))", re.I)
_CLOSE_OBJECT = re.compile(r"(?<!\bso )(?<!\bas )(?<!\btoo )(?<!\bvery )(?<!\bhow )\bclose(?=\s+(?:the|his|her|my|your|our|"
                           r"their|its|these|those|all|every|up|down|off)\b)", re.I)
_CLOSE_NOUN = re.compile(r"(?<=\bto a )close\b(?!\s+[a-z])", re.I)
_LEAD_METAL = re.compile(r"(?<=\bof )lead\b(?!\s+(?:the|to|[IVX\d]|electrodes?|wires?|placement|time|author))|(?<=\bmolten )lead\b|\blead(?=\s+(?:pipes?|pencils?|paint|"
                         r"poisoning|shot|bullets?|weights?|mines?|ore|roof|coffins?)\b)", re.I)
_WOUND_TURNED = re.compile(r"(?<!\bto )(?<!\ba )(?<!\ban )(?<!\bthe )(?<!\bhis )(?<!\bher )\bwound(?=\s+(?:up|down|round|"
                           r"around|through|(?:its|his|her|their|our|my) way|back|past|between|tightly|"
                           r"the (?:clock|watch|wool|thread|rope|string|bandage))\b)", re.I)
_WIND_TURN = re.compile(r"(?<=\bto )wind(?=\s+(?:up|down|round|around|the|it|his|her|through|its)\b)", re.I)
_TEAR_RIP = re.compile(r"(?:(?<=\bto )|(?<=\bwill )|(?<=\bwould )|(?<=\bcould )|(?<=n['’]t )|(?<=\bnot ))tear\b|"
                       r"(?:(?<=\band )|(?<=\bor )|(?<=\bthey )|(?<=\bwe )|(?<=\byou )|(?<=\bI ))tear(?=\s+(?:up|apart|off|"
                       r"out|away|it|them|the|his|her)\b)", re.I)
_BOW_BEND = re.compile(r"(?:(?<=\bto )|(?<=\bwill )|(?<=\ba low )|(?<=\ba deep ))bow\b(?!\s+and\s+arrows?)", re.I)


def _like(word: str, m: re.Match) -> str:
    return word.capitalize() if m.group(0)[0].isupper() else word


# An abbreviation's full stop that also ends the sentence is kept
_STOP = r"(?=\.(?:\s+(?-i:[A-Z])|\s*$))"


def english(s: str) -> str:
    """One sentence (or more) of English, respelled so that it is read the way a person would read it."""
    for a, b in _GLYPHS.items():
        s = re.sub(rf"(?<=\d){a}", f" and {b}", s).replace(a, b)
    s = re.sub(r"^([IVX](?=\.\s+[A-Z][a-z])|[IVX]{2,7}(?=\.?$|\.\s+[“\"'‘(A-Z]))",         # "XIV. Do not act as if"
               lambda m: two_digits(roman(m.group(1))) if 0 < roman(m.group(1)) < 100 else m.group(1), s)
    s = _TITLE.sub(lambda m: _TITLES[m.group(1) or m.group(2)], s)
    s = re.sub(r"(?<=[a-z] )St\.(?=\s*(?:[a-z,;]|$))", "Street", s)                       # "on Main St. yesterday"
    s = re.sub(r"\bSt\.?(?=\s+[A-Z])", "Saint", s)
    s = re.sub(r"\bJr\.?(?=\W|$)", "Junior", s)
    s = re.sub(r"\bSr\.(?=\W|$)", "Senior", s)
    s = re.sub(r"\b(No|Nos|[Vv]ol|[Cc]h|[Ff]ig|[Ss]ec|[Ee]q|pp?)\.\s*(?=\d|[IVXLC]+\b)",
               lambda m: _NUMBERED[m.group(1)] + " ", s)
    for pat, say in _LATIN:
        s = re.sub(pat, say, s)
    s = re.sub(rf"(?<=\d)\s?a\.?m(?:{_STOP}|\.?(?=\W|$))", " eh em", s, flags=re.I)
    s = re.sub(rf"(?<=\d)\s?p\.?m(?:{_STOP}|\.?(?=\W|$))", " P M", s, flags=re.I)
    s = re.sub(rf"\bB\.\s?C\.\s?E(?:{_STOP}|\.?(?=\W|$))|\bBCE\b", "B C E", s)
    s = re.sub(rf"\bB\.\s?C(?:{_STOP}|\.)|\bBC\b", "B C", s)
    s = re.sub(r"\bA\.\s?D\.|\bAD\b(?=\s*\d)", "eh dee", s)
    s = re.sub(r"(?<!\b[BDP] )\b(?:(?!I\.\s+[A-Z][a-z])[A-Z]\.\s?){1,4}(?=[A-Z][a-z])",
               lambda m: " ".join(re.findall(r"[A-Z]", m.group(0))) + " ", s)
    s = re.sub(r"([$£€])\s?(\d[\d,]*)(?:\.(\d+))?(?:\s?(hundred|thousand|million|billion|trillion)\b)?", _money, s)
    for a, b in _UNITS.items():
        s = re.sub(rf"(?<=\d)\s?{re.escape(a)}(?!\w)", " " + b, s)
    s = re.sub(r"(?<![\d/])(\d{1,2}/\d{1,2})(?![\d/])",
               lambda m: _FRACTIONS.get(m.group(1), m.group(1).replace("/", " ")), s)      # 24/7, the 10/20 system
    s = re.sub(r"\band/or\b", "and or", s, flags=re.I)
    s = re.sub(r"(?<![\d.,])\b(1[1-9]\d0|20\d0)['’]?s\b", lambda m: decade(int(m.group(1))), s)
    s = re.sub(r"['’](\d)0s\b", lambda m: _TENS[int(m.group(1))][:-1] + "ies" if m.group(1) > "1" else m.group(0), s)
    s = _YEAR.sub(lambda m: m.group("before") + year(int(m.group("year"))), s)
    s = _CITED.sub(lambda m: year(int(m.group(1) or m.group(2))), s)
    s = re.sub(r"\b(\d{1,2})(?:st|nd|rd|th)\b", lambda m: ordinal(int(m.group(1))), s)
    s = re.sub(r"\b(" + "|".join(_KINGS) + r") ([IVX]{1,6})\b", _king, s)
    s = re.sub(rf"\b({_SECTION}) ([IVX]|[IVXL]{{2,7}})\b(?!['’])", _numbered_part, s, flags=re.I)
    s = re.sub(r"\bread\b", _read, s, flags=re.I)
    for pat in (_CLOSE_VERB, _CLOSE_OBJECT, _CLOSE_NOUN):
        s = pat.sub(lambda m: _like("cloze", m), s)
    for pat, say in ((_LEAD_METAL, "led"), (_WOUND_TURNED, "wownd"), (_WIND_TURN, "wined"), (_TEAR_RIP, "tare"),
                     (_BOW_BEND, "bau")):
        s = pat.sub(lambda m, say=say: _like(say, m), s)
    return s.replace(".,", ",")
