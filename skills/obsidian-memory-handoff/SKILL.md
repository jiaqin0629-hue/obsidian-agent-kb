---
name: obsidian-memory-handoff
description: 管理本地 Obsidian 知识库的 RAG 优先检索、跨 Agent 会话交接（Handoff）、新会话恢复（Resume），以及任务完成后的结构化归档与带校验的本地缓存清理。适配 Windows (PowerShell) 与 WSL2 (bash) 双环境。
---

# Obsidian 记忆、交接与归档工作流（双环境通用版）

## 环境路径约定
- **Windows Agent（Antigravity / Codex CLI / Cline，PowerShell）**：
  - Vault：`D:\Obsidian\AgentKB`
  - Inbox 归档目录：`D:\Obsidian\AgentKB\00_Inbox\Agent_Tasks\`
  - 项目临时目录：`<当前项目根目录>\.agent-tmp\`
- **WSL2 Agent（Hermes，bash）**：
  - Vault：`/mnt/d/Obsidian/AgentKB`
  - Inbox 归档目录：`/mnt/d/Obsidian/AgentKB/00_Inbox/Agent_Tasks/`
  - 项目临时目录：`<当前项目根目录>/.agent-tmp/`
- **安全声明**：仅写 Inbox 目录属于工作流约定，严禁修改 `10_Projects/` 或 `20_Knowledge/` 下的既有笔记（除非用户明确指令）。

根据当前触发场景，严格执行以下对应模式：

---

## 模式 A：按需检索（Retrieve · RAG 优先）
**触发时机**：需要查阅历史项目架构、过往报错解法或复用旧方案时。
1. **优先调用 RAG MCP 工具**：
   - 先调用已接入的 Obsidian RAG MCP 搜索工具（底层 Chroma + FastAPI `/search`）进行语义/关键词检索。
   - 若返回的文档路径格式与当前系统不一致（如 Windows Agent 收到 `/mnt/d/...`），先做盘符路径映射再读取原文。
2. **降级兜底（Fallback）**：
   - 若 RAG 返回无结果，或服务不可用/连接超时，则提示用户 RAG 不可用，并自动退回文件系统检索：先在当前环境对应的 Vault 路径下按文件名、标签或 YAML Frontmatter 摘要筛选，禁止一次性读取整个目录。
3. **精准提取**：仅读取最相关的 1~2 篇 `.md` 正文，提取关键结论后继续当前任务。

---

## 模式 B：会话交接（Handoff · 口令触发 + 过长提醒）
**触发时机**：
- 用户明确输入“交接”/“保存进度”等口令；
- 或你察觉对话轮次过多、上下文变长可能丢失早期细节时，**先向用户发出提醒**，待用户确认后再执行。

**执行步骤**：
1. 在当前项目根目录下创建或覆写 `.agent-tmp/handoff.md`（Windows 为 `.agent-tmp\handoff.md`；**严禁写入 Obsidian**）。
2. 为支持跨 Agent 接力（例如 Windows Agent 生成，WSL Hermes 恢复），必须使用 UTF-8 + LF 换行符，内容控制在 500~1000 字以内，**所有 Agent 严格遵守以下统一格式**：

```markdown
# 任务交接单（Handoff）
- **生成时间**：YYYY-MM-DD HH:mm
- **交接来源 Agent**：[例如 Antigravity / Codex CLI / Cline / Hermes]
- **关联项目**：[[项目名称]]

## 1. 最终目标
一句话说明本次任务的终极验收标准。

## 2. 已完成部分
- [x] 已完成的具体模块/步骤（附带相对项目根目录的文件路径，如 `src/api/auth.ts`，避免写死单系统盘符）

## 3. 当前卡点与关键决策
- 已排除的错误方案（防止接盘 Agent 重复踩坑）
- 当前报错信息、未解决的依赖或待确认事项

## 4. 下一步明确动作（Next Action）
1. 接盘 Agent 启动后第一件要做的事（具体到相对文件路径、函数名或命令）
2. 紧接着需要验证的预期结果
```

3. 写入完成后向用户输出：“交接单已生成至 `.agent-tmp/handoff.md`，请开启新会话（或切换其他 Agent）并输入‘恢复进度’继续。”

---

## 模式 C：新会话恢复（Resume · 支持跨 Agent 接力）
**触发时机**：新会话启动，用户输入“恢复进度”，或检测到 `.agent-tmp/handoff.md` 存在且用户确认接续。
1. 读取当前项目根目录下的 `.agent-tmp/handoff.md`。
2. 用 2~3 句话向用户确认当前进度、已排除的坑以及下一步计划。
3. **直接从「下一步明确动作」开始执行**，不要重复已完成的工作。

---

## 模式 D：任务归档与安全清理（Archive & Safe Clean）
**触发时机**：任务彻底完成并经用户验收通过时。

### 第 1 步：提炼归档至 Obsidian Inbox
1. 结合 `.agent-tmp/handoff.md`（若存在）和本次会话成果，压缩成结构化笔记，写入当前环境对应的 `00_Inbox/Agent_Tasks/YYYY-MM-DD-任务简述.md`。
2. 强制包含以下 YAML Frontmatter，只写结论与可复用经验，**禁止粘贴大段原始报错堆栈或无意义的试错流水账**：

```markdown
---
type: agent-task
project: "[[项目名称]]"
agent: "[主要执行 Agent 名称]"
date: YYYY-MM-DD
status: completed
tags: [backend, bugfix]
---
## 任务目标
一句话说明解决了什么问题。

## 核心改动与决策
- 关键修改点与涉及的相对文件路径
- 核心技术选型或架构决策原因

## 踩坑与可复用经验
- 本次遇到的典型问题及最终解法（供每周手动整理时挑入 20_Knowledge）
```

### 第 2 步：归档校验 + 路径安全校验 + 清理 `.agent-tmp`
1. **校验归档成功**：先确认 Obsidian 目标 `.md` 文件已成功创建且文件大小大于 0。若未成功，**立即中止清理**。
2. **打印并校验待删路径**：在执行任何删除命令前，必须先打印将要删除的绝对路径，并校验同时满足：
   - 该目录真实存在；
   - 该目录严格位于当前项目根目录内；
   - 该目录名确为 `.agent-tmp`。
3. **首次运行必须等待用户确认**：在首次执行清理（或校验存在任何疑点）时，向用户展示待删绝对路径并等待明确确认后，再执行对应环境的清理命令：

- **Windows（PowerShell）**：
```powershell
$projRoot = (Get-Location).Path
$target = Join-Path $projRoot ".agent-tmp"
Write-Host "待清理绝对路径: $target"
if ((Test-Path $target) -and ($target.StartsWith($projRoot)) -and ((Split-Path $target -Leaf) -eq ".agent-tmp")) {
    Remove-Item -Path $target -Recurse -Force
    Write-Host "已安全清理: $target"
} else {
    Write-Error "安全校验未通过，已中止删除！"
}
```

- **WSL2 / Hermes（bash）**：
```bash
proj_root="$(pwd -P)"
target="${proj_root}/.agent-tmp"
echo "待清理绝对路径: ${target}"
if [ -d "${target}" ] && [ "$(dirname "${target}")" = "${proj_root}" ] && [ "$(basename "${target}")" = ".agent-tmp" ]; then
    rm -rf -- "${target}"
    echo "已安全清理: ${target}"
else
    echo "安全校验未通过，已中止删除！" >&2
    exit 1
fi
```
