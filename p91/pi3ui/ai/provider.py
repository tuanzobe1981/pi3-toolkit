"""Bounded, non-streaming text transport. No chat history or automatic retries."""
import grp
import http.client
import json
import os
from pathlib import Path
import re
import socket
import ssl
import stat
import threading
import time

_KEY = Path('/etc/pi3ai/openai.key')
# Only general text GPT families and their dated snapshots. New purpose-specific
# suffixes are not silently enabled by the model-list endpoint.
_MODEL = re.compile(r'gpt-(?:4o|(?:[4-9]|[1-9][0-9])(?:\.[0-9]{1,2})?)'
                    r'(?:-(?:mini|nano|pro|astra|sol|luna))?'
                    r'(?:-20[0-9]{2}-[0-9]{2}-[0-9]{2})?')
_SECRETS = re.compile(r'(?i)\b(?:sk-[a-z0-9_-]{8,}|bearer\s+[a-z0-9._~+/=-]+)')
_LIMIT = 512 * 1024
_SLOTS = threading.BoundedSemaphore(2)


class ProviderError(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def _read_key():
    """Read just one root-managed file, checking the actual open descriptors."""
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
    try:
        directory = os.open(_KEY.parent, flags | os.O_DIRECTORY)
        try:
            parent = os.fstat(directory)
            if parent.st_uid or parent.st_mode & 0o022:
                raise ProviderError('key')
            fd = os.open(_KEY.name, flags, dir_fd=directory)
        finally:
            os.close(directory)
        try:
            meta = os.fstat(fd)
            if (not stat.S_ISREG(meta.st_mode) or meta.st_uid or meta.st_nlink != 1
                    or stat.S_IMODE(meta.st_mode) != 0o640 or meta.st_gid != grp.getgrnam('pi3ai').gr_gid
                    or not 1 <= meta.st_size <= 1024):
                raise ProviderError('key')
            raw = os.read(fd, 1025)
        finally:
            os.close(fd)
        key = raw.decode('ascii').removesuffix('\n').removesuffix('\r')
        if len(raw) != meta.st_size or not re.fullmatch(r'[a-zA-Z0-9._~+/-]{8,1000}={0,2}', key):
            raise ProviderError('key')
        return key
    except (OSError, ValueError, KeyError):
        raise ProviderError('key') from None


def key_ready() -> bool:
    """Local file and format check only. Does not test authorization or quota."""
    try:
        _read_key()
        return True
    except ProviderError:
        return False


def allowed_model(s) -> bool:
    return isinstance(s, str) and _MODEL.fullmatch(s) is not None


def _unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError
    return data


def _parse(raw, key, route):
    try:
        data = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique)
        if not isinstance(data, dict) or data.get('error'):
            raise ValueError
        if route == 'models':
            rows = data['data']
            if not isinstance(rows, list):
                raise ValueError
            ids = [row.get('id') for row in rows if isinstance(row, dict)]
            if rows and not any(isinstance(i, str) for i in ids):
                raise ValueError
            return list(dict.fromkeys(i for i in ids if allowed_model(i) and key not in i))[:2048]
        if data.get('status', 'completed') != 'completed':
            raise ValueError
        text = data.get('output_text')
        if text is None:
            text = ''.join(
                part['text'] for item in data['output']
                if item.get('type', 'message') == 'message' and item.get('role', 'assistant') == 'assistant'
                for part in item['content'] if part.get('type', 'output_text') == 'output_text')
        if not isinstance(text, str) or not text.strip() or len(text.encode('utf-8')) > 16384:
            raise ValueError
        if key in text or _SECRETS.search(text):
            raise ValueError
        return text.strip()
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, RecursionError):
        raise ProviderError('response') from None


