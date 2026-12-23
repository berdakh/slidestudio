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
            speed=1.0,
            pacing="Natural",
            expression="Livelier",
            teaching="Professional",
            frequency="Sparse",
            slide_pause=2.0,
            paragraph_pause=1.2,
            point_pause=0.7,
            key_pause=2.0,
            ask_pause=3.0,
        ),
    )


def duplicate(s):
    d = deepcopy(s)
    for item in [d, *d["layers"]]:
        item["id"] = uid()
    return d
