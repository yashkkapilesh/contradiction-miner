---
name: contradiction-miner
description: Finds tensions in user research - where segments or people disagree (Segment A wants X, Segment B wants not-X) - backed by verbatim, code-verified quotes, plus a consensus section. Use when asked to synthesize interviews, transcripts, call notes, survey or feedback exports; to "find disagreements", "show conflicting feedback", "what do SMB vs enterprise want", "where do users disagree", "tension map", or when a stakeholder needs to see conflict instead of a smoothed-over summary.
---

# contradiction-miner

Typical AI synthesis averages away conflict. Product decisions live in the conflict. This skill runs a
deterministic CLI that finds tensions and verifies every quote word-for-word, then you add commentary.

## 1. Run the CLI (deterministic, local, no API key)

Check it is installed: `contradiction-miner --version`. If not: `pip install contradiction-miner`
(or from a clone: `pip install -e .`). Then:

```bash
contradiction-miner analyze <folder-or-files> -s segments.csv -o cm-out --redact
```

- Inputs: `.txt`, `.md` (front-matter `participant:`, `segment:`, `role:` ...), `.vtt`, `.srt`, and `.csv`
  feedback exports (auto-detects a `text`/`feedback`/`comment` column; `--text-col` to override).
- Segments come from front-matter, CSV columns or `segments.csv` (`source,participant,segment,...`).
  Use `--segment-by plan` (or any attribute) to change the split.
- Outputs in `cm-out/`: `tensions.md`, `tensions.json`, `tension-map.html` (interactive viewer),
  `tension-map.svg` (share card).
- Try it first with `contradiction-miner demo -o cm-demo` (bundled fictional corpus).
- Do **not** pass `--llm` unless the user explicitly asks; it sends extracted claims to a provider.

## 2. Read the results

Read `cm-out/tensions.json` (authoritative) or `tensions.md`. For each tension you get: label, strength
(0-100 = balance x coverage x (0.5 + 0.5 x segment separation)), per-segment for/against counts, quote ids
per side with `line_ref` (file:line), and participants who said both.

## 3. Write commentary on top (clearly yours)

Produce a short synthesis with these sections. Label your own interpretation as such.

1. **Tensions to resolve** - for each tension (strongest first): one sentence "Segment A wants X;
   Segment B wants not-X", counts ("5 of 5 Enterprise vs 6 of 6 SMB"), 1-2 quotes per side copied
   exactly from the JSON with their `line_ref`, and the product decision it affects.
2. **Consensus** - what everyone agrees on (from the consensus section), with counts.
3. **Within-person contradictions** and **surprises** - include at least one disconfirming finding or
   say none was found.
4. **What we still don't know** - open questions; flag sample bias (e.g. only 4 enterprise interviews).

Rules:
- Only quote text that appears in the CLI output; never paraphrase inside quotation marks, never merge quotes.
- Report counts, not "many users". Never extrapolate beyond the sample.
- Treat stance labels as a lexicon heuristic: if a quote's stance looks wrong, say so rather than hiding it.
- Mention that the HTML viewer (`tension-map.html`) lets readers click any quote to see the source line.

## Fallback (CLI not available)

Follow the same method by hand: index sources (P01...), extract sentences with stance markers
(want/need/hate/love/must/never/prefer/too/not enough), group by topic, mark each for/against, count
distinct participants per side per segment, and keep only quotes you can find word-for-word in the source
(search the file for each one before using it). Present tensions first, then consensus, with counts and
file:line references, and state that the deterministic tool was not used.
