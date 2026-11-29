"""The Android engine bridge (orbit_play.android.EngineProcess) used as the service uses the
desktop worker: pairing through _register and its pipes, with a stand-in for Engine.kt."""
import json
import os
import queue
import threading
import time
import unittest

os.environ.setdefault('ORBIT_PLAY_PLATFORM', 'android')
from orbit_play import android  # noqa: E402


class FakeNative:
    """Engine.kt's EngineProcess: one request line in, lines out, an exit code."""

    def __init__(self, reply):
        self.reply, self.lines, self.code, self.written = reply, queue.Queue(), None, []

    def write(self, text):
        self.written.append(text)
        request = json.loads(text)

        def run():
            time.sleep(.3)
            self.lines.put(json.dumps(self.reply(request)))
            self.code = 0
            self.lines.put(None)
        threading.Thread(target=run, daemon=True).start()

    def readLine(self, wait):
        try:
            line = self.lines.get(timeout=wait / 1000)
        except queue.Empty:
            return None if self.code is not None else ''
        if line is None:
            self.lines.put(None)
        return line

    def exitCode(self):
        return -999 if self.code is None else self.code

    def errors(self):
        return ''

    def terminate(self):
        self.code = -15


class EngineBridgeTests(unittest.TestCase):
    def test_register_through_the_service_pipes(self):
        fake = FakeNative(lambda r: {'target': 'PS5_1', 'host': r['host'], 'regist_key': 'ab', 'morning': '00' * 16})
        process = android.EngineProcess(fake)
        data = json.dumps({'action': 'register', 'host': '192.168.0.2', 'pin': '12345678', 'account_id': 'AAAAAAAAAAA='})
        while True:
            try:
                output, errors = process.communicate(data, timeout=.2)
                break
            except Exception:
                data = None
        self.assertEqual(process.returncode, 0)
        self.assertEqual(json.loads(output)['host'], '192.168.0.2')
        # The service's finally block.
        process.stdin.close(); process.stdout.close(); process.stderr.close()
        self.assertTrue(process.stdin.closed)
        self.assertEqual(len(fake.written), 1)


if __name__ == '__main__':
    unittest.main()
