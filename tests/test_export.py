"""Export behaviour: empty/300/1000 rows, CSV fallback, injection, atomicity."""
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from common import make_job, run, write_registry

try:
    from openpyxl import load_workbook
except ImportError:  # pragma: no cover - exercised only without openpyxl
    load_workbook = None

SHEETS = ["工作台", "岗位总览", "导出时可投", "求职进度", "收藏关注", "公司口碑", "历史归档"]


@unittest.skipIf(load_workbook is None, "openpyxl not installed")
class XlsxTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ws = Path(self.tmp.name) / "work"
        run("init", self.ws)

    def tearDown(self):
        self.tmp.cleanup()

    def export(self, jobs, fmt="xlsx"):
        write_registry(self.ws, jobs)
        r = run("export", self.ws, "--format", fmt)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout), Path(json.loads(r.stdout)["file"])

    def test_empty_ledger(self):
        out, dest = self.export([])
        self.assertEqual(out["rows"], 0)
        wb = load_workbook(dest)
        self.assertEqual(wb.sheetnames, SHEETS)
        self.assertEqual(wb["岗位总览"].max_row, 4)
        wb.close()

    def test_300_rows(self):
        out, dest = self.export([make_job(i) for i in range(1, 301)])
        self.assertEqual(out["rows"], 300)
        wb = load_workbook(dest)
        self.assertEqual(wb.sheetnames, SHEETS)
        self.assertEqual(wb["岗位总览"].max_row, 304)
        self.assertEqual(wb["岗位总览"]["A5"].value, "J0001")
        wb.close()

    def test_1000_rows(self):
        out, dest = self.export([make_job(i) for i in range(1, 1001)])
        self.assertEqual(out["rows"], 1000)
        wb = load_workbook(dest)
        self.assertEqual(wb["岗位总览"].max_row, 1004)
        wb.close()

    def test_views_classification(self):
        jobs = [
            make_job(1, stage="未投递", grade="A", action="优先投", evidence_level="E2",
                     recruitment_status="开放已核实", open_checked="",
                     open_evidence="合成开放证据", url="https://example.com/job/1"),
            make_job(2, stage="已投递"),
            make_job(3, stage="放弃"),
            make_job(4, stage="归档"),
            make_job(5, stage="未投递", grade="D"),
        ]
        import datetime
        today = datetime.date.today().isoformat()
        jobs[0]["open_checked"] = today
        out, dest = self.export(jobs)
        wb = load_workbook(dest)
        self.assertEqual(wb["历史归档"].max_row, 7)  # header 4 + 3 archived jobs
        self.assertEqual(wb["导出时可投"].max_row, 5)
        wb.close()

    def test_formula_injection_is_neutralised(self):
        jobs = [make_job(1, title="=1+1", company=" =SUM(A1:A2)", risk="@cmd"),
                make_job(2, title="+1", company="-2")]
        out, dest = self.export(jobs)
        wb = load_workbook(dest)
        values = [row[2] for row in wb["岗位总览"].iter_rows(min_row=5, values_only=True)]
        self.assertTrue(all(str(v).startswith("'") for v in values), values)
        wb.close()

    def test_old_workbook_survives_validation_failure(self):
        out, dest = self.export([make_job(1), make_job(2)])
        before = dest.read_bytes()
        jobs = [make_job(1), make_job(1)]
        write_registry(self.ws, jobs)
        r = run("export", self.ws, "--format", "xlsx")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(dest.read_bytes(), before)
        leftovers = list((self.ws / "job-search-data" / "views").glob(".jobview-*"))
        self.assertEqual(leftovers, [])

    def test_registry_is_not_modified(self):
        write_registry(self.ws, [make_job(1)])
        reg = self.ws / "job-search-data" / "registry.md"
        before = reg.read_bytes()
        run("export", self.ws, "--format", "xlsx")
        self.assertEqual(reg.read_bytes(), before)


class CsvTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ws = Path(self.tmp.name) / "work"
        run("init", self.ws)

    def tearDown(self):
        self.tmp.cleanup()

    def test_csv_labelled_as_snapshot(self):
        write_registry(self.ws, [make_job(1, title="=1+1")])
        r = run("export", self.ws, "--format", "csv")
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(out["format"], "csv")
        text = Path(out["file"]).read_text(encoding="utf-8-sig")
        self.assertIn("账本快照非实时", text)
        self.assertIn("'=1+1", text)

    def test_no_openpyxl_falls_back_to_csv(self):
        fake = Path(self.tmp.name) / "fake"
        (fake / "openpyxl").mkdir(parents=True)
        (fake / "openpyxl" / "__init__.py").write_text(
            "raise ImportError('openpyxl disabled for test')\n", encoding="utf-8")
        write_registry(self.ws, [make_job(1)])
        env = {"PYTHONPATH": str(fake) + os.pathsep + os.environ.get("PYTHONPATH", "")}
        r = run("export", self.ws, "--format", "auto", env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(out["format"], "csv")
        self.assertTrue(str(out["file"]).endswith(".csv"))


if __name__ == "__main__":
    unittest.main()
