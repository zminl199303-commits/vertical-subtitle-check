# vertical-subtitle-check

**状态 / Status:** New project / 新项目 · 0.1.0 · 尚无用户量与星标数据 / No user or star data yet.

## 用途 / Purpose

检查竖屏短视频 SRT 字幕的时长、行长、标点、条目顺序和条目间隔。工具仅使用 Python 标准库。

Lint SRT subtitles for vertical short-form video, including duration, line length, punctuation, order, and spacing. Uses only the Python standard library.

## 安装 / Install

Python 3.9 或更高版本。可直接运行：

Python 3.9 or newer. Run directly:

```text
python vertical_subtitle_check.py examples/sample.srt
```

也可安装命令行入口：

Install the command-line entry point:

```text
python -m pip install .
vertical-subtitle-check examples/sample.srt
```

## 示例 / Examples

```text
python vertical_subtitle_check.py examples/sample.srt --json
python vertical_subtitle_check.py - --min-duration 0.8 < examples/sample.srt
```

配置项包括 `--min-duration`、`--max-duration`、`--max-line-chars`、`--min-gap` 和 `--allow-punctuation`。使用 `--help` 查看详情。

Options include `--min-duration`, `--max-duration`, `--max-line-chars`, `--min-gap`, and `--allow-punctuation`. See `--help` for details.

## 输出 / Output

默认输出逐条问题及汇总；无问题时输出 OK。`--json` 输出稳定字段的 JSON 报告。退出码：0 无问题，1 发现字幕问题，2 用法或 IO 错误。

By default, prints per-entry findings and a summary, or OK when clean. `--json` emits a JSON report with stable fields. Exit codes: 0 clean, 1 lint findings, 2 usage or I/O error.

## 路线图 / Roadmap

- 后续评估更多 SRT 边界情况与可选规则。
- Review additional SRT edge cases and optional lint rules.

## 贡献 / Contributing

欢迎通过 issue 或 pull request 提交问题、测试和改进；请保持标准库依赖，并运行 `python -m unittest discover -s tests`。

Issues and pull requests for bug reports, tests, and improvements are welcome. Keep the project standard-library-only and run `python -m unittest discover -s tests`.
