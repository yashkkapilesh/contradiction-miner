"""The share card: a self-contained 1200x630 SVG tug of war (embedded font, no images, no links).

Layout: a cobalt band with the finding as the headline, then one rope per tension
(people against pull left, people for pull right, one dot per participant coloured
by segment), then the family footer lockup.
"""

from __future__ import annotations

from xml.sax.saxutils import escape

from .design import (
    COBALT,
    FAMILY,
    INK,
    INK_2,
    PAPER,
    REPO_URL,
    RULE,
    SANS,
    TOOL,
    display_label,
    finding,
    fit_text,
    font_face_css,
    ropes,
    segment_colors,
    text_width,
    truncate,
)
from .pipeline import Result

__all__ = ["H", "W", "segment_colors", "to_svg"]

W, H = 1200, 630
M = 64  # outer margin
MAX_ROWS = 4
ON_BAND = "#FFFFFF"
ON_BAND_2 = "#DCE3FF"


def _x(text: object) -> str:
    return escape(str(text), {'"': "&quot;", "'": "&#39;"})


def _text(x: float, y: float, s: str, size: int, fill: str = INK, weight: int = 400,
          anchor: str = "start", extra: str = "") -> str:
    a = f' text-anchor="{anchor}"' if anchor != "start" else ""
    return (f'<text x="{x:.0f}" y="{y:.0f}" font-size="{size}" font-weight="{weight}" fill="{fill}"{a}{extra}>'
            f"{_x(s)}</text>")


