"""Small, dependency-free text utilities: normalisation, tokens, sentences, stems."""

from __future__ import annotations

import re

_QUOTE_MAP = str.maketrans({
    "‘": "'", "’": "'", "‚": "'", "‛": "'", "′": "'",
    "“": '"', "”": '"', "„": '"', "‟": '"', "″": '"',
    "–": "-", "—": "-", "−": "-", " ": " ", "…": "...",
})
_WS = re.compile(r"\s+")
_TOKEN = re.compile(r"[a-z0-9]+(?:['\-][a-z0-9]+)*")
_SENT_SPLIT = re.compile(r"(?<=[.!?])[\"')\]]*\s+(?=[\"'(\[]?[A-Z0-9])")


def normalize(text: str) -> str:
    """Normalise curly quotes/dashes and collapse whitespace (case is preserved)."""
    return _WS.sub(" ", text.translate(_QUOTE_MAP)).strip()


def tokenize(text: str) -> list[str]:
    """Lower-case word tokens, keeping internal apostrophes and hyphens."""
    return _TOKEN.findall(normalize(text).lower())


def split_sentences(text: str) -> list[tuple[int, int]]:
    """Return ``(start, end)`` character spans of sentences in ``text``.

    Spans index into the original string so quotes stay verbatim.
    """
    spans: list[tuple[int, int]] = []
    start = 0
    for match in _SENT_SPLIT.finditer(text):
        # keep closing quotes/brackets that follow the punctuation
        end = match.start() + len(match.group(0).rstrip())
        if text[start:end].strip():
            spans.append(_trim(text, start, end))
        start = match.end()
    if text[start:].strip():
        spans.append(_trim(text, start, len(text)))
    return spans


def _trim(text: str, start: int, end: int) -> tuple[int, int]:
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return start, end


def stem(word: str) -> str:
    """A tiny, predictable suffix stripper (not Porter; good enough for grouping)."""
    if len(word) <= 4 or "-" in word:
        return word
    for suffix, repl in (("ies", "y"), ("ing", ""), ("ed", ""), ("es", ""), ("s", "")):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            if suffix == "s" and word.endswith("ss"):
                return word
            if suffix == "es" and not word.endswith(("ches", "shes", "xes", "sses")):
                continue
            return word[: len(word) - len(suffix)] + repl
    return word
