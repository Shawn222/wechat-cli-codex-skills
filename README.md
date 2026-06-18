# WeChat CLI Codex Skills

[中文说明](#中文说明) | [English](#english)

## 中文说明

这是一组用于本地微信聊天记录分析的 Codex skills，基于 `wechat-cli` 查询本机微信数据，并生成聊天统计图、抽样材料、大模型证据包和 MBTI 风格沟通分析报告。

本仓库包含两个 skill：

- `wechat-cli-install`：安装、验证和初始化 `wechat-cli`，包含 Windows 上 pip 安装和 npm 残留清理经验。
- `wechat-mbti-chat-analysis`：分析指定微信好友的聊天记录，生成统计图、样本、关键词、LLM 证据包和 MBTI 沟通风格报告。

### 效果示意

以下示例基于本地真实分析输出的结构重新脱敏制作：已去除姓名、真实关键词、聊天原文、具体日期和任何可识别隐私信息。

![匿名聊天统计图](docs/demo/anonymized-stats.svg)

示例报告片段见：[docs/demo/anonymized-report.md](docs/demo/anonymized-report.md)

### Skill 1：wechat-cli-install

当用户提到本地微信聊天记录、微信导出、联系人、会话、未读消息、聊天分析等任务时，优先使用这个 skill 确认 `wechat-cli` 是否可用。

Windows 经验：

- Windows 版本优先使用上游 README 中的 Python/pip 安装方式。
- 如果曾经用 npm 安装过并出现缺包错误，可以清理 npm 残留，只保留 pip 安装的 `wechat-cli`。
- 不要只假设 `wechat-cli` 在 `PATH` 中，要主动确认真实可执行路径，例如 `%USERPROFILE%\path\to\wechat-cli.exe`。

### Skill 2：wechat-mbti-chat-analysis

当用户要求分析某个微信好友、聊天风格、相处方式、性格倾向或 MBTI 沟通模式时使用。

当前能力：

- 通过 `wechat-cli` 查询或导出本地聊天数据。
- 在 Windows 大数据量分析中优先使用快速 SQLite 抽取脚本，避免 `wechat-cli history/export` 在大量消息时过慢。
- 单次目标聊天支持最高 50,000 条消息。
- 清理明显脏数据：复制文本、正式通知、机器噪声、URL、代码、长段粘贴内容等。
- 数据统计同时统计双方聊天。
- MBTI、关键词、证据和抽样只分析指定好友本人。
- 默认至少抽样 MBTI 分析对象清洗后消息的 5%。
- 输出中文 SVG 聊天统计图。
- 生成较大的 `llm_context.md`，供大模型做二次深度分析。

输出文件通常包括：

- `report.md`：最终报告
- `stats.svg`：聊天统计图
- `sample.md`：抽样消息
- `llm_context.md`：大模型证据包
- `analysis.json`：结构化统计和分析结果
- `messages.json` 或 `messages.jsonl`：本地导出的消息数据

### 分析指标

这个 skill 不只统计消息数量，还会生成更丰富的互动指标：

- 双方发言数量
- 每个发送者的平均/中位消息长度
- 短句、长句占比
- 问句、感叹、笑/吐槽、表情、数字/时间表达占比
- 24 小时活跃分布
- 星期活跃分布
- 近 12 个月趋势
- 30 分钟会话切分
- 会话发起次数
- 跨人回复中位分钟
- MBTI 分析对象的主题桶
- 高频关键词和示例
- 分层证据组，供大模型进一步分析

### 安装方式

复制两个 skill 到本机 Codex skills 目录：

```powershell
Copy-Item -Recurse .\skills\wechat-cli-install "$env:USERPROFILE\.codex\skills\wechat-cli-install"
Copy-Item -Recurse .\skills\wechat-mbti-chat-analysis "$env:USERPROFILE\.codex\skills\wechat-mbti-chat-analysis"
```

然后重启 Codex 会话或重新加载 skills。

### 典型用法

```powershell
python %USERPROFILE%\.codex\skills\wechat-mbti-chat-analysis\scripts\fast_extract_chat.py --chat "好友名" --limit 50000 --output work/wechat-mbti-report/messages.jsonl
python %USERPROFILE%\.codex\skills\wechat-mbti-chat-analysis\scripts\analyze_chat.py work/wechat-mbti-report/messages.jsonl --contact-name "好友名" --sample-ratio 0.05 --output-dir work/wechat-mbti-report
```

然后用 `llm_context.md` 作为大模型二次分析的证据包。

### 隐私原则

这些 skills 面向用户自己的本地微信数据。不要把真实聊天导出、含有私人消息的报告、原始数据库或可识别联系人信息提交到公开仓库。

本仓库中的示意图和示例报告均已脱敏，仅用于展示输出形态。

## English

Codex skills for working with local WeChat chat records through `wechat-cli`.

This repository contains two skills:

- `wechat-cli-install`: install, verify, and initialize `wechat-cli`, with Windows-specific guidance.
- `wechat-mbti-chat-analysis`: analyze a specified WeChat friend's local chat history, generate statistics charts, sample messages, build an LLM evidence pack, and draft an MBTI-informed communication report.

### Demo

The demo artifacts are anonymized. Names, real keywords, message text, exact dates, and identifiable private details have been removed.

![Anonymized chat statistics](docs/demo/anonymized-stats.svg)

See the anonymized report excerpt: [docs/demo/anonymized-report.md](docs/demo/anonymized-report.md)

### wechat-cli-install

Use this skill when a user mentions local WeChat records, WeChat chat analysis, exporting WeChat history, contacts, sessions, unread messages, or any task that needs `wechat-cli`.

Important Windows note:

- On Windows, prefer the Python/pip installation path described by the upstream `wechat-cli` README.
- If npm-installed remnants exist and fail with missing package errors, remove those remnants and use the pip-installed `wechat-cli`.
- Verify the actual executable path instead of assuming `wechat-cli` is on `PATH`.

### wechat-mbti-chat-analysis

Use this skill when a user asks to analyze a WeChat friend, chat style, relationship communication, personality tendency, or MBTI-like communication pattern.

Current behavior:

- Queries or exports local chat data with `wechat-cli`.
- Uses a fast raw SQLite extractor for large Windows runs when normal `wechat-cli history/export` is too slow.
- Supports up to 50,000 messages per target chat.
- Cleans obvious copied, formal, machine, URL, code, and pasted dirty data.
- Counts and visualizes both sides of the private chat.
- Runs MBTI, keyword, evidence, and sampling analysis only on the specified friend.
- Samples at least 5% of the cleaned MBTI-subject messages.
- Generates Chinese SVG statistics charts.
- Builds a large `llm_context.md` evidence pack for second-pass LLM analysis.

Generated outputs include:

- `report.md`
- `stats.svg`
- `sample.md`
- `llm_context.md`
- `analysis.json`
- `messages.json` or `messages.jsonl` when exported

### Rich Analysis Defaults

The MBTI analysis skill is designed not to rely on a tiny excerpt. It generates:

- sender balance
- per-sender average and median message length
- short-message and long-message ratios
- question, exclamation, laugh/teasing, emoji, and numeric-expression ratios
- active hour and weekday distributions
- recent monthly trend
- 30-minute conversation sessions
- session initiators
- cross-sender reply latency
- topic buckets for the MBTI subject
- high-frequency keyword examples
- stratified evidence groups for LLM refinement

The advice section must be evidence-bound. If a suggestion could be copied unchanged to another friend, the skill instructs Codex to rewrite it using this friend's actual observed patterns.

### Installation

Copy the skill folders into your Codex skills directory:

```powershell
Copy-Item -Recurse .\skills\wechat-cli-install "$env:USERPROFILE\.codex\skills\wechat-cli-install"
Copy-Item -Recurse .\skills\wechat-mbti-chat-analysis "$env:USERPROFILE\.codex\skills\wechat-mbti-chat-analysis"
```

Then start a new Codex session or reload skills.

### Typical Workflow

```powershell
python %USERPROFILE%\.codex\skills\wechat-mbti-chat-analysis\scripts\fast_extract_chat.py --chat "好友名" --limit 50000 --output work/wechat-mbti-report/messages.jsonl
python %USERPROFILE%\.codex\skills\wechat-mbti-chat-analysis\scripts\analyze_chat.py work/wechat-mbti-report/messages.jsonl --contact-name "好友名" --sample-ratio 0.05 --output-dir work/wechat-mbti-report
```

Use `llm_context.md` as the evidence pack for a deeper second-pass report.

### Privacy

These skills are intended for analyzing the user's own local WeChat data. Avoid committing generated chat exports, reports containing private messages, raw databases, or identifiable contact information to a public repository.



