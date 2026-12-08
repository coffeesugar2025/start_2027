"""Transparent, corpus-based Advanced vocabulary and expression ranking.

This is a candidate-mining heuristic, not a CEFR/IELTS certification model.
It deliberately combines lexical sophistication, corpus dispersion, phrase
structure, and noise suppression instead of ranking raw frequency alone.
"""
from __future__ import annotations

import re
from collections import Counter

STOP = set("a an the and or but if to of in on at for with from by as is am are was were be been being i me my we us our you your he him his she her it they them this that these those what which who how when where why not do does did have has had will would can could should may might must just very also so than then there here it’s its don’t doesn’t didn’t isn’t aren’t wasn’t weren’t i’m you’re we’re they’re he’s she’s she’ll we’ll gonna going got get go went say says said make made take took put one two three first second new old much many more most some any all".split())
FUNCTIONAL = STOP | {"s", "t", "ll", "ve", "re", "d", "into", "onto", "upon", "within", "without", "across", "around", "through", "during", "before", "after", "between", "among", "under", "over", "per", "via"}
BOILERPLATE = (
    "according to documents reviewed", "documents reviewed by cnbc",
    "reviewed by cnbc make", "by cnbc make it", "online course how to",
    "expert instructors share practical", "instructors share practical strategies",
)
ADVANCED_SIGNALS = set("allocate allocation alleviate ambiguity ambiguous apparatus ascertain autonomous autonomy bureaucracy bureaucratic catalyst coherent compliance constraint controversial correlation cumulative deficit derive detrimental disparity discretion discretionary diversification empirical entrepreneurship equity facilitate fiscal framework incentive inclination infrastructure innovation institutional integrity intervention intrinsic leverage marginal methodology mitigate paradigm philanthropy philanthropic preliminary probability psychological regulatory resilience shareholder simultaneous sustainability trajectory uncertainty underlying unprecedented viable volatility".split())
DOMAIN_TERMS = set("amortization annuity asset liability liquidity solvency valuation equity revenue expenditure depreciation dividend fiduciary monetization procurement stakeholder scalability algorithmic cybersecurity semiconductor biotechnology superintelligence philanthropy endowment nonprofit".split())


def _words(phrase: str) -> list[str]:
    return re.findall(r"[a-z]+(?:'[a-z]+)?", (phrase or "").lower())


def _clamp(x: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, x))


def _dispersion(doc_count: int, total_docs: int) -> float:
    if total_docs <= 0:
        return 0.0
    # Reward recurrence across sources without letting ubiquitous function words dominate.
    return _clamp(25 * (min(doc_count, 20) / 20))


def score_word(lemma: str, frequency: int, document_count: int, total_docs: int) -> tuple[float, str]:
    w = (lemma or "").lower().strip()
    if len(w) < 5 or w in FUNCTIONAL or not re.fullmatch(r"[a-z]+(?:'[a-z]+)?", w):
        return 0.0, "excluded: basic/function/noise token"
    if frequency < 2 or document_count < 2:
        return 0.0, "excluded: insufficient corpus recurrence"
    score = 0.0
    reasons = []
    if len(w) >= 11:
        score += 22; reasons.append("long lexical form")
    elif len(w) >= 8:
        score += 13; reasons.append("mid-long lexical form")
    elif len(w) >= 6:
        score += 6
    if w in ADVANCED_SIGNALS:
        score += 35; reasons.append("advanced academic/abstract vocabulary signal")
    if w in DOMAIN_TERMS:
        score += 30; reasons.append("specialist/domain vocabulary signal")
    # Corpus rarity is useful only as a weak signal; singleton noise is excluded above.
    if frequency <= 5:
        score += 14; reasons.append("relatively low frequency")
    elif frequency <= 15:
        score += 9; reasons.append("moderate frequency")
    elif frequency <= 40:
        score += 4
    score += _dispersion(document_count, total_docs)
    if document_count >= 5:
        reasons.append("recurs across documents")
    score = _clamp(score)
    return round(score, 1), "; ".join(reasons) or "candidate: lexical form and corpus distribution"


def score_phrase(phrase: str, frequency: int, document_count: int, total_docs: int) -> tuple[float, str]:
    p = (phrase or "").lower().strip()
    ws = _words(p)
    if len(ws) < 2 or frequency < 2 or document_count < 2:
        return 0.0, "excluded: insufficient phrase recurrence"
    if ws[0] in FUNCTIONAL or ws[-1] in FUNCTIONAL:
        return 0.0, "excluded: phrase is cut at a grammatical boundary"
    if any(noise in p for noise in BOILERPLATE):
        return 0.0, "excluded: likely website/source boilerplate"
    content = [w for w in ws if w not in FUNCTIONAL]
    if len(content) < 2:
        return 0.0, "excluded: mostly grammatical fragment"
    score = 0.0
    reasons = []
    if len(content) >= 3:
        score += 20; reasons.append("multi-content-word expression")
    else:
        score += 10
    avg_len = sum(map(len, content)) / len(content)
    if avg_len >= 9:
        score += 20; reasons.append("lexically sophisticated components")
    elif avg_len >= 7:
        score += 12; reasons.append("substantive lexical components")
    elif avg_len >= 5.5:
        score += 5
    signal_hits = [w for w in content if w in ADVANCED_SIGNALS or w in DOMAIN_TERMS]
    # Four-token windows are especially prone to being sentence fragments. Keep
    # them only when at least two strong lexical signals anchor the expression.
    if len(ws) >= 4 and len(signal_hits) < 2:
        return 0.0, "excluded: four-token fragment without two strong lexical anchors"
    if signal_hits:
        score += min(30, 15 * len(signal_hits)); reasons.append("advanced/domain vocabulary: " + ", ".join(signal_hits))
    if frequency <= 5:
        score += 12; reasons.append("not merely a generic high-frequency sequence")
    elif frequency <= 20:
        score += 8
    score += _dispersion(document_count, total_docs)
    if document_count >= 4:
        reasons.append("repeated across documents")
    score = _clamp(score)
    return round(score, 1), "; ".join(reasons) or "candidate expression; verify context"


def band(score: float) -> str:
    if score >= 65: return "high-priority candidate"
    if score >= 45: return "review candidate"
    if score > 0: return "lower-priority candidate"
    return "excluded"
