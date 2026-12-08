import re
from dataclasses import dataclass
from typing import Optional

APOSTROPHES = str.maketrans({"’": "'", "‘": "'", "＇": "'", "ʼ": "'"})

@dataclass
class Token:
    surface: str
    normalized: str
    start: int
    end: int
    lemma: str

class Lemmatizer:
    def __init__(self):
        self.nlp = None
        self.backend = "identity_fallback"
        try:
            import spacy
            self.nlp = spacy.load("en_core_web_sm", disable=["ner", "parser"])
            self.backend = "spacy_en_core_web_sm"
        except Exception:
            pass

    def lemmas(self, words):
        if not self.nlp:
            return [w.lower() for w in words]
        lemmas = []
        for word in words:
            # spaCy may split contractions into multiple tokens. Keep those surface forms
            # intact rather than shifting the alignment between tokens and source offsets.
            doc = self.nlp.make_doc(word)
            if len(doc) != 1 or "'" in word:
                lemmas.append(word.lower())
            else:
                parsed = self.nlp(word)
                lemmas.append((parsed[0].lemma_ or word).lower())
        return lemmas

def tokenize(text, lemmatizer=None):
    normalized_text = text.translate(APOSTROPHES)
    # Keep contractions as one surface token (e.g. don't, I'm); do not emit dangling apostrophes.
    pattern = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)*|[0-9]+(?:[.,][0-9]+)*")
    matches = list(pattern.finditer(normalized_text))
    surfaces = [m.group(0) for m in matches]
    lemmas = lemmatizer.lemmas(surfaces) if lemmatizer else [s.lower() for s in surfaces]
    result = []
    for m, surface, lemma in zip(matches, surfaces, lemmas):
        result.append(Token(surface, surface.lower(), m.start(), m.end(), lemma))
    return result

def parse_srt_timestamp(value):
    m = re.match(r"^\s*(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*$", value)
    if not m:
        raise ValueError(f"Invalid SRT timestamp: {value!r}")
    h, minute, sec, ms = map(int, m.groups())
    return ((h * 3600 + minute * 60 + sec) * 1000) + ms

def parse_srt(text):
    text = text.replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")
    blocks = re.split(r"\n\s*\n", text.strip())
    entries = []
    for block in blocks:
        lines = [x.strip() for x in block.split("\n") if x.strip()]
        if not lines:
            continue
        time_line = next((x for x in lines if "-->" in x), None)
        if not time_line:
            # Ignore malformed blocks, but retain no fabricated timing.
            continue
        left, right = [x.strip().split()[0] for x in time_line.split("-->", 1)]
        try:
            start_ms, end_ms = parse_srt_timestamp(left), parse_srt_timestamp(right)
        except ValueError:
            continue
        idx = lines.index(time_line)
        body = " ".join(lines[idx + 1:]).strip()
        body = re.sub(r"<[^>]+>", "", body)
        body = re.sub(r"\s+", " ", body).strip()
        if body:
            entries.append((start_ms, end_ms, body))
    return entries

def make_context(text, start, end, window=90):
    left = max(0, start - window)
    right = min(len(text), end + window)
    return re.sub(r"\s+", " ", text[left:right]).strip()

def is_content_ngram(tokens):
    # Keep a phrase if it contains at least one non-trivial token.
    stop = {"a","an","the","and","or","but","if","to","of","in","on","at","for","with",
            "from","by","as","is","am","are","was","were","be","been","being","i","you",
            "he","she","it","we","they","my","your","his","her","our","their"}
    return any(t.normalized not in stop and len(t.normalized) > 1 for t in tokens)
