"""Shared visual language for every surface (HTML viewer, SVG card, terminal).

The signature picture of contradiction-miner is a tug of war: one rope per topic,
the people *against* pulling left, the people *for* pulling right, one dot per
participant coloured by segment. Everything here is deterministic and stdlib-only.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
from functools import cache
from importlib import resources

from .models import Side, Tension
from .pipeline import Result

TOOL = "contradiction-miner"
REPO_URL = "github.com/yashkkapilesh/contradiction-miner"
FAMILY = "Part of the PM tools family"

COBALT = "#2448F5"
ORANGE = "#FF6B1A"
INK = "#111111"
INK_2 = "#555555"
RULE = "#E4E4E4"
PAPER = "#FFFFFF"

# Segment colours: the two working colours first, then neutrals and tints.
PALETTE = [COBALT, ORANGE, INK, "#8A8A8A", "#97A8FF", "#FFB58C"]

SANS = '"Schibsted Grotesk", ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif'
MONO = '"JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace'

# Advance widths (1/1000 em) of Schibsted Grotesk for ASCII 32..126 at weight 400 and 800,
# measured from the bundled font. Used to fit text into the SVG card without a renderer.
_W400 = [254, 240, 353, 654, 564, 850, 686, 199, 309, 309, 443, 635, 265, 488, 280, 444, 611, 343, 572, 576,
         584, 580, 595, 531, 579, 594, 280, 268, 635, 635, 635, 529, 885, 700, 645, 703, 697, 585, 561, 718,
         720, 354, 536, 660, 545, 868, 729, 770, 615, 770, 633, 613, 644, 673, 678, 935, 652, 623, 595, 310,
         444, 310, 635, 500, 500, 551, 589, 551, 589, 573, 341, 555, 567, 242, 272, 552, 262, 873, 581, 597,
         590, 590, 401, 513, 340, 581, 554, 812, 559, 548, 504, 327, 239, 327, 635]
_W800 = [192, 297, 418, 746, 614, 936, 699, 230, 364, 364, 392, 635, 304, 454, 314, 494, 640, 429, 606, 614,
         645, 631, 624, 583, 626, 626, 314, 307, 635, 635, 635, 578, 937, 754, 693, 723, 752, 614, 594, 735,
         767, 456, 610, 753, 593, 962, 783, 767, 695, 767, 712, 663, 707, 736, 729, 1038, 769, 673, 650, 383,
         494, 383, 635, 500, 500, 614, 644, 595, 643, 606, 381, 588, 618, 301, 315, 630, 312, 929, 632, 617,
         644, 644, 481, 557, 396, 632, 625, 908, 626, 634, 558, 373, 287, 373, 635]
_WIDE = 720  # anything outside ASCII: assume a wide glyph so we never overflow


# ---------------------------------------------------------------- fonts


@cache
def _font_b64(name: str) -> str:
    data = resources.files(__package__).joinpath("assets", "fonts", name).read_bytes()
    return base64.b64encode(data).decode("ascii")


def font_face_css(mono: bool = True) -> str:
    """``@font-face`` rules with the bundled WOFF2 files as data URIs (CSP: ``font-src data:``)."""
    css = ('@font-face{font-family:"Schibsted Grotesk";font-style:normal;font-weight:400 900;font-display:swap;'
           f'src:url(data:font/woff2;base64,{_font_b64("schibsted-grotesk.woff2")}) format("woff2")}}')
    if mono:
        css += ('@font-face{font-family:"JetBrains Mono";font-style:normal;font-weight:400 700;font-display:swap;'
                f'src:url(data:font/woff2;base64,{_font_b64("jetbrains-mono.woff2")}) format("woff2")}}')
    return css


# ---------------------------------------------------------------- text fitting


def text_width(text: str, size: float, weight: int = 400) -> float:
    """Estimated rendered width in px of ``text`` set in Schibsted Grotesk."""
    table = _W800 if weight >= 600 else _W400
    units = 0
    for ch in text:
        o = ord(ch)
        units += table[o - 32] if 32 <= o <= 126 else _WIDE
    return units * size / 1000 * 1.02  # 2% safety margin


def truncate(text: str, max_width: float, size: float, weight: int = 400) -> str:
    """Cut ``text`` with an ellipsis so it fits ``max_width``."""
    text = " ".join(text.split())
    if text_width(text, size, weight) <= max_width:
        return text
    lo, hi = 0, len(text)
    while lo < hi:  # longest prefix that fits together with the ellipsis
        mid = (lo + hi + 1) // 2
        if text_width(text[:mid].rstrip() + "…", size, weight) <= max_width:
            lo = mid
        else:
            hi = mid - 1
    return (text[:lo].rstrip() + "…") if lo else "…"


def wrap(text: str, max_width: float, size: float, weight: int = 400) -> list[str]:
    """Greedy word wrap (a single over-long word is truncated)."""
    lines: list[str] = []
    cur = ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if text_width(trial, size, weight) <= max_width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return [truncate(line, max_width, size, weight) for line in lines]


def fit_text(text: str, max_width: float, sizes: tuple[float, ...], max_lines: int,
             weight: int = 800) -> tuple[float, list[str]]:
    """Largest size from ``sizes`` (descending) at which ``text`` wraps into ``max_lines``.

    If even the smallest size needs more lines, the last kept line ends with an ellipsis.
    """
    text = " ".join(text.split())
    for size in sizes:
        lines = wrap(text, max_width, size, weight)
        if len(lines) <= max_lines:
            return size, lines
    size = sizes[-1]
    lines = wrap(text, max_width, size, weight)
    kept = lines[:max_lines]
    kept[-1] = truncate(" ".join([kept[-1], *lines[max_lines:]]), max_width, size, weight)
    return size, kept


# ---------------------------------------------------------------- words

_ACRONYMS = {"ai", "api", "apis", "sso", "ui", "ux", "sla", "slas", "csv", "crm", "smb", "saas", "faq", "id"}


def display_label(label: str) -> str:
    """Sentence case for display only ("ai suggestions" -> "AI suggestions"); the data keeps its label."""
    words = [w.upper() if w.lower() in _ACRONYMS else w for w in label.split(" ")]
    if words and words[0] and words[0] == words[0].lower():
        words[0] = words[0][0].upper() + words[0][1:]
    return " ".join(words)


def finding(result: Result) -> str:
    """The report's title: the finding, in plain words."""
    n = len(result.tensions)
    if n == 0:
        return "No tensions: your research pulls one way"
    return f"Your research splits on {n} topic{'s' if n != 1 else ''}"


