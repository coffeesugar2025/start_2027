"""命令行入口。"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .analyze import analyze
from .loaders import load_path
from .report import write_reports
from .scenes import SceneClassifier, load_scenes
from .tokenize import Tokenizer

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = PROJECT_ROOT / "配置"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="scenelex",
        description="从 Word / SRT / 文本中提取高频词汇，并按场景分组",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例：\n"
            "  python main.py analyze docs -o output\n"
            "  python main.py analyze 访谈.srt -o output --srt-window 90 --scene-mode file\n"
            "  python main.py analyze docs -o output --scenes 我的场景.json --lang zh\n"
        ),
    )
    sub = parser.add_subparsers(dest="command")
    cmd = sub.add_parser("analyze", help="分析文档并生成报告")
    cmd.add_argument("input", help="输入文件或目录（.docx / .srt / .txt / .md）")
    cmd.add_argument("-o", "--output", default="output", help="输出目录，默认 output")
    cmd.add_argument("--top", type=int, default=30, help="每个场景输出的词/短语数，默认 30")
    cmd.add_argument("--global-top", type=int, default=100, help="全局高频词数量，默认 100")

    cmd.add_argument("--scene-mode", choices=["keywords", "file", "hybrid"], default="keywords",
                     help="场景归类方式，默认 keywords")
    cmd.add_argument("--min-score", type=float, default=None, help="覆盖场景词典里的 min_score")
    cmd.add_argument("--scenes", default=None, help="自定义场景词典 JSON")
    cmd.add_argument("--srt-window", type=float, default=0,
                     help="SRT 按多少秒切一个场景，0 表示不切，默认 0")

    cmd.add_argument("--lang", choices=["auto", "en", "zh"], default="auto", help="分词语言，默认自动")
    cmd.add_argument("--stopwords", default=None, help="追加停用词文件（每行一个，中英文通用）")
    cmd.add_argument("--noise-rules", default=None, help="自定义噪音过滤规则文件")
    cmd.add_argument("--no-lemma", action="store_true", help="关闭英文词形还原")
    cmd.add_argument("--no-article-split", action="store_true", help="不按 <1>, 编号拆分文章")

    phrase_group = cmd.add_mutually_exclusive_group()
    phrase_group.add_argument("--phrases", dest="phrases", action="store_true",
                              help="抽取 2-gram 短语（默认开启）")
    phrase_group.add_argument("--no-phrases", dest="phrases", action="store_false",
                              help="不抽取短语")
    cmd.set_defaults(phrases=True)
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command != "analyze":
        parser.print_help()
        return 0

    scenes_path = Path(args.scenes) if args.scenes else DEFAULT_CONFIG / "场景词典.json"
    noise_path = Path(args.noise_rules) if args.noise_rules else DEFAULT_CONFIG / "噪音过滤规则.txt"
    en_stop = DEFAULT_CONFIG / "停用词_英文.txt"
    zh_stop = DEFAULT_CONFIG / "停用词_中文.txt"
    extra_stop = Path(args.stopwords) if args.stopwords else None

    if not scenes_path.exists():
        print(f"[错误] 找不到场景词典：{scenes_path}", file=sys.stderr)
        return 2

    try:
        scenes, settings = load_scenes(scenes_path)
        classifier = SceneClassifier(
            scenes,
            min_score=args.min_score if args.min_score is not None else float(settings.get("min_score", 0.35)),
            mode=args.scene_mode,
            fallback=str(settings.get("fallback", "其他场景")),
        )
        tokenizer = Tokenizer(
            lang=args.lang,
            extra_stopwords_en=[p for p in (en_stop, extra_stop) if p],
            extra_stopwords_zh=[p for p in (zh_stop, extra_stop) if p],
            use_lemma=not args.no_lemma,
        )
        documents = load_path(
            args.input,
            noise_rules=noise_path,
            srt_window=args.srt_window,
            use_article_split=not args.no_article_split,
        )
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        print(f"[错误] {exc}", file=sys.stderr)
        return 2

    if not any(doc.segments for doc in documents):
        print("[错误] 没有解析到可用文本，请检查输入文件或噪音过滤规则。", file=sys.stderr)
        return 2

    result = analyze(
        documents,
        classifier,
        tokenizer,
        top=max(1, args.top),
        global_top=max(1, args.global_top),
        use_phrases=args.phrases,
    )
    written = write_reports(result, args.output)

    meta = result["meta"]
    print(
        f"共解析 {meta['document_count']} 个文件 / {meta['segment_count']} 个片段 / "
        f"{meta['token_count']} 个词次，归入 {meta['scene_count']} 个场景"
    )
    for scene in result["scenes"][:12]:
        preview = "、".join(
            f"{r['word']}:{r['count']}" for r in scene["top_terms"][:6]
        )
        print(f"  [{scene['name']}] {scene['segment_count']} 段 | {preview}")
    if len(result["scenes"]) > 12:
        print(f"  ... 另有 {len(result['scenes']) - 12} 个场景，详见报告")
    print(f"\n输出目录：{Path(args.output).resolve()}")
    for p in written:
        print(f"  - {p.name}")
    return 0
