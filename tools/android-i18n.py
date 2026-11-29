#!/usr/bin/env python3
"""Build the Android wording layer: i18n/android/<code>.json.

The desktop catalogues (i18n/<code>.json) stay as they are. On Android the app
looks a phrase up in the Android layer first, then in the language's own
catalogue. The layer holds two kinds of entries:

* automatic: every phrase that says "computer" says "device" instead, for the
  languages where that swap keeps the grammar (the noun keeps its gender);
* manual: i18n/android/manual/<code>.json, for phrases about the keyboard,
  the mouse, windows and macOS that read differently on a phone, and for the
  phrases only the Android app has (the on-screen controller, motion aiming).

Run it after changing a catalogue or a manual file; --check fails when a
generated file is out of date (used by the tests).
"""
import argparse
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent.parent
I18N = ROOT / 'i18n'
OUT = I18N / 'android'

# (pattern, replacement) in order; only languages listed here get the automatic swap.
SWAPS = {
    'en': [(r'\bcomputers\b', 'devices'), (r'\bComputers\b', 'Devices'),
           (r'\bcomputer\b', 'device'), (r'\bComputer\b', 'Device')],
    'pt-BR': [(r'\bcomputadores\b', 'aparelhos'), (r'\bComputadores\b', 'Aparelhos'),
              (r'\bcomputador\b', 'aparelho'), (r'\bComputador\b', 'Aparelho')],
    'pt-PT': [(r'\bcomputadores\b', 'dispositivos'), (r'\bComputadores\b', 'Dispositivos'),
              (r'\bcomputador\b', 'dispositivo'), (r'\bComputador\b', 'Dispositivo')],
}


def swap(code, text):
    for pattern, replacement in SWAPS.get(code, []):
        text = re.sub(pattern, replacement, text)
    return text


def build(code):
    english = json.loads((I18N / 'en.json').read_text(encoding='utf-8'))
    own = english if code == 'en' else json.loads((I18N / f'{code}.json').read_text(encoding='utf-8'))
    layer = {}
    for key in english:
        phrase = own.get(key, key)
        changed = swap(code, phrase)
        if changed != phrase:
            layer[key] = changed
    manual = OUT / 'manual' / f'{code}.json'
    if manual.is_file():
        layer.update(json.loads(manual.read_text(encoding='utf-8')))
    return dict(sorted(layer.items()))


def codes():
    found = set(SWAPS) | {path.stem for path in (OUT / 'manual').glob('*.json')}
    return sorted(found)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    stale = []
    for code in codes():
        text = json.dumps(build(code), ensure_ascii=False, indent=1) + '\n'
        path = OUT / f'{code}.json'
        if args.check:
            if not path.is_file() or path.read_text(encoding='utf-8') != text:
                stale.append(path.name)
        else:
            path.write_text(text, encoding='utf-8')
            print(f'{path.relative_to(ROOT)}: {text.count(chr(10)) - 2} phrases')
    if stale:
        sys.exit('Out of date, run tools/android-i18n.py: ' + ', '.join(stale))


if __name__ == '__main__':
    main()
