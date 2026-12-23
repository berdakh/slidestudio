# Lecture defaults, thinking pauses, livelier pitch and pointer targets

Checked on Linux x86-64 with offscreen Qt, CPU inference and the real Kokoro and MiniLM models. New tests cover the project defaults, `[think]` and `[ask]` timing in the audio and captions, sentence retakes, pitch widening with unchanged length on a synthetic voice, the missing-package fallback, pointer placement, the target editor with undo, and the remembered export size.

Automatic pointer matching was compared with hand-checked targets for four lectures (1,689 sentences). The previous rule placed 280 of 1,571 pointers correctly (18%). The new rule placed 195 of 479 correctly (41%) and left the other sentences without a pointer. The thresholds were chosen on the same lectures, so expect less on others. Review the targets before publishing.

How natural the livelier pitch sounds was not measured. Windows and macOS builds, GPU inference and physical desktops were not tested.

# Real FFmpeg export controls: PRs #22 and #23

Thirteen opt-in integration cases passed on Debian 13 x86-64 with Python 3.12.16,
PySide6/Qt 6.8.3, FFmpeg/ffprobe 7.1.6 and offscreen Qt. Actual CPU libx264 exports
covered encoder stop/resume, pause-excluded elapsed time, progress-derived ETA,
queue Hide/X while running and paused, paused cancellation, window/tab closure,
and cancellation of waiting jobs before the real unsaved-changes dialog.
Cancellation left no encoder process or partial output, including a per-slide
export after the first slide had finished. Source fixture hashes and a
pre-existing output sentinel remained unchanged.

Three completed six-second, 640×360 MP4s (two paced control cases and one unpaced
production-command export) passed independent ffprobe frame/codec/duration
checks and full audio/video decode. The control cases use FFmpeg's `-re` input
pacing through an observer of the original encoder context manager; neither the
exporter nor the encoder is replaced with a simulator. Timing is not an export
speed benchmark. Real Pop!_OS 22.04, its FFmpeg build, physical X11 title-bar
clicks, higher resolutions and long lectures remain unverified by this run.
The existing headless suite passed 695 tests with 36 skips in 225.47 seconds;
13 skips are these separately executed opt-in cases.
See [the executable test guide](docs/FFMPEG_EXPORT_INTEGRATION.md).

# 2.2 Professional • Linux verification

The 2.2 tests cover a recorded magnifier in decoded MP4 frames, slide fades, all six plot presets, editable diagrams, equation reuse across projects, and non-destructive audio cuts. A CPU run with local Qwen3 VL drafted an EEG pipeline. The Smart Audio dialog detected a repeated phrase, a filler and a quiet interval in synthetic English speech with Whisper Tiny. Selecting only the repetition left two audio segments referencing the original recording. These examples do not measure general model accuracy.

The production test with Kokoro exposed a retake that changed the professor’s opening. Retakes now preserve its recorded samples and caption when replacing an individual sentence. The test checks the exact three captions and compares the retained and changed audio separately.

Hardware scope was Debian 13 x86-64, offscreen Qt and CPU software encoding. The test host refused Unix domain sockets, preventing an Xvfb display. Real Pop!_OS and Ubuntu 22.04 desktops, display capture, GPU encoding, physical pen, microphone and camera still require device testing.

# Audio range preview and touchpad zoom

Offscreen Qt tests preview a dragged audio range, stop at its exclusive end, and check zoom without clearing the selection. The inputs include native pinch events sent to the Qt window and the keypad shortcuts used by the Pop!_OS Touchégg configuration. Physical touchpad events and speaker output still need device testing.

# 2.1 slide zoom and centering

Offscreen Qt tests exercise wheel and fine-scroll input, zoom around the pointer, constrained middle-button panning, both centering shortcuts and the Fit slide button. Four canvas sizes include 1142 × 651 and 1169 × 650. A separate text edit at 150% checked pointer mapping and fitting after toggling the timeline. These tests use simulated inputs. Physical ThinkPad scrolling remains unverified.

# 2.1 local error history and interface shading

Linux tests cover retained history across process restarts, main and worker exceptions, rotation, missing log storage, simulated native crash traces, filtering, clipboard and report output. The microphone error test uses an empty device list. No user audio or lecture content is needed.

