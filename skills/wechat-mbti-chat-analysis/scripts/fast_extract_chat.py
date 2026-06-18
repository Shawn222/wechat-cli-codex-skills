#!/usr/bin/env python3
"""Fast raw SQLite extractor for wechat-cli decrypted chat tables."""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path


DEFAULT_REPO = r"E:\BaiduNetdiskDownload\wechat-cli-main\wechat-cli-main"


def load_wechat_modules(repo: str | None) -> None:
    if repo and repo not in sys.path:
        sys.path.insert(0, repo)


def clean_text(value: object) -> str:
    text = "" if value is None else str(value)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def is_probably_human_text(text: str) -> bool:
    if not text:
        return False
    if "\ufffd" in text or "\x00" in text:
        return False
    if text.startswith("(�/") or text.startswith("(�/�"):
        return False
    visible = sum(1 for ch in text if ch.isprintable())
    if visible / max(1, len(text)) < 0.95:
        return False
    cjk = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    ascii_word = sum(1 for ch in text if ch.isascii() and (ch.isalnum() or ch in " _-/:.?&=%#@+[]()"))
    useful = cjk + ascii_word
    if len(text) > 20 and useful / max(1, len(text)) < 0.45:
        return False
    return True


def raw_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)


def query_table(conn: sqlite3.Connection, table_name: str, limit: int, start_ts: int | None, end_ts: int | None):
    clauses = ["(local_type & 0xFFFFFFFF) = 1"]
    params: list[object] = []
    if start_ts is not None:
        clauses.append("create_time >= ?")
        params.append(start_ts)
    if end_ts is not None:
        clauses.append("create_time <= ?")
        params.append(end_ts)
    where_sql = " AND ".join(clauses)
    sql = f"""
        SELECT local_id, local_type, create_time, real_sender_id, message_content, WCDB_CT_message_content
        FROM [{table_name}]
        WHERE {where_sql}
        ORDER BY create_time DESC
        LIMIT ?
    """
    return conn.execute(sql, (*params, limit)).fetchall()


def main() -> int:
    parser = argparse.ArgumentParser(description="Fast extract WeChat text messages through wechat-cli internals.")
    parser.add_argument("--chat", required=True)
    parser.add_argument("--output", required=True, help="Output JSONL path.")
    parser.add_argument("--limit", type=int, default=50000)
    parser.add_argument("--start-time", default="")
    parser.add_argument("--end-time", default="")
    parser.add_argument("--repo", default=DEFAULT_REPO, help="Path to wechat-cli source checkout.")
    parser.add_argument("--decompress", action="store_true", help="Use wechat-cli zstd decompression. Slower.")
    args = parser.parse_args()

    load_wechat_modules(args.repo)
    from wechat_cli.core.contacts import get_contact_names
    from wechat_cli.core.context import AppContext
    from wechat_cli.core.messages import (
        _load_name2id_maps,
        decompress_content,
        parse_time_range,
        resolve_chat_context,
    )

    start_all = time.perf_counter()
    start_ts, end_ts = parse_time_range(args.start_time, args.end_time)
    app = AppContext()
    names = get_contact_names(app.cache, app.decrypted_dir)
    chat_ctx = resolve_chat_context(args.chat, app.msg_db_keys, app.cache, app.decrypted_dir)
    if not chat_ctx or not chat_ctx.get("message_tables"):
        raise SystemExit(f"Cannot resolve chat or message tables: {args.chat}")

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    records = []
    failures = []
    for table in chat_ctx["message_tables"]:
        remaining = args.limit - len(records)
        if remaining <= 0:
            break
        db_path = table["db_path"]
        table_name = table["table_name"]
        with sqlite3.connect(db_path) as conn:
            id_to_username = _load_name2id_maps(conn)
            rows = query_table(conn, table_name, remaining, start_ts, end_ts)
            for local_id, local_type, create_time, real_sender_id, content, ct in rows:
                try:
                    decoded = decompress_content(content, ct) if args.decompress else raw_text(content)
                    text = clean_text(decoded)
                    if not is_probably_human_text(text):
                        continue
                    sender_username = id_to_username.get(real_sender_id, "")
                    if chat_ctx["is_group"]:
                        sender = names.get(sender_username, sender_username or "")
                    elif sender_username == chat_ctx["username"]:
                        sender = chat_ctx["display_name"]
                    else:
                        sender = "我"
                    records.append(
                        {
                            "time": datetime.fromtimestamp(create_time).strftime("%Y-%m-%d %H:%M:%S"),
                            "sender": sender,
                            "content": text,
                            "local_id": local_id,
                        }
                    )
                except Exception as exc:
                    failures.append({"local_id": local_id, "error": str(exc)})

    records.sort(key=lambda item: (item["time"], item["local_id"]))
    with output_path.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    meta = {
        "chat": chat_ctx["display_name"],
        "username": chat_ctx["username"],
        "count": len(records),
        "failures": failures[:50],
        "seconds": round(time.perf_counter() - start_all, 3),
        "output": str(output_path),
    }
    meta_path = output_path.with_suffix(".meta.json")
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(meta, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
