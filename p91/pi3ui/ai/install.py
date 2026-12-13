#!/usr/bin/env python3
"""First installation of the separate, unprivileged Pi AI service."""
import argparse
import fcntl
import getpass
import grp
import hashlib
import hmac
import json
import os
from pathlib import Path
import pwd
import re
import stat
import struct
import subprocess
import sys
import tempfile
import time
import warnings

SOURCE = Path(__file__).absolute().parents[1]
APP = Path("/opt/pi3ai")
CFG = Path("/etc/pi3ai")
DATA = Path("/var/lib/pi3ai")
RUN = Path("/run/pi3ai")
NAME = "pi3ai"
UNIT = "pi3ai.service"
UNITFILE = Path("/etc/systemd/system") / UNIT
FILES = ("service.py", "core.py", "skills.py", "provider.py")
ROOT = (0, 0)
CTL = "/usr/bin/systemctl"
HEX = re.compile("[0-9a-f]{64}")
RECEIPT = "install.json"


class Refused(Exception):
    pass


def require(condition, reason):
    if not condition:
        raise Refused(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def command(*args, allowed=(0,)):
    result = subprocess.run(args, cwd="/", timeout=40, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            env={"LC_ALL": "C", "PATH": "/usr/sbin:/usr/bin:/sbin:/bin",
                                 "SYSTEMD_PAGER": "cat"})
    require(result.returncode in allowed, "Lệnh quản trị không thành công.")
    return result.stdout.decode().strip()


def check_pi():
    require(os.geteuid() == 0, "Cần quyền quản trị.")
    mid = Path("/etc/machine-id").read_text().strip().lower()
    require(sha(("pi3ui:"+mid).encode())[:16] == "55f0c641ababe2b3", "Sai máy đích.")
    model = Path("/proc/device-tree/model").read_text().rstrip("\0\n ")
    require(model == "Raspberry Pi 3 Model B Plus Rev 1.3", "Sai bo mạch.")
    require(struct.calcsize("P") == 4 and sys.byteorder == "little" and
            command("/usr/bin/dpkg", "--print-architecture") == "armhf", "Cần hệ điều hành armhf.")


def exists(path):
    return os.path.lexists(path)


def trusted_dir(path):
    for directory in (path, *path.parents):
        st = directory.lstat()
        require(stat.S_ISDIR(st.st_mode) and st.st_uid == ROOT[0] and not st.st_mode & 0o022,
                "Đường dẫn hệ thống thiếu an toàn.")


def metadata(st, owner=None, mode=None):
    require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and not st.st_mode & 0o022 and
            0 < st.st_size <= 1048576, "Tệp không hợp lệ hoặc cho phép nhóm ghi.")
    if owner is not None:
        require((st.st_uid, st.st_gid) == owner and stat.S_IMODE(st.st_mode) == mode,
                "Sai chủ sở hữu hoặc quyền tệp.")


def read(path, owner=None, mode=None):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        st = os.fstat(stream.fileno())
        metadata(st, owner, mode)
        data = stream.read(1048577)
        require(len(data) == st.st_size, "Tệp thay đổi khi đọc.")
        return data


def stage(pin):
    require(HEX.fullmatch(pin or ""), "Cần SHA-256 của SHA256SUMS.")
    for folder in (SOURCE, SOURCE/"ai"):
        st = folder.lstat()
        require(folder.resolve(strict=True) == folder and stat.S_ISDIR(st.st_mode) and not st.st_mode & 0o022,
                "Thư mục gói không an toàn.")
    manifest = read(SOURCE/"SHA256SUMS")
    require(sha(manifest) == pin, "Sai SHA-256 của SHA256SUMS.")
    entries = {}
    for line in manifest.decode().splitlines():
        digest, sep, name = line.partition("  ")
        require(HEX.fullmatch(digest) and sep and name not in entries and
                all(p not in ("", ".", "..") for p in name.split("/")), "Danh mục gói không hợp lệ.")
        entries[name] = digest
    files = {}
    for name in (*FILES, UNIT, "install.py"):
        data = read(SOURCE/"ai"/name)
        require(sha(data) == entries.get("ai/"+name), "Sai nội dung gói AI.")
        if name != "install.py":
            files[name] = data
    return files


