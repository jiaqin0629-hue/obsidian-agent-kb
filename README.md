# Obsidian × 多 AI Agent 本地知识库与 RAG 协作方案

<p align="center">
  <a href="./README_EN.md">English</a> | <strong>简体中文</strong>
</p>

一套面向 **Windows (PowerShell) + WSL2 (Ubuntu)** 混合开发环境的本地知识库协作方案，让 **Antigravity、Codex CLI、Claude Code / Bao Code、DeepSeek Harness、WorkBuddy、Cline、Hermes** 等多个 AI Agent 共享同一套 Obsidian 长期记忆、统一的跨端交接单协议与本地语义检索（Chroma + FastAPI + MCP），实现 **「过程态用完即焚，结果态结构化入库」**。

<!-- 效果图占位：将你的验收截图放入 docs/images/ 后取消下方注释即可展示 -->
<!-- ![Obsidian Agent KB 演示效果图](./docs/images/demo-overview.png) -->
> 📸 **效果图预留位**：可将 Obsidian 图谱过滤、MCP 连通状态与跨 Agent 交接实测截图放入 [`docs/images/`](./docs/images/)，并在上方替换为实际图片路径。

---

## 核心特性

- **安全兜底优先**：明确区分 Prompt 软约定与版本控制硬兜底，要求先配置 Obsidian Git 自动备份再接入任何 Agent。
- **零冗余缓存**：过程日志与交接单仅写入项目根目录 `.agent-tmp/`（全局 `.gitignore` 忽略），任务验收归档后经路径三重校验安全清理。
- **避免图谱污染**：Agent 自动归档统一写入 `00_Inbox/Agent_Tasks/`，并在图谱过滤器中设置 `-path:00_Inbox`。
- **统一跨 Agent 接力**：所有 Agent 共用同一份 `SKILL.md` 单一源文件与 `.agent-tmp/handoff.md` 交接格式（UTF-8 无 BOM + LF），支持任意 Agent 写交接单、另一 Agent 无缝接盘。
- **本地 RAG + 自动降级**：WSL2 内运行 `Chroma + FastAPI (/search)` 与 Stdio MCP 包装层；服务不可用时自动降级为本地文件名 / Frontmatter 检索。

---

## 架构总览

```text
+-------------------------------------------------------------------+
|  Windows 侧多 AI Agent（PowerShell）                               |
|  Antigravity / Codex CLI / Claude Code / DSH / WorkBuddy / Cline  |
|   ├── 全局规则（指向单一源文件）                                   |
|   ├── 复制的 skills/obsidian-memory-handoff/SKILL.md               |
|   └── MCP Client (stdio: wsl.exe -d Ubuntu -- .../mcp_server.py)  |
+---------------------------+---------------------------------------+
                            |
           共享 Windows 盘  |  wsl.exe stdio / localhost:8765
                            v
+-----------------------------------+   +---------------------------+
| Windows 盘共享数据（UTF-8 + LF）   |   | WSL2 Ubuntu (systemd)     |
| ├── D:\Obsidian\AgentKB\          |<--| ├── obsidian-rag.service  |
| │   ├── 00_Inbox\Agent_Tasks\     |   | │   ├── server.py (:8765) |
| │   ├── 10_Projects\              |   | │   ├── indexer.py        |
| │   └── 20_Knowledge\             |   | │   └── mcp_server.py     |
| ├── D:\AgentConfig\skills\...     |   | └── Hermes (bash Agent)   |
| └── D:\Projects\<proj>\.agent-tmp\|   |     └── 软链接 SKILL.md    |
+-----------------------------------+   +---------------------------+
```

---

## 安全底线（第一优先前提）

> 规则中“仅允许写入 `00_Inbox/Agent_Tasks/`”属于 **Prompt 软约定**，并非操作系统级强制权限。真正的安全兜底只有版本控制：

1. 在 Obsidian 中新建纯英文路径仓库（推荐 `D:\Obsidian\AgentKB`），初始化 Git 仓库并设置 `git config core.autocrlf input`。
2. 安装并启用 **Obsidian Git** 插件，开启定时自动提交（建议每 10 分钟，`autoBackupAfterFileChange: true`；无远程仓库时开启 `disablePush: true`）。
3. 演练一次查看 Diff 与回滚，确认可随时还原后，再允许任何 Agent 读写 Vault。
4. 在 Obsidian 关系图谱 → 过滤器中填入 `-path:00_Inbox`，屏蔽 Agent 流水节点。

---

## Windows + WSL2 路径规范

