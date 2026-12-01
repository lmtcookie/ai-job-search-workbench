# 发布操作（由获授权的 Agent 执行）
1. 仅在本解压目录操作。确认 GitHub 已登录的账号、目标仓库名、公开可见性、许可证。没有明确公开许可或许可证决定时先询问；不要替用户选择许可证。
2. 检查全部源码、gitignore、附件及敏感信息；禁止上传外层压缩包、个人资料、历史账本、凭据、缓存。运行 `python -m unittest discover -s tests`（依赖安装需授权）。检查通过才继续。
3. 优先使用已授权 GitHub CLI：`gh auth status`，`gh repo view OWNER/ai-job-search-workbench`。如已有仓库，停止并确认更新方案，不覆盖、不强推。若未登录，使用官方交互登录，不索要密码或令牌。
4. 新仓库且已确认公开发布：在源码根目录 `git init -b main`，`git add --all`，`git diff --cached --stat`，检查暂存文件，`git commit -m "Initial universal preview"`，`gh repo create OWNER/ai-job-search-workbench --public --source=. --remote=origin --push`。命令需按实际环境调整；不修改全局 Git 配置。
5. 使用外层附带的 skill ZIP 和纯聊天版作为 Release 附件。确认 tag 不存在，执行 `gh release create v2.0.0 --prerelease --target main --title "AI 求职工作台 V2.0 Universal" --notes "重建预发布；真实客户端待验收" <skill ZIP实际路径> <纯聊天版实际路径>`。已有 tag 则停止确认。
6. 使用 `gh repo view`、`gh release view v2.0.0` 验证实际公开地址、提交、附件及预发布状态。报告真实 URL、CI 状态和未验收项。没有 CLI 可用时使用已授权浏览器操作；不能执行则报告阻塞，不冒充成功。
