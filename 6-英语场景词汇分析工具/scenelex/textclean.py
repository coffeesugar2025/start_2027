"""文本清洗、编号分篇、SRT 解析与噪音过滤。"""
from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

# 兼容 `<1>,标题`、`$<1>$  , 标题`、`< 1 >, 标题` 等导出格式
ARTICLE_HEAD_RE = re.compile(r"^\s*\$?\s*<\s*(\d+)\s*>\s*\$?\s*,?\s*(.*)$")
SRT_TIME_RE = re.compile(
    r"(?P<start>\d{1,2}:\d{2}:\d{2}[,.]\d{3})\s*-->\s*"
    r"(?P<end>\d{1,2}:\d{2}:\d{2}[,.]\d{3})"
)
INLINE_TAG_RE = re.compile(r"<[^>]+>|\{[^}]+\}")
ESCAPE_RE = re.compile(r"\\([$`_{}#])")


@dataclass
class Segment:
    """最小的分析单元：一个段落或一条字幕。"""

    text: str
    source: str                      # 来源文件名
    article: str                     # 文章标题 / 字幕场景名
    index: int
    meta: dict = field(default_factory=dict)


@dataclass
class Document:
    path: str
    name: str
    segments: list[Segment]


def clean_line(line: str) -> str:
    """还原转义、去掉行内标签、压缩空白。"""
    line = html.unescape(line)
    line = ESCAPE_RE.sub(r"\1", line)
    line = INLINE_TAG_RE.sub(" ", line)
    line = re.sub(r"\s+", " ", line).strip()
    return line


def load_filter_patterns(path: str | Path | None) -> list[re.Pattern]:
    """读取行级噪音过滤正则。"""
    if not path or not Path(path).exists():
        return []
    patterns: list[re.Pattern] = []
    for raw in Path(path).read_text(encoding="utf-8").splitlines():
        raw = raw.strip()
        if not raw or raw.startswith("#"):
            continue
        try:
            patterns.append(re.compile(raw, re.IGNORECASE))
        except re.error:
            continue
    return patterns


def is_noise(text: str, patterns: Iterable[re.Pattern]) -> bool:
    return any(p.search(text) for p in patterns)


def split_articles(lines: list[str]) -> list[tuple[str, list[str]]]:
    """把一份含 `<1>,标题` 编号的文档拆成多篇文章。

    没有检测到至少 2 个编号时，整篇当作一篇文章。
    """
    hits: list[tuple[int, re.Match]] = []
    for i, ln in enumerate(lines):
        m = ARTICLE_HEAD_RE.match(ln)
        if m:
            hits.append((i, m))
    if len(hits) < 2:
        title = next((clean_line(x) for x in lines if clean_line(x)), "")[:80]
        return [(title, lines)]

    articles: list[tuple[str, list[str]]] = []
    for k, (start, m) in enumerate(hits):
        end = hits[k + 1][0] if k + 1 < len(hits) else len(lines)
        title = clean_line(m.group(2))[:120] or f"第 {m.group(1)} 篇"
        articles.append((title, lines[start + 1 : end]))
    return articles


def to_segments(
    article_title: str,
    lines: list[str],
    source: str,
    patterns: Iterable[re.Pattern],
    *,
    min_chars: int = 12,
) -> list[Segment]:
    segs: list[Segment] = []
    for ln in lines:
        text = clean_line(ln)
        if len(text) < min_chars or is_noise(text, patterns):
            continue
        if text.startswith(("#", "http://", "https://", "www.")):
            continue
        segs.append(
            Segment(text=text, source=source, article=article_title, index=len(segs))
        )
    return segs


def parse_srt(text: str) -> list[dict]:
    """解析 SRT，返回 [{start, end, text}, ...]。"""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    blocks = re.split(r"\n\s*\n", normalized)
    cues: list[dict] = []
    for block in blocks:
        raw_lines = [clean_line(x) for x in block.splitlines()]
        raw_lines = [x for x in raw_lines if x]
        if not raw_lines:
            continue
        time_line = next((x for x in raw_lines if SRT_TIME_RE.search(x)), None)
        start = end = ""
        if time_line:
            m = SRT_TIME_RE.search(time_line)
            start, end = m.group("start"), m.group("end")
        body = [
            x
            for x in raw_lines
            if x != time_line and not re.fullmatch(r"\d+", x) and not SRT_TIME_RE.search(x)
        ]
        content = " ".join(body).strip()
        if content:
            cues.append({"start": start, "end": end, "text": content})
    return cues


def _to_seconds(stamp: str) -> float | None:
    if not stamp:
        return None
    try:
        h, m, rest = stamp.replace(",", ".").split(":")
        return int(h) * 3600 + int(m) * 60 + float(rest)
    except (ValueError, TypeError):
        return None


def _fmt_seconds(seconds: float) -> str:
    seconds = max(0, int(seconds))
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


def group_cues(cues: list[dict], window_seconds: float = 0) -> list[tuple[str, list[dict]]]:
    """按时间窗口把字幕切成场景；window_seconds<=0 时整片作为一个场景。"""
    if not cues:
        return []
    if window_seconds <= 0:
        return [(f"全片（{len(cues)} 条字幕）", cues)]

    groups: list[tuple[str, list[dict]]] = []
    cur: list[dict] = []
    group_start: float | None = None
    for cue in cues:
        start = _to_seconds(cue["start"])
        if start is not None and group_start is not None and start - group_start >= window_seconds:
            label = f"场景 {len(groups) + 1:02d} [{_fmt_seconds(group_start)} 起]"
            groups.append((label, cur))
            cur, group_start = [], None
        if group_start is None and start is not None:
            group_start = start
        cur.append(cue)
    if cur:
        label = (
            f"场景 {len(groups) + 1:02d} [{_fmt_seconds(group_start or 0)} 起]"
            if group_start is not None
            else f"场景 {len(groups) + 1:02d}"
        )
        groups.append((label, cur))
    return groups