Offscreen Qt ran four alternating style passes in the same 1536 × 940 editor, each with seven timed batches of 120 timeline updates after warmup. Median times per update were 4.52 and 4.52 ms with the earlier stylesheet and 4.40 and 4.62 ms with the new one. The canvas stayed 943 × 548. These measurements cover synthetic seeking and event processing. Physical ThinkPad input, live capture and compositor performance remain unverified.

# 2.1 automatic recording folders

Offscreen Linux tests used generated microphone audio to verify recording from an unsaved lecture, copying draft assets, reusing the same project for a second take, recent project registration and saving the edited manifest. They also covered both recorder modes, cancellation of manual selection, missing inputs, invalid destinations and duplicate names. Physical audio input on Pop!_OS was not exercised.

# 2.1 waveform zoom

Offscreen Linux tests sent Qt wheel events on separate and combined audio rows, checked pointer anchoring, selection retention, fine scroll deltas and zoom limits on a simulated one-hour timeline. A generated WAV test zoomed to a six-frame interval, cut 200 ms, exported MP4 and decoded the output to confirm the adjoining tones. Physical ThinkPad mouse and trackpad input remains unverified.

# 2.1 voice timeline

The headless Linux run passed 581 tests with 20 skips before the final menu addition. All 17 focused recording, processing, pen and timeline tests passed after adding right-click deletion. Checks used an FFmpeg synthetic mic, Qt mouse and stylus events, and generated audio. They covered inline recording and cancellation, separate and combined rows, reversed drags, range handles, cut, paste, undo, deleting a take or narrator, locked overlaps and original-file preservation. A decoded MP4 contained 300 Hz followed by 900 Hz after deleting the middle 600 Hz second. Physical devices remain untested.

# 2.1 microphone processing and stylus input

Local Linux FFmpeg 7 synthetic tests measured 11.3 dB attenuation of seeded stationary noise at Medium, 39.8 dB attenuation of a 20 ms simulated echo after adaptation and 5× quiet-tone gain. A test sample and recorded take produced identical PCM. These results are specific to the fixtures. Offscreen Qt stylus tests verified pressure, erasing, undo, persistence, MP4 stroke thickness and timed ink. Real ThinkPad Yoga pen events, speaker latency, room noise and Pop!_OS 22.04 FFmpeg 4.4 remain hardware acceptance checks.

# 2.1 microphone, speaker and webcam checks

The voice-only path was tested from the Narration button through insertion with a synthetic FFmpeg microphone. Device capability tests cover a simulated metadata-only V4L2 node. Other tests exercise live levels, silence, five-second sample playback to a substitute output process, preview, cancellation, preferences and the no-device state. The focused run passed 35 tests with two optional Wayland checks skipped. Local PulseAudio server sockets were unavailable in this environment. Physical audio routing, audible playback, real webcam frames, and permissions on Pop!_OS remain unverified.

# 2.1 Linux reliability checks

Support targets are Pop!_OS 22.04 and Ubuntu 22.04 on x86-64. The Ubuntu workflow exercises a virtual X11 display. Physical camera and microphone timing, Wayland portal approval, GPU encoding and model inference on a particular laptop need separate hardware checks.

On a local CPU-only Linux worker, a 50-slide alternating dark/light presentation passed background, transparent text box and shape pixel checks in both editable and LibreOffice-rendered modes. A 13-slide H.264/AAC export passed all 13 flash and tone onset checks. Local tests also exercised an interrupted save, interrupted media copy, a damaged latest draft and fallback to the previous draft.

A synthetic 180-second recording during a simultaneous CPU HD encode had a nine-frame endpoint spread. That exceeds our six-frame target. The editor now warns on this condition and keeps the original clips. Endpoint spread is a duration check, separate from the export flash and tone test. Ubuntu 22.04 workflow 49161316361 passed the standalone capture check with a one-frame spread, the virtual X11 recording and narrated tab switch, both installation formats and a Manim render.

During the local concurrent HD encode and offline suite, continuous playback missed its two-second test limit once. Three isolated reruns during encoding passed with the same limit. Background exports now run at reduced scheduling priority to favor the editor and recorder. This cannot guarantee real-time capture on a saturated machine.

# 2.1 workspace help and script editor

Tests cover the full ribbon toggle, keyboard restoration, saved preferences, tutorial search and navigation, hover text, and editing notes with Apply, Cancel and Undo. Long text dialogs share an editor sized to the available screen. Layout measurements are from Qt offscreen rendering.

# 2.1 narrated tabs and menu visibility

