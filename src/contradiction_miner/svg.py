"""The shareable "tension map" card: a self-contained 1200x630 SVG (no fonts, no images)."""

from __future__ import annotations

from xml.sax.saxutils import escape

from .pipeline import Result

W, H = 1200, 630
PALETTE = ["#2563eb", "#ea580c", "#059669", "#9333ea", "#db2777", "#0891b2", "#ca8a04", "#4b5563"]
FONT = "system-ui, -apple-system, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"


def _x(text: object) -> str:
    return escape(str(text), {'"': "&quot;", "'": "&#39;"})


def _trunc(text: str, n: int) -> str:
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def segment_colors(result: Result) -> dict[str, str]:
    return {seg: PALETTE[i % len(PALETTE)] for i, seg in enumerate(result.segments())}


def to_svg(result: Result, max_rows: int = 5) -> str:
    colors = segment_colors(result)
    rows = result.tensions[:max_rows]
    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
        f'role="img" aria-label="Tension map: {_x(result.title)}">',
        f'<title>Tension map: {_x(result.title)}</title>',
        f'<rect width="{W}" height="{H}" rx="24" fill="#fbfaf7"/>',
        f'<g font-family="{_x(FONT)}">',
        '<text x="56" y="78" font-size="40" font-weight="800" fill="#111827">Tension map</text>',
        f'<text x="56" y="114" font-size="22" fill="#4b5563">{_x(_trunc(result.title, 70))}</text>',
        f'<text x="{W - 56}" y="78" font-size="20" text-anchor="end" fill="#6b7280">'
        f'{len(result.tensions)} tensions · {len(result.consensus)} consensus</text>',
        f'<text x="{W - 56}" y="106" font-size="16" text-anchor="end" fill="#6b7280">'
        f'{len(result.participants)} participants · {len(result.claims)} verified quotes</text>',
    ]
    # legend
    lx = 56
    for seg, col in colors.items():
        parts.append(f'<rect x="{lx}" y="140" width="16" height="16" rx="4" fill="{col}"/>')
        parts.append(f'<text x="{lx + 24}" y="154" font-size="16" fill="#374151">{_x(_trunc(seg, 22))}</text>')
        lx += 40 + 9 * min(len(seg), 22)
    cx = 760  # centre axis of the diverging bars
    half = 300
    top = 190
    row_h = 78
    parts.append(f'<text x="{cx - 10}" y="{top - 8}" font-size="14" text-anchor="end" fill="#9ca3af">'
                 '← against</text>')
    parts.append(f'<text x="{cx + 10}" y="{top - 8}" font-size="14" fill="#9ca3af">for →</text>')
    if not rows:
        parts.append(f'<text x="56" y="{top + 60}" font-size="24" fill="#6b7280">'
                     'No tensions above the threshold - see consensus in the report.</text>')
    max_n = max([max(len(t.side_for.participants), len(t.side_against.participants)) for t in rows] + [1])
    unit = half / max_n
    for i, t in enumerate(rows):
        y = top + i * row_h
        parts.append(f'<rect x="40" y="{y}" width="{W - 80}" height="{row_h - 12}" rx="14" '
                     f'fill="{"#ffffff" if i % 2 == 0 else "#f5f3ee"}"/>')
        parts.append(f'<text x="60" y="{y + 30}" font-size="24" font-weight="700" fill="#111827">'
                     f'{_x(_trunc(t.label, 26))}</text>')
        seg_pair = " vs ".join(dict.fromkeys(list(t.side_for.segments) + list(t.side_against.segments)))
        parts.append(f'<text x="60" y="{y + 54}" font-size="15" fill="#6b7280">'
                     f'{_x(_trunc(seg_pair, 40))} · strength {t.strength:.0f}</text>')
        bar_y, bar_h = y + 16, 34
        # against grows left, for grows right; stacked by segment colour
        for side, direction in ((t.side_against, -1), (t.side_for, 1)):
            offset = 0.0
            for seg, n in side.segments.items():
                w = n * unit
                x = cx + offset if direction > 0 else cx - offset - w
                parts.append(f'<rect x="{x:.1f}" y="{bar_y}" width="{max(w - 2, 1):.1f}" height="{bar_h}" '
                             f'rx="6" fill="{colors.get(seg, "#9ca3af")}" '
                             f'opacity="{0.95 if direction > 0 else 0.7}"/>')
                offset += w
            total = len(side.participants)
            tx = cx + offset + 8 if direction > 0 else cx - offset - 8
            anchor = "start" if direction > 0 else "end"
            parts.append(f'<text x="{tx:.1f}" y="{bar_y + 23}" font-size="16" text-anchor="{anchor}" '
                         f'fill="#374151">{total}</text>')
        parts.append(f'<line x1="{cx}" y1="{y + 8}" x2="{cx}" y2="{y + row_h - 20}" stroke="#111827" '
                     'stroke-width="2"/>')
    parts.append(f'<text x="56" y="{H - 30}" font-size="15" fill="#9ca3af">Every quote verified verbatim '
                 'against its source · generated locally by contradiction-miner</text>')
    parts.append("</g></svg>")
    return "\n".join(parts) + "\n"
