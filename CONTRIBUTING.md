# Contributing to contradiction-miner

Thanks for helping make research synthesis more honest. Issues and PRs are welcome.

## Dev setup

```bash
git clone https://github.com/yashkkapilesh/contradiction-miner
cd contradiction-miner
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

The runtime has **zero third-party dependencies** (standard library only). Please keep it that way.

## Run the checks

```bash
python -m pytest            # or: PYTHONPATH=src python -m unittest discover -s tests
ruff check src tests
contradiction-miner demo -o /tmp/cm-demo   # smoke test on the bundled corpus
```

If you change the engine, regenerate the committed example outputs and include them in your PR:

```bash
contradiction-miner demo -q -o examples/output
```

## How the engine is organised

| Module | Responsibility |
|---|---|
| `ingest.py` | File parsers (`.txt/.md/.vtt/.srt/.csv`), front-matter, `segments.csv` |
| `claims.py` | Claim extraction and stance polarity |
| `lexicon.py` | **All word lists** (stance words, phrases, negators, boosters, concepts, stopwords) |
| `topics.py` | TF-IDF, cosine similarity, agglomerative clustering, topic labels |
| `verify.py` | Verbatim quote verification |
| `tensions.py` | Tension and consensus detection and scoring |
| `redact.py` | Email/phone/name redaction |
| `report.py`, `html.py`, `svg.py` | Markdown/JSON, HTML viewer, SVG card |
| `llm.py` | Optional BYOK provider calls and verification of model output |

## Add a rule (stance word, phrase or concept)

The deterministic "rules" are word lists in `src/contradiction_miner/lexicon.py`:

- `POSITIVE_PHRASES` / `NEGATIVE_PHRASES` for multi-word markers ("not enough", "too many").
- `POSITIVE_WORDS` / `NEGATIVE_WORDS` with weights (0.5 mild ... 1.5 strong).
- `NEGATORS`, `BOOSTERS`, `CONTRASTIVES`, `CLAIM_MARKERS`, `INTERVIEWER_NAMES`, `STOPWORDS`.
- `CONCEPTS`: surface words that should be grouped under one product concept
  (e.g. `"pricing": ["price", "seat", "expensive", ...]`).

Every change needs a test in `tests/test_text_and_claims.py` (polarity) or
`tests/test_topics_tensions.py` (grouping) showing a sentence that was wrong before and right after.

Users can also extend lists without code via `--config my-lexicon.json`:

```json
{
  "positive_words": {"snappy": 1.0},
  "negative_phrases": {"rage quit": 1.5},
  "concepts": {"exports": ["export", "csv", "download"]},
  "stopwords": ["quillstack"],
  "interviewer_names": ["sam"]
}
```

Add `"replace": true` to replace instead of extend.

## Add a source format

Register a parser in `ingest.py` (or your own module imported before `run`):

```python
from contradiction_miner.ingest import register_parser

@register_parser(".jsonl")
def parse_jsonl(doc_id, path, content, opts):
    ...  # return (SourceDoc, [Utterance, ...]); keep doc.lines as the verbatim text you cite
```

`SourceDoc.lines` must hold the exact text quotes are verified against, keyed by the physical
line number you want to cite.

## Pull requests

- Keep PRs focused; describe the user-visible change.
- Never add network calls outside `llm.py`, and never send data without explicit `--llm`.
- Escape all user-derived text in HTML/SVG output; add a test with hostile input if you touch renderers.
- By contributing you agree your work is released under the MIT License.