A repeated new-tab click during narration stalled the offscreen Qt editor during audio teardown. The regression test uses two synthetic 90-second tracks, clicks New tab during playback, checks recovery data, switches back and closes the new tab in a subprocess with a timeout. The menu shortcut and separate ribbon shortcut are exercised offscreen. The X11 workflow repeats the tab scenario on Xvfb. These tests do not certify physical audio devices.

# 2.1 Manim installer

The packaged interpreter can default to Clang on a GCC-only system. Manim installation now selects the system GCC and G++ from build-essential for this subprocess only. A local CPython 3.12.16 extension compiled, linked and imported with this configuration. The Linux verification job checks the packaged Manim render.

# 2.1 setup progress

Local tests cover progress messages split across reads, unknown sizes, stalls, redirected responses, cancellation, retry and verification with simulated downloads. Transfer speed and time remaining depend on the network and server. These checks do not download live model weights.

# 2.1 PowerPoint and pacing update

Offline tests use synthetic PPTX files, a deterministic 24 kHz voice and sample-level silence checks. They cover slide master and local backgrounds, transparent shapes, text runs, notes, bullet and paragraph delays, manual overrides, caption positions, retakes and incremental build timing. Model quality and physical desktop devices require separate validation.

# 2.1 setup update

Settings includes hardware discovery, optional dependency installation and local model checks. The setup regression tests exercise confirmation, cancellation, missing components, checksum failures and a read-only scan. The branch workflow additionally installs optional Python dependencies into a temporary packaged runtime and renders a Manim sample. Full inference requires the model files on the target desktop. A CPU-only runner cannot establish GPU support on a different host.

# SlideStudio Professional 2.1.0 preview

The 2.1 checks cover layer formatting, floating emphasis, both color themes, pinned inspectors, layout previews, thumbnail size, panel toggles, equal gaps, image placement, X11 selection and monitor offsets. Ubuntu 22.04 CI runs the native desktop check on Xvfb and records and decodes a temporary virtual screen before testing the packages. No test recording is uploaded. See the workflow result for each commit.

The supplied Pop!_OS diagnostics show X11, capture devices and a successful software encoder probe on 2.0. These observations do not verify physical 2.1 desktop permissions, microphone synchronization, cameras, GPU encoding or Wayland portal approval. Optional local model tests require separate weights and runtimes. Long export results below are from 2.0.

# SlideStudio Professional 2.0.0 preview

Native PySide6 workspace on the existing project and rendering engine. The branch adds tests for contextual ribbons, six layouts, small windows, independent projects, clipboard transfer, formatting, zoom, sorting, layers and batch operations. Screenshots use Qt offscreen at 1600 × 1000 and 1366 × 768.

During development a synthetic editable 200-slide PowerPoint export with periodic tones completed on CPU at 1280 × 720, 30 fps. FFmpeg decoded all 108,000 frames. The MP4 runs for 3,600 seconds and includes 200 chapters. This exercises long export with simple scenes. It does not measure continuous webcam, complex animation or model throughput.

Ubuntu 22.04 CI is configured for the headless suite and both Linux packages. Physical Pop!_OS 22.04 X11 / Wayland, capture devices, GPU acceleration and optional local model inference still require host validation. Existing project schema and integer-frame timing are unchanged. A three-slide starter project created from 8723b4f opened in 2.0. After duplicating its video slide, saving and reopening, both assets passed checksum verification and the recovery copy matched the 1.7 manifest.

# SlideStudio Professional 1.7.0

Development validation used CPU processing with Qt offscreen. The 100 workspace tests include forced process exit after checkpointing, hash-based repair, presenter window rendering with a synthetic camera pixmap, PowerPoint objects, mixer DSP and signal math. Qwen3 VL drafted learning objectives from a frequency example. Kokoro Sky narrated a two-slide animated EEG project with a 720p video and SCORM export.

During development the CPU export pipeline completed synthetic editable PowerPoint workloads with occasional tone tracks. A 200-slide 640×360 run produced 324,000 frames over three hours. A 30-slide 3840×2160 run produced 54,000 frames over 30 minutes. Both passed full decode, chapter timing, audio duration and frame count checks. These exercise static rendering, not sustained camera footage. No native Pop!_OS desktop, physical second monitor, GPU, live devices, Wayland portal, FUSE mount or LMS server was available. Project schema remains 1. Historical projects have not been exhaustively tested.

# SlideStudio Professional 1.6.0 • AI Lecture Production Edition

