"""Generate the PS5 version header from the shared product version."""
import argparse
import json
from pathlib import Path
import re

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('version', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
version = args.version.read_text().strip()
if not re.fullmatch(r'\d+\.\d+\.\d+(?:-(?:alpha|beta|rc)\.\d+)?', version):
    parser.error('VERSION must be a semantic version with an optional alpha/beta/rc number')
args.output.parent.mkdir(parents=True, exist_ok=True)
args.output.write_text('/* Generated from the root VERSION; do not edit. */\n#define SF_VERSION ' + json.dumps(version) + '\n')
