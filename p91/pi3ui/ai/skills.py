"""Offline diagnostic expressions and a private, operator-reviewed skill library."""

import ast
from contextlib import contextmanager
import fcntl
import hashlib
import json
import math
import operator
import os
from pathlib import Path
import re
import secrets
import stat
import unicodedata

_LIMIT = 10**12
_MAX_FILE = 1 << 20
_MAX_ENTRIES = 192
_NAME = re.compile(r"[a-z][a-z0-9_]{0,39}")
_ID = re.compile(r"[0-9a-f]{32}")
_SENSITIVE = re.compile(
    r"(?:pass(?:word|wd)?|credential|passwd|token|cookie|serial|secret|bearer|"
    r"api[ _-]?key|private[ _-]?key|mật khẩu|mã pin|mã truy cập|khóa bí mật|"
    r"ssh-rsa|https?://|www\.|(?<![a-z])(?:pin|ssid|bssid|mac|psk|otp|key|"
    r"sudo|bash|curl|wget|sh|reboot|shutdown|exec|eval)(?![a-z])|"
    r"(?:\d{1,3}\.){3}\d{1,3}|(?:[a-f0-9]{2}[:-]){5}[a-f0-9]{2}|"
    r"\d{7,}|[a-z0-9]{24,})", re.I)
_BIN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod}
_CMP = {ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Lt: operator.lt,
        ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge}


def _check(ok):
    if not ok:
        raise ValueError("Dữ liệu hoặc biểu thức chẩn đoán không hợp lệ.")


def _authorized(value):
    if value is not True:
        raise PermissionError("Cần xác nhận riêng của người vận hành.")


def _text(value, limit):
    _check(type(value) is str and len(value) <= limit)
    value = unicodedata.normalize("NFC", value)
    _check(value.isprintable() and not _SENSITIVE.search(value))
    _check(all(c.isalnum() or c in " .,!?()–-+:…%°" for c in value))
    value = " ".join(value.split())
    _check(value and len(value.encode()) <= limit)
    return value


def _number(v):
    _check(type(v) in (int, float) and -_LIMIT <= v <= _LIMIT and math.isfinite(v))
    return v


def _name(key):
    _check(type(key) is str and _NAME.fullmatch(key) and not _SENSITIVE.search(key))


def _facts(facts):
    _check(type(facts) is dict and len(facts) <= 64)
    for key, value in facts.items():
        _name(key)
        if type(value) is not bool:
            _number(value)
    return facts.copy()


def _digest(value):
    return hashlib.sha256(value).hexdigest()


def _scope(app, symptom):
    # Scope comparisons ignore case and repeated spaces.
    parts = []
    for value, limit in ((app, 64), (symptom, 240)):
        _check(type(value) is str and 0 < len(value) <= limit and value.isprintable())
        value = " ".join(unicodedata.normalize("NFC", value).casefold().split())
        _check(value)
        parts.append(value)
    return _digest("\0".join(parts).encode())


def _label(value):
    # Keep only compact, non-sensitive category labels for the review screen.
    label = " ".join(unicodedata.normalize("NFC", value).split())
    if (_SENSITIVE.search(label) or not all(c.isalnum() or c in " .,_-" for c in label)):
        return ""
    return label


