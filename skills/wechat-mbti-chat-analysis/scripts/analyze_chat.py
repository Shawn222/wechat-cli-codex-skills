#!/usr/bin/env python3
"""Generate WeChat chat statistics, samples, keywords, and an MBTI-style report."""

from __future__ import annotations

import argparse
import html
import json
import re
import subprocess
from collections import Counter
from datetime import datetime
from pathlib import Path
from math import ceil
from statistics import mean, median
from typing import Any

from sample_chat import choose_samples, filter_messages, normalize_json, normalize_jsonl, normalize_text


DIMENSIONS = {
    "E": ["一起", "约", "聚", "见面", "聊聊", "分享", "大家", "朋友", "哈哈", "笑死", "热闹", "走起"],
    "I": ["我想想", "先不", "安静", "一个人", "不太想", "再说", "有点累", "独处", "慢慢来"],
    "S": ["具体", "时间", "地点", "几点", "步骤", "细节", "实际", "现在", "今天", "明天", "流程"],
    "N": ["可能", "感觉像", "趋势", "方向", "本质", "意义", "如果", "以后", "想象", "模式", "为什么"],
    "T": ["逻辑", "效率", "成本", "结果", "原因", "问题", "风险", "判断", "不合理", "优化", "直接"],
    "F": ["感受", "开心", "难过", "辛苦", "谢谢", "抱抱", "理解", "在意", "舒服", "关系", "别担心"],
    "J": ["计划", "安排", "确定", "截止", "先", "然后", "必须", "尽快", "收口", "定下来", "完成"],
    "P": ["随便", "看情况", "再说", "都行", "不急", "临时", "试试", "也许", "先玩", "到时候"],
}

PAIRS = [("E", "I"), ("S", "N"), ("T", "F"), ("J", "P")]
WEEKDAYS = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
STOPWORDS = {
    "一个", "这个", "那个", "就是", "然后", "因为", "所以", "但是", "还是", "可以", "不是", "没有", "我们",
    "你们", "他们", "自己", "什么", "怎么", "这样", "那样", "现在", "今天", "明天", "时候", "一下", "已经",
    "the", "and", "for", "with", "that", "this", "you", "are", "was", "have", "not",
}
STOP_CHARS = set("的了是在和就都而及与把被让给吗呢吧啊呀哦我你他她它们这那很更最也又还再会能要想说看做有没不")


def parse_time(value: str) -> datetime | None:
    value = value.strip()
    if not value:
        return None
    candidates = [
        value[:19],
        value[:16],
        value.replace("/", "-")[:19],
        value.replace("/", "-")[:16],
        value[:10],
    ]
    formats = ["%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"]
    for candidate in candidates:
        for fmt in formats:
            try:
                return datetime.strptime(candidate, fmt)
            except ValueError:
                pass
    match = re.search(r"\d{4}[-/]\d{1,2}[-/]\d{1,2}(?:\s+\d{1,2}:\d{1,2}(?::\d{1,2})?)?", value)
    if match:
        return parse_time(match.group(0).replace("/", "-"))
    return None


def load_messages(path: Path) -> list[dict[str, str]]:
    raw = path.read_text(encoding="utf-8")
    try:
        return normalize_json(raw)
    except json.JSONDecodeError:
        return normalize_jsonl(raw) or normalize_text(raw)


def run_wechat_history(
    chat: str,
    page_size: int,
    max_pages: int,
    max_messages: int,
    start_time: str | None,
    end_time: str | None,
    wechat_cli: str,
    output_dir: Path,
) -> list[dict[str, str]]:
    raw_dir = output_dir / "raw-wechat-cli"
    raw_dir.mkdir(parents=True, exist_ok=True)
    all_messages: list[dict[str, str]] = []

    for page in range(max_pages):
        offset = page * page_size
        command = [wechat_cli, "history", chat, "--limit", str(page_size), "--offset", str(offset)]
        if start_time:
            command.extend(["--start-time", start_time])
        if end_time:
            command.extend(["--end-time", end_time])

        result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if result.returncode != 0:
            raise RuntimeError(
                f"wechat-cli history failed at offset {offset}: "
                f"{result.stderr.strip() or result.stdout.strip()}"
            )

        raw_path = raw_dir / f"history-offset-{offset}.json"
        raw_path.write_text(result.stdout, encoding="utf-8")
        try:
            page_messages = normalize_json(result.stdout)
        except json.JSONDecodeError:
            page_messages = normalize_text(result.stdout)

        if not page_messages:
            break
        all_messages.extend(page_messages)
        if len(all_messages) >= max_messages:
            all_messages = all_messages[:max_messages]
            break
        if len(page_messages) < page_size:
            break

    return dedupe_messages(all_messages)


def dedupe_messages(messages: list[dict[str, str]]) -> list[dict[str, str]]:
    deduped: list[dict[str, str]] = []
    seen: set[tuple[str, str, str]] = set()
    for msg in messages:
        key = (msg.get("time", ""), msg.get("sender", ""), msg.get("content", ""))
        if key in seen:
            continue
        seen.add(key)
        deduped.append(msg)
    return deduped


def is_colloquial_message(msg: dict[str, str]) -> bool:
    """Keep chat-like personal speech; drop copied notices, links, code, long pasted text, and machine noise."""
    text = re.sub(r"\s+", " ", msg.get("content", "")).strip()
    if not text:
        return False
    if "\ufffd" in text or "\x00" in text:
        return False
    if len(text) > 140:
        return False
    if re.search(r"https?://|www\.|github\.com|\.com\b", text, re.I):
        return False
    if re.search(r"【[^】]{2,20}】", text) and len(text) > 28:
        return False
    copied_markers = (
        "您好", "咨询的问题", "注册时间", "报价", "售价", "账号角色", "中国银行", "工薪贷",
        "类别 河南省", "部门面试官", "携带笔记本电脑", "项目的代码", "数据库和Redis有皮毛",
        "必须立即启动", "本科总计", "普通高校合计", "随访了解一下",
    )
    if any(marker in text for marker in copied_markers):
        return False
    if re.search(r"\b(select|insert|update|delete|class|public|private|function|return|import|where)\b", text, re.I) and len(text) > 35:
        return False
    ascii_count = sum(1 for ch in text if ch.isascii() and not ch.isspace())
    cjk_count = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    if len(text) > 35 and ascii_count > cjk_count:
        return False
    punctuation = sum(1 for ch in text if ch in "，。；：,.;&=+-*/_#@|<>")
    if len(text) > 60 and punctuation / max(1, len(text)) > 0.18:
        return False
    return True


