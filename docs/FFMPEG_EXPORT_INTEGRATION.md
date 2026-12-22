# Real FFmpeg export acceptance: PRs #22 and #23

Requirements recovered from:

- https://github.com/berdakh/slidestudio/pull/22 — merged as `befe112ed56e32dd2d164b2694e6151915a2ed85`.
- https://github.com/berdakh/slidestudio/pull/23 — merged as `019a44b1ac4aa4b4cc35e73cd195b1ccb5c7ee16`.

Both merges occurred on December 22, 2026 UTC. This patch targets the latter merge.
No application code, project formats, dependency pins or existing tests change.

## Coverage and evidence boundaries

| Requirement | Automated check |
| --- | --- |
| CPU MP4 rendering | Actual `Studio → ExportQueue → Job → export → FFmpeg` with `encoder=cpu`; assert `libx264`, no hardware flags and `/proc/PID/exe` identifies FFmpeg. |
| Pause and resume reach encoder | Click the active-export button; read Linux `/proc/PID/status` to confirm stopped state, then resumed state and completion. |
| Elapsed time and ETA | Derive ETA from real progress samples, hold pause for 1.2 seconds and assert active milliseconds stay frozen; resumed time advances, paused milliseconds are excluded and final elapsed text is retained. |
| Separate queue pause | Hold the next queued job while resuming and completing the current encoder; assert no second process starts. |
| Queue hiding | Click Hide and dispatch a close event through the Qt native window; assert hidden queue, visible editor and unchanged live export. Reopen using the status-bar button. |
| Cancellation while paused | Cancel a selected live encoder, including per-slide export after its first slide has completed; assert thread/process exit, cancelled status and no partial files or temporary directories. |
| Editor window and tab closing | Exercise both entry points with a running job, a paused job and waiting jobs. Click the actual Cancel export and close button and then the actual Discard button in the ordinary save prompt. Assert the latter sees no active job, no waiting jobs and every child reaped. |
| Other warning choices | Keep open and Open export queue leave a paused FFmpeg process alive; Keep open is both the default and escape button. |
| File integrity | Independent `ffprobe -count_frames`: H.264/yuv420p, 640×360, 30 fps, exactly 180 frames, AAC at 48 kHz and six-second stream/container durations within one frame. Full audio/video decode with `ffmpeg -xerror`; sample red/blue slide pixels and non-silent decoded PCM. |
| Preservation | Disposable source, settings, cache, draft state and output roots. Hash source manifest/audio and a pre-existing output sentinel before/after; verify no leftover FFmpeg child. |

A separate unpaced test exports and validates the same fixture with the original
production FFmpeg arguments, without input pacing.

The control tests observe the original `encoder_process` context manager and add
FFmpeg's `-re` input pacing to its rawvideo input. This gives fast CPUs a reliable
interval for UI operations. Encoding, audio mixing, rendering, signals, process
cleanup, MP4 validation and publishing all use production code. No Python child
stands in for FFmpeg, no simulated exporter is installed, and dialogs are driven
through their actual buttons. The test-only pacing does not measure export speed.

The generated fixture has two three-second colored slides, a short rectangle
reveal to force per-frame rendering and a generated 440 Hz WAV. It requires no
models, microphone, GPU, existing projects or API credentials. Missing FFmpeg,
ffprobe or libx264 fails an opted-in run rather than silently skipping it.
Default test discovery skips this module unless `SLIDESTUDIO_TEST_FFMPEG=1`.

Offscreen Qt verifies application event handling. A dispatched native-window
close event does **not** verify physical title-bar interaction with Pop!_OS's
window manager. A real Pop!_OS 22.04 desktop, its distribution FFmpeg build,
physical X11 title-bar clicks, visual responsiveness, long lectures and higher
resolutions require acceptance on that system. No throughput or hardware claims
are made by these short tests.

## Pop!_OS 22.04: run in a disposable checkout

Save the supplied patch to Downloads. These commands create a new checkout and
virtual environment without pulling into your installed checkout or opening any
saved lectures. Python 3.12 is required by SlideStudio; Pop!_OS's default Python
3.10 does not satisfy its package metadata. Use the existing SlideStudio 2.2
runtime below, or set `SLIDESTUDIO_PYTHON312` to another Python 3.12 executable.

```bash
sudo apt-get update
sudo apt-get install -y ffmpeg libseccomp2 libegl1 libgl1 libxkbcommon-x11-0 \
  libxcb-cursor0 libpulse0 fonts-dejavu-core libxcb-icccm4 libxcb-image0 \
  libxcb-keysyms1 libxcb-render-util0 libxcb-xinerama0 libx11-xcb1

work_dir=$(mktemp -d -t slidestudio-pr23-XXXXXXXX)
git clone https://github.com/berdakh/slidestudio.git "$work_dir/repo"
cd "$work_dir/repo"
git checkout --detach 019a44b1ac4aa4b4cc35e73cd195b1ccb5c7ee16
patch_file="$HOME/Downloads/SlideStudio-PR22-23-FFmpeg.patch"
git apply --check "$patch_file"
git apply "$patch_file"

test_python="${SLIDESTUDIO_PYTHON312:-${XDG_DATA_HOME:-$HOME/.local/share}/slidestudio/app-2.2.0/bin/python}"
"$test_python" -c 'import sys; assert sys.version_info[:2] == (3, 12), sys.version'
"$test_python" -m venv .venv-ffmpeg
.venv-ffmpeg/bin/python -m pip install -e '.[test]'
SLIDESTUDIO_TEST_PYTHON=.venv-ffmpeg/bin/python \
  bash scripts/test-ffmpeg-export.sh --junitxml="$work_dir/ffmpeg-results.xml"
```

If Python 3.12 is already on PATH, set `test_python=$(command -v python3.12)`
before the version and venv commands. Installing requirements needs internet;
the test runner blocks IP sockets using SlideStudio's existing offline runner.

The runner defaults to offscreen Qt and enforces a five-minute outer deadline.
For an additional visible X11 pass, run the following in your desktop Terminal:

```bash
SLIDESTUDIO_TEST_PYTHON=.venv-ffmpeg/bin/python QT_QPA_PLATFORM=xcb \
  bash scripts/test-ffmpeg-export.sh --junitxml="$work_dir/ffmpeg-x11-results.xml"
```

The X11 pass still dispatches close events automatically. For physical title-bar
acceptance, open only a disposable fixture in the editor: pause an export, click
the queue's X, reopen the queue and resume; then pause another export, click the
editor's X and choose Cancel export and close. Confirm no output is published
and that the regular save question appears only after cancellation completes.
Keep these observations separate from automated results.

To run the existing full headless suite in the disposable checkout:

```bash
.venv-ffmpeg/bin/python -m venv .venv
.venv/bin/python -m pip install -e '.[test]'
suite_dir=$(mktemp -d -t slidestudio-suite-XXXXXXXX)
XDG_CONFIG_HOME="$suite_dir/config" XDG_STATE_HOME="$suite_dir/state" \
XDG_DATA_HOME="$suite_dir/data" XDG_CACHE_HOME="$suite_dir/cache" \
PYTEST_ADDOPTS="--junitxml=$work_dir/headless-results.xml" bash scripts/test.sh
```

Keep the checkout and XML for review. All generated test media use pytest's
temporary folders; the shell wrapper removes its private settings directory.
Do not run the test commands against a project directory. Publishing the patch,
a branch or a PR requires the owner's explicit approval.
