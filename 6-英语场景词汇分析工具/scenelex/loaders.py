"""输入读取：.docx / .srt / .txt / .md（文件或目录递归）。"""
from __future__ import annotations

from pathlib import Path

from .textclean import (
    Document,
    Segment,
    group_cues,
    is_noise,
    load_filter_patterns,
    parse_srt,
    split_articles,
    to_segments,
)

SUPPORTED_EXT = {".docx", ".srt", ".txt", ".md"}


def read_text_file(path: Path) -> str:
    for enc in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
        try:
            return path.read_text(encoding=enc)
        except UnicodeDecodeError:
            continue
    return ""


def _docx_lines(path: Path) -> list[str]:
    try:
        from docx import Document as DocxDocument
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("读取 .docx 需要 python-docx，请先执行 pip install -r requirements.txt") from exc
    doc = DocxDocument(str(path))
    lines = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            lines.append(" ".join(cell.text for cell in row.cells))
    return lines


def collect_files(path: str | Path) -> list[Path]:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"输入路径不存在：{p}")
    if p.is_dir():
        return sorted(f for f in p.rglob("*") if f.is_file() and f.suffix.lower() in SUPPORTED_EXT)
    if p.suffix.lower() not in SUPPORTED_EXT:
        raise ValueError(f"暂不支持的文件类型：{p.suffix}（支持 {', '.join(sorted(SUPPORTED_EXT))}）")
    return [p]


def load_path(
    path: str | Path,
    noise_rules: str | Path | None = None,
    *,
    srt_window: float = 0,
    use_article_split: bool = True,
) -> list[Document]:
    patterns = load_filter_patterns(noise_rules)
    docs: list[Document] = []

    for file in collect_files(path):
        ext = file.suffix.lower()
        name = file.name

        if ext == ".srt":
            cues = parse_srt(read_text_file(file))
            segments: list[Segment] = []
            for scene_title, group in group_cues(cues, srt_window):
                for cue in group:
                    text = cue["text"].strip()
                    if len(text) < 2 or is_noise(text, patterns):
                        continue
                    segments.append(
                        Segment(
                            text=text,
                            source=name,
                            article=scene_title,
                            index=len(segments),
                            meta={"start": cue["start"], "end": cue["end"]},
                        )
                    )
            docs.append(Document(str(file), name, segments))
            continue

        if ext == ".docx":
            lines = _docx_lines(file)
        else:
            lines = read_text_file(file).splitlines()

        articles = split_articles(lines) if use_article_split else [("", lines)]
        segments = []
        for title, body in articles:
            segments.extend(to_segments(title or file.stem, body, name, patterns))
        for i, seg in enumerate(segments):
            seg.index = i
        docs.append(Document(str(file), name, segments))

    return docs
