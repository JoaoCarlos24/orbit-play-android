#!/usr/bin/env python3
"""Collects every phrase the interface shows and checks the catalogues against them.

The English text is the key (see app/orbit_play/i18n.py). Phrases come from:

  app/web/index.html    elements marked data-i18n (their inner HTML, as one line) and the
                        aria-label, placeholder, title and alt of any element
  app/web/app.js        t('…') and N('…')
  app/orbit_play/*.py   tr('…') and N_('…')
  ps5/web/*.html        elements marked data-i18n
  ps5/payload/main.c    T("…") and N_("…")

    tools/i18n.py              writes i18n/en.json and reports on every other catalogue
    tools/i18n.py --check      changes nothing; fails if en.json is out of date or a catalogue
                               is wrong (an unknown phrase, other {names}, other markup)
    tools/i18n.py --missing de the phrases a catalogue still lacks, as JSON to translate
"""
import argparse
import ast
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent.parent
CATALOGUES = ROOT / 'i18n'
VOID = {'meta', 'link', 'img', 'input', 'br', 'hr'}
ATTRIBUTES = ('aria-label', 'placeholder', 'title', 'alt')
# Shown as they are in every language: the product's name, sample values and units.
LEAVE = {'Orbit Play', 'PS5_IP', '000000', '0000', 'ABCD-EFGH', 'https://link.example.com'}


def one_line(text):
    return ' '.join(text.split())


class Page(HTMLParser):
    """The phrases of one page: marked elements and the labelling attributes."""

    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.phrases, self.open, self.depth = [], None, 0

    def handle_starttag(self, tag, attrs):
        if self.open is not None:
            self.open.append(self.get_starttag_text())
            if tag not in VOID:
                self.depth += 1
            return
        names = dict(attrs)
        for name in ATTRIBUTES:
            if names.get(name):
                self.phrases.append(names[name])
        if 'data-i18n' in names and tag not in VOID:
            self.open, self.depth = [], 1

    def handle_endtag(self, tag):
        if self.open is None:
            return
        self.depth -= 1
        if self.depth:
            self.open.append(f'</{tag}>')
        else:
            self.phrases.append(one_line(''.join(self.open)))
            self.open = None

    def text(self, raw):
        if self.open is not None:
            self.open.append(raw)

    handle_data = text
    def handle_entityref(self, name): self.text(f'&{name};')
    def handle_charref(self, name): self.text(f'&#{name};')


def page_phrases(path):
    page = Page()
    page.feed(path.read_text(encoding='utf-8'))
    page.close()
    return page.phrases


def script_phrases(path, names):
    """First arguments of the named calls that are one quoted string."""
    found = []
    pattern = r"\b(?:%s)\(\s*(?:'((?:[^'\\\n]|\\.)*)'|\"((?:[^\"\\\n]|\\.)*)\")" % '|'.join(map(re.escape, names))
    for single, double in re.findall(pattern, path.read_text(encoding='utf-8')):
        found.append(re.sub(r'\\(.)', r'\1', single or double))
    return found


def python_phrases(path):
    found = []
    for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ('tr', 'N_') and node.args
                and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
            found.append(node.args[0].value)
    return found


def collect():
    phrases = []
    phrases += page_phrases(ROOT / 'app/web/index.html')
    phrases += script_phrases(ROOT / 'app/web/app.js', ('t', 'N'))
    # The Android player's layer (app/web/player.*) and the Android wording layer's own phrases.
    phrases += page_phrases(ROOT / 'app/web/player.html')
    phrases += script_phrases(ROOT / 'app/web/player.js', ('t',))
    phrases += sorted(json.loads((ROOT / 'i18n/android/manual/pt-BR.json').read_text(encoding='utf-8')))
    for path in sorted((ROOT / 'app/orbit_play').glob('*.py')):
        phrases += python_phrases(path)
    for path in sorted((ROOT / 'ps5/web').glob('*.html')):
        phrases += page_phrases(path)
    phrases += script_phrases(ROOT / 'ps5/payload/main.c', ('T', 'N_'))
    return sorted({phrase for phrase in phrases if re.search(r'[A-Za-z]{2}', phrase) and phrase not in LEAVE})


def names(phrase):
    return sorted(re.findall(r'\{(\w+)\}', phrase))


def markup(phrase):
    return sorted(re.findall(r'</?[a-z][^>]*>', phrase))


def faults(code, table, english):
    """What is wrong with one catalogue, as lines to print."""
    found = []
    if not isinstance(table, dict):
        return [f'{code}: not a table of phrases']
    for key, value in table.items():
        if key not in english:
            found.append(f'{code}: unknown phrase {key[:70]!r}')
        elif not isinstance(value, str) or not value.strip():
            found.append(f'{code}: empty translation of {key[:70]!r}')
        elif names(value) != names(key):
            found.append(f'{code}: other {{names}} in the translation of {key[:70]!r}')
        elif markup(value) != markup(key):
            found.append(f'{code}: other markup in the translation of {key[:70]!r}')
        elif re.search(r'<(?!/?(?:strong|code|kbd|br|em|b|i)>)', value):
            found.append(f'{code}: markup that the pages do not use in the translation of {key[:70]!r}')
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--missing', metavar='CODE')
    args = parser.parse_args()
    english = collect()
    wanted = json.dumps({phrase: phrase for phrase in english}, ensure_ascii=False, indent=1) + '\n'
    source = CATALOGUES / 'en.json'
    problems = []
    if args.missing:
        path = CATALOGUES / f'{args.missing}.json'
        have = json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}
        print(json.dumps({phrase: phrase for phrase in english if phrase not in have}, ensure_ascii=False, indent=1))
        return 0
    if args.check:
        if not source.is_file() or source.read_text(encoding='utf-8') != wanted:
            problems.append('i18n/en.json is out of date: run tools/i18n.py')
    else:
        CATALOGUES.mkdir(exist_ok=True)
        source.write_text(wanted, encoding='utf-8')
    for path in sorted(CATALOGUES.glob('*.json')):
        if path.name == 'en.json':
            continue
        try:
            table = json.loads(path.read_text(encoding='utf-8'))
        except ValueError:
            problems.append(f'{path.stem}: not JSON')
            continue
        problems += faults(path.stem, table, set(english))
        if not args.check and isinstance(table, dict):
            print(f'{path.stem}: {sum(phrase in table for phrase in english)} of {len(english)} phrases')
    for problem in problems:
        print(problem, file=sys.stderr)
    if not args.check:
        print(f'en: {len(english)} phrases')
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