Development validation used Qt offscreen, CPU inference and Ubuntu 22.04 FFmpeg 4.4.1. A 50-slide synthetic PPTX with speaker notes completed at 720p with captions, timed camera cues, chapter markers, transcript and SCORM output. Full decode and 49 unchanged narration hashes passed. MODNet produced a transparent presenter overlay from a prerecorded sample. No native Pop!_OS, GPU, live microphone, live camera, FUSE mount, Wayland portal or real Moodle server has been validated. The 1.5.1 compatibility limits below still apply.

# SlideStudio Professional 1.5.1 • Jammy compatibility

The Linux x86-64 packages bundle private CPython 3.12.16 and pinned core Python dependencies. No system Python 3.12 or system venv package is required. The source-only build omits example media. The application still uses system FFmpeg, libseccomp and desktop libraries.

On Debian 13, the packaged Python environment ran with the Ubuntu 22.04 glibc 2.35 loader, extracted Jammy libraries and FFmpeg 4.4.1. Qt offscreen ribbon navigation, preview, CPU export and decoded color checks passed. Qt xcb and Wayland plugin linking was checked separately. No physical GPU, microphone, camera, working desktop sockets or Pop!_OS installation were available. Hardware acceleration, native screen sharing, audio routing and live desktop behavior remain unverified.

# SlideStudio Professional 1.5 • Linux amd64

The two-hour 720p endurance exercise completed with 216,000 frames, a full decode, 100 unique chapter samples and signal in all chapters. This exercise ran on the incoming CPU export path during development. The final package also includes explicit decoder cleanup and an adjustment to start resumed recording segments at the first capture launch.

Tested on Debian 13 with Qt offscreen. The 3840×2160 CPU x264 sample decoded with audio and 174 frames. Encoder selection and fallback tests include simulated failures. No GPU device, native desktop session or physical recording hardware was available. The native desktop check reported the missing session. Wayland portals, X11, physical recording and GPU throughput still need desktop validation. Target systems are Ubuntu 24.04 and Pop!_OS 24.04. Testing the extracted package does not establish compatibility on those systems.

The editor exercise used 100 synthetic slides with 178 timed layers per slide. Offscreen median slide change plus seek was 9.28 ms. Median seeks on a single slide took 3.08 ms. Peak process RSS was 171372 KiB. These figures are workstation-dependent. The queue uses separate snapshots in RAM and renders sequentially. Only project recovery persists between launches.

# SlideStudio Professional 1.4 • Academic courses

Semester planning, template-based lessons, reviewed short-answer questions, SCORM 1.2 and Moodle XML export, restricted LaTeX equations and nine signal animations. The accompanying verification report distinguishes automated tests from physical hardware and LMS checks. The older sections below are historical.

# SlideStudio Professional 1.3 • AI Studio

The course queue uses separate editable output folders. The 50-slide test uses synthetic PowerPoint speaker notes with Kokoro synthesis. Separate PDF tests exercise Qwen3 VL and Whisper. Review all generated material, particularly technical units in automatic transcription. See the accompanying verification report. Native desktop and hardware tests remain open. Prior results below are historical.

# SlideStudio Professional 1.2 • Linux amd64

The workbench tests cover ten scenarios including edits through actual Qt mouse events, FFmpeg media import and two simulated displays. The second screen was a Qt offscreen display. Physical multi-monitor placement and live recording remain device checks. See the accompanying 1.2 verification report for the final suite and package results. Older benchmark results below are historical.

# SlideStudio Professional 1.1 • Linux amd64

The new dashboard, local thumbnails, four-slide templates, vector ribbon and theme preference use the existing editor and project schema. The target systems are Ubuntu 24.04 and Pop!_OS 24.04 x86-64 with Python 3.12.

Validation runs on Debian 13 with Qt offscreen. The release report records test results. Physical GPU, Wayland capture, camera, microphone and system installation require on-device checks. The hour-long benchmark below belongs to v1.0.

# SlideStudio Professional 1.0 • Linux amd64

This release includes a hash-checked bootstrapper, setup locking and repair, two autosaves, recovery from saved versions, accessible panel navigation and whole-second build optimization. The core application uses Python 3.12. The Debian installer needs internet for the first launch. Optional AI engines and weights remain separate.

The release test host is Debian 13 with Qt offscreen and no GPU or interactive display. Live Wayland consent, camera and microphone timing, physical acceleration and system-wide installation on Ubuntu or Pop!_OS require on-device validation. The 1080p test uses the included Kokoro speech tracks on repeat with timed text and a stepped progress indicator. This is a duration and timing workload. It does not measure the time needed to author or synthesize an hour of original content.

