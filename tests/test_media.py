import subprocess
from slidestudio.studio import Studio


def test_clip(qtbot, tmp_path):
    path = tmp_path / "test file.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=red:s=160x90:r=30:d=1",
            "-f",
            "lavfi",
            "-i",
            "sine=duration=1",
            "-c:v",
            "libx264",
            str(path),
        ],
        check=True,
    )
    original = path.read_bytes()
    w = Studio()
    qtbot.addWidget(w)
    w.show()
    w.attach(path, 0)
    assert w.obj["length"] == 30
    assert w.decoder(path, 15).pixelColor(10, 10).red() > 230
    w.change("copy")
    w.seek(12)
    w.split()
    assert w.obj["offset"] == 12 and w.obj["length"] == 18
    assert w.slides[0]["layers"][-1]["length"] == 30
    assert path.read_bytes() == original
    w.dirty = False


def test_audio_export(qtbot, tmp_path):
    from slidestudio.export import Job
    from slidestudio.media import probe
    import array

    path = tmp_path / "source.wav"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=0.5", str(path)],
        check=True,
    )
    w = Studio()
    qtbot.addWidget(w)
    w.s["frames"] = 30
    w.attach(path, 15)
    out = tmp_path / "mixed.mp4"
    job = Job(w.data, w.root, out, 1080)
    with qtbot.waitSignal(job.finished, timeout=20000):
        job.start()
    job.wait()
    w.dirty = False
    assert not job.error
    assert probe(out)["height"] == 1080
    pcm = array.array(
        "h",
        subprocess.check_output(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(out),
                "-ac",
                "1",
                "-ar",
                "48000",
                "-f",
                "s16le",
                "-",
            ]
        ),
    )
    assert max(pcm[:22000]) < 20 and max(pcm[26000:46000]) > 100


def test_import_and_detach(qtbot, tmp_path):
    from slidestudio import media, persistence
    from slidestudio.export import export
    import array

    w = Studio()
    qtbot.addWidget(w)
    w.root = tmp_path / "project"
    w.saved = True
    paths = []
    for ext in ("mp4", "mkv"):
        source = tmp_path / ("Lecture 01." + ext)
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=blue:s=160x90:r=30:d=1",
                "-f",
                "lavfi",
                "-i",
                "sine=duration=1",
                "-c:v",
                "libx264",
                "-c:a",
                "aac",
                str(source),
            ],
            check=True,
        )
        paths.append(source)
    w.import_paths(paths, True)
    assert len(w.slides) == 3 and w.i == 2 and w.s["title"] == "Lecture 01"
    assert w.s["frames"] == w.obj["length"] and w.obj["start"] == 0
    w.obj.update(offset=3, length=21, gain=70)
    w.detach_audio()
    video, sound = w.layers
    assert sound["offset"] == 3 and sound["length"] == 21 and sound["gain"] == 70
    assert sound["id"] != video["id"] and sound["asset"] == video["asset"]
    w.history(False)
    assert len(w.layers) == 1 and not w.obj["mute"]
    w.history(True)
    video, sound = w.layers
    sound.update(start=12, length=12)
    assert video["start"] == 0 and video["length"] == 21
    assert w.save()
    d = persistence.read(w.root / "manifest.json")
    assert d == w.data
    d["slides"] = d["slides"][-1:]
    out = tmp_path / "detached.mp4"
    export(d, w.root, out, 720)
    pcm = array.array(
        "h",
        subprocess.check_output(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(out),
                "-ac",
                "1",
                "-ar",
                "48000",
                "-f",
                "s16le",
                "-",
            ]
        ),
    )
    assert (
        max(pcm[:16000]) < 30 and max(pcm[21000:36000]) > 100 and max(pcm[41000:]) < 30
    )
    assert media.Decoder()(out, 5).pixelColor(10, 10).blue() > 220
