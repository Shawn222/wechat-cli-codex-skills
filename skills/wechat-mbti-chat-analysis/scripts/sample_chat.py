#!/usr/bin/env python3
"""Normalize and sample wechat-cli exports for chat analysis."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any


CONTENT_KEYS = ("content", "text", "message", "msg", "body", "summary")
TIME_KEYS = ("time", "timestamp", "create_time", "created_at", "datetime", "date")
SENDER_KEYS = ("sender", "from", "from_user", "talker", "name", "nickname", "remark")
TYPE_KEYS = ("type", "msg_type", "message_type")


def walk(value: Any) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    if isinstance(value, dict):
        has_content = any(k in value and isinstance(value[k], (str, int, float)) for k in CONTENT_KEYS)
        if has_content:
            found.append(value)
        for item in value.values():
            found.extend(walk(item))
    elif isinstance(value, list):
        for item in value:
            found.extend(walk(item))
    return found


def first_value(record: dict[str, Any], keys: tuple[str, ...]) -> str:
    for key in keys:
        if key in record and record[key] is not None:
            return str(record[key]).strip()
    return ""


def normalize_json(text: str) -> list[dict[str, str]]:
    data = json.loads(text)
    records = walk(data)
    messages: list[dict[str, str]] = []
    for record in records:
        content = first_value(record, CONTENT_KEYS)
        if not content:
            continue
        msg_type = first_value(record, TYPE_KEYS).lower()
        if msg_type and "text" not in msg_type and msg_type not in {"1", "0"}:
            continue
        messages.append(
            {
                "time": first_value(record, TIME_KEYS),
                "sender": first_value(record, SENDER_KEYS),
                "content": clean_content(content),
            }
        )
    return messages


def normalize_jsonl(text: str) -> list[dict[str, str]]:
    messages: list[dict[str, str]] = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        content = first_value(record, CONTENT_KEYS)
        if not content:
            continue
        messages.append(
            {
                "time": first_value(record, TIME_KEYS),
                "sender": first_value(record, SENDER_KEYS),
                "content": clean_content(content),
            }
        )
    return messages


def normalize_text(text: str) -> list[dict[str, str]]:
    messages: list[dict[str, str]] = []
    pattern = re.compile(
        r"^\s*(?:[-*]\s*)?(?:(?P<time>\d{4}[-/]\d{1,2}[-/]\d{1,2}[^\]]{0,30})\s+)?"
        r"(?:(?P<sender>[^:\n]{1,40})[:：])\s*(?P<content>.+?)\s*$"
    )
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        match = pattern.match(line)
        if match:
            messages.append(
                {
                    "time": (match.group("time") or "").strip(),
                    "sender": (match.group("sender") or "").strip(),
                    "content": clean_content(match.group("content")),
                }
            )
        elif len(line) >= 4:
            messages.append({"time": "", "sender": "", "content": clean_content(line)})
    return messages


def clean_content(content: str) -> str:
    content = re.sub(r"\s+", " ", str(content)).strip()
    return content


def filter_messages(
    messages: list[dict[str, str]], sender: str | None, exclude_sender: str | None
) -> list[dict[str, str]]:
    filtered = messages
    if sender:
        filtered = [m for m in filtered if sender.lower() in m["sender"].lower()]
    if exclude_sender:
        filtered = [m for m in filtered if exclude_sender.lower() not in m["sender"].lower()]
    return filtered


def choose_samples(messages: list[dict[str, str]], max_samples: int) -> list[dict[str, str]]:
    text_messages = [m for m in messages if len(m["content"]) >= 2]
    if len(text_messages) <= max_samples:
        return text_messages

    # Mix chronological coverage with information-rich longer messages.
    stride_count = max_samples // 2
    long_count = max_samples - stride_count
    stride = max(1, len(text_messages) // stride_count)
    chronological = text_messages[::stride][:stride_count]
    longest = sorted(text_messages, key=lambda m: len(m["content"]), reverse=True)[:long_count]

    selected: list[dict[str, str]] = []
    seen: set[int] = set()
    for msg in chronological + longest:
        marker = id(msg)
        if marker not in seen:
            selected.append(msg)
            seen.add(marker)
    return selected[:max_samples]


def render_markdown(messages: list[dict[str, str]], samples: list[dict[str, str]]) -> str:
    senders = sorted({m["sender"] for m in messages if m["sender"]})
    lines = [
        "# WeChat Chat Sample",
        "",
        f"- Parsed messages: {len(messages)}",
        f"- Sampled messages: {len(samples)}",
        f"- Sender labels found: {', '.join(senders[:20]) if senders else 'unknown'}",
        "",
        "## Samples",
        "",
    ]
    for idx, msg in enumerate(samples, 1):
        meta = " | ".join(part for part in (msg["time"], msg["sender"]) if part)
        prefix = f"{idx}. "
        if meta:
            prefix += f"[{meta}] "
        lines.append(prefix + msg["content"])
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Sample wechat-cli JSON/text/markdown exports.")
    parser.add_argument("input", help="Input file path, or '-' for stdin")
    parser.add_argument("--sender", help="Keep only messages whose sender label contains this text.")
    parser.add_argument("--exclude-sender", help="Drop messages whose sender label contains this text.")
    parser.add_argument("--max-samples", type=int, default=80)
    parser.add_argument("--output", help="Output markdown path. Defaults to stdout.")
    args = parser.parse_args()

    raw = Path(args.input).read_text(encoding="utf-8") if args.input != "-" else input()
    try:
        messages = normalize_json(raw)
    except json.JSONDecodeError:
        messages = normalize_jsonl(raw) or normalize_text(raw)

    filtered = filter_messages(messages, args.sender, args.exclude_sender)
    samples = choose_samples(filtered, max(1, args.max_samples))
    output = render_markdown(filtered, samples)

    if args.output:
        Path(args.output).write_text(output, encoding="utf-8")
    else:
        print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
