"""Orbit Play: local PS5 pairing and playback."""
import os
from pathlib import Path
import sys

# The Android app extracts VERSION beside web/ and i18n/, in the folder it names ORBIT_PLAY_ROOT.
_android_root = os.environ.get("ORBIT_PLAY_ROOT")
_version_root = Path(_android_root) if _android_root and (Path(_android_root) / "VERSION").is_file() else \
    Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
__version__ = (_version_root / "VERSION").read_text().strip()
