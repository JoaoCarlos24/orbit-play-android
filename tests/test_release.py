import hashlib
import json
from pathlib import Path
import plistlib
import runpy
import subprocess
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
release = runpy.run_path(str(ROOT / 'tools/release.py'))
archive = runpy.run_path(str(ROOT / 'tools/source-archive.py'))
bundle = runpy.run_path(str(ROOT / 'tools/source-bundle.py'))


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_archive_excludes_private_state_and_rebuilds_without_git(self):
        repo = self.root / 'repository';repo.mkdir()
        subprocess.run(['git','init','-q',str(repo)],check=True)
        (repo/'.gitignore').write_text('.cache/\ndist/\n')
        (repo/'VERSION').write_text('0.1.0-beta.1\n')
        for component in ('app','ps5'):
            (repo/component).mkdir();(repo/component/'LICENSE').write_text(component+' licence')
        (repo/'.cache').mkdir();(repo/'.cache/private.txt').write_text('private fixture')
        (repo/'notes').mkdir();(repo/'notes/history.md').write_text('internal notes')
        for name in ('AGENTS.md','app/AGENTS.md','ps5/CLAUDE.md'):(repo/name).write_text('agent instructions')
        first=self.root/'first.tar.gz'
        archive['create_archive'](repo,first,'orbit-play-0.1.0-beta.1')
        with tarfile.open(first) as source:
            names=source.getnames()
            self.assertIn('orbit-play-0.1.0-beta.1/ps5/LICENSE',names)
            self.assertFalse(any('.cache' in name or '.git/' in name or '/notes/' in name for name in names))
            self.assertFalse(any(name.endswith(('/AGENTS.md','/CLAUDE.md')) for name in names))
            source.extractall(self.root/'extracted',filter='data')
        extracted=self.root/'extracted/orbit-play-0.1.0-beta.1'
        second=self.root/'second.tar.gz'
        archive['create_archive'](extracted,second,'orbit-play-0.1.0-beta.1')
        self.assertEqual(first.read_bytes(),second.read_bytes())

    def test_archive_refuses_symlinks_and_traversal(self):
        (self.root/'file').write_text('source')
        (self.root/'link').symlink_to(self.root/'file')
        for name in ('link','../outside'):
            (self.root/'SOURCE-SHA256SUMS').write_text('0'*64+'  '+name+'\n')
            with self.assertRaises(ValueError):
                list(archive['source_files'](self.root))

    def test_versions_and_bundled_helper_must_match(self):
        app=self.root/'Orbit Play.app'
        resources=app/'Contents/Resources';(resources/'resources').mkdir(parents=True)
        helper=self.root/'helper.elf';helper.write_bytes(b'fixture helper')
        (resources/'resources/orbit-play.elf').write_bytes(helper.read_bytes())
        checksum=hashlib.sha256(helper.read_bytes()).hexdigest()
        (resources/'resources/helper.json').write_text(json.dumps({'version':'0.1.0-beta.1','sha256':checksum}))
        (resources/'VERSION').write_text('0.1.0-beta.1\n')
        (app/'Contents/Info.plist').write_bytes(plistlib.dumps({'CFBundleShortVersionString':'0.1.0'}))
        release['validate_pair'](app,helper,'0.1.0-beta.1')
        with self.assertRaises(ValueError):release['validate_pair'](app,helper,'0.1.1')
        helper.write_bytes(b'different helper')
        with self.assertRaises(ValueError):release['validate_pair'](app,helper,'0.1.0-beta.1')

    def test_the_mac_player_app_inside_the_bundle_holds_the_helper(self):
        app=self.root/'Orbit Play.app'
        resources=app/'Contents/Helpers/Orbit Play Player.app/Contents/Resources';(resources/'resources').mkdir(parents=True)
        (app/'Contents/Resources').mkdir()  # only the icon stays in the outer bundle
        helper=self.root/'helper.elf';helper.write_bytes(b'fixture helper')
        (resources/'resources/orbit-play.elf').write_bytes(helper.read_bytes())
        checksum=hashlib.sha256(helper.read_bytes()).hexdigest()
        (resources/'resources/helper.json').write_text(json.dumps({'version':'0.6.0','sha256':checksum}))
        (resources/'VERSION').write_text('0.6.0\n')
        (app/'Contents/Info.plist').write_bytes(plistlib.dumps({'CFBundleShortVersionString':'0.6.0'}))
        release['validate_pair'](app,helper,'0.6.0')
        helper.write_bytes(b'different helper')
        with self.assertRaises(ValueError):release['validate_pair'](app,helper,'0.6.0')

    def test_failed_replacement_preserves_existing_release(self):
        target=self.root/'version';target.mkdir();(target/'old').write_text('original release')
        with self.assertRaises(OSError):
            release['publish_local'](self.root/'missing-stage',target,self.root/'backups')
        self.assertEqual((target/'old').read_text(),'original release')
        stage=self.root/'new';stage.mkdir();(stage/'new').write_text('new release')
        release['publish_local'](stage,target,self.root/'backups')
        self.assertEqual((target/'new').read_text(),'new release')
        self.assertEqual(len(list((self.root/'backups').glob('*/old'))),1)

    def test_release_checksums_cover_every_deliverable(self):
        assets=[self.root/'mac.dmg',self.root/'ps5.elf',self.root/'source.tar.gz']
        for asset in assets:asset.write_bytes(asset.name.encode())
        release['write_metadata'](self.root,'0.1.0-beta.1',assets)
        lines=(self.root/'SHA256SUMS').read_text().splitlines()
        self.assertEqual(len(lines),4)
        for line in lines:
            checksum,name=line.split('  ',1)
            self.assertEqual(hashlib.sha256((self.root/name).read_bytes()).hexdigest(),checksum)
        metadata=json.loads((self.root/'release.json').read_text())
        self.assertEqual(metadata['version'],'0.1.0-beta.1')
        self.assertFalse(metadata['hardware_verified'])

    def test_invalid_version_is_rejected_before_build(self):
        for version in ('../file','0.1','0.1.0\"bad','0.1.0-beta'):
            (self.root/'VERSION').write_text(version)
            with self.assertRaises(ValueError):release['product_version'](self.root)

    def test_public_catalogue_can_stay_on_published_version_during_candidate_build(self):
        check = runpy.run_path(str(ROOT / 'tools/check-discovery.py'))['check_catalogue_version']
        catalogue = {'version': '0.2.0-beta.1', 'releases': [{'version': '0.2.0-beta.1'}]}
        check(catalogue, '0.3.0')
        check(catalogue, '0.2.0-beta.1')
        with self.assertRaises(ValueError):
            check(catalogue, '0.1.0')
        with self.assertRaises(ValueError):
            check(dict(catalogue, version='0.3.0'), '0.3.0')
        with self.assertRaises(ValueError):
            check(dict(catalogue, releases=[]), '0.3.0')
        check({'version': '0.3.0', 'releases': []}, '0.3.0')

    def test_platform_builds_must_match_version_helper_and_node(self):
        helper=self.root/'orbit-play.elf';helper.write_bytes(b'helper')
        node=self.root/'link/dist/node/linux-arm64/orbit-link-node';node.parent.mkdir(parents=True);node.write_bytes(b'node')
        dist=self.root/'dist';builds=dist/'linux-arm64';builds.mkdir(parents=True)
        installer=builds/'OrbitPlay-0.2.0-beta.1-linux-arm64.AppImage';installer.write_bytes(b'appimage')
        def record(**changes):
            data={'version':'0.2.0-beta.1','platform':'linux-arm64','file':installer.name,
                  'sha256':hashlib.sha256(b'appimage').hexdigest(),
                  'helper_sha256':hashlib.sha256(b'helper').hexdigest(),'engine':'0.3.3+orbitplay.1',
                  'node_sha256':hashlib.sha256(b'node').hexdigest(),
                  'source_sha256':'f'*64}
            (builds/(installer.name+'.build.json')).write_text(json.dumps({**data,**changes}))
        inventory=builds/'native-linux-arm64.json';inventory.write_text('{"platform":"linux-arm64"}')
        record(inventory_sha256=hashlib.sha256(inventory.read_bytes()).hexdigest())
        self.assertEqual(release['platform_builds'](dist,'0.2.0-beta.1',helper,'f'*64),
                         {'linux-arm64':{'installer':installer,'inventory':inventory,'also':[]}})
        self.assertEqual(release['platform_builds'](dist,'0.2.0-beta.2',helper,'f'*64),{})
        for changes in ({'helper_sha256':'0'*64},{'node_sha256':'0'*64},{'node_sha256':None},{'sha256':'0'*64},{'platform':'linux-riscv64'},{'platform':'linux-x64'},
                        {'version':'0.1.0'},{'inventory_sha256':'0'*64},{'source_sha256':'0'*64},{'source_sha256':None}):
            record(**{'inventory_sha256':hashlib.sha256(inventory.read_bytes()).hexdigest(),**changes})
            with self.assertRaises(ValueError):release['platform_builds'](dist,'0.2.0-beta.1',helper,'f'*64)

    def test_source_fingerprint_covers_app_source_but_not_build_output(self):
        fingerprint=runpy.run_path(str(ROOT/'tools/source-fingerprint.py'))['fingerprint']
        root=self.root/'repository'
        for name,data in (('VERSION','0.2.0-beta.1'),('ps5/LICENSE','gpl'),('ps5/THIRD_PARTY_NOTICES.md','n'),
                          ('link/LICENSE','gpl'),('link/THIRD_PARTY_NOTICES.md','n'),
                          ('app/orbit_play/service.py','code'),('app/locks/deps.json','{}')):
            (root/name).parent.mkdir(parents=True,exist_ok=True);(root/name).write_text(data)
        before=fingerprint(root)
        # Build output and the records each build writes leave it unchanged.
        for name in ('app/.venv/x.py','app/orbit_play/__pycache__/s.pyc','app/locks/native-linux-x64.json',
                     'app/locks/windows-x64-py314.txt','app/resources/orbit-play.elf','app/.DS_Store',
                     'app/AGENTS.md','app/orbit_play/CLAUDE.md'):
            (root/name).parent.mkdir(parents=True,exist_ok=True);(root/name).write_text('x')
        self.assertEqual(fingerprint(root),before)
        for name in ('app/orbit_play/service.py','app/locks/deps.json','VERSION','link/THIRD_PARTY_NOTICES.md'):
            original=(root/name).read_text();(root/name).write_text(original+' ')
            self.assertNotEqual(fingerprint(root),before,name)
            (root/name).write_text(original)
        (root/'app/orbit_play/new.py').write_text('')
        self.assertNotEqual(fingerprint(root),before)

    def test_archive_skips_committed_files_deleted_from_the_working_tree(self):
        repo=self.root/'repository';repo.mkdir()
        git=lambda *args:subprocess.run(['git','-C',str(repo),'-c','user.name=fixture','-c','user.email=fixture@invalid',*args],check=True,capture_output=True)
        git('init','-q')
        (repo/'kept.md').write_text('kept');(repo/'moved.md').write_text('moved')
        git('add','kept.md','moved.md');git('commit','-q','-m','fixture')
        (repo/'moved.md').unlink()
        names=[str(name) for name in archive['source_files'](repo.resolve())]
        self.assertEqual(names,['kept.md'])

    def test_source_is_bundled_only_where_gpl_terms_apply(self):
        copyleft=bundle['copyleft']
        for licence in ('LGPL-2.1-or-later','GPL-2+','GPL-2.0-or-later AND BSD-2-Clause','AGPL-3.0-only',
                        'GPL-2.0-or-later OR LGPL-3.0-or-later','(GPL-2.0-or-later OR LGPL-3.0-or-later) AND Unicode-DFS-2016',
                        'GPL-2+ or AFL-2.1, and Expat and Tcl-BSD','LGPL v3','see copyright file (mentions GPL)',
                        'LPGL-2.1+','Most of the package is licensed under the GNU Lesser General Public'):
            self.assertTrue(copyleft(licence),licence)
        for licence in ('MIT','BSD-3-Clause','Apache-2.0','BSD-3-clause or GPL-2','GPL-3.0-only OR BSD-3-Clause OR HIDAPI',
                        'see copyright file','NOASSERTION','Zlib'):
            self.assertFalse(copyleft(licence),licence)

