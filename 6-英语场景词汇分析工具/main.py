#!/usr/bin/env python3
"""场景词汇分析工具入口。

用法：python main.py analyze <文件或目录> -o <输出目录> [可选参数]
"""
from scenelex.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
