# 记忆、检索与跨 Agent 交接规范（WSL2 Ubuntu / bash 环境）
- 运行环境：WSL2 Ubuntu（命令行使用 bash）
- Obsidian 本地知识库路径：`/mnt/d/Obsidian/AgentKB`（对应 Windows 的 `D:\Obsidian\AgentKB`）
- 任务归档目录（Prompt 软约定，仅允许写入此目录）：`/mnt/d/Obsidian/AgentKB/00_Inbox/Agent_Tasks/`
- 本地临时目录：当前项目根目录下的 `.agent-tmp/`（项目位于 `/mnt/d/...` 下的 Windows 盘；严禁将临时日志或交接单写入 Obsidian）
- 换行符约定：读写 `.md` 文件保持 UTF-8（无 BOM）+ LF 换行符，确保与 Windows 侧 Agent 兼容。
- 核心 Skill 文件路径：`/mnt/d/AgentConfig/skills/obsidian-memory-handoff/SKILL.md`（或 WSL 内软链接路径）

## 触发条件（满足以下任意一项时，立即加载并严格执行 `obsidian-memory-handoff` Skill）
1. **检索历史知识**：需要查阅过往项目架构、踩坑记录或复用旧方案时（优先调用 Obsidian RAG MCP 工具 `search_vault`；服务不可用时降级为本地文件检索）。
2. **会话交接**：用户输入“交接”/“保存进度”口令时；或当你发现当前对话已经很长、推进了多轮且存在遗忘早期细节的风险时，**先主动提醒用户确认**，获确认后再生成交接单。
3. **恢复进度**：新会话启动且用户输入“恢复进度”，或检测到当前项目 `.agent-tmp/handoff.md` 存在并经用户确认需要接续时（支持接手 Windows 侧 Agent 生成的交接单）。
4. **归档与安全清理**：任务彻底完成并经用户验收时，提炼归档至 Obsidian Inbox，并在完成路径安全校验与用户确认后用 bash 清理 `.agent-tmp/`。
