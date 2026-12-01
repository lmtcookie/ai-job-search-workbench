# 发布操作（由获授权的 Agent 执行）

本文件描述维护者发布 V2.0.2 的流程，不针对任何个人环境。

1. 在仓库副本中操作，不触碰用户的私人工作区。确认目标仓库、可见性与许可证（本仓库为 MIT）。
2. 发布前自查：源码、`gitignore`、附件、暂存区、Git 历史与提交作者；禁止上传个人资料、真实账本、凭据、缓存、导出文件。运行 `python -m unittest discover -s tests` 与 `python tests/privacy_scan.py`，通过才继续。
3. 确认本地分支与远端一致；已有同名 tag 或 Release 时停止并确认，不强推、不覆盖。
4. 更新版本号与文档（README、AGENTS、SKILL、CHAT、CHANGELOG、TEST_REPORT、审计报告），确保源码、Skill ZIP、纯聊天版使用相同版本与业务规则。
5. 提交并推送 `main`：
   ```sh
   git add --all
   git diff --cached --stat
   git commit -m "Release V2.0.2: security patch"
   git push origin main
   ```
6. 用统一打包脚本从 **Git 提交内容** 生成全部产物（禁止从工作区直接压缩，避免换行差异）：
   ```sh
   python tools/build_release.py --out dist --rev HEAD
   ```
   脚本会输出 SHA256 清单，并逐文件验证信号 ZIP 与源码 ZIP 字节一致；任何不一致都会非零退出。
7. 创建预发布并上传三个附件：
   ```sh
   gh release create v2.0.2 --prerelease --target main \
     --title "AI 求职工作台 V2.0.2 Universal" --notes-file RELEASE_NOTES.md \
     dist/ai-job-search-workbench-2.0.2-source.zip \
     dist/job-search-workbench-2.0.2-skill.zip \
     dist/AI-Job-Search-Workbench-2.0.2-Chat-Instructions.md
   ```
   或使用 GitHub API 等价操作（附件名用 ASCII）。
8. 用匿名方式验证：仓库页、`README.md`、`LICENSE`、Release 页、三个附件均返回 200；附件 SHA256 与本地一致；CI 全绿。
9. 如实报告 URL、提交、CI 状态与未验收项；不把模拟测试标为真实平台验收。
