"""Deterministic grounding checks: no LLM involved, so they can't be talked out of a verdict.

Idea: text the model wrote may only contain numbers and name-like words that
appear in the EVIDENCE of the facts it cites (or in the topic title). That catches invented
dates, counts and names every time.

KNOWN LIMITS (the LLM layer in verify covers these):
- A sentence-initial word can't be told apart from an ordinary capitalized word,
  so a name at the very start of a sentence is not checked here.
- Contradictions without new numbers/names ("never uses gold") pass these checks.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from reelfactory.models import Fact, Job, Post, Script
from reelfactory.textnorm import normalize, numbers_in

_WORD = re.compile(r"[A-Za-z][A-Za-z'\-]*")
_BOUNDARY = re.compile(r"[.!?:]|\n")


@dataclass(frozen=True)
class Unit:
    """One piece of model-written text and the facts allowed to support it."""

    id: str  # "hook", "post_caption", "scene:2:voiceover", ...
    text: str
    fact_ids: tuple[str, ...]  # facts it may cite (for hook/post_caption: the facts some scene cites)


def cited_fact_ids(script: Script) -> tuple[str, ...]:
    """Fact ids cited by at least one scene, in first-use order."""
    seen: dict[str, None] = {}
    for scene in script.scenes:
        for fid in scene.fact_ids:
            seen.setdefault(fid)
    return tuple(seen)


def units_from(script: Script, post: Post) -> list[Unit]:
    """Every piece of model-written text and the facts allowed to support it.

    The hook and the post caption are not tied to one scene, but they may only lean on facts
    that at least one scene cites. A fact no scene cites was never checked against any voiceover,
    so letting the hook or caption use it would be an unreviewed back door.
    """
    cited = cited_fact_ids(script)
    units = [Unit("hook", script.hook, cited)]
    for s in script.scenes:
        ids = tuple(s.fact_ids)
        units.append(Unit(f"scene:{s.id}:voiceover", s.voiceover, ids))
        units.append(Unit(f"scene:{s.id}:caption", s.caption, ids))
    units.append(Unit("post_caption", post.caption, cited))
    return units


def build_units(job: Job) -> list[Unit]:
    assert job.script is not None and job.post is not None
    return units_from(job.script, job.post)


def _words(text: str) -> list[tuple[str, bool]]:
    """(word, is_sentence_initial) for each word."""
    text = normalize(text)
    out: list[tuple[str, bool]] = []
    initial, pos = True, 0
    for m in _WORD.finditer(text):
        if _BOUNDARY.search(text[pos : m.start()]):
            initial = True
        out.append((m.group(), initial))
        initial, pos = False, m.end()
    return out


def _clean(word: str) -> str:
    word = word.strip("-'")
    return word[:-2] if word.lower().endswith("'s") else word


def capitalized_terms(text: str) -> list[str]:
    """Capitalized words that are not sentence-initial (likely names, places, brands)."""
    seen: list[str] = []
    for word, initial in _words(text):
        w = _clean(word)
        if not initial and w[:1].isupper() and w != "I" and w not in seen:
            seen.append(w)
    return seen


def vocabulary(text: str) -> set[str]:
    return {_clean(w).lower() for w, _ in _words(text) if len(_clean(w)) > 1}


def term_grounded(term: str, vocab: set[str]) -> bool:
    """Exact match, or a shared 5-letter stem ('Japanese' ~ 'Japan'); short words must match exactly."""
    t = term.lower()
    if t in vocab:
        return True
    if len(t) < 5:
        return False
    return any(len(v) >= 5 and (v.startswith(t[:5]) or t.startswith(v[:5])) for v in vocab)


def check_grounding(job: Job) -> list[str]:
    """Problems found in hook / voiceovers / scene captions / post caption."""
    return check_units(build_units(job), job.facts, job.topic.title)


def check_units(units: list[Unit], all_facts: list[Fact], title: str) -> list[str]:
    facts = {f.id: f for f in all_facts}
    problems: list[str] = []
    for unit in units:
        # Only the EVIDENCE (a verbatim source excerpt) and the topic title prove a number or
        # name. fact.text is model-written paraphrase and proves nothing on its own.
        support = " ".join([title] + [facts[i].evidence for i in unit.fact_ids if i in facts])
        missing_numbers = sorted(numbers_in(unit.text) - numbers_in(support))
        if missing_numbers:
            problems.append(f"[{unit.id}] number(s) {missing_numbers} not found in the cited facts")
        vocab = vocabulary(support)
        ungrounded = [t for t in capitalized_terms(unit.text) if not term_grounded(t, vocab)]
        if ungrounded:
            problems.append(
                f"[{unit.id}] name-like term(s) {ungrounded} not found in the cited facts"
                " (capitalize only proper names found in the cited evidence; use sentence case)"
            )
    return problems


def capitalized_words(text: str) -> list[str]:
    """EVERY capitalized word, including sentence-initial ones (unlike capitalized_terms)."""
    out: list[str] = []
    for word, _initial in _words(text):
        w = _clean(word)
        if w[:1].isupper() and w != "I" and w not in out:
            out.append(w)
    return out


def image_prompt_problem(prompt: str, allowed: list[str]) -> str | None:
    """Image prompts must be generic lowercase descriptions ("a robed scholar at a desk").

    The format rule is what makes the check reliable: in a prompt that is all lowercase,
    ANY capitalized word is a name, brand or character, including the first word, so
    there is no sentence-initial blind spot. Generic words are never wrongly rejected
    unless the writer capitalized them, and the retry feedback says how to fix that.
    """
    ok = {a.lower() for a in allowed}
    names = [w for w in capitalized_words(prompt) if w.lower() not in ok]
    if names:
        return f"capitalized word(s) {names}; write a generic lowercase description (e.g. 'a robed scholar')"
    return None


def check_image_prompt_names(job: Job, allowed: list[str]) -> list[str]:
    assert job.script is not None
    problems = []
    for s in job.script.scenes:
        why = image_prompt_problem(s.image_prompt, allowed)
        if why:
            problems.append(f"[scene:{s.id}:image_prompt] {why}")
    return problems
