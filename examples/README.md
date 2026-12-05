# Examples

`corpus/` is a fictional research set for **Quillstack**, a B2B helpdesk/shared-inbox product, with two
segments that genuinely disagree:

| File | Format | Participant | Segment |
|---|---|---|---|
| `p01_brightleaf.md` | Markdown + front-matter | P01 | SMB |
| `p02_fieldnote.txt` | Plain-text transcript (segment via `segments.csv`) | P02 | SMB |
| `p03_kettle.vtt` | WebVTT captions with `<v>` voice tags | P03 | SMB |
| `p04_tidewell.md` | Markdown + front-matter | P04 | SMB |
| `p05_northgate.md` | Markdown + front-matter | P05 | Enterprise |
| `p06_meridian.srt` | SRT captions with `Name:` labels | P06 | Enterprise |
| `p07_corvid.txt` | Plain-text notes (segment via `segments.csv`) | P07 | Enterprise |
| `p08_fjordline.md` | Markdown + front-matter | P08 | Enterprise |
| `feedback_export.csv` | Feedback export, one row per respondent (`feedback` text column) | R101-R119 | both |
| `segments.csv` | Maps sources to participant ids, names (for redaction) and attributes | | |

All people, companies, emails and phone numbers are invented. The corpus deliberately contains PII so
`--redact` has something to do.

`output/` was generated with:

```bash
contradiction-miner demo -q -o examples/output
# equivalent to:
contradiction-miner analyze examples/corpus -s examples/corpus/segments.csv --redact \
  --title "Quillstack helpdesk interviews (demo)" -o examples/output
```

- `output/tensions.md` - ranked tensions, consensus, source map
- `output/tensions.json` - full machine-readable result (claims, topics, scores, context lines)
- `output/tension-map.html` - open in any browser; filter by segment/topic, click a quote to see its source line
- `output/tension-map.svg` - the share card

`github-action.yml` shows how to run the tool in CI on a research repo.
