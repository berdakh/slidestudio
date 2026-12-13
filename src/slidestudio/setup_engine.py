"""Process boundary for optional runtime installation, hardware probes and self-tests."""

import fcntl
import json
import os
import shutil
import subprocess
import sys
import sysconfig
import tempfile
from importlib import metadata
from pathlib import Path

from . import acceleration, models

SYSTEM = (
    "pciutils",
    "ffmpeg",
    "build-essential",
    "pkg-config",
    "libcairo2-dev",
    "libpango1.0-dev",
    "libsndfile1",
    "espeak-ng",
)
MANIM = ("manim==0.22.1",)
ORDER = (
    "Kokoro",
    "Whisper Tiny",
    "Whisper Small",
    "MiniLM",
    "MODNet",
    "Qwen3 VL",
    "Manim",
)


def missing_system():
    result = subprocess.run(
        ["/usr/bin/dpkg-query", "-W", "-f=${Package} ${db:Status-Status}\\n", *SYSTEM],
        capture_output=True,
        text=True,
        check=False,
        timeout=20,
    )
    installed = {
        line.split()[0]
        for line in result.stdout.splitlines()
        if line.endswith(" installed")
    }
    return [pkg for pkg in SYSTEM if pkg not in installed]


def system_install(packages):
    if not packages:
        return
    if not set(packages) <= set(SYSTEM):
        raise ValueError("Unexpected system package")
    if not Path("/usr/bin/pkexec").exists():
        raise RuntimeError(
            "Desktop authorization unavailable. Run sudo apt install "
            + " ".join(packages)
        )
    subprocess.run(
        [
            "/usr/bin/pkexec",
            "/usr/bin/apt-get",
            "--no-remove",
            "--no-upgrade",
            "-y",
            "install",
            *packages,
        ],
        cwd="/",
        check=True,
        timeout=1200,
    )


def missing_python(pins):
    result = []
    for spec in pins:
        pkg, ver = spec.split("==")
        try:
            if metadata.version(pkg) == ver:
                continue
        except metadata.PackageNotFoundError:
            pass
        result.append(spec)
    return result


def build_environment():
    """Use Ubuntu build-essential for extensions even when CPython was built with Clang."""
    env = os.environ.copy()
    for name, compiler in (
        ("CC", "/usr/bin/gcc"),
        ("CXX", "/usr/bin/g++"),
        ("LDSHARED", "/usr/bin/gcc"),
        ("LDCXXSHARED", "/usr/bin/g++"),
    ):
        if not os.access(compiler, os.X_OK):
            raise RuntimeError(
                "Manim requires build-essential. Install it and run setup again."
            )
        # Preserve CPython's thread flags and linker hardening.
        cmd = sysconfig.get_config_var(name) or (
            "cc -shared" if name.startswith("LD") else "cc"
        )
        env[name] = compiler + " " + cmd.partition(" ")[2]
    env["AR"] = "/usr/bin/ar"
    return env


def install_python(pins):
    if sys.prefix == sys.base_prefix:
        raise RuntimeError("Launch SlideStudio from its private environment.")
    with tempfile.TemporaryDirectory() as folder:
        constraints = Path(folder) / "core.txt"
        constraints.write_text(
            "".join(
                f"{name}=={metadata.version(name)}\n"
                for name in (
                    "av",
                    "PySide6",
                    "matplotlib",
                    "pillow",
                    "numpy",
                    "python-pptx",
                    "pypdfium2",
                )
            )
        )
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pip",
                "install",
                "--disable-pip-version-check",
                "--no-input",
                "--progress-bar",
                "off",
                "--constraint",
                str(constraints),
                *pins,
            ],
            check=True,
            env=build_environment() if pins == MANIM else None,
            timeout=1800,
        )


def adapters(base=Path("/sys/class/drm")):
    if shutil.which("lspci"):
        result = subprocess.run(
            ["lspci", "-nnk"], capture_output=True, text=True, check=False, timeout=10
        )
        rows = [
            line.strip()
            for line in result.stdout.splitlines()
            if any(
                key in line.lower()
                for key in (
                    "vga compatible controller",
                    "3d controller",
                    "display controller",
                )
            )
        ]
        if rows:
            return rows
    names = {"0x8086": "Intel", "0x1002": "AMD", "0x10de": "NVIDIA"}
    rows = []
    for node in sorted(base.glob("renderD*")):
        try:
            dev = node / "device"
            vendor = (dev / "vendor").read_text().strip()
            ident = (dev / "device").read_text().strip()
            rows.append(
                f"{names.get(vendor, vendor)} {ident} • {(dev / 'driver').resolve().name} • {node.name}"
            )
        except OSError:
            rows.append(node.name)
    return rows


