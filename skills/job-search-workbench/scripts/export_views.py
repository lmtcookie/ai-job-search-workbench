"""AI Job Search Workbench - read-only snapshot views.

V2.0.2: no network access, never writes the ledger. Exports are derived
from a validated snapshot of the user's registry.md and written atomically.
"""
import argparse, csv, hashlib, json, math, os, re, stat, sys, tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

VERSION = "2.0.2"
SCHEMA = "hw-workbench-1"
CN = timezone(timedelta(hours=8))
MAX_TEXT = 32000  # Excel cell limit is 32767; keep headroom.

ACTIVE = {"已联系", "已投递", "等待回复", "已约面试", "面试后等待", "收到Offer"}
TERMINAL = {"已拒绝", "已接受", "放弃", "归档"}
ACTIONS = {"优先投", "先联系", "挑战投递"}
BUCKETS = ["导出时可投", "待复核", "跟进中", "暂缓", "归档"]
EXPECTED_SHEETS = ["工作台", "岗位总览", "导出时可投", "求职进度", "收藏关注", "公司口碑", "历史归档"]
JOB_ID_RE = re.compile(r"^J\d{4,}$")

ENUMS = {
    "grade": set("ABCD") | {"未知"},
    "action": ACTIONS | {"暂缓", "待核实", "不推荐", "已关闭", "未知"},
    "evidence_level": {"E0", "E1", "E2", "未知"},
    "recruitment_status": {"开放已核实", "待确认", "历史待补", "疑似下架", "关闭", "未知"},
    "stage": ACTIVE | TERMINAL | {"未投递", "未知"},
    "intent": {"感兴趣", "暂缓", "不感兴趣", "未知"},
    "favorite": {"是", "否", "未知"},
    "ever_recommended": {"是", "否", "未知"},
    "risk_level": {"无已知硬冲突", "未知", "疑点", "争议", "较高风险", "已确认硬冲突"},
}

COLS = [
    ("id", "编号", 11), ("company", "公司", 19), ("title", "职位", 24), ("location", "地点", 13),
    ("industry", "行业", 16), ("salary", "月薪原文", 16), ("view", "快照分组", 15),
    ("view_action", "本次行动", 17), ("stage", "求职阶段", 16), ("favorite", "收藏", 9),
    ("weekends", "双休证据", 24), ("match", "匹配与职责", 32), ("risk", "主要风险", 32),
    ("reputation", "口碑查阅", 22), ("next_step", "下一步", 32), ("due_date", "待办日期", 14),
    ("recruitment_status", "历史招聘状态", 17), ("open_checked", "开放核实日", 14),
    ("open_evidence", "开放证据", 32), ("grade", "历史评级", 11), ("evidence_level", "JD证据", 11),
    ("intent", "本人意愿", 12), ("ever_recommended", "曾推荐", 12), ("recommended_on", "最近推荐日", 14),
    ("first_seen", "首次发现日", 14), ("salary_min_k", "月薪下限(K)", 15), ("salary_max_k", "月薪上限(K)", 15),
    ("url", "原职位链接", 40), ("evidence_ref", "JD证据引用", 32), ("source_ref", "账本位置", 28),
]
ACTION_KEYS = "id company title location salary view_action weekends match risk reputation next_step open_checked open_evidence url".split()
PROGRESS_KEYS = "id company title salary view stage intent view_action next_step due_date open_checked risk url".split()
ARCHIVE_KEYS = "id company title location salary stage recruitment_status grade view_action risk favorite open_checked url".split()
FOLLOW_COLS = [("type", "类型", 12), ("id", "编号", 11), ("company", "公司", 20), ("title", "职位/关注方向", 30),
               ("location", "地点", 14), ("status", "状态", 16), ("reason", "说明", 34), ("date", "记录日", 14),
               ("url", "原职位链接", 40), ("source_ref", "账本位置", 26)]
REVIEW_COLS = [("company", "公司", 20), ("location", "地点", 14), ("department", "部门", 18),
               ("author_type", "来源角色", 19), ("event_date", "事件日期", 14), ("post_date", "发帖日期", 14),
               ("checked_date", "实际查阅日", 14), ("status", "查阅状态", 17), ("risk", "风险", 20),
               ("summary", "评价摘要及限制", 40), ("url", "原帖链接", 40), ("source_ref", "账本位置", 25)]


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def require(c, msg):
    if not c:
        raise ValueError(msg)


def text(v):
    return v if isinstance(v, str) else ""


