# 测试报告

## 环境

- 本地：Windows，Python 3.12.14，openpyxl 3.1.5
- CI：GitHub Actions `ubuntu-22.04` / `ubuntu-24.04` / `windows-latest` × Python 3.9 / 3.12（外加隐私扫描任务）
- 所有测试使用临时目录与合成数据，不含真实履历

## 覆盖场景

- 首次初始化、重复初始化不覆盖、已有账本保护
- 两个工作区隔离、中文与空格路径
- 空账本、300 条、1000 条合成岗位导出
- 七页签 Excel 实际重新打开、CSV 备用与降级标注
- 无 openpyxl 自动降级
- 重复岗位编号、重复平台职位 ID、非法日期、非法枚举、非法编号、非法链接、空字节、超长文本
- Excel 公式注入转义
- 符号链接 / Windows Junction / 悬空链接：工作区、`job-search-data`、`profile.md`、`registry.md`、`evidence`、`backups`、`views`、锁文件、导出目标
- 备份目录越界（V2.0.2 新增）
- doctor 探针：已有同名文件、符号链接目标、并发调用（V2.0.2 新增）
- 文件锁：活锁跨陈旧阈值仍生效、死锁文件不阻塞、超时上界、锁文件链接拒绝（V2.0.2 重写）
- 导出期间账本变化保留旧总表、失败时无临时文件残留
- 导出不改写账本
- 账本缺失/损坏/多 JSON 块/缺字段
- 写入权限不足（POSIX）
- `.gitattributes` LF 规范、源码 ZIP 与 Skill ZIP 逐文件字节一致（V2.0.2 新增）
- 文档版本一致性、隐私扫描、`.gitignore` 覆盖、许可证

## 修复前 / 修复后对照

用 V2.0.1 源码（提交 `6de45c1`）运行 V2.0.2 新增用例，确认缺陷可复现：

| 用例 | V2.0.1 | V2.0.2 |
| --- | --- | --- |
| `test_backups_directory_link_rejected` | FAIL（返回 0，账本写入工作区外） | PASS |
| `test_never_overwrites_existing_probe_name` | FAIL（已有 `.write-probe` 被覆盖后删除） | PASS |
| `test_long_running_lock_survives_old_mtime` | FAIL（有效锁被按年龄删除） | PASS |

## 实际结果

### 最近一次执行（本地，2026-12-01）

- 命令：`python -m unittest discover -s tests`
- 结果：**Ran 61 tests — OK (skipped=5)**，耗时约 12 秒
- 跳过项：Windows 创建文件符号链接需特权（4 项）、POSIX 只读目录权限（1 项）；由 CI 的 Ubuntu 任务执行
- 隐私扫描：`python tests/privacy_scan.py` → **OK，0 命中**
- 打包校验：`python tools/build_release.py --out dist` → 源码 ZIP / Skill ZIP / 纯聊天版逐文件 SHA256 一致
- 手工验收：`init` → `doctor` → `check` → `export` 全链路成功，生成七页签 Excel（`openpyxl` 3.1.5）

### CI

本次提交触发的 GitHub Actions 运行结果见仓库 Actions 页面；发布前已确认全部任务通过。

## 未执行 / 未验收

- WorkBuddy / DSH / OpenClaw / Codex 的真实客户端安装：未执行，标记待验收
- macOS 实机：未执行
- 路径检查不是操作系统沙箱，无法防御已获得工作区写权限的进程
