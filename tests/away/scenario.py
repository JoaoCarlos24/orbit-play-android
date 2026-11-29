"""One step of the away-from-home test, run on the computer. Each step is a
new process, like opening Orbit Play again; its state stays in /tmp/orbit-play.
   scenario.py home CODE   trust the console and turn on play away from home
   scenario.py away        find the console through Orbit Link and use its ports
   scenario.py back CODE   at home again: direct connection (trusted again after
                           the helper restarted), then turn it off
   scenario.py anywhere CODE TRUST
                           a new computer that was never home joins with the
                           console page's away code and the trust code
   scenario.py anywhere-again
                           opened again later, it finds the console with its
                           away key"""
import http.client
import os
import socket
import sys
import time
from pathlib import Path

sys.path.insert(0, '/src/app')
from orbit_play import link  # noqa: E402
from orbit_play.helper import FlowError  # noqa: E402
from orbit_play.service import Service  # noqa: E402
from orbit_play.storage import Store  # noqa: E402

CONSOLE = '172.31.1.10'
STATE = Path('/tmp/orbit-play')


def service():
    os.environ['ORBIT_LINK_NO_PORTMAP'] = '1'
    return Service(Store(STATE), latest_release=lambda: '0.0.1', link_node=link.Node(STATE / 'link', '/away/orbit-link-node'))


def check(condition, message):
    if not condition:
        raise SystemExit('FAILED: ' + message)
    print('ok   ' + message, flush=True)


def home(code):
    app = service()
    try:
        app.find({'host': CONSOLE})
    except FlowError as error:
        check(error.code == 'locked', 'the console asks to trust this computer')
    app.trust({'code': code})
    check(app.route == 'home' and app.link_available, 'trusted at home; the helper offers play away from home')
    app.link_setup({'server': 'http://11.77.0.10:8080'})
    saved = app.saved_link()
    check(saved is not None and saved['host'] == CONSOLE, 'play away from home is on: ' + app.state['message'])
    console = app.helper.link('GET')
    check(console['configured'] and console['device']['network'] == 'Home', 'the console is in the network "Home"')
    app.close()


def tcp_echo(port, data):
    with socket.create_connection(('127.0.0.1', port), timeout=10) as stream:
        stream.sendall(data)
        return stream.recv(65536)


def udp_echo(port, data):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(2)
        for _ in range(10):
            sock.sendto(data, ('127.0.0.1', port))
            try:
                return sock.recv(65536)
            except TimeoutError:
                continue
    return None


def away():
    app = service()
    started = time.monotonic()
    app.find({'host': CONSOLE})
    check(app.route == 'away', f'away from home, after a helper restart, the console was found through Orbit Link in {time.monotonic() - started:.1f} s')
    check(app.helper.host == CONSOLE and app.helper.via == ('127.0.0.1', 34179), 'the console keeps its home address as identity')
    check(app.state['user'] == 'Local player', 'the helper answered with its PS5 profile')
    status = app.link_node.status()
    peer = link.peer(status, app.saved_link()['key'])
    public = status.get('server', {}).get('public_endpoint')
    check(peer['path'] == 'direct', f'direct connection between the homes, this computer seen at {public} '
          f'({peer.get("rtt_ms")} ms measured)')
    check(tcp_echo(9295, b'session') == b'session', 'Remote Play TCP 9295 reaches the console')
    for port in (9295, 9296, 9297, 9302):
        check(udp_echo(port, b'stream-%d' % port) == b'stream-%d' % port, f'Remote Play UDP {port} reaches the console')
    connection = http.client.HTTPConnection('127.0.0.1', 34179, timeout=10)
    connection.request('GET', '/', headers={'Host': '127.0.0.1:34179'})
    response = connection.getresponse()
    check(response.status == 403, 'the trust-code page is not shown through Orbit Link')
    connection.close()
    snapshot = app.snapshot()['link']
    check(snapshot['route'] == 'away' and snapshot['configured'], 'the app shows it is away from home')
    app.close()


def back(code):
    app = service()
    try:
        app.find({'host': CONSOLE})
    except FlowError as error:
        check(error.code == 'locked', 'back home the restarted helper asks for its new trust code')
    app.trust({'code': code})
    check(app.route == 'home', 'back home the console answers directly again')
    app.link_off({})
    check(app.saved_link() is None, 'play away from home is off on this computer')
    check(app.helper.link('GET')['configured'] is False, 'and on the console')
    app.close()


FRESH = Path('/tmp/orbit-play-new-computer')


def fresh_service():
    os.environ['ORBIT_LINK_NO_PORTMAP'] = '1'
    return Service(Store(FRESH), latest_release=lambda: '0.0.1', link_node=link.Node(FRESH / 'link', '/away/orbit-link-node'))


def anywhere(code, trust):
    app = fresh_service()
    started = time.monotonic()
    app.link_join({'code': code, 'trust': trust, 'server': 'http://11.77.0.10:8080'})
    check(app.route == 'away', f'a new computer joined with the away code and trust code in {time.monotonic() - started:.1f} s')
    check(app.helper.host == CONSOLE, 'it learned the console\'s home address from the console')
    check(app.state['stage'] == 'pair' and app.state['user'] == 'Local player', 'trusted through Orbit Link, ready to pair')
    check(tcp_echo(9295, b'session') == b'session' and udp_echo(9296, b'video') == b'video', 'Remote Play ports reach the console')
    app.close()


def anywhere_again():
    app = fresh_service()
    app.find({'host': CONSOLE})
    check(app.route == 'away', 'opened again later, it finds the console through Orbit Link with its away key')
    app.close()


step = sys.argv[1]
{'home': lambda: home(sys.argv[2]), 'away': away, 'back': lambda: back(sys.argv[2]),
 'anywhere': lambda: anywhere(sys.argv[2], sys.argv[3]), 'anywhere-again': anywhere_again}[step]()
