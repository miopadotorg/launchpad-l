"""Matching and ranking of applications against a typed query."""

from __future__ import annotations

import re
import time
import unicodedata
from collections.abc import Iterable, Mapping
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .apps import AppEntry

_WORD_SPLIT = re.compile(r"[\s\-_./()]+")
_BOUNDARY = " -_./("


def fold(text: str) -> str:
    """Case- and accent-insensitive form of ``text``."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def fuzzy_score(query: str, text: str) -> int:
    """Score ``query`` as a subsequence of ``text`` that starts on a word."""
    if not query:
        return 0
    start = next(
        (
            i
            for i, ch in enumerate(text)
            if ch == query[0] and (i == 0 or text[i - 1] in _BOUNDARY)
        ),
        None,
    )
    if start is None:
        return 0
    position = score = consecutive = 0
    for i in range(start, len(text)):
        if text[i] == query[position]:
            consecutive += 1
            score += 1 + consecutive * 2
            if i == 0 or text[i - 1] in _BOUNDARY:
                score += 4
            position += 1
            if position == len(query):
                return score
        else:
            consecutive = 0
    return 0


def match_score(query: str, entry: "AppEntry") -> int:
    """Return how well ``entry`` matches an already folded query (0 = not at all)."""
    if not query:
        return 1
    name = entry.name_fold
    if name == query:
        return 1000
    if name.startswith(query):
        return 850 - min(len(name), 100)
    words = [w for w in _WORD_SPLIT.split(name) if w]
    for index, word in enumerate(words):
        if word.startswith(query):
            return 700 - index
    if len(query) >= 2 and "".join(w[0] for w in words).startswith(query):
        return 650
    found = name.find(query)
    if found >= 0:
        return 560 - min(found, 100)
    if entry.alt_fold.startswith(query):
        return 500
    if any(w.startswith(query) for w in _WORD_SPLIT.split(entry.tags_fold)):
        return 350
    if len(query) >= 3 and (query in entry.alt_fold or query in entry.tags_fold):
        return 300
    if len(query) >= 2:
        sub = fuzzy_score(query, name)
        if sub:
            return 100 + min(sub, 90)
    return 0


def frecency_bonus(usage: Mapping[str, Any], desktop_id: str, now: float | None = None) -> float:
    record = usage.get(desktop_id)
    if not isinstance(record, dict):
        return 0.0
    try:
        count = float(record.get("count", 0))
        last = float(record.get("last", 0))
    except (TypeError, ValueError):
        return 0.0
    if count <= 0:
        return 0.0
    age = max(0.0, (time.time() if now is None else now) - last)
    if age < 3600:
        recency = 60.0
    elif age < 86400:
        recency = 40.0
    elif age < 86400 * 7:
        recency = 20.0
    else:
        recency = 8.0
    return recency + min(60.0, count * 8.0)


def rank(
    query: str,
    entries: Iterable["AppEntry"],
    usage: Mapping[str, Any],
    now: float | None = None,
) -> list["AppEntry"]:
    """Entries matching ``query``, best first."""
    folded = fold(query.strip())
    scored = []
    for entry in entries:
        score = match_score(folded, entry)
        if score > 0:
            total = score + frecency_bonus(usage, entry.desktop_id, now)
            scored.append((-total, entry.name_fold, entry.desktop_id, entry))
    scored.sort(key=lambda item: item[:3])
    return [item[3] for item in scored]
