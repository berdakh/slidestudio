# SlideStudio Professional 2.2.0 • Linux x86-64

## Teaching tools in 2.2

- **Draw → Magnifier** gives a 2× lens while you drag. Record the path to include it in playback and exported video.
- **Insert → Scientific Drawing** previews axes, waves, functions of x and vectors. Select an existing plot and reopen the command to change its expression or range.
- **Insert → AI Diagram** drafts process steps locally with Qwen3 VL. You can also enter two to six steps manually. Check the labels before inserting editable shapes, text and arrows.
- **Insert → Equation Library** saves named LaTeX and MathText expressions on this computer. Select an equation first to reuse its source. Inserting makes an independent copy.
- **Edit → Smart Audio** scans a selected clip for quiet intervals and optionally uses local Whisper Tiny for English fillers and adjacent repetitions. Listen and check the ranges to remove. Video and linked clips require whole-slide cuts, which shorten all tracks together. Ctrl+Z restores the edit. Speech recognition is approximate and can miss or misidentify words.

## Test devices and record your own voice

Open **Settings → Microphone, speakers and camera**. Choose a microphone, speak during **Test mic · 5 s**, then click **Play mic sample**. Use **Play test tone** to check the selected speaker. **Preview camera** runs until you stop the test or close the panel. Opening the panel never starts recording. The test sample stays in memory and is cleared on close. Save stores local choices without changing system defaults. Install the Ubuntu package `pulseaudio-utils` if `pactl` or `paplay` is missing.

In the Narration panel, **Record my voice** starts at the beginning of this slide and only offers microphone capture. Test, select **Start recording**, speak, then select **Finish and insert**. The new audio is a separate track. Mute existing narration if you don't want both voices to play. Use the full **Record** workspace for screen, system sound or webcam capture. Those inputs remain off until selected. The preferred devices are listed first.

A webcam can expose a separate metadata node. The camera list checks the capture capability of each Linux device node before offering it. If a webcam fails its preview, try another listed camera and check whether another application is using it.

## Record and edit voice on the timeline

Place the playhead and click the red microphone next to playback. For an unsaved lecture, the first recording automatically creates a dated project in your Documents folder under **SlideStudio**. Change the location or turn off automatic creation in **Settings → Projects and backups**. Saved lectures keep their own folders. Click **Stop** to insert a separate microphone take at that frame. Esc cancels insertion. Original recordings stay in the project recordings folder. Press Ctrl+S to save timeline edits. Use **Settings → Projects and backups → Open current project folder** to find the files. The inline recorder uses the saved microphone and processing settings. Use the full recorder for timed handwriting or camera capture.

To remove a short “um”, point at the sound on an audio row and scroll up to zoom in. Scroll down to zoom out. The timeline stays aligned across tracks. Scroll over the names on the left for normal vertical scrolling. Hold Shift and drag over the sound, refine the colored handles and right-click **Delete range**. Edits use whole frames (about 33 ms at 30 fps). Zoom works on separate takes and the combined Voice row.

- Right-click the track name or waveform and choose **Delete voice track**. This removes that audio layer, including a generated narrator layer if selected. Ctrl+Z restores it. Locked or linked layers are protected.
- Click **Range** or hold Shift and drag either direction across audio. Adjust either colored edge. Right-click and choose **Delete range** to close the gap within that take or **Cut range** to keep the section for **Paste at playhead** in this project. The original file stays intact. Remaining pieces can be edited separately.
- **Audio → Single Voice track** shows unlinked microphone takes together. Range edits in this view shift later microphone audio together. Other media and slide timing stay in place on deletion. Right-click overlapping takes to choose one by number and time. Switch back to separate rows to trim or move individual takes.

## Voice processing and pen input

In **Settings → Microphone, speakers and camera**, start with Medium noise suppression and Auto mic volume. Compare the five-second sample before saving. All three effects start off. Automatic gain changes the recorded signal only. Echo cancellation uses the selected speaker monitor as a live reference. Choose the output actually playing sound, or switch this option off if using headphones. The reference is not saved separately. The effects are baked into new microphone recordings, including voice-only takes. Leave them off to keep raw microphone audio.

Use **Draw → Pen** or **Highlighter** on the slide. Choose color and width for the active tool. Pen pressure works when the desktop reports tablet input. Finger events are ignored in drawing mode. A mouse works at fixed width. Use **Eraser**, a stylus eraser or a right button to erase strokes. Press Esc to resume selection. Ctrl+Z undoes a drawing edit. During recording, draw on the slide preview and open **Ink** for pressure, color, width and eraser. Erasing ends that stroke at the current frame so earlier video keeps the handwriting.

## Teaching styles

Open **AI Studio → Voice & pronunciation**. Select the voice, teaching style and opening frequency, then choose **Preview voice**. Choose **Apply voice settings to editor** before generating a new take. Existing audio stays unchanged until you regenerate it.

New projects default to **Echo** (US English) at the **Natural** pace with the **Professional** style, which adds no openings. Choose **University Professor** and **Sparse** for openings on slides 1, 4, 7 and so on. Older projects without a teaching preference keep their original wording. The opening is separate from the notes and is included in produced script captions. Only English voices use teaching openings.

| Style | Spoken introduction | Pause after opening |
| --- | --- | --- |
| Professional | No extra words | None |
| University Professor | Points out a concept or distinction | 0.55 s |
| Conversational | Invites the listener to consider an idea | 0.40 s |
| Storytelling | Sets a scene | 0.70 s |
| Interactive Tutor | Asks a reflection question | 2.50 s |

**Every slide**, **Occasional**, **Sparse** and **Off** set automatic openings to every slide, every second slide, every third slide or none. To override an individual slide, use **Edit opening** in AI Studio. Save an empty opening to skip that slide or use **Use automatic** to reset it. **Off** disables custom openings too. Changes to the preview text are temporary.

The default suggestions use local rules for equations, graphs, measurements and other contexts. **Suggest with local Qwen3 VL** uses the optional installed model. Review the wording before saving. Voice choice, pronunciation, question pauses and slide timing remain separate controls.

## Local error history

Open **Help → Error logs** to review errors and warnings across sessions. Click **Refresh** after a problem. Search by date or operation, or select **All events** to see session starts and available build information. **Copy shown** and **Save report** include just the filtered entries. Nothing is automatically uploaded.

**Open log folder** opens `$XDG_STATE_HOME/slidestudio/logs` (normally `~/.local/state/slidestudio/logs`). SlideStudio keeps `editor.log` and two older copies of about 512 KiB each. Old entries expire as files rotate. Save a report to keep a particular incident. The viewer reads entries written in the new format. It uses categories and source locations instead of raw error messages to avoid including project contents. Some failures have only a general description.

A native crash can leave a separate Python stack trace. On the next launch, check `native-crash.previous.log`. These traces and the FFmpeg logs in each take folder can contain local paths. They are excluded from the viewer's reports. Review them before sharing. Forced termination and power loss may leave no final log entry.

## Linux health and recovery

On Pop!_OS 22.04 or Ubuntu 22.04, open **Help → System health and recovery** for editor memory use, queued exports, saved versions and recoverable drafts. The window refreshes counters every two seconds. Click **Refresh drafts** to rescan. **Copy system summary** copies only the counters, runtime versions and display backend shown above the buttons. No project text, paths or logs are copied. Nothing is uploaded.

A delayed editor heartbeat of ten seconds or longer is recorded locally in the editor log. This helps diagnose stalls and does not restart the editor. If a recording ends with more than six frames between the shortest and longest track endpoints, review the timeline before publishing. Different end times alone do not measure lip sync.

## Learn the workspace

Open **Help → Tutorial and command guide** (Shift+F1) for 12 short lessons. Search by command or topic while keeping the editor available. Hover over a ribbon control or menu command for a hint. F1 still opens Quick start.

- **Lecture → Edit script** opens a resizable writing window. Ctrl+Enter applies changes and Esc cancels. Regenerate existing narration after changing the script.
- **Ribbon** on the bottom bar or **Ctrl+Shift+R** hides both the tabs and commands. Use the same control to restore them. **Ctrl+F1** collapses just the icons. **Ctrl+Shift+M** toggles the menu separately.

## Corner toolbar

SlideStudio opens a walkthrough for a new user profile. To run it again, choose **Help → First-time tour**.

Click **Present** beside Undo and Redo to start at the current slide. Open its arrow menu to choose **Present from start**. The neighboring **Teaching Mode** button opens the teaching workspace.

Use **Minimal** in the bottom bar to keep the slide list and canvas in view while hiding the timeline and inspector. Click it again to restore your previous panels.

