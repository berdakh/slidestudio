import sys
import traceback
from pathlib import Path

from slidestudio.__main__ import main


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--package-check":
        report = Path(sys.argv[2])
        report.write_text("Starting the installed application.\n", encoding="utf-8")
        try:
            main()
        except Exception:
            report.write_text(traceback.format_exc(), encoding="utf-8")
            raise SystemExit(1)
    else:
        main()
