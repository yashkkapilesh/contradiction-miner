"""Verbatim quote verification.

Every quote that reaches an output must appear word-for-word in its source file.
Comparison normalises only whitespace and typographic quotes/dashes; case,
spelling and punctuation must match exactly.
"""

from __future__ import annotations

from collections.abc import Iterable

from .models import Claim, SourceDoc
from .text import normalize


def locate_quote(doc: SourceDoc, quote: str, restrict: Iterable[int] | None = None) -> list[int] | None:
    """Find ``quote`` in ``doc`` and return the line numbers it spans, or ``None``.

    If ``restrict`` is given, only those lines (in order) are searched.
    """
    needle = normalize(quote)
    if len(needle) < 3:
        return None
    line_nos = sorted(restrict) if restrict is not None else sorted(doc.lines)
    parts: list[str] = []
    spans: list[tuple[int, int, int]] = []  # (start, end, line_no) in haystack
    pos = 0
    for ln in line_nos:
        text = normalize(doc.lines.get(ln, ""))
        if not text:
            continue
        if parts:
            pos += 1  # joining space
        spans.append((pos, pos + len(text), ln))
        parts.append(text)
        pos += len(text)
    haystack = " ".join(parts)
    at = haystack.find(needle)
    if at < 0:
        return None
    end = at + len(needle)
    return [ln for s, e, ln in spans if s < end and e > at]


def verify_claims(claims: list[Claim], docs: dict[str, SourceDoc]) -> tuple[list[Claim], list[Claim]]:
    """Mark claims verified; return ``(verified, rejected)``.

    A claim is verified only if its quote occurs verbatim within the lines it
    cites. Claims without a line citation (e.g. LLM proposals) are searched across
    the whole document and get their line numbers filled in.
    """
    verified: list[Claim] = []
    rejected: list[Claim] = []
    for c in claims:
        doc = docs.get(c.doc_id)
        found = None
        if doc is not None:
            found = locate_quote(doc, c.quote, c.lines or None)
        if found:
            c.lines = found
            c.verified = True
            verified.append(c)
        else:
            c.verified = False
            rejected.append(c)
    return verified, rejected
