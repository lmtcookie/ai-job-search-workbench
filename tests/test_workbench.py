"""End-to-end CLI tests: init, isolation, check, backup, export, doctor."""
import json
import tempfile
import unittest
from pathlib import Path

from common import make_job, read_registry, run, write_registry


class WorkspaceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ws = Path(self.tmp.name) / "我的求职工作区"

    def tearDown(self):
        self.tmp.cleanup()

    def test_init_creates_isolated_workspace(self):
        r = run("init", self.ws)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        base = self.ws / "job-search-data"
        self.assertTrue((base / "registry.md").is_file())
        self.assertTrue((base / "profile.md").is_file())
        for sub in ("evidence", "backups", "views"):
            self.assertTrue((base / sub).is_dir(), sub)
        self.assertEqual(out["version"], "2.0.2")
        self.assertEqual(sorted(out["created"]), ["profile.md", "registry.md"])
        self.assertIn("未知", (base / "profile.md").read_text(encoding="utf-8"))
        payload = json.loads((base / "registry.md").read_text(encoding="utf-8")
                             .split("```json")[1].split("```")[0])
        self.assertEqual(payload["jobs"], [])

    def test_init_never_overwrites(self):
        run("init", self.ws)
        reg = write_registry(self.ws, [make_job(1)])
        original = reg.read_bytes()
        profile = reg.parent / "profile.md"
        profile.write_text("# 我的条件\n", encoding="utf-8")
        r = run("init", self.ws)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(reg.read_bytes(), original)
        self.assertEqual(profile.read_text(encoding="utf-8"), "# 我的条件\n")
        self.assertEqual(json.loads(r.stdout)["created"], [])

    def test_two_workspaces_are_isolated(self):
        other = Path(self.tmp.name) / "另一个工作区"
        run("init", self.ws)
        run("init", other)
        write_registry(self.ws, [make_job(1), make_job(2)])
        write_registry(other, [make_job(9)])
        self.assertEqual(json.loads(run("check", self.ws).stdout)["jobs"], 2)
        self.assertEqual(json.loads(run("check", other).stdout)["jobs"], 1)
        self.assertNotIn("J0001", read_registry(other).decode("utf-8"))
        self.assertNotEqual(read_registry(self.ws), read_registry(other))

    def test_check_reports_counts_and_hash(self):
        run("init", self.ws)
        write_registry(self.ws, [make_job(1), make_job(2)],
                       follows=[{"company": "合成公司1", "status": "关注", "source_ref": "x"}],
                       reviews=[{"company": "合成公司2", "source_ref": "y", "status": "待查"}])
        out = json.loads(run("check", self.ws).stdout)
        self.assertEqual((out["jobs"], out["follows"], out["reviews"]), (2, 1, 1))
        self.assertEqual(len(out["source_sha256"]), 64)
        self.assertEqual(out["status"], "valid")

    def test_unicode_and_space_path(self):
        ws = Path(self.tmp.name) / "求职 工作区 测试"
        self.assertEqual(run("init", ws).returncode, 0)
        write_registry(ws, [make_job(1)])
        r = run("export", ws, "--format", "xlsx")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(Path(json.loads(r.stdout)["file"]).is_file())

    def test_backup_creates_verified_copy(self):
        run("init", self.ws)
        write_registry(self.ws, [make_job(1)])
        r = run("backup", self.ws)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        backup = Path(out["backup"])
        self.assertTrue(backup.is_file())
        self.assertEqual(backup.read_bytes(), read_registry(self.ws))
        import hashlib
        self.assertEqual(hashlib.sha256(backup.read_bytes()).hexdigest(), out["source_sha256"])

    def test_doctor_reports_capabilities(self):
        r = run("doctor", self.ws)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertTrue(out["writable"])
        self.assertIn(out["export_format"], ("xlsx", "csv"))
        self.assertEqual(out["version"], "2.0.2")

    def test_missing_workspace_fails_without_creating(self):
        missing = Path(self.tmp.name) / "不存在"
        r = run("check", missing)
        self.assertEqual(r.returncode, 1)
        self.assertTrue(r.stderr.strip())
        self.assertFalse(missing.exists())

    def test_unknown_command_errors(self):
        r = run("destroy", self.ws)
        self.assertNotEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
