def evaluate_response(answer: str, citations: list[dict]) -> dict:
    """Transparent heuristic baseline; replace with curated golden-set and human evaluation."""
    return {"has_answer":bool(answer.strip()),"has_citations":bool(citations),
            "contains_human_review_guardrail":any(k in answer for k in ["人工","授权","HR"]),
            "length":len(answer)}
