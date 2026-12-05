"""Markdown and JSON reports."""

from __future__ import annotations

import json
import urllib.parse

from .models import Claim
from .pipeline import Result

LLM_TAG = "LLM-generated"


def badge_url(result: Result) -> str:
    n = len(result.tensions)
    color = "lightgrey" if n == 0 else "orange" if n < 4 else "red"
    message = urllib.parse.quote(f"{n} found", safe="")
    return f"https://img.shields.io/badge/tensions-{message}-{color}"


def badge_markdown(result: Result) -> str:
    return (f"[![tensions]({badge_url(result)})]"
            "(https://github.com/yashkkapilesh/contradiction-miner)")


def _md_escape(text: str) -> str:
    """Neutralise Markdown/HTML control characters in user-derived text."""
    out = text.replace("\\", "\\\\")
    for ch in ("`", "*", "_", "[", "]", "<", ">", "|", "#"):
        out = out.replace(ch, "\\" + ch)
    return " ".join(out.split())


def _quote_line(c: Claim) -> str:
    tag = f" _({LLM_TAG} pick, verified)_" if c.origin == "llm" else ""
    return (f'> "{_md_escape(c.quote)}"  \n> -- {_md_escape(c.participant)} '
            f"({_md_escape(c.segment)}) · `{c.line_ref.replace('`', '')}`{tag}")


def _seg_summary(segments: dict[str, int]) -> str:
    return ", ".join(f"{_md_escape(k)} {v}" for k, v in segments.items()) or "none"


def to_markdown(result: Result) -> str:
    cm = result.claim_map
    seg_text = ", ".join(f"{_md_escape(k)} ({v})" for k, v in result.segments().items())
    out: list[str] = [
        f"# Tension map: {_md_escape(result.title)}",
        "",
        f"**{len(result.tensions)} tensions** and **{len(result.consensus)} consensus topics** from "
        f"{len(result.docs)} sources, {len(result.participants)} participants ({seg_text}). "
        f"{len(result.claims)} verbatim-verified claims; {len(result.rejected)} unverifiable quotes dropped.",
        "",
    ]
    if result.llm.get("used"):
        out += [f"> Items marked _{LLM_TAG}_ were written by a model (opt-in). "
                "Every quote below, including model picks, was verified word-for-word against its source.", ""]
    out += ["## Tensions (ranked by strength)", ""]
    if not result.tensions:
        out += ["No tensions met the strength threshold.", ""]
    for i, t in enumerate(result.tensions, 1):
        llm_label = f" _({LLM_TAG} label: {_md_escape(t.llm_label)})_" if t.llm_label else ""
        out += [f"### {i}. {_md_escape(t.label)} -- strength {t.strength:.0f}/100{llm_label}", "",
                f"**{_md_escape(t.headline)}**", ""]
        if t.llm_summary:
            out += [f"_{LLM_TAG} phrasing:_ {_md_escape(t.llm_summary)}", ""]
        out += ["| Segment | For | Against | Mixed |", "|---|---:|---:|---:|"]
        for seg, row in t.segment_breakdown.items():
            out.append(f"| {_md_escape(seg)} | {row['for']} | {row['against']} | {row['mixed']} |")
        out.append("")
        for side, name in ((t.side_for, "For"), (t.side_against, "Against")):
            out += [f"**{name}** ({len(side.participants)}: {_seg_summary(side.segments)})", ""]
            for cid in side.quotes:
                if cid in cm:
                    out += [_quote_line(cm[cid]), ""]
        if t.mixed_participants:
            both = ", ".join(_md_escape(p) for p in t.mixed_participants)
            out += [f"_Within-person contradiction (said both): {both}_", ""]
        out += [f"<sub>balance {t.balance} × coverage {t.coverage} × (0.5 + 0.5 × separation {t.separation}) "
                f"× 100 = {t.strength}</sub>", ""]
    out += ["## Consensus (where people agree)", ""]
    if not result.consensus:
        out += ["No topic reached the consensus threshold.", ""]
    for c in result.consensus:
        llm_label = f" _({LLM_TAG} label: {_md_escape(c.llm_label)})_" if c.llm_label else ""
        out += [f"### {_md_escape(c.label)} -- {'positive' if c.stance > 0 else 'negative'}, "
                f"{c.agreement:.0%} agreement{llm_label}", "", _md_escape(c.headline), ""]
        for cid in c.quotes:
            if cid in cm:
                out += [_quote_line(cm[cid]), ""]
    out += ["## Source map", "", "| Participant | Segment | Sources |", "|---|---|---|"]
    sources: dict[str, set[str]] = {}
    for cl in result.claims:
        sources.setdefault(cl.participant, set()).add(cl.doc_id)
    for p, seg in result.participants.items():
        out.append(f"| {_md_escape(p)} | {_md_escape(seg)} | "
                   f"{', '.join(_md_escape(s) for s in sorted(sources.get(p, set()))) or '-'} |")
    out += ["", "## How this was computed", "",
            "Claims are sentences with stance markers; topics come from TF-IDF + cosine "
            "agglomerative clustering; stance is lexicon-based with negation and intensity. "
            "Strength = balance × coverage × (0.5 + 0.5 × segment separation) × 100. "
            "Every quote was matched verbatim against its source (whitespace and curly quotes normalised). "
            f"Settings: threshold {result.options.threshold}, segment by "
            f"`{result.options.segment_by}`, redacted: {'yes' if result.options.redact else 'no'}.",
            "", f"Badge: `{badge_markdown(result)}`", ""]
    return "\n".join(out)


def to_json(result: Result) -> str:
    return json.dumps(result.to_dict(), indent=2, ensure_ascii=False, sort_keys=False) + "\n"