def filter_colloquial_messages(messages: list[dict[str, str]]) -> list[dict[str, str]]:
    return [msg for msg in messages if is_colloquial_message(msg)]


def escape(text: object) -> str:
    return html.escape(str(text), quote=True)


def count_keywords(text: str, words: list[str]) -> int:
    lowered = text.lower()
    return sum(lowered.count(word.lower()) for word in words)


def extract_keywords(messages: list[dict[str, str]], limit: int = 80) -> list[dict[str, object]]:
    counts: Counter[str] = Counter()
    examples: dict[str, str] = {}
    for msg in messages:
        content = msg["content"]
        for words in DIMENSIONS.values():
            for word in words:
                hits = content.lower().count(word.lower())
                if hits and len(word) >= 2:
                    counts[word] += hits * 3
                    examples.setdefault(word, content)

        for token in re.findall(r"[A-Za-z][A-Za-z0-9_+-]{2,}", content):
            token = token.strip().lower()
            if token not in STOPWORDS:
                counts[token] += 1
                examples.setdefault(token, content)

        for span in re.findall(r"[\u4e00-\u9fff]{2,}", content):
            if len(span) <= 6 and is_clean_chinese_keyword(span):
                counts[span] += 1
                examples.setdefault(span, content)

    return [
        {"keyword": word, "count": count, "example": examples.get(word, "")}
        for word, count in counts.most_common(limit)
    ]


def is_clean_chinese_keyword(text: str) -> bool:
    if text in STOPWORDS or len(text) < 2:
        return False
    if text[0] in STOP_CHARS or text[-1] in STOP_CHARS:
        return False
    if any(char in STOP_CHARS for char in text) and len(text) <= 3:
        return False
    if re.search(r"(哈哈|呵呵|嗯嗯|好的|可以|不是|没有|这个|那个|一下)", text):
        return False
    return True


def score_mbti(messages: list[dict[str, str]]) -> dict[str, object]:
    scores = {key: 0.0 for key in DIMENSIONS}
    evidence = {key: [] for key in DIMENSIONS}
    total_chars = 0

    for msg in messages:
        content = msg["content"]
        total_chars += len(content)
        for key, words in DIMENSIONS.items():
            hits = count_keywords(content, words)
            if hits:
                scores[key] += hits * 2
                if len(evidence[key]) < 5:
                    evidence[key].append(content)

        if "?" in content or "？" in content:
            scores["E"] += 0.25
            scores["N"] += 0.2
        if len(content) <= 8:
            scores["I"] += 0.15
        if len(content) >= 45:
            scores["N"] += 0.25
        if re.search(r"\d|[一二三四五六七八九十]点|周[一二三四五六日天]", content):
            scores["S"] += 0.3
            scores["J"] += 0.2
        if any(mark in content for mark in ("！", "!", "哈哈", "hhh", "笑")):
            scores["E"] += 0.25
            scores["F"] += 0.1

    avg_len = total_chars / max(1, len(messages))
    if avg_len < 12:
        scores["I"] += 1.0
    elif avg_len > 28:
        scores["N"] += 0.8

    letters = []
    pair_results = []
    for left, right in PAIRS:
        left_score = scores[left]
        right_score = scores[right]
        margin = abs(left_score - right_score)
        if margin < 0.5:
            winner = "X"
        else:
            winner = left if left_score > right_score else right
        letters.append(winner)
        pair_results.append(
            {
                "pair": left + "/" + right,
                "winner": winner,
                "left_score": round(left_score, 2),
                "right_score": round(right_score, 2),
                "margin": round(margin, 2),
                "evidence": [] if winner == "X" else evidence[winner],
                "counter_evidence": [] if winner == "X" else evidence[right if winner == left else left],
            }
        )

    margins = [item["margin"] for item in pair_results]
    avg_margin = mean(margins) if margins else 0
    if len(messages) < 30:
        confidence = "低"
    elif avg_margin >= 4:
        confidence = "高"
    elif avg_margin >= 1.5:
        confidence = "中"
    else:
        confidence = "低"

    return {
        "type": "".join(letters),
        "confidence": confidence,
        "scores": {key: round(value, 2) for key, value in scores.items()},
        "pairs": pair_results,
    }


def parsed_message_times(messages: list[dict[str, str]]) -> list[tuple[dict[str, str], datetime]]:
    parsed: list[tuple[dict[str, str], datetime]] = []
    for msg in messages:
        time_value = parse_time(msg.get("time", ""))
        if time_value is not None:
            parsed.append((msg, time_value))
    parsed.sort(key=lambda item: item[1])
    return parsed


def sender_profile(messages: list[dict[str, str]]) -> dict[str, object]:
    if not messages:
        return {}
    lengths = [len(m["content"]) for m in messages]
    questions = sum(1 for m in messages if "?" in m["content"] or "？" in m["content"])
    exclaims = sum(1 for m in messages if "!" in m["content"] or "！" in m["content"])
    laughs = sum(1 for m in messages if re.search(r"哈|笑|hhh|233", m["content"], re.I))
    emojis = sum(1 for m in messages if re.search(r"\[[^\]]{1,8}\]|[\U0001F300-\U0001FAFF]", m["content"]))
    numeric = sum(1 for m in messages if re.search(r"\d|[一二三四五六七八九十]点|周[一二三四五六日天]", m["content"]))
    return {
        "messages": len(messages),
        "avg_length": round(mean(lengths), 2),
        "median_length": round(median(lengths), 2),
        "short_ratio": round(sum(1 for length in lengths if length <= 8) / len(lengths), 3),
        "long_ratio": round(sum(1 for length in lengths if length >= 30) / len(lengths), 3),
        "question_ratio": round(questions / len(messages), 3),
        "exclaim_ratio": round(exclaims / len(messages), 3),
        "laugh_ratio": round(laughs / len(messages), 3),
        "emoji_ratio": round(emojis / len(messages), 3),
        "numeric_ratio": round(numeric / len(messages), 3),
    }


def conversation_sessions(parsed: list[tuple[dict[str, str], datetime]], gap_minutes: int = 30) -> list[list[tuple[dict[str, str], datetime]]]:
    sessions: list[list[tuple[dict[str, str], datetime]]] = []
    current: list[tuple[dict[str, str], datetime]] = []
    for item in parsed:
        if current and (item[1] - current[-1][1]).total_seconds() > gap_minutes * 60:
            sessions.append(current)
            current = []
        current.append(item)
    if current:
        sessions.append(current)
    return sessions


