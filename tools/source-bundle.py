"""Collect the exact sources of the copyleft components shipped in a release.

Reads app/locks/native-<platform>.json (written on each build platform by
app/tools/native-inventory.py) for the release's platforms. Every component
whose licence we rely on is GPL, LGPL or AGPL gets its exact source, downloaded
and checked against the recorded checksum: the engine with its submodules and
patch, the pinned FFmpeg, Homebrew, Ubuntu and vcpkg packages (with vcpkg's
port recipe and patches), libplacebo, and the GPL Python packages from PyPI.

Qt is LGPL-3.0 and about 1 GB of source. By default the bundle records the exact
Qt source download and includes a written offer; --include-qt adds the archive.
Downloads are cached in .cache/source-cache. Needs network access.
"""
import argparse
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / '.cache' / 'source-cache'
# Abbreviations, the spelled-out GNU licence names, and Debian's occasional 'LPGL' typo.
GPL = re.compile(r'\b(A|L)?GPL|\bLPGL|GNU (Affero |Lesser |Library )?General Public', re.I)
# Python packages whose wheels carry GPL/LGPL code we rely on. PyInstaller's
# bootloader exception and certifi's unmodified MPL data need no extra source.
PYTHON_COPYLEFT = {'pyqt6', 'pyqt6-webengine'}
QT_WHEELS = {'pyqt6-qt6', 'pyqt6-webengine-qt6'}


def copyleft(licence):
    """True when the licence terms we rely on are GPL-family.

    A plain choice ("BSD-3-Clause OR GPL-2") lets us use the permissive option.
    Anything with AND, or where every alternative is GPL-family, needs source."""
    if not GPL.search(licence):
        return False
    if re.search(r'\band\b|,', licence, re.I) or '(' in licence:
        return True
    alternatives = re.split(r'\s+or\s+', licence, flags=re.I)
    return all(GPL.search(choice) for choice in alternatives)


def fetch(url, name, checksums=None):
    """Download once into the cache and verify any recorded checksum."""
    CACHE.mkdir(parents=True, exist_ok=True)
    target = CACHE / name
    for attempt in range(4):
        if target.exists():
            break
        partial = target.with_name(target.name + '.part')
        request = urllib.request.Request(url, headers={'User-Agent': 'orbit-play-source-bundle'})
        try:
            with urllib.request.urlopen(request, timeout=60) as response, partial.open('wb') as out:
                shutil.copyfileobj(response, out)
            partial.rename(target)
        except OSError as error:
            partial.unlink(missing_ok=True)
            if attempt == 3:
                raise SystemExit(f'Could not download {url}: {error}')
            print(f'  retrying {name}: {error}', flush=True)
    data = target.read_bytes()
    for algorithm, expected in (checksums or {}).items():
        if algorithm in ('sha256', 'sha512') and hashlib.new(algorithm, data).hexdigest() != expected.lower():
            target.unlink()
            raise SystemExit(f'{name} from {url} does not match its recorded {algorithm}')
    return target


def git_snapshot(repository, ref, name):
    """A deterministic tar.gz of a git checkout at ref, including submodules."""
    target = CACHE / name
    if target.exists():
        return target
    with tempfile.TemporaryDirectory() as temporary:
        checkout = Path(temporary) / 'source'
        subprocess.run(['git', 'clone', '--quiet', '--recurse-submodules', '--shallow-submodules',
                        '--depth', '1', '--branch', ref, repository, str(checkout)], check=True)
        files = sorted(p for p in checkout.rglob('*') if p.is_file() and '.git' not in p.relative_to(checkout).parts)
        CACHE.mkdir(parents=True, exist_ok=True)
        with target.open('wb') as raw, gzip.GzipFile(fileobj=raw, mode='wb', mtime=0) as packed, \
                tarfile.open(fileobj=packed, mode='w') as archive:
            for path in files:
                info = tarfile.TarInfo(f'{name.removesuffix(".tar.gz")}/{path.relative_to(checkout).as_posix()}')
                info.size, info.mode = path.stat().st_size, 0o755 if os.access(path, os.X_OK) else 0o644
                archive.addfile(info, path.open('rb'))
    return target


