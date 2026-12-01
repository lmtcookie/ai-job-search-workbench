# 新手安装指南

三种用法，从最省事开始。装不上不会影响你使用纯聊天模式。

## 方式一：纯聊天（零安装）

1. 打开 Release 页，下载 `*-Chat-Instructions.md`（或直接打开仓库里的 `CHAT.md`）。
2. 复制全文，粘贴给任意聊天 AI。
3. 按它的问题回答你的真实情况即可。

适合：只想先试试、不想装任何东西、用手机。

## 方式二：Skill 工作台（推荐）

**WorkBuddy**

1. 打开 Release 页，下载 `job-search-workbench-<version>-skill.zip`。
2. 在客户端里找到「技能 / Skills」→「导入」。
3. 选择刚下载的 ZIP，确认导入。
4. 新建会话，说：「用求职工作台帮我初始化，工作区放在 <你的目录>」。

**DeepSeek Harness（DSH）**

1. 确认其技能目录（以客户端设置或文档为准，不同版本可能不同）。
2. 把 `skills/job-search-workbench/` 整个目录放进去（含 `references/`、`scripts/`）。
3. 重启或重新加载技能，新建会话验证技能是否可见。
4. 若客户端不支持自动注册，改为「显式读取模式」：每次会话把仓库内 `skills/job-search-workbench/SKILL.md` 指给助手。

**OpenClaw**

同上：整个技能目录放入其技能路径，不要只放 `SKILL.md`。

**Codex**

把 `SKILL.md` 与 `references/` 作为上下文提供给助手，让其按 SKILL.md 的规则执行（显式读取模式）。

**其他标准 Skill 客户端**

按客户端机制导入整个目录。若无法导入，使用显式读取模式。

## 方式三：完整自动化（可选）

需要 Python 3.9+；Excel 需要 `openpyxl`（可选，缺省降级 CSV）。

```sh
cd <你克隆或解压的目录>
python skills/job-search-workbench/scripts/workbench.py doctor "我的求职工作区"
python skills/job-search-workbench/scripts/workbench.py init "我的求职工作区"
python skills/job-search-workbench/scripts/workbench.py export "我的求职工作区" --format auto
```

`doctor` 会告诉你当前能力等级和导出格式，不会修改数据。

## 安装后怎么验证

- 让助手复述：当前等级（1/2/3）、工作区位置、账本是否为空。
- 有 Python 时运行 `check`，应返回 `"status": "valid"` 且 `jobs` 为 0。
- 运行一次 `export`，应生成七页签 Excel 或 CSV。

## 常见问题

**Q：会不会读到我其他目录的资料？**
不会。程序只读写你指定的工作区；路径越界与符号链接会被拒绝。

**Q：会上传我的数据吗？**
不会。脚本零网络。搜索由你的智能体执行，搜索时不要发送完整履历。

**Q：需要装 Python 吗？**
不需要。Level 1/2 都不依赖 Python。

**Q：能换工作区吗？**
可以，每次命令传入不同目录即可；不同工作区互不影响。

**Q：怎么升级？**
重新下载 Release 的 Skill ZIP 覆盖技能目录（先备份你的工作区），或 `git pull` 后重新导出。工作区数据与版本无关。

## 平台兼容状态

| 平台 | 安装方式 | 状态 |
| --- | --- | --- |
| 普通聊天 AI | 粘贴指令 | 可用（Level 1） |
| WorkBuddy | 导入 Skill ZIP | 理论兼容，待真机验收 |
| DeepSeek Harness（DSH） | 技能目录 / 显式读取 | 理论兼容，待真机验收 |
| OpenClaw | 技能目录 | 理论兼容，待真机验收 |
| Codex | 显式读取 | 理论兼容，待真机验收 |

未实测的平台不标注为「完全兼容」。
