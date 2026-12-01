# AI 求职工作台 V2.0 Universal
跨平台预发布重建版。适用于支持 Skill 或本地文件操作的 Agent；无需部署 OpenClaw 才能使用。
## 快速开始
将本仓库链接交给 Agent：“阅读 AGENTS.md，按当前平台安装求职工作台并引导初始化。”
WorkBuddy 可尝试导入 Release 中的 skill ZIP；DSH/OpenClaw/Codex 按客户端实际支持的技能目录安装。若无法自动导入，手动选择技能包。普通聊天 AI 可直接使用 `CHAT.md`。
## 可选 Python
Python 3.9+；Excel 需要 openpyxl（仅在用户授权后安装）。在仓库根目录运行：
```sh
python skills/job-search-workbench/scripts/workbench.py init "你的独立工作区"
python skills/job-search-workbench/scripts/workbench.py export "你的独立工作区"
```
不依赖 Python 的基础模式见 SKILL.md。真实数据留在独立工作区，不在源码仓库。
## 状态
重建版，非此前发行包的逐字恢复。真实客户端未验收；不包含 JobFinder 集成、个人版迁移或自动定时任务。
## 许可
以 MIT 许可证发布，详见 [LICENSE](LICENSE)。
