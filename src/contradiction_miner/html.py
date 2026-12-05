"""Self-contained interactive HTML viewer (no server, no network, strict CSP).

All data is embedded as JSON in a ``<script type="application/json">`` block and
rendered with ``textContent`` only, so user-derived text can never become markup.
"""

from __future__ import annotations

import json
from html import escape

from .pipeline import Result
from .report import LLM_TAG, badge_markdown
from .svg import segment_colors, to_svg

CSP = ("default-src 'none'; style-src 'unsafe-inline'; img-src data:; "
       "script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'")


def _json_for_script(data: object) -> str:
    raw = json.dumps(data, ensure_ascii=False, sort_keys=False)
    return raw.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e") \
              .replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


STYLE = """
:root{--ink:#111827;--muted:#6b7280;--line:#e5e7eb;--bg:#fbfaf7;--card:#fff;--for:#059669;--against:#dc2626}
*{box-sizing:border-box}body{margin:0;font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;color:var(--ink);background:var(--bg)}
header{padding:28px 32px 8px}h1{margin:0 0 4px;font-size:28px}.sub{color:var(--muted)}
.wrap{display:grid;grid-template-columns:minmax(0,1fr) 420px;gap:24px;padding:16px 32px 48px}
@media (max-width:1000px){.wrap{grid-template-columns:1fr}}
.map svg{width:100%;height:auto;border-radius:16px;border:1px solid var(--line)}
.filters{display:flex;flex-wrap:wrap;gap:10px;margin:16px 0}
select,input{font:inherit;padding:6px 10px;border:1px solid var(--line);border-radius:8px;background:#fff}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 18px;margin:0 0 14px}
.card h3{margin:0 0 4px;font-size:18px}.strength{float:right;font-weight:700;color:#b45309}
.headline{font-weight:600;margin:4px 0 10px}.llm{display:inline-block;font-size:12px;background:#ede9fe;color:#5b21b6;border-radius:6px;padding:1px 6px;margin-left:6px}
.sides{display:grid;grid-template-columns:1fr 1fr;gap:12px}@media (max-width:700px){.sides{grid-template-columns:1fr}}
.side h4{margin:0 0 6px;font-size:14px}.side.for h4{color:var(--for)}.side.against h4{color:var(--against)}
.quote{display:block;width:100%;text-align:left;border:1px solid var(--line);border-left:4px solid #9ca3af;background:#fff;border-radius:8px;padding:8px 10px;margin:0 0 8px;cursor:pointer;font:inherit}
.quote:hover,.quote:focus{background:#f9fafb;outline:2px solid #c7d2fe}.quote small{display:block;color:var(--muted);margin-top:4px}
table{border-collapse:collapse;font-size:13px;margin:6px 0 10px}td,th{border:1px solid var(--line);padding:3px 8px;text-align:right}td:first-child,th:first-child{text-align:left}
.score{color:var(--muted);font-size:12px}
aside{position:sticky;top:12px;align-self:start}.panel{background:#fff;border:1px solid var(--line);border-radius:14px;padding:16px}
.src{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:13px;white-space:pre-wrap;word-break:break-word}
.src .ln{color:#9ca3af;display:inline-block;min-width:3em}.src .hit{background:#fef3c7;display:block}
.chip{display:inline-block;border-radius:999px;padding:1px 8px;font-size:12px;color:#fff;margin-right:4px}
h2{font-size:20px;margin:22px 0 10px}footer{color:var(--muted);padding:0 32px 32px;font-size:13px}
.hidden{display:none}
"""