def response_stats(parsed: list[tuple[dict[str, str], datetime]]) -> dict[str, object]:
    waits_by_sender: dict[str, list[float]] = {}
    for (prev_msg, prev_time), (msg, time_value) in zip(parsed, parsed[1:]):
        prev_sender = prev_msg.get("sender") or "unknown"
        sender = msg.get("sender") or "unknown"
        if sender == prev_sender:
            continue
        minutes = (time_value - prev_time).total_seconds() / 60
        if 0 <= minutes <= 24 * 60:
            waits_by_sender.setdefault(sender, []).append(minutes)
    result = {}
    for sender, waits in waits_by_sender.items():
        result[sender] = {
            "count": len(waits),
            "median_minutes": round(median(waits), 2),
            "avg_minutes": round(mean(waits), 2),
            "fast_reply_ratio_5m": round(sum(1 for value in waits if value <= 5) / len(waits), 3),
        }
    return result


def monthly_counts(parsed: list[tuple[dict[str, str], datetime]]) -> dict[str, int]:
    counts = Counter(time_value.strftime("%Y-%m") for _, time_value in parsed)
    return dict(sorted(counts.items())[-24:])


def topic_buckets(messages: list[dict[str, str]]) -> dict[str, int]:
    buckets = {
        "学习/考试/实验": ("考试", "复试", "实验", "上课", "自习", "老师", "学生", "学校", "论文", "学习"),
        "游戏/二次元": ("原神", "抽卡", "魈", "胡桃", "七七", "角色", "组队", "伤害", "攻击", "暴击"),
        "关系/八卦": ("朋友", "女朋友", "对象", "情侣", "吃瓜", "恋爱", "喜欢", "她说", "他说"),
        "日程/行动": ("今天", "明天", "几点", "现在", "等会", "出去", "吃饭", "回去", "什么时候"),
        "情绪/吐槽": ("难受", "笑死", "烦", "离谱", "无语", "不理解", "绷不住", "吐了", "裂开"),
        "技术/项目": ("代码", "项目", "数据库", "Redis", "bug", "运行", "报错", "接口", "服务器"),
    }
    counts = {}
    for label, words in buckets.items():
        counts[label] = sum(1 for msg in messages if any(word.lower() in msg["content"].lower() for word in words))
    return dict(sorted(counts.items(), key=lambda item: item[1], reverse=True))


def build_stats(
    messages: list[dict[str, str]],
    samples: list[dict[str, str]],
    analysis_messages: list[dict[str, str]] | None = None,
    analysis_subject: str = "",
) -> dict[str, object]:
    parsed = parsed_message_times(messages)
    parsed_times = [time_value for _, time_value in parsed]
    senders = Counter(m["sender"] or "unknown" for m in messages)
    lengths = [len(m["content"]) for m in messages]
    hours = Counter(t.hour for t in parsed_times)
    weekdays = Counter(t.weekday() for t in parsed_times)
    active_days = len({t.date().isoformat() for t in parsed_times})
    by_sender: dict[str, list[dict[str, str]]] = {}
    for msg in messages:
        by_sender.setdefault(msg["sender"] or "unknown", []).append(msg)
    sessions = conversation_sessions(parsed)
    initiators = Counter((session[0][0].get("sender") or "unknown") for session in sessions if session)
    analysis_messages = analysis_messages or []

    return {
        "total_messages": len(messages),
        "sampled_messages": len(samples),
        "sender_counts": dict(senders.most_common(10)),
        "sender_profiles": {sender: sender_profile(items) for sender, items in by_sender.items()},
        "hour_counts": {str(hour): hours.get(hour, 0) for hour in range(24)},
        "weekday_counts": {WEEKDAYS[idx]: weekdays.get(idx, 0) for idx in range(7)},
        "monthly_counts": monthly_counts(parsed),
        "lengths": lengths,
        "avg_length": round(mean(lengths), 2) if lengths else 0,
        "median_length": round(median(lengths), 2) if lengths else 0,
        "active_days": active_days,
        "session_count": len(sessions),
        "session_initiators": dict(initiators.most_common(10)),
        "response_stats": response_stats(parsed),
        "topic_buckets": topic_buckets(analysis_messages),
        "analysis_subject": analysis_subject,
        "analysis_profile": sender_profile(analysis_messages),
        "start_time": min(parsed_times).isoformat(sep=" ") if parsed_times else "",
        "end_time": max(parsed_times).isoformat(sep=" ") if parsed_times else "",
    }


def bar_svg(x: int, y: int, width: int, height: int, labels: list[str], values: list[int], color: str) -> str:
    max_value = max(values) if values else 1
    if max_value <= 0:
        max_value = 1
    gap = 8
    bar_width = max(8, (width - gap * (len(values) - 1)) / max(1, len(values)))
    parts = []
    for idx, value in enumerate(values):
        bx = x + idx * (bar_width + gap)
        bh = 0 if value == 0 else max(2, height * value / max_value)
        by = y + height - bh
        parts.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_width:.1f}" height="{bh:.1f}" fill="{color}" rx="3"/>')
        if len(labels) <= 12 or idx % 2 == 0:
            parts.append(
                f'<text x="{bx + bar_width / 2:.1f}" y="{y + height + 18}" text-anchor="middle" class="axis">{escape(labels[idx])}</text>'
            )
    return "\n".join(parts)


def horizontal_bar_svg(x: int, y: int, width: int, row_height: int, labels: list[str], values: list[float], color: str) -> str:
    max_value = max(values) if values else 1
    if max_value <= 0:
        max_value = 1
    parts = []
    for idx, (label, value) in enumerate(zip(labels, values)):
        by = y + idx * row_height
        bw = 0 if value == 0 else max(2, width * value / max_value)
        parts.append(f'<text x="{x}" y="{by + 12}" class="axis">{escape(label)}</text>')
        parts.append(f'<rect x="{x + 95}" y="{by}" width="{bw:.1f}" height="14" fill="{color}" rx="3"/>')
        parts.append(f'<text x="{x + 100 + bw:.1f}" y="{by + 12}" class="axis">{escape(value)}</text>')
    return "\n".join(parts)