def sync(path):
    fd = os.open(path, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic(path, data, owner, mode, *, replace=False):
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=".pi3ai-")
    try:
        with os.fdopen(fd, "wb") as stream:
            os.fchown(fd, *owner)
            os.fchmod(fd, mode)
            stream.write(data)
            stream.flush()
            os.fsync(fd)
        if replace:
            os.replace(name, path)
        else:
            os.link(name, path)
            os.unlink(name)
        sync(path.parent)
    finally:
        Path(name).unlink(missing_ok=True)


def account():
    try:
        user = pwd.getpwnam(NAME)
    except KeyError:
        user = None
    try:
        group = grp.getgrnam(NAME)
    except KeyError:
        group = None
    if user is None and group is None:
        return None
    require(user and group and 0 < user.pw_uid < 1000 and 0 < user.pw_gid < 1000 and
            user.pw_gid == group.gr_gid and user.pw_shell == "/usr/sbin/nologin" and
            user.pw_dir == str(DATA) and not set(group.gr_mem)-{NAME} and
            set(os.getgrouplist(NAME, user.pw_gid)) == {user.pw_gid} and
            all(u.pw_name == NAME for u in pwd.getpwall() if u.pw_gid == group.gr_gid),
            "Tên tài khoản hoặc nhóm đã được dùng.")
    return (user.pw_uid, user.pw_gid)


def info():
    props = "LoadState,FragmentPath,DropInPaths,ActiveState,UnitFileState,NeedDaemonReload"
    output = command(CTL, "show", UNIT, "--property="+props, allowed=(0, 4))
    return dict(line.split("=", 1) for line in output.splitlines() if "=" in line)


def verify_unit(state):
    require(state.get("LoadState") == "loaded" and state.get("FragmentPath") == str(UNITFILE)
            and not state.get("DropInPaths") and state.get("NeedDaemonReload") == "no",
            "Cấu hình dịch vụ không khớp.")


def target(name):
    return UNITFILE if name == UNIT else APP/name


def receipt(pin, ids, phase):
    return {"manifest": pin, "uid": ids[0], "gid": ids[1], "phase": phase}


def mark(pin, ids, phase, replace=True):
    doc = json.dumps(receipt(pin, ids, phase), sort_keys=True).encode()
    atomic(CFG/RECEIPT, doc, ROOT, 0o600, replace=replace)


def owned(pin, ids, phases):
    require(ids and exists(CFG), "Không có bản cài AI phù hợp.")
    trusted_dir(CFG)
    st = CFG.lstat()
    require(st.st_gid == ids[1] and stat.S_IMODE(st.st_mode) == 0o750, "Sai quyền thư mục khóa.")
    record = json.loads(read(CFG/RECEIPT, ROOT, 0o600))
    require(any(record == receipt(pin, ids, phase) for phase in phases), "Biên nhận bản cài không khớp.")
    return record["phase"]


def verify_files(files, partial=False):
    if not partial or exists(APP):
        trusted_dir(APP)
        require(not set(p.name for p in APP.iterdir())-set(FILES), "Có tệp lạ trong thư mục dịch vụ.")
    for name, data in files.items():
        path = target(name)
        if partial and not exists(path):
            continue
        require(read(path, ROOT, 0o644) == data, "Tệp AI đã thay đổi, giữ nguyên bản cài.")


def preflight(pin):
    ids = account()
    if ids or exists(CFG):
        owned(pin, ids, ("rolled_back",))
        if exists(DATA):
            st = DATA.lstat()
            require(stat.S_ISDIR(st.st_mode) and (st.st_uid, st.st_gid) == ids and
                    not st.st_mode & 0o077, "Kho cũ không thuộc riêng dịch vụ.")
    else:
        require(not exists(DATA), "Đã có dữ liệu mang tên dịch vụ.")
    wants = UNITFILE.parent/"multi-user.target.wants"/UNIT
    for path in (APP, UNITFILE, UNITFILE.parent/(UNIT+".d"), RUN, wants):
        require(not exists(path), "Đã có đường dẫn dành cho dịch vụ AI.")
    state = info()
    require(state.get("LoadState") == "not-found" and state.get("ActiveState") == "inactive"
            and not state.get("FragmentPath") and not state.get("DropInPaths"),
            "Đã có dịch vụ AI cùng tên.")
    return ids


