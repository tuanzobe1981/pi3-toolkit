"""Installation tests in an isolated temporary tree. No system administration."""
from contextlib import ExitStack, redirect_stderr, redirect_stdout
import io
import os
from pathlib import Path
import shutil
import stat
import tempfile
import unittest
from unittest.mock import patch

import install as ai


class InstallerTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        base = self.base = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.ids = (os.geteuid(), os.getegid())
        layout = dict(SOURCE=base/"stage", APP=base/"opt/pi3ai", CFG=base/"etc/pi3ai",
                      RUN=base/"run/pi3ai", DATA=base/"var/lib/pi3ai",
                      UNITFILE=base/"etc/systemd/system/pi3ai.service", ROOT=self.ids)
        for key, value in layout.items():
            stack.enter_context(patch.object(ai, key, value))
            if isinstance(value, Path):
                value.parent.mkdir(parents=True, exist_ok=True)
        (ai.SOURCE/"ai").mkdir(parents=True)
        self.lines = []
        for name in (*ai.FILES, ai.UNIT, "install.py"):
            data = ("fixture "+name).encode()
            path = ai.SOURCE/"ai"/name
            path.write_bytes(data)
            self.lines.append(ai.sha(data)+"  ai/"+name+"\n")
        manifest = "".join(self.lines).encode()
        (ai.SOURCE/"SHA256SUMS").write_bytes(manifest)
        self.pin = ai.sha(manifest)
        self.created = self.active = self.enabled = self.dropins = self.broken = False
        self.calls = []
        stack.enter_context(patch.object(ai, "check_pi"))
        stack.enter_context(patch.object(ai, "account", side_effect=lambda: self.ids if self.created else None))
        stack.enter_context(patch.object(ai, "trusted_dir", side_effect=self.trusted))
        stack.enter_context(patch.object(ai, "command", side_effect=self.simulate))
        original_stat = Path.lstat
        def simulate_socket(path):
            st = original_stat(path)
            if path != ai.RUN/"control.sock":
                return st
            fields = list(st)
            fields[stat.ST_MODE] = stat.S_IFSOCK | stat.S_IMODE(st.st_mode)
            return os.stat_result(fields)
        stack.enter_context(patch.object(Path, "lstat", simulate_socket))
        stack.enter_context(patch.object(ai.time, "sleep"))
        stack.enter_context(patch.object(ai.subprocess, "run", side_effect=AssertionError("No subprocess")))

    def trusted(self, directory):
        self.assertTrue(directory.is_relative_to(self.base))
        for path in (directory, *directory.parents):
            if path == self.base:
                return
            self.assertTrue(stat.S_ISDIR(path.lstat().st_mode) and not path.lstat().st_mode & 0o022)

    def simulate(self, *args, **kwargs):
        self.calls.append(args)
        if args[0] == "/usr/sbin/useradd":
            self.assertEqual(args[-1], "pi3ai")
            self.assertIn("--system", args)
            self.assertIn("/usr/sbin/nologin", args)
            self.assertFalse(self.created)
            self.created = True
            return ""
        self.assertEqual(args[0], ai.CTL)
        if args[1] == "show":
            self.assertEqual(args[2], ai.UNIT)
            if not ai.UNITFILE.exists():
                return "LoadState=not-found\nActiveState=inactive"
            return "\n".join(("LoadState=loaded", "NeedDaemonReload=no",
                              "FragmentPath="+str(ai.UNITFILE),
                              "DropInPaths="+("other" if self.dropins else ""),
                              "ActiveState="+("active" if self.active else "inactive"),
                              "UnitFileState="+("enabled" if self.enabled else "disabled")))
        if args[1] == "daemon-reload":
            return ""
        self.assertEqual(args[2:], ("--now", ai.UNIT))
        if args[1] == "enable":
            self.active = self.enabled = True
            ai.RUN.mkdir(mode=0o700)
            ai.DATA.mkdir(mode=0o700, exist_ok=True)
            if not self.broken:
                state = ai.RUN/"state"
                state.write_bytes(b"synthetic")
                state.chmod(0o600)
                # Simulate socket metadata without opening a socket.
                (ai.RUN/"control.sock").touch(mode=0o600)
        else:
            self.assertEqual(args[1], "disable")
            self.active = self.enabled = False
            if ai.RUN.exists():
                shutil.rmtree(ai.RUN)
        return ""

    def run_action(self, action):
        return ai.execute(action, self.pin)

    def test_plan_is_read_only_and_pinned(self):
        self.assertIn("PLAN OK", self.run_action("plan"))
        self.assertTrue(all(args[1] == "show" for args in self.calls))
        self.assertFalse(self.created or ai.APP.exists() or ai.CFG.exists())
        with self.assertRaises(ai.Refused):
            ai.execute("apply", "0"*64)
        with patch.object(ai, "check_pi", side_effect=ai.Refused("board")):
            with self.assertRaises(ai.Refused):
                self.run_action("apply")
        self.assertFalse(self.created)

    def test_source_guard(self):
        path = ai.SOURCE/"ai/skills.py"
        path.chmod(0o666)
        with self.assertRaises(ai.Refused):
            self.run_action("apply")
        path.chmod(0o644)
        path.write_bytes(b"wrong")
        with self.assertRaises(ai.Refused):
            self.run_action("apply")
        path.unlink()
        path.symlink_to("service.py")
        with self.assertRaises(OSError):
            self.run_action("apply")
        self.assertFalse(self.created)

    def test_preexisting_paths(self):
        for path in (ai.APP, ai.DATA, ai.RUN, ai.CFG, ai.UNITFILE):
            with self.subTest(path=path.name):
                path.write_bytes(b"keep")
                with self.assertRaises(ai.Refused):
                    self.run_action("apply")
                self.assertEqual(path.read_bytes(), b"keep")
                path.unlink()
        self.assertFalse(self.created)

    def test_install_rollback_reapply(self):
        self.run_action("apply")
        self.assertTrue(self.active and self.enabled)
        self.assertEqual({p.name for p in ai.APP.iterdir()}, set(ai.FILES))
        self.assertEqual(stat.S_IMODE(ai.CFG.stat().st_mode), 0o750)
        with self.assertRaises(ai.Refused):
            self.run_action("apply")
        (ai.DATA/"skills").write_bytes(b"preserve")
        self.run_action("rollback")
        self.assertFalse(self.active or self.enabled or ai.APP.exists() or ai.UNITFILE.exists())
        self.assertEqual((ai.DATA/"skills").read_bytes(), b"preserve")
        self.assertTrue(self.created)
        self.run_action("apply")
        self.assertTrue(self.active)
        self.assertEqual((ai.DATA/"skills").read_bytes(), b"preserve")

    def test_failed_health_verification_unwinds(self):
        self.broken = True
        with self.assertRaises(ai.Refused):
            self.run_action("apply")
        self.assertFalse(self.active or self.enabled or ai.APP.exists() or ai.UNITFILE.exists())
        self.assertTrue(ai.CFG.exists() and ai.DATA.exists())

    def test_unrelated_changes_abort_before_stop(self):
        self.run_action("apply")
        self.dropins = True
        with self.assertRaises(ai.Refused):
            self.run_action("rollback")
        self.dropins = False
        (ai.APP/"skills.py").write_bytes(b"local edit")
        with self.assertRaises(ai.Refused):
            self.run_action("rollback")
        self.assertTrue(self.active and ai.UNITFILE.exists())
        self.assertEqual((ai.APP/"skills.py").read_bytes(), b"local edit")

    def test_no_key_in_args_or_output(self):
        fake = "sk-"+"dummy"*6
        output = io.StringIO()
        with redirect_stderr(output), redirect_stdout(output), self.assertRaises(SystemExit):
            ai.main(["set-key", "--manifest-sha256", self.pin, "--key", fake])
        self.assertNotIn(fake, output.getvalue())

    def test_interactive_key(self):
        self.run_action("apply")
        fake = "sk-"+"synthetic"*5
        path = ai.CFG/"openai.key"
        with patch.object(ai.sys.stdin, "isatty", return_value=False), self.assertRaises(ai.Refused):
            self.run_action("set-key")
        with patch.object(ai.sys.stdin, "isatty", return_value=True), patch.object(ai.sys.stderr, "isatty", return_value=True):
            with patch.object(ai.getpass, "getpass", side_effect=[fake, fake+"1"]), self.assertRaises(ai.Refused):
                self.run_action("set-key")
            self.assertFalse(path.exists())
            with patch.object(ai.getpass, "getpass", side_effect=[fake, fake]):
                self.assertNotIn(fake, self.run_action("set-key"))
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o640)
            first = path.stat().st_ino
            with patch.object(ai.getpass, "getpass", return_value=""), self.assertRaises(ai.Refused):
                self.run_action("set-key")
            self.assertEqual(first, path.stat().st_ino)
            with patch.object(ai.getpass, "getpass", side_effect=["THAY", fake+"2", fake+"2"]):
                self.run_action("set-key")
            self.assertNotEqual(first, path.stat().st_ino)

    def provision(self, path):
        with path.open("rb") as stream, patch.object(ai.sys, "stdin", stream):
            return self.run_action("provision")

    def test_private_provision_and_idempotency(self):
        self.run_action("apply")
        source = self.base/"fixture"
        source.write_bytes(b"sk-"+b"synthetic"*6+b"\n")
        source.chmod(0o600)
        target = ai.CFG/"openai.key"
        self.assertNotIn("synthetic", self.provision(source))
        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o640)
        inode = target.stat().st_ino
        self.provision(source)
        source.write_bytes(b"sk-"+b"alternate"*4)
        with self.assertRaises(ai.Refused):
            self.provision(source)
        self.run_action("rollback")
        self.assertEqual(inode, target.stat().st_ino)

    def test_insecure_input_rejected(self):
        self.run_action("apply")
        source = self.base/"fixture"
        for raw in (b"plain", b"\n", b"sk-"+b"1"*1022, b"sk-"+b"test"*6+b"\nextra"):
            source.write_bytes(raw)
            source.chmod(0o600)
            with self.assertRaises(ai.Refused):
                self.provision(source)
        source.write_bytes(b"sk-"+b"synthetic"*5)
        source.chmod(0o644)
        with self.assertRaises(ai.Refused):
            self.provision(source)
        source.chmod(0o600)
        os.link(source, self.base/"extra")
        with self.assertRaises(ai.Refused):
            self.provision(source)
        r, w = os.pipe()
        os.close(w)
        with os.fdopen(r, "rb") as stream, patch.object(ai.sys, "stdin", stream), self.assertRaises(ai.Refused):
            self.run_action("provision")
        self.assertFalse((ai.CFG/"openai.key").exists())


if __name__ == "__main__":
    unittest.main()
