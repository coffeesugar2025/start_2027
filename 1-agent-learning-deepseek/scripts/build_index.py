"""生成 notebooks/INDEX.md：把 50+ 个 Notebook 汇总成一张导航表。"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "notebooks_src"
OUT = ROOT / "notebooks" / "INDEX.md"

CHAPTERS = {
    "00_intro": "00 导学",
    "01_agent_core": "01 Agent 核心架构",
    "02_rag": "02 RAG 与知识工程",
    "03_llm": "03 LLM 与模型工程",
    "04_engineering": "04 企业级工程能力",
    "05_integration": "05 企业业务系统集成",
    "06_eval": "06 Agent 评测体系",
}


def title_of(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return path.stem


def cell_counts(path: Path) -> tuple[int, int]:
    text = path.read_text(encoding="utf-8")
    md = len(re.findall(r"^@@ (?:md|markdown)$", text, flags=re.M))
    code = len(re.findall(r"^@@ code$", text, flags=re.M))
    return md, code


def main() -> None:
    lines = [
        "# Notebook 索引",
        "",
        "> 共 51 个 Notebook。建议从 `00_intro/00_环境与学习地图.ipynb` 开始。",
        "> 每个 Notebook 都可以 `Restart & Run All`，离线即可跑通。",
        "",
    ]
    total = 0
    for chapter, display in CHAPTERS.items():
        files = sorted((SRC / chapter).glob("*.cells"))
        if not files:
            continue
        lines += [f"## {display}", "", "| Notebook | 说明 | cell（md+code） |", "| --- | --- | --- |"]
        for src in files:
            md, code = cell_counts(src)
            rel = f"{chapter}/{src.stem}.ipynb"
            lines.append(f"| [{src.stem}](<{rel}>) | {title_of(src)} | {md}+{code} |")
            total += 1
        lines.append("")
    lines += [
        "## 配套材料",
        "",
        "- [大纲逐条对照](../docs/CURRICULUM.md)",
        "- [Notebook 编写规范](../docs/SPEC.md)",
        "- [综合案例 API 契约](../docs/API.md)",
        "- [项目说明](../README.md)",
        "",
        f"_自动生成，共 {total} 个 Notebook。_",
    ]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({total} notebooks)")


if __name__ == "__main__":
    main()
