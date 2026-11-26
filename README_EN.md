# Obsidian × Multi-AI-Agent Local Knowledge Base & RAG Collaboration

<p align="center">
  <strong>English</strong> | <a href="./README.md">简体中文</a>
</p>

A production-tested local knowledge-base and cross-agent handoff architecture for **Windows (PowerShell) + WSL2 (Ubuntu)** hybrid environments. It enables **Antigravity, Codex CLI, Claude Code / Bao Code, DeepSeek Harness, WorkBuddy, Cline, and Hermes** to share one Obsidian long-term memory vault, one standardized handoff protocol, and one local semantic search backend (`Chroma + FastAPI + MCP`) — following the principle: **"Ephemeral scratch state, structured long-term memory."**

<!-- Screenshot placeholder: place your verification screenshots in docs/images/ and uncomment below -->
<!-- ![Obsidian Agent KB Demo](./docs/images/demo-overview.png) -->
> 📸 **Screenshot Placeholder**: Drop your Obsidian Graph filter, MCP health-check, and cross-agent handoff screenshots into [`docs/images/`](./docs/images/) and link them above.

---

## Key Features

- **Version Control as the Real Safety Net**: Distinguishes prompt-level conventions from hard filesystem guarantees — mandates **Obsidian Git auto-backup** and verified rollback before any agent touches your vault.
- **Zero-Residue Scratch Directory**: Ephemeral logs and handoff notes live strictly inside `<project>/.agent-tmp/` (ignored via global `.gitignore`) and are deleted after archive verification and triple path validation.
- **Clean Knowledge Graph**: Agent-generated task summaries land exclusively in `00_Inbox/Agent_Tasks/`, hidden from Obsidian Graph View via `-path:00_Inbox`.
- **Cross-Agent Relay**: Every Windows and WSL2 agent shares one single-source `SKILL.md` and one `.agent-tmp/handoff.md` format (**UTF-8 without BOM + LF**), allowing Agent A to hand off seamlessly to Agent B.
- **Local RAG with Graceful Fallback**: A persistent WSL2 `Chroma + FastAPI (/search)` service wrapped by a Stdio MCP server (`search_vault`); automatically falls back to local filename / Frontmatter filtering if the service is offline.

---

## Architecture Overview

```text
+-------------------------------------------------------------------+
|  Windows AI Agents (PowerShell)                                   |
|  Antigravity / Codex CLI / Claude Code / DSH / WorkBuddy / Cline  |
|   ├── Global rules pointing to the single-source SKILL.md         |
|   ├── Copied skills/obsidian-memory-handoff/SKILL.md              |
|   └── MCP Client (stdio: wsl.exe -d Ubuntu -- .../mcp_server.py)  |
+---------------------------+---------------------------------------+
                            |
     Shared Windows Drive   |  wsl.exe stdio / localhost:8765
                            v
+-----------------------------------+   +---------------------------+
| Shared Windows Storage (UTF-8 LF) |   | WSL2 Ubuntu (systemd)     |
| ├── D:\Obsidian\AgentKB\          |<--| ├── obsidian-rag.service  |
| │   ├── 00_Inbox\Agent_Tasks\     |   | │   ├── server.py (:8765) |
| │   ├── 10_Projects\              |   | │   ├── indexer.py        |
| │   └── 20_Knowledge\             |   | │   └── mcp_server.py     |
| ├── D:\AgentConfig\skills\...     |   | └── Hermes (bash Agent)   |
| └── D:\Projects\<proj>\.agent-tmp\|   |     └── symlink SKILL.md  |
+-----------------------------------+   +---------------------------+
```

---

## Safety Baseline (Mandatory First Step)

> Restricting agents to `00_Inbox/Agent_Tasks/` is a **prompt-level convention**, not an OS permission boundary. Version control is your only reliable safety net:

1. Create an ASCII-only Obsidian vault on Windows (recommended: `D:\Obsidian\AgentKB`), run `git init`, and set `git config core.autocrlf input`.
2. Install and enable the **Obsidian Git** plugin with periodic auto-commits (e.g., every 10 minutes, `autoBackupAfterFileChange: true`; set `disablePush: true` if using local-only commits).
3. Test viewing a diff and rolling back a note before letting any agent write to the vault.
4. Add `-path:00_Inbox` to Obsidian Graph View → Filters so daily agent logs never clutter your knowledge graph.

