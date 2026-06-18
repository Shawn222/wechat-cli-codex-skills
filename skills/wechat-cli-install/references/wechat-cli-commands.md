# WeChat CLI Commands

Source of truth: huohuoer/freestylefly `wechat-cli` README.

## Install

```powershell
npm install -g @canghe_ai/wechat-cli
npm update -g @canghe_ai/wechat-cli
pip install -U wechat-cli
```

## Initialize

```powershell
wechat-cli init
sudo wechat-cli init
```

Run init while WeChat is open and logged in. The command detects the WeChat data directory, extracts local encryption keys, and saves config under `~/.wechat-cli/`.

## Query

```powershell
wechat-cli sessions --limit 10
wechat-cli history "Alice" --limit 100 --offset 50
wechat-cli history "Alice" --start-time "2026-04-01" --end-time "2026-04-03"
wechat-cli history "Alice" --type text
wechat-cli history "Alice" --format text
wechat-cli search "deadline" --chat "Team" --limit 20
wechat-cli contacts --query "Alice"
wechat-cli contacts --detail "Alice"
wechat-cli stats "Alice" --format text
wechat-cli export "Alice" --format markdown --limit 1000
wechat-cli unread --limit 10
wechat-cli new-messages --format text
```

Message type filters for `history` and `search`: `text`, `image`, `voice`, `video`, `sticker`, `location`, `link`, `file`, `call`, `system`.
