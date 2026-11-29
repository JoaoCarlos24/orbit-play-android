"""Check documentation links, the public catalogue/feed and GitHub metadata offline.

This source repository and the public repository (default ../orbit-play) are
checked separately. The public checks are skipped, with a
notice, when that folder is absent, for example in an extracted source archive.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import sys
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def local_path(root, value):
    path = (root / value).resolve()
    require(path.is_relative_to(root) and path.exists(), f'Missing/unsafe local path: {value}')
    return path


def https_url(value):
    parsed = urlsplit(value)
    require(parsed.scheme == 'https' and parsed.hostname and not parsed.username and
            not parsed.password, f'Expected a public HTTPS URL: {value}')


# GitHub resolves these from the public README to the repository's own pages.
GITHUB_ROUTES = ('../../releases', '../../issues')


def check_links(root, names, label):
    checked = 0
    for name in sorted(set(names)):
        if not (name.endswith('.md') or name.endswith('llms.txt')):
            continue
        path = local_path(root, name)
        body = re.sub(r'```.*?```', '', path.read_text(), flags=re.S)
        targets = (re.findall(r'\[[^\]]*\]\(([^\s)]+)\)', body) + re.findall(r'<img[^>]+src="([^"]+)"', body)
                   + re.findall(r'<a[^>]+href="([^"]+)"', body))
        for target in targets:
            parsed = urlsplit(target)
            if parsed.scheme or parsed.netloc or not parsed.path:
                continue
            if label == 'public' and name == 'README.md' and parsed.path.startswith(GITHUB_ROUTES):
                continue
            destination = (path.parent / unquote(parsed.path)).resolve()
            require(destination.is_relative_to(root) and destination.exists(),
                    f'Broken local link in {label} {name}: {target}')
            checked += 1
    return checked


def check_catalogue_version(catalogue, version):
    def key(value):
        match = re.fullmatch(r'(\d+)\.(\d+)\.(\d+)(?:-(alpha|beta|rc)\.(\d+))?', value)
        require(match is not None, 'Invalid catalogue/source version')
        major, minor, patch, stage, number = match.groups()
        return (int(major), int(minor), int(patch),
                {'alpha': 0, 'beta': 1, 'rc': 2, None: 3}[stage], int(number or 0))

    published = catalogue['version']
    releases = catalogue['releases']
    if releases:
        require(published == releases[0]['version'], 'Catalogue must describe its newest published release')
        require(key(published) <= key(version), 'Catalogue version is newer than the source')
    else:
        require(published == version, 'Unpublished catalogue version differs from VERSION')
        key(published)


def check_public(public, version):
    catalogue = json.loads((public / 'catalogue.json').read_text())
    feed = json.loads((public / 'payloads.json').read_text())
    metadata = json.loads((public / '.github/repository.json').read_text())
    require(catalogue['schemaVersion'] == 1, 'Unknown catalogue schema')
    # A candidate build must not replace the feed for the still-current release.
    check_catalogue_version(catalogue, version)
    require(catalogue['name'] == feed['name'] == 'Orbit Play', 'Product name mismatch')
    require(list(feed)[:2] == ['name', 'payloads'], 'Payload feed must put name before payloads')
    require({c['id']: c['license'] for c in catalogue['components']} ==
            {'app': 'AGPL-3.0-only', 'ps5': 'GPL-3.0-or-later'}, 'Component licence mismatch')
    for component in catalogue['components']:
        local_path(public, component['documentation'])
    for path in catalogue['documentation'].values():
        local_path(public, path)
    require('{version}' in catalogue['sourceCode'], 'Catalogue must say where release source is')
    require(catalogue['payloadFeed'] == 'payloads.json', 'Unexpected payload feed path')
    if catalogue['repository'] is not None:
        https_url(catalogue['repository'])

    require(1 <= len(metadata['description']) <= 350, 'Invalid About description length')
    topics = metadata['topics']
    require(1 <= len(topics) <= 20 and len(set(topics)) == len(topics), 'Invalid/duplicate topics')
    require(all(re.fullmatch(r'[a-z0-9][a-z0-9-]{0,49}', topic) for topic in topics), 'Invalid topic')
    if metadata['homepage'] is not None:
        https_url(metadata['homepage'])
    preview = local_path(public, metadata['socialPreview']).read_bytes()
    require(preview[:8] == b'\x89PNG\r\n\x1a\n', 'Social preview must be PNG')
    require(struct.unpack('>II', preview[16:24]) == (1280, 640), 'Wrong social preview dimensions')
    require(len(preview) < 1_000_000, 'Social preview must be under 1 MB')

    releases = catalogue['releases']
    require(catalogue['publicReleaseAvailable'] is bool(releases), 'Release availability mismatch')
    require(bool(feed['payloads']) == bool(releases), 'Feed and catalogue availability differ')
    seen = set()
    for release in releases:
        require(re.fullmatch(r'\d+\.\d+\.\d+(?:-(?:alpha|beta|rc)\.\d+)?', release['version']),
                'Invalid release version')
        require(release['version'] not in seen, 'Duplicate release version')
        seen.add(release['version'])
        https_url(release['url'])
        require(catalogue['repository'] is not None, 'Published release needs repository URL')
        require(type(release['hardwareVerified']) is bool, 'Release needs explicit validation status')
        names = set()
        for artifact in release['artifacts']:
            name = artifact['file']
            require(Path(name).name == name and name not in names, 'Unsafe/duplicate artifact filename')
            names.add(name)
            require(type(artifact['bytes']) is int and artifact['bytes'] > 0, 'Invalid artifact size')
            require(re.fullmatch('[0-9a-f]{64}', artifact['sha256']), 'Invalid SHA-256')
            https_url(artifact['url'])
            require(unquote(urlsplit(artifact['url']).path.rsplit('/', 1)[-1]) == name,
                    'Download URL does not match artifact filename')
            local = ROOT / 'dist' / release['version'] / name
            if local.is_file():
                require(local.stat().st_size == artifact['bytes'] and
                        hashlib.sha256(local.read_bytes()).hexdigest() == artifact['sha256'],
                        'Published artifact metadata differs from local release')
        # artifactPatterns lists each platform's download; artifactPattern stays for older readers.
        expected = {pattern.format(version=release['version']) for c in catalogue['components']
                    for pattern in (c['artifactPattern'], *c.get('artifactPatterns', {}).values())}
        expected.add(f"orbit-play-{release['version']}-source.tar.gz")
        require(expected <= names, 'Release must include every listed app download, the PS5 helper and the source')
    if releases:
        require(len(feed['payloads']) == 1, 'Feed must advertise one current helper')
        release = releases[0]
        payload = feed['payloads'][0]
        helper_name = f"orbit-play-{release['version']}-ps5.elf"
        helper = next(a for a in release['artifacts'] if a['file'] == helper_name)
        require(payload['version'] == 'v' + release['version'] and payload['filename'] == helper_name and
                payload['url'] == helper['url'] and payload['checksum'] == helper['sha256'],
                'Payload feed must match the newest advertised release ELF')
        require(payload['name'] and payload['description'] and payload['category'] == 'Utilities',
                'Missing payload display metadata')
    names = [str(path.relative_to(public)) for path in public.rglob('*')
             if path.is_file() and '.git' not in path.relative_to(public).parts]
    return check_links(public, names, 'public')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--public', type=Path, help='Public repository folder (default: ../orbit-play)')
    args = parser.parse_args()
    version = (ROOT / 'VERSION').read_text().strip()
    # Use Git's file list to avoid environments, caches and private build outputs.
    archive_manifest = ROOT / 'SOURCE-SHA256SUMS'
    if archive_manifest.exists():
        names = [line.split('  ', 1)[1] for line in archive_manifest.read_text().splitlines()]
    else:
        names = subprocess.check_output(
            ['git', 'ls-files', '--cached', '--others', '--exclude-standard', '-z'], cwd=ROOT
        ).decode().split('\0')
        # Tracked files deleted from the working tree are no longer documentation.
        deleted = set(subprocess.check_output(['git', 'ls-files', '--deleted', '-z'], cwd=ROOT).decode().split('\0'))
        names = [name for name in names if name not in deleted]
    # Vendored third-party source keeps its upstream documentation as is.
    checked = check_links(ROOT, [name for name in names if name and not name.startswith('link/vendor/')], 'source')
    public = (args.public or ROOT.parent / 'orbit-play').resolve()
    if public.is_dir():
        checked += check_public(public, version)
        print(f'Discovery checks passed: {checked} local links, public catalogue, feed and GitHub metadata.')
    elif args.public:
        raise ValueError(f'Public repository folder not found: {args.public}')
    else:
        print(f'Source links passed ({checked}). Public repository folder not found; skipped its checks.')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError, struct.error) as error:
        print(f'Discovery check failed: {error}', file=sys.stderr)
        sys.exit(1)