def parse_date(s):
    if s in ("", None, "未知"):
        return None
    require(isinstance(s, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", s), "日期必须YYYY-MM-DD: " + str(s))
    return date.fromisoformat(s)


def safe_cell(v):
    if v is None:
        return None
    if isinstance(v, str):
        # Block spreadsheet formula injection, including leading whitespace/control chars.
        if re.match(r"^[\s\x00-\x1f]*[=+\-@]", v) or v.startswith(("\t", "\r", "\n")):
            return "'" + v
    return v


def url_ok(s):
    if not s:
        return False
    try:
        u = urlsplit(s)
        return (u.scheme in {"https", "http"} and bool(u.hostname)
                and not u.username and not u.password and not any(c.isspace() for c in s))
    except ValueError:
        return False


def classify(r, today):
    if r["stage"] in TERMINAL or r["intent"] == "不感兴趣":
        return "归档", "历史记录"
    if r["stage"] in ACTIVE:
        if r["intent"] == "暂缓":
            return "跟进中", "本人暂缓，按约定跟进"
        risky = (r["recruitment_status"] == "关闭"
                 or r["risk_level"] in {"较高风险", "已确认硬冲突"} or r["grade"] == "D")
        return "跟进中", "按本人实际进度跟进" + ("（存在风险）" if risky else "")
    if r["recruitment_status"] == "关闭" or r["grade"] == "D" or r["risk_level"] == "已确认硬冲突":
        return "归档", "已关闭" if r["recruitment_status"] == "关闭" else "不推荐"
    if r["intent"] == "暂缓" or r["action"] == "暂缓" or r["risk_level"] == "较高风险":
        return "暂缓", "先核实/按本人意愿"
    if r["risk_level"] == "争议" and r["action"] == "优先投":
        return "待复核", "风险结论与优先投冲突，先核实"
    checked = parse_date(r.get("open_checked"))
    fresh = checked is not None and 0 <= (today - checked).days < 3
    if (r["stage"] == "未投递" and r["grade"] in {"A", "B"} and r["action"] in ACTIONS
            and r["evidence_level"] == "E2" and r["recruitment_status"] == "开放已核实"
            and fresh and text(r.get("open_evidence")).strip() and url_ok(r.get("url", ""))):
        return "导出时可投", r["action"]
    if r["stage"] == "未知":
        return "待复核", "先确认本人投递状态"
    if checked and not fresh:
        return "待复核", "开放证据需重验"
    return "待复核", "补JD/开放或匹配证据"


def _check_text_fields(r, keys, where):
    for k in keys:
        v = r.get(k)
        require(v is None or isinstance(v, str), "文字字段类型错误: " + where + "." + k)
        if isinstance(v, str):
            require("\x00" not in v, "文字字段包含空字节: " + where + "." + k)
            require(len(v) <= MAX_TEXT, "文字字段过长: " + where + "." + k)


def validate(snapshot, today, registry=None):
    require(isinstance(snapshot, dict) and snapshot.get("schema") == SCHEMA, "快照版本无效")
    require(snapshot.get("complete") is True, "未完成全量账本对账")
    mode = snapshot.get("mode")
    require(mode in {"live", "demo"}, "mode无效")
    if registry is not None:
        require(mode == "live", "演示数据禁止写真实总表")
        require(snapshot.get("source_sha256") == sha(registry), "原账本与快照源版本不一致")
    else:
        require(mode == "demo", "生产模式必须提供真实registry")
    jobs = snapshot.get("jobs")
    ids = snapshot.get("source_job_ids")
    require(isinstance(jobs, list) and isinstance(ids, list), "缺少全量岗位/编号")
    require(all(isinstance(i, str) and i.strip() for i in ids), "源编号无效")
    require(len(ids) == len(set(ids)), "源编号重复")
    keys = set()
    found = set()
    rows = []
    for item in jobs:
        require(isinstance(item, dict), "岗位须为对象")
        r = dict(item)
        for k in ("id", "company", "title", "source_ref"):
            require(isinstance(r.get(k), str) and r[k].strip(), "缺字段: " + k)
        require(JOB_ID_RE.match(r["id"]) is not None, "编号格式应为J+至少4位数字: " + r["id"])
        require(r["id"] not in found, "重复岗位编号: " + r["id"])
        found.add(r["id"])
        for k, allowed in ENUMS.items():
            if r.get(k) in ("", None):
                r[k] = "未知"
            require(r[k] in allowed, "无效枚举: " + k)
        for k in ("open_checked", "recommended_on", "first_seen", "favorite_on", "due_date"):
            parsed = parse_date(r.get(k))
            require(k == "due_date" or parsed is None or parsed <= today, "非计划日期不能晚于导出日: " + k)
        if r.get("url"):
            require(url_ok(r["url"]), "非法或非HTTP(S)链接: url")
        pkeys = r.get("platform_keys", [])
        require(isinstance(pkeys, list) and all(isinstance(k, str) and k.strip() for k in pkeys), "平台ID列表无效")
        require(len(pkeys) == len(set(pkeys)) and not keys.intersection(pkeys), "重复平台职位身份")
        keys.update(pkeys)
        for k in ("salary_min_k", "salary_max_k"):
            n = r.get(k)
            require(n is None or (type(n) in (int, float) and math.isfinite(n) and n >= 0), "可比月薪必须为数字或null")
        lo, hi = r.get("salary_min_k"), r.get("salary_max_k")
        require(lo is None or hi is None or lo <= hi, "月薪下限大于上限")
        _check_text_fields(r, [k for k, _, _ in COLS if k not in {"view", "view_action"}], "job." + r["id"])
        _check_text_fields(r, ["favorite_reason"], "job." + r["id"])
        r["view"], r["view_action"] = classify(r, today)
        rows.append(r)
    require(found == set(ids) and len(rows) == len(ids), "实际导出ID集合与对账清单不一致")
    follows = snapshot.get("follows", [])
    reviews = snapshot.get("reviews", [])
    require(isinstance(follows, list) and isinstance(reviews, list), "关注/口碑须为列表")
    for group, columns, label in ((follows, FOLLOW_COLS, "follow"), (reviews, REVIEW_COLS, "review")):
        for r in group:
            require(isinstance(r, dict) and text(r.get("company")).strip() and text(r.get("source_ref")).strip(),
                    "关注/口碑缺主体或账本位置")
            _check_text_fields(r, [k for k, _, _ in columns], label)
            if group is follows:
                require(r.get("status") in {"关注", "已取消"}, "关注状态不明")
            for k in ("date", "event_date", "post_date", "checked_date"):
                dt = parse_date(r.get(k))
                require(dt is None or dt <= today, "评价/关注日期不能晚于导出日")
            if r.get("url"):
                require(url_ok(r["url"]), "评价链接无效")
    rows.sort(key=lambda r: r["id"])
    return rows, follows, reviews


def cols_for(keys):
    return [next(c for c in COLS if c[0] == key) for key in keys]


def views(rows, follows, reviews):
    favorites = [{"type": "岗位", "id": r["id"], "company": r["company"], "title": r["title"],
                  "location": r.get("location"), "status": r["view"], "reason": r.get("favorite_reason"),
                  "date": r.get("favorite_on"), "url": r.get("url"), "source_ref": r["source_ref"]}
                 for r in rows if r["favorite"] == "是"]
    follows = [dict(r, type="公司", title=r.get("focus")) for r in follows]
    return [
        ("岗位总览", COLS, rows),
        ("导出时可投", cols_for(ACTION_KEYS),
         sorted((r for r in rows if r["view"] == "导出时可投"),
                key=lambda r: ({"优先投": 0, "先联系": 1, "挑战投递": 2}[r["view_action"]], r["id"]))),
        ("求职进度", cols_for(PROGRESS_KEYS),
         sorted((r for r in rows if r["view"] in {"跟进中", "待复核", "暂缓"}),
                key=lambda r: ({"跟进中": 0, "待复核": 1, "暂缓": 2}[r["view"]],
                               r.get("due_date") or "9999-12-31", r["id"]))),
        ("收藏关注", FOLLOW_COLS, favorites + follows),
        ("公司口碑", REVIEW_COLS, reviews),
        ("历史归档", cols_for(ARCHIVE_KEYS), [r for r in rows if r["view"] == "归档"]),
    ]


def build_xlsx(path, rows, follows, reviews, today, mode, source_hash):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    home = wb.active
    home.title = "工作台"
    label = "演示数据 · 非真实招聘" if mode == "demo" else "账本快照 · 非实时招聘"
    home.append(["求职工作台", label])
    home.append(["导出日期", today.isoformat()])
    home.append(["源版本", source_hash])
    home.append(["全部岗位", len(rows)])
    for b in BUCKETS:
        home.append([b, sum(r["view"] == b for r in rows)])
    home.append(["收藏岗位", sum(r["favorite"] == "是" for r in rows)])
    home.append(["关注公司", sum(r.get("status") == "关注" for r in follows)])
    home.append(["工具版本", VERSION])
    home.column_dimensions["A"].width = 25
    home.column_dimensions["B"].width = 75
    for name, columns, records in views(rows, follows, reviews):
        s = wb.create_sheet(name)
        s.append([name + " / " + label])
        s.append([today.isoformat()])
        s.append([])
        s.append([c[1] for c in columns])
        for r in records:
            s.append([safe_cell(r.get(k)) for k, _, _ in columns])
        s.freeze_panes = "A5"
        s.auto_filter.ref = "A4:%s%d" % (get_column_letter(len(columns)), max(4, s.max_row))
        for j, (_, _, w) in enumerate(columns, 1):
            s.column_dimensions[get_column_letter(j)].width = w
        for c in s[4]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="176D73")
        for row in s.iter_rows(min_row=5):
            for c in row:
                c.alignment = Alignment(vertical="top", wrap_text=True)
    for c in home[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="173F52")
    require(wb.sheetnames == EXPECTED_SHEETS, "工作表结构不完整: " + ",".join(wb.sheetnames))
    wb.save(path)


def write_csv(path, rows, today, mode, source_hash):
    with Path(path).open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["快照性质", "导出日", "源版本", "工具版本"] + [c[1] for c in COLS])
        for r in rows:
            w.writerow(["演示非真实" if mode == "demo" else "账本快照非实时",
                        today.isoformat(), source_hash, VERSION] + [safe_cell(r.get(k)) for k, _, _ in COLS])


