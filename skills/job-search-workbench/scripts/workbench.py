import argparse,json,re,sys
from pathlib import Path
from export_views import export,sha,validate,CN
from datetime import datetime
def main():
    p=argparse.ArgumentParser();p.add_argument("command",choices=["init","export"]);p.add_argument("workspace",type=Path);p.add_argument("--format",choices=["auto","xlsx","csv"],default="auto");a=p.parse_args()
    base=a.workspace.resolve()/ "job-search-data"; reg=base/"registry.md"
    if a.command=="init":
        base.mkdir(parents=True,exist_ok=True)
        for path,content in [(reg,'# 求职账本\n\n```json\n{"jobs":[],"follows":[],"reviews":[]}\n```\n'),(base/"profile.md","# 个人求职条件\n尚未配置，请由本人确认。\n")]:
            try:
                with path.open("x",encoding="utf-8") as f:f.write(content)
            except FileExistsError:pass
        print(json.dumps({"registry":str(reg),"status":"ready"},ensure_ascii=False));return
    raw=reg.read_bytes()
    import hashlib
    digest=hashlib.sha256(raw).hexdigest()
    matches=re.findall(r"```json\s*\n(.*?)\n```",raw.decode("utf-8-sig"),re.S)
    if len(matches)!=1:raise ValueError("账本必须包含唯一JSON块；不自动迁移旧账本")
    data=json.loads(matches[0]); jobs=data["jobs"]
    snap=dict(data,schema="hw-workbench-1",mode="live",complete=True,source_sha256=digest,source_job_ids=[j["id"] for j in jobs])
    print(json.dumps(export(snap,registry=reg,fmt=a.format),ensure_ascii=False))
if __name__=="__main__":
    try:main()
    except Exception as e:print(str(e),file=sys.stderr);sys.exit(1)
