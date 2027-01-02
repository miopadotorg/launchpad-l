"""Matching and ranking of applications against a typed query."""

from __future__ import annotations

import re
import time
import unicodedata
from collections.abc import Iterable, Mapping
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .apps import AppAction, AppEntry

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


def _edits(query: str, word: str, limit: int) -> int:
    """Typing mistakes between ``query`` and the start of ``word``.

    Counts missing, extra, wrong and swapped letters; more than ``limit`` is
    reported as ``limit + 1``.
    """
    word = word[: len(query) + limit]
    before: list[int] = []
    row = list(range(len(word) + 1))
    for i, a in enumerate(query, 1):
        before, previous, row = row, before, [i]
        for j, b in enumerate(word, 1):
            cost = min(before[j] + 1, row[j - 1] + 1, before[j - 1] + (a != b))
            if i > 1 and j > 1 and a == word[j - 2] and query[i - 2] == b:
                cost = min(cost, previous[j - 2] + 1)
            row.append(cost)
        if min(row) > limit:
            return limit + 1
    return min(row)  # the rest of the word has simply not been typed yet


def typo_score(query: str, entry: "AppEntry") -> int:
    """How well ``entry`` matches a folded query that contains a typing mistake."""
    if len(query) < 4:
        return 0
    limit = 1 if len(query) < 8 else 2
    best = 0
    for text in (entry.name_fold, entry.alt_fold):
        for word in (text, *_WORD_SPLIT.split(text)):
            # The first letter is nearly always right, and insisting on it
            # keeps unrelated apps out.
            if word[:1] == query[0]:
                best = max(best, limit + 1 - _edits(query, word, limit))
    return best * 20


def match_actions(
    query: str, entries: Iterable["AppEntry"], limit: int = 4
) -> list[tuple["AppEntry", "AppAction"]]:
    """App actions whose name contains every typed word, e.g. "private".

    The app's own name may be one of the words: "firefox private".
    """
    typed = [w for w in _WORD_SPLIT.split(fold(query)) if w]
    if len("".join(typed)) < 3:
        return []
    found = []
    for entry in entries:
        app_words = _WORD_SPLIT.split(entry.name_fold)
        for action in entry.actions:
            words = _WORD_SPLIT.split(fold(action.name))
            hits = [any(w.startswith(t) for w in words) for t in typed]
            if any(hits) and all(
                hit or any(w.startswith(t) for w in app_words)
                for hit, t in zip(hits, typed)
            ):
                found.append((entry, action))
    return found[:limit]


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
    entries = list(entries)
    scored = []
    for scorer in (match_score, typo_score):
        for entry in entries:
            score = scorer(folded, entry)
            if score > 0:
                total = score + frecency_bonus(usage, entry.desktop_id, now)
                scored.append((-total, entry.name_fold, entry.desktop_id, entry))
        if scored:
            break  # only guess at typing mistakes when nothing else matches
    scored.sort(key=lambda item: item[:3])
    return [item[3] for item in scored]
