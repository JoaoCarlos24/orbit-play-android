"""Fingerprint the source that goes into a computer-app build.

app/tools/package.py records it in each build record, and tools/release.py
refuses an installer built from a different fingerprint, so every platform
package matches the released source. It hashes the path and contents of each
file under app/ (without ignored build output or the lock records each build
writes for itself), the language catalogues in i18n/, VERSION and the helper and
Orbit Link notices bundled into the app. The PS5 helper and the Orbit Link node are checked by their own
checksums. The tree is walked rather than listed by Git because the Windows
build machine receives a plain copy.
"""
import hashlib
import os
from pathlib import Path
import sys

# Mirrors the .gitignore files.
SKIP_DIRS = {'.venv', '.cache', 'build', 'dist', '.state', '__pycache__'}
EXTRA = ('VERSION', 'ps5/LICENSE', 'ps5/THIRD_PARTY_NOTICES.md', 'link/LICENSE', 'link/THIRD_PARTY_NOTICES.md')


def skipped(relative):
    name = relative.rsplit('/', 1)[-1]
    if name == '.DS_Store' or name.endswith('.pyc'):
        return True
    # Instructions for coding agents are left out of the source archive, so out of
    # the copy the Windows build machine receives.
    if name in ('AGENTS.md', 'CLAUDE.md'):
        return True
    if relative.startswith('app/resources/') and name.endswith('.elf'):
        return True
    # Written by each build: its native-library inventory and Python package lock.
    return relative.startswith('app/locks/') and (name.startswith('native-') or name.endswith('-py314.txt'))


def files(root):
    root = Path(root)
    found = list(EXTRA)
    # The app bundles every catalogue (app/packaging/orbit-play.spec).
    found += sorted(f'i18n/{path.name}' for path in (root / 'i18n').glob('*.json'))
    for directory, dirs, names in os.walk(root / 'app'):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in names:
            relative = (Path(directory) / name).relative_to(root).as_posix()
            if not skipped(relative):
                found.append(relative)
    return sorted(found)


def fingerprint(root):
    digest = hashlib.sha256()
    for relative in files(root):
        content = hashlib.sha256((Path(root) / relative).read_bytes()).digest()
        digest.update(relative.encode() + b'\0' + content)
    return digest.hexdigest()


if __name__ == '__main__':
    print(fingerprint(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent))
