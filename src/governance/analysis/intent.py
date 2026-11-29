"""Does a design document address a rule's intent terms?

Rules (``intent.requires_any``) are matched as whole words at the start of a word,
so ``encrypt`` matches "encrypted"/"encryption" but ``sse`` does not match "assess"
and ``tag`` does not match "backstage". A mention only counts if the sentence
does not negate it ("encryption is **not** required", "**no** backups", "**without**
Multi-AZ"). The sentence that satisfied the rule is returned as evidence, so a
reviewer can check the call.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

_SENTENCES = re.compile(r"(?<=[.!?])\s+|\n+")
_SOFT_WRAP = re.compile(r"(?<=\S)\n(?=[^\n\-*+#|>\d\s])")
_WORD = re.compile(r"[a-z0-9']+")
NEGATIONS = {
    "not", "no", "without", "never", "none", "nor", "cannot", "can't", "don't", "doesn't", "isn't",
    "aren't", "won't", "wont", "disable", "disabled", "skip", "skipped", "exclude", "excluded", "optional",
    "unencrypted", "lacks", "lacking", "omit", "omitted",
}
BEFORE, AFTER = 4, 3  # words either side of the term that can negate it


@dataclass
class IntentMatch:
    status: str               # "addressed" | "negated" | "missing"
    evidence: str = ""        # the sentence that decided it
    term: str = ""


def _term_pattern(term: str) -> re.Pattern[str]:
    parts = [re.escape(p) for p in term.lower().split()]
    return re.compile(r"(?<![a-z0-9])" + r"[\s-]+".join(parts))


_CLAUSE = re.compile(r"[,;:()]|\bbut\b")


def _negated(sentence: str, start: int, end: int) -> bool:
    """Look for a negation near the term, within the same clause (commas, 'but' etc. end a clause)."""
    left = _CLAUSE.split(sentence[:start])[-1]
    right = _CLAUSE.split(sentence[end:])[0]
    before = _WORD.findall(left)[-BEFORE:]
    after = _WORD.findall(right)
    # skip the rest of the matched word ("encrypt|ion") before counting words after it
    if after and right[:1].isalnum():
        after = after[1:]
    return bool(NEGATIONS & set(before)) or bool(NEGATIONS & set(after[:AFTER]))


def find_intent(text: str, terms: list[str]) -> IntentMatch:
    negated: IntentMatch | None = None
    text = _SOFT_WRAP.sub(" ", text)  # re-join Markdown lines wrapped mid-sentence
    sentences = [s.strip() for s in _SENTENCES.split(text) if s.strip()]
    for term in terms:
        pat = _term_pattern(term)
        for sent in sentences:
            low = sent.lower()
            for m in pat.finditer(low):
                if _negated(low, m.start(), m.end()):
                    negated = negated or IntentMatch("negated", sent[:300], term)
                else:
                    return IntentMatch("addressed", sent[:300], term)
    return negated or IntentMatch("missing")