def github_archive(repository, ref):
    owner_repo = re.sub(r'(\.git)?/?$', '', repository.split('github.com/', 1)[1])
    name = f'{owner_repo.replace("/", "-")}-{ref}.tar.gz'
    return fetch(f'https://github.com/{owner_repo}/archive/{ref}.tar.gz', name)


def vcpkg_port(port, tag):
    """The vcpkg recipe (portfile and patches) used to build a port."""
    target = CACHE / f'vcpkg-{tag}-port-{port}.tar.gz'
    if target.exists():
        return target
    archive = fetch(f'https://github.com/microsoft/vcpkg/archive/refs/tags/{tag}.tar.gz', f'vcpkg-{tag}.tar.gz')
    with tarfile.open(archive) as source, target.open('wb') as raw, \
            gzip.GzipFile(fileobj=raw, mode='wb', mtime=0) as packed, tarfile.open(fileobj=packed, mode='w') as out:
        for member in source:
            parts = member.name.split('/')
            if len(parts) > 3 and parts[1:3] == ['ports', port] and member.isfile():
                member.name, member.mtime = f'vcpkg-port-{port}/' + '/'.join(parts[3:]), 0
                out.addfile(member, source.extractfile(member))
    return target


def pypi_sdist(name, version):
    with urllib.request.urlopen(f'https://pypi.org/pypi/{name}/{version}/json', timeout=60) as response:
        release = json.load(response)
    sdist = next(u for u in release['urls'] if u['packagetype'] == 'sdist')
    return fetch(sdist['url'], sdist['filename'], {'sha256': sdist['digests']['sha256']}), sdist['url']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('version')
    parser.add_argument('output', type=Path, help='Output .tar file')
    parser.add_argument('--inventory', action='append', type=Path,
                        help='native-<platform>.json of each platform in the release (default: app/locks)')
    parser.add_argument('--include-qt', action='store_true', help='Also include the Qt source archive (about 1 GB)')
    parser.add_argument('--list', action='store_true', help='Only list the components that need source')
    args = parser.parse_args()
    paths = args.inventory or sorted((ROOT / 'app/locks').glob('native-*.json'))
    inventories = {}
    for path in paths:
        inventory = json.loads(path.read_text())
        inventories[inventory['platform']] = inventory
    tags = sorted(inventories)
    components = {}

    def add(entry, tag):
        key = (entry['name'], entry['version'], entry.get('origin'))
        components.setdefault(key, dict(entry, platforms=[]))['platforms'].append(tag)

    for tag, inventory in inventories.items():
        add(inventory['engine'], tag)
        for entry in inventory['native']:
            if copyleft(entry['licence']):
                add(entry, tag)
        for package in inventory['python']:
            lowered = package['name'].lower()
            if lowered in PYTHON_COPYLEFT or lowered in QT_WHEELS:
                add({**package, 'origin': 'pypi' if lowered in PYTHON_COPYLEFT else 'qt', 'source': []}, tag)

    if args.list:
        for (name, version, origin), entry in sorted(components.items(), key=lambda item: item[0][0].lower()):
            print(f'{name} {version} [{origin}] {entry.get("licence", "")} ({", ".join(sorted(set(entry["platforms"])))})')
        return
    root = f'orbit-play-{args.version}-third-party-source'
    manifest, offers = [], []
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(args.output, 'w') as bundle:
        def add_file(path, folder, url=None):
            data = path.read_bytes()
            info = tarfile.TarInfo(f'{root}/{folder}/{path.name}')
            info.size, info.mode = len(data), 0o644
            bundle.addfile(info, io.BytesIO(data))
            return {'file': f'{folder}/{path.name}', 'sha256': hashlib.sha256(data).hexdigest(),
                    **({'from': url} if url else {})}

        for (name, version, origin), entry in sorted(components.items(), key=lambda item: item[0][0].lower()):
            folder = re.sub(r'[^A-Za-z0-9._+-]', '_', f'{name}-{version}')
            print(f'{name} {version}', flush=True)
            files = []
            if origin == 'qt':
                qt = version.rsplit('.', 1)[0]
                url = f'https://download.qt.io/official_releases/qt/{qt}/{version}/single/qt-everywhere-src-{version}.tar.xz'
                if args.include_qt:
                    files.append(add_file(fetch(url, f'qt-everywhere-src-{version}.tar.xz'), folder, url))
                elif not any(url in offer for offer in offers):
                    offers.append(f'Qt {version}, LGPL-3.0 (the PyQt6 Qt wheels): {url}')
            elif origin == 'pypi':
                path, url = pypi_sdist(name, version)
                files.append(add_file(path, folder, url))
            for source in entry.get('source', []):
                if 'url' in source:
                    checksums = {k: v for k, v in source.items() if k in ('sha256', 'sha512')}
                    filename = source['url'].split('?')[0].rsplit('/', 1)[1]
                    if 'github.com' in source['url'] and '/archive/' in source['url']:
                        filename = f'{name}-{filename}'
                    files.append(add_file(fetch(source['url'], filename, checksums), folder, source['url']))
                elif 'commit' in source and 'github.com' in source['repository']:
                    files.append(add_file(github_archive(source['repository'], source['commit']), folder,
                                          f'{source["repository"]}@{source["commit"]}'))
                elif 'commit' in source:
                    raise SystemExit(f'Add support for non-GitHub repository {source["repository"]}')
                elif 'tag' in source:
                    snapshot = git_snapshot(source['repository'], source['tag'], f'{name}-{source["tag"]}.tar.gz')
                    files.append(add_file(snapshot, folder, f'{source["repository"]}@{source["tag"]} (with submodules)'))
                elif 'vcpkg_port' in source:
                    files.append(add_file(vcpkg_port(source['vcpkg_port'], source['vcpkg']), folder,
                                          f'microsoft/vcpkg@{source["vcpkg"]} ports/{source["vcpkg_port"]}'))
                elif 'patch' in source:
                    files.append(add_file(ROOT / source['patch'], folder))
            manifest.append({'name': name, 'version': version, 'licence': entry.get('licence', ''),
                             'origin': origin, 'platforms': sorted(set(entry['platforms'])), 'files': files})

        readme = [f'Orbit Play {args.version}: third-party source code', '',
                  'This archive contains the complete source code of the GPL, LGPL and AGPL',
                  'components shipped in the Orbit Play release for these platforms:',
                  '  ' + ', '.join(tags), '',
                  'Orbit Play\'s own source is in orbit-play-<version>-source.tar.gz.',
                  'SOURCES.json lists each component, its licence, the platforms that ship',
                  'it, and every file here with its SHA-256 and where it came from.', '',
                  'The engine (chiaki-py) is AGPL-3.0: its upstream sources and submodules',
                  'are included together with the patch Orbit Play applies.']
        if offers:
            readme += ['', 'QT SOURCE', '',
                       'The Qt libraries are LGPL-3.0 and shipped unmodified. Their complete',
                       'source is the official Qt release archive below, not repeated here',
                       'because of its size. If it ever becomes unavailable there, request a',
                       'copy through the issue tracker of the Orbit Play repository; it will be',
                       'provided at no charge for as long as this release is distributed.', '', *offers]
        for name, data in (('README.txt', '\n'.join(readme) + '\n'),
                           ('SOURCES.json', json.dumps({'version': args.version, 'platforms': tags,
                                                        'components': manifest, 'offers': offers}, indent=2) + '\n')):
            payload = data.encode()
            info = tarfile.TarInfo(f'{root}/{name}')
            info.size, info.mode = len(payload), 0o644
            bundle.addfile(info, io.BytesIO(payload))
    size = args.output.stat().st_size / 1e6
    print(f'{args.output.name}: {len(manifest)} components, {size:.0f} MB'
          + ('' if not offers else '; Qt source by link (see README.txt)'))


if __name__ == '__main__':
    main()
