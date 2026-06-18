# WeChat CLI Codex Skills

Codex skills for working with local WeChat chat records through `wechat-cli`.

This repository contains two skills:

- `wechat-cli-install`: install, verify, and initialize `wechat-cli`, with Windows-specific guidance.
- `wechat-mbti-chat-analysis`: analyze a specified WeChat friend's local chat history, generate statistics charts, sample messages, build an LLM evidence pack, and draft an MBTI-informed communication report.

## Skills

### wechat-cli-install

Use this skill when a user mentions local WeChat records, WeChat chat analysis, exporting WeChat history, contacts, sessions, unread messages, or any task that needs `wechat-cli`.

Important Windows note:

- On Windows, prefer the Python/pip installation path described by the upstream `wechat-cli` README.
- If npm-installed remnants exist and fail with missing package errors, remove those remnants and use the pip-installed `wechat-cli`.
- Verify the actual executable path, for example `D:\miniconda3\envs\env\Scripts\wechat-cli.exe`, instead of assuming `wechat-cli` is on `PATH`.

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

## Rich Analysis Defaults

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

## Installation

Copy the skill folders into your Codex skills directory:

```powershell
Copy-Item -Recurse .\skills\wechat-cli-install "$env:USERPROFILE\.codex\skills\wechat-cli-install"
Copy-Item -Recurse .\skills\wechat-mbti-chat-analysis "$env:USERPROFILE\.codex\skills\wechat-mbti-chat-analysis"
```

Then start a new Codex session or reload skills.

## Typical Workflow

```powershell
D:\miniconda3\envs\env\python.exe C:\Users\lenovo\.codex\skills\wechat-mbti-chat-analysis\scripts\fast_extract_chat.py --chat "好友名" --limit 50000 --output work/wechat-mbti-report/messages.jsonl
python C:\Users\lenovo\.codex\skills\wechat-mbti-chat-analysis\scripts\analyze_chat.py work/wechat-mbti-report/messages.jsonl --contact-name "好友名" --sample-ratio 0.05 --output-dir work/wechat-mbti-report
```

Use `llm_context.md` as the evidence pack for a deeper second-pass report.

## Privacy

These skills are intended for analyzing the user's own local WeChat data. Avoid committing generated chat exports, reports containing private messages, or raw databases to a public repository.