## Personal voice narration

**Narration → Use my voice…** generates the current slide's script using a clean WAV recording of your own voice. The sample stays on your computer. SlideStudio adds the generated audio to the slide and uses the project's script pacing and speaking rate.

Choose **Install** the first time you use this feature. SlideStudio installs `chatterbox-tts` 0.1.7 in a separate environment and downloads the English model from [ResembleAI/chatterbox](https://huggingface.co/ResembleAI/chatterbox). Setup needs internet access and several GiB of free disk space. Narration runs offline after setup. Built-in voices use Kokoro, except Alba and Stuart.

## Alba and Stuart

**Alba** is an English voice from Kyutai's [Pocket TTS](https://huggingface.co/kyutai/pocket-tts-without-voice-cloning). **Stuart** is a male voice from the same model. Choose **Install** beside **Pocket TTS** in the model manager the first time. SlideStudio installs `pocket-tts` 4.0.1 and a CPU build of PyTorch in a separate environment, then downloads the model and both voices. Narration runs offline after setup and does not need a GPU. Setup asks for this only when a project uses one of these voices. **GPU & AI Setup** does not install it.

At **Natural, calm** both read at the voice's own speed. The other paces and the manual speaking rate stretch or shorten the recording slightly. The same words always get the same reading, so a retake keeps its timing unless you change the text or speed.

The model and Alba's voice are licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), so credit them when you publish, for example *Narration: Pocket TTS by Kyutai, voice by Alba MacKenna (CC BY 4.0).* Stuart's voice comes from a [LibriVox reader](https://github.com/OwenTyme/voice-zero) and is CC0, so credit only the model.

## Narration pacing and PowerPoint import

**Question pause style (English)** changes silence only. Professional follows your script. Conversational, Expressive and Storytelling add 0.45, 0.65 or 0.80 seconds after the first question. Written pauses take priority. Regenerate existing narration to replace earlier audio.

In **Narrate → Voice** (Voice settings), set pauses for the current project. With the **Manual** reading pace, new projects start with 2.00 seconds between slides, 1.20 before a new paragraph and 0.70 before a bullet or numbered point. Existing projects without saved pause settings use 0.90, 0.60 and 0.35 seconds respectively. Start each paragraph or point on a new line. Use a marker such as `•`, `-` or `1.` followed by a space. Blank lines do not multiply the silence. Set any interval to zero to turn it off. A written `[pause 1.2]` at the end of a line overrides its automatic gap. Regenerate the narration to apply changes. Slide holds use 30 fps, retain a short final tail, and respect longer media tracks. Recorded and imported audio stays untouched.

### Reading pace

**Reading pace** in the same settings adds natural ways to read a script. New projects use **Natural**. **Manual (settings below)** keeps the speaking rate and pauses you set, and existing projects without a reading pace stay on it.

| Reading pace | Words per minute, about | After a sentence | Before a paragraph | Before a point |
| --- | --- | --- | --- | --- |
| Natural | 155 | 0.45 s | 1.20 s | 0.70 s |
| Natural, calm | 143 | 0.60 s | 1.30 s | 0.90 s |
| Natural, slow | 132 | 0.80 s | 1.60 s | 1.10 s |

The voice reads a sentence at a time and rests after each one. Rests vary slightly and are longer after a long sentence or a question. Every English voice reads at a similar pace except Nicole, a whisper, which is slower, and Alba, which is a little faster. Stuart is close to the others. A natural pace replaces the speaking rate and the paragraph and point pauses. The pause between slides, question style, teaching style, pronunciations and written `[pause]` cues still apply, and a written pause replaces the rest after its sentence.

English narration also expands titles, years after words like *in* or *since*, citations, Roman numerals and references such as *Fig. 3*, and picks the sound of *read*, *close* and *lead* from nearby words. Scripts and captions keep your text. Numbers with units keep their usual reading. **Use my voice…** follows the pauses and keeps your recorded pace. Regenerate narration to hear a change.

### Time to think

Type `[think]` in the notes after a key idea and `[ask]` after a question to the class. They add 2 and 3 seconds of silence. Change both lengths for the project in **Narrate → Voice**. The marks are never spoken and never appear in captions. **Produce lecture** and the course queue keep the silence outside the sentence, so captions stay in step with the words and the highlight stays on the slide while students think.

### Pitch

**Livelier** widens the rise and fall of the narrator's voice by 30% without changing its timing. New projects use it. Existing projects stay on **Standard** until you change them in **Narrate → Voice**. It needs the `pyworld-prebuilt` package, which installs with the Kokoro runtime. If you installed Kokoro earlier, install it again in **Models**. Without the package, narration keeps its standard pitch and the log says so. It does not apply to **Use my voice…**.

### Pointer and highlight

**Match laser to spoken topics** moves a dot to the text the narrator is talking about and highlights it. Lines without a clear match get no pointer. Automatic matching is a starting point only. On the 1,689 sentences of four lectures with hand-checked targets, 41% of the automatic pointers were right, and they covered 21% of the sentences that needed one. The earlier matching was right 18% of the time.

Always check the result. Choose **Narrate → Pointer targets** to see each sentence of the current slide and pick what it should highlight, or **No pointer**. Your choices are saved with the slide and used again when you produce it. Highlights need slides imported with this version. Decks imported earlier show the dot alone.

Open a PowerPoint file as **Rendered pages** for the closest visual match using LibreOffice. Choose **Editable objects** for simpler shapes, text and pictures. The importer reads slide and inherited solid backgrounds and transparent shapes. Complex artwork, gradients and font substitutions can still differ. Open a fresh copy to reimport an older project without losing existing edits.

## Try 2.2 on the preview branch

Close the app first. From an existing clean clone on main, run this once.

```bash
cd ~/slidestudio && git fetch origin && git switch feature/v2-professional && ./install.sh
```

The branch is separate. Installing it replaces the system launcher and package for earlier releases. The 2.2 runtime has its own Python environment. Recheck optional AI components after updating. Work on copies of existing lectures when trying new formatting.

- Select an object and open its contextual tab at the end of the ribbon. Double-click text to type. Ctrl+B, Ctrl+I and Ctrl+U format a selection. Text reveal uses the layer style during playback.
- Use **Presets** to switch between six layouts. **View** provides grid and ruler controls. Click **Fit slide** above the canvas or press **Ctrl+0** to center the entire slide. **View → Center slide** (Ctrl+Shift+0) keeps your zoom level. Scroll over the canvas for 5 percentage points per wheel step, or hold Ctrl for 10. Zoom ranges from 30% to 300% of the fitted size. Middle-drag to pan an enlarged slide. Each dimension stays centered when it fits. Scrolling over audio still zooms the timeline. These view controls leave slide content and exports unchanged.
- Toggle the top menu with **Ctrl+Shift+M**, **View → Menu bar** or the **Menu** button on the bottom bar. **Ctrl+F1** independently collapses the ribbon. The menu preference follows you across projects and restarts.
- **New tab** and **Open tab** keep each project and its undo stack separate. Closing the active project returns to another open project. Select multiple thumbnails with Shift or Ctrl, then drag, duplicate, copy or remove them together.
- In the right pane, pin the current inspector, search layers or reuse imported media. Use the slide navigator to switch between thumbnails, grid and outline.

## 2.1 editing and X11

On the preview branch use `git pull --ff-only && ./install.sh`. Launch normally on Pop!_OS 22.04. For an explicit native X11 check run `slidestudio-professional --x11 --desktop-check`. This tests Qt, preview and rendering without recording your screen. Use Record → Test X11 to consent to a one-frame screen test. The frame is discarded. Record lists X11 monitors separately when available. In Wayland sessions launch normally and use the system screen chooser. The launcher does not switch sessions.

- Click an object or timeline clip to inspect it. Pin keeps the current pane open. The three status bar toggles reclaim canvas space, including when the ribbon is hidden. Adjust thumbnails with Size.
- Use Home for whole-layer type, color, alignment and line spacing. Double-click text and select a range for floating emphasis controls. Ctrl+Enter commits and Escape cancels.
- Use Layout beside New Slide for visual previews. Blank on the ribbon inserts an empty slide. Shift-select objects and use Align for equal gaps. Alt-drag temporarily bypasses snapping.
- Media supports dragging an imported item onto the canvas. Movies and sounds appear on their own layers. The timeline shows video thumbnails, attached sound, separate waveforms and a color per clip type.
- Review → Models installs optional Kokoro and Whisper weights and their Python runtimes including ONNX Runtime. These downloads require internet access. Inference runs locally. Manim is a separate optional dependency for scene rendering.

## Settings → GPU & AI Setup

Opening the panel scans the current desktop, GPU identifiers, actual H.264 support and installed components. Choose **Detect, Install & Test** and review the system package list before continuing. Desktop authorization applies only to missing system packages. No GPU drivers are changed. Plan for about 2.5 GiB of model files plus temporary space and Python packages. Python libraries install into the current private environment. The Debian and AppImage launchers share it.

The setup checks SHA-256 digests and leaves mismatched files untouched. It reuses verified files. Setup shows the active group, file, downloaded size, average speed and elapsed time. Percentage and time remaining refer to the current file when its size is available. A warning appears after 15 seconds without new bytes. **Stop download** discards the incomplete file and keeps verified files. Run setup again to retry. **Stop after step** waits for other operations to finish. **Test all** runs without downloads. It checks speech synthesis, both Whisper sizes using generated narration, visual drafting, motion matching, presenter masking and a 720p Manim animation. Tests use temporary generated inputs. A successful GPU encode does not imply CUDA inference. Use **Copy report** for troubleshooting and restart SlideStudio after installation.

## Try the editor

- **Start → Open starter project** creates a fresh 15-second example with three slides, editable text, a four-note WAV and a waveform video with sound. The bundled source builds the media locally with FFmpeg. No model download is required. Press Play on a slide, then use Save As to keep a copy.
- The top-right **New Slide** button works when Slide studio is hidden. Use its arrow for layouts or **Video on new slide**. Each chosen media file gets a new slide immediately after the selection. Right-click a video to detach its audio.
- **Panels** toggles the slide list, inspector and timeline. **Ctrl+F1** or a double-click on a tab collapses the ribbon commands. The compact setting persists. F11 toggles focus mode.
- Select a thumbnail or canvas object and use Ctrl+C, Ctrl+X and Ctrl+V. Slide and layer copies keep their editable content across open project tabs in this session. Paste external images or plain text onto the canvas. While typing, shortcuts apply to the text editor. Right-click a slide or object for more actions.
- **File → Import slides** inserts a page or inclusive range from PPTX, PPT or PDF into the current project. Choose simplified editable PowerPoint objects or rendered pages. PPT and rendered PowerPoint pages require LibreOffice.
- **File → Export slides** saves the current frame as PNG, PDF or PPTX. Full-deck PDF and PowerPoint exports use a still from the middle of each slide. PPTX includes speaker notes. These snapshots flatten layers and omit motion and audio. Save the project for editing or export MP4 for playback.
- Paste one formula in the resizable LaTeX or MathText editor. Optional dollar signs and display delimiters are removed and line breaks become spaces. The restricted LaTeX renderer accepts up to 600 characters and requires a working pdflatex installation.


## Recommended installation and updates from Git

On Pop!_OS or Ubuntu 22.04 amd64, install Git and curl once. Use the same checkout for future updates. Close SlideStudio before installing.

```bash
sudo apt install git curl
git clone --branch feature/v2-professional https://github.com/berdakh/slidestudio.git ~/slidestudio
cd ~/slidestudio
./install.sh
```

Launch **SlideStudio Professional** from Applications. Right-click its dock icon to add it to Favorites. For an optional desktop shortcut after installation run `./install.sh --shortcut`. If prompted, right-click the shortcut and choose **Allow Launching**. Desktop icons must be enabled.

For each update run

```bash
cd ~/slidestudio && git pull --ff-only && ./install.sh
```

Run `./install.sh --status` to see the installed Debian commit, current checkout and changes since installation. It does not fetch. Run `slidestudio-professional --doctor` for the launcher revision and runtime checks. Earlier packages without a revision appear as unknown until the first Git install.

The installer builds a Debian package from committed files in a temporary directory using the pinned private Python. Allow several GiB free and internet access for build dependencies. Only apt runs with sudo. It reinstalls same-version builds when the commit changes and skips an identical installed revision. Tracked edits stop installation. Untracked files are excluded. A failed pull stops the command before installation. The standalone AppImage is updated separately. Maintainers can use `BUILD_APPIMAGE=1 ./install.sh --build-only` to produce both packages in the parent directory without installing.

## Pop!_OS 22.04 and Ubuntu 22.04

Choose either package. Each contains CPython 3.12.16 and the pinned core wheels. System Python stays unchanged. Allow 2 GiB free for setup, plus space for media and optional models. Run the editor as your desktop user. The first launch creates a shared per-user installation for both formats under `~/.local/share/slidestudio` (or XDG_DATA_HOME). No Python package download is needed. System packages and optional AI models may need internet.

### Debian package

```sh
sudo apt install ./SlideStudio-2.2.0-amd64.deb
slidestudio-professional
```

### AppImage

The AppImage uses system FFmpeg, fonts, desktop and audio libraries. On a standard Pop!_OS desktop, install the following prerequisites if missing.

```sh
sudo apt install ffmpeg libseccomp2 libxcb-cursor0 libxkbcommon-x11-0 libxcb-icccm4 libxcb-keysyms1 libxcb-shape0 libxcb-xinerama0 libegl1 libgl1 libpulse0 fonts-dejavu-core
chmod +x SlideStudio-2.2.0-x86_64.AppImage
./SlideStudio-2.2.0-x86_64.AppImage
```

If FUSE cannot mount the image, run `./SlideStudio-2.2.0-x86_64.AppImage --appimage-extract-and-run`. This mode needs additional temporary storage. Optional PowerPoint conversion uses libreoffice-impress. The recording section below lists portal and GStreamer packages.

### Verify your desktop

After setup, run `slidestudio-professional --doctor` and `slidestudio-professional --desktop-check`, or pass the same flags to the AppImage. Use `--repair` for a local reinstall. Uninstall the Debian package with `sudo apt remove slidestudio-professional`. Per-user files and projects are retained. Keep backups of existing projects.

### Build from source

On a Linux amd64 build machine with Python 3.12, pip, curl, dpkg-deb and squashfs-tools, run `BUILD_APPIMAGE=1 bash scripts/build-deb.sh`. Both artifacts are written one folder above the repository. The build checks SHA-256 pins for the standalone interpreter, AppImage runtime and core dependency wheels. If the continuous runtime changes, put the verified fedfad5 binary at `$SLIDESTUDIO_CACHE/runtime-x86_64` or review the new runtime before updating the pin. Run `bash scripts/test-deb.sh` and `bash scripts/test-appimage.sh`.

The GitHub checkout contains source and example metadata only. Packages work without private example media. The core tests create temporary fixtures for absent examples. Long sample export scripts require the original narrated examples.

## 1.7 • Academic editing and production

Use **Ctrl+K** to find the commands below. Older schema 1 projects keep their original layer defaults. Save a copy before editing. Older releases may ignore effects added in 1.7.

1. **Workspace** saves and restores panel layouts, offers high contrast and toggles focus with F11. Select an enabled command in Find, enter a free Ctrl/Alt/Meta combination and assign it. Assign an empty key to unbind.
2. **Timeline** adds smooth, eased and held keyframes and a wipe in clip settings. Select the incoming clip and use Crossfade to select an earlier overlapping unlocked clip. This applies opposing fades across the overlap.
3. **Voice Studio** previews the English spoken form of common quantities and abbreviations. Check ranges, minus signs, formulas and dates carefully. Save edits before invoking another feature. Generate a sentence-timed take before retaking a sentence at a different speed. New Kokoro choices include Sky, Nicole and George. Whisper differences are review prompts, not proof of a numerical error.
4. **Slide design** applies layouts or propagates marked static elements and a background. Editable PPTX import adds basic shapes and table cells with simple colors. Office Math may become plain text or be omitted. Use rendered pages for complex equations and slide masters. Saving creates a SlideStudio project, without writing back to PowerPoint.
5. **Science lab** adds 16 editable animations. MiniLM optionally selects a preset from a description. Import a numeric CSV with optional header or a real NPY array, one sample per row. Select a one-based column, sample rate and passband. The ideal FFT bin mask operates on the whole record. Traces scale independently and retain extrema at reduced resolution. Only the drawn traces and settings are saved. Keep your raw data separately. Four sentences synchronize the four traces during production.
6. **Teaching assistant** uses local Qwen3 VL for ten tasks, including quiz drafts, worked examples and translation. Review calculations and answers before applying. Instructor drafts are saved in the project and portable backups.
7. **Audio mixer** shows input peaks and adjusts gain, mute and solo. Apply EQ, gate or compression to audio clips to make new WAV copies. Detach video audio first. Preview the applied mix after closing the mixer.
8. **Recording studio** can mirror slides, live ink and an optional camera preview onto a chosen display. **Identify displays** briefly shows the monitor numbers used by the recorder. Choose **Open teleprompter window**, drag it to another display, and adjust **Text size**. Closing the window returns the same notes and scroll controls to the recording panel. The audience view omits embedded video playback. Use a rehearsal to confirm display selection and privacy before screen capture.
9. **Project tools** compares versions, checkpoints edits, finds missing media by SHA-256 and creates ZIPs of the current manifest and referenced assets. Extract into an empty folder before opening manifest.json. Backups exclude edit history and unused files.
10. **Publishing center** queues 720p, 1080p and UHD copies in a new directory. Captions supply SRT, WebVTT and transcript output. Review youtube.txt for chapter eligibility. Use Lecture Director for series and Moodle SCORM. No remote upload is performed.

With PYTHONPATH=src and the development environment active, run `python scripts/lab_example.py OUTPUT_DIR` with local models. For synthetic CPU endurance checks run `python scripts/endurance17.py long.mp4 360` or `python scripts/endurance17.py uhd.mp4 2160` using new output names. These export sparse audio and static slides, then verify frame counts, audio length, chapters and full decode.

## 1.6 • AI Lecture Production Edition

1. On the Home ribbon choose **Lecture Director**. Under Manage models install Kokoro and MiniLM. Install Qwen3 VL for missing notes and PDF slides, and Whisper for speech-derived captions. These separate downloads run locally. No paid API is required.
2. Add a PPTX, PowerPoint deck, compiled Beamer PDF or saved project and choose an output folder. Remove any extra rows you do not want to produce. Standard PowerPoint conversion uses LibreOffice Impress. For simple PPTX slides, Simplified editable PPTX imports basic text and pictures without LibreOffice. Inspect the result for layout differences.
3. Choose the narrator and caption source. Voice & pronunciation supports a term dictionary, playback rate, preview and sentence retakes. Use **double asterisks** around a short phrase for slower, louder emphasis and `[pause 0.6]` for pauses. Emphasis makes separate speech chunks, so listen for joins. Check equations, numbers and technical words. To approve drafts before generation, open the deck in the editor and use Draft & review open project.
4. Smart zoom and pan uses matching text regions and timed laser cues. Captions and presenter overlays stay fixed. Hide the focus layer to suppress a shot. Unmatched regions remain at normal scale. Scientific animation uses MiniLM to select an editable illustration. New options show an EEG alpha burst, an event-related potential and a frequency response. These are illustrative curves, not measured signals.
5. Choose Generate lecture. Each result gets a separate editable project. With video, subtitles and Moodle enabled, the folder includes lecture.mp4, lecture.srt, chapters.txt, transcript.txt and Moodle-SCORM.zip. Check the result before importing the student ZIP as a SCORM 1.2 activity. The transcript is derived from captions. Share only the student package with learners. Source projects include instructor notes. Publishing does not upload to an LMS.
6. The Start dashboard shows narrated slide counts, duration, an MP4 presence indicator and recovery status. Use the engineering and neuroscience templates to start a new lecture.

### Editing recordings

- Select an unlocked audio layer or video with audio. Edit → Transcript cuts runs Whisper Tiny. Double-click a passage to seek. Check passages and confirm to ripple-delete the same intervals across the slide. Trim silence uses the same review window with quiet gaps of at least 0.65 seconds and five frames of padding at either end. Undo restores a cut. Locked clips may prevent edits. Source notes remain unchanged, so review scripts before regenerating narration.
- Edit → Enhance voice creates a separate stereo WAV with high-pass filtering, spectral noise reduction and loudness normalization targeting −16 LUFS. Detach audio first for video. Run sentence retakes before destructive timing changes or enhancement. Original files are retained.
- Record with the existing teleprompter, then select the camera clip and choose Record → Presenter. Use the original circular crop or install MODNet for local matting and horizontal centering. This runs after recording and creates a 384 × 384 transparent FFV1 overlay. Long clips need additional disk space. Try a short clip before processing an entire lecture.
- Local startup and exception logs are in `$XDG_STATE_HOME/slidestudio/logs` (normally ~/.local/state/slidestudio/logs). Inspect logs before sharing. Logs are not transmitted.

### Model choices

The main path uses [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M), [Qwen3 VL](https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct), MiniLM and [Whisper](https://github.com/openai/whisper). The optional [MODNet](https://github.com/ZHKKKe/MODNet) path uses the [Xenova ONNX conversion](https://huggingface.co/Xenova/modnet). Source model licenses include Apache 2.0 for Kokoro, Qwen3 VL and MODNet, and MIT for Whisper. Review the specific voice and conversion terms for your distribution. Optional Manim support remains separate. [Qwen3-TTS](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice), [DeepFilterNet](https://github.com/Rikorose/DeepFilterNet) and [Piper](https://github.com/OHF-Voice/piper1-gpl) are candidates only. They have not been quality-tested or integrated. This build favors the tested CPU speech pipeline and FFmpeg audio filters.

Run `PYTHONPATH=src QT_QPA_PLATFORM=offscreen .venv/bin/python scripts/director_stress.py /path/to/new-folder` after installing the models for a 50-slide 720p test and single-slide rebuild. The output path must be new.

## Export and recovery in 1.5

- Choose Export MP4 and select 720, 1080 or 2160 (4K UHD). SlideStudio starts at 720 and then remembers your last choice. Queue additional renders as you edit. Publish → Export queue or Ctrl+Shift+E shows the active render and waiting jobs. Pause affects the next job. Select a row to cancel it. Each job holds a copy of the project description and reads media from the original project folder. Keep that folder available. Waiting jobs live in memory and must be submitted again after a crash.
- Use Review → Performance to test your chosen resolution. Automatic mode retries a failed hardware encode on CPU. GPU encoding does not accelerate drawing all slide elements.
- F6 cycles panels. With the timeline focused, [ and ] step one frame, Home and End jump to the first and last frames, and + and - change zoom.
- New recovery snapshots include SHA-256 checksums. Recovery tries the prior checkpoint if the latest fails verification. Ordinary manifests and legacy autosaves remain readable. Very large projects retain fewer undo states (2–60 according to slide and layer count).
- Run `slidestudio-professional --doctor` to diagnose the installed runtime. The launcher automatically repairs missing core package entry files. Use `slidestudio-professional --repair` for a full dependency reinstall. Run `slidestudio-professional --desktop-check` from a desktop terminal to exercise the local display and playback path.

## Academic Course Manager in 1.4

Open Home → Courses. Enter a course name, term, first week date and semester length (1–52 weeks). Save into an empty directory. To try the sample course, extract the instructor ZIP, select Open course and choose course.json. Keep the directory together when moving a semester. The course folder contains the instructor's answers and source projects.

- Choose the week, theme and layout to create a new lecture, seminar or laboratory project. Opening an existing lesson edits the course copy. Template changes affect future lessons. Removing an entry leaves its folder on disk.
- To use an existing deck, first produce it in AI Studio. Import its manifest.json into the course. The manager copies referenced assets and an adjacent lecture.mp4. Use Attach MP4 to supply or replace a rendered video. After changing slides or timing, render again and attach the new video before packaging. Match video duration to project timing for accurate captions.
- Draft questions extracts up to six short-answer prompts per lesson using numbers, abbreviations or long words in speaker notes or slide text. This local rule-based tool needs no model. Check that there is one clear answer, edit the prompt and answer, then check Include. Save your course. Run Draft for all lectures from the question bank to fill gaps. Remove outdated questions before drafting replacements.
- The Moodle export tab creates two separate files. Upload the student ZIP as a SCORM 1.2 activity and test each lesson's Mark complete button in your LMS. Import the instructor XML using the Moodle XML question bank format and add the imported questions to a quiz. Never distribute the XML or instructor course folder to students. The student ZIP has videos, optional WebVTT captions and player files only. Offline previews do not save progress. The example package has been structurally tested and the LMS API simulated. A live Moodle import remains unverified.
- Insert → LaTeX accepts one restricted math expression without dollar signs. It uses local pdfLaTeX with shell escape disabled. Install texlive-latex-base and texlive-fonts-recommended for this option. Edit the selected equation by invoking LaTeX again. The formula and rendered image travel with the project. Insert → Equation uses MathText without TeX Live.
- In AI Studio → Scientific animation choose one of nine templates directly without a model or ask MiniLM to match a description. A chirp, amplitude modulation, Gaussian pulse, square wave, exponential decay and logistic growth join the previous three. The plots illustrate concepts without calibrated axes.

For verification run TEST_LATEX=1 bash scripts/test.sh --ai with the models and TeX installed. Run scripts/academic_example.py with a new output folder from the source environment to generate the narrated sample. To test the extracted SCORM player's progress.js locally, run node scripts/check_scorm.js /path/to/progress.js.

## AI Studio in 1.3

Open Home → AI Studio or Narrate → AI Studio. Manage models downloads optional open-weight models and their local runtimes. After installation the inference worker blocks IP networking. No API key is needed. Use Kokoro for narration, Qwen3 VL for blank notes or language editions, MiniLM for laser cues and scientific animations, and Whisper Tiny or Small for transcription. Install LibreOffice Impress for faithful PowerPoint rendering or legacy PPT conversion. Export Beamer slides as a PDF first.

1. Keep the current editor project or remove it from the queue. Add one or several PPT, PPTX, PDF or manifest.json files. Check the list before starting. For an editable import, choose Simplified editable PPTX. This mode extracts text and pictures and can omit complex graphics.
2. Select a narrator, speaking rate and caption method. Timed script captions preserve scientific spellings. Check Whisper against the audio, especially units and names. The Voice tab lets you preview a sample and import or export UTF-8 pronunciation files. The neuroscience starter leaves existing pronunciations intact. Use one term = pronunciation per line. Use Apply to retain settings in the open project.
3. The default uses existing speaker notes and drafts missing scripts. Choose Redraft to write new notes from the slide in the narrator's language. A second language edition always redrafts and has its own folder. It is an independent explanation based on visible slide content. It does not translate the slide graphics or guarantee a verbatim translation of notes. Review the scientific content. For different dictionaries, run languages separately.
4. Choose a writable course output folder and click Produce course. Each successful edition gets a versioned folder containing manifest.json, referenced assets, scripts.txt, chapters.txt, lecture.srt, build.json and optionally lecture.mp4. Selecting Off suppresses generated captions. Existing manual layers remain. Narration replaces generated takes and automatic cues in the new copy. Review results before distribution. The editor and originals remain separate. Open selected result loads the editable copy.
5. Rebuild from the same source path into the same output folder with Reuse enabled. Only unchanged slides in the latest valid matching edition can reuse their audio, captions and cues. Voice and script settings affect reuse. Changing output resolution alone does not invalidate narration. MP4 encoding still runs for the whole lecture. The build report lists generated and reused slide numbers. If editing a generated project, save the project before queueing its manifest from disk.
6. Scientific animation uses MiniLM to select one of three editable signal illustrations, a sine wave, damped oscillation or superposition. The trace is a timed ink layer, with separate baseline and title. These templates illustrate concepts and are not measurements.

Run the full offline suite with bash scripts/test.sh --ai after installing the test dependencies and models. To reproduce the 50-slide narrated export and selective rebuild check, use PYTHONPATH=src QT_QPA_PLATFORM=offscreen .venv/bin/python scripts/course_stress.py /tmp/new-course-test with a new directory name.

## Changes in 1.2

1. Select a visual object on the canvas and drag a corner. Hold Shift to retain the aspect ratio. Rotate using the circle above the selection. Shift constrains rotation to 15° increments. Text resizing changes its box. Adjust type size separately.
2. Move an object near slide or layer edges and centers to snap to pink guides. Hold Alt for free movement.
3. Shift-click or Ctrl-click to add or remove objects. Drag any selected object to move the unlocked selection in a single undo step. Resize and rotate act on the primary object. Click blank space to deselect.
4. Video strips populate automatically as you scroll and zoom. Visible tiles use background decoding with two workers, a queue limit of 16 and a 256-entry preview cache.
5. Audio tracks show automatic peaks with gain and fade envelopes. Gray means muted or excluded by solo. Red indicates a potential overload. This is a visual estimate. Detach audio to view the waveform for a video. Very long clips use lower-resolution overview tiles.
6. Click L to lock a track. Click M or S on an unlocked audio-bearing track to mute or solo it. Solo affects audio playback and export. These states persist in the project.
7. Double-click a visual clip to add an interpolated keyframe. Drag the gold diamond to change its timing within its neighbors. Right-click a diamond to remove it. Once keys exist, canvas transforms add or replace a key at the playhead. Animate → Clear keys returns to the base transform.
8. Use Ctrl+Shift+T to detach or dock the timeline. From Workspace → Send timeline to display, select a monitor. If your Wayland compositor controls placement, drag the floating window to that monitor. Workspace → Timeline restores a closed timeline.

This package upgrades the existing app and creates an app-1.2 runtime on first launch. Existing projects use the same schema. Save a backup before editing.

## Changes in 1.1

Click Start to return to the project dashboard at any time. Choose Course lecture or Research talk for a four-slide editable template. The two example lectures open in independent draft folders. Save to an empty directory to keep your changes. You can also import a PowerPoint deck or a PDF exported by Beamer.

The dashboard keeps the last 20 saved or opened projects and any pinned entries. Search by folder name or path. Remove from list clears the reference and cached thumbnail without deleting the project. Dashboard settings and preview thumbnails live under ~/.local/state/slidestudio by default and follow XDG_STATE_HOME. If a project moves, open it at its new location.

The eight ribbon tabs retain their original commands. Hover over an icon for its full name and assigned shortcut. The dark or light theme persists between sessions. Press F1 for the quick guide. The v1.0 project format is unchanged.

The package upgrades the existing application and uses a separate app-1.1 runtime. The previous app-1.0 environment stays on disk. Save a backup before editing your original projects.

## Changes in 1.0

- Press **F1** for the quick-start guide and **F6** to cycle between slides, script, timeline, playhead and ribbon. The editor now names these controls for assistive software.
- The installer checks SHA-256 hashes for the core Python wheels and serializes first launch to avoid conflicting installations. Optional AI models install separately. To reinstall the core runtime while keeping project folders, close the editor and run `slidestudio-professional --repair`. Internet access is required.
- Autosave retains two distinct checkpoints. Startup recovery can use the previous one when the latest is unreadable. Opening a damaged manifest offers the newest readable saved version. A restored project stays unsaved until you save it. Use Save As to preserve the damaged folder for diagnosis. Keep backups of source recordings, since the recovery files contain edits and media references.
- Whole-second builds can reuse identical frames between cues. Continuous motion, video, fades, ink and sub-second changes still use the full timeline when needed.
- The new desktop launcher icon and editor icon use the same artwork. The runtime directory is separate from the v0.9 installation.

### First test on your computer

1. Launch and press F1. Open `~/.local/share/slidestudio/signal-example/manifest.json` through File → Open. Play through the narrated EEG example. Save a copy to an empty folder.
2. Use Review → Performance to test 1080p encoding, then export the example. Keep Automatic selected until you verify your hardware.
3. In a graphical terminal, run `slidestudio-professional --desktop-check`. For screen recording run Record → Test Wayland and choose a non-sensitive test window. Camera and microphone timing require a separate test recording.
4. Import a small deck, edit its script, save and reopen it. If you encounter an issue, note your Linux distribution, desktop, selected encoder, steps and any terminal error. Review → Diagnostics provides an environment summary.

### Source and verification

The repository includes the Python modules, tests, dependency lock, launcher and packaging scripts. Use an x86-64 Linux system with CPython 3.12. The included wheel hashes target this platform. The source installation steps appear below. Build with `bash scripts/build-deb.sh`, then check the package with `bash scripts/test-deb.sh`. Run `bash scripts/test.sh` for the core suite or add `--ai` after setting up the models.

With the prepared environment, run the Full HD test from the source directory. Choose a new output filename. It cycles three example topics with timed reveals, a white flash and a synthetic tone every six seconds for one hour. No sample WAV or model weights are needed. A successful run checks 108,000 frames, 50 chapter starts and all 600 tone onsets within one frame of their matching flash. The extra chapter check samples each image and verifies audio levels.

```sh
export QT_QPA_PLATFORM=offscreen PYTHONPATH="$PWD/src"
.venv/bin/python scripts/full_hd.py lecture-1080p.mp4
.venv/bin/python scripts/check_hour.py lecture-1080p.mp4
```

## 0.9 • Performance

Open **Review → Performance** or **Publish → Performance**. Pick a resolution and click **Test encoders and inspect AI providers**. Each video probe sends four frames through the requested H.264 encoder. A listed codec alone does not establish that it works. The settings persist on this computer.

![Performance panel on the CPU-only test host](docs/performance.png)

- **Automatic** checks NVIDIA NVENC, Intel Quick Sync and VA-API, then uses x264 if hardware encoding is unavailable. A failed hardware encode can restart once on CPU. Selecting a specific hardware encoder makes failure explicit. The progress bar identifies the active encoder. Qt still composes the slides on the CPU.
- **Speech and semantic models** lets Whisper use CUDA on a compatible CTranslate2 installation. Kokoro and MiniLM can use the CUDA provider if present in ONNX Runtime. The default model installer supplies CPU ONNX Runtime. Compatible GPU drivers and GPU runtime libraries are external dependencies. No drivers are installed by the application. Qwen drafting uses the bundled workflow with a separately downloaded CPU runtime. Use CPU only for consistent execution or to avoid CUDA dependencies.
- **Image cache** sets a shared decoded-image budget between 32 and 256 MiB. The default is 64 MiB. Larger individual images are decoded without caching. This budget excludes frames currently in use, thumbnail icons, the project, inference workers, the encoder and the operating system.
- Static decks send fewer frames through the video pipe. Frame repetition in FFmpeg preserves the 30 fps output and exact slide boundaries. Animation, video, ink, fades or other timed elements retain frame-by-frame rendering.
- For multi-slide exports with more than 12 audio-bearing layers, the editor mixes each slide in sequence to bound the number of open audio sources. Allow about 660 MiB of extra temporary space per hour in the output folder for stereo PCM, plus the MP4. Whisper reads at most one minute of decoded audio per inference window. Review words close to window boundaries.

### Check a Linux desktop

Run this from a terminal inside the graphical session after installation.

```sh
slidestudio-professional --desktop-check
```

The check requires the native Wayland or X11 Qt backend. It opens the editor, tests all eight ribbon tabs and playback, exports a temporary two-slide HD video, checks two decoded frames and prints JSON. It neither records the screen nor accesses the microphone. It does not certify a physical display or a particular capture device. For actual sharing permissions use **Record → Test Wayland** and select a non-sensitive window. Use a separate short camera and microphone recording to check synchronization.

For development, run the commands below in the prepared source directory. Use new output paths.

```sh
export QT_QPA_PLATFORM=offscreen PYTHONPATH="$PWD/src"
.venv/bin/python -m slidestudio --render-check
.venv/bin/python scripts/memory_benchmark.py
.venv/bin/python scripts/endurance.py hour-hd.mp4 720
.venv/bin/python scripts/check_hour.py hour-hd.mp4
```

The memory benchmark writes about 570 MiB of temporary BMP files. The hour test uses a 50-page synthetic PowerPoint deck and repeats a short recording for a continuous audio load. The render check explicitly allows an offscreen backend.

## 0.8 • Produce a lecture

![SlideStudio with a timed EEG lecture](docs/production.png)

**Try the example first.** Use File → Open and select `signal-example/manifest.json` in the source bundle or `~/.local/share/slidestudio/signal-example/manifest.json` after first launch. Play through the three slides, open Chapters and search for “sampling”. The saved project plays without downloading AI models.

1. **Home → Open deck.** Choose editable PowerPoint for line reveals or a rendered presentation for layout fidelity. For Beamer, import its PDF. Use an empty project folder and keep the originals.
2. **Review → Models.** Install Kokoro for speech, MiniLM for semantic targeting, Qwen3 VL for slides without notes and Whisper Tiny for optional script checks. These local models have no service fee. First setup requires internet and about 2.5 GiB for all model files, plus Python packages.
3. **Home → Produce lecture.** Pick your voice, output and effects, then select Produce. The command keeps nonempty scripts, writes missing ones, synthesizes sentences, places cues and starts an MP4 render when selected. Choose an editor-only output to check new material first. Generating a new take replaces automatic layers including any corrections on them. Undo restores the previous project state. Save changes before switching projects.
4. **Review → Quality check.** Select a finding to jump to it. Check audio mix for peaks at or above full scale, near silence of at least three seconds and media integrity. Compare narration with scripts adds Whisper recognition and flags word sequence similarity below 65%. This is a review aid. Numbers, non-English speech, acronyms, user pronunciations and formulas can trigger false alarms. No tool checks the scientific accuracy of the script.
5. **Publish.** MP4 embeds a chapter per slide and burns in visible caption layers. Use Export SRT for a separate timed file. Chapters exports a timestamp list. Subtitle edits are read from the timeline. Use a new filename to protect existing work.

### Controls and limits

- Sentence times come from the synthesized samples. Long captions split into equal time intervals within a sentence. For a recorded voice, use Whisper on the selected audio clip. Manually created captions remain in place, so check for overlaps.
- Editable text reveals use sentence matches with reading order as a fallback. Locked text stays visible. PDF pages remain flat. Newly imported rendered pages supply text coordinates where available. MiniLM matches sentence meaning to text, named pictures and equation labels. It places a laser beside the closest matching label above a similarity threshold. Scanned slides without labels need manual pointers. Check positions after crops, moves and rotations.
- **Narrate → Read equation** offers an editable English reading of common operators, roots, fractions, exponents and Greek symbols. You can also enclose a formula in dollar signs in an English production script. Review unfamiliar LaTeX and ambiguous expressions manually.
- **Preview voice** uses the narration panel voice and project settings without attaching a clip. **Retake sentence** works on one intact production track with unchanged voice settings and script. Edit the sentence in that dialog. Other sentence audio is copied exactly and automatic captions and pointers are rebuilt. Use Produce lecture again after trimming or splitting narration.
- The MP4 renderer takes a snapshot. Once the status bar shows rendering, keep editing or open another project. Keep the source files available. One render at a time is supported. Finish or cancel before closing. The earlier AI stage runs in a cancellable progress dialog.
- Dark mode changes the editor only. The timeline uses peach for captions, pink for laser cues and green for audio with sentence boundaries. Search chapters by title or script.

### Reproduce the long tests

From the source folder with dependencies and models installed, use new output paths. The hour test uses the export API at 720p by default and accepts an optional height argument. It repeats a short speech sample as a continuous audio load. The separate HD test generates 100 spoken sentences from PowerPoint notes.

```sh
export PYTHONPATH="$PWD/src" QT_QPA_PLATFORM=offscreen
.venv/bin/python scripts/endurance.py hour.mp4 360
.venv/bin/python scripts/production_stress.py fifty.mp4
```



## 0.7 • From slides to a narrated lecture

1. Open **Review → Models** and install **Qwen3 VL** for drafting and **Kokoro** for speech. Allow about 2 GiB for those files plus Python packages. You can also write scripts manually. The installer checks the download hashes. No cloud account, API key or paid service is required.
2. In **Home → Open deck**, import a PowerPoint presentation or a PDF exported from Beamer. Choose a new empty project folder. Rendered slides keep their appearance and include extracted text where available. Editable PowerPoint slides use their current text layers.
3. Choose **Narrate → Draft scripts**. Start with one slide, then try **Slides without notes**. Choose the audience, language and approximate speaking time. For a physics lecture, try “Read units aloud and explain the relationship between the two variables.”
4. Review the image, existing notes and editable draft. Slides with existing notes start unchecked. Select any scripts you want to replace. **Apply checked scripts** saves changes to the working project as one undo step. Blank drafts are skipped. **Restore script** exchanges the current script with its last saved alternative. Save the project to retain these changes.
5. Open **Narrate → Voice settings**. Adjust the speaking rate from 0.60× to 1.60×. Add one pronunciation per line, such as `EEG = E E G` or `Hz = hertz`. Type `[pause 0.6]` in a script for a short break. Each pause supports up to ten seconds. Pronunciations are case sensitive and apply to whole terms without changing the script.
6. Select a voice matching the script language. Generate a take in the Narration panel or choose **Narrate all slides with scripts**. Play through the lecture. Regenerate outdated voices after editing scripts or changing settings. Save and use **Publish → Export MP4**.

![Reviewing two lecture drafts](docs/drafting.png)

The local writer uses Qwen3-VL-2B-Instruct Q4_K_M, a Q8 vision projector and llama.cpp b13171 on Linux x86-64. The model reads one static composite per slide and up to 2,300 characters of reference text. Text from rendered pages reflects the original import. Video, audio, captions and hidden layers are omitted from the composite. Speaker notes are shown for comparison. The model cannot verify scientific claims, interpret every figure reliably or guarantee timing. Check names, formulas and numbers. Drafts are generated sequentially with a ten-minute limit per slide. Cancelling before review discards the batch. CPU generation speed varies. The temporary directory must permit execution of the verified llama.cpp binary.

## 0.6 • Recording studio and advanced timeline

The Debian package recommends the recording stack. For a source installation on Ubuntu or Pop!_OS 24.04, install the base dependencies listed below and add the following packages.

```sh
sudo apt install xdg-desktop-portal gstreamer1.0-tools gstreamer1.0-pipewire gstreamer1.0-plugins-base gstreamer1.0-plugins-good pulseaudio-utils
```

Wayland screen recording needs your desktop's compatible ScreenCast portal backend, a working session D-Bus and PipeWire. Keep the portal backend appropriate for your desktop. Do not run the program as root.

1. Choose **Record → Test Wayland**. Confirm the five-second silent test, select a non-sensitive window or screen in the desktop picker and move something visible. The app checks that a frame decodes and removes the temporary recording. A successful test does not verify microphone sync. If it fails, check Review → Diagnostics. Import an external recording if your compositor does not support ScreenCast.
2. Save the project. Choose **Record → ● Record** at the playhead, or **Record from start of slide**. All inputs start off. Select only the devices you want. Wayland uses the system picker, X11 uses the display origin. The system audio dropdown lists PulseAudio-compatible monitor sources when available. Avoid capturing other people's conversations or private windows.
3. Choose a countdown and camera corner. Press Start and grant desktop permission if prompted. Camera preview and microphone peak display begin with capture. Teleprompter speed is approximate. Set **Scroll speed** to **Manual** to scroll at your own pace. Edits to cue text in either teleprompter view are temporary.
4. Drag across the slide pad while recording to add timed pen, highlighter or laser marks. Clear ends the visible strokes. The pad previews static content, not the actual captured screen. Annotations become independent layers over the recorded tracks. Position the dialog outside a captured area to avoid recording it.
5. Pause closes the current media files. Resume starts a new segment and can prompt for Wayland permission again. Finish and insert adds separate linked clips, with paused gaps removed. The optional retake checkbox replaces the slide's previous recording layers after a successful take. Other audio and generated narration remain. Undo restores the previous edit. Cancel leaves captured media on disk under recordings/ for manual recovery.
6. Make a short real take with a clap at both ends and check it in an exported video before teaching. Device latency and drift can vary. Retained MKV files, previews and meter logs consume disk space and can contain private content.

![Recording studio with synthetic inputs](docs/recording.png)

### Editing

The **Timeline** menu and track context menu expose additional actions. Select an unlocked clip before editing. One frame equals 1/30 second. Ctrl+Z undoes edits.

* **Link / Unlink** groups clips within one slide. Drag their centers or split at the playhead together. Edge trims and numeric property edits remain individual. Locked members prevent group motion. Unlink to adjust a recorded offset.
* **Ripple delete** removes the selected interval across the slide, including other intersecting layers, and closes the gap. Imported slide backgrounds remain. Check the confirmation closely.
* **Marker** adds or renames a cue at the playhead. Clear the name to remove it. Jump to marker seeks to a cue.
* **Clip settings** controls fades, visual opacity, symmetrical crop, mirror and a circular mask. Audio mute and solo apply to the current slide. Fades affect both picture and sound for a combined video. The audio mixer honors solo on preview and export.
* **Set keyframe** stores x, y, width, height, rotation and opacity. Move the playhead, edit Properties and store another key to interpolate. Clear keys removes the animation. Use Slide fade for a fade through black on both edges of the current slide. There is no overlap between neighboring slides.
* **Speed** creates a separate media copy of the selected trim at 0.5×, 0.75×, 1.25×, 1.5× or 2×. It leaves the original file intact. Unlink first. Freeze inserts a still overlay for up to three seconds while underlying audio continues.
* **Play through** previews from the beginning of the selected slide through the last slide. Preview may pause briefly at boundaries. Final MP4 export uses one continuous render.
## Working in Professional

* **Home and Insert** provide project, slide and canvas tools. Select Properties to edit layer geometry. The Home, Insert, Narrate, Record, Edit, Animate, Review and Publish ribbon tabs keep the slide and playhead visible.
* **Narration** stores text per slide as you type. Select a voice and Generate narration. The duration estimate uses 150 words per minute. Replacing a generated voice requires confirmation. Changes after generation show an outdated warning. Record my voice opens the device picker.
* **Edit** shows the timeline. Drag the center of an unlocked bar to move it. Drag its edges to trim. Turn Snap off for fine adjustments. Zoom from 1× to 64× and scroll. The ruler reads minutes, seconds and frame number at 30 fps. Undo a drag with Ctrl+Z. Use Lecture → Show waveform for audio. The playhead follows playback. Trims stay within the current slide and source bounds.
* **Review → Quality check** lists slide timing, missing media, text boxes outside the canvas, outdated scripts, missing audio and absent caption layers. Select a finding to jump to the layer. Run the deeper check for SHA-256 integrity, near silence lasting three seconds or longer, and peaks at or above full scale in the mixed audio. This checks signal levels and layer metadata. Proofread and listen to your final lecture.
* **Review → Models** installs and verifies one model at a time. Qwen3 VL drafts scripts, Kokoro provides voices, MiniLM matches animations and Whisper Tiny or Small creates captions. The first Install can add all AI runtime packages. Allow it to complete. Verify checks SHA-256. An unexpected local file is preserved and flagged. No API key is required.
* **Review → Diagnostics** lists CPU, memory, accessible GPU render nodes, device listings, free disk space, libraries and tools. A synthetic H.264/AAC check exercises the encoders. No camera or microphone is activated. Use Record to make a short real take on your own desktop.
* **Review → Versions** restores an earlier manual save as an unsaved edit. Ctrl+Z reverses the restoration. The recovery folder keeps prior manifests and references existing assets. No automatic history pruning is performed. Preserve the complete project directory.
* **Review → Recover** reopens a pending draft. Dirty projects are checkpointed on a 20-second timer, including before their first save. After an interruption, a startup prompt offers available copies. Drafts live under ~/.local/state/slidestudio/drafts by default. Explicit discard dismisses the prompt. Changes since the last completed checkpoint may be lost. Back up original recordings separately.
* **Publish** offers individual, range and combined MP4 exports. Run a quality review first.

## Building and testing the native installer

From the source directory, run `bash scripts/build-deb.sh` with Python 3.12, pip and dpkg-deb. The package is created one directory above the source. Run `bash scripts/test-deb.sh` to extract the package, bootstrap an isolated user environment and exercise two headless launches. This smoke test does not install system packages.


Local slide-based lecture editor for Python 3.12 on x86-64 Linux. See STATUS.md before using for a lecture. Keep a separate copy of important recordings.

## Alternative source installation on Pop!_OS 24.04 or Ubuntu 24.04

Extract the ZIP and open a terminal inside SlideStudio. Initial installation requires internet. The app works offline.

```sh
sudo apt update
sudo apt install libseccomp2 python3.12-venv ffmpeg libreoffice-impress pulseaudio-utils libxcb-cursor0 libxkbcommon-x11-0 libxcb-icccm4 libxcb-keysyms1 libxcb-shape0 libxcb-xinerama0 libgl1 libegl1 fonts-dejavu-core
bash scripts/install.sh
.venv/bin/slidestudio
```

The script creates a local environment and adds a desktop launcher pointing to this folder. Keep the folder in place. To install manually without a launcher, use these commands instead of the script.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install '.[test]'
.venv/bin/python -m slidestudio
bash scripts/test.sh
```

For development use pip install -e '.[test]' in the environment. Build a wheel with .venv/bin/python -m pip wheel --no-deps . -w dist. The wheel needs the runtime dependencies and system packages above. The sample and guide ship with the source ZIP.

## Present slides live

For a live class, open a project or use **Home → Open deck** to import a PDF or PowerPoint. Choose **Home → Present** or press **Shift+F5** to start from the selected slide. **F5** starts from the beginning. When using a second screen, choose the audience display. The classroom sees the full-screen slide. The presenter window shows the current and next slides, speaker notes, and elapsed time. For PDFs, enter speaker notes under **Narrate → Script**. Use the arrow keys, Space, or a clicker that sends Page Up and Page Down. **B** toggles a black audience screen and **Esc** ends the show. Live presentation displays slide frames and advances manually. You can play rendered narration and video through the editor.

Right-click the slide or the current-slide preview to choose **Arrow**, **Pen**, or **Highlighter**. Use **A**, **P**, and **H** as shortcuts. Drag to mark the slide and press **E** to clear marks from that slide. Marks stay with the slide during the show and are discarded when it ends.

## Turn a slide deck into a narrated lecture

After installing, run `bash scripts/enable-ai.sh` once for offline voices, Whisper and motion matching. Relaunch with `.venv/bin/slidestudio`. You can also use microphone recordings without the AI installation.

1. **Open deck** (Ctrl+Shift+O) creates a project from a trusted PPT, PPTX or PDF. Pick a new empty directory. For Beamer, compile the .tex first and open the PDF. Each overlay page becomes a slide. Compile with the Beamer handout option to flatten overlays when appropriate.
2. **Review pages and scripts.** Rendered PowerPoint uses LibreOffice Impress and imports speaker notes when available. Check font substitutions, hidden slides and equations. PDF export from your authoring program is preferable for exact page layout. Rendered pages are locked image layers with editable overlays. Simplified PPTX mode supports basic text and pictures with approximate layout. Original transitions, embedded media, complex objects and animations do not transfer as playable content.
3. **Narrate** (Ctrl+Shift+N) edits this slide’s script and generates a voice. Or use **Lecture → Edit script** for each slide and **Narrate all slides with scripts** once. Empty scripts are skipped. Review notes first, including any private presenter cues. Generated voice starts at frame zero. Timing includes a 0.4-second tail and accommodates other content. Regenerating replaces generated narrator layers on the targeted slides, including split parts. Recordings and other sounds remain and can overlap. Use Undo if needed.
4. **Use your own voice** with Lecture → Record from start of slide. Select only your microphone for narration, then stop and review the take. Adjust Slide frames for trailing silence. Remove or mute older takes. Camera capture adds a movable video layer. Physical recording is experimental.
5. **Ctrl+S** saves the whole project. Resume via File → Open and choose manifest.json. Open deck starts a new project. Keep the full directory together. The folder beamer-example contains an editable two-page project with synthetic audio. Open its manifest to try it.
6. **Export MP4** renders the lecture in slide order, the current slide, a range, or one numbered file per slide into an empty folder. Use a local Linux filesystem with hard links. Choose 720p or 1080p at 30 fps. Check the final file before distribution.

![Narrated Beamer project](docs/lecture.png)

### Other lecture tools

* Local AI → Whisper captions offers multilingual Tiny or Small with optional technical vocabulary. Review generated text and timing. Narration supports US/UK English, Spanish, French, Italian and Brazilian Portuguese.
* Lecture → Show waveform draws the selected audio track. Click the waveform to position the playhead, then split or adjust trim fields. Regenerate the display after reopening. Reduce background noise makes a filtered WAV copy using FFmpeg. Undo to restore the source. Detach video audio first.
* Lecture → Insert or edit equation accepts Matplotlib MathText such as `f=\frac{1}{T}`. The project preserves the expression for editing. Full LaTeX macros are unsupported.
* For optional Manim, install `sudo apt install build-essential python3.12-dev pkg-config libcairo2-dev libpango1.0-dev` and run `bash scripts/enable-science.sh`. Lecture → Create Manim slide matches a description to sine, damped oscillation or two-frequency superposition and renders a five-second video. It uses fixed mathematical templates.
* Lecture → Recording diagnostics checks device listings, free storage and encoders. Run `.venv/bin/python scripts/soak.py` for a real-time three-minute synthetic capture test.

## First lecture

1. File → Open, choose sample/manifest.json. Save As to an empty folder for a copy. The EEG graphics are decorative, not measured data.
2. Ctrl+M adds a slide. Ctrl+D duplicates it. Alt+Up and Alt+Down change order. Remove deletes the slide. Ctrl+Z undoes an edit.
3. Click Text, then edit the Text field and press Enter. Drag objects or set X, Y, W and H in pixels. Scroll Properties to reach colors, locking and stacking order. The last timeline row is the front layer. Select a row and press Delete to remove that layer.
4. Image imports graphics. Import copies video or audio to the playhead and extends the slide if needed. Use ordinary local MP4 H.264/AAC or WAV files. Set slide frames to 300 for ten seconds. Start places the clip, Source in skips source frames, Length controls visible duration. Keep Source in plus Length within the original duration. Split at the playhead and delete unwanted pieces. Gaps remain. Space plays the current slide.
5. Save with Ctrl+S before recording. Record opens a device picker. Choose sources and start explicitly. Finish and insert imports separate tracks. Closing the dialog leaves takes in recordings/. On Wayland, use Record → Test Wayland first. Test a short take before teaching.
6. Export MP4 selects the lecture, a range or the current slide. Choose 720p or 1080p and a fresh file on a Linux filesystem supporting hard links. Wait for the status message. Check the result before sharing.
7. Keep the entire project directory together. Saved projects offer a newer recovery snapshot on open. Unsaved drafts are periodically checkpointed. Open only trusted projects.

## 0.2 • Import and detach audio

Use Ctrl+I or drop local files into the editor. Choose one new slide per file to insert after the active slide in picker order, or overlay files together at the current playhead. The Media menu also offers these destinations directly. New slides use the file name and duration rounded to 30 fps. Save a new copy of older projects before editing. Use 0.2 to reopen detached tracks.

Select a video row and click Detach audio. The new audio row shares the source file and inherits source in, start, length, gain and mute state. Adjust Start or Source in, split, mute or delete it independently. Ctrl+Z reverses detachment. To replace narration, remove the sound row and import a WAV onto the current slide. Export MP4 mixes audible tracks into one stereo soundtrack. Keep the project folder for further editing.

Sources include local downloads, phone files copied to the computer and mounted disks. Direct URL downloads are unsupported. Only the first audio stream is used. Codec support depends on the installed decoders. Importing large files may temporarily block the editor.

## Source installation • Offline AI and repeatable tests

Install as above in a fresh folder. Run these commands in the extracted SlideStudio directory.

```sh
bash scripts/enable-ai.sh
bash scripts/test.sh --ai
.venv/bin/slidestudio
```

The optional installer needs internet for Python packages and about 2.5 GiB of model and runtime files. It checks SHA-256 against scripts/models.json. Models live in ~/.local/share/slidestudio/models unless SLIDESTUDIO_MODELS is set. Inference runs locally. No API key or subscription. For the core suite without AI, run bash scripts/test.sh. Tests use temporary projects and simulated capture. Close any older SlideStudio windows and launch from this folder to use this build.

* Local AI → Narrate script inserts an narration WAV at the playhead. Select a text layer first to prefill the script. Use short paragraphs. Check pronunciations and retime slide objects if the new speech extends the slide.
* Select a sound row or a video with attached audio. Local AI → Whisper captions generates editable timed text for that clip, including when muted. Review names, punctuation and timing before export. Captions are independent layers burned into MP4. Move or regenerate them when editing the source.
* Select a visual layer. Local AI → Suggest animation matches English instructions to one of seven effects. Check the proposed choice. Manual selection and removal work without models. Entrances last 24 frames, continuous effects loop. Animation uses source time, so trimming may skip an entrance.
* Export checks SHA-256 for referenced assets. Restore missing or changed files from a backup. Hashing adds time on large projects.

### Open weights and dependencies

Kokoro-82M (Apache-2.0) via thewh1teagle/kokoro-onnx, Systran/faster-whisper-tiny (MIT) via faster-whisper, sentence-transformers/all-MiniLM-L6-v2 (Apache-2.0) via ONNX Runtime and Tokenizers. See scripts/models.json for download URLs. No third-party weights or runtime binaries bundled. Runtime dependencies have separate licenses including eSpeak NG. The animation model ranks motion text, and Qt renders the effect. This release does not synthesize arbitrary animated scenes. Long clips can need substantial memory. Do not rely on unreviewed transcripts.

### Network boundaries

Installation and the model manager use the internet for requested packages and weights. On Linux, processing workers and scripts/test.sh load a libseccomp filter before inference that denies creation of IPv4 and IPv6 sockets. Local Unix sockets remain available. ONNX Runtime telemetry is explicitly disabled. If the filter cannot be initialized, processing stops. This is a network restriction on workers, not a general sandbox for arbitrary projects. Only open trusted files.

### Release 1.5 exercises

From the source directory with the project environment active, FFmpeg available, and the supplied signal-example folder present, choose new output filenames and run the following commands. The endurance test uses repeated speech samples to exercise the exporter and verifies a complete two-hour decode. Allow several GiB of free disk space for temporary PCM audio.

```sh
export PYTHONPATH="$PWD/src" QT_QPA_PLATFORM=offscreen
python scripts/editor15.py
python scripts/uhd15.py test-4k.mp4
python scripts/endurance15.py test-2h.mp4
python scripts/check15.py test-2h.mp4
```
