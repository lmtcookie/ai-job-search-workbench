"""Security and robustness: reparse points, locking, validation, atomicity."""
import hashlib
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

from common import SCRIPT, make_job, run, write_registry  # noqa: E402  (also extends sys.path)

import export_views

HOLD_LOCK = r"""
import sys, time
sys.path.insert(0, sys.argv[2])
from pathlib import Path
import workbench
lock = workbench.WorkspaceLock(Path(sys.argv[1]), timeout=5)
lock.__enter__()
print("LOCKED", flush=True)
time.sleep(float(sys.argv[3]))
"""


def snapshot_for(reg, jobs):
    digest = hashlib.sha256(Path(reg).read_bytes()).hexdigest()
    return {"schema": export_views.SCHEMA, "mode": "live", "complete": True,
            "source_sha256": digest, "source_job_ids": [j["id"] for j in jobs],
            "jobs": jobs, "follows": [], "reviews": []}


def make_dir_link(target, link):
    """Create a symlink, falling back to a Windows junction (no admin needed)."""
    try:
        os.symlink(str(target), str(link), target_is_directory=True)
        return "symlink"
    except (OSError, NotImplementedError):
        pass
    if os.name == "nt":
        proc = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if proc.returncode == 0:
            return "junction"
    return None


def make_file_link(target, link):
    try:
        os.symlink(str(target), str(link))
        return "symlink"
    except (OSError, NotImplementedError):
        return None


