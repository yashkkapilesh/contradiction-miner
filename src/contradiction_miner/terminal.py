"""Terminal summary: the finding in bold, then a small tug of war per tension (fits 80 columns).

Colour only when the stream is a TTY, ``NO_COLOR`` is unset and ``TERM`` is not ``dumb``.
Falls back to ASCII glyphs when the stream cannot encode the Unicode ones.
"""

from __future__ import annotations

import os
from typing import TextIO

from . import __version__
from .design import display_label, finding, ropes
from .pipeline import Result

WIDTH = 80
MAX_DOTS = 12  # per side
_SEG_ANSI = ["38;5;27", "38;5;202"]  # cobalt, orange (others: default ink)


def use_color(stream: TextIO) -> bool:
    if os.environ.get("NO_COLOR") or os.environ.get("TERM") == "dumb":
        return False
    return bool(getattr(stream, "isatty", lambda: False)())


def _glyphs(stream: TextIO) -> tuple[str, str]:
    enc = getattr(stream, "encoding", None) or "ascii"
    try:
        "●│".encode(enc)
    except (UnicodeEncodeError, LookupError):
        return "o", "|"
    return "●", "│"


def _fit(text: str, width: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= width else text[: width - 3].rstrip() + "..."


class _Style:
    def __init__(self, on: bool) -> None:
        self.on = on

    def __call__(self, text: str, code: str) -> str:
        return f"\x1b[{code}m{text}\x1b[0m" if self.on and text else text


def summary(result: Result, stream: TextIO, color: bool | None = None) -> str:
    """Multi-line summary for ``stream`` (colour decided from the stream unless given)."""
    st = _Style(use_color(stream) if color is None else color)
    dot, bar = _glyphs(stream)
    seg_code = {s: _SEG_ANSI[i] for i, s in enumerate(result.segments()) if i < len(_SEG_ANSI)}

    title = finding(result)
    n = str(len(result.tensions))
    if st.on:
        if result.tensions:
            title = title.replace(f" {n} ", f" \x1b[38;5;27m{n}\x1b[39m ", 1)
        title = f"\x1b[1m{title}\x1b[0m"
    lines = [
        "contradiction-miner " + __version__ + "  " + _fit(result.title, WIDTH - 22 - len(__version__)),
        "",
        title,
        _fit(f"{len(result.participants)} participants, {len(result.claims)} verified quotes, "
             f"{len(result.rejected)} unverifiable dropped, {len(result.consensus)} consensus topics", WIDTH),
    ]
    rs = ropes(result)
    if rs:
        max_n = max(max(len(r.against), len(r.for_)) for r in rs)
        scale = min(1.0, MAX_DOTS / max_n) if max_n else 1.0
        side_w = min(MAX_DOTS, max_n) + 3  # dots + space + 2-digit count

        def team(people: list[tuple[str, str]]) -> tuple[list[str], int]:
            k = len(people)
            count = k if scale == 1.0 else (max(1, round(k * scale)) if k else 0)
            shown = [people[i * k // count] for i in range(count)] if count else []
            return [st(dot, seg_code.get(seg, "")) for _, seg in shown], len(shown)

        lines += ["", f"  {'topic':<18}{'against':>{side_w}} {bar} {'for':<{side_w}} {'strength':>8}"]
        for r in rs:
            t = r.tension
            a_dots, a_len = team(r.against)
            f_dots, f_len = team(r.for_)
            a_txt = f"{len(r.against)} " + "".join(reversed(a_dots))  # centre outward, drawn leftward
            f_txt = "".join(f_dots) + f" {len(r.for_)}"
            a_pad = " " * max(0, side_w - (len(str(len(r.against))) + 1 + a_len))
            f_pad = " " * max(0, side_w - (len(str(len(r.for_))) + 1 + f_len))
            name = _fit(display_label(t.label), 17)
            lines.append(f"  {name:<18}{a_pad}{a_txt} {bar} {f_txt}{f_pad} {t.strength:>8.1f}")
            lines.append(st("    " + _fit(t.headline, WIDTH - 4), "2"))
        if seg_code and st.on:
            legend = "  ".join(f"{st(dot, code)} {s}" for s, code in seg_code.items())
            lines += ["", f"  {legend}   one dot is one participant"]
    return "\n".join(lines)
