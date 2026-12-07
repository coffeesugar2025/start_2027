"""Notebook 构建工具：``.cells`` 文本源 → ``.ipynb``。

为什么要有这一层？
------------------
50 个 Notebook 如果直接改 JSON，diff 不可读、review 没法做、多人协作必冲突。
所以源码用最朴素的文本格式（``@@ md`` / ``@@ code`` 分隔），
构建时生成标准 ipynb，既保留可维护性，也保证交付物是纯正的 Notebook。

用法::

    uv run python scripts/notebooks.py list
    uv run python scripts/notebooks.py build --chapter 01
    uv run python scripts/notebooks.py execute --chapter 01
    uv run python scripts/notebooks.py check
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

import nbformat
from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "notebooks_src"
OUT = ROOT / "notebooks"
KERNEL = "python3"


# ---------------------------------------------------------------------------
# 解析
# ---------------------------------------------------------------------------


def parse_cells(text: str) -> list[tuple[str, str]]:
    """解析 ``@@ md`` / ``@@ code`` 分隔的源码。"""
    cells: list[tuple[str, str]] = []
    kind: str | None = None
    buf: list[str] = []

    def flush() -> None:
        if kind is None:
            return
        body = "\n".join(buf).strip("\n")
        if body.strip():
            cells.append((kind, body))

    for line in text.splitlines():
        stripped = line.strip()
        if stripped in {"@@ md", "@@md", "@@ markdown"}:
            flush()
            kind, buf = "md", []
        elif stripped in {"@@ code", "@@code"}:
            flush()
            kind, buf = "code", []
        else:
            if kind is None:
                if stripped:
                    raise ValueError(f"第一个 cell 前出现了内容：{stripped[:40]}")
                continue
            buf.append(line)
    flush()
    return cells


def build_notebook(path: Path) -> nbformat.NotebookNode:
    cells = parse_cells(path.read_text(encoding="utf-8"))
    if not cells:
        raise ValueError(f"{path} 没有解析出任何 cell")
    nb = new_notebook()
    for kind, body in cells:
        nb.cells.append(new_markdown_cell(body) if kind == "md" else new_code_cell(body))
    nb.metadata.update(
        {
            "kernelspec": {"display_name": "Python 3.12", "language": "python", "name": KERNEL},
            "language_info": {
                "name": "python",
                "version": "3.12",
                "mimetype": "text/x-python",
                "file_extension": ".py",
                "pygments_lexer": "ipython3",
                "codemirror_mode": {"name": "ipython", "version": 3},
            },
            "jupytext": {"formats": "ipynb"},
        }
    )
    return nb


def sources(chapter: str | None = None) -> list[Path]:
    pattern = f"{chapter}*/*.cells" if chapter else "*/*.cells"
    return sorted(SRC.glob(pattern))


def target_for(src: Path) -> Path:
    return OUT / src.parent.name / f"{src.stem}.ipynb"


# ---------------------------------------------------------------------------
# 命令
# ---------------------------------------------------------------------------


def cmd_list(args: argparse.Namespace) -> None:
    for src in sources(args.chapter):
        print(f"{src.parent.name}/{src.stem}")
    print(f"\n共 {len(sources(args.chapter))} 个源文件")


def cmd_build(args: argparse.Namespace) -> None:
    total = 0
    for src in sources(args.chapter):
        nb = build_notebook(src)
        target = target_for(src)
        target.parent.mkdir(parents=True, exist_ok=True)
        nbformat.validate(nb)
        if args.clean:
            nb.cells = [new_markdown_cell(c.source) if c.cell_type == "markdown" else new_code_cell(c.source) for c in nb.cells]
        nbformat.write(nb, target)
        total += 1
        print(f"built {target.relative_to(ROOT)}")
    print(f"共构建 {total} 个 Notebook")


def cmd_execute(args: argparse.Namespace) -> None:
    files = []
    for src in sources(args.chapter):
        target = target_for(src)
        if args.only and args.only not in target.stem:
            continue
        files.append(target)
    if not files:
        print("没有找到要执行的 Notebook")
        return
    import os

    env = os.environ.copy()
    # 把 Jupyter / IPython / Matplotlib 的运行时目录收进项目内，
    # 避免在家目录（只读环境）写入失败，也方便清理。
    runtime_dirs = {
        "JUPYTER_CONFIG_DIR": ROOT / ".jupyter" / "config",
        "JUPYTER_DATA_DIR": ROOT / ".jupyter" / "data",
        "JUPYTER_RUNTIME_DIR": ROOT / ".jupyter" / "runtime",
        "IPYTHONDIR": ROOT / ".jupyter" / "ipython",
        "MPLCONFIGDIR": ROOT / ".cache" / "matplotlib",
        "PYTHONIOENCODING": "utf-8",
    }
    for key, path in runtime_dirs.items():
        Path(path).mkdir(parents=True, exist_ok=True)
        env[key] = str(path)
    # 某些受限文件系统（容器挂载盘 / 只读家目录）不允许 Jupyter 收紧连接文件 ACL，
    # 打开这个官方开关，避免执行阶段直接失败。
    env.setdefault("JUPYTER_ALLOW_INSECURE_WRITES", "1")

    failed = []
    for target in files:
        if not target.exists():
            cmd_build(argparse.Namespace(chapter=args.chapter, clean=False))
        print(f"\n▶ executing {target.relative_to(ROOT)}", flush=True)
        cmd = [
            sys.executable,
            "-m",
            "nbconvert",
            "--to",
            "notebook",
            "--execute",
            "--inplace",
            f"--ExecutePreprocessor.timeout={args.timeout}",
            f"--ExecutePreprocessor.kernel_name={KERNEL}",
            str(target),
        ]
        proc = subprocess.run(
            cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env
        )
        if proc.returncode != 0:
            failed.append(target.name)
            tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-12:]
            print("✗ FAILED\n" + "\n".join(tail))
        else:
            print("✓ ok")
    if failed:
        print(f"\n失败 {len(failed)} 个：{failed}")
        sys.exit(1)


def cmd_check(args: argparse.Namespace) -> None:
    """校验 ipynb 与 .cells 是否同步（CI 用，防止两边漂移）。"""
    drift = []
    for src in sources():
        target = target_for(src)
        if not target.exists():
            drift.append(f"缺少 {target}")
            continue
        fresh = build_notebook(src)
        on_disk = nbformat.read(target, as_version=4)
        if [c.source for c in fresh.cells] != [c.source for c in on_disk.cells]:
            drift.append(f"不同步 {target}")
    if drift:
        print("\n".join(drift))
        print("请运行 `uv run python scripts/notebooks.py build` 重新生成")
        sys.exit(1)
    print(f"✓ {len(sources())} 个 Notebook 与源文件一致")


def main() -> None:
    parser = argparse.ArgumentParser(description="Notebook 构建与执行")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_list = sub.add_parser("list")
    p_list.add_argument("--chapter")
    p_list.set_defaults(func=cmd_list)

    p_build = sub.add_parser("build")
    p_build.add_argument("--chapter")
    p_build.add_argument("--clean", action="store_true")
    p_build.set_defaults(func=cmd_build)

    p_exec = sub.add_parser("execute")
    p_exec.add_argument("--chapter")
    p_exec.add_argument("--only")
    p_exec.add_argument("--timeout", type=int, default=300)
    p_exec.set_defaults(func=cmd_execute)

    p_check = sub.add_parser("check")
    p_check.set_defaults(func=cmd_check)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