def wait_ready(ids):
    for _ in range(24):
        state = info()
        verify_unit(state)
        if state.get("ActiveState") == "active" and state.get("UnitFileState") == "enabled":
            try:
                directory, data, sock = [p.lstat() for p in (RUN, RUN/"state", RUN/"control.sock")]
            except FileNotFoundError:
                pass
            else:
                require(stat.S_ISDIR(directory.st_mode) and stat.S_ISREG(data.st_mode)
                        and 0 < data.st_size <= 1048576 and data.st_nlink == 1
                        and stat.S_ISSOCK(sock.st_mode) and sock.st_nlink == 1
                        and all(s.st_uid == ids[0] and not s.st_mode & 0o077 for s in (directory, data, sock)),
                        "Sai quyền hoặc định dạng dữ liệu chạy.")
                return
        time.sleep(0.25)
    raise Refused("Dịch vụ AI chưa sẵn sàng.")


def rollback(pin, files):
    ids = account()
    phase = owned(pin, ids, ("installed", "installing", "removing"))
    verify_files(files, partial=phase != "installed")
    state = info()
    if state.get("LoadState") == "loaded":
        require(exists(UNITFILE), "Thiếu tệp dịch vụ.")
        verify_unit(state)
        command(CTL, "disable", "--now", UNIT)
        state = info()
        require(state.get("ActiveState") == "inactive" and state.get("UnitFileState") == "disabled",
                "Dịch vụ chưa được tắt hoàn toàn.")
    else:
        require(phase != "installed" and state.get("LoadState") == "not-found"
                and state.get("ActiveState") == "inactive", "Không thể xác định dịch vụ AI.")
    mark(pin, ids, "removing")
    verify_files(files, partial=True)
    for name in files:
        path = target(name)
        if exists(path):
            require(read(path, ROOT, 0o644) == files[name], "Tệp AI đã thay đổi.")
            path.unlink()
    if exists(APP):
        APP.rmdir()
    sync(APP.parent)
    sync(UNITFILE.parent)
    command(CTL, "daemon-reload")
    mark(pin, ids, "rolled_back")


def install(pin, files, ids):
    fresh = ids is None
    if fresh:
        command("/usr/sbin/useradd", "--system", "--user-group", "--no-create-home", "--no-log-init",
                "--home-dir", str(DATA), "--shell", "/usr/sbin/nologin", NAME)
        ids = account()
        require(ids, "Chưa tạo được tài khoản riêng.")
        CFG.mkdir(mode=0o700)
        os.chown(CFG, ROOT[0], ids[1])
        CFG.chmod(0o750)
    mark(pin, ids, "installing", replace=not fresh)
    try:
        APP.mkdir(mode=0o755)
        APP.chmod(0o755)
        for name, data in files.items():
            atomic(target(name), data, ROOT, 0o644)
        verify_files(files)
        command(CTL, "daemon-reload")
        verify_unit(info())
        command(CTL, "enable", "--now", UNIT)
        wait_ready(ids)
        mark(pin, ids, "installed")
    except BaseException:
        try:
            rollback(pin, files)
        except Exception:
            raise Refused("Cài đặt dở dang. Kiểm tra dịch vụ rồi dùng rollback cùng gói.") from None
        raise


def _key(raw):
    key = raw.removesuffix(b"\n").removesuffix(b"\r")
    require(re.fullmatch(rb"sk-[a-zA-Z0-9._~+/-]{8,997}={0,2}", key), "Định dạng khóa không hợp lệ.")
    return key


