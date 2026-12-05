"""Built-in, pluggable word lists.

Everything the deterministic engine "knows" about language lives here so it can be
reviewed, extended and overridden. A JSON config file passed with ``--config``
can extend (or replace) any of these lists; see ``Lexicon.from_config``.

Polarity convention: a claim's stance is measured *towards the topic it talks
about*. ``+1`` means "for / wants more of it / likes it"; ``-1`` means "against /
wants less of it / dislikes it". This is why "not enough" counts as *for*: the
speaker wants more of the thing.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

# Multi-word phrases are matched before single words (longest match first).
POSITIVE_PHRASES: dict[str, float] = {
    "not enough": 1.0,
    "would love": 1.2,
    "wish there were": 1.0,
    "wish it had": 1.0,
    "wish we had": 1.0,
    "can't live without": 1.5,
    "cannot live without": 1.5,
    "worth every penny": 1.5,
    "worth it": 1.0,
    "need more": 1.2,
    "want more": 1.2,
    "more of": 0.8,
    "a must": 1.2,
    "must have": 1.2,
    "must-have": 1.2,
    "keep it": 0.6,
    "pay more": 0.8,
    "rely on": 1.0,
    "depend on": 1.0,
    "life saver": 1.3,
    "lifesaver": 1.3,
    "game changer": 1.3,
    "non-negotiable": 1.3,
    "do not miss": 0.8,
    # neutralisers: consumed so their words are not scored on their own
    "more than": 0.0,
    "no more than": 0.0,
    "once more": 0.0,
}

NEGATIVE_PHRASES: dict[str, float] = {
    "too many": 1.2,
    "too much": 1.2,
    "too expensive": 1.4,
    "too long": 1.0,
    "get rid of": 1.2,
    "turn off": 1.0,
    "turned off": 1.0,
    "turn them off": 1.0,
    "turned them off": 1.0,
    "can't stand": 1.4,
    "cannot stand": 1.4,
    "waste of": 1.2,
    "don't need": 1.0,
    "do not need": 1.0,
    "drowning in": 1.3,
    "rip out": 1.2,
    "deal breaker": 1.4,
    "deal-breaker": 1.4,
    "a pain": 1.0,
    "fed up": 1.2,
    "no way": 0.8,
    "rather not": 0.8,
    "opt out": 0.8,
}

POSITIVE_WORDS: dict[str, float] = {
    "love": 1.2, "loved": 1.2, "loves": 1.2, "great": 1.0, "helpful": 1.0, "useful": 1.0,
    "essential": 1.3, "crucial": 1.3, "critical": 1.1, "valuable": 1.0, "want": 0.8,
    "wants": 0.8, "need": 0.8, "needs": 0.8, "prefer": 0.8, "appreciate": 1.0,
    "fair": 0.9, "reasonable": 0.9, "cheap": 0.8, "affordable": 1.0, "easy": 0.9,
    "simple": 0.7, "fast": 0.8, "must": 0.9, "more": 0.5, "enjoy": 1.0, "worth": 0.9,
    "perfect": 1.2, "excellent": 1.2, "good": 0.7, "awesome": 1.2, "fantastic": 1.2,
    "amazing": 1.2, "important": 0.9, "glad": 0.8, "happy": 0.8, "brilliant": 1.2,
    "intuitive": 1.0, "reassuring": 1.0, "smooth": 0.9, "wish": 0.6, "missing": 0.7,
    "expect": 0.6, "insist": 0.9, "invaluable": 1.3, "vital": 1.3, "best": 1.0,
}

NEGATIVE_WORDS: dict[str, float] = {
    "hate": 1.3, "hated": 1.3, "hates": 1.3, "annoying": 1.2, "noisy": 1.1,
    "spam": 1.1, "spammy": 1.1, "expensive": 1.1, "overpriced": 1.3, "pricey": 1.0,
    "confusing": 1.1, "slow": 1.0, "painful": 1.2, "frustrating": 1.2, "useless": 1.3,
    "clunky": 1.0, "hard": 0.8, "overkill": 1.1, "bloated": 1.1, "distracting": 1.0,
    "unnecessary": 1.1, "bad": 1.0, "terrible": 1.3, "awful": 1.3, "mute": 0.9,
    "muted": 0.9, "ignore": 0.9, "overwhelming": 1.2, "steep": 0.9, "fewer": 1.0,
    "less": 0.6, "worse": 1.0, "worst": 1.2, "broken": 1.2, "nightmare": 1.3,
    "tedious": 1.1, "dread": 1.2, "resent": 1.2, "nuisance": 1.2, "irritating": 1.2,
    "lag": 0.8, "laggy": 1.0, "unusable": 1.4, "pointless": 1.2, "forced": 0.9,
    "mandatory": 0.6, "complicated": 1.0, "cluttered": 1.0, "sluggish": 1.0,
    "disappointed": 1.1, "disappointing": 1.1, "hassle": 1.1, "interrupt": 0.9,
    "interrupts": 0.9, "ridiculous": 1.2, "unacceptable": 1.3,
    "hurt": 1.0, "hurts": 1.0, "struggle": 1.0, "struggling": 1.0, "robotic": 0.9,
}

NEGATORS: frozenset[str] = frozenset({
    "not", "no", "never", "don't", "dont", "doesn't", "doesnt", "didn't", "didnt",
    "isn't", "isnt", "wasn't", "wasnt", "aren't", "arent", "can't", "cant", "cannot",
    "won't", "wont", "wouldn't", "wouldnt", "shouldn't", "shouldnt", "without",
    "hardly", "barely", "nobody", "nothing", "neither", "nor",
})

BOOSTERS: dict[str, float] = {
    "really": 1.4, "very": 1.3, "so": 1.2, "absolutely": 1.6, "extremely": 1.6,
    "completely": 1.5, "totally": 1.4, "super": 1.4, "incredibly": 1.6, "way": 1.3,
    "seriously": 1.4, "honestly": 1.1, "genuinely": 1.2, "constantly": 1.3,
    "always": 1.1, "definitely": 1.3, "massively": 1.5, "hugely": 1.5,
}

# Words that shift weight to the clause that follows them.
CONTRASTIVES: frozenset[str] = frozenset({"but", "however", "though", "although", "yet"})

# A sentence must contain at least one of these (or any polarity term) to be a claim.
CLAIM_MARKERS: frozenset[str] = frozenset({
    "want", "wants", "need", "needs", "hate", "love", "must", "never", "prefer",
    "too", "should", "wish", "would", "can't", "cannot", "rather", "always",
    "enough", "important", "essential", "annoying", "frustrating",
})

# Speaker labels treated as the interviewer (their lines are never claims).
INTERVIEWER_NAMES: frozenset[str] = frozenset({
    "interviewer", "moderator", "researcher", "host", "q", "i", "facilitator",
    "pm", "ux", "question", "int",
})

STOPWORDS: frozenset[str] = frozenset("""
a about above after again against all also am an and any are aren't as at be because been
before being below between both but by can can't cannot could couldn't did didn't do does
doesn't doing don't down during each few for from further get gets got had hadn't has hasn't
have haven't having he he'd he'll he's her here here's hers herself him himself his how
how's i i'd i'll i'm i've if in into is isn't it it's its itself just let's like me mean
more most mustn't my myself no nor not of off on once only or other ought our ours ourselves
out over own same shan't she she'd she'll she's should shouldn't so some such than that
that's the their theirs them themselves then there there's these they they'd they'll they're
they've this those through to too under until up very was wasn't we we'd we'll we're we've
were weren't what what's when when's where where's which while who who's whom why why's with
won't would wouldn't you you'd you'll you're you've your yours yourself yourselves yeah yes
okay ok um uh oh well really actually basically literally kind sort lot lots thing things
stuff guess think thought know feel felt say said says go going goes went come want wants
wanted need needs needed love loved loves hate hated hates prefer must never wish rather
always enough great good bad much many way every someone something anything one two three
four five six seven eight nine ten us people person team teams time times day days week
weeks month months year years make makes made use used using still even already maybe
probably pretty quite honestly definitely absolutely completely totally super incredibly
extremely seriously genuinely constantly getting gonna wanna sure right
""".split())  # noqa: SIM905


# Concept normalisation: different surface words that refer to the same product
# concept. This is what lets "per-seat", "pricing" and "expensive" land in one
# topic without an LLM. Keys are canonical concept names (used in topic labels).
CONCEPTS: dict[str, list[str]] = {
    "pricing": ["price", "prices", "pricing", "priced", "cost", "costs", "costly",
                "expensive", "cheap", "cheaper", "pay", "paying", "paid", "seat", "seats",
                "per-seat", "billing", "bill", "invoice", "budget", "money", "dollars",
                "penny", "subscription", "overpriced", "pricey", "affordable", "fee", "fees",
                "spend", "license", "licenses", "licence"],
    "notifications": ["notification", "notifications", "notify", "notified", "alert",
                      "alerts", "alerting", "ping", "pings", "pinged", "digest", "badge",
                      "badges", "buzz", "buzzing", "reminder", "reminders"],
    "onboarding": ["onboarding", "onboard", "onboarded", "training", "trained",
                   "kickoff", "walkthrough", "tutorial", "tutorials", "implementation",
                   "rollout", "webinar"],
    "search": ["search", "searching", "searches", "lookup"],
    "performance": ["speed", "slow", "slowness", "sluggish", "lag", "laggy", "latency",
                    "load", "loading", "loads", "fast", "faster"],
    "reporting": ["report", "reports", "reporting", "dashboard", "dashboards",
                  "analytics", "metrics", "chart", "charts"],
    "permissions": ["permission", "permissions", "role", "roles", "access", "sso",
                    "audit", "admin", "admins"],
    "integrations": ["integration", "integrations", "integrate", "api", "webhook",
                     "webhooks", "zapier", "plugin", "plugins"],
    "mobile": ["mobile", "phone", "app", "ios", "android"],
    "support": ["support", "helpdesk", "csm", "account manager"],
    "ai suggestions": ["ai", "suggested", "suggestion", "suggestions", "auto-reply", "autoreply",
           "copilot", "generated"],
}


@dataclass
class Lexicon:
    """A bundle of word lists. Instances are cheap to copy and extend."""

    positive_phrases: dict[str, float] = field(default_factory=lambda: dict(POSITIVE_PHRASES))
    negative_phrases: dict[str, float] = field(default_factory=lambda: dict(NEGATIVE_PHRASES))
    positive_words: dict[str, float] = field(default_factory=lambda: dict(POSITIVE_WORDS))
    negative_words: dict[str, float] = field(default_factory=lambda: dict(NEGATIVE_WORDS))
    negators: set[str] = field(default_factory=lambda: set(NEGATORS))
    boosters: dict[str, float] = field(default_factory=lambda: dict(BOOSTERS))
    contrastives: set[str] = field(default_factory=lambda: set(CONTRASTIVES))
    claim_markers: set[str] = field(default_factory=lambda: set(CLAIM_MARKERS))
    interviewer_names: set[str] = field(default_factory=lambda: set(INTERVIEWER_NAMES))
    stopwords: set[str] = field(default_factory=lambda: set(STOPWORDS))
    concepts: dict[str, list[str]] = field(
        default_factory=lambda: {k: list(v) for k, v in CONCEPTS.items()}
    )

    def concept_index(self) -> dict[str, str]:
        """Map surface word -> canonical concept name."""
        index: dict[str, str] = {}
        for concept in sorted(self.concepts):
            for word in self.concepts[concept]:
                index.setdefault(word.lower(), concept)
        return index

    @classmethod
    def from_config(cls, path: str | Path | None) -> Lexicon:
        """Load a JSON config. Keys extend the defaults; ``"replace": true`` replaces.

        Example::

            {"positive_words": {"snappy": 1.0}, "concepts": {"exports": ["export", "csv"]},
             "stopwords": ["quillstack"], "interviewer_names": ["sam"]}
        """
        lex = cls()
        if path is None:
            return lex
        raw = Path(path).read_text(encoding="utf-8")
        if len(raw) > 1_000_000:
            raise ValueError("config file too large")
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("config must be a JSON object")
        replace = bool(data.get("replace", False))
        for key, value in data.items():
            if key == "replace":
                continue
            if not hasattr(lex, key):
                raise ValueError(f"unknown config key: {key}")
            current = getattr(lex, key)
            if isinstance(current, dict):
                if not isinstance(value, dict):
                    raise ValueError(f"config key {key} must be an object")
                if key == "concepts":
                    clean = {str(k): [str(w).lower() for w in v] for k, v in value.items()}
                else:
                    clean = {str(k).lower(): float(v) for k, v in value.items()}
                setattr(lex, key, clean if replace else {**current, **clean})
            else:
                if not isinstance(value, list):
                    raise ValueError(f"config key {key} must be a list")
                clean_set = {str(v).lower() for v in value}
                setattr(lex, key, clean_set if replace else current | clean_set)
        return lex
