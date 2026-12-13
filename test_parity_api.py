"""Host only. Exercise Android assets, loopback TLS, pairing, and TFT packets.

Run on a Linux development host with Python 3, OpenSSL, Pillow, Playwright
and a Chromium executable available on PATH or through CHROMIUM. No display
server or Android device is required. From the technical package directory:

    python3 -B test_parity_api.py                           # current source
    python3 -B test_parity_api.py dist/android-unsigned.apk # R4 build
    python3 -B test_parity_api.py PiConnect-09.1-R3.apk     # signed R3

The R3 package is recognized by its reported SHA-256. Its actual HTML, JS,
and CSS run even if newer sources are present. Other APKs must have assets
identical to the current sources. This check does not verify APK signatures.
The test uses Chromium to exercise short taps and text dispatch on a synthetic
480x320 display. Java's WebView bridge and the physical TFT are simulated.
It runs no Terminal commands on a device and does not test real graphics
drivers or Chromium on the Pi.
"""
import argparse
import base64
import contextlib
import hashlib
import io
import json
import logging
import os
from pathlib import Path
import secrets
import shutil
import sys
import time
import zipfile

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / 'p91/android/app/src/main/assets'
R3_DIGEST = '0b8301a2156a0aebc18cd60f6853e4b32a6bb3f9579c4ab9d664e0858c3cd650'
MIMES = {'app.js': 'application/javascript', 'index.html': 'text/html', 'style.css': 'text/css'}
sys.path.insert(0, str(ROOT / 'p91/tests'))
import test_transport as transport


class Panel:
    """Test peer speaking the TFT packet format. Never stores text or images."""
    def __init__(self, screen):
        self.screen = screen
        self.screen.conn = self
        self.taps = []
        self.text_count = 0
        self.frames = 0
        self.ready('home')

    def ready(self, page, locked=False):
        self.screen.receive(f'STATUS\t{page}\t{int(locked)}\t0\tnone\t-'.encode())

    def send(self, message):
        op, rid, *values = message.split(b'\t')
        if op == b'FRAME':
            self.frames += 1
            for y in range(0, 320, 40):
                head = b'RGB\t' + rid + b'\t' + str(y).encode() + b'\n'
                self.screen.receive(head + b'\x1f\x00' * (480 * 40))
        else:
            if op == b'TAP':
                self.taps.append(tuple(map(int, values)))
            elif op == b'TEXT':
                assert len(values) == 1
                self.text_count += 1
            else:
                raise ValueError('unexpected TFT request')
            self.screen.receive(b'ACK\t' + rid + b'\tok')
        return len(message)


def run_api(case, panel, token, uid, reader, other):
    def tap(key, status=200, x=360, y=279, rid=None):
        case.req('POST', 'screen', key, {
            'rid': rid or secrets.token_hex(12), 'op': 'tap', 'x': x, 'y': y
        }, expected=status)

    def frame(key):
        assert case.req('GET', 'frame', key).startswith(b'\x89PNG')

    for key, code in ((None, 401), (reader, 403)):
        case.req('GET', 'frame', key, expected=code)
        tap(key, code)
    assert not panel.taps and not panel.frames
    assert case.req('GET', 'state', reader)['control'] is False
    assert 'locked' not in case.req('GET', 'state', reader)['screen']
    tap(token, 409)
    frame(token)
    tap(other, 409)
    frame(token)
    case.app.last_frame = uid, time.monotonic() - 3.0
    tap(token, 409)
    assert not panel.taps
    once = secrets.token_hex(12)
    frame(token)
    tap(token, rid=once)
    tap(token, 409)
    frame(token)
    tap(token, 409, rid=once)
    assert panel.taps == [(360, 279)]
    for page, x, y in [('connect', 0, 0), ('wifi', 479, 319), ('share', 325, 273),
                       ('terminal', 430, 264), ('files', 338, 269), ('import', 74, 21)]:
        panel.ready(page)
        state = case.req('GET', 'state', token)
        assert state['screen']['page'] == page and not state['screen']['locked']
        frame(token)
        tap(token, x=x, y=y)
        assert panel.taps[-1] == (x, y)
    for x, y in ((480, 20), (200, 320), (True, 0), (0, -1)):
        tap(token, 400, x, y)
    assert len(panel.taps) == 7
    print('PASS loopback TLS and authenticated frame packets, 401/403, 409 stale/other/replay, TFT edges and bounds')


