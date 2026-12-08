"""Evidence-led Advanced vocabulary and phrase candidate scoring.

Scores are corpus-learning priorities, NOT official CEFR or IELTS levels.
No word-length points are awarded. Lexical evidence, semantic abstraction,
field specificity, corpus recurrence, and contextual usability are separated.
"""
from __future__ import annotations
import re
from math import log1p

FUNCTION_WORDS = set("a an the and or but if to of in on at for with from by as is am are was were be been being i me my we us our you your he him his she her it they them this that these those what which who how when where why not do does did have has had will would can could should may might must just very also so than then there here its dont doesnt didnt isnt arent wasnt werent im youre were theyre hes shes gonna going got get go went say says said make made take took put one two three first second new old much many more most some any all".split())

# Curated lexical signals are deliberately a seed list, not a closed vocabulary.
# Additions should be justified by corpus contexts and reference lists.
ADVANCED_CORE = set("psychological flexibility abate aberration abstract accelerate accommodate accumulate acknowledge acquisition alleviate allocate allocation ambiguity ambiguous amend analogy anticipate apparent arbitrary ascertain assert assess attribute autonomous autonomy avenue benchmark coherent coincide compelling comprehensive comprise conceptual concede consensus consecutive constrain constraint contemplate contradict controversial converge conventional convey credible cumulative deteriorate deviation diminish discrete discriminate disparity dispose distinct distort empirical endeavor enhance ensure entity equivalent eradicate establish evident exacerbate facilitate feasible fluctuate formulate fundamental generate hypothesis implication incentive incidence incline inclination incorporate inevitable infer inhibit inherent insight integral interpret intervene intrinsic invoke isolate justify legitimate magnitude marginal mechanism methodology mitigate modify nuanced objective offset paradigm persist plausible preliminary predominant profound proportion rational reinforce reluctant render rigorous scenario subsequent substantial subtle supplement suppress sustain tangible tendency tentative transform transition undermine unprecedented underlying validity viable volatility".split())
DOMAIN_TERMS = set("accountability amortization annuity asset assets audit liquidity solvency valuation equity revenue expenditure depreciation dividend fiduciary fiscal portfolio shareholder stakeholders stakeholder capital capitalization cashflow collateral commodity compliance corporation creditor debtors disbursement diversification earnings endowment equity financing franchise gross insolvency interest liabilities liability merger monetization mortgage nonprofit philanthropy philanthropic procurement profitability recession regulatory remuneration solvency subsidy taxation treasury underwriting venture capital venturecapital algorithmic algorithm algorithms artificial intelligence cybersecurity semiconductor superintelligence biotechnology infrastructure interoperability machinelearning machine learning analytics".split())
DOMAIN_TERMS.discard("venture"); DOMAIN_TERMS.discard("capital")
DOMAIN_GROUPS = {
 "finance_business": set("equity revenue asset shareholder valuation discretionary diversification fiscal profitability amortization annuity liquidity solvency depreciation dividend fiduciary collateral merger portfolio underwriting expenditure endowment procurement monetization".split()),
 "technology": set("algorithmic cybersecurity semiconductor superintelligence biotechnology infrastructure interoperability".split()),
 "society_organization": set("bureaucratic autonomy institutional regulatory philanthropy philanthropic nonprofit disparity".split()),
}
BOILERPLATE_PATTERNS = (r"according to documents reviewed", r"documents reviewed by cnbc", r"reviewed by cnbc", r"by cnbc make it", r"online course how to", r"expert instructors share practical", r"instructors share practical strategies")
GENERIC_WORDS = set("people person thing things time year years day days way ways good great bad big small important different several various many much really actually probably maybe basically usually generally quickly easily favorite bathroom restaurant restaurants comfortable immediately opportunity opportunities conversation conversations".split())
GENERIC_PHRASES = {"right now", "first time", "every day", "a lot of", "kind of", "sort of", "pretty much", "make sure", "feel like", "going to", "want to", "able to", "full time", "social media"}
STRONG_COLLOCATIONS = {"artificial intelligence", "psychological flexibility", "gross revenue", "discretionary spending", "financial independence", "shareholder value", "economic downturn", "career trajectory", "bureaucratic institutions", "multidisciplinary approach", "grounded superintelligence", "long term sustainability", "operating expenses", "profit margins", "cash flow", "market share", "shareholder distributions", "diversification strategy"}
ABSTRACT_SUFFIXES = ("tion", "sion", "ity", "ment", "ance", "ence", "ism", "ology", "ancy", "ency")

def _words(text: str) -> list[str]:
    return re.findall(r"[a-z]+(?:'[a-z]+)?", (text or "").lower())

def _clamp(x: float) -> float:
    return max(0.0, min(100.0, x))

