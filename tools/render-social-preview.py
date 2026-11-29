"""Render the editable repository share card with the Mac app's existing Qt."""
from pathlib import Path
import sys

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFontDatabase, QGuiApplication, QImage, QPainter
from PyQt6.QtSvg import QSvgRenderer

ROOT = Path(__file__).resolve().parents[1]
# The rendered card belongs to the public repository next to this one.
PUBLIC = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT.parent / 'orbit-play'
app = QGuiApplication([])
QFontDatabase.addApplicationFont(str(ROOT / 'app/web/fonts/PixelifySans.ttf'))
renderer = QSvgRenderer(str(ROOT / 'assets/social-preview.svg'))
if not renderer.isValid():
    raise SystemExit('Invalid social preview SVG')
canvas = QImage(1280, 640, QImage.Format.Format_ARGB32)
canvas.fill(Qt.GlobalColor.transparent)
painter = QPainter(canvas)
renderer.render(painter)
painter.end()
target = PUBLIC / 'assets/social-preview.png'
if not canvas.save(str(target), 'PNG'):
    raise SystemExit('Could not save social preview')
print(f'Rendered {target} (1280 × 640)')