def _parse(code):
    _check(type(code) is str and len(code) <= 1200 and len(code.encode()) <= 1200)
    _check(code.isprintable() and "#" not in code and "\\" not in code)
    try:
        tree = ast.parse(code.strip(), mode="eval").body
    except (SyntaxError, ValueError, RecursionError):
        raise ValueError("Cú pháp biểu thức không hợp lệ.") from None
    names = set()
    count = 0

    def visit(node, depth=0, result=False):
        nonlocal count
        count += 1
        _check(count <= 96 and depth <= 12)
        if result:
            if isinstance(node, ast.IfExp):
                visit(node.test, depth+1)
                visit(node.body, depth+1, True)
                visit(node.orelse, depth+1, True)
            else:
                _check(isinstance(node, ast.Constant))
                node.value = _text(node.value, 256)
        elif isinstance(node, ast.Name):
            _name(node.id)
            names.add(node.id)
        elif isinstance(node, ast.Constant):
            if type(node.value) is not bool:
                _number(node.value)
                if type(node.value) is float and node.value.is_integer():
                    node.value = int(node.value)
        elif isinstance(node, ast.UnaryOp) and type(node.op) in (ast.Not, ast.UAdd, ast.USub):
            visit(node.operand, depth+1)
        elif isinstance(node, ast.BoolOp) and type(node.op) in (ast.And, ast.Or):
            for item in node.values:
                visit(item, depth+1)
        elif isinstance(node, ast.Compare) and all(type(op) in _CMP for op in node.ops):
            visit(node.left, depth+1)
            for item in node.comparators:
                visit(item, depth+1)
        elif isinstance(node, ast.BinOp) and type(node.op) in _BIN:
            visit(node.left, depth+1)
            visit(node.right, depth+1)
        else:
            _check(False)

    visit(tree, result=True)
    _check(names and isinstance(tree, ast.IfExp))
    canonical = ast.unparse(tree)
    _check(len(canonical.encode()) <= 1200)
    # Comments, whitespace, quote style and integral float spelling do not
    # distinguish a new method. Normalize the case of displayed labels too.
    return tree, names, canonical, _digest(canonical.casefold().encode())


def normalized_hash(code: str) -> str:
    return _parse(code)[3]


def _run(node, facts):
    # No Python runtime execution. Only validated primitive types reach operators.
    if isinstance(node, ast.IfExp):
        return _run(node.body if _run(node.test, facts) else node.orelse, facts)
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        return facts[node.id]
    if isinstance(node, ast.BoolOp):
        for item in node.values:
            value = _run(item, facts)
            if bool(value) == isinstance(node.op, ast.Or):
                break
        return value
    if isinstance(node, ast.UnaryOp):
        value = _run(node.operand, facts)
        if isinstance(node.op, ast.Not):
            return not value
        return -_number(value) if isinstance(node.op, ast.USub) else _number(value)
    if isinstance(node, ast.Compare):
        left = _run(node.left, facts)
        for op, item in zip(node.ops, node.comparators):
            right = _run(item, facts)
            if not _CMP[type(op)](left, right):
                return False
            left = right
        return True
    _check(isinstance(node, ast.BinOp))
    left = _number(_run(node.left, facts))
    right = _number(_run(node.right, facts))
    try:
        return _number(_BIN[type(node.op)](left, right))
    except ArithmeticError:
        raise ValueError("Phép tính không hợp lệ.") from None


def _render(item, facts):
    tree, names, _, digest = _parse(item["code"])
    _check(digest == item["hash"] and names <= facts.keys())
    return _run(tree, facts)


def _pack(data):
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    _check(len(raw) <= _MAX_FILE)
    return raw


def _private(fd, directory=False):
    st = os.fstat(fd)
    valid = stat.S_ISDIR(st.st_mode) if directory else stat.S_ISREG(st.st_mode) and st.st_nlink == 1
    if not valid or st.st_uid != os.geteuid() or st.st_mode & 0o077:
        raise PermissionError("Kho kỹ năng phải thuộc riêng tài khoản dịch vụ.")


def _load(fd, name):
    f = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    with os.fdopen(f, "rb") as stream:
        _private(f)
        raw = stream.read(_MAX_FILE + 1)
    _check(len(raw) <= _MAX_FILE)
    data = json.loads(raw)
    _check(type(data) is dict)
    return data


