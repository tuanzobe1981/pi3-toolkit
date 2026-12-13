"""No network, real subprocess, credentials, or Actions runner."""
from pathlib import Path
import importlib.util
import subprocess
import unittest
from unittest.mock import patch
import yaml

ROOT = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("probe", ROOT / "probe.py")
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)
GOOD = (b"Raspberry Pi 3 Model B Plus Rev 1.3\x00\nLinux example\n"
        b"active\nactive\nactive\nMem: 1 1\nFilesystem\nexample 1 /\n")


class Offline(unittest.TestCase):
    def test_workflow(self):
        w = yaml.load((ROOT / "pi-status.yml.example").read_text(), Loader=yaml.BaseLoader)
        self.assertEqual(list(w["on"]), ["workflow_dispatch"])
        self.assertEqual(w["permissions"], {})
        job = w["jobs"]["status"]
        for token in ("github.ref_protected == true", "github.ref == 'refs/heads/main'",
                      "github.event.repository.private == true", "github.run_attempt == 1",
                      "github.repository == 'REPLACE_PRIVATE_ORG/REPLACE_PRIVATE_REPO'"):
            self.assertIn(token, job["if"])
        self.assertEqual(job["environment"], "pi3-read-approved")
        self.assertEqual(job["runs-on"]["group"], "pi3-status-only")
        self.assertEqual(len(job["steps"]), 1)
        self.assertEqual(job["steps"][0]["run"], "/usr/local/bin/request-pi3-status")

    @patch.object(p.subprocess, "run")
    def test_deny(self, run):
        for value in (b"", b"status", b"STATUS\nextra", b"STATUS;other", b"STATUS\x00"):
            self.assertEqual(p.probe(value), "DENIED")
        run.assert_not_called()

    @patch.object(p.subprocess, "run")
    def test_one_fixed_read(self, run):
        run.return_value.stdout = GOOD
        self.assertEqual(p.probe(b"STATUS\n"), "HEALTHY")
        run.assert_called_once()
        args = run.call_args.args[0]
        self.assertEqual(args[-3:], ("24025", "pi3-status@127.0.0.1", p.COMMAND))
        self.assertIn("-oStrictHostKeyChecking=yes", args)
        self.assertFalse(run.call_args.kwargs["shell"])

    @patch.object(p.subprocess, "run")
    def test_wrong_target_or_service(self, run):
        for sample in (b"", GOOD.replace(b"Plus", b"Other"), GOOD.replace(b"active", b"inactive")):
            run.return_value.stdout = sample
            self.assertEqual(p.probe(b"STATUS\n"), "INVALID")

    @patch.object(p.subprocess, "run", side_effect=subprocess.TimeoutExpired("ssh", 12))
    def test_timeout(self, run):
        self.assertEqual(p.probe(b"STATUS\n"), "UNAVAILABLE")


if __name__ == "__main__":
    unittest.main(verbosity=2)
