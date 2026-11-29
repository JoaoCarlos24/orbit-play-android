#!/usr/bin/env python3
"""Assemble the clickable Android preview in build/android-preview/.

It is the app's real interface (app/web) with a stand-in for the local service
(android/preview/mock-api.js), the real catalogues with the Android layer, and the
real control names, so the preview shows what the app shows without a PS5.

    tools/android-preview.py [--out DIR]
"""
import argparse
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'app'))

from orbit_play import controls, i18n  # noqa: E402

INJECT = '<script src="catalogues.js"></script><script src="mock-api.js"></script>\n  <script src="platform.js"></script>'


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--out', default=str(ROOT / 'build/android-preview'))
    out = Path(parser.parse_args().out)
    app = out / 'app'
    if app.exists():
        shutil.rmtree(app)
    shutil.copytree(ROOT / 'app/web', app)
    shutil.copy2(ROOT / 'android/preview/mock-api.js', app / 'mock-api.js')
    for page in ('index.html', 'player.html'):
        path = app / page
        text = path.read_text(encoding='utf-8')
        assert '<script src="platform.js"></script>' in text, page
        path.write_text(text.replace('<script src="platform.js"></script>', INJECT, 1), encoding='utf-8')
    catalogues = {code: i18n.catalogue(code, android=True) for code in i18n.CODES}
    names = {'actions': [list(entry) for entry in controls.ACTIONS], 'defaults': controls.default_keymap(),
             'keys': sorted(controls.KEY_NAMES), 'labels': dict(controls.LABELS), 'max_keys': controls.MAX_KEYS,
             'pad_buttons': [list(entry) for entry in controls.PAD_BUTTONS],
             'pad_actions': [[action, (dict(controls.ACTIONS) | {'': controls.NOTHING})[action]] for action in controls.PAD_ACTIONS]}
    (app / 'catalogues.js').write_text(
        'window.ORBIT_PREVIEW_CATALOGUES=' + json.dumps(catalogues, ensure_ascii=False, separators=(',', ':')) + ';\n'
        + 'window.ORBIT_PREVIEW_LANGUAGES=' + json.dumps([list(e) for e in i18n.LANGUAGES], ensure_ascii=False) + ';\n'
        + 'window.ORBIT_PREVIEW_CONTROLS=' + json.dumps(names, ensure_ascii=False) + ';\n', encoding='utf-8')
    source = ROOT / 'android/preview/index.html'
    if source.is_file():
        shutil.copy2(source, out / 'index.html')
    print(out)


if __name__ == '__main__':
    main()
