"""把分析结果写成 CSV / JSON / Markdown。"""
from __future__ import annotations

import csv
import json
from pathlib import Path


def _md_cell(value) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def _write_csv(path: Path, header: list[str], rows: list[list]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)


def write_reports(result: dict, output_dir: str | Path) -> list[Path]:
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    # 1. 全局高频词
    p = out / "高频词汇.csv"
    _write_csv(
        p,
        ["排名", "词汇", "全局频次", "出现该词的片段数"],
        [[r["rank"], r["word"], r["count"], r["segment_df"]] for r in result["global_terms"]],
    )
    written.append(p)

    # 2. 每个场景的代表词
    p = out / "场景分组词汇.csv"
    rows = []
    for scene in result["scenes"]:
        for r in scene["top_terms"]:
            rows.append(
                [
                    scene["name"],
                    r["rank"],
                    r["word"],
                    r["count"],
                    r["global_count"],
                    r["lift"],
                    r["scene_score"],
                ]
            )
    _write_csv(
        p,
        ["场景", "排名", "词汇", "场景内频次", "全局频次", "区分度lift", "场景得分"],
        rows,
    )
    written.append(p)

    # 3. 每个场景的代表短语
    p = out / "场景短语.csv"
    rows = []
    for scene in result["scenes"]:
        for r in scene["top_phrases"]:
            rows.append(
                [
                    scene["name"],
                    r["rank"],
                    r["word"],
                    r["count"],
                    r["global_count"],
                    r["lift"],
                    r["scene_score"],
                ]
            )
    _write_csv(
        p,
        ["场景", "排名", "短语", "场景内频次", "全局频次", "区分度lift", "场景得分"],
        rows,
    )
    written.append(p)

    # 4. 片段归类明细
    p = out / "片段归类明细.csv"
    _write_csv(
        p,
        ["来源文件", "文章/字幕场景", "片段序号", "归入场景", "得分", "文本"],
        [
            [
                a["source"],
                a["article"],
                a["index"],
                a["scene"],
                a["score"],
                a["text"],
            ]
            for a in result["assignments"]
        ],
    )
    written.append(p)

    # 5. 完整 JSON
    p = out / "场景分组结果.json"
    p.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    written.append(p)

    # 6. Markdown 报告
    p = out / "分析报告.md"
    p.write_text(build_markdown(result), encoding="utf-8")
    written.append(p)
    return written


def build_markdown(result: dict) -> str:
    meta = result["meta"]
    lines = [
        "# 高频词汇与场景词汇分组报告",
        "",
        f"- 文档数：**{meta['document_count']}**（{', '.join(meta['sources'][:8])}"
        f"{' 等' if len(meta['sources']) > 8 else ''}）",
        f"- 分析片段：**{meta['segment_count']}** ｜ 有效词次：**{meta['token_count']}** ｜ 不同词形：**{meta['unique_terms']}**",
        f"- 场景数：**{meta['scene_count']}** ｜ 归类模式：`{meta['scene_mode']}` ｜ 判定阈值：`{meta['min_score']}`",
        "",
        "> 场景得分 = 场景内频次 × √lift；lift 衡量该词是否集中出现在某一场景。",
        "",
        "## 一、全局高频词汇（Top %d）" % len(result["global_terms"]),
        "",
        "| 排名 | 词汇 | 频次 | 出现片段数 |",
        "| --- | --- | --- | --- |",
    ]
    for r in result["global_terms"][:30]:
        lines.append(
            f"| {r['rank']} | {_md_cell(r['word'])} | {r['count']} | {r['segment_df']} |"
        )
    if len(result["global_terms"]) > 30:
        lines.append("")
        lines.append(f"> 完整榜单见 `高频词汇.csv`（共 {len(result['global_terms'])} 条）。")

    lines += ["", "## 二、按场景分组的词汇", ""]
    for scene in result["scenes"]:
        lines += [
            f"### {scene['name']}",
            "",
            f"片段数 **{scene['segment_count']}** ｜ 词次 **{scene['token_count']}** ｜ "
            f"来源文件 {len(scene['sources'])} 个",
            "",
            "| 排名 | 场景词汇 | 场景内频次 | 全局频次 | lift | 场景得分 |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        for r in scene["top_terms"]:
            lines.append(
                f"| {r['rank']} | {_md_cell(r['word'])} | {r['count']} | "
                f"{r['global_count']} | {r['lift']} | {r['scene_score']} |"
            )
        if scene["top_phrases"]:
            lines += [
                "",
                "**代表性短语**："
                + "、".join(
                    f"`{_md_cell(r['word'])}`({r['count']})" for r in scene["top_phrases"][:10]
                ),
            ]
        if scene["samples"]:
            lines += ["", "**片段示例**："]
            for s in scene["samples"]:
                lines.append(f"- *{_md_cell(s['article'])}*：{_md_cell(s['text'])}…")
        lines.append("")

    lines += [
        "## 三、输出文件说明",
        "",
        "| 文件 | 内容 |",
        "| --- | --- |",
        "| `高频词汇.csv` | 全局词频与出现片段数 |",
        "| `场景分组词汇.csv` | 各场景代表词（含 lift 与场景得分） |",
        "| `场景短语.csv` | 各场景代表性 2-gram 短语 |",
        "| `片段归类明细.csv` | 每个段落/字幕条被归到哪个场景及得分 |",
        "| `场景分组结果.json` | 完整结构化结果，供二次开发 |",
        "| `分析报告.md` | 本文件 |",
        "",
    ]
    return "\n".join(lines)