class Client:
    def __init__(self, name: str, *, cancel: threading.Event | None = None):
        if name != 'openai':
            raise ProviderError('config')
        self._cancel = cancel

    def _canceled(self):
        return self._cancel is not None and self._cancel.is_set()

    def models(self) -> list[str]:
        return self._request('models', None, 12)

    def ask(self, model: str, instructions: str, payload: dict) -> str:
        if self._canceled():
            raise ProviderError('canceled')
        if not allowed_model(model):
            raise ProviderError('model')
        if not isinstance(instructions, str) or not instructions.strip() or not isinstance(payload, dict):
            raise ProviderError('payload')
        try:
            text = json.dumps(payload, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
            req = {'model': model, 'store': False, 'stream': False, 'instructions': instructions,
                   'input': text, 'max_output_tokens': 1024}
            body = json.dumps(req, ensure_ascii=False, allow_nan=False).encode('utf-8')
            if len(body) > 32768 or _SECRETS.search(body.decode('utf-8')):
                raise ValueError
        except (ValueError, TypeError, RecursionError, OverflowError):
            raise ProviderError('payload') from None
        return self._request('responses', body, 35)

    def _request(self, route, body, seconds):
        # A socket timeout alone does not bound DNS or responses arriving one byte at a time.
        deadline = time.monotonic() + seconds
        result = []
        active = []
        abandoned = threading.Event()

        def check():
            # Latch abandonment for workers still resolving DNS after the caller returns.
            if abandoned.is_set() or self._canceled():
                raise ProviderError('canceled')
            if time.monotonic() >= deadline:
                raise ProviderError('timeout')

        def run():
            try:
                check()
                result.append(self._exchange(route, body, deadline, active, check))
            except ProviderError as exc:
                result.append(ProviderError(exc.code))
            except TimeoutError:
                result.append(ProviderError('timeout'))
            except Exception:
                # Never relay a server message, body, HTTP headers or a traceback to the UI.
                result.append(ProviderError('network'))
            finally:
                _SLOTS.release()

        check()
        if not _SLOTS.acquire(blocking=False):
            raise ProviderError('timeout')
        worker = threading.Thread(target=run, daemon=True)
        try:
            worker.start()
        except RuntimeError:
            _SLOTS.release()
            raise ProviderError('network') from None
        try:
            while worker.is_alive():
                check()
                worker.join(max(0, min(.05, deadline - time.monotonic())))
            check()
        except ProviderError:
            abandoned.set()
            if active:
                try:
                    active[0].shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                try:
                    active[0].close()
                except OSError:
                    pass
            raise
        if isinstance(result[0], ProviderError):
            raise result[0]
        return result[0]

    def _exchange(self, route, body, deadline, active, check):
        key = _read_key()
        if body and key.encode('ascii') in body:
            raise ProviderError('payload')
        conn = http.client.HTTPSConnection('api.openai.com', 443, timeout=8,
                                           context=ssl.create_default_context())
        try:
            conn.auto_open = False
            check()
            conn.connect()
            active.append(conn.sock)
            check()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ProviderError('timeout')
            conn.sock.settimeout(remaining)
            headers = {'Authorization': 'Bearer ' + key, 'Accept': 'application/json',
                       'Accept-Encoding': 'identity', 'Connection': 'close'}
            if body is not None:
                headers['Content-Type'] = 'application/json'
            method, path = ('POST', '/v1/responses') if body else ('GET', '/v1/models')
            check()
            conn.request(method, path, body=body, headers=headers)
            check()
            with conn.getresponse() as reply:
                if reply.status != 200:
                    raise ProviderError({401: 'auth', 403: 'auth', 429: 'ratelimit',
                                         408: 'timeout', 504: 'timeout'}.get(reply.status, 'upstream'))
                if reply.getheader('Content-Encoding', 'identity').lower() != 'identity':
                    raise ProviderError('response')
                size = reply.getheader('Content-Length')
                if size is not None and (not re.fullmatch(r'[0-9]{1,9}', size) or int(size) > _LIMIT):
                    raise ProviderError('response')
                raw = reply.read(_LIMIT + 1)
                if len(raw) > _LIMIT or (size is not None and len(raw) != int(size)):
                    raise ProviderError('response')
                return _parse(raw, key, route)
        finally:
            conn.close()