def hardware():
    print("Session •", os.getenv("XDG_SESSION_TYPE", "unknown"))
    print("GPU •", " / ".join(adapters()) or "No GPU identified")
    acceleration.probes.cache_clear()
    for key, node, err in acceleration.probes(720):
        print(
            acceleration.NAMES[key],
            node,
            "•",
            err.splitlines()[0] if err else "720p encode passed",
        )
    if not any(not err for _, _, err in acceleration.probes(720)):
        raise RuntimeError("No encoder passed the test")
    mode, node = acceleration.choose("auto", 720)
    print("Automatic encoder •", acceleration.NAMES[mode], node)


def inference(name, folder):
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "slidestudio.setup_checks",
            name,
            str(folder or Path.cwd()),
        ],
        text=True,
        capture_output=True,
        errors="replace",
        check=False,
        timeout=750,
    )
    if result.returncode:
        raise RuntimeError(
            result.stderr[-700:] or f"Worker exited with code {result.returncode}"
        )
    print(result.stdout.strip().splitlines()[-1])


PROGRESS = "SLIDESTUDIO_PROGRESS "


def report_progress(*fields):
    print(PROGRESS + json.dumps(fields), flush=True)


def run(mode, stop, approved=()):
    failures = []

    def step(label, fn):
        if stop.exists():
            raise InterruptedError
        print("\n›", label, flush=True)
        try:
            fn()
        except InterruptedError:
            raise
        except (
            OSError,
            RuntimeError,
            ValueError,
            subprocess.SubprocessError,
            ImportError,
        ) as exc:
            print("FAILED •", label, "•", exc, flush=True)
            failures.append(label)
            return False
        print("PASS •", label, flush=True)
        return True

    if mode != "install":
        step("GPU and H.264", hardware)
    missing = missing_system()
    print("System packages missing •", ", ".join(missing) or "none")
    for title, pins in (("AI runtimes", models.AI_PACKAGES), ("Manim", MANIM)):
        print(title, "missing •", ", ".join(missing_python(pins)) or "none")
    for name, (_, size, files, _) in models.GROUPS.items():
        count = sum((models.root / path).is_file() for path in files)
        print(f"{name} • {count}/{len(files)} files present • {size}")
    print("Model storage •", models.root)
    print("Python environment •", sys.prefix)
    if mode == "scan":
        print("Inventory only. Run Test all to verify files and run inference.")
        return int(bool(failures))
    if mode == "install":
        allowed = [x for x in missing if x in approved]
        if allowed:
            step("System dependencies", lambda: system_install(allowed))
        remaining = missing_system()
        if remaining:
            failures.append("System dependencies incomplete")
            print("Missing system packages •", ", ".join(remaining))
        step("GPU and H.264", hardware)
        repair = (
            subprocess.run(
                [sys.executable, "-m", "pip", "check"],
                capture_output=True,
                check=False,
                timeout=90,
            ).returncode
            != 0
        )
        for title, pins in (
            ("AI runtimes", models.AI_PACKAGES),
            ("Manim runtime", MANIM),
        ):
            if repair or missing_python(pins):
                step(title, lambda p=pins: install_python(p))
    step("AI runtime imports", lambda: inference("Runtime", None))
    step(
        "Python dependencies",
        lambda: subprocess.run(
            [sys.executable, "-m", "pip", "check"], check=True, timeout=90
        ),
    )
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        for name in ORDER:
            if name != "Manim" and not step(
                name + " files",
                lambda n=name: models.fetch(
                    n, verify=mode != "install", stop=stop, progress=report_progress
                ),
            ):
                continue
            step(name + " test", lambda n=name: inference(n, folder))
    if failures:
        print("\nNeeds attention • " + " / ".join(failures))
        return 1
    print("\nAll six model groups and Manim passed.")
    return 0


def main():
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["scan", "install", "test"])
    parser.add_argument("stop", type=Path)
    parser.add_argument("approved", nargs="*")
    args = parser.parse_args()
    if args.mode == "scan":
        return run("scan", args.stop)
    with open(sys.prefix + "/.slidestudio-setup.lock", "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("Another SlideStudio setup is running.")
            return 1
        try:
            return run(args.mode, args.stop, args.approved)
        except InterruptedError:
            print("Stopped. Completed files are kept.")
            return 2


if __name__ == "__main__":
    raise SystemExit(main())