See the accompanying verification report for final results. The following sections contain historical test evidence from earlier versions.

# SlideStudio Professional 0.9 • Verification

Test host • Debian 13 x86-64, Python 3.12, PySide6 6.8.3 and FFmpeg 7.1.6. The editor ran with the Qt offscreen backend. The host exposed neither an interactive display nor a physical GPU. No hardware speedup is claimed.

## Measured results

The full offline suite passed 237 tests in 132.78 seconds. A separate 75-second Whisper check starting 3.7 seconds into the exported lecture returned 24 timed segments across two decoding windows. The check covered timeline bounds and the presence of speech on both sides of the one-minute boundary.

| Check | Result |
|---|---|
| 60-minute HD export | Passed. The generated PowerPoint project had 50 slides of 72 seconds each. All were opened, saved, reopened, selected and rendered. The MP4 contains 108,000 H.264 frames at 1280 × 720 and 30 fps. Video and stereo AAC each measured 3,600.000 s. All 50 chapter titles and start times matched. FFmpeg decoded the entire video and audio with errors treated as fatal. |
| Runtime | The automatic path selected x264. The run took 144.52 s from startup through export, including setup and import, and 163.34 s through full decoding. CPU time through export was 8.97 s for the parent and 379.71 s for children. Peak resident memory was 152,240 KiB in the parent and 181,760 KiB in the largest child. These peaks may occur at different times. |
| Memory comparison | Identical 24-slide, 3840 × 2160 BMP workload, separate processes on the same host. Each slide was selected and its displayed center pixel checked. The v0.8 parent peaked at 557,060 KiB and v0.9 at 232,892 KiB, a 58.2% reduction. The cache was at its default 64 MiB. This measures the editor on an image-heavy workload. It does not predict total system memory or AI model memory. |
| Video acceleration | Real four-frame CPU probe passed. NVENC could not load libcuda.so.1, Quick Sync could not create a Media SDK session and VA-API had no render node. The automatic selector chose CPU. Physical hardware and throughput remain unverified. |
| Desktop | D-Bus failed to create a local socket. Sway could not create a Wayland socket. Xvfb failed to create X11 listening sockets. The native desktop command refused to report a pass. Offscreen validation exercised an exposed Qt window, all eight tabs, navigation, timed playback, a two-slide background HD export and pixel checks on both decoded slides. |
| AI | The supplied ONNX runtime reported no CUDA execution provider. CTranslate2 reported zero CUDA devices. The inference tests used actual local models on CPU. GPU provider selection and failures are covered with test doubles. Qwen vision drafting remains on CPU. |

## Limits and follow-up

The full-hour run used static text slides and continuous repeated speech from an example recording. It checks timing, chapter placement, audio handling and export stability. It does not establish hour-long performance for moving video, 1080p, camera capture or uninterrupted AI writing. Hardware checks still require a desktop with the appropriate drivers.

After installation run `slidestudio-professional --desktop-check` in the graphical session. Check the JSON backend and selected encoder. Use Review → Performance for resolution-specific probes. Record → Test Wayland separately opens a screen-sharing consent flow for a temporary test. Physical speakers, microphone, camera, desktop permission handling and A/V sync require direct verification. See README.md for benchmark commands.

# SlideStudio Professional 0.8 • Verification

Linux x86-64 preview tested on Debian 13 using Python 3.12, PySide6 6.8.3, Qt offscreen, FFmpeg and local CPU inference. All AI workers use the project's network restrictions. Test decks were synthetic. No personal lecture material was needed.

## Endurance and production

