"""Notebook 交付物测试：数量、结构、执行产物、源码同步。"""

from __future__ import annotations

import sys
from pathlib import Path

import nbformat
import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "notebooks_src"
OUT = ROOT / "notebooks"
sys.path.insert(0, str(ROOT / "scripts"))

import notebooks as nb_tools  # noqa: E402

EXPECTED = {
    "00_intro": 1,
    "01_agent_core": 11,
    "02_rag": 7,
    "03_llm": 7,
    "04_engineering": 9,
    "05_integration": 8,
    "06_eval": 8,
}


def sources() -> list[Path]:
    return sorted(SRC.glob("*/*.cells"))


def test_expected_counts():
    total = 0
    for chapter, count in EXPECTED.items():
        files = list((SRC / chapter).glob("*.cells"))
        assert len(files) == count, f"{chapter} 应有 {count} 个，实际 {len(files)}"
        total += count
    assert len(sources()) == total == 51


def test_structure():
    for src in sources():
        text = src.read_text(encoding="utf-8")
        assert "## 小结" in text, f"{src.name} 缺少小结"
        assert "## 练习" in text, f"{src.name} 缺少练习"
        assert text.count("@@ code") >= 3, f"{src.name} 代码 cell 太少"


def test_notebooks_executed():
    for src in sources():
        target = OUT / src.parent.name / f"{src.stem}.ipynb"
        assert target.exists(), f"缺少 {target}"
        nb = nbformat.read(target, as_version=4)
        code_cells = [c for c in nb.cells if c.cell_type == "code"]
        assert any(c.get("outputs") for c in code_cells), f"{target.name} 未执行（无输出）"


def test_sources_in_sync():
    for src in sources():
        target = OUT / src.parent.name / f"{src.stem}.ipynb"
        fresh = nb_tools.build_notebook(src)
        on_disk = nbformat.read(target, as_version=4)
        assert [c.source for c in fresh.cells] == [c.source for c in on_disk.cells], (
            f"{target.name} 与源文件不同步，请运行 scripts/notebooks.py build"
        )


@pytest.mark.parametrize("chapter", list(EXPECTED))
def test_chapter_dirs_exist(chapter: str):
    assert (OUT / chapter).is_dir()
