# 发布操作（由获授权的 Agent 执行）

本文件描述维护者发布 V2.0.1 的流程，不针对任何个人环境。

1. 在仓库副本中操作，不触碰用户的私人工作区。确认目标仓库、可见性与许可证（本仓库为 MIT）。
2. 发布前自查：源码、`gitignore`、附件、暂存区、Git 历史与提交作者；禁止上传个人资料、真实账本、凭据、缓存、导出文件。运行 `python -m unittest discover -s tests` 与 `python tests/privacy_scan.py`，通过才继续。
3. 确认本地分支与远端一致；已有同名 tag 或 Release 时停止并确认，不强推、不覆盖。
4. 更新版本号与文档（README、AGENTS、SKILL、CHAT、CHANGELOG、TEST_REPORT），确保源码、Skill ZIP、纯聊天版使用相同版本与业务规则。
5. 提交并推送 `main`：
   ```sh
   git add --all
   git diff --cached --stat
   git commit -m "Release V2.0.1: generic, privacy-hardened"
   git push origin main
   ```
6. 从 `skills/job-search-workbench/` 重新打包 Skill ZIP（不要从私人工作区打包），确认 ZIP 内容与仓库源码一致，再创建预发布：
   ```sh
   gh release create v2.0.1 --prerelease --target main \
     --title "AI 求职工作台 V2.0.1 Universal" --notes-file RELEASE_NOTES.md \
     <skill-zip> <chat-md>
   ```
   或使用 GitHub API 等价操作。
7. 用匿名方式验证：仓库页、`README.md`、`LICENSE`、Release 页、两个附件均返回 200；附件 SHA256 与本地一致；CI 双平台通过。
8. 如实报告 URL、提交、CI 状态与未验收项；不把模拟测试标为真实平台验收。