def _dispersion(doc_count: int, total_docs: int) -> float:
    """Capped recurrence evidence (0-10); not a reward for ubiquity."""
    if total_docs <= 0 or doc_count <= 0:
        return 0.0
    ratio = min(1.0, doc_count / max(1, total_docs))
    return round(10 * min(1.0, log1p(doc_count) / log1p(min(total_docs, 20))), 2)

def _frequency_value(freq: int) -> float:
    # Moderate recurrence is useful; singleton noise is filtered separately.
    if freq < 2: return 0.0
    if freq <= 5: return 8.0
    if freq <= 15: return 6.0
    if freq <= 40: return 3.0
    if freq <= 100: return 1.0
    return 0.0

def _lexical_signal(word: str) -> tuple[float, list[str]]:
    points, reasons = 0.0, []
    if word in ADVANCED_CORE:
        points += 30; reasons.append("curated advanced-core lexical signal")
    if word in DOMAIN_TERMS:
        points += 24; reasons.append("specialist/domain vocabulary signal")
    if word.endswith(ABSTRACT_SUFFIXES) and len(word) >= 8:
        points += 4; reasons.append("abstract/morphological form (weak supporting signal)")
    return min(points, 50.0), reasons

def score_word(lemma: str, frequency: int, document_count: int, total_docs: int) -> tuple[float, str]:
    w = (lemma or "").lower().strip()
    if len(w) < 4 or w in FUNCTION_WORDS or w in GENERIC_WORDS or not re.fullmatch(r"[a-z]+(?:'[a-z]+)?", w):
        return 0.0, "excluded: function word, generic basic vocabulary, or noise"
    if frequency < 2 or document_count < 2:
        return 0.0, "excluded: insufficient corpus recurrence"
    lexical, reasons = _lexical_signal(w)
    score = lexical
    if lexical == 0:
        # No length bonus. Morphology alone can never create a high-priority item.
        score += 0
    freq_points = _frequency_value(frequency)
    score += freq_points
    if freq_points: reasons.append("corpus frequency supports review")
    dispersion = _dispersion(document_count, total_docs)
    score += dispersion
    if document_count >= 3: reasons.append("recurs across independent documents")
    # Multi-topic transfer is a bonus only when topic metadata actually exists;
    # current schema's vocabulary_categories may be sparse, so scoring here does
    # not fabricate topic breadth.
    score = _clamp(score)
    if not reasons: reasons.append("unclassified lexical candidate; context review required")
    return round(score, 1), "; ".join(reasons)

def score_phrase(phrase: str, frequency: int, document_count: int, total_docs: int) -> tuple[float, str]:
    p = (phrase or "").lower().strip(); ws = _words(p)
    if len(ws) < 2 or frequency < 2 or document_count < 2:
        return 0.0, "excluded: insufficient phrase recurrence"
    if p in GENERIC_PHRASES:
        return 0.0, "excluded: common/basic conversational sequence"
    if any(re.search(pattern, p) for pattern in BOILERPLATE_PATTERNS):
        return 0.0, "excluded: likely website/source boilerplate"
    content = [w for w in ws if w not in FUNCTION_WORDS]
    if len(content) < 2 or ws[0] in FUNCTION_WORDS or ws[-1] in FUNCTION_WORDS:
        return 0.0, "excluded: grammatical fragment or insufficient lexical content"
    signal_words = [w for w in content if w in ADVANCED_CORE or w in DOMAIN_TERMS]
    if not signal_words:
        return 0.0, "excluded: no advanced/domain lexical anchor; context review not prioritized"
    score = min(50.0, 25.0 * len(set(signal_words)))
    reasons = ["advanced/domain lexical anchor: " + ", ".join(sorted(set(signal_words)))]
    # Prefer meaningful collocations, but don't reward sheer token count.
    if len(content) >= 2: score += 8
    if len(content) >= 3: score += 3
    fp = _frequency_value(frequency); score += fp
    if fp: reasons.append("corpus recurrence supports phrase review")
    dp = _dispersion(document_count, total_docs); score += dp
    if document_count >= 3: reasons.append("recurs across independent documents")
    if len(ws) >= 4 and p not in STRONG_COLLOCATIONS:
        return 0.0, "excluded: uncurated four-token n-gram is too likely to be a sentence fragment"
    if p not in STRONG_COLLOCATIONS:
        score = min(score, 59.0)  # uncurated n-grams cannot be labelled high priority
        reasons.append("not in curated collocation set: provisional review only")
    return round(_clamp(score), 1), "; ".join(reasons)

def band(score: float) -> str:
    if score >= 65: return "high-priority candidate"
    if score >= 40: return "review candidate"
    if score > 0: return "lower-priority candidate"
    return "excluded"
