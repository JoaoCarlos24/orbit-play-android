"""Create a reproducible combined source archive, excluding private/build files."""
import argparse
import gzip
import hashlib
import io
from pathlib import Path
import subprocess
import tarfile

EXCLUDED = {'.cache', '.venv', '.git', 'build', 'dist', '.state', '__pycache__'}
# Tracked but internal: test history and investigation notes, not needed to build.
INTERNAL = {'notes'}
# Instructions for coding agents working on this repository; not part of the product.
AGENT_FILES = {'AGENTS.md', 'CLAUDE.md'}


def source_files(root):
    if (root / '.git').exists():
        data = subprocess.check_output(['git', 'ls-files', '--cached', '--others', '--exclude-standard', '-z'], cwd=root)
        # Tracked files deleted from the working tree are not part of this source.
        deleted = set(subprocess.check_output(['git', 'ls-files', '--deleted', '-z'], cwd=root).split(b'\0'))
        names = [name.decode() for name in data.split(b'\0') if name and name not in deleted]
    else:
        # A released source archive must also support rebuilding without Git.
        names = [line.split('  ', 1)[1] for line in (root / 'SOURCE-SHA256SUMS').read_text().splitlines()]
    for name in sorted(set(names)):
        relative = Path(name)
        if relative.parts and relative.parts[0] in INTERNAL or relative.name in AGENT_FILES:
            continue
        path = root / relative
        if relative.is_absolute() or '..' in relative.parts or any(part in EXCLUDED for part in relative.parts):
            raise ValueError('Private/build paths must not appear in source discovery')
        if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root):
            raise ValueError('Source archives accept regular files inside the repository only')
        yield relative


def create_archive(root, output, prefix):
    root, output = Path(root).resolve(), Path(output)
    if not prefix or '/' in prefix or prefix in ('.', '..'):
        raise ValueError('Invalid source archive prefix')
    names = list(source_files(root))
    manifest = []
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('wb') as out, gzip.GzipFile(filename='', mode='wb', fileobj=out, mtime=0) as compressed, tarfile.open(fileobj=compressed, mode='w') as archive:
        for relative in names:
            path = root / relative
            data = path.read_bytes()
            entry = tarfile.TarInfo(prefix + '/' + relative.as_posix())
            entry.size = len(data)
            entry.mode = 0o755 if path.stat().st_mode & 0o111 else 0o644
            archive.addfile(entry, io.BytesIO(data))
            manifest.append(hashlib.sha256(data).hexdigest() + '  ' + relative.as_posix())
        data = ('\n'.join(manifest) + '\n').encode()
        entry = tarfile.TarInfo(prefix + '/SOURCE-SHA256SUMS')
        entry.size, entry.mode = len(data), 0o644
        archive.addfile(entry, io.BytesIO(data))
    return len(manifest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('repository', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--prefix', default='orbit-play')
    args = parser.parse_args()
    count = create_archive(args.repository, args.output, args.prefix)
    print(f'{args.output.name}: {count} source files')


if __name__ == '__main__':
    main()
