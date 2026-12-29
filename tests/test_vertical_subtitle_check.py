"""Tests for vertical_subtitle_check."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import vertical_subtitle_check as checker


def make_srt(start: str, end: str, text: str, index: int = 1) -> str:
    """Build a one-entry SRT fixture."""
    return f"{index}\n{start} --> {end}\n{text}\n"


class SubtitleCheckTests(unittest.TestCase):
    """Exercise parsing, lint rules, JSON output, and CLI status codes."""

    def test_normal_subtitle_has_no_issues(self) -> None:
        """A properly spaced subtitle passes all defaults."""
        source = (
            "1\n00:00:00,000 --> 00:00:02,000\n"
            "你好世界\n\n"
            "2\n00:00:02,500 --> 00:00:04,500\n继续前行\n"
        )
        report = checker.lint_srt(source)
        self.assertTrue(report["ok"])
        self.assertEqual(report["summary"]["entry_count"], 2)

    def test_short_duration(self) -> None:
        """A subtitle shorter than the configured minimum is flagged."""
        report = checker.lint_srt(make_srt("00:00:00,000", "00:00:00,500", "你好"))
        self.assertIn("duration_too_short", [i["code"] for i in report["entries"][0]["issues"]])

    def test_long_line(self) -> None:
        """A line exceeding the default character limit is flagged."""
        report = checker.lint_srt(make_srt("00:00:00,000", "00:00:02,000", "这是一条超过十八个字符的竖屏字幕文本内容"))
        self.assertIn("line_too_long", [i["code"] for i in report["entries"][0]["issues"]])

    def test_punctuation(self) -> None:
        """Punctuation is rejected by default and can be allowed."""
        source = make_srt("00:00:00,000", "00:00:02,000", "你好！")
        report = checker.lint_srt(source)
        self.assertIn("punctuation_found", [i["code"] for i in report["entries"][0]["issues"]])
        self.assertTrue(checker.lint_srt(source, allow_punctuation=True)["ok"])

    def test_overlap(self) -> None:
        """Overlapping entries report an issue on the later entry."""
        source = (
            "1\n00:00:00,000 --> 00:00:02,000\n甲\n\n"
            "2\n00:00:01,500 --> 00:00:03,000\n乙\n"
        )
        report = checker.lint_srt(source)
        self.assertIn("overlap", [i["code"] for i in report["entries"][1]["issues"]])

    def test_gap_too_small(self) -> None:
        """A positive gap below the configured threshold is flagged."""
        source = (
            "1\n00:00:00,000 --> 00:00:01,000\n甲\n\n"
            "2\n00:00:01,050 --> 00:00:02,000\n乙\n"
        )
        report = checker.lint_srt(source)
        self.assertIn("gap_too_small", [i["code"] for i in report["entries"][1]["issues"]])

    def test_out_of_order(self) -> None:
        """A later entry starting earlier is reported as out of order."""
        source = (
            "1\n00:00:02,000 --> 00:00:03,000\n甲\n\n"
            "2\n00:00:01,000 --> 00:00:02,000\n乙\n"
        )
        report = checker.lint_srt(source)
        self.assertIn("out_of_order", [i["code"] for i in report["entries"][1]["issues"]])

    def test_json_structure(self) -> None:
        """JSON CLI output is valid and includes stable report fields."""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.srt"
            path.write_text(make_srt("00:00:00,000", "00:00:02,000", "你好"), encoding="utf-8")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                status = checker.main([str(path), "--json"])
        self.assertEqual(status, 0)
        decoded = json.loads(output.getvalue())
        self.assertEqual(set(decoded), {"ok", "summary", "entries", "issues"})

    def test_main_exit_codes(self) -> None:
        """CLI returns the specified clean, lint, and I/O status codes."""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.srt"
            path.write_text(make_srt("00:00:00,000", "00:00:00,200", "短"), encoding="utf-8")
            self.assertEqual(checker.main([str(path)]), 1)
            self.assertEqual(checker.main([str(Path(directory) / "missing.srt")]), 2)


if __name__ == "__main__":
    unittest.main()
