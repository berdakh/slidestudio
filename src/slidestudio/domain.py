from uuid import uuid4
from copy import deepcopy


DEFAULT_NARRATOR_VOICE = "af_heart"  # for projects saved without a voice
NEW_PROJECT_VOICE = "am_echo"


def uid():
    return uuid4().hex


def layer(kind="Text", text="Your title"):
    return dict(
        id=uid(),
        kind=kind,
        text=text,
        x=140,
        y=400,
        w=1500,
        h=240,
        size=100,
        color="#20304a" if kind == "Text" else "#4272ed",
        start=0,
        length=300,
        offset=0,
        hidden=False,
        locked=False,
        mute=False,
        gain=100,
        asset="",
        rotation=0,
    )


def slide():
    return dict(id=uid(), title="Untitled", frames=300, bg="#ffffff", layers=[])


def project():
    from .delivery import DEFAULT

    s = slide()
    s["layers"] = [layer()]
    return dict(
        id=uid(),
        schema_version=1,
        title="New lecture",
        slides=[s],
        assets={},
        narrator_voice=NEW_PROJECT_VOICE,
        speech=dict(
            speed=0.80,
            pacing="Natural, calm",
            teaching=DEFAULT,
            frequency="Sparse",
            slide_pause=1.50,
            paragraph_pause=0.80,
            point_pause=0.60,
        ),
    )


def duplicate(s):
    d = deepcopy(s)
    for item in [d, *d["layers"]]:
        item["id"] = uid()
    return d