---

## Windows + WSL2 Path Conventions

| Purpose | Windows Agent (PowerShell) | WSL2 Agent (bash) |
| :--- | :--- | :--- |
| Obsidian Vault | `D:\Obsidian\AgentKB` | `/mnt/d/Obsidian/AgentKB` |
| Agent Archive Inbox | `D:\Obsidian\AgentKB\00_Inbox\Agent_Tasks\` | `/mnt/d/Obsidian/AgentKB/00_Inbox/Agent_Tasks/` |
| Project Handoff File | `D:\Projects\<project>\.agent-tmp\handoff.md` | `/mnt/d/Projects/<project>/.agent-tmp/handoff.md` |
| Single-Source Skill | `D:\AgentConfig\skills\obsidian-memory-handoff\SKILL.md` | `/mnt/d/AgentConfig/skills/obsidian-memory-handoff/SKILL.md` |

- **Keep collaborative projects on a Windows drive** so both Windows and WSL2 agents read/write the exact same `.agent-tmp/handoff.md`.
- **Encoding & Line Endings**: Standardize on **UTF-8 (no BOM) + LF** across all Markdown and config files.
- **Global `.gitignore`**: Copy `templates/gitignore-global.txt` to `C:\Users\<YOUR_USER>\.gitignore_global` and enable it globally:
  ```powershell
  git config --global core.excludesfile "C:/Users/<YOUR_USER>/.gitignore_global"
  ```

---

## Deploying the WSL2 Local RAG Service

### 1. Install Dependencies (`mcp==1.30.0` Pinned)
```bash
mkdir -p ~/obsidian-rag
cp rag-service/*.py rag-service/requirements.txt rag-service/start_server.sh rag-service/.env.example ~/obsidian-rag/
cd ~/obsidian-rag
cp .env.example .env   # Adjust VAULT_PATH and PORT as needed
chmod +x start_server.sh

python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```
> **Note**: `mcp_server.py` targets the MCP Python SDK v1 API, so `requirements.txt` pins `mcp==1.30.0`. Once `BAAI/bge-small-zh` is cached locally, keep `HF_HUB_OFFLINE=1` enabled in `.env` for sub-second offline model loading.

### 2. Build the Initial Index
```bash
cd ~/obsidian-rag
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 .venv/bin/python indexer.py
```

### 3. Enable the `systemd --user` Service
```bash
mkdir -p ~/.config/systemd/user
cp rag-service/obsidian-rag.service.example ~/.config/systemd/user/obsidian-rag.service
# Replace <WSL_USER> with your actual WSL username
systemctl --user daemon-reload
systemctl --user enable --now obsidian-rag.service
```

### 4. Verify Connectivity from Windows PowerShell
```powershell
curl.exe -s --noproxy "*" http://localhost:8765/health
curl.exe -s --noproxy "*" http://localhost:8765/stats
```

---

## Multi-Agent Configuration Matrix

Store `skills/obsidian-memory-handoff/SKILL.md` as your single source of truth at `D:\AgentConfig\skills\obsidian-memory-handoff\SKILL.md`, then wire each agent:

| Agent | Environment | Global Rule File | Skill Integration | MCP Config / Template |
| :--- | :--- | :--- | :--- | :--- |
| **Antigravity** | Windows | `C:\Users\<YOUR_USER>\.gemini\config\GEMINI.md` | Copy to `~\.gemini\config\skills\obsidian-memory-handoff\SKILL.md` | `~\.gemini\config\mcp_config.json` |
| **Codex CLI** | Windows | `C:\Users\<YOUR_USER>\.codex\AGENTS.md` | Copy to `~\.codex\skills\obsidian-memory-handoff\SKILL.md` | `templates/mcp-configs/codex-config.toml.example` |
| **Claude Code / Bao Code** | Windows | `C:\Users\<YOUR_USER>\.claude\CLAUDE.md` | Copy to `~\.claude\skills\obsidian-memory-handoff\SKILL.md` | `templates/mcp-configs/claude-mcp.json.example` |
| **DeepSeek Harness** | Windows | `C:\Users\<YOUR_USER>\.dsh\prompt-inject.md` (append) | Reference single-source path in rules | `templates/mcp-configs/dsh-mcp-params.txt` (UI input) |
| **WorkBuddy (Local)** | Windows | `C:\Users\<YOUR_USER>\.workbuddy\SOUL.md` (append) | Copy to `~\.workbuddy\skills\obsidian-memory-handoff\SKILL.md` | UI input (or fallback search) |
| **Cline** | Windows | `C:\Users\<YOUR_USER>\Documents\Cline\Rules\` | Reference single-source path in rules | `cline_mcp_settings.json` |
| **Hermes** | WSL2 | `~/.hermes/SOUL.md` (append WSL2 rules) | `ln -s /mnt/d/AgentConfig/skills/obsidian-memory-handoff/SKILL.md ~/.hermes/skills/obsidian-memory-handoff/SKILL.md` | `~/.hermes/config.yaml` |

---

## End-to-End Workflow & Daily Triggers

```mermaid
flowchart TD
    Start["Start Task / New Session"] --> A1["Mode A: Retrieve Past Knowledge"]
    A1 --> A2{"WSL2 RAG MCP Available & Hits Found?"}
    A2 -- "Yes" --> A3["Call search_vault & Map Vault Path"]
    A2 -- "No (Fallback)" --> A4["Filter Vault by Filename & Frontmatter"]
    A3 --> Work["Read Top 1-2 Notes & Execute Task"]
    A4 --> Work

    Work --> CheckLong{"Pause / Long Conversation?"}
    CheckLong -- "Yes (Trigger or Confirmed Reminder)" --> B1["Mode B: Write .agent-tmp/handoff.md (UTF-8 + LF)"]
    B1 --> C1["Mode C: New Session or Another Agent ('Resume Progress')"]
    C1 --> Work

    CheckLong -- "No, Task Accepted" --> D1["Mode D: Distill Summary to 00_Inbox/Agent_Tasks/"]
    D1 --> D2{"Archive File Exists & Size > 0?"}
    D2 -- "No" --> Abort["Abort Cleanup Immediately & Alert User"]
    D2 -- "Yes" --> D3["Print Target Path + Triple Validation + User Confirm"]
    D3 --> D4["Safely Remove .agent-tmp/ via OS-Specific Command"]

    D4 --> Weekly["Weekly Inbox Review (10-15 min)"]
    Weekly --> W1["Promote Reusable Notes to 20_Knowledge/ & Link 10_Projects/"]
    Weekly --> W2["Archive or Delete One-Off Trivial Logs"]
```

| Mode | Trigger Phrase / Timing | Behavior |
| :--- | :--- | :--- |
| **Mode A · Retrieve** | "Search Obsidian for past notes on X" | Calls `obsidian-rag` MCP `search_vault` first; falls back to local filename / Frontmatter scan if unavailable |
| **Mode B · Handoff** | "Handoff" / "Save progress" (or confirmed reminder on long sessions) | Writes concise `.agent-tmp/handoff.md` (UTF-8 + LF; never written into Obsidian) |
| **Mode C · Resume** | Start a new session (same or different agent) and say "Resume progress" | Reads `.agent-tmp/handoff.md`, confirms state, and continues immediately from Next Action |
| **Mode D · Archive & Clean** | "Task accepted, archive and clean up" | Writes structured note to `00_Inbox/Agent_Tasks/YYYY-MM-DD-summary.md` → verifies non-empty → prints absolute path, validates, confirms, and deletes `.agent-tmp/` |

---

## Weekly Inbox Hygiene (10–15 Minutes)

1. Review newly archived task notes in `D:\Obsidian\AgentKB\00_Inbox\Agent_Tasks\`.
2. **Promote**: Move genuinely reusable troubleshooting notes and architectural decisions into `20_Knowledge/`, linking them from the corresponding `10_Projects/` MOC.
3. **Prune**: Archive or delete trivial one-off logs to keep RAG retrieval signal-to-noise high.

---

## Common Operations Commands

```bash
# Check RAG service status & logs
systemctl --user status obsidian-rag.service
journalctl --user -u obsidian-rag.service -n 50 --no-pager

# Full clean re-index
cd ~/obsidian-rag
systemctl --user stop obsidian-rag.service
rm -rf chroma_db *state*.json
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 .venv/bin/python indexer.py
systemctl --user start obsidian-rag.service

# Optional live file watcher
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 .venv/bin/python indexer.py watch
```

## License

[MIT](./LICENSE)
