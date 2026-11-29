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
    server = Server(service, 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    threading.Thread(target=service.watch_updates, daemon=True).start()
    threading.Thread(target=service.start_link, daemon=True).start()
    _running = json.dumps({'url': server.origin + '/', 'token': server.token})
    return _running