SCRIPT = r"""
(function(){
  const data = JSON.parse(document.getElementById('cm-data').textContent);
  const colors = JSON.parse(document.getElementById('cm-colors').textContent);
  const claims = {}; data.claims.forEach(c => { claims[c.id] = c; });
  const topics = {}; data.topics.forEach(t => { topics[t.id] = t; });
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; };
  const segSel = document.getElementById('f-seg'), topSel = document.getElementById('f-topic'), q = document.getElementById('f-q');
  Object.keys(data.summary.segments).forEach(s => segSel.appendChild(new Option(s, s)));
  data.topics.forEach(t => topSel.appendChild(new Option(t.label + (t.llm_label ? ' (' + t.llm_label + ')' : ''), t.id)));
  const panel = document.getElementById('panel');
  function show(c){
    panel.textContent = '';
    panel.appendChild(el('h3', '', c.participant + ' \u00b7 ' + c.segment));
    panel.appendChild(el('div', 'sub', c.line_ref + (c.origin === 'llm' ? ' \u00b7 picked by LLM, verified' : ' \u00b7 verified verbatim')));
    const attrs = Object.entries(c.attrs || {}).filter(([k]) => k !== 'segment').map(([k, v]) => k + ': ' + v).join(' \u00b7 ');
    if (attrs) panel.appendChild(el('div', 'sub', attrs));
    panel.appendChild(el('blockquote', '', '\u201c' + c.quote + '\u201d'));
    const src = el('div', 'src');
    (c.context || []).forEach(row => {
      const line = el('span', c.lines.indexOf(row.line) >= 0 ? 'hit' : '');
      line.appendChild(el('span', 'ln', String(row.line)));
      line.appendChild(document.createTextNode(row.text));
      src.appendChild(line);
      if (line.className !== 'hit') src.appendChild(document.createTextNode('\n'));
    });
    panel.appendChild(el('h4', '', 'Source context'));
    panel.appendChild(src);
  }
  function quoteBtn(id, stance){
    const c = claims[id]; if (!c) return null;
    const b = el('button', 'quote'); b.type = 'button';
    b.style.borderLeftColor = colors[c.segment] || '#9ca3af';
    b.appendChild(document.createTextNode('\u201c' + c.quote + '\u201d'));
    const meta = el('small', '', c.participant + ' (' + c.segment + ') \u00b7 ' + c.line_ref + (c.origin === 'llm' ? ' \u00b7 LLM pick' : ''));
    b.appendChild(meta);
    b.dataset.segment = c.segment; b.dataset.text = c.quote.toLowerCase();
    b.addEventListener('click', () => show(c));
    return b;
  }
  function chips(segs){ const d = el('div'); Object.entries(segs).forEach(([s, n]) => { const ch = el('span', 'chip', s + ' ' + n); ch.style.background = colors[s] || '#6b7280'; d.appendChild(ch); }); return d; }
  const tl = document.getElementById('tensions'), cl = document.getElementById('consensus');
  data.tensions.forEach((t, i) => {
    const card = el('div', 'card'); card.dataset.topic = t.topic_id;
    card.dataset.segments = Object.keys(t.segment_breakdown).join('|');
    card.appendChild(el('span', 'strength', 'strength ' + Math.round(t.strength)));
    const h = el('h3', '', (i + 1) + '. ' + t.label); if (t.llm_label) h.appendChild(el('span', 'llm', 'LLM-generated label: ' + t.llm_label)); card.appendChild(h);
    card.appendChild(el('div', 'headline', t.headline));
    if (t.llm_summary) { const s = el('div', ''); s.appendChild(el('span', 'llm', 'LLM-generated')); s.appendChild(document.createTextNode(' ' + t.llm_summary)); card.appendChild(s); }
    const table = el('table'); const hr = el('tr'); ['Segment', 'For', 'Against', 'Mixed'].forEach(x => hr.appendChild(el('th', '', x))); table.appendChild(hr);
    Object.entries(t.segment_breakdown).forEach(([s, r]) => { const tr = el('tr'); [s, r.for, r.against, r.mixed].forEach(x => tr.appendChild(el('td', '', String(x)))); table.appendChild(tr); });
    card.appendChild(table);
    const sides = el('div', 'sides');
    [['for', 'For', t.side_for], ['against', 'Against', t.side_against]].forEach(([cls, name, side]) => {
      const col = el('div', 'side ' + cls); col.appendChild(el('h4', '', name + ' (' + side.participants.length + ')'));
      col.appendChild(chips(side.segments));
      side.quotes.forEach(id => { const b = quoteBtn(id); if (b) col.appendChild(b); });
      sides.appendChild(col);
    });
    card.appendChild(sides);
    if (t.mixed_participants.length) card.appendChild(el('div', 'score', 'Said both (within-person contradiction): ' + t.mixed_participants.join(', ')));
    card.appendChild(el('div', 'score', 'balance ' + t.balance + ' \u00d7 coverage ' + t.coverage + ' \u00d7 (0.5 + 0.5 \u00d7 separation ' + t.separation + ') \u00d7 100 = ' + t.strength));
    tl.appendChild(card);
  });
  if (!data.tensions.length) tl.appendChild(el('p', 'sub', 'No tensions met the strength threshold.'));
  data.consensus.forEach(c => {
    const card = el('div', 'card'); card.dataset.topic = c.topic_id; card.dataset.segments = Object.keys(c.segments).join('|');
    const h = el('h3', '', c.label + ' \u2014 ' + (c.stance > 0 ? 'positive' : 'negative') + ', ' + Math.round(c.agreement * 100) + '% agree');
    if (c.llm_label) h.appendChild(el('span', 'llm', 'LLM-generated label: ' + c.llm_label)); card.appendChild(h);
    card.appendChild(el('div', 'headline', c.headline)); card.appendChild(chips(c.segments));
    c.quotes.forEach(id => { const b = quoteBtn(id); if (b) card.appendChild(b); });
    cl.appendChild(card);
  });
  if (!data.consensus.length) cl.appendChild(el('p', 'sub', 'No topic reached the consensus threshold.'));
  function apply(){
    const seg = segSel.value, top = topSel.value, text = q.value.trim().toLowerCase();
    document.querySelectorAll('.card').forEach(card => {
      const okTopic = !top || card.dataset.topic === top;
      const okSeg = !seg || card.dataset.segments.split('|').indexOf(seg) >= 0;
      let anyQuote = false;
      card.querySelectorAll('.quote').forEach(b => {
        const ok = (!seg || b.dataset.segment === seg) && (!text || b.dataset.text.indexOf(text) >= 0);
        b.classList.toggle('hidden', !ok); anyQuote = anyQuote || ok;
      });
      card.classList.toggle('hidden', !(okTopic && okSeg && (anyQuote || !text)));
    });
  }
  [segSel, topSel].forEach(s => s.addEventListener('change', apply)); q.addEventListener('input', apply);
  const first = data.tensions.length ? claims[data.tensions[0].side_for.quotes[0]] : null; if (first) show(first);
})();
"""


