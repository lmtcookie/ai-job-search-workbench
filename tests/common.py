"""Shared helpers for the workbench test suite. All data is synthetic."""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills" / "job-search-workbench" / "scripts" / "workbench.py"
sys.path.insert(0, str(SCRIPT.parent))


def run(*args, env=None, timeout=180):
    merged = dict(os.environ)
    merged["PYTHONIOENCODING"] = "utf-8"
    if env:
        merged.update(env)
    return subprocess.run([sys.executable, str(SCRIPT)] + [str(a) for a in args],
                          capture_output=True, text=True, encoding="utf-8",
                          env=merged, cwd=str(ROOT), timeout=timeout)


def make_job(i, **overrides):
    job = {
        "id": "J%04d" % i,
        "company": "合成公司%d" % (i % 7),
        "title": "合成岗位%d" % (i % 13),
        "source_ref": "合成测试记录-%d" % i,
        "stage": "未投递",
        "location": "示例市",
        "url": "https://example.com/job/%d" % i,
        "evidence_level": "E1",
        "recruitment_status": "待确认",
        "grade": "未知",
        "action": "待核实",
    }
    job.update(overrides)
    return job


def write_registry(workspace, jobs=None, follows=None, reviews=None, raw=None):
    base = Path(workspace) / "job-search-data"
    base.mkdir(parents=True, exist_ok=True)
    if raw is None:
        raw = ("# 合成账本\n\n```json\n"
               + json.dumps({"jobs": jobs or [], "follows": follows or [], "reviews": reviews or []},
                            ensure_ascii=False)
               + "\n```\n")
    reg = base / "registry.md"
    # Path.write_text(newline=...) requires Python 3.10; keep 3.9 compatibility.
    with reg.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(raw)
    return reg


def read_registry(workspace):
    reg = Path(workspace) / "job-search-data" / "registry.md"
    return reg.read_bytes()
