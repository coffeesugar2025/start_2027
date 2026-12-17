"""场景定义加载与段落归类。"""
from __future__ import annotations

import json
import math
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .textclean import Segment
from .tokenize import normalize


@dataclass
class Scene:
    name: str
    keywords: list[str] = field(default_factory=list)
    phrases: list[str] = field(default_factory=list)
    description: str = ""
    weight: float = 1.0


def load_scenes(path: str | Path) -> tuple[list[Scene], dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    scenes = []
    for item in data.get("scenes", []):
        scenes.append(
            Scene(
                name=str(item["name"]),
                keywords=sorted({normalize(k) for k in item.get("keywords", []) if str(k).strip()}),
                phrases=sorted({str(p).strip().lower() for p in item.get("phrases", []) if str(p).strip()}),
                description=str(item.get("description", "")),
                weight=float(item.get("weight", 1.0)),
            )
        )
    return scenes, data.get("settings", {})


class SceneClassifier:
    """按关键词给单个片段打分，选最高分场景。"""

    def __init__(
        self,
        scenes: list[Scene],
        *,
        min_score: float = 0.35,
        mode: str = "keywords",
        fallback: str = "其他场景",
    ):
        self.scenes = scenes
        self.min_score = min_score
        self.mode = mode
        self.fallback = fallback
        self._kw: dict[str, set[str]] = {s.name: set(s.keywords) for s in scenes}
        self._ph: dict[str, set[str]] = {s.name: set(s.phrases) for s in scenes}

    def _fallback_name(self, seg: Segment) -> str:
        if self.mode == "hybrid":
            return seg.article or seg.source
        return self.fallback

    def score_all(self, tokens: list[str], phrases: list[str]) -> list[tuple[str, float]]:
        tc, pc = Counter(tokens), Counter(phrases)
        denom = math.sqrt(len(tokens) + 1) or 1.0
        ranked = []
        for scene in self.scenes:
            hits = sum(min(tc[k], 3) for k in self._kw[scene.name])
            hits += 2 * sum(min(pc[p], 2) for p in self._ph[scene.name])
            ranked.append((scene.name, hits * scene.weight / denom))
        ranked.sort(key=lambda x: x[1], reverse=True)
        return ranked

    def rank_by_density(self, term_counter: Counter, phrase_counter: Counter) -> list[tuple[str, float]]:
        """整篇文章级场景排序：按关键词表大小归一化，避免泛化大场景通吃。"""
        ranked = []
        for scene in self.scenes:
            hits = sum(min(term_counter.get(k, 0), 3) for k in self._kw[scene.name])
            hits += 2 * sum(min(phrase_counter.get(p, 0), 2) for p in self._ph[scene.name])
            size = len(self._kw[scene.name]) + len(self._ph[scene.name]) + 1
            ranked.append((scene.name, hits * scene.weight / math.sqrt(size)))
        ranked.sort(key=lambda x: x[1], reverse=True)
        return ranked

    def classify(self, tokens: list[str], phrases: list[str], seg: Segment) -> tuple[str, float, list[tuple[str, float]]]:
        if self.mode == "file":
            return (seg.article or seg.source), 0.0, []
        ranked = self.score_all(tokens, phrases)
        if ranked and ranked[0][1] >= self.min_score:
            return ranked[0][0], ranked[0][1], ranked[:3]
        return self._fallback_name(seg), ranked[0][1] if ranked else 0.0, ranked[:3]
