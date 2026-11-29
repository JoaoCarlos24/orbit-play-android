"""Orbit Play: local PS5 pairing and playback."""
from pathlib import Path
import sys

_version_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
__version__ = (_version_root / "VERSION").read_text().strip()
