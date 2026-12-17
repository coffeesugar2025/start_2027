"""词频统计、场景聚合与场景区分度计算。"""
from __future__ import annotations

import math
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from .scenes import SceneClassifier
from .textclean import Document, Segment
from .tokenize import Tokenizer


@dataclass
class SceneBucket:
    name: str
    segment_count: int = 0
    token_count: int = 0
    terms: Counter = field(default_factory=Counter)
    phrases: Counter = field(default_factory=Counter)
    articles: set = field(default_factory=set)
    sources: set = field(default_factory=set)
    samples: list = field(default_factory=list)


def _rank(counter: Counter, limit: int, *, min_count: int = 1) -> list[dict]:
    rows = []
    for rank, (word, count) in enumerate(counter.most_common(), start=1):
        if count < min_count:
            continue
        rows.append({"rank": rank, "word": word, "count": count})
        if len(rows) >= limit:
            break
    return rows


def _scene_rows(
    bucket: SceneBucket,
    global_terms: Counter,
    scene_token_count: int,
    total_token_count: int,
    top: int,
    *,
    is_phrase: bool = False,
) -> list[dict]:
    scene_units = sum(bucket.phrases.values()) if is_phrase else scene_token_count
    total_units = sum(global_terms.values()) if is_phrase else total_token_count
    ratio = (scene_units / total_units) if total_units else 1.0
    counter = bucket.phrases if is_phrase else bucket.terms
    rows = []
    for word, count in counter.items():
        global_count = global_terms.get(word, count)
        expected = global_count * ratio + 1.0
        lift = (count + 1.0) / expected
        # 小样本里单词可能只出现一次，不做硬过滤，仅轻度降权，保证每个场景都有输出
        score = count * math.sqrt(max(lift, 0.01))
        if count < 2 and lift < 1.2:
            score *= 0.7
        rows.append(
            {
                "word": word,
                "count": count,
                "global_count": global_count,
                "lift": round(lift, 3),
                "scene_score": round(score, 3),
            }
        )
    rows.sort(key=lambda r: (-r["scene_score"], -r["count"], r["word"]))
    for i, row in enumerate(rows[:top], start=1):
        row["rank"] = i
    return rows[:top]


def analyze(
    documents: list[Document],
    classifier: SceneClassifier,
    tokenizer: Tokenizer,
    *,
    top: int = 30,
    global_top: int = 100,
    use_phrases: bool = True,
) -> dict:
    segments: list[Segment] = [s for doc in documents for s in doc.segments]
    global_terms: Counter = Counter()
    global_phrases: Counter = Counter()
    segment_df: Counter = Counter()
    buckets: dict[str, SceneBucket] = defaultdict(lambda: SceneBucket(name=""))
    assignments: list[dict] = []
    total_tokens = 0

    # 先分词一遍，复用结果计算「文章级主题」
    prepared: list[tuple[Segment, list[str], list[str]]] = []
    for seg in segments:
        tokens = tokenizer.cut(seg.text)
        prepared.append((seg, tokens, tokenizer.phrases(tokens) if use_phrases else []))

    article_prior: dict[tuple[str, str], str] = {}
    if classifier.mode == "keywords":
        agg: dict[tuple[str, str], list[Counter]] = defaultdict(lambda: [Counter(), Counter()])
        for seg, tokens, phrases in prepared:
            pair = agg[(seg.source, seg.article)]
            pair[0].update(tokens)
            pair[1].update(phrases)
        for key, (term_counter, phrase_counter) in agg.items():
            ranked_all = classifier.rank_by_density(term_counter, phrase_counter)
            best = ranked_all[0][1] if ranked_all else 0.0
            second = ranked_all[1][1] if len(ranked_all) > 1 else 0.0
            # 主题需明显领先第二名才沿用，避免把模糊文章硬塞进某个场景
            if best > 0 and best >= second * 1.25:
                article_prior[key] = ranked_all[0][0]

    for seg, tokens, phrases in prepared:
        scene_name, score, ranked = classifier.classify(tokens, phrases, seg)
        # 单段未命中关键词时，沿用整篇文章/同一字幕场景的主题，减少「其他场景」
        if scene_name == classifier.fallback and classifier.mode == "keywords":
            scene_name = article_prior.get((seg.source, seg.article), scene_name)
        global_terms.update(tokens)
        global_phrases.update(phrases)
        segment_df.update(set(tokens))
        total_tokens += len(tokens)

        bucket = buckets[scene_name]
        bucket.name = scene_name
        bucket.segment_count += 1
        bucket.token_count += len(tokens)
        bucket.terms.update(tokens)
        bucket.phrases.update(phrases)
        bucket.articles.add(seg.article)
        bucket.sources.add(seg.source)
        if len(bucket.samples) < 3 and len(seg.text) > 40:
            bucket.samples.append(
                {"source": seg.source, "article": seg.article, "text": seg.text[:180]}
            )
        assignments.append(
            {
                "source": seg.source,
                "article": seg.article,
                "index": seg.index,
                "scene": scene_name,
                "score": round(score, 3),
                "runner_up": [{"scene": n, "score": round(s, 3)} for n, s in ranked[1:3]],
                "text": seg.text[:200],
            }
        )

    scene_out = []
    for name, bucket in sorted(buckets.items(), key=lambda kv: (-kv[1].segment_count, kv[0])):
        scene_out.append(
            {
                "name": name,
                "segment_count": bucket.segment_count,
                "token_count": bucket.token_count,
                "articles": sorted(bucket.articles)[:20],
                "sources": sorted(bucket.sources),
                "top_terms": _scene_rows(bucket, global_terms, bucket.token_count, total_tokens, top),
                "top_phrases": _scene_rows(
                    bucket, global_phrases, bucket.token_count, total_tokens, top, is_phrase=True
                )
                if use_phrases
                else [],
                "samples": bucket.samples,
            }
        )

    global_rows = []
    for row in _rank(global_terms, global_top):
        row["segment_df"] = segment_df.get(row["word"], 0)
        global_rows.append(row)

    return {
        "meta": {
            "document_count": len(documents),
            "segment_count": len(segments),
            "token_count": total_tokens,
            "unique_terms": len(global_terms),
            "scene_count": len(scene_out),
            "scene_mode": classifier.mode,
            "min_score": classifier.min_score,
            "top_per_scene": top,
            "phrases_enabled": use_phrases,
            "lang": tokenizer.lang,
            "lemma_enabled": tokenizer.use_lemma,
            "sources": [d.name for d in documents],
        },
        "global_terms": global_rows,
        "global_phrases": _rank(global_phrases, global_top) if use_phrases else [],
        "scenes": scene_out,
        "assignments": assignments,
    }
