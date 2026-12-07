SENSITIVE_ACTIONS={"hire","reject_candidate","set_performance_rating","change_salary","promote"}

def requires_human_review(action: str) -> bool:
    return action in SENSITIVE_ACTIONS

def redact_for_logs(text: str) -> str:
    """Conservative demo redaction for common email/phone patterns; not a DLP system."""
    import re
    text=re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}","[REDACTED_EMAIL]",text)
    text=re.sub(r"(?<!\d)(?:\+?\d[\d -]{7,}\d)(?!\d)","[REDACTED_PHONE]",text)
    return text
