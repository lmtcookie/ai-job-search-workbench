# AI 求职工作台 V2.0.2 Universal

面向普通求职者的跨平台通用求职工作台：把岗位搜索、招聘真实性核验、个人匹配、公司口碑和求职进度管在一处。**不预设你的职业、行业、城市、学历或薪资**，一切以你本人确认的信息为准。

- 一个人一个独立工作区，数据只存本地，不上传
- 三种使用等级：纯聊天 / Skill 工作台 / Python 自动化
- 无需部署任何私人服务即可使用
- MIT 许可证

## 三个等级，按需选择

| 等级 | 需要什么 | 能做什么 |
| --- | --- | --- |
| **Level 1 纯聊天** | 什么都不装 | 条件梳理、JD 分析、匹配评估、公司调查、面试准备；不能保存时给可复制记录 |
| **Level 2 Skill 工作台** | 本仓库的 `skills/job-search-workbench/` + 文件读写 | 独立工作区、求职账本、去重编号、收藏/关注、投递与面试进度、中断恢复 |
| **Level 3 完整自动化** | Python 3.9+，Excel 需 openpyxl（可选） | `workbench.py` 固定入口、账本校验、七页签 Excel、CSV 降级 |

缺 Python 或 openpyxl 时自动降级，不会阻塞前两个等级。

## 快速开始

把仓库链接交给你的 Agent，并说：

```text
请阅读 <本仓库链接> 的 AGENTS.md，按我当前平台安装「AI 求职工作台 V2.0.2」，
然后引导我初始化一个属于我自己的独立工作区。
```

- **WorkBuddy**：下载 Release 里的 skill ZIP，用界面「导入技能」。
- **DeepSeek Harness / OpenClaw / Codex**：按客户端实际的技能目录安装，见 [AGENTS.md](AGENTS.md)。
- **任何聊天 AI**：直接用 Release 里的纯聊天版指令（`CHAT.md` / `*-Chat-Instructions.md`）。

各平台真实兼容状态见 [INSTALL.md](INSTALL.md)。

## 可选 Python（Level 3）

```sh
python skills/job-search-workbench/scripts/workbench.py init "我的求职工作区"
python skills/job-search-workbench/scripts/workbench.py check "我的求职工作区"
python skills/job-search-workbench/scripts/workbench.py export "我的求职工作区" --format auto
```

`init` 绝不覆盖已有文件；`export` 先校验再原子替换，失败保留旧总表。

## 工作区与数据隔离

```
job-search-data/
  profile.md    你本人确认的求职条件
  registry.md   唯一求职账本（JSON 代码块）
  evidence/     JD 与开放状态证据
  backups/      账本备份
  views/        导出的 Excel / CSV
```

每位用户使用自己的目录。仓库 `.gitignore` 已排除上述数据、简历、导出物、备份、日志、`.env` 与本地 IDE/智能体配置。**注意**：`.gitignore` 只对未跟踪文件生效，发布前仍需人工检查暂存区。

## 功能范围

- 职位名称 / 核心职责 / 目标企业三条搜索路径
- 招聘真实性与开放状态独立核验（E0/E1/E2 证据分级）
- 完整 JD 分析、基于真实经历的 A/B/C/D 匹配评级与独立行动建议
- 双休、加班、管理风险与员工口碑分项调查
- 稳定编号、岗位去重、收藏与公司关注
- 投递、HR 反馈、面试、Offer 与待办
- 长时间中断后按账本恢复
- 标准岗位报告与简洁日报
- 七页签 Excel 总表，CSV 备用

不包含：自动投递、自动联系 HR、简历上传、JobFinder 等第三方采集工具（只能作为可选扩展）。

## 版本与状态

- 当前版本：**V2.0.2**（预发布，安全补丁）
- V2.0.2 修复备份目录越界、doctor 探针覆盖、路径检查不统一、文件锁可靠性问题，并统一换行符使安装包与源码逐字节一致
- 真实客户端（WorkBuddy / DSH / OpenClaw / Codex）安装流程仍在逐端验收中，详见 [INSTALL.md](INSTALL.md) 的兼容性表
- 变更记录：[CHANGELOG.md](CHANGELOG.md)
- 安全问题与数据边界：[SECURITY.md](SECURITY.md)

## 许可

MIT，详见 [LICENSE](LICENSE)。
