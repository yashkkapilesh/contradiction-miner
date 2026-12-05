"""End-to-end pipeline: load -> (redact) -> claims -> topics -> verify -> tensions."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import __version__
from . import redact as redact_mod
from .claims import extract_claims
from .ingest import IngestOptions, assign_segments, load, load_segments
from .lexicon import Lexicon
from .models import Claim, Consensus, SourceDoc, Tension, Topic
from .tensions import TensionConfig, analyze_topics
from .topics import DEFAULT_THRESHOLD, group_topics
from .verify import verify_claims

CONTEXT_LINES = 3


@dataclass
class Options:
    segments: str | None = None
    segment_by: str = "segment"
    threshold: float = DEFAULT_THRESHOLD
    redact: bool = False
    redact_names: list[str] = field(default_factory=list)
    text_col: str | None = None
    id_col: str | None = None
    config: str | None = None
    title: str = "Research synthesis"
    tension: TensionConfig = field(default_factory=TensionConfig)


@dataclass
class Result:
    title: str
    docs: dict[str, SourceDoc]
    claims: list[Claim]
    rejected: list[Claim]
    topics: list[Topic]
    tensions: list[Tension]
    consensus: list[Consensus]
    participants: dict[str, str]  # participant -> segment
    options: Options
    llm: dict[str, object] = field(default_factory=dict)

    @property
    def claim_map(self) -> dict[str, Claim]:
        return {c.id: c for c in self.claims}

    def context(self, claim: Claim, radius: int = CONTEXT_LINES) -> list[tuple[int, str]]:
        """Source lines around a claim (for the viewer's click-through)."""
        doc = self.docs[claim.doc_id]
        if not claim.lines:
            return []
        lo, hi = min(claim.lines) - radius, max(claim.lines) + radius
        return [(ln, doc.lines[ln]) for ln in sorted(doc.lines) if lo <= ln <= hi]

    def segments(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for seg in self.participants.values():
            counts[seg] = counts.get(seg, 0) + 1
        return dict(sorted(counts.items()))

    def to_dict(self) -> dict[str, object]:
        used = {cid for t in self.tensions for cid in t.side_for.quotes + t.side_against.quotes}
        used |= {cid for c in self.consensus for cid in c.quotes}
        claims_out = []
        for c in self.claims:
            d = asdict(c)
            d["line_ref"] = c.line_ref
            d.pop("verified")
            if c.id in used:
                d["context"] = [{"line": ln, "text": t} for ln, t in self.context(c)]
            claims_out.append(d)
        return {
            "tool": "contradiction-miner",
            "version": __version__,
            "title": self.title,
            "summary": {
                "sources": len(self.docs),
                "participants": len(self.participants),
                "segments": self.segments(),
                "claims_verified": len(self.claims),
                "claims_rejected": len(self.rejected),
                "topics": len(self.topics),
                "tensions": len(self.tensions),
                "consensus": len(self.consensus),
            },
            "settings": {
                "threshold": self.options.threshold,
                "segment_by": self.options.segment_by,
                "redacted": self.options.redact,
                "min_strength": self.options.tension.min_strength,
                "coverage_target": self.options.tension.coverage_target,
            },
            "tensions": [asdict(t) for t in self.tensions],
            "consensus": [asdict(c) for c in self.consensus],
            "topics": [asdict(t) for t in self.topics],
            "claims": claims_out,
            "rejected_quotes": [{"id": c.id, "doc_id": c.doc_id, "quote": c.quote, "origin": c.origin}
                                for c in self.rejected],
            "llm": self.llm,
        }


def run(paths: Iterable[str | Path], opts: Options | None = None) -> Result:
    opts = opts or Options()
    lex = Lexicon.from_config(opts.config)
    ingest_opts = IngestOptions(text_col=opts.text_col, id_col=opts.id_col,
                                interviewer_names=set(lex.interviewer_names))
    exclude = [Path(opts.segments).name] if opts.segments else []
    docs, utts = load(paths, ingest_opts, exclude=exclude)
    mapping = load_segments(opts.segments)
    assign_segments(docs, utts, mapping, opts.segment_by)
    if opts.redact:
        extra = list(opts.redact_names) + [row["name"] for row in mapping.values() if row.get("name")]
        names = redact_mod.collect_names(docs, utts, extra, ignore=lex.interviewer_names)
        redact_mod.apply(docs, utts, redact_mod.Redactor(names))
    elif opts.redact_names:
        redact_mod.apply(docs, utts, redact_mod.Redactor(opts.redact_names))
    claims = extract_claims(utts, lex)
    verified, rejected = verify_claims(claims, docs)
    topics = group_topics(verified, lex, opts.threshold)
    tensions, consensus = analyze_topics(topics, verified, opts.tension)
    participants = {}
    for u in utts:
        if not u.is_interviewer:
            participants.setdefault(u.participant, u.attrs.get("segment", "unsegmented"))
    return Result(opts.title, docs, verified, rejected, topics, tensions, consensus,
                  dict(sorted(participants.items())), opts)


def reanalyze(result: Result) -> None:
    """Recompute tensions/consensus after claims or labels change (e.g. LLM pass)."""
    result.tensions, result.consensus = analyze_topics(result.topics, result.claims, result.options.tension)
