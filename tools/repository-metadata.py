"""Preview or apply the public repository's About metadata (../orbit-play) to GitHub."""
import argparse
import json
from pathlib import Path
import re
import shlex
import subprocess

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT.parent / 'orbit-play'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', required=True, help='Existing OWNER/REPOSITORY')
    parser.add_argument('--apply', action='store_true', help='Apply settings using gh; default is preview only')
    args = parser.parse_args()
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9][A-Za-z0-9_.-]*', args.repo):
        parser.error('Expected OWNER/REPOSITORY')
    metadata = json.loads((PUBLIC / '.github/repository.json').read_text())
    command = ['gh', 'repo', 'edit', args.repo, '--description', metadata['description']]
    for topic in metadata['topics']:
        command += ['--add-topic', topic]
    if metadata['homepage']:
        command += ['--homepage', metadata['homepage']]
    print(shlex.join(command), flush=True)
    if args.apply:
        subprocess.run(command, check=True)
        print('About metadata applied. Upload the social preview through GitHub Settings.')
    else:
        print('Preview only; no GitHub settings changed. Add --apply to execute.')


if __name__ == '__main__':
    main()
