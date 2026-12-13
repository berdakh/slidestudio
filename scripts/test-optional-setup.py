"""Test optional installers in the disposable packaged environment on the CI runner."""

import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from slidestudio import models, setup_engine

if Path(sys.prefix).name != "app-2.1.0":
    raise SystemExit("Expected the packaged SlideStudio environment.")
if missing := setup_engine.missing_system():
    raise SystemExit(f"Missing system packages {missing}")
with TemporaryDirectory() as tmp:
    for pins, name in ((models.AI_PACKAGES, "Runtime"), (setup_engine.MANIM, "Manim")):
        setup_engine.install_python(pins)
        setup_engine.inference(name, Path(tmp))
    subprocess.run([sys.executable, "-m", "pip", "check"], check=True)
