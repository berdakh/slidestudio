import wave
from types import SimpleNamespace

import numpy as np
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QFileDialog, QPushButton, QToolButton, QWizard

from slidestudio import personal_voice, presentation, professional, teaching_mode, tools
from slidestudio import persistence, recording_folders
from slidestudio.studio import Studio
from slidestudio.welcome import prefs


def test_corner_presentation_and_teaching(monkeypatch, qtbot, tmp_path):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    calls = []
    monkeypatch.setattr(
        presentation, "present", lambda editor, from_start=False: calls.append(from_start)
    )
    monkeypatch.setattr(teaching_mode, "teach", lambda editor: calls.append("teaching"))
    editor = Studio()
    editor.confirm = lambda: True
    qtbot.addWidget(editor)
    buttons = {
        button.accessibleName(): button
        for button in editor.corner_strip.findChildren(QToolButton)
    }
    present = buttons["Present from current slide"]
    present.click()
    present.menu().actions()[1].trigger()
    buttons["Teaching Mode"].click()
    assert calls == [False, True, "teaching"]


def test_minimal_button_restores_panels(monkeypatch, qtbot, tmp_path):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    editor = Studio()
    editor.confirm = lambda: True
    qtbot.addWidget(editor)
    panels = (editor.left, editor.timeline_dock, editor.right)
    for panel, visible in zip(panels, (False, True, False)):
        panel.setVisible(visible)
    editor.ribbon.setCurrentIndex(2)
    button = next(
        button for button in editor.statusBar().findChildren(QToolButton)
        if button.text() == "Minimal"
    )
    button.click()
    assert tuple(not panel.isHidden() for panel in panels) == (True, False, False)
    assert editor.ribbon.currentIndex() == 0
    button.click()
    assert tuple(not panel.isHidden() for panel in panels) == (False, True, False)
    assert editor.ribbon.currentIndex() == 2


def test_tour_can_be_reopened_from_help(monkeypatch, qtbot, tmp_path):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    editor = Studio()
    editor.confirm = lambda: True
    qtbot.addWidget(editor)
    seen = []

    def inspect():
        dialog = QApplication.activeModalWidget()
        if isinstance(dialog, QWizard):
            seen.append(dialog.currentPage().title())
            dialog.next()
            seen.append(dialog.currentPage().title())
        if dialog is not None:
            dialog.reject()

    for _ in range(2):
        QTimer.singleShot(80, inspect)
        editor.commands["First-time tour"].trigger()
    assert seen == ["Open or start a lecture", "Prepare your slides"] * 2
    assert prefs().value("firstTourSeen", type=bool)


def test_project_folder_and_automatic_versions(monkeypatch, qtbot, tmp_path):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    editor = Studio()
    editor.confirm = lambda: True
    qtbot.addWidget(editor)
    projects = tmp_path / "lectures"
    settings = recording_folders.FolderSettings(editor)
    qtbot.addWidget(settings)
    settings.path.setText(str(projects))
    settings.interval.setCurrentIndex(settings.interval.findData(10))
    settings.accept()
    assert editor.version_timer.interval() == 600_000 and projects.is_dir()
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *args: args[2])
    assert editor.save()
    assert editor.root.parent == projects
    editor.narrator.script.setPlainText("First automatic version.")
    editor.backup_version()
    editor.backup_version()
    versions = persistence.versions(editor.root)
    assert len(versions) == 1
    assert persistence.read(versions[0]) == editor.data
    assert not persistence.read(editor.root / "manifest.json")["slides"][0].get("notes")
    editor.narrator.script.setPlainText("Second automatic version.")
    editor.backup_version()
    assert len(persistence.versions(editor.root)) == 2


def test_personal_voice_from_narration_panel(monkeypatch, qtbot, tmp_path):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    editor = Studio()
    editor.confirm = lambda: True
    def fail(error):
        raise AssertionError(str(error))

    editor.error = fail
    qtbot.addWidget(editor)
    editor.narrator.script.setPlainText("The current crosses the resistor.")
    editor.data["speech"]["teaching"] = "Professional"
    sample = tmp_path / "sample.wav"
    with wave.open(str(sample), "wb") as output:
        output.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
        output.writeframes(b"\x00\x10" * 24000)
    monkeypatch.setattr(personal_voice, "available", lambda: True)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(sample), "WAV"))

    calls = []
    class Audio:
        def detach(self):
            return self

        cpu = float = contiguous = detach

        def numpy(self):
            return np.full(24000, 0.25, dtype=np.float32)

    def condition(reference):
        calls.append(reference)
        return SimpleNamespace(sr=24000, generate=lambda _: Audio())

    monkeypatch.setattr(personal_voice, "conditioned_model", condition)

    def process(window, request, callback):
        mode = request.pop("mode")
        callback(tools.process(mode, tmp_path, **request), tmp_path)

    monkeypatch.setattr(professional, "run", process)
    button = next(
        button
        for button in editor.narrator.findChildren(QPushButton)
        if button.text() == "Use my voice…"
    )
    button.click()
    assert calls == [str(sample)]
    narration = next(layer for layer in editor.layers if layer.get("narration"))
    assert narration["voice"] == personal_voice.VOICE
    assert narration["text"] == "My voice"
    assert str(sample) not in str(editor.data)