class ValidationTest(unittest.TestCase):
    def setUp(self):
        self.job = make_job(1)

    def check(self, **overrides):
        job = dict(self.job)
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
        tmp = tempfile.mkdtemp()
        reg = Path(tmp) / "registry.md"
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
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ws = Path(self.tmp.name) / "ws"
        run("init", self.ws)
        write_registry(self.ws, [make_job(1)])
        self.lock = self.ws / "job-search-data" / ".workbench.lock"

    def tearDown(self):
        self.tmp.cleanup()

    def _hold(self, seconds=20):
        proc = subprocess.Popen([sys.executable, "-c", HOLD_LOCK, str(self.ws / "job-search-data"),
                                 str(SCRIPT.parent), str(seconds)],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        line = proc.stdout.readline()
        self.assertIn("LOCKED", line)
        return proc

    def test_live_lock_blocks_export(self):
        proc = self._hold()
        try:
            r = run("export", self.ws, "--format", "csv", "--lock-timeout", "1")
            self.assertEqual(r.returncode, 1)
            self.assertIn("占用", r.stderr)
        finally:
            proc.kill()
            proc.wait(timeout=10)

    def test_long_running_lock_survives_old_mtime(self):
        proc = self._hold()
        try:
            old = 1_600_000_000
            os.utime(self.lock, (old, old))
            r = run("export", self.ws, "--format", "csv", "--lock-timeout", "1")
            self.assertEqual(r.returncode, 1, "a live lock must not be dropped by age")
            self.assertIn("占用", r.stderr)
        finally:
            proc.kill()
            proc.wait(timeout=10)

    def test_dead_lock_file_does_not_block(self):
        self.lock.write_text("99999", encoding="ascii")
        old = 1_600_000_000
        os.utime(self.lock, (old, old))
        start = time.time()
        r = run("export", self.ws, "--format", "csv", "--lock-timeout", "3")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertLess(time.time() - start, 15)
        self.assertTrue(self.lock.exists(), "lock file is reused, not deleted")

    def test_timeout_is_bounded(self):
        proc = self._hold()
        try:
            start = time.time()
            r = run("export", self.ws, "--format", "csv", "--lock-timeout", "0.5")
            elapsed = time.time() - start
            self.assertEqual(r.returncode, 1)
            self.assertLess(elapsed, 10, "timeout must not loop forever")
        finally:
            proc.kill()
            proc.wait(timeout=10)

    def test_lock_symlink_rejected(self):
        outside = Path(self.tmp.name) / "outside.txt"
        outside.write_text("KEEP", encoding="utf-8")
        if self.lock.exists():
            self.lock.unlink()
        if make_file_link(outside, self.lock) is None:
            self.skipTest("file symlinks unavailable")
        r = run("export", self.ws, "--format", "csv")
        self.assertEqual(r.returncode, 1)
        self.assertIn("符号链接", r.stderr)
        self.assertEqual(outside.read_text(encoding="utf-8"), "KEEP")


class ReparsePathTest(unittest.TestCase):
    """Every workspace entry must reject symlinks, junctions and dangling links."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.ws = self.root / "ws"
        run("init", self.ws)
        self.base = self.ws / "job-search-data"
        self.outside = self.root / "outside"
        self.outside.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def _move_out(self, name, is_dir=True):
        target = self.base / name
        if target.is_dir() and not target.is_symlink():
            target.rmdir()
        elif target.exists():
            target.unlink()
        kind = make_dir_link(self.outside, target) if is_dir else make_file_link(self.outside / "file.txt", target)
        if kind is None:
            self.skipTest("cannot create reparse point")
        return kind

    def test_backups_directory_link_rejected(self):
        self._move_out("backups")
        write_registry(self.ws, [make_job(1)])
        r = run("backup", self.ws)
        self.assertEqual(r.returncode, 1)
        self.assertIn("符号链接", r.stderr)
        self.assertEqual(list(self.outside.iterdir()), [], "must not write outside")

    def test_evidence_directory_link_rejected(self):
        self._move_out("evidence")
        r = run("init", self.ws)
        self.assertEqual(r.returncode, 1)
        self.assertIn("符号链接", r.stderr)

    def test_views_directory_link_rejected(self):
        self._move_out("views")
        write_registry(self.ws, [make_job(1)])
        r = run("export", self.ws, "--format", "csv")
        self.assertEqual(r.returncode, 1)
        self.assertIn("views", r.stderr)

    def test_profile_symlink_rejected(self):
        outside_file = self.outside / "profile.md"
        outside_file.write_text("KEEP", encoding="utf-8")
        target = self.base / "profile.md"
        target.unlink()
        if make_file_link(outside_file, target) is None:
            self.skipTest("file symlinks unavailable")
        r = run("init", self.ws)
        self.assertEqual(r.returncode, 1)
        self.assertIn("符号链接", r.stderr)
        self.assertEqual(outside_file.read_text(encoding="utf-8"), "KEEP")

    def test_registry_symlink_rejected(self):
        outside_file = self.outside / "registry.md"
        outside_file.write_text("KEEP", encoding="utf-8")
        target = self.base / "registry.md"
        target.unlink()
        if make_file_link(outside_file, target) is None:
            self.skipTest("file symlinks unavailable")
        r = run("check", self.ws)
        self.assertEqual(r.returncode, 1)
        self.assertIn("符号链接", r.stderr)

    def test_dangling_views_link_rejected(self):
        target = self.base / "views"
        target.rmdir()
        if make_dir_link(self.root / "does-not-exist", target) is None:
            self.skipTest("cannot create reparse point")
        write_registry(self.ws, [make_job(1)])
        r = run("export", self.ws, "--format", "csv")
        self.assertEqual(r.returncode, 1)

    def test_workspace_itself_link_rejected(self):
        link = self.root / "linked-ws"
        if make_dir_link(self.ws, link) is None:
            self.skipTest("cannot create reparse point")
        r = run("init", link)
        self.assertEqual(r.returncode, 1)
        self.assertIn("符号链接", r.stderr)


class DoctorTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ws = Path(self.tmp.name) / "ws"
        run("init", self.ws)
        self.base = self.ws / "job-search-data"
        self.outside = Path(self.tmp.name) / "outside.txt"
        self.outside.write_text("KEEP", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_never_overwrites_existing_probe_name(self):
        probe = self.base / ".write-probe"
        probe.write_text("KEEP", encoding="utf-8")
        r = run("doctor", self.ws)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(probe.read_text(encoding="utf-8"), "KEEP")

    def test_symlinked_probe_does_not_overwrite_target(self):
        probe = self.base / ".write-probe"
        if make_file_link(self.outside, probe) is None:
            self.skipTest("file symlinks unavailable")
        r = run("doctor", self.ws)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.outside.read_text(encoding="utf-8"), "KEEP")

    def test_concurrent_doctor_leaves_no_temp_files(self):
        def one(_):
            return run("doctor", self.ws).returncode
        with ThreadPoolExecutor(max_workers=4) as pool:
            codes = list(pool.map(one, range(4)))
        self.assertEqual(codes, [0, 0, 0, 0])
        self.assertEqual(list(self.base.glob(".doctor-*")), [])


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
