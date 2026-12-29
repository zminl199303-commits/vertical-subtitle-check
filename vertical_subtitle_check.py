"""Lint SRT subtitles for vertical short-form video."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, TextIO


_TIME_RE = re.compile(
    r"^(\d{2}):(\d{2}):(\d{2}),(\d{3})\s*-->\s*"
    r"(\d{2}):(\d{2}):(\d{2}),(\d{3})$"
)
_INDEX_RE = re.compile(r"^\d+$")
_PUNCTUATION = set("。！？、；：「」『』,.!?;:\"'")


def _timestamp_to_seconds(
    hours: str, minutes: str, seconds: str, milliseconds: str
) -> float:
    """Convert the captured components of an SRT timestamp to seconds."""
    return (
        int(hours) * 3600
        + int(minutes) * 60
        + int(seconds)
        + int(milliseconds) / 1000
    )


def _parse_time_line(line: str) -> Optional[tuple[float, float]]:
    """Parse a timestamp line, returning None when it is malformed."""
    match = _TIME_RE.fullmatch(line.strip())
    if match is None:
        return None

    values = match.groups()
    start = _timestamp_to_seconds(*values[:4])
    end = _timestamp_to_seconds(*values[4:])
    return start, end


def parse_srt(text: str) -> List[Dict[str, Any]]:
    """Parse SRT blocks, skipping blocks without a valid timestamp line."""
    normalized = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    entries: List[Dict[str, Any]] = []

    for block in re.split(r"\n[ \t]*\n", normalized):
        lines = block.split("\n")
        if not lines or not any(line.strip() for line in lines):
            continue

        explicit_index: Optional[int] = None
        time_position = 0
        if _INDEX_RE.fullmatch(lines[0].strip()):
            explicit_index = int(lines[0].strip())
            time_position = 1

        if time_position >= len(lines):
            continue

        timestamps = _parse_time_line(lines[time_position])
        if timestamps is None:
            continue

        start, end = timestamps
        subtitle_lines = lines[time_position + 1 :]
        while subtitle_lines and not subtitle_lines[-1].strip():
            subtitle_lines.pop()

        entries.append(
            {
                "index": explicit_index if explicit_index is not None else len(entries) + 1,
                "start": start,
                "end": end,
                "lines": subtitle_lines,
            }
        )

    return entries


def format_timestamp(seconds: float) -> str:
    """Format a non-negative time in seconds as an SRT timestamp."""
    milliseconds = max(0, int(round(seconds * 1000)))
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    whole_seconds, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{whole_seconds:02d},{millis:03d}"


def _contains_punctuation(text: str) -> bool:
    """Return whether text contains configured punctuation outside decimals."""
    for position, char in enumerate(text):
        if char not in _PUNCTUATION:
            continue
        if (
            char == "."
            and position > 0
            and position + 1 < len(text)
            and text[position - 1].isdigit()
            and text[position + 1].isdigit()
        ):
            continue
        return True
    return False


def check_entries(
    entries: Sequence[Dict[str, Any]],
    min_duration: float = 0.8,
    max_duration: float = 7.0,
    max_line_chars: int = 18,
    min_gap: float = 0.1,
    allow_punctuation: bool = False,
) -> Dict[str, Any]:
    """Check parsed subtitle entries and return a stable report structure."""
    if not entries:
        empty_issue = {"code": "empty_input", "message": "没有可检查的字幕条目"}
        return {
            "ok": False,
            "summary": {
                "entry_count": 0,
                "issue_count": 1,
                "issue_counts": {"empty_input": 1},
            },
            "entries": [],
            "issues": [empty_issue],
        }

    checked: List[Dict[str, Any]] = []
    counts: Counter[str] = Counter()
    previous: Optional[Dict[str, Any]] = None

    for entry in entries:
        start = float(entry["start"])
        end = float(entry["end"])
        duration = end - start
        lines = [str(line) for line in entry.get("lines", [])]
        issues: List[Dict[str, str]] = []

        def add_issue(code: str, message: str) -> None:
            """Append an issue and update the report's issue counts."""
            issues.append({"code": code, "message": message})
            counts[code] += 1

        if end <= start:
            add_issue(
                "invalid_duration",
                f"结束时间 {format_timestamp(end)} 必须晚于开始时间 {format_timestamp(start)}",
            )
        else:
            if duration < min_duration:
                add_issue(
                    "duration_too_short",
                    f"时长 {duration:.3f} 秒，小于最短要求 {min_duration:.3f} 秒",
                )
            if duration > max_duration:
                add_issue(
                    "duration_too_long",
                    f"时长 {duration:.3f} 秒，超过最长要求 {max_duration:.3f} 秒",
                )

        for line_number, line in enumerate(lines, start=1):
            char_count = len(line)
            if char_count > max_line_chars:
                add_issue(
                    "line_too_long",
                    f"第 {line_number} 行有 {char_count} 个字符，超过上限 {max_line_chars}",
                )

        text = "\n".join(lines)
        if not text.strip():
            add_issue("empty_text", "字幕文本为空")

        if not allow_punctuation and _contains_punctuation(text):
            add_issue("punctuation_found", "字幕文本含有不允许的标点")

        if previous is not None:
            previous_start = float(previous["start"])
            previous_end = float(previous["end"])
            if start < previous_start:
                add_issue(
                    "out_of_order",
                    f"开始时间 {format_timestamp(start)} 早于上一条 "
                    f"{format_timestamp(previous_start)}",
                )
            if start < previous_end:
                add_issue(
                    "overlap",
                    f"开始时间 {format_timestamp(start)} 早于上一条结束时间 "
                    f"{format_timestamp(previous_end)}",
                )
            elif 0 <= start - previous_end < min_gap:
                add_issue(
                    "gap_too_small",
                    f"与上一条间隔 {start - previous_end:.3f} 秒，小于要求 "
                    f"{min_gap:.3f} 秒",
                )

        checked.append(
            {
                "index": int(entry["index"]),
                "start": start,
                "end": end,
                "duration": duration,
                "text": text,
                "issues": issues,
            }
        )
        previous = entry

    issue_count = sum(counts.values())
    return {
        "ok": issue_count == 0,
        "summary": {
            "entry_count": len(checked),
            "issue_count": issue_count,
            "issue_counts": dict(sorted(counts.items())),
        },
        "entries": checked,
        "issues": [],
    }


