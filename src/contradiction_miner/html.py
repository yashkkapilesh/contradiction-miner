"""Self-contained interactive HTML viewer (no server, no network, strict CSP).

Everything is rendered server-side with ``html.escape``; the script only toggles
visibility and fills the source panel with ``textContent`` from a JSON block, so
user-derived text can never become markup.
"""

from __future__ import annotations

import json
from html import escape

from .design import (
    FAMILY,
    MONO,
    REPO_URL,
    SANS,
    TOOL,
    Rope,
    context_line,
    display_label,
    finding,
    font_face_css,
    key_figures,
    plural,
    ropes,
)
from .models import Claim, Side
from .pipeline import Result
from .presentation import enhance_report
from .report import LLM_TAG, badge_markdown

CSP = (
    "default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src data:; "
    "script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"
)

N_SEG_COLOURS = 6


def _e(text: object) -> str:
    return escape(str(text), quote=True)


def _json_for_script(data: object) -> str:
    raw = json.dumps(data, ensure_ascii=False, sort_keys=False)
    return (
        raw.replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def segment_vars(result: Result) -> dict[str, str]:
    """Segment -> CSS colour variable (the palette is defined per theme in the stylesheet)."""
    return {seg: f"var(--s{i % N_SEG_COLOURS})" for i, seg in enumerate(result.segments())}


STYLE = """
:root{--paper:#fff;--ink:#111;--ink2:#555;--rule:#e4e4e4;--band:#2448F5;--on-band:#fff;--on-band2:#dce3ff;
--band-rule:rgba(255,255,255,.45);--tint:#eef1fe;--tint2:#f6f7ff;--hit:#ffe5d6;--focus:#2448F5;--surface:#fafafa;
--s0:#2448F5;--s1:#FF6B1A;--s2:#111;--s3:#8a8a8a;--s4:#97a8ff;--s5:#ffb58c;color-scheme:light}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]){--paper:#121212;--ink:#f2f2f2;--ink2:#b3b3b3;
--rule:#2e2e2e;--band:#1f3bd6;--tint:#1c2240;--tint2:#171b2e;--hit:#4a2a17;--focus:#8fa2ff;--surface:#1a1a1a;
--s0:#5873ff;--s1:#ff7a33;--s2:#f2f2f2;--s3:#8a8a8a;--s4:#97a8ff;--s5:#ffb58c;color-scheme:dark}}
:root[data-theme=dark]{--paper:#121212;--ink:#f2f2f2;--ink2:#b3b3b3;--rule:#2e2e2e;--band:#1f3bd6;--tint:#1c2240;
--tint2:#171b2e;--hit:#4a2a17;--focus:#8fa2ff;--surface:#1a1a1a;--s0:#5873ff;--s1:#ff7a33;--s2:#f2f2f2;--s3:#8a8a8a;
--s4:#97a8ff;--s5:#ffb58c;color-scheme:dark}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--paper);color:var(--ink);font:400 16px/1.55 var(--sans);font-feature-settings:"ss01" 0}
.wrap{max-width:calc(1120px + 2 * max(5vw,16px));margin:0 auto;padding:0 max(5vw,16px)}
h1,h2,h3,h4,p{margin:0}
:focus-visible{outline:3px solid var(--focus);outline-offset:2px}
.num{font-variant-numeric:tabular-nums}
code,.mono{font-family:var(--mono);font-size:13px}
.small{font-size:13px;color:var(--ink2)}
/* band */
.band{background:var(--band);color:var(--on-band)}
.band .wrap{padding-top:32px;padding-bottom:36px}
.kicker{color:var(--on-band2);margin-bottom:8px}
h1{font-size:48px;font-weight:800;line-height:1.05;letter-spacing:-.02em;max-width:30ch;text-wrap:balance}
.lede{margin-top:16px;max-width:70ch;color:var(--on-band)}
.figs{display:flex;flex-wrap:wrap;gap:16px 0;margin:32px 0 0;padding:0}
.figs div{display:flex;flex-direction:column-reverse;padding:0 32px;border-left:1px solid var(--band-rule);min-width:0}
.figs div:first-child{padding-left:0;border-left:0}
.figs dd{margin:0;font-size:48px;font-weight:800;line-height:1;letter-spacing:-.02em;font-variant-numeric:tabular-nums}
.figs dt{font-size:13px;color:var(--on-band2);margin-top:8px}
.band .llm-note{margin-top:24px;color:var(--on-band2);font-size:13px}
/* tug of war */
.map{padding:40px 0 8px}
.map-head{display:flex;flex-wrap:wrap;align-items:baseline;justify-content:space-between;gap:8px 24px;margin-bottom:16px}
h2{font-size:24px;font-weight:700;line-height:1.25;letter-spacing:-.01em}
.legend{display:flex;flex-wrap:wrap;gap:4px 16px;margin:0;padding:0;list-style:none;font-size:13px;color:var(--ink2)}
.legend li{display:flex;align-items:center;gap:6px}
.sw{display:inline-block;width:10px;height:10px;border-radius:50%;background:var(--c);flex:none}
.ropes{list-style:none;margin:0;padding:0}
.rhead,.rope-row{display:grid;grid-template-columns:minmax(150px,240px) minmax(0,1fr);column-gap:24px;align-items:center}
.rhead{font-size:13px;color:var(--ink2);padding:0 12px 4px}
.rhead .dir{display:grid;grid-template-columns:1fr 1fr}
.rhead .dir span:first-child{text-align:right;padding-right:16px}.rhead .dir span:last-child{padding-left:16px}
.ropes li{border-top:1px solid var(--rule)}.ropes li:last-child{border-bottom:1px solid var(--rule)}
.rope-row{width:100%;min-height:72px;padding:8px 12px;border:0;background:transparent;color:inherit;font:inherit;text-align:left;cursor:pointer}
.rope-row:hover{background:var(--tint2)}
.rope-row[aria-pressed=true]{background:var(--tint)}
.rope-row:active{background:var(--tint)}
.rname{display:block;font-size:24px;font-weight:700;line-height:1.15;overflow-wrap:anywhere}
.rstr{display:block;font-size:13px;color:var(--ink2)}
.rope-row[aria-pressed=true] .rname{text-decoration:underline;text-decoration-thickness:2px;text-underline-offset:4px}
.rope{position:relative;display:grid;grid-template-columns:1fr 1fr;align-items:center;min-height:56px;container-type:inline-size}
.rope::after{content:"";position:absolute;left:calc(50% - 1px);top:-8px;bottom:-8px;width:2px;background:var(--ink)}
.team{display:flex;align-items:center;gap:10px;min-width:0;--slot:calc((50cqw - 48px) / var(--n));--dd:min(32px,calc(var(--slot) * .74))}
.team.against{flex-direction:row-reverse;justify-content:flex-start}
.run{position:relative;display:flex;align-items:center}
.team.for .run{padding-left:6px}.team.against .run{flex-direction:row-reverse;padding-right:6px}
.run::before{content:"";position:absolute;top:calc(50% - 2px);height:4px;background:var(--ink)}
.team.for .run::before{left:0;right:calc(var(--slot) / 2)}.team.against .run::before{right:0;left:calc(var(--slot) / 2)}
.dot{position:relative;display:block;flex:none;width:20px;height:20px;width:var(--slot);height:var(--dd)}
.dot::before{content:"";position:absolute;left:50%;top:0;width:var(--dd);height:var(--dd);transform:translateX(-50%);
border-radius:50%;background:var(--c);box-shadow:0 0 0 3px var(--paper)}
.team.for .cnt{margin-left:calc((var(--dd) - var(--slot)) / 2)}.team.against .cnt{margin-right:calc((var(--dd) - var(--slot)) / 2)}
.cnt{font-size:24px;font-weight:800;font-variant-numeric:tabular-nums;line-height:1}
/* controls */
.controls{display:flex;flex-wrap:wrap;align-items:flex-end;gap:16px;margin:40px 0 8px;padding:24px 0;border-top:1px solid var(--rule)}
.field{display:flex;flex-direction:column;gap:4px;min-width:0;font-size:13px;color:var(--ink2)}
.field.grow{flex:1 1 220px}
select,input[type=search]{font:inherit;font-size:16px;color:var(--ink);background:var(--paper);min-height:44px;padding:8px 12px;
border:1px solid #8a8a8a;border-radius:6px;min-width:0;max-width:100%}
select:hover,input[type=search]:hover{border-color:var(--ink)}
.btn{font:inherit;font-size:16px;min-height:44px;padding:8px 16px;border:1px solid var(--ink);border-radius:6px;background:var(--paper);color:var(--ink);cursor:pointer}
.btn:hover{background:var(--tint2)}.btn:active{background:var(--tint)}
.status{font-size:13px;color:var(--ink2);margin-bottom:8px;min-height:20px}
/* list + panel */
.split{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,400px);gap:48px;align-items:start;padding-bottom:56px}
.list{min-width:0}
.list>h2{margin:24px 0 0}
.list>h2:first-child{margin-top:8px}
.item{padding:24px 0;border-bottom:1px solid var(--rule)}
.item:last-of-type{border-bottom:0}
.i-head{display:flex;align-items:baseline;justify-content:space-between;gap:16px}
.i-head h3{font-size:24px;font-weight:700;line-height:1.2;overflow-wrap:anywhere}
.i-head h3:focus{outline:none}.i-head h3:focus-visible{outline:3px solid var(--focus)}
.i-fig{flex:none;font-size:13px;color:var(--ink2)}.i-fig b{font-size:24px;font-weight:800;color:var(--ink);margin-right:4px}
.i-line{margin-top:4px;max-width:70ch}
.llm{display:inline-block;font-size:13px;border:1px solid var(--ink2);border-radius:4px;padding:0 6px;margin-right:6px;color:var(--ink2)}
.llm-sum{margin-top:8px;max-width:70ch}
.sides{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:24px;margin-top:16px}
.side h4{font-size:16px;font-weight:700;display:flex;align-items:baseline;gap:8px}
.side h4 .num{font-weight:400;color:var(--ink2);font-size:13px}
.segs{display:flex;flex-wrap:wrap;gap:4px 12px;font-size:13px;color:var(--ink2);margin:4px 0 8px}
.segs span{display:inline-flex;align-items:center;gap:6px}
.quote{display:block;width:100%;min-height:44px;margin:0 0 8px;padding:12px 14px;text-align:left;font:inherit;color:inherit;
background:var(--paper);border:1px solid var(--rule);border-radius:6px;cursor:pointer}
.quote:hover{border-color:var(--ink2);background:var(--tint2)}
.quote:active{background:var(--tint)}
.quote[aria-pressed=true]{border-color:var(--focus);background:var(--tint);box-shadow:inset 0 0 0 1px var(--focus)}
.q-meta{display:flex;flex-wrap:wrap;align-items:center;gap:4px 8px;margin-top:6px;font-size:13px;color:var(--ink2)}
.q-meta .mono{overflow-wrap:anywhere}
.tbl{overflow-x:auto;margin-top:16px}
table{border-collapse:collapse;font-size:13px;min-width:320px}
th,td{padding:6px 16px 6px 0;border-bottom:1px solid var(--rule);text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
th{font-weight:600;color:var(--ink2);border-bottom-color:var(--ink2)}
th:first-child,td:first-child{text-align:left}
.formula{margin-top:8px;font-size:13px;color:var(--ink2)}
.empty{padding:24px 0}
.empty p{margin-bottom:12px}
aside{position:sticky;top:16px;min-width:0}
.panel{background:var(--surface);border:1px solid var(--rule);border-radius:8px;padding:24px}
.panel:focus{outline:none}
.p-who{font-weight:700;margin-top:12px}
.p-attrs{font-size:13px;color:var(--ink2)}
.p-quote{margin:12px 0 0;font-size:16px;font-weight:500;line-height:1.5}
.p-ref{margin-top:8px;font-size:13px;color:var(--ink2);overflow-wrap:anywhere}
.p-ref .mono{color:var(--ink)}
.p-src-h{font-size:13px;font-weight:600;color:var(--ink2);margin:20px 0 6px}
.src{margin:0;padding:0;list-style:none;font-family:var(--mono);font-size:13px;line-height:1.6;border-top:1px solid var(--rule);max-height:50vh;overflow:auto}
.src li{display:grid;grid-template-columns:3.5em minmax(0,1fr);padding:2px 0;white-space:pre-wrap;overflow-wrap:anywhere}
.src .ln{color:var(--ink2);text-align:right;padding-right:12px;user-select:none}
.src .hit{background:var(--hit)}
.back{margin-top:16px;display:none}
footer{border-top:1px solid var(--rule)}
footer .wrap{padding-top:24px;padding-bottom:40px}
.lockup{display:flex;flex-wrap:wrap;gap:4px 16px;font-size:13px;color:var(--ink2)}
.lockup b{color:var(--ink);font-weight:700}
footer .small{margin-top:8px;max-width:90ch;overflow-wrap:anywhere}
[hidden]{display:none!important}
@media (max-width:900px){.figs div,.figs div:first-child{padding:0 24px 0 12px;border-left:1px solid var(--band-rule)}
.split{grid-template-columns:minmax(0,1fr)}aside{position:static}.back{display:inline-block}}
@media (max-width:640px){h1{font-size:40px}.figs dd{font-size:40px}
.rhead{display:none}.rope-row{grid-template-columns:minmax(0,1fr);row-gap:4px;padding:12px 4px}
.rl{display:flex;align-items:baseline;justify-content:space-between;gap:12px}
.sides{grid-template-columns:minmax(0,1fr)}.band .wrap{padding-top:32px;padding-bottom:32px}}
@media (prefers-reduced-motion:no-preference){.quote,.rope-row,.btn{transition:background-color .15s,border-color .15s}}
"""

SCRIPT = r"""
(function(){
  'use strict';
  var data = JSON.parse(document.getElementById('cm-data').textContent);
  var colors = JSON.parse(document.getElementById('cm-colors').textContent);
  var claims = {}; data.claims.forEach(function(c){ claims[c.id] = c; });
  var $ = function(id){ return document.getElementById(id); };
  var segSel = $('f-seg'), topSel = $('f-topic'), q = $('f-q'), status = $('status'), empty = $('empty');
  var panel = $('panel'), body = $('panel-body'), back = $('back');
  var quotes = Array.prototype.slice.call(document.querySelectorAll('.quote'));
  var items = Array.prototype.slice.call(document.querySelectorAll('.item'));
  var rows = Array.prototype.slice.call(document.querySelectorAll('.rope-row'));
  var narrow = window.matchMedia('(max-width: 900px)');
  var calm = window.matchMedia('(prefers-reduced-motion: reduce)');
  var lastQuote = null, aside = panel.parentNode, split = aside.parentNode;
  function dock(){ if (!narrow.matches && aside.parentNode !== split) split.appendChild(aside); }
  if (narrow.addEventListener) narrow.addEventListener('change', dock);
  function el(tag, cls, text){ var e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; }
  function show(c, btn, move){
    body.textContent = '';
    var who = el('p', 'p-who');
    var sw = el('span', 'sw'); sw.style.setProperty('--c', colors[c.segment] || 'var(--ink2)');
    who.appendChild(sw); who.appendChild(document.createTextNode(' ' + c.participant + ', ' + c.segment));
    body.appendChild(who);
    var attrs = Object.keys(c.attrs || {}).filter(function(k){ return k !== 'segment' && k !== 'id'; })
      .map(function(k){ return k.replace(/_/g, ' ') + ': ' + c.attrs[k]; }).join('; ');
    if (attrs) body.appendChild(el('p', 'p-attrs', attrs));
    body.appendChild(el('blockquote', 'p-quote', '\u201c' + c.quote + '\u201d'));
    var ref = el('p', 'p-ref');
    ref.appendChild(el('span', 'mono', c.line_ref));
    ref.appendChild(document.createTextNode(c.origin === 'llm' ? '  Picked by an LLM, then verified word for word' : '  Verified word for word'));
    body.appendChild(ref);
    body.appendChild(el('h3', 'p-src-h', 'Source context'));
    var list = el('ol', 'src');
    (c.context || []).forEach(function(row){
      var li = el('li', c.lines.indexOf(row.line) >= 0 ? 'hit' : '');
      li.appendChild(el('span', 'ln', String(row.line)));
      li.appendChild(el('span', '', row.text));
      list.appendChild(li);
    });
    body.appendChild(list);
    quotes.forEach(function(b){ b.setAttribute('aria-pressed', b === btn ? 'true' : 'false'); });
    lastQuote = btn || null;
    if (move && narrow.matches && btn) {
      btn.closest('.item').after(aside);
      panel.scrollIntoView({behavior: calm.matches ? 'auto' : 'smooth', block: 'start'});
      panel.focus({preventScroll: true});
    }
  }
  quotes.forEach(function(b){
    b.addEventListener('click', function(){ var c = claims[b.dataset.claim]; if (c) show(c, b, true); });
  });
  back.addEventListener('click', function(){ if (lastQuote) { lastQuote.scrollIntoView({block: 'center'}); lastQuote.focus(); } });
  function apply(){
    var seg = segSel.value, top = topSel.value, text = q.value.trim().toLowerCase();
    var shownT = 0, shownC = 0, totalT = 0, totalC = 0;
    items.forEach(function(it){
      var isT = it.classList.contains('tension'); if (isT) totalT++; else totalC++;
      var ok = (!top || it.dataset.topic === top) && (!seg || it.dataset.segments.split('|').indexOf(seg) >= 0);
      var any = false;
      it.querySelectorAll('.quote').forEach(function(b){
        var okq = (!seg || b.dataset.segment === seg) && (!text || b.dataset.text.indexOf(text) >= 0);
        b.hidden = !okq; any = any || okq;
      });
      var vis = ok && (any || !text);
      it.hidden = !vis;
      if (vis) { if (isT) shownT++; else shownC++; }
    });
    rows.forEach(function(r){ r.setAttribute('aria-pressed', r.dataset.topic === top ? 'true' : 'false'); });
    $('h-tensions').hidden = totalT > 0 && shownT === 0 && (seg || top || text);
    $('h-consensus').hidden = totalC > 0 && shownC === 0 && (seg || top || text);
    empty.hidden = !(shownT + shownC === 0 && (seg || top || text));
    status.textContent = 'Showing ' + shownT + ' of ' + totalT + ' tension' + (totalT === 1 ? '' : 's') +
      ' and ' + shownC + ' of ' + totalC + ' consensus topic' + (totalC === 1 ? '' : 's') + '.';
  }
  function clear(){ segSel.value = ''; topSel.value = ''; q.value = ''; apply(); }
  segSel.addEventListener('change', apply); topSel.addEventListener('change', apply); q.addEventListener('input', apply);
  $('clear').addEventListener('click', clear); $('clear-2').addEventListener('click', function(){ clear(); q.focus(); });
  $('filters').addEventListener('submit', function(e){ e.preventDefault(); });
  rows.forEach(function(r){
    r.addEventListener('click', function(){
      var on = topSel.value === r.dataset.topic;
      topSel.value = on ? '' : r.dataset.topic; apply();
      if (!on) {
        var target = document.querySelector('.tension[data-topic="' + r.dataset.topic + '"]');
        if (target) { target.scrollIntoView({behavior: calm.matches ? 'auto' : 'smooth', block: 'start'}); target.querySelector('h3').focus({preventScroll: true}); }
      }
    });
  });
  apply();
  var first = quotes[0]; if (first && claims[first.dataset.claim]) show(claims[first.dataset.claim], first, false);
})();
"""


# ---------------------------------------------------------------- pieces


def _sw(seg: str, vars_: dict[str, str]) -> str:
    return f'<span class="sw" style="--c:{vars_.get(seg, "var(--ink2)")}"></span>'


def _figures(result: Result) -> str:
    cells = "".join(f"<div><dt>{_e(label)}</dt><dd>{n}</dd></div>" for n, label in key_figures(result))
    return f'<dl class="figs">{cells}</dl>'


def _team(people: list[tuple[str, str]], cls: str, n_max: int, vars_: dict[str, str]) -> str:
    dots = "".join(
        f'<i class="dot" style="--c:{vars_.get(seg, "var(--ink2)")}" title="{_e(p)}, {_e(seg)}"></i>'
        for p, seg in people
    )
    return f'<span class="team {cls}"><span class="run">{dots}</span><b class="cnt">{len(people)}</b></span>'


def _rope_row(r: Rope, n_max: int, vars_: dict[str, str]) -> str:
    t = r.tension
    label = (
        f"{display_label(t.label)}, strength {t.strength:.0f}: {len(r.against)} against, {len(r.for_)} for. "
        "Show this tension"
    )
    return (
        f'<li><button type="button" class="rope-row" data-topic="{_e(t.topic_id)}" aria-pressed="false" '
        f'aria-label="{_e(label)}"><span class="rl"><span class="rname">{_e(display_label(t.label))}</span>'
        f'<span class="rstr">strength <span class="num">{t.strength:.0f}</span></span></span>'
        f'<span class="rope" style="--n:{n_max}" aria-hidden="true">'
        f"{_team(r.against, 'against', n_max, vars_)}{_team(r.for_, 'for', n_max, vars_)}</span>"
        f"</button></li>"
    )


def _map(result: Result, vars_: dict[str, str]) -> str:
    rs = ropes(result)
    legend = "".join(
        f'<li>{_sw(seg, vars_)}{_e(seg)} <span class="num">{n}</span></li>' for seg, n in result.segments().items()
    )
    legend += "<li>One dot is one participant</li>"
    head = (
        '<div class="map-head"><h2 id="map-h">Who pulls which way</h2>'
        f'<ul class="legend" aria-label="Legend">{legend}</ul></div>'
    )
    if not rs:
        return (
            f'<section class="map" aria-labelledby="map-h">{head}'
            "<p>No topic crossed the tension threshold, so there is no tug of war to draw. "
            "See where people agree below.</p></section>"
        )
    n_max = max(max(len(r.against), len(r.for_)) for r in rs) or 1
    rows = "".join(_rope_row(r, n_max, vars_) for r in rs)
    return (
        f'<section class="map" aria-labelledby="map-h">{head}'
        '<div class="rhead" aria-hidden="true"><span>Topic, select to filter</span>'
        '<span class="dir"><span>against</span><span>for</span></span></div>'
        f'<ol class="ropes">{rows}</ol></section>'
    )


def _quote(c: Claim, vars_: dict[str, str]) -> str:
    llm = f' <span class="llm">{LLM_TAG} pick</span>' if c.origin == "llm" else ""
    return (
        f'<button type="button" class="quote" data-claim="{_e(c.id)}" data-segment="{_e(c.segment)}" '
        f'data-text="{_e(c.quote.lower())}" aria-pressed="false" aria-controls="panel">'
        f'<span class="q-text">\u201c{_e(c.quote)}\u201d</span>'
        f'<span class="q-meta">{_sw(c.segment, vars_)}<span>{_e(c.participant)}, {_e(c.segment)}</span>'
        f'<span class="mono">{_e(c.line_ref)}</span>{llm}</span></button>'
    )


def _segs(segments: dict[str, int], vars_: dict[str, str]) -> str:
    if not segments:
        return ""
    inner = "".join(f'<span>{_sw(s, vars_)}{_e(s)} <span class="num">{n}</span></span>' for s, n in segments.items())
    return f'<p class="segs">{inner}</p>'


def _side(name: str, side: Side, cm: dict[str, Claim], vars_: dict[str, str]) -> str:
    n = len(side.participants)
    quotes = "".join(_quote(cm[cid], vars_) for cid in side.quotes if cid in cm)
    return (
        f'<section class="side"><h4>{name} <span class="num">{n} {plural(n, "person", "people")}</span></h4>'
        f"{_segs(side.segments, vars_)}{quotes}</section>"
    )


def _tensions(result: Result, vars_: dict[str, str]) -> str:
    cm = result.claim_map
    out: list[str] = []
    for t in result.tensions:
        segs = sorted(t.segment_breakdown)
        llm_label = f' <span class="llm">{LLM_TAG} label: {_e(t.llm_label)}</span>' if t.llm_label else ""
        llm_sum = (
            f'<p class="llm-sum"><span class="llm">{LLM_TAG}</span>{_e(t.llm_summary)}</p>' if t.llm_summary else ""
        )
        rows = "".join(
            f"<tr><td>{_sw(s, vars_)} {_e(s)}</td><td>{r['against']}</td><td>{r['for']}</td><td>{r['mixed']}</td></tr>"
            for s, r in t.segment_breakdown.items()
        )
        mixed = (
            f'<p class="formula">Said both (within-person contradiction): {_e(", ".join(t.mixed_participants))}</p>'
            if t.mixed_participants
            else ""
        )
        out.append(
            f'<article class="item tension" id="t-{_e(t.topic_id)}" data-topic="{_e(t.topic_id)}" '
            f'data-segments="{_e("|".join(segs))}">'
            f'<div class="i-head"><h3 tabindex="-1">{_e(display_label(t.label))}{llm_label}</h3>'
            f'<p class="i-fig"><b class="num">{t.strength:.0f}</b>strength</p></div>'
            f'<p class="i-line">{_e(t.headline)}</p>{llm_sum}'
            f'<div class="sides">{_side("Against", t.side_against, cm, vars_)}'
            f"{_side('For', t.side_for, cm, vars_)}</div>"
            f'<div class="tbl"><table><caption class="small" style="text-align:left;padding-bottom:4px">'
            f'Stance by segment</caption><thead><tr><th scope="col">Segment</th><th scope="col">Against</th>'
            f'<th scope="col">For</th><th scope="col">Said both</th></tr></thead><tbody>{rows}</tbody></table></div>'
            f'{mixed}<p class="formula">Strength: balance {t.balance} \u00d7 coverage {t.coverage} \u00d7 '
            f"(0.5 + 0.5 \u00d7 separation {t.separation}) \u00d7 100 = {t.strength}</p></article>"
        )
    if not out:
        out.append('<p class="item">No tensions met the strength threshold.</p>')
    return "".join(out)


def _consensus(result: Result, vars_: dict[str, str]) -> str:
    cm = result.claim_map
    out: list[str] = []
    for c in result.consensus:
        llm_label = f' <span class="llm">{LLM_TAG} label: {_e(c.llm_label)}</span>' if c.llm_label else ""
        quotes = "".join(_quote(cm[cid], vars_) for cid in c.quotes if cid in cm)
        mood = "positive" if c.stance > 0 else "negative"
        out.append(
            f'<article class="item consensus" data-topic="{_e(c.topic_id)}" '
            f'data-segments="{_e("|".join(sorted(c.segments)))}">'
            f'<div class="i-head"><h3>{_e(display_label(c.label))}{llm_label}</h3>'
            f'<p class="i-fig"><b class="num">{c.agreement:.0%}</b>agree, {mood}</p></div>'
            f'<p class="i-line">{_e(c.headline)}</p>{_segs(c.segments, vars_)}{quotes}</article>'
        )
    if not out:
        out.append('<p class="item">No topic reached the consensus threshold.</p>')
    return "".join(out)


def _options(result: Result) -> tuple[str, str]:
    segs = "".join(f'<option value="{_e(s)}">{_e(s)}</option>' for s in result.segments())
    seen: list[str] = []
    tops = ""
    for item in [*result.tensions, *result.consensus]:
        if item.topic_id in seen:
            continue
        seen.append(item.topic_id)
        extra = f" ({item.llm_label})" if item.llm_label else ""
        tops += f'<option value="{_e(item.topic_id)}">{_e(display_label(item.label) + extra)}</option>'
    return segs, tops


@enhance_report
def to_html(result: Result) -> str:
    data = result.to_dict()
    vars_ = segment_vars(result)
    title = _e(result.title)
    llm_note = ""
    if result.llm.get("used"):
        llm_note = (
            f'<p class="llm-note">Items tagged {LLM_TAG} were written by a model you opted into. '
            "Every quote, including model picks, was verified word for word.</p>"
        )
    seg_opts, topic_opts = _options(result)
    style = font_face_css(mono=True) + f":root{{--sans:{SANS};--mono:{MONO}}}" + STYLE
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta name="color-scheme" content="light dark">
<title>{_e(finding(result))}: {title}</title>
<style>{style}</style>
</head>
<body>
<header class="band">
<div class="wrap">
<p class="kicker">Tension map for {title}</p>
<h1>{_e(finding(result))}</h1>
<p class="lede">{_e(context_line(result))} Every quote below is checked word for word against its source.</p>
{_figures(result)}
{llm_note}
</div>
</header>
<main class="wrap">
{_map(result, vars_)}
<form class="controls" id="filters" role="search" aria-label="Filter quotes">
<label class="field">Segment<select id="f-seg"><option value="">All segments</option>{seg_opts}</select></label>
<label class="field">Topic<select id="f-topic"><option value="">All topics</option>{topic_opts}</select></label>
<label class="field grow">Search quotes<input id="f-q" type="search" placeholder="Try seat, alerts or onboarding" autocomplete="off"></label>
<button type="button" class="btn" id="clear">Clear filters</button>
</form>
<p class="status" id="status" aria-live="polite"></p>
<div class="split">
<div class="list">
<h2 id="h-tensions">Tensions, strongest first</h2>
{_tensions(result, vars_)}
<h2 id="h-consensus">Where people agree</h2>
{_consensus(result, vars_)}
<div class="empty" id="empty" hidden><p>No quotes match these filters.</p><button type="button" class="btn" id="clear-2">Clear filters</button></div>
</div>
<aside aria-labelledby="panel-h">
<div class="panel" id="panel" tabindex="-1">
<h2 id="panel-h">Source</h2>
<div id="panel-body" aria-live="polite"><p class="small" style="margin-top:12px">Select a quote to see the line it came from.</p></div>
<button type="button" class="btn back" id="back">Back to the quote</button>
</div>
</aside>
</div>
</main>
<footer>
<div class="wrap">
<p class="lockup"><b>{TOOL}</b><span>{FAMILY}</span><span>{REPO_URL}</span></p>
<p class="small">Generated locally by {TOOL} {_e(str(data["version"]))}. Nothing left this machine unless you
opted into an LLM. Badge: <code>{_e(badge_markdown(result))}</code></p>
</div>
</footer>
<script type="application/json" id="cm-data">{_json_for_script(data)}</script>
<script type="application/json" id="cm-colors">{_json_for_script(vars_)}</script>
<script>{SCRIPT}</script>
</body>
</html>
"""