def provision(pin, files):
    ids = account()
    owned(pin, ids, ("installed",))
    verify_files(files)
    verify_unit(info())
    fd = sys.stdin.fileno()
    st = os.fstat(fd)
    caller = os.environ.get("SUDO_UID", "")
    permitted = {ROOT[0]}
    if re.fullmatch(r"[0-9]{1,10}", caller):
        permitted.add(int(caller))
    require(stat.S_ISREG(st.st_mode) and stat.S_IMODE(st.st_mode) == 0o600 and
            st.st_nlink == 1 and st.st_uid in permitted and 0 < st.st_size <= 1024
            and os.lseek(fd, 0, os.SEEK_CUR) == 0, "Cần tệp đầu vào riêng tư 0600 của quản trị viên.")
    raw = os.read(fd, 1025)
    require(len(raw) == st.st_size and st.st_ctime_ns == os.fstat(fd).st_ctime_ns,
            "Tệp đầu vào đã thay đổi.")
    key = _key(raw)
    path = CFG/"openai.key"
    owner = (ROOT[0], ids[1])
    if exists(path):
        previous = _key(read(path, owner, 0o640))
        require(hmac.compare_digest(key, previous), "Đã có khóa khác. Giữ nguyên khóa đang dùng.")
        return
    atomic(path, key+b"\n", owner, 0o640)


def set_key(pin, files):
    ids = account()
    owned(pin, ids, ("installed",))
    verify_files(files)
    verify_unit(info())
    require(sys.stdin.isatty() and sys.stderr.isatty(), "Cần phiên quản trị tương tác có TTY.")
    path = CFG/"openai.key"
    previous = path.lstat() if exists(path) else None
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        if previous:
            metadata(previous, (ROOT[0], ids[1]), 0o640)
            require(getpass.getpass("Đã có khóa. Gõ THAY để thay khóa: ") == "THAY", "Giữ nguyên khóa.")
        key = getpass.getpass("Nhập khóa OpenAI, ký tự được ẩn: ")
        require(re.fullmatch(r"sk-[a-zA-Z0-9._~+/-]{8,997}={0,2}", key), "Định dạng khóa không hợp lệ.")
        confirm = getpass.getpass("Nhập lại khóa: ")
        require(confirm.isascii() and hmac.compare_digest(key, confirm), "Hai lần nhập khác nhau.")
        if previous:
            current = path.lstat()
            require(os.path.samestat(previous, current) and previous.st_ctime_ns == current.st_ctime_ns,
                    "Khóa thay đổi trong khi nhập.")
        atomic(path, (key+"\n").encode("ascii"), (ROOT[0], ids[1]), 0o640, replace=bool(previous))


def execute(action, pin):
    check_pi()
    files = stage(pin)
    for path in (APP.parent, UNITFILE.parent, CFG.parent, DATA.parent, RUN.parent):
        trusted_dir(path)
    lock = os.open(APP.parent, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if action in ("plan", "apply"):
            ids = preflight(pin)
            if action == "plan":
                return "PLAN OK · cài dịch vụ pi3ai riêng, chưa ghi dữ liệu."
            install(pin, files, ids)
            return "Đã cài pi3ai, kiểm tra trạng thái, tệp và socket cục bộ."
        if action == "rollback":
            rollback(pin, files)
            return "Đã gỡ riêng dịch vụ AI. Giữ nguyên tài khoản, khóa và kho kỹ năng."
        if action == "provision":
            provision(pin, files)
            return "Khóa OpenAI đã sẵn sàng trên Pi. Chưa kiểm tra hạn mức hay quyền truy cập."
        require(action == "set-key", "Thao tác không hợp lệ.")
        set_key(pin, files)
        return "Đã lưu khóa OpenAI. Chưa kiểm tra hạn mức hay quyền truy cập."
    finally:
        os.close(lock)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Sai tham số. Dùng --help. Không truyền khóa trên dòng lệnh.\n")


def main(argv=None):
    parser = Parser(allow_abbrev=False)
    parser.add_argument("action", choices=("plan", "apply", "rollback", "set-key", "provision"))
    parser.add_argument("--manifest-sha256", required=True)
    args = parser.parse_args(argv)
    print(execute(args.action, args.manifest_sha256))


if __name__ == "__main__":
    try:
        main()
    except Refused as exc:
        sys.exit("DỪNG · "+str(exc))
    except (EOFError, KeyboardInterrupt, getpass.GetPassWarning, OSError, ValueError, subprocess.SubprocessError):
        sys.exit("DỪNG · kiểm tra quyền, tệp nguồn, dịch vụ và phiên quản trị.")
