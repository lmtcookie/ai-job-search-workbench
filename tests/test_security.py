"""Security and robustness: symlinks, locking, validation, atomicity."""
import hashlib
import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import export_views
from common import make_job, run, write_registry


def snapshot_for(reg, jobs):
    digest = hashlib.sha256(Path(reg).read_bytes()).hexdigest()
    return {"schema": export_views.SCHEMA, "mode": "live", "complete": True,
            "source_sha256": digest, "source_job_ids": [j["id"] for j in jobs],
            "jobs": jobs, "follows": [], "reviews": []}


class ValidationTest(unittest.TestCase):
    def setUp(self):
        self.jobs = [make_job(1)]

    def check(self, **overrides):
        job = dict(self.jobs[0])
        job.update(overrides)
        snap = {"schema": export_views.SCHEMA, "mode": "demo", "complete": True,
                "jobs": [job], "source_job_ids": [job["id"]], "follows": [], "reviews": []}
        import datetime
        return export_views.validate(snap, datetime.date.today())

    def test_duplicate_job_id_rejected(self):
        snap = {"schema": export_views.SCHEMA, "mode": "demo", "complete": True,
                "jobs": [make_job(1), make_job(1)], "source_job_ids": ["J0001"],
                "follows": [], "reviews": []}
        import datetime
        with self.assertRaises(ValueError):
            export_views.validate(snap, datetime.date.today())

    def test_duplicate_platform_key_rejected(self):
        import datetime
        jobs = [make_job(1, platform_keys=["示例平台:1"]), make_job(2, platform_keys=["示例平台:1"])]
        snap = {"schema": export_views.SCHEMA, "mode": "demo", "complete": True,
                "jobs": jobs, "source_job_ids": ["J0001", "J0002"], "follows": [], "reviews": []}
        with self.assertRaises(ValueError):
            export_views.validate(snap, datetime.date.today())

    def test_bad_id_format_rejected(self):
        with self.assertRaises(ValueError):
            self.check(id="X0001")

    def test_invalid_date_rejected(self):
        with self.assertRaises(ValueError):
            self.check(open_checked="2026-13-01")

    def test_invalid_enum_rejected(self):
        with self.assertRaises(ValueError):
            self.check(grade="S")

    def test_null_byte_rejected(self):
        with self.assertRaises(ValueError):
            self.check(title="合成\x00标题")

    def test_oversized_text_rejected(self):
        with self.assertRaises(ValueError):
            self.check(title="长" * 33000)

    def test_non_http_url_rejected(self):
        with self.assertRaises(ValueError):
            self.check(url="file:///C:/secret.txt")

    def test_untrusted_demo_mode_with_registry_rejected(self):
        import datetime
        reg = Path(tempfile.mkdtemp()) / "registry.md"
        reg.write_bytes(b"x")
        snap = {"schema": export_views.SCHEMA, "mode": "demo", "complete": True,
                "jobs": [], "source_job_ids": [], "follows": [], "reviews": []}
        with self.assertRaises(ValueError):
            export_views.validate(snap, datetime.date.today(), registry=reg)


class SourceChangeTest(unittest.TestCase):
    def test_changed_ledger_keeps_old_workbook(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "ws"
            run("init", ws)
            jobs = [make_job(1)]
            reg = write_registry(ws, jobs)
            snap = snapshot_for(reg, jobs)
            real_digest = snap["source_sha256"]
            with mock.patch.object(export_views, "sha", side_effect=[real_digest, "0" * 64]):
                with self.assertRaises(ValueError):
                    export_views.export(snap, registry=reg, fmt="csv")
            self.assertEqual(list((reg.parent / "views").glob(".jobview-*")), [])


class LockTest(unittest.TestCase):
    def test_active_lock_blocks_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "ws"
            run("init", ws)
            write_registry(ws, [make_job(1)])
            lock = ws / "job-search-data" / ".workbench.lock"
            lock.write_text("99999", encoding="ascii")
            r = run("export", ws, "--format", "csv", "--lock-timeout", "0")
            self.assertEqual(r.returncode, 1)
            self.assertIn("占用", r.stderr)
            self.assertTrue(lock.exists())

    def test_stale_lock_is_recovered(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "ws"
            run("init", ws)
            write_registry(ws, [make_job(1)])
            lock = ws / "job-search-data" / ".workbench.lock"
            lock.write_text("99999", encoding="ascii")
            old = 1_600_000_000
            os.utime(lock, (old, old))
            r = run("export", ws, "--format", "csv", "--lock-timeout", "2")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertFalse(lock.exists())


class SymlinkTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _symlink(self, target, link):
        try:
            os.symlink(str(target), str(link), target_is_directory=True)
            return True
        except (OSError, NotImplementedError):
            return False

    def test_symlinked_data_dir_is_rejected(self):
        outside = self.root / "outside"
        outside.mkdir()
        ws = self.root / "ws"
        ws.mkdir()
        if not self._symlink(outside, ws / "job-search-data"):
            self.skipTest("symlinks unavailable")
        r = run("init", ws)
        self.assertEqual(r.returncode, 1)
        self.assertIn("符号链接", r.stderr)

    @unittest.skipIf(os.name == "nt", "symlink creation needs privileges on Windows")
    def test_symlinked_views_dir_is_rejected(self):
        outside = self.root / "outside"
        outside.mkdir()
        ws = self.root / "ws"
        run("init", ws)
        views = ws / "job-search-data" / "views"
        views.rmdir()
        if not self._symlink(outside, views):
            self.skipTest("symlinks unavailable")
        write_registry(ws, [make_job(1)])
        r = run("export", ws, "--format", "csv")
        self.assertEqual(r.returncode, 1)
        self.assertIn("views", r.stderr)


class LedgerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ws = Path(self.tmp.name) / "ws"

    def tearDown(self):
        self.tmp.cleanup()

    def test_no_json_block(self):
        write_registry(self.ws, raw="# 空账本\n")
        r = run("check", self.ws)
        self.assertEqual(r.returncode, 1)
        self.assertIn("JSON", r.stderr)

    def test_two_json_blocks(self):
        write_registry(self.ws, raw="```json\n{\"jobs\":[]}\n```\n```json\n{\"jobs\":[]}\n```\n")
        r = run("check", self.ws)
        self.assertEqual(r.returncode, 1)

    def test_broken_json_reports_without_writing(self):
        write_registry(self.ws, raw="```json\n{not json}\n```\n")
        reg = self.ws / "job-search-data" / "registry.md"
        before = reg.read_bytes()
        r = run("export", self.ws, "--format", "csv")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(reg.read_bytes(), before)

    def test_missing_array_field(self):
        write_registry(self.ws, raw="```json\n{\"jobs\": [], \"follows\": []}\n```\n")
        r = run("check", self.ws)
        self.assertEqual(r.returncode, 1)
        self.assertIn("reviews", r.stderr)


@unittest.skipIf(os.name == "nt", "POSIX permission test")
class PermissionTest(unittest.TestCase):
    def test_readonly_views_dir_reports_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "ws"
            run("init", ws)
            write_registry(ws, [make_job(1)])
            views = ws / "job-search-data" / "views"
            os.chmod(views, stat.S_IREAD | stat.S_IEXEC)
            try:
                if os.access(views, os.W_OK):
                    self.skipTest("running with elevated privileges")
                r = run("export", ws, "--format", "csv")
                self.assertEqual(r.returncode, 1)
                self.assertTrue(r.stderr.strip())
            finally:
                os.chmod(views, stat.S_IRWXU)


if __name__ == "__main__":
    unittest.main()
