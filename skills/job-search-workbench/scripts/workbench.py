"""AI Job Search Workbench - optional deterministic helper (Level 3).

Commands:
  init    create an isolated workspace (never overwrites existing files)
  check   validate the ledger and report counts (no files written)
  export  write the seven-sheet workbook or a CSV fallback, atomically
  backup  copy the ledger into backups/ with a content hash
  doctor  report Python, openpyxl, workspace and writability

No network access. The ledger is only ever read, never rewritten.
Python 3.9+; openpyxl is optional (CSV fallback).

Path checks here reject symlinks / reparse points and paths that escape the
workspace. This is defence in depth for accidental or malicious local links,
NOT an operating-system sandbox; it cannot stop a process that already has
write access to the workspace.
"""
import argparse, hashlib, json, os, re, stat, sys, tempfile, time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from export_views import CN, SCHEMA, VERSION, export, require, sha, validate  # noqa: E402

LOCK_NAME = ".workbench.lock"
MAX_BACKUPS = 20
_REPARSE = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)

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
- 可复用项目或成果：未知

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


def is_reparse_point(path):
    """True for symlinks, Windows junctions and other reparse points (also when dangling)."""
    p = Path(path)
    try:
        st = os.lstat(p)
    except (OSError, ValueError):
        return False
    if stat.S_ISLNK(st.st_mode):
        return True
    return bool(getattr(st, "st_file_attributes", 0) & _REPARSE)


def _inside(path, root):
    p = Path(path).resolve(strict=False)
    r = Path(root).resolve(strict=False)
    return p == r or r in p.parents


def require_safe_dir(path, root, label):
    """Reject reparse points and any directory resolving outside root."""
    p = Path(path)
    require(not is_reparse_point(p), label + " 不得是符号链接或重解析点: " + str(p))
    if p.exists():
        require(p.is_dir(), label + " 不是目录: " + str(p))
    require(_inside(p, root), label + " 路径越界: " + str(p))
    return p


def require_safe_file(path, root, label):
    p = Path(path)
    require(not is_reparse_point(p), label + " 不得是符号链接或重解析点: " + str(p))
    require(_inside(p, root), label + " 路径越界: " + str(p))
    return p


def resolve_workspace(workspace, create=False):
    ws = Path(workspace).expanduser()
    if create:
        require(not is_reparse_point(ws), "工作区不得是符号链接或重解析点: " + str(ws))
        ws.mkdir(parents=True, exist_ok=True)
    require(ws.exists() and ws.is_dir(), "工作区目录不存在: " + str(ws))
    ws = ws.resolve()
    base = ws / "job-search-data"
    require_safe_dir(base, ws, "数据目录")
    if base.exists():
        require(base.resolve().parent == ws, "数据目录越界: " + str(base))
    return ws, base


def ensure_subdir(base, name, create=True):
    return _ensure_dir(base / name, base, name, create)


def _ensure_dir(path, root, label, create):
    require_safe_dir(path, root, label)
    if create and not path.exists():
        path.mkdir()
    require_safe_dir(path, root, label)
    require(Path(path).resolve().parent == Path(root).resolve(), label + " 归属异常: " + str(path))
    return Path(path)


class WorkspaceLock(object):
    """Kernel-backed advisory lock.

    The operating system releases the lock when the process exits or crashes,
    so there is no age-based stale removal, no deletion race, and a long export
    cannot lose its lock to another process.
    """

    def __init__(self, base, timeout=15.0):
        self.path = Path(base) / LOCK_NAME
        self.timeout = float(timeout)
        self.fd = None

    def _try_lock(self, fd):
        if os.name == "nt":
            import msvcrt
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def _unlock(self, fd):
        try:
            if os.name == "nt":
                import msvcrt
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_UN)
        except OSError:
            pass

    def __enter__(self):
        p = self.path
        require(not is_reparse_point(p), "锁文件不得是符号链接或重解析点: " + str(p))
        flags = os.O_CREAT | os.O_RDWR
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        fd = os.open(str(p), flags, 0o600)
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            os.close(fd)
            raise ValueError("锁文件不是普通文件: " + str(p))
        deadline = time.monotonic() + self.timeout
        try:
            while True:
                try:
                    self._try_lock(fd)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise ValueError("工作区正被另一个进程占用，已停止以避免并发覆盖: " + str(p))
                    time.sleep(0.05)
            try:
                os.ftruncate(fd, 0)
                os.write(fd, str(os.getpid()).encode("ascii"))
            except OSError:
                pass
            self.fd = fd
            return self
        except BaseException:
            try:
                os.close(fd)
            except OSError:
                pass
            raise

    def __exit__(self, *exc):
        if self.fd is not None:
            self._unlock(self.fd)
            try:
                os.close(self.fd)
            except OSError:
                pass
            self.fd = None
        return False


def registry_path(base):
    reg = Path(base) / "registry.md"
    require_safe_file(reg, base, "账本")
    return reg