| Test | Measured result |
|---|---|
| Editable PowerPoint import | Created 50 slides with titles, values and notes. Imported them, saved a manifest, reopened it, selected each slide and grabbed the canvas. Verified all notes and project equality. Elapsed time through display was 0.92 s. |
| One-hour export | Passed. Fifty 72-second chapters at 640 × 360 and 30 fps. The static-slide test used a repeated speech sample to exercise continuous audio. H.264 and AAC each measured 3,600.000 s. Counted 108,000 video frames. Verified all chapter titles and start times. FFmpeg decoded both streams to the end with errors treated as fatal. |
| Time and resources | From startup through export, 135.33 s elapsed. Through complete decode, 188.19 s elapsed. CPU time through export was 25.29 s for the parent and 391.92 s for its children. Peak resident memory was 148,824 KiB for the parent and 158,196 KiB for the largest child. These values come from getrusage and are not a simultaneous system peak. |
| Separate HD production | Passed. A second 50-slide PowerPoint deck contained 100 scripted sentences. Kokoro generated 50 audio tracks. MiniLM produced 100 laser cues. Verified 100 subtitle entries after reopening. Production through save and reload took 108.03 s. Through HD export and full decode it took 138.97 s. The 1280 × 720 output contained 7,556 video frames, 50 chapters and 251.87 s of video. |
| Missing notes | An English slide with blank notes went through Qwen vision drafting, speech, cues, captions and a background 720p MP4 export. A first attempt during concurrent testing failed inside the vision engine. The isolated repeat passed. The exact cause was not determined. |
| Demonstration | The supplied EEG example contains three authored scripts, synthesized voices, six captions and three chapters. Reopened and exported with the standard Qt event loop, then fully decoded. Duration was 17.07 s. |

## Scope and limitations

The hour test is an endurance check at draft resolution. The HD test covers a shorter lecture. Neither establishes sustained HD performance for a full hour of moving video. The 50-slide production test used existing scripts. It did not generate 50 Qwen drafts. Timings vary by machine. To reproduce the tests, follow the 0.8 instructions in README.md and run bash scripts/test.sh --ai with the model files installed.

Review model-generated text, mathematical readings and semantic targets before publication. Automatic line reveals require editable text. Flattened PDF pages use available text locations for pointers. The voice preview test can verify WAV creation and opening the player, but cannot verify audible output on a physical speaker. Live Wayland permissions, device sync, actual cameras and microphones and a system-wide Ubuntu or Pop!_OS installation remain unverified.

# SlideStudio Professional 0.7 • Verification and limitations

**145 tests passed in 76.60 seconds** with the optional AI suite enabled.

The Linux preview was tested on Debian 13 with Python 3.12, Qt offscreen, local CPU models and network-restricted inference workers. Run `bash scripts/test.sh --ai` with the dependencies and models in README.md to reproduce the suite.

| Area | Evidence |
|---|---|
| Deck import | Opened PDF and editable PowerPoint projects. Checked rendered PowerPoint text extraction and speaker notes, saved and reopened a narrated project. |
| Local scripts | Qwen3 VL processed an image-only test slide through the actual worker. Generated two additional scripts from the included Beamer example. The first draft mentioned a page number. The prompt was revised and the demo scripts were edited for clarity and scientific accuracy. |
| Review and editing | Tested default protection of notes, rejection, editing, selective approval, restoring notes and undo. Separately exercised the ribbon dialogs with a substitute draft response and verified that the slides-without-notes option preserved existing notes. |
| Speech | Generated real Kokoro recordings at 0.8× and 1.3×. Verified the duration ordering and at least half a second of digital silence. Checked pronunciation boundaries, malformed dictionary rows, pause limits and stale voice detection. |
| Demo | Decoded 782 H.264 frames at 1280 × 720 with AAC narration. Video duration was 26.067 seconds and audio was 26.066 seconds. The measured peak was −6.9 dB. |
| Limits | Quality testing covered short English examples. Other languages, large classes of scientific figures, long lectures, physical capture devices, live Wayland consent and system-wide installation on Ubuntu or Pop!_OS still need real-world validation. Check each generated explanation before publishing. |

## Earlier release evidence

# SlideStudio Professional 0.6 • Verification and limitations

Final automated run • 136 passed in 56.37 s, including the five-second test dialog with synthetic input and deletion of its temporary file. The extracted Debian package passed initial and repeat launches in a clean user environment.

Build host: Debian 13, Python 3.12, PySide6 6.8.3, offscreen Qt and local model files. Run bash scripts/test.sh --ai after installing dependencies and models. GStreamer tests require the tools, PipeWire plugin, base and good plugins. No physical desktop is captured by automated tests.

