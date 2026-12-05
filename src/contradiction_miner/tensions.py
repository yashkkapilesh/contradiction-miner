"""Tension and consensus detection with a transparent strength score.

strength = 100 x balance x coverage x (0.5 + 0.5 x separation)

* balance    = min(for, against) / max(for, against), counted in distinct participants
* coverage   = min(1, decided participants / coverage_target)
* separation = (max segment lean - min segment lean) / 2, where a segment's lean is
               (for - against) / (for + against) within that segment; 0 with one segment
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from .models import Claim, Consensus, Side, Tension, Topic


@dataclass
class TensionConfig:
    min_participants: int = 2
    min_strength: float = 15.0
    coverage_target: int = 6
    consensus_min_participants: int = 3
    consensus_agreement: float = 0.8
    max_quotes: int = 3


def _participant_stances(claims: list[Claim]) -> tuple[dict[str, int], dict[str, str]]:
    totals: dict[str, int] = defaultdict(int)
    seen: dict[str, set[int]] = defaultdict(set)
    segment_of: dict[str, str] = {}
    for c in claims:
        if c.stance == 0:
            continue
        totals[c.participant] += c.stance
        seen[c.participant].add(c.stance)
        segment_of.setdefault(c.participant, c.segment)
    stances: dict[str, int] = {}
    for p, total in totals.items():
        if total > 0:
            stances[p] = 1
        elif total < 0:
            stances[p] = -1
        else:
            stances[p] = 0  # mixed: said both
    return stances, segment_of


def _pick_quotes(claims: list[Claim], stance: int, limit: int) -> list[str]:
    pool = sorted((c for c in claims if c.stance == stance),
                  key=lambda c: (-(c.intensity + abs(c.score)), c.id))
    chosen: list[str] = []
    used: set[str] = set()
    for c in pool:  # one quote per participant first
        if c.participant not in used:
            chosen.append(c.id)
            used.add(c.participant)
        if len(chosen) >= limit:
            return chosen
    for c in pool:
        if c.id not in chosen:
            chosen.append(c.id)
        if len(chosen) >= limit:
            break
    return chosen


def _seg_counts(people: list[str], segment_of: dict[str, str]) -> dict[str, int]:
    out: dict[str, int] = defaultdict(int)
    for p in people:
        out[segment_of[p]] += 1
    return dict(sorted(out.items()))


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def analyze_topics(topics: list[Topic], claims: list[Claim],
                   cfg: TensionConfig | None = None) -> tuple[list[Tension], list[Consensus]]:
    cfg = cfg or TensionConfig()
    by_id = {c.id: c for c in claims}
    tensions: list[Tension] = []
    consensus: list[Consensus] = []
    for topic in topics:
        members = [by_id[i] for i in topic.claim_ids if i in by_id and by_id[i].verified]
        stances, segment_of = _participant_stances(members)
        pro = sorted(p for p, s in stances.items() if s > 0)
        con = sorted(p for p, s in stances.items() if s < 0)
        mixed = sorted(p for p, s in stances.items() if s == 0)
        decided = len(pro) + len(con)
        if decided == 0:
            continue
        breakdown: dict[str, dict[str, int]] = {}
        for p, s in stances.items():
            seg = segment_of[p]
            row = breakdown.setdefault(seg, {"for": 0, "against": 0, "mixed": 0})
            row["for" if s > 0 else "against" if s < 0 else "mixed"] += 1
        breakdown = dict(sorted(breakdown.items()))
        label = topic.label

        majority = max(len(pro), len(con))
        agreement = majority / decided
        if decided >= cfg.consensus_min_participants and agreement >= cfg.consensus_agreement:
            stance = 1 if len(pro) >= len(con) else -1
            side = pro if stance > 0 else con
            segs: dict[str, int] = defaultdict(int)
            for p in side:
                segs[segment_of[p]] += 1
            seg_names = ", ".join(sorted(segs))
            consensus.append(Consensus(
                topic_id=topic.id, label=label, stance=stance, agreement=round(agreement, 2),
                participants=side, segments=dict(sorted(segs.items())),
                quotes=_pick_quotes(members, stance, cfg.max_quotes),
                headline=(f"{len(side)} of {decided} participants ({seg_names}) are "
                          f"{'positive' if stance > 0 else 'negative'} about {label}"),
                llm_label=topic.llm_label,
            ))
            continue

        if not pro or not con or decided < cfg.min_participants:
            continue
        balance = min(len(pro), len(con)) / majority
        coverage = min(1.0, decided / max(1, cfg.coverage_target))
        leans = {seg: (row["for"] - row["against"]) / (row["for"] + row["against"])
                 for seg, row in breakdown.items() if row["for"] + row["against"] > 0}
        separation = (max(leans.values()) - min(leans.values())) / 2 if len(leans) >= 2 else 0.0
        strength = round(100 * balance * coverage * (0.5 + 0.5 * separation), 1)
        if strength < cfg.min_strength:
            continue


        if separation >= 0.5 and len(leans) >= 2:
            seg_for = max(sorted(leans), key=lambda s: leans[s])
            seg_against = min(sorted(leans), key=lambda s: leans[s])
            f_row, a_row = breakdown[seg_for], breakdown[seg_against]
            headline = (f"{seg_for} are for {label} ({f_row['for']} of {f_row['for'] + f_row['against']}); "
                        f"{seg_against} are against it ({a_row['against']} of "
                        f"{a_row['for'] + a_row['against']})")
        else:
            headline = (f"Split on {label} within segments: {_plural(len(pro), 'participant')} for "
                        f"vs {len(con)} against")
        tensions.append(Tension(
            topic_id=topic.id, label=label, strength=strength, balance=round(balance, 2),
            coverage=round(coverage, 2), separation=round(separation, 2),
            participants=decided + len(mixed),
            side_for=Side(1, pro, _seg_counts(pro, segment_of), _pick_quotes(members, 1, cfg.max_quotes)),
            side_against=Side(-1, con, _seg_counts(con, segment_of), _pick_quotes(members, -1, cfg.max_quotes)),
            headline=headline, segment_breakdown=breakdown, mixed_participants=mixed,
            llm_label=topic.llm_label,
        ))
    tensions.sort(key=lambda t: (-t.strength, t.topic_id))
    consensus.sort(key=lambda c: (-len(c.participants), c.topic_id))
    return tensions, consensus
