"""Tenant-scoped RAG and incident-memory services.

The default retriever is a portable lexical scorer. Set KNOWLEDGE_EMBEDDING_MODE=openai
for dense embeddings; vectors are stored as JSON for portability in this learning baseline.
For large corpora, move vectors to pgvector/Qdrant and keep the same tenant-filtered interface.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from uuid import uuid4
from typing import Any

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.domain.models import KnowledgeChunk, IncidentMemory

TOKEN_RE = re.compile(r"[a-zA-Z0-9_]{2,}|[\u4e00-\u9fff]{1,}")


def _tokens(text: str) -> list[str]:
    return [token.lower() for token in TOKEN_RE.findall(text or "")]


def _chunks(text: str, size: int = 1200, overlap: int = 150) -> list[str]:
    normalized = text.strip()
    if not normalized:
        return []
    result = []
    start = 0
    while start < len(normalized):
        end = min(len(normalized), start + size)
        if end < len(normalized):
            boundary = normalized.rfind("\n", start + size // 2, end)
            if boundary > start:
                end = boundary
        piece = normalized[start:end].strip()
        if piece:
            result.append(piece)
        if end >= len(normalized):
            break
        start = max(start + 1, end - overlap)
    return result


def _embed(texts: list[str]) -> list[list[float]] | None:
    settings = get_settings()
    if settings.knowledge_embedding_mode != "openai":
        return None
    if not settings.openai_api_key:
        raise ValueError("OPENAI_API_KEY is required for OpenAI knowledge embeddings")
    try:
        from langchain_openai import OpenAIEmbeddings
        embedder = OpenAIEmbeddings(
            model=settings.openai_embedding_model,
            api_key=settings.openai_api_key,
        )
        return embedder.embed_documents(texts)
    except Exception as exc:
        raise RuntimeError("Knowledge embedding request failed") from exc


def _embed_query(text: str) -> list[float] | None:
    vectors = _embed([text])
    return vectors[0] if vectors else None


def _cosine(left: list[float], right: list[float]) -> float:
    if not left or len(left) != len(right):
        return 0.0
    dot = sum(a * b for a, b in zip(left, right))
    norm_left = math.sqrt(sum(a * a for a in left))
    norm_right = math.sqrt(sum(b * b for b in right))
    return dot / (norm_left * norm_right) if norm_left and norm_right else 0.0


def ingest_document(
    db: Session, *, tenant_id: str, service_name: str | None, title: str,
    content: str, source_uri: str | None = None,
) -> dict[str, Any]:
    pieces = _chunks(content)
    if not pieces:
        raise ValueError("Document content is empty")
    vectors = _embed(pieces)
    doc_id = str(uuid4())
    rows = []
    for index, piece in enumerate(pieces):
        row = KnowledgeChunk(
            id=str(uuid4()), tenant_id=tenant_id, service_name=service_name,
            document_id=doc_id, title=title, chunk_index=index, content=piece,
            source_uri=source_uri, embedding=vectors[index] if vectors else None,
        )
        db.add(row)
        rows.append(row)
    db.flush()
    return {"document_id": doc_id, "title": title, "chunks_created": len(rows)}


def search_knowledge(
    db: Session, *, tenant_id: str, service_name: str, query: str, limit: int = 5,
) -> list[dict[str, Any]]:
    rows = db.query(KnowledgeChunk).filter(
        or_(KnowledgeChunk.tenant_id == tenant_id, KnowledgeChunk.tenant_id == "__shared__"),
        or_(KnowledgeChunk.service_name == service_name, KnowledgeChunk.service_name.is_(None)),
    ).all()
    query_tokens = Counter(_tokens(query))
    query_vector = _embed_query(query) if get_settings().knowledge_embedding_mode == "openai" else None
    scored = []
    for row in rows:
        doc_tokens = Counter(_tokens(row.title + " " + row.content))
        overlap = sum(min(count, doc_tokens[token]) for token, count in query_tokens.items())
        lexical = overlap / max(1, sum(query_tokens.values()))
        dense = _cosine(query_vector, row.embedding) if query_vector and row.embedding else 0.0
        score = 0.45 * lexical + 0.55 * dense if query_vector else lexical
        if score > 0:
            scored.append((score, row))
    scored.sort(key=lambda item: (item[0], item[1].created_at), reverse=True)
    return [{
        "document_id": row.document_id, "title": row.title,
        "chunk_id": row.id, "chunk_index": row.chunk_index,
        "content": row.content, "source_uri": row.source_uri,
        "score": round(score, 4),
    } for score, row in scored[:limit]]


def retrieve_sop_context(
    db: Session, *, tenant_id: str, service_name: str, query: str,
) -> dict[str, Any]:
    hits = search_knowledge(db, tenant_id=tenant_id, service_name=service_name,
                            query=query, limit=4)
    if hits:
        first = hits[0]
        return {
            "tool": "tenant_scoped_rag", "document_id": first["document_id"],
            "title": first["title"], "recommendation": first["content"],
            "citations": [{k: hit[k] for k in ("document_id", "title", "chunk_id", "source_uri", "score")}
                          for hit in hits],
        }
    return {
        "tool": "built_in_fallback_sop", "document_id": "SOP-DB-017",
        "title": "Database connection pool saturation",
        "recommendation": "Validate pool saturation and upstream query latency before remediation.",
        "citations": [],
    }


def retrieve_memories(
    db: Session, *, tenant_id: str, service_name: str, query: str, limit: int = 3,
) -> list[dict[str, Any]]:
    rows = db.query(IncidentMemory).filter(
        IncidentMemory.tenant_id == tenant_id,
        IncidentMemory.service_name == service_name,
    ).order_by(IncidentMemory.created_at.desc()).limit(100).all()
    query_tokens = set(_tokens(query))
    ranked = []
    for row in rows:
        haystack = " ".join([row.summary, row.root_cause, row.recommended_action or ""])
        tokens = set(_tokens(haystack))
        score = len(query_tokens & tokens) / max(1, len(query_tokens))
        if score > 0:
            ranked.append((score, row))
    ranked.sort(key=lambda item: (item[0], item[1].created_at), reverse=True)
    return [{
        "memory_id": row.id, "source_run_id": row.run_id,
        "summary": row.summary, "root_cause": row.root_cause,
        "recommended_action": row.recommended_action,
        "confidence": row.confidence, "created_at": row.created_at.isoformat(),
        "similarity": round(score, 4),
    } for score, row in ranked[:limit]]


def store_incident_memory(db: Session, run) -> IncidentMemory:
    existing = db.query(IncidentMemory).filter_by(run_id=run.id).first()
    if existing:
        return existing
    findings = run.findings or {}
    row = IncidentMemory(
        id=str(uuid4()), tenant_id=run.tenant_id, run_id=run.id,
        service_name=run.service_name,
        summary=(run.description or "")[:1200],
        root_cause=(findings.get("root_cause_hypothesis") or "")[:1600],
        recommended_action=(findings.get("recommended_action") or "")[:1200],
        evidence=findings.get("evidence", [])[:30],
        confidence=float(findings.get("confidence", 0.0)),
    )
    db.add(row)
    return row