| Area | Coverage |
|---|---|
| Advanced timeline | Linked moves and splits, unlink, ripple boundary mappings, lock protection, markers, undo, playback across slides, snap, zoom, crop, mirror, mask, fades, keyframes, five speeds, still frame and solo audio. Tests decoded exported frames and audio. |
| Recording studio | Simulated four sources, preview, level meter, scrolling, countdown cancellation, device failure, low storage, pause and resume, segment placement, annotation output, retake, save and undo. A teleprompter scroll test initially failed. Switching to a pixel-scrolling editor resolved it. |
| Three-minute capture | Synthetic screen and camera produced 5,417 frames each. Audio duration rounded to 5,416 frames including shutdown delay. One frame endpoint spread measures duration agreement only. |
| Wayland | Tested the D-Bus message sequence against a simulated portal with real message serialization, cancellation, denials, stream serial/node selection, file descriptor cleanup, and selection of Wayland over XWayland. Actual GStreamer encode, end-of-stream, MKV and decoding were exercised with a synthetic source. |
| Real hardware | The isolated host denied Unix socket creation, so the live compositor, D-Bus and PipeWire could not start. Screen permissions, actual Wayland or X11 video, webcam, audio devices and hardware sync remain unverified. The bundled Record → Test Wayland command is intended for a real user session. |
| Packaging | Linux amd64 Debian bootstrapper and source distribution. The test script extracts the package into a temporary directory and tests two launches. System-wide apt installation on Pop!_OS remains unverified. |

Only grant screen sharing for intended content. Check your export before relying on it. Wayland capture is experimental. Known limits include compositor-specific support, possible initial device offsets, manual import for interrupted takes, and no automatic device-drift correction.

New runtime dependencies include dbus-next 0.2.3 (MIT), system XDG Desktop Portal, PipeWire and GStreamer including VP8 and Matroska plugins. These system components are not bundled. The sections below describe older releases.

# SlideStudio Professional 0.5 • Historical verification report

Debian 13, Python 3.12, Qt offscreen. The combined offline suite passed 101 cases in 34.19 seconds with bash scripts/test.sh --ai. Counts include parameterized boundary cases and the original 17 tests. Tests use disposable projects, synthetic media and actual local model files.

| Deliverable | Evidence |
|---|---|
| Workspace | Qt window opened, 1250×760 layout checked, larger workspace captured in docs/professional.png. |
| Ribbon | All eight tabs selected with Qt mouse events. New slide, undo and redo exercised. |
| Narration | Per-slide scripts, live Kokoro generation from the panel, stale audio warning, batch notes and alternate voice on a single slide. |
| Timeline | Real Qt drag events for start, end, move, snapping and undo. Trim boundary cases with locked layers, zoom and source limits. |
| Quality | Navigation to flagged layers, missing file test and FFmpeg mixed audio test with clipping and silence. |
| Recovery | Forced subprocess exit after checkpoint, timer checkpoint, startup restore, manual versions, undo, atomic write failure. |
| Diagnostics | System and missing-tool reports, synthetic H.264 and AAC encode through the diagnostic worker. |
| Models | Verified all four model groups. The MiniLM Install button retrieved runtime packages and checked both model files in a clean user environment. Corrupt file rejection tested. |
| Regression | Original tests plus UI, processing, 500-slide metadata navigation and save/reopen, offline socket denial and application launch. |
| Linux installer | Debian amd64 package with bundled wheel and user-local environment. Test command is bash scripts/test-deb.sh. No privileged installation on the host. |

An earlier combined run was stopped by automatic review for an unexpected Microsoft telemetry connection. The payload and originating dependency were not established. The release disables ONNX Runtime telemetry and blocks IP socket creation in local workers and the test runner. The subsequent complete offline test passed. Installation and model downloads require network access.

This remains a preview. A clean Pop!_OS machine, live display integration, physical capture, real-device latency and long lecture exports still need validation. No automatic snapshot pruning. Keep backups. The historical matrix below describes earlier releases.

# 0.4 baseline • feature matrix and backlog

Build environment Debian 13, Python 3.12.16, FFmpeg 7.1.6, offscreen Qt. Commands in README.md. Seventeen automated tests passed with TEST_AI=1. Real Pop!_OS acceptance remains open.

