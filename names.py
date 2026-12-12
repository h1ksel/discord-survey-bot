"""Respondent's full name for non-anonymous surveys. Pure Python: never sent to the LLM.

parse_full_name() accepts «Олена Коваленко», «олена коваленко-шевчук», «Мене звати Дем'ян Бондар.»
and rejects anything that does not look like a name: one word, digits, links, mentions, emoji.
"""
from __future__ import annotations

import re

MIN_WORDS, MAX_WORDS, MAX_LEN = 2, 4, 60
_PREFIXES = ("мене звати", "моє ім'я", "моє імʼя", "я —", "я -", "це", "я")
_WORD = re.compile(r"^[^\W\d_]{2,}(?:[-'ʼ’][^\W\d_]+)*$")  # letters, inner hyphen/apostrophe


def _tidy(word: str) -> str:
    """Capitalise words typed in all lower/upper case; keep deliberate casing (МакДональд)."""
    if not (word.islower() or word.isupper()):
        return word
    return "-".join(p[:1].upper() + p[1:].lower() for p in word.split("-"))


def parse_full_name(text: str) -> str | None:
    """Clean «Ім'я Прізвище», or None if the text is not a plausible full name."""
    name = " ".join(text.split()).strip(" .,!;:«»\"")
    low = name.lower()
    for prefix in _PREFIXES:
        if low.startswith(prefix + " "):
            name = name[len(prefix) + 1:].strip(" ,:")
            break
    words = name.split()
    if not (MIN_WORDS <= len(words) <= MAX_WORDS) or len(name) > MAX_LEN:
        return None
    if not all(_WORD.match(w) for w in words):
        return None
    return " ".join(_tidy(w) for w in words)
