"""Play away from home without a PS5: the helper with the real Orbit Link
engine, a real Orbit Link server and a real computer node on this machine.
Run with `make test-link`; skipped by `make test`."""
import http.client
import json
import os
import re
import socket
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORT = int(os.environ.get('SF_LINK_TEST_PORT', '34190'))
BIN = os.environ.get('SF_LINK_BIN')
HELPER = ROOT / 'build' / f'helper-link-test-{PORT}'


def free_port(kind=socket.SOCK_STREAM):
    with socket.socket(socket.AF_INET, kind) as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def call(port, method, path, headers=None, body=None, timeout=20):
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=timeout)
    c.request(method, path, body=body, headers=headers or {})
    r = c.getresponse(); data = r.read(); c.close()
    return r.status, data


def until(check, seconds=30, step=0.2):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        value = check()
        if value:
            return value
        time.sleep(step)
    raise AssertionError('timed out')


@unittest.skipUnless(BIN, 'needs make test-link')
class AwayFromHomeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.processes = []
        self.server_http, server_udp = free_port(), free_port(socket.SOCK_DGRAM)
        (root / 'server').mkdir()
        self.start([f'{BIN}/orbit-link-server'], {
            'ORBIT_LINK_HTTP': f'127.0.0.1:{self.server_http}', 'ORBIT_LINK_UDP_PORT': str(server_udp),
            'ORBIT_LINK_DATA': str(root / 'server'), 'ORBIT_LINK_OPEN_NETWORKS': 'on', 'ORBIT_LINK_RELAY': 'off',
            'ORBIT_LINK_PUBLIC_HOST': '127.0.0.1', 'ORBIT_LINK_ADMIN_PASSWORD': 'test-password-1234'})
        until(lambda: self.alive(self.server_http, '/healthz'))
        console = root / 'console'; console.mkdir()
        helper = self.start([str(HELPER)], {'SF_TEST_ROOT': str(console), 'SF_TEST_ACCOUNT_SETUP': '1'}, output=True)
        lines = [helper.stdout.readline() for _ in range(4)]
        self.code = re.search(r'\b(\d{6})\b', lines[1]).group(1)
        self.node_port = free_port()
        self.start([f'{BIN}/orbit-link-node', '--data', str(root / 'computer'), '--listen', f'127.0.0.1:{self.node_port}',
                    '--name', 'Computer', '--no-browser'], {})
        until(lambda: self.alive(self.node_port, '/api/status'))

    def start(self, command, env, output=False):
        process = subprocess.Popen(command, env={**os.environ, 'ORBIT_LINK_NO_PORTMAP': '1', **env},
                                   stdout=subprocess.PIPE if output else subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, text=True)
        self.processes.append(process)
        return process

    def tearDown(self):
        for process in reversed(self.processes):
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill(); process.wait()
            if process.stdout:
                process.stdout.close()
        self.temp.cleanup()

    def alive(self, port, path):
        try:
            return call(port, 'GET', path, timeout=2)[0] == 200
        except OSError:
            return False

    def helper(self, method, path, headers=None, port=PORT):
        status, data = call(port, method, path, {'X-Orbit-Play-Client': '1', **(headers or {})})
        return status, json.loads(data)

    def node(self, action, fields=None):
        status, data = call(self.node_port, 'POST' if fields is not None else 'GET', f'/api/{action}',
                            {'Content-Type': 'application/json'}, json.dumps(fields) if fields is not None else None)
        return status, json.loads(data)

    def test_computer_reaches_the_helper_through_orbit_link(self):
        status, data = self.helper('POST', '/v1/unlock', {'X-Orbit-Play-Code': self.code})
        self.assertEqual(status, 200)
        auth = {'Authorization': 'Bearer ' + data['token']}
        self.assertFalse(self.helper('GET', '/v1/link', auth)[1]['configured'])

        server = f'http://127.0.0.1:{self.server_http}'
        status, setup = self.helper('POST', '/v1/link/setup', {**auth, 'X-Orbit-Play-Link-Server': server,
                                                                'X-Orbit-Play-Link-Network': 'Home'})
        self.assertEqual(status, 200, setup)
        console = self.helper('GET', '/v1/link', auth)[1]
        self.assertTrue(console['configured'])
        self.assertEqual((console['kind'], console['device']['network'], console['device']['server']), ('ps5', 'Home', server))
        status, invite = self.helper('POST', '/v1/link/invite', auth)
        self.assertEqual(status, 200, invite)

        status, joined = self.node('setup', {'server': server, 'code': invite['code']})
        self.assertEqual(status, 200, joined)
        key = console['device']['key']
        peer = until(lambda: next((p for p in self.node('status')[1].get('peers', [])
                                   if p['key'] == key and p['online']), None))
        self.assertEqual(peer['kind'], 'ps5')

        local = free_port()
        status, added = self.node('add-forward', {'peer': key, 'protocol': 'tcp', 'port': str(PORT), 'local_port': str(local)})
        self.assertEqual(status, 200, added)
        # The same helper, the same trust: through the tunnel.
        health = until(lambda: self.try_helper('GET', '/v1/health', None, local))
        self.assertEqual(health[1]['app'], 'orbit-play')
        self.assertEqual(self.helper('GET', '/v1/status', auth, local)[0], 200)
        self.assertEqual(self.helper('GET', '/v1/link', auth, local)[1]['device']['network'], 'Home')
        # Tunnelled connections come from the console's loopback, but never get its trust code.
        status, page = call(local, 'GET', '/', {'Host': f'127.0.0.1:{PORT}'})
        self.assertEqual(status, 403)
        self.assertNotIn(self.code.encode(), page)
        status, page = call(PORT, 'GET', '/', {'Host': f'127.0.0.1:{PORT}'})
        self.assertEqual(status, 200)
        self.assertIn(self.code.encode(), page)

        status, left = self.helper('POST', '/v1/link/leave', auth)
        self.assertEqual(status, 200, left)
        self.assertFalse(self.helper('GET', '/v1/link', auth)[1]['configured'])

    def try_helper(self, method, path, headers, port):
        try:
            result = self.helper(method, path, headers, port)
            return result if result[0] == 200 else None
        except (OSError, ValueError):
            return None


if __name__ == '__main__':
    unittest.main()