def to_svg(result: Result, max_rows: int = MAX_ROWS) -> str:
    colors = segment_colors(result)
    title = finding(result)
    inner = W - 2 * M

    # --- band: kicker + finding
    kicker = truncate(f"Tension map for {result.title}", inner, 22, 500)
    size, lines = fit_text(title, inner, (64, 60, 56, 52, 48), 2, 800)
    base = M + 20
    head_y = [base + round(size * 1.12) + i * round(size * 1.04) for i in range(len(lines))]
    band_h = head_y[-1] + 44

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
        f'role="img" aria-label="{_x(title)}. Tension map for {_x(result.title)}">',
        f"<title>{_x(title)}</title>",
        f"<defs><style>{font_face_css(mono=False)}</style></defs>",
        f'<rect width="{W}" height="{H}" fill="{PAPER}"/>',
        f'<rect width="{W}" height="{band_h}" fill="{COBALT}"/>',
        f'<g font-family="{_x(SANS)}">',
        _text(M, base, kicker, 22, ON_BAND_2, 500),
    ]
    for y, line in zip(head_y, lines, strict=True):
        parts.append(_text(M, y, line, size, ON_BAND, 800, extra=' letter-spacing="-1"'))

    # --- the picture: one rope per tension
    footer_y = H - M
    head_row = band_h + 42
    rows_top = head_row + 18
    rows_bottom = footer_y - 34
    shown = ropes(result, max_rows)
    x0, x1 = M + 264, W - M
    cx = (x0 + x1) // 2
    half = (x1 - x0) / 2
    gap, count_w = 10, 56

    # legend (left) and direction labels (centre)
    lx = M
    legend_end = cx - gap - text_width("against", 20) - 32
    legend_items = list(colors.items())
    for i, (seg, col) in enumerate(legend_items if shown else []):
        label = truncate(seg, 150, 20)
        need = 22 + text_width(label, 20) + 20
        rest = len(legend_items) - i - 1
        if lx + need > legend_end - (60 if rest else 0):
            parts.append(_text(lx, head_row, f"+{len(legend_items) - i}", 20, INK_2))
            break
        parts.append(f'<circle cx="{lx + 8}" cy="{head_row - 7}" r="8" fill="{col}"/>')
        parts.append(_text(lx + 22, head_row, label, 20, INK))
        lx += need

    if not shown:
        mid = (rows_top + rows_bottom) / 2 + 10
        parts.append(f'<line x1="{M}" y1="{mid:.0f}" x2="{x1}" y2="{mid:.0f}" stroke="{INK}" stroke-width="4" '
                     'stroke-linecap="round"/>')
        parts.append(f'<line x1="{cx}" y1="{mid - 40:.0f}" x2="{cx}" y2="{mid + 40:.0f}" stroke="{INK}" '
                     'stroke-width="2"/>')
        parts.append(_text(M, mid - 28, "No topic crossed the tension threshold", 28, INK, 700))
        nc = len(result.consensus)
        msg = (f"{nc} consensus {'topic' if nc == 1 else 'topics'}, {len(result.participants)} participants, "
               f"{len(result.claims)} verified quotes")
        parts.append(_text(M, mid + 44, truncate(msg, cx - M - 24, 20), 20, INK_2))
    else:
        parts.append(_text(cx - gap, head_row, "against", 20, INK_2, anchor="end"))
        parts.append(_text(cx + gap, head_row, "for", 20, INK_2))
        n = len(shown)
        row_h = min(80.0, (rows_bottom - rows_top) / n)
        max_n = max(max(len(r.against), len(r.for_)) for r in shown)
        run = half - gap - count_w
        step = run / max(max_n, 1)
        dot_r = max(2.0, min(17.0, (step - 8) / 2) if step >= 24 else step * 0.4)
        ring = 3 if step >= 24 else max(1.0, step * 0.12)
        parts.append(f'<line x1="{cx}" y1="{head_row + 8}" x2="{cx}" y2="{rows_top + n * row_h:.0f}" '
                     f'stroke="{INK}" stroke-width="2"/>')
        for i, r in enumerate(shown):
            t = r.tension
            top = rows_top + i * row_h
            mid = top + row_h / 2
            if i:
                parts.append(f'<line x1="{M}" y1="{top:.0f}" x2="{x1}" y2="{top:.0f}" stroke="{RULE}"/>')
            parts.append(_text(M, mid - 1, truncate(display_label(t.label), x0 - M - 24, 28, 800), 28, INK, 800))
            parts.append(_text(M, mid + 25, f"strength {t.strength:.0f}", 20, INK_2))
            # the rope is as long as each team: a diverging bar drawn as a rope
            reach_a = gap + (len(r.against) - 0.5) * step if r.against else 0
            reach_f = gap + (len(r.for_) - 0.5) * step if r.for_ else 0
            parts.append(f'<line x1="{cx - reach_a:.1f}" y1="{mid:.1f}" x2="{cx + reach_f:.1f}" y2="{mid:.1f}" '
                         f'stroke="{INK}" stroke-width="4"/>')
            for team, d, reach in ((r.against, -1, reach_a), (r.for_, 1, reach_f)):
                for k, (_, seg) in enumerate(team):
                    x = cx + d * (gap + step / 2 + k * step)
                    parts.append(f'<circle cx="{x:.1f}" cy="{mid:.1f}" r="{dot_r:.1f}" '
                                 f'fill="{colors.get(seg, INK_2)}" stroke="{PAPER}" stroke-width="{ring:.1f}"/>')
                parts.append(_text(cx + d * (reach + (dot_r if team else 0) + 12), mid + 10, str(len(team)), 28,
                                   INK, 800,
                                   anchor="start" if d > 0 else "end",
                                   extra=' font-variant-numeric="tabular-nums"'))
        if len(result.tensions) > n:
            more = len(result.tensions) - n
            parts.append(_text(x1, head_row, f"+{more} more in the report", 20, INK_2, anchor="end"))

    # --- footer lockup
    tool_w = text_width(TOOL, 20, 700)
    fam_w = text_width(FAMILY, 20)
    parts.append(_text(M, footer_y, TOOL, 20, INK, 700))
    parts.append(_text(M + tool_w + 20, footer_y, FAMILY, 20, INK_2))
    parts.append(_text(M + tool_w + fam_w + 40, footer_y, REPO_URL, 20, INK_2))
    parts.append("</g></svg>")
    return "\n".join(parts) + "\n"