def _save(fd, name, data):
    raw = _pack(data)
    temp = ".new-" + secrets.token_hex(16)
    f = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
    try:
        with os.fdopen(f, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(f)
        os.replace(temp, name, src_dir_fd=fd, dst_dir_fd=fd)
        os.fsync(fd)
    finally:
        try:
            os.unlink(temp, dir_fd=fd)
        except FileNotFoundError:
            pass


def _reply(key, row):
    return {"id": key, "status": row["status"], "result": row["result"], "title": row["title"]}


class Library:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        with self._state():
            pass

    @contextmanager
    def _state(self, write=False):
        fd = os.open(self.root, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
        try:
            _private(fd, True)
            fcntl.flock(fd, fcntl.LOCK_EX if write else fcntl.LOCK_SH)
            try:
                data = _load(fd, "library.json")
            except FileNotFoundError:
                data = {"version": 1, "entries": {}}
            _check(data.get("version") == 1 and type(data.get("entries")) is dict)
            rows = data["entries"]
            _check(len(rows) <= _MAX_ENTRIES)
            for key, row in rows.items():
                _check(_ID.fullmatch(key) and type(row) is dict)
                _check(row.get("status") in ("proposed", "pending", "verified", "failed", "rolled_back"))
                _check(all(type(row.get(k)) is str for k in ("scope", "title", "code", "hash", "result", "app", "symptom")))
                _check(type(row.get("failed")) is bool)
            yield fd, rows
            if write:
                _save(fd, "library.json", data)
        finally:
            os.close(fd)

    @staticmethod
    def _row(rows, key, *allowed):
        _check(type(key) is str and _ID.fullmatch(key) and key in rows)
        row = rows[key]
        _check(row["status"] in allowed)
        return row

    def propose(self, app: str, symptom: str, facts: dict, code: str, title: str) -> str:
        scope = _scope(app, symptom)
        _, names, canonical, digest = _parse(code)
        _check(names <= _facts(facts).keys())
        title = _text(title, 112)
        with self._state(True) as (_, rows):
            _check(len(rows) < _MAX_ENTRIES)
            for item in rows.values():
                if item["scope"] == scope and item["hash"] == digest:
                    if item["failed"] or item["status"] != "rolled_back":
                        raise ValueError("Phương pháp đã có hoặc đã thất bại.")
            key = secrets.token_hex(16)
            _check(key not in rows)
            rows[key] = dict(scope=scope, app=_label(app), symptom=_label(symptom), title=title, code=canonical, hash=digest,
                             status="proposed", result="", failed=False)
        return key

    def review(self, id):
        with self._state() as (_, rows):
            row = self._row(rows, id, "proposed", "pending", "verified", "failed", "rolled_back")
            _check(normalized_hash(row["code"]) == row["hash"])
            return dict(_reply(id, row), app=row["app"], symptom=row["symptom"],
                        code=row["code"], hash=row["hash"])

    def failed(self, app, symptom):
        scope = _scope(app, symptom)
        with self._state() as (_, rows):
            return sorted({row["hash"] for row in rows.values() if row["scope"] == scope and row["failed"]})

    def approve(self, id, facts: dict, *, authorized: bool):
        _authorized(authorized)
        values = _facts(facts)
        with self._state(True) as (fd, rows):
            row = self._row(rows, id, "proposed")
            _save(fd, id+".bak", row)
            row["backup"] = _digest(_pack(row))
            try:
                result = _render(row, values)
            except ValueError:
                row.update(status="failed", failed=True)
            else:
                row.update(status="pending", result=result)
            return _reply(id, row)

    def verify(self, id, success: bool, *, authorized: bool):
        _authorized(authorized)
        _check(type(success) is bool)
        with self._state(True) as (_, rows):
            row = self._row(rows, id, "pending")
            row.update(status="verified" if success else "failed", failed=not success)
            if not success:
                row["result"] = ""
            return _reply(id, row)

    def rollback(self, id, *, authorized: bool):
        _authorized(authorized)
        with self._state(True) as (fd, rows):
            row = self._row(rows, id, "pending", "verified", "failed")
            before = _load(fd, id+".bak")
            _check(row.get("backup") == _digest(_pack(before)) and before.get("status") == "proposed")
            before.update(status="rolled_back", failed=row["failed"])
            rows[id] = before
            return _reply(id, before)

    def recall(self, app, symptom, facts: dict):
        scope = _scope(app, symptom)
        values = _facts(facts)
        result = []
        with self._state() as (_, rows):
            for key, row in rows.items():
                if row["scope"] != scope or row["status"] != "verified" or row["failed"]:
                    continue
                try:
                    recommendation = _render(row, values)
                except ValueError:
                    continue
                # A different branch has never been confirmed by the operator.
                if recommendation == row["result"]:
                    result.append(_reply(key, row))
        return result
