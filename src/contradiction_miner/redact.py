"""PII redaction for emails, phone numbers and a names list.

Redaction is applied to the loaded source lines *before* claims are extracted, so
every quote is verified against the redacted text and no raw PII reaches any output.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from .models import SourceDoc, Utterance

EMAIL = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
PHONE = re.compile(
    r"(?<![\w-])(?:\+?\d{1,3}[\s.\-]?)?(?:\(\d{2,4}\)[\s.\-]?|\d{2,4}[\s.\-])\d{3,4}[\s.\-]?\d{3,4}(?![\w-])"
)


class Redactor:
    def __init__(self, names: Iterable[str] = ()) -> None:
        clean = sorted({n.strip() for n in names if n and len(n.strip()) >= 2}, key=lambda s: (-len(s), s))
        self.names = clean
        self._names_re = (
            re.compile(r"\b(?:" + "|".join(re.escape(n) for n in clean) + r")\b", re.IGNORECASE)
            if clean else None
        )

    def __call__(self, text: str) -> str:
        text = EMAIL.sub("[EMAIL]", text)
        text = PHONE.sub("[PHONE]", text)
        if self._names_re is not None:
            text = self._names_re.sub("[NAME]", text)
        return text


def collect_names(docs: dict[str, SourceDoc], utts: list[Utterance], extra: Iterable[str] = (),
                  ignore: Iterable[str] = ()) -> list[str]:
    """Speaker labels (participants and interviewers) plus front-matter ``name``.

    Generic labels such as "Interviewer" (``ignore``) are never treated as names.
    """
    skip = {i.lower() for i in ignore} | {"_", "[name]"}
    names: set[str] = {n for n in extra if n}
    for u in utts:
        if u.speaker and u.speaker.lower() not in skip and (u.is_interviewer or u.speaker != u.participant):
            names.add(u.speaker)
            names.update(part for part in u.speaker.split() if len(part) >= 3 and part[0].isupper())
    for d in docs.values():
        for key in ("name", "interviewer", "moderator"):
            if d.meta.get(key):
                names.update(n.strip() for n in d.meta[key].split(",") if n.strip().lower() not in skip)
    return sorted(names)


def apply(docs: dict[str, SourceDoc], utts: list[Utterance], redactor: Redactor) -> None:
    """Redact in place: source lines, utterance fragments, speaker labels and attributes."""
    for d in docs.values():
        d.lines = {ln: redactor(t) for ln, t in d.lines.items()}
        d.meta = {k: redactor(v) for k, v in d.meta.items()}
    pseudonyms: dict[str, str] = {}
    for u in utts:
        u.fragments = [(ln, redactor(t)) for ln, t in u.fragments]
        u.attrs = {k: redactor(v) for k, v in u.attrs.items()}
        if u.is_interviewer:
            u.speaker = "Interviewer"
            u.participant = "Interviewer"
            continue
        if redactor(u.participant) != u.participant:
            # a participant id that is itself PII gets a stable pseudonym
            pseudonyms.setdefault(u.participant, f"Participant-{len(pseudonyms) + 1:02d}")
            u.participant = pseudonyms[u.participant]
        u.speaker = u.participant
