"""Evidence-led Advanced vocabulary and expression mining for CNBC Make It.

Scores are corpus-learning priorities, not official CEFR/IELTS certifications.
The phrase pipeline is intentionally conservative: grammatical fragments and
incidental n-grams are rejected before scoring; domain terminology is labelled
separately from general advanced language.
"""
from __future__ import annotations
import re
from math import log1p

FUNCTION_WORDS = set("a an the and or but if to of in on at for with from by as is am are was were be been being i me my we us our you your he him his she her it they them this that these those what which who how when where why not do does did have has had will would can could should may might must just very also so than then there here its dont doesnt didnt isnt arent wasnt werent im youre were theyre hes shes gonna going got get go went say says said make made take took put one two three first second new old much many more most some any all already about after before across around into over under up down out off per than then while when where whose their them our your his her its who whom whose each every both either neither another other such same own only even still yet too very quite rather more most less least much many few several enough ever never always often sometimes usually generally".split())

ADVANCED_CORE = set("abate aberration abstract accelerate accommodate accumulate acknowledge acquisition alleviate allocate allocation ambiguity ambiguous amend analogy anticipate arbitrary ascertain assert assess attribute autonomous autonomy benchmark coherent coincide compelling comprehensive comprise conceptual concede consensus consecutive constrain constraint contemplate contradict controversial converge conventional convey credible cumulative deteriorate deviation diminish discrete discriminate disparity dispose distinct distort empirical endeavor enhance entity equivalent eradicate evident exacerbate facilitate feasible fluctuate formulate fundamental hypothesis implication incentive incidence inclination incorporate inevitable infer inhibit inherent insight integral interpret intervene intrinsic invoke isolate justify legitimate magnitude marginal mechanism methodology mitigate nuanced objective offset paradigm persist plausible preliminary predominant profound proportion rational reinforce reluctant render rigorous scenario subsequent substantial subtle supplement suppress sustain tangible tendency tentative transform transition undermine unprecedented underlying validity viable volatility discretionary entrepreneurship bureaucratic diversification philanthropic shareholder psychological superintelligence algorithmic sustainability resilience trajectory".split())
DOMAIN_TERMS = set("accountability amortization annuity asset assets audit liquidity solvency valuation equity revenue expenditure depreciation dividend fiduciary fiscal portfolio shareholder stakeholders stakeholder capitalization cashflow collateral commodity compliance corporation creditor debtor disbursement diversification earnings endowment financing franchise gross insolvency interest liability liabilities merger monetization mortgage nonprofit philanthropy philanthropic procurement profitability recession regulatory remuneration subsidy taxation treasury underwriting algorithmic algorithms artificial intelligence cybersecurity semiconductor superintelligence biotechnology infrastructure interoperability analytics acquisition".split())
DOMAIN_GROUPS = {
    "business_finance": set("amortization annuity asset assets audit liquidity solvency valuation equity revenue expenditure depreciation dividend fiduciary fiscal portfolio shareholder stakeholder capitalization collateral commodity corporation creditor disbursement diversification earnings endowment financing franchise gross insolvency interest liability liabilities merger monetization mortgage procurement profitability recession remuneration taxation treasury underwriting".split()),
    "technology": set("algorithmic algorithms artificial intelligence cybersecurity semiconductor superintelligence biotechnology infrastructure interoperability analytics".split()),
    "psychology_society": set("psychological flexibility autonomy bureaucratic philanthropy philanthropic resilience disparity".split()),
}
GENERIC_WORDS = set("people person thing things time year years day days way ways good great bad big small important different several various many much really actually probably maybe basically usually generally quickly easily favorite bathroom restaurant restaurants comfortable immediately opportunity opportunities conversation conversations interesting obviously multiple remember".split())
GENERIC_PHRASES = {"right now", "first time", "every day", "a lot of", "kind of", "sort of", "pretty much", "make sure", "feel like", "going to", "want to", "able to", "full time", "social media", "learning about"}
BOILERPLATE_PATTERNS = (r"according to documents reviewed", r"documents reviewed by cnbc", r"reviewed by cnbc", r"by cnbc make it", r"online course how to", r"expert instructors share practical", r"instructors share practical strategies")

