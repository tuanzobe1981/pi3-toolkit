"""Offline tests. All files live in a new per-test temporary directory."""
import concurrent.futures
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from skills import Library, normalized_hash


APP = "printer"
SYMPTOM = "warn paper_out"
FACTS = {"paper_out": True, "count": 3}
CODE = "'Kiểm tra khay giấy.' if paper_out and count >= 2 else 'Kiểm tra đèn báo.'"
TITLE = "Kiểm tra máy in"


class SkillsTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name)/"private"
        self.lib = Library(self.root)

    def add(self, code=CODE, facts=FACTS, title=TITLE):
        return self.lib.propose(APP, SYMPTOM, facts, code, title)

    def start(self, key, facts=FACTS):
        return self.lib.approve(key, facts, authorized=True)

    def recall(self, facts=FACTS):
        return Library(self.root).recall(APP, SYMPTOM, facts)

    def test_review_before_execution_and_recall(self):
        key = self.add()
        self.assertRegex(key, r"^[a-f0-9]{32}$")
        row = self.lib.review(key)
        self.assertEqual((row["app"], row["symptom"], row["title"]), (APP, SYMPTOM, TITLE))
        self.assertEqual(row["hash"], normalized_hash(row["code"]))
        self.assertEqual((row["status"], row["result"]), ("proposed", ""))
        self.assertFalse(self.recall())
        result = self.start(key)
        self.assertEqual((result["status"], result["result"]), ("pending", "Kiểm tra khay giấy."))
        self.assertFalse(self.recall())
        verified = Library(self.root).verify(key, True, authorized=True)
        self.assertEqual(verified["status"], "verified")
        self.assertEqual(self.recall({"paper_out": 1, "count": 6}), [verified])
        self.assertFalse(self.recall({"paper_out": False, "count": 3}))
        self.assertFalse(self.recall({"count": 3}))
        self.assertFalse(self.lib.recall("camera", SYMPTOM, FACTS))
        self.assertFalse(self.lib.recall(APP, "ok", FACTS))

    def test_authorization_and_order(self):
        key = self.add()
        for flag in (0, 1, False, None, "true"):
            for fn, args in ((self.lib.approve, (key, FACTS)), (self.lib.verify, (key, True)), (self.lib.rollback, (key,))):
                with self.assertRaises(PermissionError):
                    fn(*args, authorized=flag)
        with self.assertRaises(ValueError):
            self.lib.verify(key, True, authorized=True)
        self.start(key)
        with self.assertRaises(ValueError):
            self.start(key)
        with self.assertRaises(ValueError):
            self.lib.verify(key, 1, authorized=True)
        self.assertFalse(self.recall())
        for bad in ("../library.json", "0"*32, key[:8], None):
            with self.assertRaises(ValueError):
                self.lib.rollback(bad, authorized=True)

    def test_failed_duplicate_survives_restart_and_rollback(self):
        key = self.add()
        self.start(key)
        rejected = self.lib.verify(key, False, authorized=True)
        self.assertEqual(rejected["status"], "failed")
        self.assertFalse(self.recall())
        alt = '"Kiểm tra khay giấy." if (paper_out and count>=2.0) else "Kiểm tra đèn báo."'
        self.assertEqual(normalized_hash(alt), normalized_hash(CODE))
        for before_undo in (True, False):
            if not before_undo:
                self.lib.rollback(key, authorized=True)
            fresh = Library(self.root)
            self.assertEqual(fresh.failed("Printer", "WARN  PAPER_OUT"), [normalized_hash(CODE)])
            self.assertFalse(fresh.failed("camera", SYMPTOM))
            with self.assertRaises(ValueError):
                fresh.propose("Printer", "WARN  PAPER_OUT", FACTS, alt, "Tên khác")
        self.add(CODE.replace(">= 2", ">= 4"))

    def test_undo_only_one_record(self):
        first, second = self.add(), self.add(CODE.replace(">= 2", "> 0"))
        for key in (first, second):
            self.start(key)
            self.lib.verify(key, True, authorized=True)
        self.assertEqual(len(self.recall()), 2)
        result = Library(self.root).rollback(first, authorized=True)
        self.assertEqual((result["status"], result["result"]), ("rolled_back", ""))
        self.assertEqual([x["id"] for x in self.recall()], [second])
        with self.assertRaises(ValueError):
            self.lib.verify(first, True, authorized=True)

    def test_bad_backup_does_not_erase_record(self):
        key = self.add()
        self.start(key)
        backup = self.root/(key+".bak")
        backup.write_text("{}")
        with self.assertRaises(ValueError):
            self.lib.rollback(key, authorized=True)
        self.assertEqual(self.lib.review(key)["status"], "pending")

    def test_expressions(self):
        for condition in ("count * (3 + 2) / 5 == 3", "0 < count <= 3", "count % 2 == 1",
                          "not (count < -2)", "count // 2 == 1", "(count or 1) == 3",
                          "paper_out or 3 / 0", "count - 1 < 3.5", "+count != 1"):
            with self.subTest(condition=condition):
                key = self.add("'A' if "+condition+" else 'B' if count else 'C'")
                self.assertEqual(self.start(key)["result"], "A")

    def test_bounded_runtime_failure(self):
        for condition in ("count / 0", "count * 1000000000000", "count / 1e-300"):
            code = "'A' if "+condition+" else 'B'"
            key = self.add(code)
            self.assertEqual(self.start(key)["status"], "failed")
            self.assertIn(normalized_hash(code), self.lib.failed(APP, SYMPTOM))

    def test_reject_unsafe_code_even_in_unused_branches(self):
        for bad in ("open('file')", "__import__('os')", "print(1)", "count.real", "count[0]",
                    "(lambda: 1)()", "count ** 2", "[x for x in count]", "count << 8",
                    "f'{count}'", "(n := 3)", "count | 2", "True", "unknown", "1e999",
                    "not "*20+"count", " + ".join(["count"]*160)):
            with self.subTest(value=bad), self.assertRaises(ValueError):
                self.add("'A' if "+bad+" else 'B'")
        for code in ("import os", "count=1", "'nội dung'", "'a' if count else open('file')",
                     CODE+" # private", CODE+"\n", "'a' if count else 'b' "*200):
            with self.assertRaises(ValueError):
                self.add(code)
        self.assertFalse(list(self.root.iterdir()))

    def test_sensitive_values_and_text(self):
        for facts in ({"ssid": 3}, {"count": "3"}, {"count": [1]}, {"count": float("inf")},
                      {"count": float("nan")}, {"count": 10**99}, {"a": None}, {"pin": 1234},
                      {"count": 2, "password": 3}, {"n"+str(i): i for i in range(65)}):
            with self.assertRaises(ValueError):
                self.add("'Có' if count else 'Không'", facts)
        for value in ("sudo reboot", "192.0.2.4", "02:00:00:00:00:AA", "a@b.com", "Mật khẩu",
                      "A\u202eB", "bash -c", "API_KEY", "https://example.org"):
            with self.assertRaises(ValueError):
                self.add(title=value)
            with self.assertRaises(ValueError):
                self.add("'"+value+"' if count else 'A'")
        facts = dict(FACTS, extra=87654321)
        key = self.lib.propose(APP, "192.0.2.4", facts, CODE, TITLE)
        self.start(key, facts)
        for file in self.root.iterdir():
            raw = file.read_text()
            self.assertNotIn("192.0.2.4", raw)
            self.assertNotIn("87654321", raw)
            self.assertEqual(file.stat().st_mode & 0o777, 0o600)

    def test_symlinks_permissions_and_corruption(self):
        key = self.add()
        path = self.root/"library.json"
        target = self.root/"outside"
        path.rename(target)
        path.symlink_to(target)
        with self.assertRaises(OSError):
            self.start(key)
        path.unlink()
        target.rename(path)
        os.chmod(path, 0o644)
        with self.assertRaises(PermissionError):
            self.start(key)
        os.chmod(path, 0o600)
        path.write_text("bad state")
        with self.assertRaises(ValueError):
            self.start(key)
        self.assertEqual(path.read_text(), "bad state")

    def test_failed_atomic_write_keeps_original(self):
        key = self.add()
        with patch("skills.os.replace", side_effect=OSError("disk")):
            with self.assertRaises(OSError):
                self.start(key)
        self.assertEqual(self.lib.review(key)["status"], "proposed")
        self.assertEqual(len(list(self.root.iterdir())), 1)

    def test_concurrent_proposals(self):
        def worker(_):
            try:
                return self.add()
            except ValueError:
                return None
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(sum(bool(k) for k in pool.map(worker, range(12))), 1)


if __name__ == "__main__":
    unittest.main()
