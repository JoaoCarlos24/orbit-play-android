"""The Android port's backend: its wording layer, its settings and the platform it reports."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

from orbit_play import i18n, settings
from orbit_play.helper import FlowError

REPO = Path(__file__).resolve().parents[2]


class AndroidWordingTests(unittest.TestCase):
    def tearDown(self):
        i18n.set_language('en')

    def test_the_wording_layer_is_up_to_date(self):
        result = subprocess.run([sys.executable, str(REPO / 'tools/android-i18n.py'), '--check'],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_a_phone_is_this_device_not_this_computer(self):
        english = i18n.catalogue('en', android=True)
        self.assertEqual(english['Trust this computer'], 'Trust this device')
        brazilian = i18n.catalogue('pt-BR', android=True)
        self.assertEqual(brazilian['Trust this computer'], 'Confiar neste aparelho')
        self.assertEqual(i18n.catalogue('en', android=False), {})

    def test_every_language_keeps_its_own_catalogue_beneath_the_layer(self):
        for code in i18n.CODES:
            if code == 'en':
                continue
            desktop, android = i18n.catalogue(code, android=False), i18n.catalogue(code, android=True)
            self.assertTrue(set(desktop) <= set(android), code)

    def test_android_phrases_keep_their_placeholders_and_markup(self):
        english = json.loads((REPO / 'i18n/en.json').read_text(encoding='utf-8'))
        for path in (REPO / 'i18n/android').glob('*.json'):
            for key, value in json.loads(path.read_text(encoding='utf-8')).items():
                with self.subTest(file=path.name, key=key[:40]):
                    self.assertEqual(sorted(__import__('re').findall(r'\{\w+\}', key)),
                                     sorted(__import__('re').findall(r'\{\w+\}', value)))
                    for tag in ('<strong>', '<code>', '<kbd>'):
                        if key in english:
                            self.assertEqual(key.count(tag) > 0, value.count(tag) > 0)


class AndroidSettingsTests(unittest.TestCase):
    def test_touch_and_motion_defaults(self):
        value = settings.validate({})
        self.assertTrue(value['touch'])
        self.assertTrue(value['touch_screen_pad'])
        self.assertEqual((value['touch_size'], value['touch_opacity'], value['motion_sensitivity']), ('medium', 50, 5))
        self.assertFalse(value['motion_aim'])
        self.assertEqual(value['touch_layout'], {})

    def test_touch_settings_are_validated(self):
        for bad in ({'touch_size': 'huge'}, {'touch_opacity': 10}, {'touch_opacity': 70.0},
                    {'motion_sensitivity': 0}, {'touch': 'yes'}, {'touch_screen_pad': 1}, {'touch_layout': {'nose': {}}},
                    {'touch_layout': {'dpad': {'x': 2, 'y': .5, 'scale': 1}}},
                    {'touch_layout': {'dpad': {'x': .2, 'y': .5, 'scale': 3}}},
                    {'touch_layout': {'dpad': {'x': True, 'y': .5, 'scale': 1}}}):
            with self.subTest(bad=bad), self.assertRaises(FlowError):
                settings.validate(bad)

    def test_a_moved_part_is_kept(self):
        value = settings.validate({'touch_layout': {'face': {'x': .85, 'y': .7, 'scale': 1.25}}})
        self.assertEqual(value['touch_layout'], {'face': {'x': .85, 'y': .7, 'scale': 1.25}})

    def test_android_decodes_with_mediacodec(self):
        self.assertEqual(settings.hardware_decoder('android'), 'mediacodec')


if __name__ == '__main__':
    unittest.main()


class AndroidLayoutTests(unittest.TestCase):
    def test_a_layout_edited_in_the_player_is_saved_while_streaming(self):
        import tempfile
        from orbit_play.service import Service
        from orbit_play.storage import Store
        service = Service(Store(tempfile.mkdtemp()))
        service.busy = True  # a stream is open
        service.start('touch_layout', {'layout': {'face': {'x': .8, 'y': .6, 'scale': 1.1}}})
        self.assertEqual(service.preferences['touch_layout']['face']['scale'], 1.1)
        self.assertEqual(Service(Store(service.store.path)).preferences['touch_layout']['face']['x'], .8)
        with self.assertRaises(FlowError):
            service.start('touch_layout', {'layout': {'face': {'x': 3, 'y': .6, 'scale': 1}}})
