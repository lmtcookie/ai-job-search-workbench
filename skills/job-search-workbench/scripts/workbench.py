"""AI Job Search Workbench - optional deterministic helper (Level 3).

Commands:
  init    create an isolated workspace (never overwrites existing files)
  check   validate the ledger and report counts (no files written)
  export  write the seven-sheet workbook or a CSV fallback, atomically
  backup  copy the ledger into backups/ with a content hash

No network access. The ledger is only ever read, never rewritten.
Python 3.9+; openpyxl is optional (CSV fallback).
"""
import argparse, hashlib, json, os, re, shutil, sys, time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from export_views import (CN, SCHEMA, VERSION, export, require, sha, validate)  # noqa: E402

LOCK_NAME = ".workbench.lock"
LOCK_STALE_SECONDS = 600
MAX_BACKUPS = 20

REGISTRY_TEMPLATE = """# 求职账本

<!-- 唯一持久化源。本文件内必须且只能有一个 JSON 代码块。 -->
<!-- 稳定编号从 J0001 起递增，不复用；不确定是否同岗时不要合并。 -->

```json
{"jobs": [], "follows": [], "reviews": []}
```
"""

PROFILE_TEMPLATE = """# 个人求职条件

> 只填写你本人确认的信息。未填写的保持「未知」，助手不得推断或编造。
> 本文件只保存在你自己的求职工作区，不会进入公开仓库。

## 当前职业背景
- 职业/职能：未知
- 主要工作内容：未知
- 工作年限：未知
- 可复用的项目或成果：未知

## 求职方向
- 目标岗位：未知
- 目标行业：未知
- 目标城市/地区：未知
- 远程办公偏好：未知

## 薪资与计薪
- 币种：未知
- 计薪方式（月薪/年薪/日薪）：未知
- 期望范围：未知
- 可接受下限：未知

## 工作条件
- 工作时间：未知
- 休息制度（双休/大小周/其他）：未知
- 加班接受度：未知
- 通勤或出差限制：未知

## 发展目标
- 1-3 年目标：未知

## 条件优先级
- 必须满足：未知
- 可以协商：未知

## 其他说明
- 未知
"""


