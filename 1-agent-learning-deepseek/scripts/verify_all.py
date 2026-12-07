"""交付前统一验收：内容规范 + 执行产物 + 源码同步。

```bash
uv run python scripts/verify_all.py
```
"""

from __future__ import annotations

import sys
from pathlib import Path

import nbformat

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "notebooks_src"
OUT = ROOT / "notebooks"

EXPECTED = {
    "00_intro": 1,
    "01_agent_core": 11,
    "02_rag": 7,
    "03_llm": 7,
    "04_engineering": 9,
    "05_integration": 8,
    "06_eval": 8,
}


def check_source(path: Path) -> list[str]:
    problems: list[str] = []
    text = path.read_text(encoding="utf-8")
    md = text.count("@@ md")
    code = text.count("@@ code")
    if md + code < 8:
        problems.append(f"cell 太少（{md + code}）")
    if code < 3:
        problems.append(f"代码 cell 太少（{code}）")
    if "## 小结" not in text:
        problems.append("缺少「## 小结」")
    if "## 练习" not in text:
        problems.append("缺少「## 练习」")
    return problems


def check_notebook(path: Path) -> list[str]:
    problems: list[str] = []
    nb = nbformat.read(path, as_version=4)
    code_cells = [c for c in nb.cells if c.cell_type == "code"]
    executed = [c for c in code_cells if c.get("outputs")]
    if not code_cells:
        problems.append("没有代码 cell")
    elif not executed:
        problems.append("未执行（无输出）")
    if nb.metadata.get("kernelspec", {}).get("name") != "python3":
        problems.append("kernelspec 不是 python3")
    return problems


def main() -> None:
    rows = []
    failed = 0
    for chapter, expected in EXPECTED.items():
        count = len(list((SRC / chapter).glob("*.cells")))
        if count != expected:
            print(f"[数量不符] {chapter}: 期望 {expected}，实际 {count}")
            failed += 1

    for src in sorted(SRC.glob("*/*.cells")):
        nb = OUT / src.parent.name / f"{src.stem}.ipynb"
        problems = check_source(src)
        if not nb.exists():
            problems.append("ipynb 未生成")
        else:
            problems.extend(check_notebook(nb))
        status = "OK" if not problems else "FAIL"
        if problems:
            failed += 1
        rows.append((src.parent.name, src.stem, status, "; ".join(problems)))

    print(f"{'CHAPTER':<18}{'NOTEBOOK':<44}{'STATUS':<7}PROBLEMS")
    for chapter, name, status, problems in rows:
        print(f"{chapter:<18}{name:<44}{status:<7}{problems}")
    print(f"\n共 {len(rows)} 个，失败 {failed} 个")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
