"""Plain dataclasses shared across the pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class SourceDoc:
    """One input file. ``lines`` maps 1-based physical line numbers to the text that
    quotes are verified against (markup such as VTT voice tags stripped)."""

    doc_id: str
    path: str
    kind: str
    lines: dict[int, str]
    meta: dict[str, str] = field(default_factory=dict)


@dataclass
class Utterance:
    """A contiguous run of text by one speaker, with per-line fragments."""

    doc_id: str
    speaker: str
    participant: str
    fragments: list[tuple[int, str]]  # (line_no, text on that line)
    attrs: dict[str, str] = field(default_factory=dict)
    is_interviewer: bool = False

    @property
    def text(self) -> str:
        return " ".join(frag for _, frag in self.fragments)

    def line_for_offset(self, offset: int) -> int:
        """Line number of the character at ``offset`` in :attr:`text`."""
        pos = 0
        for line_no, frag in self.fragments:
            pos_end = pos + len(frag)
            if offset < pos_end + 1:
                return line_no
            pos = pos_end + 1
        return self.fragments[-1][0]


@dataclass
class Claim:
    id: str
    doc_id: str
    participant: str
    segment: str
    attrs: dict[str, str]
    lines: list[int]
    quote: str
    score: float
    stance: int  # +1 for, -1 against, 0 neutral
    intensity: float
    markers: list[str]
    terms: list[str] = field(default_factory=list)
    topic_id: str = ""
    verified: bool = False
    origin: str = "deterministic"  # or "llm"

    @property
    def line_ref(self) -> str:
        if not self.lines:
            return self.doc_id
        lo, hi = min(self.lines), max(self.lines)
        return f"{self.doc_id}:{lo}" if lo == hi else f"{self.doc_id}:{lo}-{hi}"


@dataclass
class Topic:
    id: str
    label: str
    terms: list[str]
    claim_ids: list[str]
    llm_label: str = ""


@dataclass
class Side:
    stance: int
    participants: list[str]
    segments: dict[str, int]
    quotes: list[str]  # claim ids


@dataclass
class Tension:
    topic_id: str
    label: str
    strength: float
    balance: float
    coverage: float
    separation: float
    participants: int
    side_for: Side
    side_against: Side
    headline: str
    segment_breakdown: dict[str, dict[str, int]]
    mixed_participants: list[str] = field(default_factory=list)
    llm_label: str = ""
    llm_summary: str = ""


@dataclass
class Consensus:
    topic_id: str
    label: str
    stance: int
    agreement: float
    participants: list[str]
    segments: dict[str, int]
    quotes: list[str]
    headline: str
    llm_label: str = ""
