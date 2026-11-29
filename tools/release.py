"""Build and verify both Orbit Play components, then assemble one local release."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import plistlib
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parent.parent


def product_version(root=ROOT):
    version = (root / 'VERSION').read_text().strip()
    if not re.fullmatch(r'\d+\.\d+\.\d+(?:-(?:alpha|beta|rc)\.\d+)?', version):
        raise ValueError('Invalid product VERSION')
    return version


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate_pair(app, helper, version):
    # Since 0.6.0 the bundled files live in the player app inside the Mac bundle.
    player = app / 'Contents/Helpers/Orbit Play Player.app'
    resources = (player if player.is_dir() else app) / 'Contents/Resources'
    manifest = json.loads((resources / 'resources/helper.json').read_text())
    if (resources / 'VERSION').read_text().strip() != version or manifest.get('version') != version:
        raise ValueError('App and helper manifest versions do not match the release')
    if manifest['sha256'] != digest(helper) or digest(resources / 'resources/orbit-play.elf') != digest(helper):
        raise ValueError('Bundled and standalone helpers differ')
    info = plistlib.loads((app / 'Contents/Info.plist').read_bytes())
    if info['CFBundleShortVersionString'] != version.split('-')[0]:
        raise ValueError('Mac bundle version does not match the release')


def write_metadata(directory, version, artifacts, hardware_verified=False):
    manifest = {
        'product': 'Orbit Play', 'version': version, 'protocol': 3,
        'hardware_verified': hardware_verified, 'mac_signing': 'ad-hoc', 'notarized': False,
        'first_launch': 'Privacy & Security → Open Anyway if macOS blocks the app; '
                        'More info → Run anyway if Windows SmartScreen warns',
        'test_target': {'app': 'Apple Silicon Mac (macOS 26+), Windows x64, Linux x64/arm64', 'ps5': '13.60',
                        'jailbreak': 'Relapse', 'loader': 'Payload Manager v0.5.2 and v0.6.3'},
        'artifacts': [{'file': path.name, 'bytes': path.stat().st_size, 'sha256': digest(path)} for path in artifacts],
    }
    metadata = directory / 'release.json'
    metadata.write_text(json.dumps(manifest, indent=2) + '\n')
    (directory / 'SHA256SUMS').write_text(''.join(f'{digest(path)}  {path.name}\n' for path in [*artifacts, metadata]))


def publish_local(stage, target, backups):
    previous = None
    if target.exists():
        backups.mkdir(parents=True, exist_ok=True)
        previous = backups / (target.name + '-' + str(time.time_ns()))
        target.rename(previous)
    try:
        stage.rename(target)
    except OSError:
        if previous is not None:
            previous.rename(target)
        raise


PLATFORMS = ('macos-arm64', 'macos-x64', 'windows-x64', 'linux-x64', 'linux-arm64')


def platform_builds(dist, version, helper, source):
    """Installers in dist/<platform>/, each with its package.py build record.

    Each must have been built from this release's app source (its fingerprint,
    tools/source-fingerprint.py), PS5 helper and Orbit Link node.

    Builds made in Docker or on this Mac land there directly; copy a Windows VM's
    dist/windows-x64 folder here."""
    found = {}
    for name in PLATFORMS:
        for record_path in sorted((Path(dist) / name).glob(f'OrbitPlay-{version}-*.build.json')):
            record = json.loads(record_path.read_text())
            installer = record_path.parent / record['file']
            if (record.get('version') != version or record.get('platform') != name
                    or installer.name != record_path.name.removesuffix('.build.json') or not installer.is_file()):
                raise ValueError(f'Invalid platform build record: {name}/{record_path.name}')
            if digest(installer) != record['sha256']:
                raise ValueError(f'{installer.name} differs from its build record')
            if record['helper_sha256'] != digest(helper):
                raise ValueError(f'{installer.name} bundles a different PS5 helper; rebuild it from this release')
            node = Path(dist).parent / 'link/dist/node' / name / ('orbit-link-node.exe' if name.startswith('windows') else 'orbit-link-node')
            if not node.is_file() or record.get('node_sha256') != digest(node):
                raise ValueError(f'{installer.name} bundles a different Orbit Link node; run link/tools/build-nodes.sh '
                                 'once and package every platform with its result')
            if record.get('source_sha256') != source:
                raise ValueError(f'{installer.name} was built from different app source; rebuild it from this release')
            # The native-library inventory from that build lists what it ships.
            inventory = record_path.parent / f'native-{name}.json'
            if not inventory.is_file() or digest(inventory) != record.get('inventory_sha256'):
                raise ValueError(f'{installer.name} needs the matching native-{name}.json from its build')
            # Windows has two: the zip, which the app's self-update downloads, and the setup program.
            build = found.setdefault(name, {'installer': installer, 'inventory': inventory, 'also': []})
            if build['installer'] != installer:
                if installer.name.endswith('-setup.exe'):
                    build['also'].append(installer)
                else:
                    build['also'].append(build['installer'])
                    build['installer'] = installer
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sdk-image', default='orbit-play-sdk:0.5')
    parser.add_argument('--require', default='', help='Comma-separated platforms that must be included')
    parser.add_argument('--hardware-verified', action='store_true',
                        help='Mark the release hardware-verified; only after every beta gate passed for these builds')
    args = parser.parse_args()
    version = product_version()
    mac = ROOT / 'app'
    python = mac / '.venv/bin/python'
    if not python.is_file():
        parser.error('Run make setup first')
    required = {name for name in args.require.split(',') if name}
    if required - set(PLATFORMS):
        parser.error('Unknown platform in --require')

    def run(command, cwd=ROOT):
        subprocess.run([str(part) for part in command], cwd=cwd, check=True)

    run(['make', 'test', f'PYTHON={sys.executable}'])
    run(['make', 'payload', f'SDK_IMAGE={args.sdk_image}', f'PYTHON={sys.executable}'])
    helper = ROOT / 'ps5/build/orbit-play.elf'
    run([python, mac / 'tools/package.py', '--helper', helper, '--installer'])
    host = 'macos-arm64' if platform.machine() == 'arm64' else 'macos-x64'
    dist = ROOT / 'dist'
    app = dist / host / 'Orbit Play.app'
    run([python, mac / 'tools/verify-mac.py', app])
    dmg = dist / host / f'OrbitPlay-{version}-{host}.dmg'
    run(['hdiutil', 'verify', dmg])
    validate_pair(app, helper, version)
    host_inventory = dist / host / f'native-{host}.json'
    app_source = runpy.run_path(str(ROOT / 'tools/source-fingerprint.py'))['fingerprint'](ROOT)
    builds = {**platform_builds(dist, version, helper, app_source), host: {'installer': dmg, 'inventory': host_inventory}}
    installers = {name: build['installer'] for name, build in builds.items()}
    missing = required - set(installers)
    if missing:
        parser.error('Missing platform builds: ' + ', '.join(sorted(missing)))
    print('Platforms in this release: ' + ', '.join(name for name in PLATFORMS if name in installers), flush=True)

    with tempfile.TemporaryDirectory(prefix='.release-', dir=dist) as temporary:
        stage = Path(temporary) / version
        stage.mkdir()
        copies = []
        for name in PLATFORMS:
            for installer in ([installers[name], *builds[name].get('also', [])] if name in installers else []):
                copies.append(stage / installer.name)
                shutil.copy2(installer, copies[-1])
        elf_copy = stage / f'orbit-play-{version}-ps5.elf'
        shutil.copy2(helper, elf_copy)
        source = stage / f'orbit-play-{version}-source.tar.gz'
        archive = runpy.run_path(str(ROOT / 'tools/source-archive.py'))['create_archive']
        archive(ROOT, source, f'orbit-play-{version}')
        # Exact sources of the GPL, LGPL and AGPL components these builds ship.
        third_party = stage / f'orbit-play-{version}-third-party-source.tar'
        inventories = [option for build in builds.values() for option in ('--inventory', build['inventory'])]
        run([sys.executable, ROOT / 'tools/source-bundle.py', version, third_party, *inventories])
        notes = []
        for system in dict.fromkeys(name.split('-')[0] for name in installers):
            notes.append(stage / f'INSTALL-{system}.txt')
            notes[-1].write_text((mac / f'packaging/INSTALL-{system}.txt').read_text().format(version=version))
        write_metadata(stage, version, [*copies, elf_copy, source, third_party, *notes], args.hardware_verified)
        publish_local(stage, dist / version, ROOT / '.cache/release-backups')
    print(f'Verified local release: dist/{version}/')
    print('No PS5 contacted and no release published. '
          + ('Marked hardware-verified.' if args.hardware_verified else 'Hardware validation remains pending.'))
    print('To publish: attach every file to a release in the public orbit-play repository, then update its '
          'catalogue.json and payloads.json (docs/DISCOVERY.md).')


if __name__ == '__main__':
    main()
