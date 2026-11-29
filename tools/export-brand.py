"""Copy approved brand masters and render the shared native app icon.

Run with the Mac development environment: app/.venv/bin/python tools/export-brand.py.
The transparent logo and wordmark remain unmodified; Qt only scales the icon.
"""
from pathlib import Path
import shutil
from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QImage, QPainter, QPainterPath

ROOT = Path(__file__).resolve().parents[1]


def main():
    source = ROOT / 'assets/brand'
    web = ROOT / 'app/web/brand'
    web.mkdir(parents=True, exist_ok=True)
    for name in ('orbit-mark.png', 'orbit-play-wordmark.png', 'bitpress-background.png'):
        shutil.copy2(source / name, web / name)
    fonts = ROOT / 'app/web/fonts'
    fonts.mkdir(parents=True, exist_ok=True)
    for name in ('PixelifySans.ttf', 'OFL.txt'):
        shutil.copy2(ROOT / 'assets/fonts' / name, fonts / name)
    logo = QImage(str(source / 'orbit-mark.png'))
    if logo.isNull() or not logo.hasAlphaChannel():
        raise RuntimeError('The Orbit mark must be a transparent PNG')
    canvas = QImage(1024, 1024, QImage.Format.Format_ARGB32)
    canvas.fill(Qt.GlobalColor.transparent)
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    tile = QPainterPath()
    tile.addRoundedRect(QRectF(64, 64, 896, 896), 194, 194)
    painter.fillPath(tile, QColor('#352334'))
    painter.drawImage(QRectF(96, 96, 832, 832), logo)
    painter.end()
    for target in (source / 'orbit-play-icon.png', web / 'icon.png'):
        if not canvas.save(str(target), 'PNG'):
            raise RuntimeError('Cannot save native icon')
    print('Exported shared brand assets and Mac icon.')


if __name__ == '__main__':
    main()