def context_line(result: Result) -> str:
    """One sentence of context under the finding."""
    if result.tensions:
        t = result.tensions[0]
        return f"Strongest pull: {display_label(t.label)}. {t.headline}."
    if result.consensus:
        return f"{len(result.consensus)} topic{'s' if len(result.consensus) != 1 else ''} reached consensus."
    return "Not enough opinions on any one topic to call a tension or a consensus."


def plural(n: int, word: str, many: str | None = None) -> str:
    return word if n == 1 else (many or word + "s")


def key_figures(result: Result) -> list[tuple[int, str]]:
    n_t, n_c = len(result.tensions), len(result.consensus)
    n_p, n_q, n_r = len(result.participants), len(result.claims), len(result.rejected)
    return [
        (n_t, plural(n_t, "tension")),
        (n_c, plural(n_c, "consensus topic")),
        (n_p, plural(n_p, "participant")),
        (n_q, plural(n_q, "verified quote")),
        (n_r, "unverifiable, dropped"),
    ]


# ---------------------------------------------------------------- the rope


def segment_colors(result: Result) -> dict[str, str]:
    return {seg: PALETTE[i % len(PALETTE)] for i, seg in enumerate(result.segments())}


@dataclass
class Rope:
    """One topic's tug of war, ready to draw."""

    tension: Tension
    against: list[tuple[str, str]]  # (participant, segment), centre outward
    for_: list[tuple[str, str]]


def _team(side: Side, participants: dict[str, str], order: list[str]) -> list[tuple[str, str]]:
    people = [(p, participants.get(p, "")) for p in side.participants]
    rank = {s: i for i, s in enumerate(order)}
    return sorted(people, key=lambda ps: (rank.get(ps[1], len(rank)), ps[0]))


def ropes(result: Result, limit: int | None = None) -> list[Rope]:
    order = list(result.segments())
    out: list[Rope] = []
    for t in result.tensions[:limit]:
        a = _team(t.side_against, result.participants, order)
        f = _team(t.side_for, result.participants, order)
        out.append(Rope(t, a, f))
    return out
