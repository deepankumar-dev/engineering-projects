"""Deterministic check that a fact's TEXT (model-written paraphrase) follows from its EVIDENCE
(a verbatim source excerpt). No LLM involved, so it can't be talked out of a verdict.

Four independent rules; a fact must pass all of them:
  names         every name-like word in the text appears in the evidence (or the topic title)
  overlap       enough of the text's content words appear in the evidence
  negation      the text and the evidence agree on whether a negation is present
  quantifiers   quantifiers/superlatives ("all", "first", "oldest"...) in the text appear in the evidence
(numbers are checked separately in research.filter_facts.)

Each rule is a separate function so it can be tested, tuned and mutation-checked on its own.

KNOWN LIMITS (the LLM fact check in verify covers some of these):
- Lexical only: "A caused B" vs evidence "B caused A" uses the same words and passes.
- Synonym paraphrase ("artisans" for "craftsmen") lowers overlap and can be falsely rejected;
  a capitalized synonym at the start of the text is falsely rejected by the names rule.
- Negation is a word list: semantic negations outside the list are not seen.
"""

from __future__ import annotations

import re

from reelfactory.grounding import capitalized_words, term_grounded, vocabulary
from reelfactory.textnorm import normalize
from reelfactory.wordlists import WordLists

_WORD = re.compile(r"[A-Za-z][A-Za-z'\-]*")
_SUFFIXES = ("ingly", "edly", "ing", "ed", "es", "ly", "s")


def tokens(text: str) -> list[str]:
    """Lowercase words, with possessive 's removed and edge hyphens/apostrophes trimmed."""
    out = []
    for w in _WORD.findall(normalize(text)):
        w = w.lower().strip("-'")
        w = w[:-2] if w.endswith("'s") else w
        if w:
            out.append(w)
    return out


def stem(word: str) -> str:
    """Very light suffix stripping ('repairs'/'repairing'/'repaired' -> 'repair')."""
    for suffix in _SUFFIXES:
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[: -len(suffix)]
    return word


def stems_match(a: str, b: str) -> bool:
    """Equal stems, or a shared 5-letter stem for longer words ('japanese' ~ 'japan')."""
    return a == b or (len(a) >= 5 and len(b) >= 5 and a[:5] == b[:5])


def _in(stems: set[str], stemmed_word: str) -> bool:
    return any(stems_match(stemmed_word, s) for s in stems)


# ---------------- the four rules ----------------


def name_problems(text: str, evidence: str, title: str, lists: WordLists) -> list[str]:
    """Name-like words in `text` (including the first word) must be in the evidence or the title."""
    stop = set(lists.stopwords)
    support = vocabulary(evidence) | vocabulary(title)
    names = [w for w in capitalized_words(text) if w.lower() not in stop]
    missing = [n for n in names if not term_grounded(n, support)]
    return [f"name(s) {missing} are not in the evidence"] if missing else []


def overlap_problems(text: str, evidence: str, lists: WordLists, min_overlap: float) -> list[str]:
    """After removing stopwords and stemming, enough of the text's content words must be in the evidence."""
    stop = set(lists.stopwords)
    content = [stem(w) for w in tokens(text) if w not in stop and len(w) >= 3]
    if not content:
        return ["the fact has no content words"]
    ev = {stem(w) for w in tokens(evidence)}
    found = sum(1 for w in content if _in(ev, w))
    share = found / len(content)
    if share < min_overlap:
        return [
            f"only {share:.0%} of the fact's content words appear in the evidence (need {min_overlap:.0%})"
        ]
    return []


def _has_negation(words: list[str], lists: WordLists) -> bool:
    neg = set(lists.negations)
    return any(w in neg or w.endswith("n't") for w in words)


def negation_problems(text: str, evidence: str, lists: WordLists) -> list[str]:
    in_text, in_evidence = _has_negation(tokens(text), lists), _has_negation(tokens(evidence), lists)
    if in_text and not in_evidence:
        return ["the fact contains a negation that the evidence does not"]
    if in_evidence and not in_text:
        return ["the evidence contains a negation that the fact does not (meaning may be flipped)"]
    return []


def quantifier_problems(text: str, evidence: str, lists: WordLists) -> list[str]:
    ev = set(tokens(evidence))
    ev_stems = {stem(w) for w in ev}
    wanted = [q for q in lists.quantifiers if q in set(tokens(text))]
    missing = [q for q in wanted if q not in ev and stem(q) not in ev_stems]
    return [f"quantifier/superlative {missing} is not in the evidence"] if missing else []


def fact_text_problems_by_rule(
    text: str, evidence: str, title: str, lists: WordLists, min_overlap: float
) -> dict[str, list[str]]:
    """Problems per rule ("names", "overlap", "negation", "quantifier"); rules that pass are omitted."""
    found = {
        "names": name_problems(text, evidence, title, lists),
        "overlap": overlap_problems(text, evidence, lists, min_overlap),
        "negation": negation_problems(text, evidence, lists),
        "quantifier": quantifier_problems(text, evidence, lists),
    }
    return {rule: problems for rule, problems in found.items() if problems}


def fact_text_problems(
    text: str, evidence: str, title: str, lists: WordLists, min_overlap: float
) -> list[str]:
    """All problems with `text` as a faithful statement of `evidence` (empty list = OK)."""
    by_rule = fact_text_problems_by_rule(text, evidence, title, lists, min_overlap)
    return [problem for problems in by_rule.values() for problem in problems]