def _is_reparse(path):
    p = Path(path)
    try:
        st = os.lstat(p)
    except (OSError, ValueError):
        return False
    if stat.S_ISLNK(st.st_mode):
        return True
    return bool(getattr(st, "st_file_attributes", 0)
                & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))


def _resolve_outdir(registry, demo_dir):
    if registry is not None:
        registry = Path(registry).resolve(strict=True)
        require(registry.is_file() and registry.name == "registry.md", "需要实际registry.md")
        require(not _is_reparse(registry), "拒绝符号链接账本")
        outdir = registry.parent / "views"
        require(not _is_reparse(outdir), "拒绝指向其他目录的views链接")
        outdir.mkdir(parents=True, exist_ok=True)
        require(outdir.resolve().parent == registry.parent.resolve(), "导出目录越界")
        return registry, outdir
    outdir = Path(demo_dir)
    require(not _is_reparse(outdir), "拒绝符号链接导出目录")
    outdir.mkdir(parents=True, exist_ok=True)
    return None, outdir


def export(snapshot, registry=None, demo_dir=None, fmt="auto", today=None):
    require((registry is None) != (demo_dir is None), "须且只能选择真实registry或演示目录")
    registry, outdir = _resolve_outdir(registry, demo_dir)
    if registry is not None:
        today = datetime.now(CN).date() if today is None else today
    else:
        today = today or datetime.now(CN).date()
    rows, follows, reviews = validate(snapshot, today, registry)
    if fmt == "auto":
        try:
            from openpyxl import Workbook as _check  # noqa: F401
            fmt = "xlsx"
        except ImportError:
            fmt = "csv"
    require(fmt in {"csv", "xlsx"}, "无效导出格式")
    mode = snapshot["mode"]
    source_hash = snapshot.get("source_sha256", "")
    dest = outdir / (("演示_" if mode == "demo" else "") + "求职总表." + fmt)
    require(not _is_reparse(dest), "拒绝覆盖符号链接总表")
    fd, name = tempfile.mkstemp(prefix=".jobview-", suffix="." + fmt, dir=str(outdir))
    os.close(fd)
    tmp = Path(name)
    try:
        if fmt == "xlsx":
            build_xlsx(tmp, rows, follows, reviews, today, mode, source_hash)
            import zipfile
            with zipfile.ZipFile(tmp) as z:
                require(z.testzip() is None and "xl/workbook.xml" in z.namelist(), "xlsx完整性校验失败")
        else:
            write_csv(tmp, rows, today, mode, source_hash)
        if registry is not None:
            require(sha(registry) == source_hash, "导出期间源账本改变，旧总表保留")
        os.replace(str(tmp), str(dest))
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
    return {"file": str(dest), "format": fmt, "mode": mode, "as_of": today.isoformat(),
            "rows": len(rows), "counts": {b: sum(r["view"] == b for r in rows) for b in BUCKETS},
            "source_sha256": source_hash, "version": VERSION,
            "note": "CSV仅岗位总览；旧xlsx如存在不代表本次已更新" if fmt == "csv" else "快照不是实时招聘状态"}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("snapshot", type=Path)
    m = p.add_mutually_exclusive_group(required=True)
    m.add_argument("--registry", type=Path)
    m.add_argument("--demo-dir", type=Path)
    p.add_argument("--format", choices=["auto", "xlsx", "csv"], default="auto")
    args = p.parse_args()
    try:
        data = json.loads(args.snapshot.read_text(encoding="utf-8-sig"))
        result = export(data, args.registry, args.demo_dir, args.format)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except Exception as exc:
        print("导出未完成，未覆盖旧总表：" + str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