| Area | Implemented | Outstanding |
|---|---|---|
| Editor | Dockable panels, fit canvas, slide thumbnails, drag objects, numeric resize and rotation, plain text, images, rectangles, ellipses, layer order and undo | Multi-select, drag reorder, rotation-aware hit testing, guides, grouping, clipboard, themes, equations and advanced animation |
| Projects | Schema 1, asset copies and checksums, atomic JSON, 60-second recovery, independent duplicates | Migration, checksum verification, relink UI, recovery for never-saved drafts and orphan cleanup |
| Timeline | Frame stepping, playback, per-layer timing, gain and mute, split | Draggable bars, ripple, linked edits, fades and project preview. Preview gain caps at 100%. Thumbnail previews omit video. Large copies, decoding and probing can block UI. |
| Recording | Experimental X11 origin capture, V4L2 and PulseAudio inputs, MKV files, launch offsets | Synthetic sine input tested only. No native Wayland capture, device preview, meters, pause or guaranteed sync. X11 capture can include the app. |
| MP4 | Worker, progress, cancellation, clean cuts, H.264/AAC with audio delay and silence, resolution and duration checks | Requires libx264 and AAC. No hardware fallback, proxies, HDR or 60 fps. Many media inputs can exhaust resources. |
| Distribution | Source, install script, desktop entry and wheel instructions | Pop!_OS install smoke test, AppImage/deb, hardware/performance benchmarks and advanced roadmap |

Tests cover navigation, five-slide recovery and reload, invalid paths, interrupted replacement, generated media split and original bytes, simulated capture, three-color export order and cancellation, 1080p delayed sound decoded to PCM. No physical device or compositor was available.

## Next acceptance run

On Pop!_OS use title and image A, record B with three minutes of screen, camera and narration including clap markers at start and end. Save, restart, add a second take C, duplicate B, trim and move only the copy, reorder and export B and all slides. Compare markers, durations, hashes and camera placement. Log drift, memory, seek latency and export time. Test device removal and low disk space. Prioritize capture reliability, asynchronous import and decoding, then richer editing.

## Dependency inventory

Python 3.12 (PSF), PySide6 and Qt 6.8.3 (LGPL/GPL/commercial depending on component), PyAV 16.0.1 (BSD-3-Clause with FFmpeg libraries), pytest 9.2.0 and pytest-qt 4.4.0 (MIT), setuptools 80.9.0 (MIT). System FFmpeg/ffprobe depend on distro build licensing including GPL with x264. PulseAudio utilities and DejaVu fonts are system dependencies. No dependency binaries included. Review distribution licensing before bundling.
0.2 adds batch local import, new video slides and independent audio. Tested MP4 and MKV, undo and redo, persistence and exported sound timing.

## 0.3 • Local inference and integrity checks

The original eight tests passed before the changes. The full suite passed on Debian 13 offscreen with actual local model weights. New tests check caption placement and undo, a decoded fade, rejection of missing or changed media, and a live CPU workflow. The live test selects a fade with MiniLM, synthesizes a short English script with Kokoro, checks for the word “brain” in Whisper captions, saves and reopens the data, and exports a 720p MP4. The demo contains six seconds each of H.264 and AAC. This is a smoke test, not a measurement of speech accuracy. A first headless run waited on an unsaved-changes dialog during teardown. The test fixture now explicitly discards its own temporary project.

Remaining risks include recording-device and compositor behavior, long sessions, large media, drift, memory, captions for technical terms, and model performance on the target computer. Verify a short recording locally before use. Never discard original lecture recordings.

## 0.4 • Lecture projects

Latest run on the Debian build host with QT_QPA_PLATFORM=offscreen and local models, bash scripts/test.sh --ai — 17 passed in 30.84 s. Includes rendered PowerPoint with notes, generated narration, reloading, replacing slide two while retaining slide one, combined and separate MP4 export, PDF, simplified PowerPoint, MathText, audio filtering, waveform peaks and Spanish narration to Whisper Small. All twelve model files verified by SHA-256. The host used a pre-existing Python 3.12 environment and locally extracted build headers. Clean Pop!_OS installation remains unverified.

Additional exercises included a legacy PPT conversion, a compiled two-page Beamer project with two individual MP4s and a 12.30 s combined lecture, rendering a five-second damped signal in Manim, synthesizing UK English, French, Italian and Portuguese, and importing 50 synthetic PDF pages then editing the last script and reopening. Synthetic screen and camera plus audio capture for 180 s produced 5417, 5418 and 5418 frames respectively including shutdown delay. This only measures track endpoints. Hardware, audio quality, clock drift and hours-long export remain unverified. Very large decks can exceed file descriptor or memory limits, especially with many simultaneous audio inputs. Export in ranges if needed. Back up projects before upgrading.

New dependencies include python-pptx (MIT), pypdfium2 (Apache-2.0 or BSD-3-Clause plus PDFium third-party notices), Matplotlib (PSF-based), optional Manim Community (MIT), system LibreOffice Impress (MPL-2.0) and Systran faster-whisper-small (MIT). See pyproject.toml and scripts/models.json. No third-party software or model binaries are bundled.