# Curated expressions are high-confidence seed patterns, expanded over time using
# corpus evidence. Hyphenated and unhyphenated variants normalize to one key.
STRONG_EXPRESSIONS = {
    "additional revenue streams": "business_finance",
    "annual revenue": "business_finance", "advertising revenue": "business_finance",
    "ad revenue": "business_finance", "gross revenue": "business_finance",
    "gross sales": "business_finance", "revenue streams": "business_finance",
    "revenue figures": "business_finance", "revenue growth": "business_finance",
    "revenue model": "business_finance", "revenue models": "business_finance",
    "private equity": "business_finance", "private equity firm": "business_finance",
    "interest rate": "business_finance", "interest rates": "business_finance",
    "mortgage payments": "business_finance", "fixed rate mortgage": "business_finance",
    "shareholder value": "business_finance", "shareholder letter": "business_finance",
    "shareholder distributions": "business_finance", "cash flow": "business_finance",
    "operating expenses": "business_finance", "profit margins": "business_finance",
    "financial independence": "business_finance",
    "talent acquisition": "business_finance", "talent acquisition specialist": "business_finance",
    "financial forecasts": "business_finance", "generate financial forecasts": "business_finance",
    "develop emotional intelligence": "psychology_society",
    "business intelligence": "business_finance", "business intelligence firm": "business_finance",
    "psychological flexibility": "psychology_society", "emotional intelligence": "psychology_society",
    "emotional intelligence skills": "psychology_society", "full creative autonomy": "psychology_society",
    "bureaucratic institutions": "psychology_society", "rational decision making": "psychology_society",
    "artificial intelligence": "technology", "algorithmic trading": "technology",
    "algorithmic trading sales": "technology",
    "best case scenario": "general_expression", "learning curve": "general_expression",
    "serious learning curve": "general_expression", "career trajectory": "general_expression",
    "economic downturn": "business_finance", "long term sustainability": "general_expression",
    "multidisciplinary approach": "academic_expression", "premature franchise scaling": "business_finance",
    "franchise locations": "business_finance", "shareholder distributions": "business_finance",
}

ABSTRACT_SUFFIXES = ("tion", "sion", "ity", "ment", "ance", "ence", "ism", "ology", "ancy", "ency")

def _words(text: str) -> list[str]:
    return re.findall(r"[a-z]+(?:'[a-z]+)?", (text or "").lower())

def _norm_phrase(text: str) -> str:
    return " ".join(_words((text or "").replace("’", "'")))

def _clamp(x: float) -> float:
    return max(0.0, min(100.0, x))

def _dispersion(doc_count: int, total_docs: int) -> float:
    if total_docs <= 0 or doc_count <= 0:
        return 0.0
    return round(8.0 * min(1.0, log1p(doc_count) / log1p(min(total_docs, 20))), 2)

def _frequency_value(freq: int) -> float:
    if freq < 2: return 0.0
    if freq <= 5: return 7.0
    if freq <= 15: return 5.0
    if freq <= 40: return 2.5
    if freq <= 100: return 1.0
    return 0.0

def _lexical_signal(word: str) -> tuple[float, list[str]]:
    points, reasons = 0.0, []
    advanced = word in ADVANCED_CORE
    domain = word in DOMAIN_TERMS
    if advanced:
        points += 34; reasons.append("advanced-core vocabulary")
    if domain:
        points += 24 if not advanced else 12
        reasons.append("specialist/domain vocabulary")
    if word.endswith(ABSTRACT_SUFFIXES) and len(word) >= 8 and not advanced and not domain:
        points += 3; reasons.append("weak morphological signal")
    return min(points, 50.0), reasons

def classify_word(lemma: str) -> str:
    w = (lemma or "").lower().strip()
    if w in DOMAIN_TERMS:
        for label, terms in DOMAIN_GROUPS.items():
            if w in terms: return label
        return "domain_vocabulary"
    if w in ADVANCED_CORE: return "advanced_core"
    return "unclassified_candidate"