class WorkspaceLock(object):
    """Portable advisory lock; refuses concurrent exports instead of corrupting data."""

    def __init__(self, base, timeout=15.0):
        self.path = Path(base) / LOCK_NAME
        self.timeout = float(timeout)
        self.created = False

    def __enter__(self):
        deadline = time.time() + self.timeout
        while True:
            try:
                fd = os.open(str(self.path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                try:
                    os.write(fd, str(os.getpid()).encode("ascii"))
                finally:
                    os.close(fd)
                self.created = True
                return self
            except FileExistsError:
                try:
                    age = time.time() - self.path.stat().st_mtime
                except FileNotFoundError:
                    continue
                if age > LOCK_STALE_SECONDS:
                    try:
                        self.path.unlink()
                    except OSError:
                        pass
                    continue
                if time.time() >= deadline:
                    raise ValueError("工作区正被另一个进程占用，已停止以避免并发覆盖: " + str(self.path))
                time.sleep(0.1)

    def __exit__(self, *exc):
        if self.created:
            try:
                self.path.unlink()
            except OSError:
                pass
        return False


def resolve_workspace(workspace, create=False):
    ws = Path(workspace).expanduser()
    if create:
        ws.mkdir(parents=True, exist_ok=True)
    require(ws.exists() and ws.is_dir(), "工作区目录不存在: " + str(ws))
    ws = ws.resolve()
    base = ws / "job-search-data"
    require(base.parent == ws, "工作区路径异常")
    if base.exists():
        require(not base.is_symlink(), "拒绝符号链接的数据目录: " + str(base))
        require(base.resolve().parent == ws, "数据目录越界: " + str(base))
    return ws, base


def registry_path(base):
    reg = Path(base) / "registry.md"
    require(not reg.is_symlink(), "拒绝符号链接账本")
    return reg


def parse_registry(reg):
    require(reg.is_file(), "账本不存在，请先运行 init: " + str(reg))
    raw = reg.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    try:
        decoded = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("账本不是 UTF-8 编码: " + str(exc))
    blocks = re.findall(r"```json\s*\n(.*?)\n```", decoded, re.S)
    require(len(blocks) == 1, "账本必须包含且仅包含一个JSON代码块；不自动迁移旧账本")
    try:
        data = json.loads(blocks[0])
    except ValueError as exc:
        raise ValueError("账本JSON无法解析，未做任何写入: " + str(exc))
    require(isinstance(data, dict), "账本根节点必须是对象")
    for key in ("jobs", "follows", "reviews"):
        require(isinstance(data.get(key), list), "账本缺少数组字段: " + key)
    return raw, digest, data


def cmd_init(args):
    ws, base = resolve_workspace(args.workspace, create=True)
    base.mkdir(parents=True, exist_ok=True)
    with WorkspaceLock(base):
        for sub in ("evidence", "backups", "views"):
            (base / sub).mkdir(exist_ok=True)
        reg = base / "registry.md"
        created = []
        for path, content in ((reg, REGISTRY_TEMPLATE), (base / "profile.md", PROFILE_TEMPLATE)):
            try:
                with path.open("x", encoding="utf-8", newline="\n") as f:
                    f.write(content)
                created.append(path.name)
            except FileExistsError:
                pass
        return {"workspace": str(ws), "data_dir": str(base), "created": created,
                "existing": [p.name for p in (reg, base / "profile.md") if p.exists()],
                "version": VERSION, "status": "ready"}


def cmd_check(args):
    ws, base = resolve_workspace(args.workspace)
    with WorkspaceLock(base, args.lock_timeout):
        reg = registry_path(base)
        raw, digest, data = parse_registry(reg)
        today = datetime.now(CN).date()
        snapshot = dict(data, schema=SCHEMA, mode="live", complete=True,
                        source_sha256=digest, source_job_ids=[j.get("id") for j in data["jobs"]])
        rows, follows, reviews = validate(snapshot, today, reg)
        return {"workspace": str(ws), "jobs": len(rows), "follows": len(follows),
                "reviews": len(reviews), "source_sha256": digest, "version": VERSION,
                "status": "valid"}


def cmd_export(args):
    ws, base = resolve_workspace(args.workspace)
    reg = registry_path(base)
    with WorkspaceLock(base, args.lock_timeout):
        raw, digest, data = parse_registry(reg)
        snapshot = dict(data, schema=SCHEMA, mode="live", complete=True,
                        source_sha256=digest, source_job_ids=[j.get("id") for j in data["jobs"]])
        result = export(snapshot, registry=reg, fmt=args.format)
        result["workspace"] = str(ws)
        return result


def cmd_backup(args):
    ws, base = resolve_workspace(args.workspace)
    reg = registry_path(base)
    with WorkspaceLock(base, args.lock_timeout):
        require(reg.is_file(), "账本不存在，无法备份")
        raw = reg.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        backup_dir = base / "backups"
        backup_dir.mkdir(exist_ok=True)
        stamp = datetime.now(CN).strftime("%Y%m%d-%H%M%S")
        dest = backup_dir / ("registry-%s-%s.md" % (stamp, digest[:8]))
        if dest.exists():
            dest = backup_dir / ("registry-%s-%s-%d.md" % (stamp, digest[:8], os.getpid()))
        with dest.open("xb") as f:
            f.write(raw)
        require(hashlib.sha256(dest.read_bytes()).hexdigest() == digest, "备份校验失败")
        backups = sorted(backup_dir.glob("registry-*.md"), key=lambda p: p.stat().st_mtime, reverse=True)
        for old in backups[MAX_BACKUPS:]:
            try:
                old.unlink()
            except OSError:
                pass
        return {"workspace": str(ws), "backup": str(dest), "source_sha256": digest,
                "kept": min(len(backups), MAX_BACKUPS), "version": VERSION}


def cmd_doctor(args):
    import platform
    ws, base = resolve_workspace(args.workspace, create=True)
    base.mkdir(parents=True, exist_ok=True)
    try:
        from openpyxl import __version__ as openpyxl_version
    except ImportError:
        openpyxl_version = None
    probe = base / ".write-probe"
    writable = False
    try:
        probe.write_text("ok", encoding="utf-8")
        writable = probe.read_text(encoding="utf-8") == "ok"
    finally:
        try:
            probe.unlink()
        except OSError:
            pass
    return {"version": VERSION, "python": platform.python_version(), "platform": platform.platform(),
            "openpyxl": openpyxl_version, "export_format": "xlsx" if openpyxl_version else "csv",
            "workspace": str(ws), "writable": writable}


def build_parser():
    p = argparse.ArgumentParser(prog="workbench", description="AI 求职工作台 V" + VERSION)
    p.add_argument("--version", action="version", version=VERSION)
    sub = p.add_subparsers(dest="command", required=True)
    for name, fn, needs_lock in (("init", cmd_init, False), ("check", cmd_check, True),
                                 ("export", cmd_export, True), ("backup", cmd_backup, True),
                                 ("doctor", cmd_doctor, False)):
        sp = sub.add_parser(name)
        sp.add_argument("workspace", type=Path)
        sp.set_defaults(func=fn)
        if name == "export":
            sp.add_argument("--format", choices=["auto", "xlsx", "csv"], default="auto")
        if needs_lock:
            sp.add_argument("--lock-timeout", type=float, default=15.0)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        result = args.func(args)
    except Exception as exc:  # report the real error, never a fake success
        print(str(exc), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