def length_buckets(lengths: list[int]) -> tuple[list[str], list[int]]:
    buckets = [(0, 5), (6, 15), (16, 30), (31, 60), (61, 120), (121, 10_000)]
    labels = ["1-5字", "6-15字", "16-30字", "31-60字", "61-120字", "120字以上"]
    values = []
    for low, high in buckets:
        values.append(sum(1 for length in lengths if low <= length <= high))
    return labels, values


def render_svg(stats: dict[str, object], path: Path, title: str) -> None:
    sender_counts = stats["sender_counts"]
    hour_counts = stats["hour_counts"]
    weekday_counts = stats["weekday_counts"]
    length_labels, length_values = length_buckets(stats["lengths"])

    sender_labels = list(sender_counts.keys())[:8]
    sender_values = [sender_counts[label] for label in sender_labels]
    hour_labels = [f"{i}时" for i in range(24)]
    hour_values = [hour_counts[str(i)] for i in range(24)]
    weekday_labels = list(weekday_counts.keys())
    weekday_values = [weekday_counts[label] for label in weekday_labels]
    session_initiators = stats.get("session_initiators", {})
    initiator_labels = list(session_initiators.keys())[:6] if isinstance(session_initiators, dict) else []
    initiator_values = [session_initiators[label] for label in initiator_labels] if isinstance(session_initiators, dict) else []
    response_stats_value = stats.get("response_stats", {})
    response_labels = list(response_stats_value.keys())[:6] if isinstance(response_stats_value, dict) else []
    response_values = [
        float(response_stats_value[label].get("median_minutes", 0)) for label in response_labels
    ] if isinstance(response_stats_value, dict) else []
    topic_buckets_value = stats.get("topic_buckets", {})
    topic_labels = list(topic_buckets_value.keys())[:6] if isinstance(topic_buckets_value, dict) else []
    topic_values = [topic_buckets_value[label] for label in topic_labels] if isinstance(topic_buckets_value, dict) else []
    monthly_counts_value = stats.get("monthly_counts", {})
    month_labels = list(monthly_counts_value.keys())[-12:] if isinstance(monthly_counts_value, dict) else []
    month_values = [monthly_counts_value[label] for label in month_labels] if isinstance(monthly_counts_value, dict) else []
    analysis_profile = stats.get("analysis_profile", {}) if isinstance(stats.get("analysis_profile"), dict) else {}

    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="1360" viewBox="0 0 1120 1360">