def profile_path(base):
    prof = Path(base) / "profile.md"
    require_safe_file(prof, base, "条件文件")
    return prof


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


def _snapshot(data, digest):
    return dict(data, schema=SCHEMA, mode="live", complete=True,
                source_sha256=digest, source_job_ids=[j.get("id") for j in data["jobs"]])


def cmd_init(args):
    ws, base = resolve_workspace(args.workspace, create=True)
    base.mkdir(exist_ok=True)
    with WorkspaceLock(base, args.lock_timeout):
        for sub in ("evidence", "backups", "views"):
            ensure_subdir(base, sub)
        reg = registry_path(base)
        prof = profile_path(base)
        created = []
        for path, content in ((reg, REGISTRY_TEMPLATE), (prof, PROFILE_TEMPLATE)):
            safe = require_safe_file(path, base, path.name)
            try:
                with safe.open("x", encoding="utf-8", newline="\n") as f:
                    f.write(content)
                created.append(path.name)
            except FileExistsError:
                pass
        return {"workspace": str(ws), "data_dir": str(base), "created": created,
                "existing": [p.name for p in (reg, prof) if p.exists()],
                "version": VERSION, "status": "ready"}


def cmd_check(args):
    ws, base = resolve_workspace(args.workspace)
    with WorkspaceLock(base, args.lock_timeout):
        raw, digest, data = parse_registry(registry_path(base))
        rows, follows, reviews = validate(_snapshot(data, digest), datetime.now(CN).date(), registry_path(base))
        return {"workspace": str(ws), "jobs": len(rows), "follows": len(follows),
                "reviews": len(reviews), "source_sha256": digest, "version": VERSION,
                "status": "valid"}


def cmd_export(args):
    ws, base = resolve_workspace(args.workspace)
    with WorkspaceLock(base, args.lock_timeout):
        reg = registry_path(base)
        raw, digest, data = parse_registry(reg)
        result = export(_snapshot(data, digest), registry=reg, fmt=args.format)
        result["workspace"] = str(ws)
        return result


def _create_backup_file(backup_dir, stamp, digest):
    for attempt in range(100):
        name = "registry-%s-%s%s.md" % (stamp, digest[:8],
                                        "" if attempt == 0 else "-%d" % attempt)
        dest = backup_dir / name
        require_safe_file(dest, backup_dir, "备份文件")
        try:
            fd = os.open(str(dest), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            continue
        return dest, fd
    raise ValueError("无法创建唯一备份文件")


def cmd_backup(args):
    ws, base = resolve_workspace(args.workspace)
    with WorkspaceLock(base, args.lock_timeout):
        reg = registry_path(base)
        require(reg.is_file(), "账本不存在，无法备份")
        backup_dir = ensure_subdir(base, "backups")
        raw = reg.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        stamp = datetime.now(CN).strftime("%Y%m%d-%H%M%S")
        dest, fd = _create_backup_file(backup_dir, stamp, digest)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(raw)
        except BaseException:
            try:
                dest.unlink()
            except OSError:
                pass
            raise
        require_safe_file(dest, backup_dir, "备份文件")
        require(hashlib.sha256(dest.read_bytes()).hexdigest() == digest, "备份校验失败")
        backups = []
        for item in backup_dir.glob("registry-*.md"):
            if is_reparse_point(item) or not item.is_file():
                continue
            if item.resolve().parent != backup_dir.resolve():
                continue
            backups.append(item)
        backups.sort(key=lambda p: p.stat().st_mtime, reverse=True)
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
    base.mkdir(exist_ok=True)
    try:
        from openpyxl import __version__ as openpyxl_version
    except ImportError:
        openpyxl_version = None
    fd, probe = tempfile.mkstemp(prefix=".doctor-", suffix=".tmp", dir=str(base))
    writable = False
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write("ok")
        with open(probe, "r", encoding="utf-8") as f:
            writable = f.read() == "ok"
    finally:
        try:
            os.unlink(probe)
        except OSError:
            pass
    return {"version": VERSION, "python": platform.python_version(), "platform": platform.platform(),
            "openpyxl": openpyxl_version, "export_format": "xlsx" if openpyxl_version else "csv",
            "workspace": str(ws), "writable": writable}


def build_parser():
    p = argparse.ArgumentParser(prog="workbench", description="AI 求职工作台 V" + VERSION)
    p.add_argument("--version", action="version", version=VERSION)
    sub = p.add_subparsers(dest="command", required=True)
    for name, fn in (("init", cmd_init), ("check", cmd_check), ("export", cmd_export),
                     ("backup", cmd_backup), ("doctor", cmd_doctor)):
        sp = sub.add_parser(name)
        sp.add_argument("workspace", type=Path)
        sp.set_defaults(func=fn)
        if name == "export":
            sp.add_argument("--format", choices=["auto", "xlsx", "csv"], default="auto")
        if name != "doctor":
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
