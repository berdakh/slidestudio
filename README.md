# SlideStudio Professional

SlideStudio is a desktop lecture editor. Linux has the complete feature set, and Windows and macOS have preview installers. Build a slide deck, present it with private notes, record a lesson, or produce narrated videos and course materials. The editor and installed AI models run locally.

[Install and update](#install-and-update) · [Prepare slides](#prepare-slides) · [Present and teach](#present-and-teach) · [Narrate and record](#narrate-and-record) · [Edit and illustrate](#edit-and-illustrate) · [Review and publish](#review-and-publish)

![SlideStudio editor with its slide list, canvas, timeline, and inspector](docs/screenshots/03-slide-editor.png)

## Install and update

### Windows and macOS previews

Open the latest successful [Windows and macOS installers workflow](https://github.com/berdakh/slidestudio/actions/workflows/desktop.yml) and download the artifact for your computer.

- **Windows 10/11 x64.** Unzip the download, run the `Setup.exe`, and open SlideStudio from the Start menu. Setup installs for your Windows account.
- **macOS.** Choose Apple Silicon (`arm64`) or Intel (`x64`). Unzip the download, open the `.dmg`, and drag SlideStudio to Applications.

The preview builds are unsigned on Windows and ad hoc signed without notarization on macOS. Your organization’s device policy may require a signed installer. Each artifact includes a SHA-256 checksum.

The previews support project editing, presentation, PDF import, simplified editable PPTX import, and PDF/PPTX snapshot export. MP4 export works offline with the bundled FFmpeg and ffprobe. Install LibreOffice separately if you need appearance-preserving PowerPoint import. The [installer workflow](https://github.com/berdakh/slidestudio/actions/workflows/desktop.yml) also publishes the exact source and build configuration for its standalone FFmpeg and x264 tools. SlideStudio’s Linux edition provides the screen/camera/microphone recording studio, Teaching Mode recording, and optional AI model setup and inference.

### Linux

The bundled Debian installer is the recommended route on x86-64 Ubuntu and Pop!_OS.

```bash
git clone https://github.com/berdakh/slidestudio.git
cd slidestudio
./install.sh
```

For an existing checkout, save your work and close SlideStudio before updating.

```bash
cd ~/slidestudio
git switch main
git pull --ff-only origin main
./install.sh
```

Launch **SlideStudio Professional** from your applications menu. Run `./install.sh --status` to compare the checkout and installed revisions. See the [detailed installation and verification guide](REFERENCE.md#recommended-installation-and-updates-from-git) for build, AppImage, and desktop requirements.

## Take the first-time tour

The tour opens on a fresh profile. **Next** and **Back** move through the workspace, presentation, narration, recording, and export. Open **Help → First-time tour** to run it again. **Help → Tutorial and command guide** searches individual tools and keyboard shortcuts.

![First-time SlideStudio tour showing how to open a lecture](docs/screenshots/01-first-time-tour.png)

## Prepare slides

1. Choose **Start** to create a project, open a recent lecture, or try the starter project.
2. Use **Home → Open deck** to bring in a PowerPoint or PDF as a new project. **Insert → Import slides** adds pages to the current project. Rendered import preserves more of the original appearance. Editable PowerPoint import lets you change supported text and shapes.
3. Select and reorder pages in the **Slides** panel. Double-click text on the **canvas** to edit it. **Properties** changes the selected object, **Layers** shows its stacking order, and **Media** lists reusable project files.
4. Press **Ctrl+S** to save. The project folder contains the editable manifest and its associated media. **File → Save as** (**Ctrl+Shift+S**) offers a project copy, PowerPoint (.pptx), or PDF (.pdf). PowerPoint and PDF contain slide snapshots. PowerPoint also includes speaker notes.

![Start panel with project actions, templates, and recent projects](docs/screenshots/02-start-projects.png)

### Organize projects and keep automatic versions

The first **Save** creates a folder under **Documents → SlideStudio** using the project title and timestamp. **Save as → SlideStudio project** lets you choose a parent folder and creates a dated copy inside it. **Settings → Projects and backups** lets you choose a different location or open the projects folder.

After you save a project, SlideStudio keeps versions of changed project files every five minutes. You can switch to ten minutes in Settings. Use **Review → Versions** to restore one as an unsaved edit. Versions use the media in your project folder. SlideStudio also keeps its short-interval recovery copies for interrupted sessions.

![Projects and backups settings with the default projects folder and automatic version interval](docs/screenshots/17-projects-and-backups.png)

Use **Insert → Slide numbers** to add editable numbers to all slides or a range. Set the starting number and reapply after reorganizing the deck. Use **Remove all numbers** in the same dialog to clear the generated numbers.

Close a project with its tab’s **×** or **Ctrl+W**. Closing the last tab opens **Start**, where you can open a project, PowerPoint, or PDF, or start a lecture.

Click **Minimal** in the bottom bar to focus on editing slides. SlideStudio switches to Home, shows the slide list, and hides the timeline and inspector. Click **Minimal** again to restore the previous tab and panel arrangement.

![Minimal slide preparation layout with the slide list and canvas](docs/screenshots/04-minimal-slide-prep.png)

## Present and teach

### Present to a class

Click the **Present** icon beside Undo and Redo to start from the current slide. Use its arrow menu to start **From beginning**. The keyboard equivalents are **Shift+F5** and **F5**.

Use extended desktops for a private presenter view. Move the SlideStudio editor to your own display before starting, then choose the classroom display. Your screen shows speaker notes, current and next slides, and elapsed time. The audience sees the slide. Speaker notes are entered in **Narration** and PowerPoint notes are imported when available.

Use the arrow keys or a clicker to advance, **B** to blank the audience display, and **Esc** to end the show. The arrow pointer is visible. Open **Pointer tools** or right-click a slide or current-slide preview for **Arrow (A)**, **Pen (P)**, **Highlighter (H)**, **Eraser (R)**, and **Laser (L)**. Choose **Pen width** or **Pen color** for new strokes. Use a mouse or stylus to draw, with pressure-sensitive strokes in **Pen** and a consistent width in **Highlighter**. Drag the eraser over strokes to remove them, or press **E** to clear the slide’s presentation marks. Presentation marks are temporary.

![Presenter view with private speaker notes and current and next slides](docs/screenshots/05-presenter-view.png)

![Audience view with the slide and live pen mark](docs/screenshots/06-audience-view.png)

### Teach and annotate

Open **Teaching Mode** from the corner toolbar. Choose a microphone if you want to record your voice, then use the pen, highlighter, laser, spotlight, or magnifier as you explain a slide. Next and Previous save an active take to its slide before switching pages in the same full-screen window.

![Teaching Mode with its microphone, navigation, and drawing controls](docs/screenshots/07-teaching-mode.png)

## Narrate and record

### Generate narration

Select a slide, open **Narration**, and write what you want the narrator to say. New projects use **Echo**, a US English male voice from Kokoro, at the **Natural** pace with **Livelier** pitch, 2 seconds between slides and no added opening phrases. Type `[think]` after a key idea and `[ask]` after a question to give students time. Choose another voice, such as Heart, Bella, Emma, Michael, or George, in the narration dropdown. **Alba** and **Stuart** are English voices from Kyutai's Pocket TTS that run without a GPU. The first time you use one, choose **Install** beside **Pocket TTS**. Existing projects keep their voice and pace. The [Kokoro voice guide](https://huggingface.co/hexgrad/Kokoro-82M/blob/main/VOICES.md) lists their accents and training-data grades. Choose a voice and click **Generate narration**. Play the result before replacing any other slides. **Narrate → Voice** exposes speaking rate, pronunciation, teaching style, and pauses. **Reading pace** there offers **Natural**, **Natural, calm**, **Natural, slow**, or **Manual**, which uses the speaking rate and pauses you set. **If you use Alba, credit the voice when you publish:** the model and the voice are [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). For example: *Narration: Pocket TTS by Kyutai, voice by Alba MacKenna (CC BY 4.0).* With Stuart, credit just the model. **Narrate all** applies the chosen voice to slides with scripts.

On Linux, use **Narrate → Draft scripts → Teaching Narration** to plan how to teach the current slide. Review the learning goal, key terms, intuition, and any suggested example. Edit the plan and adjust the suggested duration, then review and apply the spoken script before generating audio. English and undergraduate students are the defaults. The optional local Qwen3 VL model reads the slide image and text, existing notes, and neighboring titles.

**Use my voice…** generates English narration from a clean WAV sample of your own voice. Choose **Install** on first use to install Chatterbox 0.1.7 and download the Resemble AI model. Later narration runs offline. The sample remains separate from exported lecture audio. **Record my voice** captures a spoken take directly from the microphone.

![Narration inspector with script editing and built-in and personal voice actions](docs/screenshots/09-narration.png)

### Record with a teleprompter

Open **Record** and enable the screen, microphone, camera, or system audio sources you intend to capture. Use **Identify displays** to check the monitor numbers. Choose **Open teleprompter window** to move the script to another display, adjust text size, or scroll manually. Finish and insert to add the take to the timeline.

![Recording Studio with device selection, display identification, and teleprompter controls](docs/screenshots/08-recording-and-teleprompter.png)

## Edit and illustrate

### Edit the timeline

Select a clip to trim its ends, move it, split it at the playhead, or adjust levels. Click the timeline and press **←** or **→** to move the playhead one frame. With an audio range selected, **Split** separates that range into its own row, keeping the pieces at their original times. **Move clip up** and **Move clip down** in the **Audio** menu rearrange visible clip rows without shifting clips in time. Turn off **Range** and drag the middle of the waveform to move a clip in time. With **Snap** on, the edges can line up as you drag. Choose **Close gap before clip** from the clip’s right-click menu or the **Audio** menu to move the selected clip directly after the previous audio while keeping other tracks in place. Click **Close gaps** to close all eligible audio gaps on the current slide in one undoable edit. Audio that overlaps or touches moves together, and locked or linked clips anchor their group in place. Use **Edit** for transcript-based cuts, silence review, or audio effects. Detach audio when you need to edit a video’s audio independently. Use **Show all layers** to switch from the default audio-focused timeline. For long audio, use **−**, **+**, or click the zoom level to fit the timeline, or spread two fingers apart and pinch them together over the waveform on a touchpad that sends pinch gestures. Pinch also works when Touchégg sends the default Pop!_OS keypad shortcuts over the waveform. **Ctrl** with two-finger scrolling also zooms. Select an audio clip and open **Audio → Enter time range…** to enter exact start and end times in seconds or as `HH:MM:SS.mmm`. **Select and zoom** shows the range. You can also use **Audio → Select range by dragging**, drag across the waveform, and choose **Zoom to selected range**. **Play / Pause** plays from the start of the selected range and stops at its end. You can replay it from **Audio → Play selected range** or zoom back out with **Fit entire timeline**. **Cut range** removes that audio and joins what remains. Use **Ctrl+Z** to undo.

![Timeline with a waveform and the edit commands for video and audio](docs/screenshots/10-timeline-editing.png)

### Add equations and motion

Use **Insert → Equation** for editable math. Scientific drawing, Science Lab, and animation tools help illustrate technical material. Use keyframes for motion or choose **Animate → Slide fade** to set a slide’s fade duration.

![Editable equation dialog with its rendered math preview](docs/screenshots/11-equation-editor.png)

![Slide fade settings showing duration in frames](docs/screenshots/12-slide-transitions.png)

## Set up local AI and produce a lecture

Open **Settings → Models** to install or verify individual components. Pocket TTS (Alba and Stuart) and Kokoro generate narration, Chatterbox generates personal English narration, Whisper transcribes audio, Qwen drafts scripts, and MiniLM helps match spoken topics to visual cues. Use **Lecture Director** or **AI Studio** to queue a deck, choose a narrator and subtitles, and generate an editable project or MP4. Review any generated scripts and captions before publishing.

![Local model manager showing available models and install and verify controls](docs/screenshots/14-local-models.png)

![AI Studio course queue with narrator, subtitle, and production options](docs/screenshots/13-ai-studio.png)

## Review and publish

Use **Review → Quality check** before publishing. Listen at slide boundaries, check captions and chapter names, and verify which slides are skipped. Use **Review → Recover** or **Versions** to reopen previous work.

![Review ribbon showing quality, system, and recovery commands](docs/screenshots/15-review-and-recovery.png)

Use **Publish** to export MP4, SRT captions, PDF, PowerPoint, or still images. The MP4 save dialog opens in the current project folder with a suggested filename. Choose **One MP4 per slide** to create a named subfolder for the individual videos. The **Export queue** shows elapsed render time and estimates the time remaining once it has enough progress data. On Linux, **Pause export** and **Resume export** control the running job. **Pause after current** holds the next jobs in the queue. If you close a project with exports running or waiting, choose **Cancel export and close** to cancel the unfinished jobs and close after they stop. You can also keep the project open or open the export queue. Use **Hide** or the queue window’s **X** to return to the editor during export. Render a short section first when checking audio and timing. Keep the editable project folder alongside the final deliverables.

![Publish ribbon with video, subtitle, slide, and production actions](docs/screenshots/16-publish.png)

## Further reading

- [Detailed feature reference and installation](REFERENCE.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Desktop and compatibility status](STATUS.md)
- [Resemble AI Chatterbox model](https://huggingface.co/ResembleAI/chatterbox) · [Pocket TTS model](https://huggingface.co/kyutai/pocket-tts-without-voice-cloning) and its [voices](https://huggingface.co/kyutai/tts-voices) · [Kokoro model](https://huggingface.co/hexgrad/Kokoro-82M)


## Real FFmpeg export tests

For the opt-in CPU integration tests for pause/resume, elapsed time, queue hiding,
cancellation, editor closure and MP4 integrity, see
[the disposable-project test guide](docs/FFMPEG_EXPORT_INTEGRATION.md). Run
`bash scripts/test-ffmpeg-export.sh` from a source checkout with its test venv.
The guide includes Pop!_OS 22.04 setup commands and distinguishes automated
offscreen checks from physical desktop acceptance.