| 路径用途 | Windows Agent（PowerShell） | WSL2 Agent（bash） |
| :--- | :--- | :--- |
| Obsidian Vault | `D:\Obsidian\AgentKB` | `/mnt/d/Obsidian/AgentKB` |
| 任务归档目录 | `D:\Obsidian\AgentKB\00_Inbox\Agent_Tasks\` | `/mnt/d/Obsidian/AgentKB/00_Inbox/Agent_Tasks/` |
| 项目交接单 | `D:\Projects\<项目>\.agent-tmp\handoff.md` | `/mnt/d/Projects/<项目>/.agent-tmp/handoff.md` |
| 唯一 Skill 源文件 | `D:\AgentConfig\skills\obsidian-memory-handoff\SKILL.md` | `/mnt/d/AgentConfig/skills/obsidian-memory-handoff/SKILL.md` |

- **项目必须放在 Windows 盘**：确保 Windows 侧与 WSL2 侧 Agent 读写的是同一份 `.agent-tmp/handoff.md`。
- **编码与换行符**：统一使用 **UTF-8（无 BOM）+ LF**，防止跨系统 Git diff 污染或 Frontmatter 解析异常。
- **全局 `.gitignore`**：将 `templates/gitignore-global.txt` 复制为 `C:\Users\<YOUR_USER>\.gitignore_global` 并执行：
  ```powershell
  git config --global core.excludesfile "C:/Users/<YOUR_USER>/.gitignore_global"
  ```

---

## 部署 WSL2 本地 RAG 常驻服务

### 1. 安装依赖（锁定 `mcp==1.30.0`）
```bash
mkdir -p ~/obsidian-rag
cp rag-service/*.py rag-service/requirements.txt rag-service/start_server.sh rag-service/.env.example ~/obsidian-rag/
cd ~/obsidian-rag
cp .env.example .env   # 按需修改 VAULT_PATH 等变量
chmod +x start_server.sh

python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```
> **注意**：`mcp_server.py` 基于 MCP Python SDK v1 API 编写，`requirements.txt` 已锁定 `mcp==1.30.0`；首次运行前请确保 `BAAI/bge-small-zh` 已下载到本地缓存，缓存就绪后在 `.env` 中启用 `HF_HUB_OFFLINE=1` 可实现秒级离线加载。

### 2. 建立初始索引
```bash
cd ~/obsidian-rag
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 .venv/bin/python indexer.py
```

### 3. 配置 systemd 用户常驻服务
```bash
mkdir -p ~/.config/systemd/user
cp rag-service/obsidian-rag.service.example ~/.config/systemd/user/obsidian-rag.service
# 将文件中的 <WSL_USER> 替换为你的 WSL 用户名
systemctl --user daemon-reload
systemctl --user enable --now obsidian-rag.service
```

### 4. 验证连通性
```powershell
# Windows PowerShell 实测
curl.exe -s --noproxy "*" http://localhost:8765/health
curl.exe -s --noproxy "*" http://localhost:8765/stats
```

---

## 多 Agent 配置一览表

先将 `skills/obsidian-memory-handoff/SKILL.md` 保存为 Windows 侧唯一源文件 `D:\AgentConfig\skills\obsidian-memory-handoff\SKILL.md`，再按需同步到各工具：

| Agent | 运行环境 | 全局规则文件 | Skill 接入方式 | MCP 配置文件 / 模板 |
| :--- | :--- | :--- | :--- | :--- |
| **Antigravity** | Windows | `C:\Users\<YOUR_USER>\.gemini\config\GEMINI.md` | 复制到 `~\.gemini\config\skills\obsidian-memory-handoff\SKILL.md` | `~\.gemini\config\mcp_config.json` |
| **Codex CLI** | Windows | `C:\Users\<YOUR_USER>\.codex\AGENTS.md` | 复制到 `~\.codex\skills\obsidian-memory-handoff\SKILL.md` | `templates/mcp-configs/codex-config.toml.example` |
| **Claude Code / Bao Code** | Windows | `C:\Users\<YOUR_USER>\.claude\CLAUDE.md` | 复制到 `~\.claude\skills\obsidian-memory-handoff\SKILL.md` | `templates/mcp-configs/claude-mcp.json.example` |
| **DeepSeek Harness** | Windows | `C:\Users\<YOUR_USER>\.dsh\prompt-inject.md`（末尾追加） | 规则中指向唯一源文件绝对路径 | `templates/mcp-configs/dsh-mcp-params.txt`（UI 手动填写） |
| **WorkBuddy（本地）** | Windows | `C:\Users\<YOUR_USER>\.workbuddy\SOUL.md`（末尾追加） | 复制到 `~\.workbuddy\skills\obsidian-memory-handoff\SKILL.md` | UI 手动填写（或走降级检索） |
| **Cline** | Windows | `C:\Users\<YOUR_USER>\Documents\Cline\Rules\` | 规则中指向唯一源文件绝对路径 | `cline_mcp_settings.json` |
| **Hermes** | WSL2 | `~/.hermes/SOUL.md`（末尾追加 WSL2 规则） | `ln -s /mnt/d/AgentConfig/skills/obsidian-memory-handoff/SKILL.md ~/.hermes/skills/obsidian-memory-handoff/SKILL.md` | `~/.hermes/config.yaml` |

---

## 日常 4 种模式使用口令与全流程闭环

```mermaid
flowchart TD
    Start["开始任务 / 新会话"] --> A1["模式 A：按需检索历史知识"]
    A1 --> A2{"WSL2 RAG MCP 是否可用且有结果?"}
    A2 -- "是" --> A3["调用 search_vault 语义检索并映射路径"]
    A2 -- "否（降级兜底）" --> A4["按文件名与 Frontmatter 本地筛选 Vault"]
    A3 --> Work["读取 1~2 篇关键笔记并执行开发任务"]
    A4 --> Work

    Work --> CheckLong{"需要中断 / 对话过长?"}
    CheckLong -- "是（口令或模型提醒确认）" --> B1["模式 B：写入 .agent-tmp/handoff.md（UTF-8 + LF）"]
    B1 --> C1["模式 C：新会话或切换另一 Agent 输入“恢复进度”"]
    C1 --> Work

    CheckLong -- "否，任务完成并验收" --> D1["模式 D：提炼结论写入 00_Inbox/Agent_Tasks/"]
    D1 --> D2{"校验归档文件存在且大小 > 0?"}
    D2 -- "否" --> Abort["立即中止清理并告警"]
    D2 -- "是" --> D3["打印待删绝对路径 + 三重路径校验 + 用户确认"]
    D3 --> D4["按环境命令安全删除 .agent-tmp/"]

    D4 --> Weekly["每周整理（10~15 分钟）"]
    Weekly --> W1["高价值经验晋升至 20_Knowledge/ 并关联 10_Projects/"]
    Weekly --> W2["一次性琐碎流水归档或删除"]
```

| 模式 | 触发口令 / 时机 | 执行行为 |
| :--- | :--- | :--- |
| **模式 A · 检索** | “先查一下 Obsidian 里关于 XX 的历史记录” | 优先调用 `obsidian-rag` MCP `search_vault`；服务不可用时自动降级为本地文件名 / Frontmatter 筛选 |
| **模式 B · 交接** | “交接” / “保存进度”（或对话过长时模型提醒确认） | 生成统一格式的 `.agent-tmp/handoff.md`（500~1000 字，UTF-8 + LF，不写入 Obsidian） |
| **模式 C · 恢复** | 新会话（可切换任意 Agent）输入“恢复进度” | 读取 `.agent-tmp/handoff.md`，复述进度并直接从「下一步明确动作」继续 |
| **模式 D · 归档清理** | “任务验收通过，归档并清理” | 提炼结论写入 `00_Inbox/Agent_Tasks/YYYY-MM-DD-任务简述.md` → 校验非空 → 打印待删绝对路径并经三重校验与确认后删除 `.agent-tmp/` |

---

## 每周 Inbox 整理习惯（10~15 分钟）

1. 打开 `D:\Obsidian\AgentKB\00_Inbox\Agent_Tasks\`，浏览本周 Agent 自动生成的任务笔记。
2. **提炼晋升**：把可复用的踩坑经验、架构决策移入 `20_Knowledge/`，并链接到对应的 `10_Projects/` 项目主文档。
3. **清理噪音**：一次性琐碎流水记录直接归档或删除，保持 RAG 向量库高信噪比。

---

## 常用运维命令

```bash
# 查看 RAG 服务状态与日志
systemctl --user status obsidian-rag.service
journalctl --user -u obsidian-rag.service -n 50 --no-pager

# 手动全量重建索引
cd ~/obsidian-rag
systemctl --user stop obsidian-rag.service
rm -rf chroma_db *state*.json
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 .venv/bin/python indexer.py
systemctl --user start obsidian-rag.service

# 开启实时文件监听模式（按需在 tmux / 独立服务中运行）
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 .venv/bin/python indexer.py watch
```

## License

[MIT](./LICENSE)
