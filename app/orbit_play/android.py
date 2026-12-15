"""The Android app's way into Orbit Play's service (run inside the app by Chaquopy).

MainActivity calls start(state_dir, languages) once; it starts the same local
server the desktop app uses, on loopback, and returns the page's address and the
session token the WebView hands the page (OrbitAndroid.token()).

The desktop's worker processes do not exist on Android: the player and its engine
are the app's own (PlayerActivity, through engine_bridge()), and so is the
controller check (the app reads controllers through Android's InputDevice).
"""
import json
import os
import threading

os.environ.setdefault("ORBIT_PLAY_PLATFORM", "android")

from . import controller_check  # noqa: E402
from .server import Server  # noqa: E402
from .service import Service  # noqa: E402
from .storage import Store  # noqa: E402

_running = None
# The app's native side registers itself here (see MainActivity): an object with
# controller_state() -> JSON text, rumble(), and open_engine(request JSON) for the player.
native = None


class AndroidProbe(controller_check.Probe):
    """The Controls screen's live controller view, read from Android instead of SDL."""

    def __init__(self):
        super().__init__(command=lambda: [])

    def start(self):
        with self.lock:
            self.asked = self.clock()

    def stop(self):
        pass

    def running(self):
        return native is not None

    def read(self):
        with self.lock:
            self.asked = self.clock()
        if native is None:
            return {'connected': False, 'running': False}
        try:
            state = json.loads(str(native.controller_state()))
        except Exception:  # the bridge must never break the Controls screen
            return {'connected': False, 'running': True}
        return dict(state, running=True) if isinstance(state, dict) else {'connected': False, 'running': True}

    def rumble(self):
        if native is not None:
            try:
                native.rumble()
            except Exception:
                pass


def start(state_dir, languages=''):
    """Start the service once; later calls (an Activity recreated) return the same address."""
    global _running
    if _running is not None:
        return _running
    service = Service(Store(state_dir))
    service.probe = AndroidProbe()
    if languages:
        service.follow_system([tag for tag in str(languages).split(',') if tag])
    global _service
    _service = service
    _serve(service)
    threading.Thread(target=service.watch_updates, daemon=True).start()
    # Orbit Link starts only when the PS5 doesn't answer at home (find_away), not with the app:
    # on a phone it would otherwise keep its tunnel and checks running at home for nothing.
    return _running


_service = None
_server = None


def _serve(service):
    global _server, _running
    _server = Server(service, 0)
    threading.Thread(target=_server.serve_forever, daemon=True).start()
    _running = json.dumps({'url': _server.origin + '/', 'token': _server.token})


def restart():
    """The interface found the local server not answering (Android froze or cut the app while it
    was in the background): serve the same service again on a new port, with a new token."""
    old = _server
    _serve(_service)
    if old is not None:
        threading.Thread(target=lambda: (old.shutdown(), old.server_close()), daemon=True).start()
    return _running


class _Stdin:
    def __init__(self, process):
        self.process = process
        self.closed = False

    def write(self, text):
        self.process.write(str(text))

    def flush(self):
        pass

    def close(self):
        self.closed = True


class _Closed:
    def close(self):
        pass


class _Stdout:
    """The worker's output lines, as iterating a pipe gives them."""

    def __init__(self, process):
        self.process = process

    def __iter__(self):
        while True:
            line = self.process.readLine(200)
            if line is None:
                return
            line = str(line)
            if line:
                yield line + '\n'

    def close(self):
        pass


class EngineProcess:
    """The app's native engine (android/…/Engine.kt) behind the subprocess.Popen calls the
    service makes on the desktop's engine worker."""

    def __init__(self, process):
        self.process = process
        self.stdin, self.stdout = _Stdin(process), _Stdout(process)
        self.stderr = _Closed()
        self.returncode = None

    def poll(self):
        code = int(self.process.exitCode())
        if code != -999:
            self.returncode = code
        return self.returncode

    def wait(self, timeout=None):
        import subprocess
        import time
        deadline = None if timeout is None else time.monotonic() + timeout
        while self.poll() is None:
            if deadline is not None and time.monotonic() >= deadline:
                raise subprocess.TimeoutExpired('engine', timeout)
            time.sleep(.05)
        return self.returncode

    def communicate(self, data=None, timeout=None):
        if data:
            self.process.write(data if data.endswith('\n') else data + '\n')
        self.wait(timeout)
        output = []
        while True:
            line = self.process.readLine(0)
            if line is None:
                break
            if str(line):
                output.append(str(line))
        return '\n'.join(output), str(self.process.errors())

    def terminate(self):
        self.process.terminate()

    kill = terminate


def engine_process(options):
    return EngineProcess(native.open_engine())