def score_word(lemma: str, frequency: int, document_count: int, total_docs: int) -> tuple[float, str]:
    w = (lemma or "").lower().strip()
    if len(w) < 4 or w in FUNCTION_WORDS or w in GENERIC_WORDS or not re.fullmatch(r"[a-z]+(?:'[a-z]+)?", w):
        return 0.0, "excluded: function word, basic vocabulary, or noise"
    if frequency < 2 or document_count < 2:
        return 0.0, "excluded: insufficient corpus recurrence"
    lexical, reasons = _lexical_signal(w)
    # No word-length bonus. A suffix alone cannot produce an Advanced candidate.
    if lexical < 20:
        return 0.0, "excluded: no sufficiently strong lexical/domain signal"
    score = lexical + _frequency_value(frequency) + _dispersion(document_count, total_docs)
    reasons.extend(["corpus recurrence evidence", "cross-document distribution evidence"])
    return round(_clamp(score), 1), "; ".join(reasons)

def classify_phrase(phrase: str) -> str:
    p = _norm_phrase(phrase)
    if p in STRONG_EXPRESSIONS:
        return STRONG_EXPRESSIONS[p]
    ws = _words(p)
    if any(w in DOMAIN_TERMS for w in ws): return "domain_expression"
    if any(w in ADVANCED_CORE for w in ws): return "advanced_expression"
    return "unclassified"

def _phrase_is_structurally_valid(raw: str, p: str, ws: list[str]) -> tuple[bool, str]:
    if re.search(r"\d", raw):
        return False, "excluded: numeric/date fragment"
    if "'" in raw or "’" in raw:
        return False, "excluded: possessive/name fragment"
    if len(ws) < 2 or len(ws) > 4:
        return False, "excluded: unsupported n-gram length"
    if ws[0] in FUNCTION_WORDS or ws[-1] in FUNCTION_WORDS:
        return False, "excluded: grammatical boundary fragment"
    content = [w for w in ws if w not in FUNCTION_WORDS]
    if len(content) < 2:
        return False, "excluded: insufficient lexical content"
    if any(re.search(pattern, p) for pattern in BOILERPLATE_PATTERNS):
        return False, "excluded: website/source boilerplate"
    if p in GENERIC_PHRASES:
        return False, "excluded: generic conversational sequence"
    # Uncurated 3- and 4-grams are disproportionately sentence windows rather
    # than reusable expressions. Keep 2-grams only with two strong lexical
    # anchors or an explicitly curated collocation.
    if len(ws) >= 3 and p not in STRONG_EXPRESSIONS:
        return False, "excluded: unverified multiword sentence fragment"
    if len(ws) == 2 and p not in STRONG_EXPRESSIONS:
        strong = sum(w in ADVANCED_CORE or w in DOMAIN_TERMS for w in ws)
        if strong < 2:
            return False, "excluded: isolated anchor without verified collocation"
    return True, ""

def score_phrase(phrase: str, frequency: int, document_count: int, total_docs: int) -> tuple[float, str]:
    raw = (phrase or "").strip()
    p = _norm_phrase(raw); ws = _words(p)
    if frequency < 2 or document_count < 2:
        return 0.0, "excluded: insufficient corpus recurrence"
    valid, reason = _phrase_is_structurally_valid(raw, p, ws)
    if not valid: return 0.0, reason
    category = classify_phrase(p)
    signal_words = sorted({w for w in ws if w in ADVANCED_CORE or w in DOMAIN_TERMS})
    if not signal_words:
        return 0.0, "excluded: no verified advanced/domain lexical signal"
    # Curated expressions get a phrase-level signal; generic n-grams cannot
    # reach high priority merely by containing one specialist word.
    score = 42.0 if p in STRONG_EXPRESSIONS else 34.0
    score += min(14.0, 7.0 * max(0, len(signal_words) - 1))
    score += _frequency_value(frequency) + _dispersion(document_count, total_docs)
    reasons = [f"expression type: {category}", "lexical anchors: " + ", ".join(signal_words), "validated phrase structure", "corpus recurrence evidence"]
    if p in STRONG_EXPRESSIONS: reasons.append("curated reusable expression/collocation")
    return round(_clamp(score), 1), "; ".join(reasons)

def band(score: float) -> str:
    if score >= 65: return "high-priority candidate"
    if score >= 40: return "review candidate"
    if score > 0: return "lower-priority candidate"
    return "excluded"


def phrase_band(score: float) -> str:
    """Phrase-specific bands; phrase scores use a different scale from words."""
    if score >= 55: return "high-priority candidate"
    if score >= 45: return "review candidate"
    if score > 0: return "lower-priority candidate"
    return "excluded"