<style>
  .title {{ font: 700 28px Arial, sans-serif; fill: #1f2937; }}
  .subtitle {{ font: 14px Arial, sans-serif; fill: #6b7280; }}
  .section {{ font: 700 18px Arial, sans-serif; fill: #111827; }}
  .metric {{ font: 700 24px Arial, sans-serif; fill: #111827; }}
  .label {{ font: 13px Arial, sans-serif; fill: #4b5563; }}
  .axis {{ font: 11px Arial, sans-serif; fill: #6b7280; }}
  .panel {{ fill: #f9fafb; stroke: #e5e7eb; rx: 8; }}
</style>
<rect width="1120" height="1360" fill="#ffffff"/>
<text x="40" y="50" class="title">{escape(title)} 聊天统计图</text>
<text x="40" y="76" class="subtitle">数据来源：本地微信记录；时间范围：{escape(stats["start_time"] or "未知")} 至 {escape(stats["end_time"] or "未知")}</text>

<rect x="40" y="110" width="250" height="100" class="panel"/>
<text x="60" y="148" class="metric">{stats["total_messages"]}</text>
<text x="60" y="178" class="label">口语化文本消息</text>

<rect x="310" y="110" width="250" height="100" class="panel"/>
<text x="330" y="148" class="metric">{stats["sampled_messages"]}</text>
<text x="330" y="178" class="label">抽样消息</text>

<rect x="580" y="110" width="250" height="100" class="panel"/>
<text x="600" y="148" class="metric">{stats["active_days"]}</text>
<text x="600" y="178" class="label">活跃天数</text>

<rect x="850" y="110" width="230" height="100" class="panel"/>
<text x="870" y="148" class="metric">{stats["avg_length"]}</text>
<text x="870" y="178" class="label">平均字数/条</text>

<rect x="40" y="225" width="250" height="92" class="panel"/>
<text x="60" y="258" class="metric">{stats.get("session_count", 0)}</text>
<text x="60" y="288" class="label">30分钟会话数</text>

<rect x="310" y="225" width="250" height="92" class="panel"/>
<text x="330" y="258" class="metric">{stats.get("median_length", 0)}</text>
<text x="330" y="288" class="label">中位字数/条</text>

<rect x="580" y="225" width="250" height="92" class="panel"/>
<text x="600" y="258" class="metric">{analysis_profile.get("question_ratio", 0)}</text>
<text x="600" y="288" class="label">对方问句占比</text>

<rect x="850" y="225" width="230" height="92" class="panel"/>
<text x="870" y="258" class="metric">{analysis_profile.get("laugh_ratio", 0)}</text>
<text x="870" y="288" class="label">对方笑/吐槽占比</text>

<rect x="40" y="350" width="500" height="220" class="panel"/>
<text x="60" y="384" class="section">双方发言数量</text>
{bar_svg(70, 415, 430, 105, sender_labels or ["unknown"], sender_values or [0], "#2563eb")}

<rect x="580" y="350" width="500" height="220" class="panel"/>
<text x="600" y="384" class="section">24小时活跃分布</text>
{bar_svg(610, 415, 430, 105, hour_labels, hour_values, "#059669")}

<rect x="40" y="610" width="500" height="220" class="panel"/>
<text x="60" y="644" class="section">星期活跃分布</text>
{bar_svg(90, 675, 390, 105, weekday_labels, weekday_values, "#d97706")}

<rect x="580" y="610" width="500" height="220" class="panel"/>
<text x="600" y="644" class="section">消息长度分布</text>
{bar_svg(635, 675, 360, 105, length_labels, length_values, "#7c3aed")}

<rect x="40" y="870" width="500" height="190" class="panel"/>
<text x="60" y="904" class="section">会话发起次数</text>
{bar_svg(70, 935, 410, 80, initiator_labels or ["无"], initiator_values or [0], "#0f766e")}

<rect x="580" y="870" width="500" height="190" class="panel"/>
<text x="600" y="904" class="section">跨人回复中位分钟</text>
{horizontal_bar_svg(610, 932, 300, 24, response_labels or ["无"], response_values or [0], "#be123c")}

<rect x="40" y="1100" width="500" height="190" class="panel"/>
<text x="60" y="1134" class="section">对方主题信号</text>
{horizontal_bar_svg(60, 1162, 300, 24, topic_labels or ["无"], topic_values or [0], "#9333ea")}

<rect x="580" y="1100" width="500" height="190" class="panel"/>
<text x="600" y="1134" class="section">近12个月消息趋势</text>
{bar_svg(610, 1165, 430, 80, month_labels or ["无"], month_values or [0], "#ea580c")}
</svg>
'''
    path.write_text(svg, encoding="utf-8")


def short_quote(text: object, limit: int = 58) -> str:
    value = re.sub(r"\s+", " ", str(text)).strip()
    return value if len(value) <= limit else value[: limit - 1] + "..."


def top_keyword_signals(keywords: list[dict[str, object]], limit: int = 5) -> list[dict[str, object]]:
    generic = {
        "哈哈", "笑死", "可以", "没有", "不是", "这个", "那个", "一下", "直接", "然后", "现在",
        "今天", "明天", "感觉", "可能", "就是", "什么", "怎么",
    }
    signals: list[dict[str, object]] = []
    for item in keywords:
        word = str(item.get("keyword", "")).strip()
        if len(word) < 2 or word in generic:
            continue
        signals.append(item)
        if len(signals) >= limit:
            break
    return signals


def dominant_hour_window(stats: dict[str, object]) -> str:
    hour_counts = stats.get("hour_counts", {})
    if not isinstance(hour_counts, dict) or not hour_counts:
        return ""
    ranked = sorted(((int(hour), int(count)) for hour, count in hour_counts.items()), key=lambda item: item[1], reverse=True)
    ranked = [item for item in ranked if item[1] > 0][:3]
    if not ranked:
        return ""
    return "、".join(f"{hour:02d}:00左右" for hour, _ in ranked)


def dominant_length_label(stats: dict[str, object]) -> str:
    lengths = stats.get("lengths", [])
    if not isinstance(lengths, list) or not lengths:
        return ""
    labels, values = length_buckets([int(value) for value in lengths if isinstance(value, int)])
    if not values:
        return ""
    return labels[values.index(max(values))]


def dimension_winner(mbti: dict[str, object], pair: str) -> str:
    for item in mbti.get("pairs", []):
        if item.get("pair") == pair:
            return str(item.get("winner", "X"))
    return "X"


def dimension_evidence(mbti: dict[str, object], pair: str, limit: int = 2) -> list[str]:
    for item in mbti.get("pairs", []):
        if item.get("pair") == pair:
            return [short_quote(text, 36) for text in item.get("evidence", [])[:limit]]
    return []


def format_message(msg: dict[str, str], limit: int = 120) -> str:
    meta = " | ".join(part for part in (msg.get("time", ""), msg.get("sender", "")) if part)
    return f"[{meta}] {short_quote(msg.get('content', ''), limit)}" if meta else short_quote(msg.get("content", ""), limit)


def unique_messages(messages: list[dict[str, str]], limit: int) -> list[dict[str, str]]:
    selected: list[dict[str, str]] = []
    seen: set[tuple[str, str, str]] = set()
    for msg in messages:
        key = (msg.get("time", ""), msg.get("sender", ""), msg.get("content", ""))
        if key in seen:
            continue
        seen.add(key)
        selected.append(msg)
        if len(selected) >= limit:
            break
    return selected


def stratified_evidence(messages: list[dict[str, str]], keywords: list[dict[str, object]], per_group: int = 18) -> dict[str, list[dict[str, str]]]:
    if not messages:
        return {}
    parsed = parsed_message_times(messages)
    chronological = [msg for msg, _ in parsed] or messages
    stride = max(1, len(chronological) // per_group)
    keyword_words = [str(item.get("keyword", "")).strip() for item in top_keyword_signals(keywords, 8)]
    groups = {
        "时间均匀样本": chronological[::stride][:per_group],
        "长消息样本": sorted(messages, key=lambda msg: len(msg["content"]), reverse=True)[:per_group],
        "短促反应样本": [msg for msg in messages if 2 <= len(msg["content"]) <= 8][:per_group],
        "问句/追问样本": [msg for msg in messages if "?" in msg["content"] or "？" in msg["content"]][:per_group],
        "笑/吐槽/表情样本": [
            msg for msg in messages if re.search(r"哈|笑|hhh|233|\[[^\]]{1,8}\]", msg["content"], re.I)
        ][:per_group],
        "数字/时间/安排样本": [
            msg for msg in messages if re.search(r"\d|[一二三四五六七八九十]点|周[一二三四五六日天]|今天|明天|现在|等会", msg["content"])
        ][:per_group],
    }
    for word in keyword_words[:6]:
        if word:
            groups[f"关键词样本:{word}"] = [msg for msg in messages if word.lower() in msg["content"].lower()][: max(8, per_group // 2)]
    return {name: unique_messages(items, per_group) for name, items in groups.items() if items}


def render_llm_context(
    contact_name: str,
    stats: dict[str, object],
    mbti: dict[str, object],
    keywords: list[dict[str, object]],
    samples: list[dict[str, str]],
    evidence_groups: dict[str, list[dict[str, str]]],
    analysis_subject: str,
) -> str:
    lines = [
        f"# {contact_name} MBTI LLM Evidence Pack",
        "",
        "Use this as source material for a careful MBTI-style communication analysis. Treat MBTI as tentative.",
        "",
        "## Data Summary",
        "",
        f"- Parsed messages: {stats['total_messages']}",
        f"- Sampled messages: {stats['sampled_messages']}",
        f"- Date range: {stats['start_time'] or 'unknown'} to {stats['end_time'] or 'unknown'}",
        f"- Active days: {stats['active_days']}",
        f"- Average message length: {stats['avg_length']}",
        f"- Median message length: {stats.get('median_length', 'unknown')}",
        f"- Session count (30m gap): {stats.get('session_count', 'unknown')}",
        f"- Heuristic MBTI draft: {mbti['type']} ({mbti['confidence']} confidence)",
        f"- MBTI analysis subject: {analysis_subject}",
        "",
        "## Interaction Metrics",
        "",
        f"- Sender counts: {json.dumps(stats.get('sender_counts', {}), ensure_ascii=False)}",
        f"- Sender profiles: {json.dumps(stats.get('sender_profiles', {}), ensure_ascii=False)}",
        f"- Session initiators: {json.dumps(stats.get('session_initiators', {}), ensure_ascii=False)}",
        f"- Response stats: {json.dumps(stats.get('response_stats', {}), ensure_ascii=False)}",
        f"- Analysis subject profile: {json.dumps(stats.get('analysis_profile', {}), ensure_ascii=False)}",
        f"- Topic buckets: {json.dumps(stats.get('topic_buckets', {}), ensure_ascii=False)}",
        f"- Monthly counts: {json.dumps(stats.get('monthly_counts', {}), ensure_ascii=False)}",
        "",
        "## Keyword Signals",
        "",
    ]
    for item in keywords[:60]:
        lines.append(f"- {item['keyword']} ({item['count']}): {short_quote(item['example'], 90)}")

    lines.extend(["", "## Dimension Scores", ""])
    for item in mbti["pairs"]:
        lines.append(
            f"- {item['pair']}: winner={item['winner']}, scores={item['left_score']}/{item['right_score']}, margin={item['margin']}"
        )
        for evidence in item["evidence"][:3]:
            lines.append(f"  evidence: {short_quote(evidence, 100)}")
        for counter in item["counter_evidence"][:2]:
            lines.append(f"  counter: {short_quote(counter, 100)}")

    lines.extend(["", "## Representative Samples", ""])
    for idx, msg in enumerate(samples, 1):
        meta = " | ".join(part for part in (msg["time"], msg["sender"]) if part)
        lines.append(f"{idx}. {'[' + meta + '] ' if meta else ''}{msg['content']}")
    lines.extend(["", "## Stratified Evidence Groups", ""])
    for group_name, group_messages in evidence_groups.items():
        lines.extend([f"### {group_name}", ""])
        for idx, msg in enumerate(group_messages, 1):
            lines.append(f"{idx}. {format_message(msg)}")
        lines.append("")
    lines.extend(
        [
            "",
            "## Suggested LLM Task",
            "",
            "Write a Chinese MBTI-informed report. Use the chart/statistics, keyword signals, dimension evidence, and samples. The advice section must be tailored to the specific friend: anchor each suggestion in observed keywords, examples, message length, active times, or dimension evidence. Include uncertainty and counter-evidence. Do not diagnose mental health or infer unrelated sensitive attributes.",
            "",
        ]
    )
    return "\n".join(lines)


def render_report(
    contact_name: str,
    stats: dict[str, object],
    mbti: dict[str, object],
    samples: list[dict[str, str]],
    keywords: list[dict[str, object]],
    chart_name: str,
    llm_context_name: str,
    raw_count: int,
    stats_count: int,
    analysis_subject: str,
) -> str:
    subject_phrase = "这段对话" if analysis_subject == "双方对话" else analysis_subject
    subject_particle = ""
    analysis_profile = stats.get("analysis_profile", {}) if isinstance(stats.get("analysis_profile"), dict) else {}
    topic_buckets_value = stats.get("topic_buckets", {}) if isinstance(stats.get("topic_buckets"), dict) else {}
    response_stats_value = stats.get("response_stats", {}) if isinstance(stats.get("response_stats"), dict) else {}
    sender_profiles_value = stats.get("sender_profiles", {}) if isinstance(stats.get("sender_profiles"), dict) else {}
    lines = [
        f"# {contact_name} MBTI 聊天分析报告",
        "",
        f"![聊天统计图]({chart_name})",
        "",
        "## 分析范围",
        "",
        f"- 原始文本消息: {raw_count} 条",
        f"- 清洗后口语化消息: {stats_count} 条",
        f"- 抽样消息: {stats['sampled_messages']} 条（至少 5%）",
        f"- 统计对象: 双方对话",
        f"- MBTI分析对象: {analysis_subject}",
        f"- 时间范围: {stats['start_time'] or '未知'} 至 {stats['end_time'] or '未知'}",
        f"- 活跃天数: {stats['active_days']}",
        f"- 平均消息长度: {stats['avg_length']} 字符",
        f"- 30分钟会话数: {stats.get('session_count', 0)}",
        "",
        "## 结论先行",
        "",
        f"基于清洗后的口语化聊天文本，{subject_phrase}{subject_particle}更可能呈现 **{mbti['type']}** 倾向，置信度为 **{mbti['confidence']}**。这是从聊天表达和互动模式推断出的沟通风格，不等同于正式人格测评。",
        "",
        "## 高频关键词",
        "",
        "| 关键词 | 次数 | 示例 |",
        "|---|---:|---|",
    ]
    for item in keywords[:20]:
        lines.append(f"| {short_quote(item['keyword'], 18)} | {item['count']} | {short_quote(item['example'], 48)} |")

    lines.extend(
        [
            "",
            "## 互动统计指标",
            "",
            "| 指标 | 数值 |",
            "|---|---:|",
            f"| {analysis_subject}平均字数 | {analysis_profile.get('avg_length', '未知')} |",
            f"| {analysis_subject}中位字数 | {analysis_profile.get('median_length', '未知')} |",
            f"| {analysis_subject}短句占比 | {analysis_profile.get('short_ratio', '未知')} |",
            f"| {analysis_subject}问句占比 | {analysis_profile.get('question_ratio', '未知')} |",
            f"| {analysis_subject}笑/吐槽占比 | {analysis_profile.get('laugh_ratio', '未知')} |",
            f"| {analysis_subject}表情占比 | {analysis_profile.get('emoji_ratio', '未知')} |",
            f"| {analysis_subject}数字/时间表达占比 | {analysis_profile.get('numeric_ratio', '未知')} |",
        ]
    )
    for sender, profile in list(sender_profiles_value.items())[:4]:
        if isinstance(profile, dict):
            lines.append(f"| {sender}发言画像 | {profile.get('messages', 0)}条 / 均长{profile.get('avg_length', 0)} / 短句{profile.get('short_ratio', 0)} |")
    for sender, profile in list(response_stats_value.items())[:4]:
        if isinstance(profile, dict):
            lines.append(f"| {sender}跨人回复中位数 | {profile.get('median_minutes', '未知')}分钟 |")
    if topic_buckets_value:
        lines.extend(["", "主题信号: " + "；".join(f"{name} {count}" for name, count in list(topic_buckets_value.items())[:6])])

    lines.extend(
        [
            "",
            f"> 给大模型二次分析的证据包见 [{llm_context_name}]({llm_context_name})。",
            "",
            "## 四个维度",
            "",
        ]
    )

    pair_names = {
        "E/I": "外向 E / 内向 I",
        "S/N": "实感 S / 直觉 N",
        "T/F": "思考 T / 情感 F",
        "J/P": "判断 J / 知觉 P",
    }
    for item in mbti["pairs"]:
        pair = item["pair"]
        evidence = item["evidence"][:2]
        counter = item["counter_evidence"][:1]
        winner_text = "不明显" if item["winner"] == "X" else item["winner"]
        lines.append(f"### {pair_names[pair]}: 倾向 {winner_text}")
        lines.append("")
        lines.append(f"- 分数: {item['left_score']} / {item['right_score']}，差值 {item['margin']}。")
        if item["winner"] == "X":
            lines.append("- 主要依据: 两侧证据接近或都不足，暂不强行归类。")
        elif evidence:
            lines.append("- 主要依据: " + "；".join(short_quote(text) for text in evidence))
        else:
            lines.append("- 主要依据: 明确文本证据较少，更多依赖消息长度、问题句、时间表达等弱信号。")
        if counter:
            lines.append("- 反向证据: " + "；".join(short_quote(text) for text in counter))
        else:
            lines.append("- 反向证据: 当前样本中不明显。")
        lines.append("")

    sample_lines = []
    for msg in samples[:10]:
        meta = " | ".join(part for part in (msg["time"], msg["sender"]) if part)
        prefix = f"[{meta}] " if meta else ""
        sample_lines.append(prefix + short_quote(msg["content"], 90))

    lines.extend(
        [
            "## 沟通画像",
            "",
            "- 互动节奏: 结合活跃时间、消息长度和样本内容判断 TA 的回复偏好；如果统计图显示集中时段明显，可优先在这些时段沟通。",
            "- 表达方式: 观察 TA 是否更常给结论、给细节、表达感受、提出可能性，由此调整你的提问方式。",
            "- 决策风格: J 倾向更适合明确时间表和下一步，P 倾向更适合保留选项和轻量推进。",
            "",
            "## 典型样本",
            "",
        ]
    )
    lines.extend(f"- {line}" for line in sample_lines)
    advice = practical_advice(analysis_subject, mbti, stats, keywords, samples)
    lines.extend(
        [
            "",
            "## 相处建议",
            "",
            *advice,
            "",
            "## 注意",
            "",
            "本报告只基于本地聊天文本做倾向性推断。聊天场景、双方关系、近期压力、群聊/私聊差异都会影响表达方式，应把结论当作沟通参考，而不是人格定论。",
            "",
        ]
    )
    return "\n".join(lines)


def practical_advice(
    analysis_subject: str,
    mbti: dict[str, object],
    stats: dict[str, object],
    keywords: list[dict[str, object]],
    samples: list[dict[str, str]],
) -> list[str]:
    type_code = str(mbti.get("type", "XXXX"))
    name = analysis_subject if analysis_subject != "双方对话" else "对方"
    keyword_signals = top_keyword_signals(keywords)
    keyword_text = "、".join(str(item["keyword"]) for item in keyword_signals[:4])
    keyword_example = short_quote(keyword_signals[0].get("example", ""), 44) if keyword_signals else ""
    hour_hint = dominant_hour_window(stats)
    length_hint = dominant_length_label(stats)
    avg_length = stats.get("avg_length", 0)
    e_i = dimension_winner(mbti, "E/I")
    s_n = dimension_winner(mbti, "S/N")
    t_f = dimension_winner(mbti, "T/F")
    j_p = dimension_winner(mbti, "J/P")
    e_evidence = "、".join(dimension_evidence(mbti, "E/I"))
    s_evidence = "、".join(dimension_evidence(mbti, "S/N"))
    t_evidence = "、".join(dimension_evidence(mbti, "T/F"))
    j_evidence = "、".join(dimension_evidence(mbti, "J/P"))

    advice: list[str] = []
    if keyword_text:
        advice.append(
            f"- 先从{name}常聊的东西切进去。高频信号里有“{keyword_text}”，典型句子像“{keyword_example}”。所以别一上来抽象寒暄，可以用“我刚看到/遇到一个跟{keyword_signals[0]['keyword']}有关的事，想听你判断一下”开头，更像你们真实聊天里的入口。"
        )
    if length_hint:
        advice.append(
            f"- 他这边消息常落在“{length_hint}”，平均约 {avg_length} 字/条。适合短回合推进：一条消息只放一个问题，别把背景、情绪、请求全塞在一起；他回一句后你再补下一块，会比长段说明自然。"
        )
    if hour_hint:
        advice.append(
            f"- 时间上可以顺着他的活跃峰值来，统计里更集中的时段是 {hour_hint}。重要但不急的事放在这些时段问，临时催事则直接写“这个今天要不要先定一下”，减少来回试探。"
        )

    if e_i == "E":
        advice.append(
            f"- 外向信号不是“社牛”，更像反应快、会接梗、愿意把话题抛出来。样本里能看到“{e_evidence}”这类表达。跟他聊正事时，先接住一句玩笑或吐槽，再用“那现在先按哪个来？”收回来，会比硬切话题舒服。"
        )
    elif e_i == "I":
        advice.append(
            f"- 他更像选择性回应，样本里有“{e_evidence}”这类短句/慢热信号。别把短回复自动理解成冷淡；把问题拆成“选 A 还是 B？”这种低成本回答，他更容易接。"
        )

    if s_n == "S":
        advice.append(
            f"- S 倾向说明他更吃具体信息，证据里有“{s_evidence}”。找他判断时直接给数字、时间、地点、截图里的关键点，例如“现在有两个方案：A 成本多少，B 风险在哪，你觉得哪个更稳？”不要只说“我感觉这个方向怪怪的”。"
        )
    elif s_n == "N":
        advice.append(
            f"- N 倾向说明他会顺着可能性和原因往外想，证据里有“{s_evidence}”。你可以先抛一个猜想，但最后最好加一句“所以我下一步先验证这个点”，让聊天从脑暴落到行动。"
        )

    if t_f == "T":
        advice.append(
            f"- T 信号很强时，不用把不同意见包装太厚；他更容易接事实、取舍和风险。结合“{t_evidence}”这类表达，可以这样说：“我不是否定你，我是担心 X 会导致 Y；要不先把这个风险排掉？”这比只说“我觉得不太好”更对路。"
        )
    elif t_f == "F":
        advice.append(
            f"- F 信号更明显时，分歧前先照顾关系感。结合“{t_evidence}”这类表达，可以先说“我懂你为什么这样想”，再讲事实和安排。"
        )

    if j_p == "J":
        advice.append(
            f"- J 倾向意味着他不一定喜欢反复悬着，证据里有“{j_evidence}”。一起推进事情时，最好每次结尾都给一个小闭环：“那我先按这个来，今晚/明天给你看结果。”他会更容易感觉事情被接住了。"
        )
    elif j_p == "P":
        advice.append(
            f"- P 倾向意味着他更能接受边聊边试，证据里有“{j_evidence}”。给他两个方案让他挑，比直接钉死路径更自然：“要不先试 A，不行再换 B？”"
        )

    if samples:
        sample_hint = short_quote(samples[min(3, len(samples) - 1)].get("content", ""), 42)
        advice.append(
            f"- 最后保留一点你们平时聊天的松弛感。样本里有“{sample_hint}”这种日常口吻，说明关系不需要一直端着；认真事讲清楚以后，补一句轻松的尾巴，反而更像你们。"
        )
    return advice


def write_sample(path: Path, samples: list[dict[str, str]]) -> None:
    lines = ["# Sampled Messages", ""]
    for idx, msg in enumerate(samples, 1):
        meta = " | ".join(part for part in (msg["time"], msg["sender"]) if part)
        lines.append(f"{idx}. {'[' + meta + '] ' if meta else ''}{msg['content']}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Create WeChat MBTI chat report and SVG statistics chart.")
    parser.add_argument("input", nargs="?", help="wechat-cli export path in JSON, text, or markdown format.")
    parser.add_argument("--chat", help="Fetch messages directly with `wechat-cli history CHAT`.")
    parser.add_argument("--wechat-cli", default="wechat-cli", help="wechat-cli executable path.")
    parser.add_argument("--page-size", type=int, default=500, help="Messages per wechat-cli history page.")
    parser.add_argument("--max-pages", type=int, default=100, help="Maximum pages to fetch. 100*500 = 50000 messages.")
    parser.add_argument("--max-messages", type=int, default=50000, help="Hard cap after de-duplication/truncation.")
    parser.add_argument("--start-time", help="Start time passed to wechat-cli history.")
    parser.add_argument("--end-time", help="End time passed to wechat-cli history.")
    parser.add_argument("--contact-name", default="指定好友", help="Name to display in the report title.")
    parser.add_argument("--sender", help="Keep only messages whose sender label contains this text.")
    parser.add_argument("--analysis-sender", help="Sender label to use for MBTI/keywords/sampling. Defaults to contact name.")
    parser.add_argument("--exclude-sender", help="Drop messages whose sender label contains this text.")
    parser.add_argument("--max-samples", type=int, default=100)
    parser.add_argument("--sample-ratio", type=float, default=0.05, help="Minimum sample ratio from analysis messages.")
    parser.add_argument("--no-colloquial-filter", action="store_true", help="Keep obvious pasted/formal/non-chat text.")
    parser.add_argument("--keyword-limit", type=int, default=80)
    parser.add_argument("--evidence-per-group", type=int, default=40, help="Messages per stratified evidence group for LLM context.")
    parser.add_argument("--output-dir", default="wechat-mbti-report")
    args = parser.parse_args()

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    if args.chat:
        all_messages = run_wechat_history(
            args.chat,
            args.page_size,
            args.max_pages,
            args.max_messages,
            args.start_time,
            args.end_time,
            args.wechat_cli,
            output_dir,
        )
        (output_dir / "messages.json").write_text(json.dumps(all_messages, ensure_ascii=False, indent=2), encoding="utf-8")
    elif args.input:
        all_messages = load_messages(Path(args.input))
    else:
        parser.error("provide either an input export file or --chat for direct wechat-cli fetching")

    clean_messages = all_messages if args.no_colloquial_filter else filter_colloquial_messages(all_messages)
    analysis_sender = args.analysis_sender
    if analysis_sender is None and args.sender:
        analysis_sender = args.sender
    if analysis_sender is None and args.contact_name and args.contact_name != "指定好友":
        analysis_sender = args.contact_name
    analysis_messages = filter_messages(clean_messages, analysis_sender, args.exclude_sender)
    sample_count = max(1, args.max_samples, ceil(len(analysis_messages) * args.sample_ratio))
    samples = choose_samples(analysis_messages, sample_count)
    stats = build_stats(clean_messages, samples, analysis_messages, analysis_sender or "双方对话")
    mbti = score_mbti(samples or analysis_messages)
    keywords = extract_keywords(analysis_messages, args.keyword_limit)
    analysis_subject = analysis_sender if analysis_sender else "双方对话"
    evidence_groups = stratified_evidence(analysis_messages, keywords, args.evidence_per_group)

    chart_path = output_dir / "stats.svg"
    sample_path = output_dir / "sample.md"
    llm_context_path = output_dir / "llm_context.md"
    report_path = output_dir / "report.md"
    analysis_path = output_dir / "analysis.json"

    render_svg(stats, chart_path, args.contact_name)
    write_sample(sample_path, samples)
    llm_context_path.write_text(
        render_llm_context(args.contact_name, stats, mbti, keywords, samples, evidence_groups, analysis_subject),
        encoding="utf-8",
    )
    report_path.write_text(
        render_report(
            args.contact_name,
            stats,
            mbti,
            samples,
            keywords,
            chart_path.name,
            llm_context_path.name,
            len(all_messages),
            len(clean_messages),
            analysis_subject,
        ),
        encoding="utf-8",
    )
    analysis_path.write_text(
        json.dumps(
            {
                "stats": stats,
                "raw_message_count": len(all_messages),
                "clean_message_count": len(clean_messages),
                "analysis_message_count": len(analysis_messages),
                "analysis_subject": analysis_subject,
                "analysis_sender": analysis_sender,
                "sample_ratio": args.sample_ratio,
                "mbti": mbti,
                "keywords": keywords,
                "evidence_groups": evidence_groups,
                "outputs": {
                    "report": str(report_path),
                    "chart": str(chart_path),
                    "sample": str(sample_path),
                    "llm_context": str(llm_context_path),
                },
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print(f"Wrote report: {report_path}")
    print(f"Wrote chart: {chart_path}")
    print(f"Wrote samples: {sample_path}")
    print(f"Wrote LLM context: {llm_context_path}")
    print(f"Wrote analysis: {analysis_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