def to_html(result: Result) -> str:
    data = result.to_dict()
    s = data["summary"]
    assert isinstance(s, dict)
    seg_text = ", ".join(f"{k} ({v})" for k, v in result.segments().items())
    llm_note = ""
    if result.llm.get("used"):
        llm_note = (f'<p class="sub"><span class="llm">{LLM_TAG}</span> labels and phrasing were written '
                    "by a model you opted into. Every quote, including model picks, was verified verbatim.</p>")
    title = escape(result.title)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<title>Tension map: {title}</title>
<style>{STYLE}</style>
</head>
<body>
<header>
<h1>Tension map: {title}</h1>
<div class="sub">{s['tensions']} tensions · {s['consensus']} consensus topics · {s['sources']} sources ·
{s['participants']} participants ({escape(seg_text)}) · {s['claims_verified']} verified quotes ·
{s['claims_rejected']} unverifiable dropped</div>
{llm_note}
</header>
<div class="wrap">
<main>
<div class="map">{to_svg(result)}</div>
<div class="filters">
<label>Segment <select id="f-seg"><option value="">All segments</option></select></label>
<label>Topic <select id="f-topic"><option value="">All topics</option></select></label>
<label>Search quotes <input id="f-q" type="search" placeholder="e.g. seat"></label>
</div>
<h2>Tensions</h2>
<section id="tensions"></section>
<h2>Consensus</h2>
<section id="consensus"></section>
</main>
<aside><div class="panel" id="panel"><p class="sub">Click any quote to see its source and line.</p></div></aside>
</div>
<footer>Generated locally by contradiction-miner {escape(str(data['version']))}. No data left this machine
unless you opted into an LLM. Badge: <code>{escape(badge_markdown(result))}</code></footer>
<script type="application/json" id="cm-data">{_json_for_script(data)}</script>
<script type="application/json" id="cm-colors">{_json_for_script(segment_colors(result))}</script>
<script>{SCRIPT}</script>
</body>
</html>
"""