def run_android(case, panel, token, assets):
    from playwright.sync_api import sync_playwright
    bridge = """window.Pi = {
        ready(){}, fullscreen(){}, vibrate(){},
        info(){return JSON.stringify({method:'WIFI',name:'Test'})},
        async request(id,verb,path,body){
          const value=await window.loopback(verb,path,body);
          piReply(id,200,value);
        }
    };"""

    def loopback(verb, path, body):
        assert (verb, path) in [('GET', '/v1/state'), ('GET', '/v1/frame'), ('POST', '/v1/screen')]
        answer = case.req(verb, path[4:], token, json.loads(body) if body else None)
        if isinstance(answer, bytes):
            return 'data:image/png;base64,' + base64.b64encode(answer).decode()
        return json.dumps(answer)

    def route(request):
        name = request.request.url.rsplit('/', 1)[-1]
        if name not in assets:
            return request.abort()
        request.fulfill(content_type=MIMES[name] + '; charset=utf-8', body=assets[name])

    chrome = ROOT / 'host-tools/chrometest/usr/lib/chromium/chromium-headless-shell'
    executable = os.environ.get('CHROMIUM') or (str(chrome) if chrome.exists() else shutil.which('chromium'))
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=executable)
        try:
            for w, h in [(390, 844), (844, 390), (320, 640)]:
                panel.ready('connect')
                p = browser.new_page(viewport={'width': w, 'height': h}, has_touch=True)
                errors = []
                p.on('pageerror', lambda error: errors.append(type(error).__name__))
                p.set_default_timeout(5000)
                p.route('**/*', route)
                p.expose_function('loopback', loopback)
                p.add_init_script(bridge)
                p.goto('https://pi.invalid/index.html')
                p.wait_for_selector('.launcher')
                p.locator('#shareScreen').tap()
                p.wait_for_selector('#mirror')
                box = p.locator('#mirror').bounding_box()
                for x, y in [(115, 171), (351, 277), (420, 25), (230, 212), (393, 277)]:
                    count = len(panel.taps)
                    p.wait_for_selector('#keyboard:enabled')
                    p.touchscreen.tap(box['x'] + box['width'] * x / 480, box['y'] + box['height'] * y / 320)
                    p.wait_for_function("document.querySelector('#keyboard').disabled === false && !pend.size")
                    assert len(panel.taps) == count + 1
                    px, py = panel.taps[-1]
                    assert abs(x - px) <= 2 and abs(y - py) <= 2
                p.locator('#keyboard').tap()
                p.fill('#inputText', 'Demo-' + secrets.token_hex(6))
                count = panel.text_count
                p.locator('[data-do=sendText]').tap()
                p.wait_for_selector('#entry', state='hidden')
                assert panel.text_count == count + 1
                panel.ready('connect', True)
                p.evaluate('refresh()')
                p.wait_for_selector('#mirror', state='hidden')
                panel.ready('connect')
                p.evaluate('refresh()')
                p.wait_for_selector('#mirror')
                p.locator('.pad [data-go=apps]').tap()
                p.wait_for_selector('.launcher')
                assert not errors
                p.close()
                print(f'PASS {w}x{h} app assets through HTTPS to simulated TFT, five taps, text, lock and resume')
        finally:
            browser.close()


def load_assets(apk):
    if not apk:
        print('Testing WebView assets from the current source')
        return {name: (ASSETS / name).read_bytes() for name in MIMES}
    raw = Path(apk).read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        assets = {name: z.read('assets/' + name) for name in MIMES}
    if digest == R3_DIGEST:
        print('PASS APK SHA-256 matches signed R3 from Codex. Running its bundled assets.')
    else:
        for name, body in assets.items():
            if body != (ASSETS / name).read_bytes():
                raise ValueError('Unexpected APK asset: ' + name)
        print('PASS APK HTML, CSS and JavaScript match current sources. Running packaged assets.')
    print('APK SHA-256', digest)
    return assets


def main(apk=None):
    if not __debug__:
        raise RuntimeError('Please enable Python assertions for this test')
    assets = load_assets(apk)
    cls = transport.Https
    cls.setUpClass()
    case = cls('test_unauthenticated')
    try:
        case.setUp()
        del case.app.tft.call  # Remove fixture shortcut. Use Screen.call and Screen.receive.
        panel = Panel(case.app.tft)
        out = io.StringIO()
        sink = logging.StreamHandler(out)
        logs = logging.getLogger()
        previous = logs.level
        logs.setLevel(logging.DEBUG)
        logs.addHandler(sink)
        try:
            with contextlib.redirect_stderr(out):
                uid, token = case.grant()
                _, reader = case.grant(control=False)
                _, other = case.grant()
                run_api(case, panel, token, uid, reader, other)
                run_android(case, panel, token, assets)
                case.app.pair.revoke(uid)
                case.req('GET', 'frame', token, expected=401)
                case.req('POST', 'screen', token, {'op': 'tap', 'x': 40, 'y': 80}, expected=401)
                case.req('GET', 'state', other)
        finally:
            logs.removeHandler(sink)
            logs.setLevel(previous)
        assert all(v not in out.getvalue() for v in (token, reader, other, 'Demo-', 'Sample'))
        print('PASS revoked controller denied while second remains paired. No test name, token or typed value in captured server logs.')
    finally:
        case.doCleanups()
        cls.doClassCleanups()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('apk', nargs='?', help='Optional signed R3 or unsigned/current R4 APK')
    main(parser.parse_args().apk)