def lint_srt(
    text: str,
    min_duration: float = 0.8,
    max_duration: float = 7.0,
    max_line_chars: int = 18,
    min_gap: float = 0.1,
    allow_punctuation: bool = False,
) -> Dict[str, Any]:
    """Parse and lint SRT text in one call."""
    return check_entries(
        parse_srt(text),
        min_duration=min_duration,
        max_duration=max_duration,
        max_line_chars=max_line_chars,
        min_gap=min_gap,
        allow_punctuation=allow_punctuation,
    )


def _build_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="检查竖屏短视频 SRT 字幕的时间与文本规范。"
    )
    parser.add_argument("path", help="SRT 文件路径，或使用 - 从 stdin 读取")
    parser.add_argument("--json", action="store_true", help="以 JSON 格式输出报告")
    parser.add_argument("--min-duration", type=float, default=0.8)
    parser.add_argument("--max-duration", type=float, default=7.0)
    parser.add_argument("--max-line-chars", type=int, default=18)
    parser.add_argument("--min-gap", type=float, default=0.1)
    parser.add_argument(
        "--allow-punctuation",
        action="store_true",
        help="允许字幕文本中出现标点",
    )
    return parser


def _print_human_report(report: Dict[str, Any], stream: TextIO) -> None:
    """Write a concise human-readable report."""
    if report["issues"]:
        for issue in report["issues"]:
            print(f"{issue['code']}: {issue['message']}", file=stream)
    else:
        for entry in report["entries"]:
            for issue in entry["issues"]:
                print(f"[字幕{entry['index']}] {issue['code']}: {issue['message']}", file=stream)

    summary = report["summary"]
    if report["ok"]:
        print(f"OK：检查 {summary['entry_count']} 条字幕，未发现问题", file=stream)
    else:
        print(
            f"汇总：{summary['entry_count']} 条字幕，发现 "
            f"{summary['issue_count']} 个问题",
            file=stream,
        )


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Run the CLI and return 0 for clean input, 1 for findings, or 2 for errors."""
    parser = _build_parser()
    args = parser.parse_args(argv)

    if (
        args.min_duration < 0
        or args.max_duration < 0
        or args.min_gap < 0
        or args.max_line_chars < 0
        or args.min_duration > args.max_duration
    ):
        print("参数错误：时长、间隔和行长不能为负，且最小时长不能大于最大时长", file=sys.stderr)
        return 2

    try:
        if args.path == "-":
            text = sys.stdin.read()
        else:
            text = Path(args.path).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        print(f"IO 错误：{exc}", file=sys.stderr)
        return 2

    report = lint_srt(
        text,
        min_duration=args.min_duration,
        max_duration=args.max_duration,
        max_line_chars=args.max_line_chars,
        min_gap=args.min_gap,
        allow_punctuation=args.allow_punctuation,
    )
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        _print_human_report(report, sys.stdout)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
