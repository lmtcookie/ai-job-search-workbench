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
- 符号链接数据目录/导出目录拒绝、导出目录越界检查
- 并发锁阻断、陈旧锁回收
- 导出期间账本变化保留旧总表、失败时无临时文件残留
- 导出不改写账本
- 账本缺失/损坏/多 JSON 块/缺字段
- 写入权限不足（POSIX）
- 文档版本一致性、隐私扫描、`.gitignore` 覆盖、许可证

## 实际结果

见下方“最近一次执行”。

### 最近一次执行（本地，2026-12-01）

- 命令：`python -m unittest discover -s tests`
- 结果：**Ran 46 tests — OK (skipped=3)**，耗时约 6 秒
- 跳过项：Windows 创建符号链接需管理员特权（2 项）、POSIX 只读目录权限（1 项）；这三项由 CI 的 ubuntu 任务执行
- 隐私扫描：`python tests/privacy_scan.py` → **OK，0 命中**
- 手工验收：`init` → `doctor` → `check` → `export` 全链路成功，生成七页签 Excel（`openpyxl` 3.1.5）

## 未执行 / 未验收

- WorkBuddy / DSH / OpenClaw / Codex 的真实客户端安装：未执行，标记待验收
- macOS 实机：未执行
