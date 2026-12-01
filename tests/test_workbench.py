import unittest,tempfile,subprocess,sys,json
from pathlib import Path
from openpyxl import load_workbook
SCRIPT=Path(__file__).resolve().parents[1]/"skills/job-search-workbench/scripts/workbench.py"
class Test(unittest.TestCase):
    def test_flow(self):
        with tempfile.TemporaryDirectory() as d:
            def run(*a):return subprocess.run([sys.executable,str(SCRIPT),*a],capture_output=True,text=True,encoding="utf-8",env={**__import__("os").environ,"PYTHONIOENCODING":"utf-8"})
            self.assertEqual(run("init",d).returncode,0)
            reg=Path(d)/"job-search-data/registry.md"
            original=reg.read_bytes()
            self.assertEqual(run("init",d).returncode,0);self.assertEqual(reg.read_bytes(),original)
            jobs=[dict(id=f"J{i:04}",company="合成测试",title="测试岗位",source_ref="测试",stage="未投递") for i in range(1,301)]
            reg.write_text("# test\n```json\n"+json.dumps(dict(jobs=jobs,follows=[],reviews=[]),ensure_ascii=False)+"\n```\n",encoding="utf-8")
            r=run("export",d,"--format","xlsx");self.assertEqual(r.returncode,0,r.stderr)
            dest=Path(json.loads(r.stdout)["file"]);w=load_workbook(dest)
            self.assertEqual(len(w.sheetnames),7);self.assertEqual(w["岗位总览"].max_row,304);w.close()
            old=dest.read_bytes()
            jobs.append(jobs[0]);reg.write_text("```json\n"+json.dumps(dict(jobs=jobs,follows=[],reviews=[]))+"\n```",encoding="utf-8")
            self.assertNotEqual(run("export",d,"--format","xlsx").returncode,0);self.assertEqual(dest.read_bytes(),old)
            reg.write_bytes(original);self.assertEqual(run("export",d,"--format","csv").returncode,0)
if __name__=="__main__":unittest.main()
