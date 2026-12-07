"""RAG 工具库：切分、混合检索、重排、引用、检索指标。

设计要点
--------
* 向量层用 ``InMemoryVectorStore``（可替换 FAISS / Chroma / Qdrant，见第 2 章）；
* 关键词层用 BM25 + 中文 bigram 分词，零依赖；
* 融合用 RRF（Reciprocal Rank Fusion），不依赖分数尺度；
* 默认带 ACL 过滤与版本去重，体现"企业知识库"而非 demo。
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Iterable, Sequence

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.vectorstores import InMemoryVectorStore
from langchain_text_splitters import RecursiveCharacterTextSplitter
from rank_bm25 import BM25Okapi

from agent_learning.data import load_documents
from agent_learning.offline import bigrams

CHINESE_SEPARATORS = ["\n\n", "\n", "。", "；", "，", " ", ""]
_SENT_SPLIT = re.compile(r"(?<=[。！？!?])\s*")


# ---------------------------------------------------------------------------
# 切分
# ---------------------------------------------------------------------------


def split_documents(
    docs: Sequence[Document],
    chunk_size: int = 500,
    chunk_overlap: int = 80,
    strategy: str = "recursive",
) -> list[Document]:
    """三种切分策略：recursive / by_heading / fixed。"""
    if strategy == "fixed":
        chunks: list[Document] = []
        for doc in docs:
            text = doc.page_content
            for i in range(0, len(text), chunk_size):
                meta = dict(doc.metadata)
                meta.update({"chunk_index": i // chunk_size})
                chunks.append(Document(page_content=text[i : i + chunk_size], metadata=meta))
        return chunks

    if strategy == "by_heading":
        chunks = []
        for doc in docs:
            blocks = re.split(r"\n(?=#{1,3} )", doc.page_content)
            for i, block in enumerate(blocks):
                if not block.strip():
                    continue
                meta = dict(doc.metadata)
                meta.update({"chunk_index": i, "heading": block.splitlines()[0][:40]})
                chunks.append(Document(page_content=block.strip(), metadata=meta))
        return chunks

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=CHINESE_SEPARATORS,
        keep_separator="end",
    )
    raw = splitter.split_documents(list(docs))
    for i, chunk in enumerate(raw):
        chunk.metadata["chunk_index"] = i
    return raw


# ---------------------------------------------------------------------------
# 混合检索
# ---------------------------------------------------------------------------


@dataclass
class HybridIndex:
    """向量 + BM25 混合索引，带 ACL / 版本过滤。"""

    docs: list[Document]
    embeddings: Embeddings
    chunk_size: int = 500
    chunk_overlap: int = 80
    strategy: str = "recursive"
    chunks: list[Document] = field(init=False)
    vector_store: InMemoryVectorStore = field(init=False)
    bm25: BM25Okapi = field(init=False)

    def __post_init__(self) -> None:
        self.chunks = split_documents(self.docs, self.chunk_size, self.chunk_overlap, self.strategy)
        self.vector_store = InMemoryVectorStore(self.embeddings)
        self.vector_store.add_documents(self.chunks)
        self.bm25 = BM25Okapi([bigrams(c.page_content) for c in self.chunks])

    # -- 基础检索 ---------------------------------------------------------
    def _allowed(self, doc: Document, acl: Sequence[str] | None) -> bool:
        if not acl:
            return True
        doc_acl = doc.metadata.get("acl") or []
        return bool(set(acl) & set(doc_acl)) or "public" in doc_acl

    def vector_search(self, query: str, k: int = 8, acl: Sequence[str] | None = None):
        hits = self.vector_store.similarity_search_with_score(query, k=min(k * 3, len(self.chunks)))
        return [(doc, score) for doc, score in hits if self._allowed(doc, acl)][:k]

    def bm25_search(self, query: str, k: int = 8, acl: Sequence[str] | None = None):
        scores = self.bm25.get_scores(bigrams(query))
        order = sorted(range(len(self.chunks)), key=lambda i: scores[i], reverse=True)
        out = []
        for idx in order:
            doc = self.chunks[idx]
            if self._allowed(doc, acl):
                out.append((doc, float(scores[idx])))
            if len(out) >= k:
                break
        return out

    def search(
        self,
        query: str,
        k: int = 4,
        *,
        acl: Sequence[str] | None = None,
        mode: str = "hybrid",
        rerank: bool = True,
        rrf_k: int = 60,
        dedupe: bool = True,
        per_doc: int = 1,
    ) -> list[Document]:
        """mode: vector / bm25 / hybrid。hybrid 用 RRF 融合。"""
        if mode == "vector":
            ranked = [doc for doc, _ in self.vector_search(query, k=max(k * 2, 8), acl=acl)]
        elif mode == "bm25":
            ranked = [doc for doc, _ in self.bm25_search(query, k=max(k * 2, 8), acl=acl)]
        else:
            vec = self.vector_search(query, k=max(k * 2, 8), acl=acl)
            lex = self.bm25_search(query, k=max(k * 2, 8), acl=acl)
            scores: dict[str, float] = {}
            store: dict[str, Document] = {}
            for rank, (doc, _) in enumerate(vec):
                key = _doc_key(doc)
                scores[key] = scores.get(key, 0.0) + 1.0 / (rrf_k + rank + 1)
                store[key] = doc
            for rank, (doc, _) in enumerate(lex):
                key = _doc_key(doc)
                scores[key] = scores.get(key, 0.0) + 1.0 / (rrf_k + rank + 1)
                store[key] = doc
            ranked = [store[key] for key in sorted(scores, key=scores.get, reverse=True)]

        if rerank:
            ranked = rerank_documents(query, ranked)
        if dedupe:
            ranked = _dedupe_by_doc(ranked, per_doc=per_doc)
        return ranked[:k]


def _dedupe_by_doc(docs: Sequence[Document], per_doc: int = 1) -> list[Document]:
    """同一文档只保留最相关的 N 个片段，避免引用列表里全是同一份 SOP。"""
    seen: dict[str, int] = {}
    out: list[Document] = []
    for doc in docs:
        doc_id = str(doc.metadata.get("doc_id"))
        if seen.get(doc_id, 0) >= per_doc:
            continue
        seen[doc_id] = seen.get(doc_id, 0) + 1
        out.append(doc)
    return out


def _doc_key(doc: Document) -> str:
    return f"{doc.metadata.get('doc_id')}#{doc.metadata.get('chunk_index', 0)}"


# ---------------------------------------------------------------------------
# 重排
# ---------------------------------------------------------------------------


def rerank_documents(
    query: str, docs: Sequence[Document], top_n: int | None = None
) -> list[Document]:
    """轻量重排：查询词覆盖度 + 标题命中 + 长度惩罚。

    生产环境可换成 bge-reranker / Cohere Rerank，接口一致。
    """
    q = set(bigrams(query))
    scored: list[tuple[float, Document]] = []
    for doc in docs:
        text = doc.page_content
        feats = set(bigrams(text))
        coverage = len(q & feats) / max(len(q), 1)
        title_hit = 0.15 if any(tok in doc.metadata.get("title", "") for tok in q) else 0.0
        exact = 0.2 if query in text else 0.0
        length_penalty = -0.05 if len(text) > 1200 else 0.0
        scored.append((coverage + title_hit + exact + length_penalty, doc))
    scored.sort(key=lambda item: item[0], reverse=True)
    result = [doc for _, doc in scored]
    return result[:top_n] if top_n else result


# ---------------------------------------------------------------------------
# Query 改写
# ---------------------------------------------------------------------------


SYNONYMS = {
    "退款": ["退货", "退钱", "赔付"],
    "订单": ["单据", "order"],
    "库存": ["存量", "可用量"],
    "滞留": ["卡住", "停滞", "delay"],
    "告警": ["报警", "alert"],
    "审批": ["签批", "批准"],
}


def expand_query(query: str, max_variants: int = 3) -> list[str]:
    """离线可用的规则式 Query 改写（在线可换成 LLM 生成）。"""
    variants = [query]
    for word, syns in SYNONYMS.items():
        if word in query:
            for syn in syns:
                candidate = query.replace(word, syn)
                if candidate not in variants:
                    variants.append(candidate)
                if len(variants) >= max_variants:
                    return variants
    if len(variants) < max_variants:
        variants.append(query + " 处理规范 步骤")
    return variants[:max_variants]


def multi_query_search(index: HybridIndex, query: str, k: int = 4, **kwargs: Any) -> list[Document]:
    seen: dict[str, Document] = {}
    for variant in expand_query(query):
        for doc in index.search(variant, k=k, **kwargs):
            seen.setdefault(_doc_key(doc), doc)
    return list(seen.values())[:k]


# ---------------------------------------------------------------------------
# 引用与抽取式回答
# ---------------------------------------------------------------------------


def format_context(docs: Sequence[Document], max_chars: int = 3000) -> str:
    parts = []
    used = 0
    for i, doc in enumerate(docs, start=1):
        title = doc.metadata.get("title", "")
        doc_id = doc.metadata.get("doc_id", "")
        snippet = doc.page_content.strip()
        block = f"[{i}] 《{title}》({doc_id})\n{snippet}"
        if used + len(block) > max_chars:
            break
        parts.append(block)
        used += len(block)
    return "\n\n".join(parts)


def citations(docs: Sequence[Document]) -> list[dict[str, Any]]:
    return [
        {
            "index": i,
            "doc_id": doc.metadata.get("doc_id"),
            "title": doc.metadata.get("title"),
            "version": doc.metadata.get("version"),
            "source": doc.metadata.get("source"),
        }
        for i, doc in enumerate(docs, start=1)
    ]


def extractive_answer(question: str, docs: Sequence[Document], max_sentences: int = 4) -> str:
    """离线兜底：从检索结果里抽最相关句子，保证"不用 LLM 也有答案"。"""
    q = set(bigrams(question))
    candidates: list[tuple[float, str]] = []
    for doc in docs:
        for raw_line in doc.page_content.splitlines():
            line = raw_line.strip()
            if not line or line.startswith(("#", "|", "```", "---", "> ")):
                continue
            for sentence in _SENT_SPLIT.split(line):
                sentence = sentence.strip()
                if len(sentence) < 8 or sentence.startswith(("|", "-")):
                    continue
                score = len(q & set(bigrams(sentence))) / max(len(q), 1)
                candidates.append((score, sentence))
    candidates.sort(key=lambda item: item[0], reverse=True)
    picked: list[str] = []
    for score, sentence in candidates:
        if score <= 0:
            break
        if sentence not in picked:
            picked.append(sentence)
        if len(picked) >= max_sentences:
            break
    if not picked:
        return "（离线模式：检索到相关文档，但未抽取出可用句子）"
    return "；".join(picked) + "。"


# ---------------------------------------------------------------------------
# 检索指标
# ---------------------------------------------------------------------------


def recall_at_k(retrieved: Sequence[str], gold: Iterable[str], k: int) -> float:
    gold_set = set(gold)
    if not gold_set:
        return 0.0
    return len(set(retrieved[:k]) & gold_set) / len(gold_set)


def precision_at_k(retrieved: Sequence[str], gold: Iterable[str], k: int) -> float:
    gold_set = set(gold)
    if k == 0:
        return 0.0
    return len([d for d in retrieved[:k] if d in gold_set]) / k


def mrr(retrieved: Sequence[str], gold: Iterable[str]) -> float:
    gold_set = set(gold)
    for i, doc_id in enumerate(retrieved, start=1):
        if doc_id in gold_set:
            return 1.0 / i
    return 0.0


def ndcg_at_k(retrieved: Sequence[str], gold: Iterable[str], k: int) -> float:
    gold_set = set(gold)
    dcg = sum(
        1.0 / math.log2(i + 1) for i, doc_id in enumerate(retrieved[:k], start=1) if doc_id in gold_set
    )
    ideal = sum(1.0 / math.log2(i + 1) for i in range(1, min(len(gold_set), k) + 1))
    return dcg / ideal if ideal else 0.0


def lexical_overlap(a: str, b: str) -> float:
    fa, fb = set(bigrams(a)), set(bigrams(b))
    if not fa or not fb:
        return 0.0
    return len(fa & fb) / len(fa | fb)


def faithfulness(answer: str, contexts: Sequence[str], threshold: float = 0.12) -> dict[str, Any]:
    """句级支撑度：每句话是否能在上下文中找到依据。"""
    sentences = [s.strip() for s in _SENT_SPLIT.split(answer) if len(s.strip()) > 4]
    unsupported = []
    for sentence in sentences:
        best = max((lexical_overlap(sentence, ctx) for ctx in contexts), default=0.0)
        if best < threshold:
            unsupported.append(sentence)
    score = 1.0 - len(unsupported) / max(len(sentences), 1)
    return {"score": round(score, 3), "unsupported": unsupported, "sentences": len(sentences)}


# ---------------------------------------------------------------------------
# 便捷入口
# ---------------------------------------------------------------------------

_INDEX_CACHE: dict[tuple[str, int], HybridIndex] = {}


def default_index(scope: str = "all", chunk_size: int = 500) -> HybridIndex:
    """构建（并缓存）全量知识库索引。"""
    from agent_learning.models import get_embeddings

    key = (scope, chunk_size)
    if key not in _INDEX_CACHE:
        _INDEX_CACHE[key] = HybridIndex(
            docs=load_documents(scope), embeddings=get_embeddings(), chunk_size=chunk_size
        )
    return _INDEX_CACHE[key]


def doc_id_counts(docs: Sequence[Document]) -> Counter:
    return Counter(doc.metadata.get("doc_id") for doc in docs)


__all__ = [
    "HybridIndex",
    "split_documents",
    "rerank_documents",
    "expand_query",
    "multi_query_search",
    "format_context",
    "citations",
    "extractive_answer",
    "recall_at_k",
    "precision_at_k",
    "mrr",
    "ndcg_at_k",
    "faithfulness",
    "lexical_overlap",
    "default_index",
    "doc_id_counts",
]
