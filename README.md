# contradiction-miner

**Research synthesis that surfaces disagreement instead of averaging it away.** For PMs, BAs and UX
researchers: point it at interview transcripts and feedback exports and get **tensions** ("Enterprise
want more notifications; SMB want fewer"), each backed by **verbatim, code-verified quotes**, plus the
consensus so the picture stays balanced.

[![CI](https://github.com/yashkkapilesh/contradiction-miner/actions/workflows/ci.yml/badge.svg)](https://github.com/yashkkapilesh/contradiction-miner/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)
![Dependencies: 0](https://img.shields.io/badge/runtime%20deps-0-success)

![Share card: Your research splits on 4 topics, drawn as one tug-of-war rope per topic](examples/output/tension-map.svg)

The interactive viewer (`tension-map.html`, one self-contained file): filter by segment, topic or
words, select a rope to jump to its tension, select a quote to see the source lines it came from.

![The tension-map viewer for the bundled demo corpus](docs/tension-map.png)

## What's New

- **v0.1.0 (2026-12-05)** - first release: tensions + consensus from `.txt/.md/.vtt/.srt/.csv`,
  verbatim quote verification, interactive HTML viewer, SVG tension map, `--redact`, optional BYOK LLM
  pass that cannot introduce unverified quotes, Agent Skill and GitHub Action. See [CHANGELOG](CHANGELOG.md).

## Why

AI synthesis tools are built to summarise, and summarising means averaging. Practitioners say it
"hides disagreement", yet contradictory feedback is the hard part of the job: the SMB owner who wants
fewer notifications and the enterprise director who wants more are both right, and the decision lives
between them. contradiction-miner finds those splits, shows **who** is on each side, and proves every
quote is real.

## Quickstart

```bash
pip install contradiction-miner          # Python 3.10+, no other dependencies
contradiction-miner demo -o cm-demo      # keyless demo on a bundled fictional corpus
open cm-demo/tension-map.html            # or: contradiction-miner serve cm-demo
```

From source:

```bash
git clone https://github.com/yashkkapilesh/contradiction-miner && cd contradiction-miner
pip install -e .            # or run without installing: PYTHONPATH=src python -m contradiction_miner demo
contradiction-miner demo -o cm-demo
```

Your own research:

```bash
contradiction-miner analyze interviews/ feedback.csv -s segments.csv -o out/ --redact
```

## Sample output

Real output of `contradiction-miner demo -o cm-demo` (8 interviews + a 19-row feedback CSV):

```text
contradiction-miner 0.1.0  Quillstack helpdesk interviews (demo)

Your research splits on 4 topics
27 participants, 72 verified quotes, 0 unverifiable dropped, 2 consensus topics

  topic               against │ for       strength
  Notifications      6 ●●●●●● │ ●●●●●● 6      92.9
    Enterprise are for notifications (6 of 7); SMB are against it (5 of 5)
  Pricing            6 ●●●●●● │ ●●●●● 5       83.3
    Enterprise are for pricing (5 of 5); SMB are against it (6 of 6)
  AI suggestions        3 ●●● │ ●●● 3         66.7
    Split on ai suggestions within segments: 3 participants for vs 3 against
  Onboarding           4 ●●●● │ ●●●●●● 6      60.0
    Enterprise are for onboarding (5 of 5); SMB are against it (4 of 5)
```

In a colour terminal each dot takes its segment's colour (cobalt for the first segment, orange for the
second). Colour is off when output is piped or `NO_COLOR` is set.

And an excerpt of `tensions.md`:

```markdown
### 1. notifications -- strength 93/100

**Enterprise are for notifications (6 of 7); SMB are against it (5 of 5)**

| Segment | For | Against | Mixed |
|---|---:|---:|---:|
| Enterprise | 6 | 1 | 0 |
| SMB | 0 | 5 | 0 |

**For** (6: Enterprise 6)

> "We need more notifications for escalations, not fewer."
> -- P05 (Enterprise) · `p05_northgate.md:18`

**Against** (6: Enterprise 1, SMB 5)

> "I turned off the alerts in the first week because they were so noisy."
> -- P01 (SMB) · `p01_brightleaf.md:19`

<sub>balance 1.0 × coverage 1.0 × (0.5 + 0.5 × separation 0.86) × 100 = 92.9</sub>
```

The consensus section reports, for example, *"6 of 7 participants (Enterprise, SMB) are negative about
performance / search"*. Browse all committed outputs in [`examples/output/`](examples/output/):
[tensions.md](examples/output/tensions.md), [tensions.json](examples/output/tensions.json),
[tension-map.html](examples/output/tension-map.html) (download and open; filter by segment/topic, click
any quote to see its source line), [tension-map.svg](examples/output/tension-map.svg).

## Why not ChatPRD / Dovetail / a ChatGPT prompt?

Those tools are good at themes and summaries, and that is the problem: a theme like "notifications"
with a sentiment score of "mixed" tells you nothing. LLM summaries also paraphrase, and sometimes invent,
quotes. contradiction-miner is narrower and stricter: it outputs **tensions, split by segment**, its
scores are **computed by code** (same input, same output), and **every quote is checked word-for-word**
against the source file and cited by line. It runs locally, needs no account or API key, and your
transcripts never leave your machine unless you opt in to an LLM.

## How it works

1. **Ingest** - `.txt`/`.md` (with optional `---` front-matter), `.vtt`/`.srt` captions, `.csv` exports.
   Speaker labels (`Name:`, `**Name:**`, `<v Name>`) become utterances with file + line refs; the
   interviewer is excluded (named in front-matter, a known label, or auto-detected as the person who
   mostly asks questions).
2. **Segments** - from front-matter, CSV columns or `segments.csv`. Pick the split with `--segment-by`
   (e.g. `plan`, `company_size`).
3. **Claims** - sentences with stance/preference markers (want, need, hate, love, must, never, prefer,
   too, not enough, ...). Questions are skipped.
4. **Topics** - stdlib TF-IDF over content terms (stopwords removed, light stemming, product-concept
   synonyms such as price/seat/expensive -> `pricing`), cosine similarity, average-linkage agglomerative
   clustering with a threshold (`--threshold`, default 0.2).
5. **Stance** - lexicon polarity towards the topic with negation, boosters and contrast handling.
6. **Verify** - every quote must appear verbatim in the lines it cites (only whitespace and curly
   quotes/dashes are normalised). Anything else is dropped and counted.
7. **Tensions and consensus** - scored per topic from distinct participants (below).

### Scoring rules

| Rule | Value | Meaning |
|---|---|---|
| Participant stance | sign of the sum of their claim stances | 0 = said both (listed as a within-person contradiction) |
| `balance` | min(for, against) / max(for, against) | 1.0 = evenly split |
| `coverage` | min(1, decided participants / `--coverage-target`) | default target 6 |
| `separation` | (max segment lean - min segment lean) / 2 | lean = (for - against) / (for + against) per segment; 1.0 = segments perfectly opposed |
| **strength** | 100 × balance × coverage × (0.5 + 0.5 × separation) | splits *between* segments score up to 2x splits *within* segments |
| Tension | for ≥ 1, against ≥ 1, participants ≥ `--min-participants` (2), strength ≥ `--min-strength` (15) | |
| Consensus | ≥ 3 decided participants and ≥ 80% on one side | shown so the report is balanced |

### Stance rules (lexicon)

| Rule | Example | Effect |
|---|---|---|
| Phrases first, longest match | "too expensive", "not enough", "get rid of" | -1.4, +1.0 (wants more), -1.2 |
| Words with weights | love +1.2, essential +1.3, noisy -1.1, hate -1.3 | summed |
| Negation (next 3 tokens, first term only) | "I don't **want** a mandatory call" | want flips to against |
| Boosters | really, way, absolutely | × 1.3 - 1.6 |
| Contrast | "great **but** way too many" | clause after × 1.5, before × 0.5 |
| Bare "too X" | "too fiddly" | -1.0 |
| Threshold | score ≥ 0.5 for, ≤ -0.5 against | otherwise neutral |

All lists live in [`lexicon.py`](src/contradiction_miner/lexicon.py) and can be extended with `--config`.

## Install as an agent skill

The skill tells your agent to run the deterministic CLI, then write commentary on top.

- **Claude Code**: `cp -r skill/contradiction-miner ~/.claude/skills/`
- **Codex CLI**: reference `skill/contradiction-miner/SKILL.md` from your `AGENTS.md` (or copy it into your Codex skills/prompts folder).
- **Cursor**: add `skill/contradiction-miner/SKILL.md` as a project rule (`.cursor/rules/contradiction-miner.md`).
- **Gemini CLI**: reference the same `SKILL.md` from `GEMINI.md`.

## GitHub Action

```yaml
- uses: yashkkapilesh/contradiction-miner@v0.1.0   # pin to a commit SHA in production
  with:
    paths: research/interviews research/feedback.csv
    segments: research/segments.csv
    max-tensions: ""        # set a number to fail the job above it
```

The tension report is appended to the job summary. Full example: [`examples/github-action.yml`](examples/github-action.yml).

## Privacy

- **Default: nothing leaves your machine.** No telemetry, no network calls.
- `--redact` replaces emails, phone numbers and names (speaker labels, front-matter `name`/`interviewer`,
  a `name` column in `segments.csv`, plus `--redact-names`) with `[EMAIL]`, `[PHONE]`, `[NAME]` *before*
  analysis, so quotes are verified against the redacted text and no raw PII reaches any output.
  File names and segment values are not redacted. The demo always redacts.
- **LLM is opt-in** (`--llm`). It sends the topic list and the already-extracted claim sentences with
  file name, participant id, segment and stance - never whole transcripts. Run `--llm-dry-run` to print
  the exact payload. Keys are read from environment variables only and never written anywhere.
- The HTML viewer is a single file with a strict CSP (`default-src 'none'`), no CDNs, no remote fonts.
  `serve` binds to 127.0.0.1 only.

## Configuration

| Flag | Default | Purpose |
|---|---|---|
| `-s, --segments CSV` | auto `segments.csv` in a folder | map `source`/`participant` to attributes |
| `--segment-by ATTR` | `segment` | which attribute defines segments |
| `-o, --out DIR` / `-f, --format` | stdout md / all | `md,json,html,svg` or `all` |
| `--threshold` | 0.2 | clustering similarity (higher = more, tighter topics) |
| `--min-strength`, `--min-participants`, `--coverage-target` | 15, 2, 6 | tension rules |
| `--redact`, `--redact-names A,B` | off | PII redaction |
| `--text-col`, `--id-col` | auto | CSV columns |
| `--config file.json` | - | extend/replace lexicon lists (see CONTRIBUTING) |
| `--max-tensions N` | - | exit code 3 if more than N tensions (CI gate) |
| `--llm auto/anthropic/openai/ollama`, `--llm-model`, `--llm-dry-run` | off | optional model pass |

Exit codes: `0` ok, `1` input error, `2` usage, `3` gate failed.

### Optional LLM (bring your own key)

| Provider | Environment | Default model |
|---|---|---|
| Anthropic | `ANTHROPIC_API_KEY` | `claude-sonnet-5-5` |
| OpenAI-compatible | `OPENAI_API_KEY`, optional `OPENAI_BASE_URL` | `gpt-4o-mini` |
| Ollama (local) | `OLLAMA_HOST` (default `http://127.0.0.1:11434`) | `llama3.1` |

Override the model with `--llm-model` or `CONTRADICTION_MINER_MODEL`. The model may propose topic
labels, a one-sentence tension phrasing and extra supporting quotes. Labels and phrasing are shown with an
**LLM-generated** tag; proposed quotes go through the same verbatim check and are dropped (and counted)
if they are not in the source. Scores are always recomputed by code.

## Roadmap

- `.docx` and Otter/Zoom/Teams transcript JSON parsers
- "Said vs did" tensions (stated preference vs described behaviour)
- Per-tension decision prompts and an "open questions" section
- PNG export of the share card
- Multilingual lexicons

## Contributing

PRs welcome, especially lexicon entries and parsers. See [CONTRIBUTING.md](CONTRIBUTING.md): dev setup,
tests, and how to add a rule or source format. Please follow the [Code of Conduct](CODE_OF_CONDUCT.md)
and report security issues via [SECURITY.md](SECURITY.md).

To record a terminal demo GIF, run `vhs docs/demo.tape` ([vhs](https://github.com/charmbracelet/vhs)).
The README screenshot in `docs/` is taken from `examples/output/tension-map.html` at 1280x800, 2x.

## Part of the PM tools family

Local-first, free, MIT tools for product managers and business analysts:

- [momtest-lint](https://github.com/yashkkapilesh/momtest-lint): grades the interviewer, not the interview: a deterministic Interviewer Score for customer-interview transcripts
- [contradiction-miner](https://github.com/yashkkapilesh/contradiction-miner): **this repo**
- [pulse](https://github.com/yashkkapilesh/pulse): what the internet said about your product in the last 30 days, as a weekly digest
- [churn-autopsy](https://github.com/yashkkapilesh/churn-autopsy): a cause-of-death certificate and coroner's report for every customer you lost
- [interview-copilot](https://github.com/yashkkapilesh/interview-copilot): a quiet Chrome side-panel co-pilot for live interviews, with a coverage heatmap
- [prdroast](https://github.com/yashkkapilesh/prdroast): roast my PRD: a deterministic 12-dimension critic with a shareable score card
- [reqlint](https://github.com/yashkkapilesh/reqlint): ESLint for requirements: 25 EARS/INCOSE rules, SARIF, GitHub Action and VS Code extension
- [spec-bridge](https://github.com/yashkkapilesh/spec-bridge): compiles a PRD into GitHub Spec Kit / OpenSpec specs with EARS criteria and a gap report
- [receipts](https://github.com/yashkkapilesh/receipts): an evidence-graded PRD: every claim tagged Evidence / Assumption / Opinion and linked to its source
- [edge-oracle](https://github.com/yashkkapilesh/edge-oracle): the unhappy-path generator: turns a user story into a ranked edge-case matrix and Gherkin
- [rice-calibrate](https://github.com/yashkkapilesh/rice-calibrate): a forecasting score for PMs
- [hippo-detector](https://github.com/yashkkapilesh/hippo-detector): roadmap provenance for PMs and product ops: tags every roadmap item by where it came from (customer evidence, product data, exec request, competitor parity, tech debt, unknown) with a confidence and the reason, then prints your Roadmap DNA: '38% HiPPO'
- [roadmap-timemachine](https://github.com/yashkkapilesh/roadmap-timemachine): churn analytics for roadmaps
- [statusd](https://github.com/yashkkapilesh/statusd): cross-tool status diffs for PMs and TPMs
- [trace-graph](https://github.com/yashkkapilesh/trace-graph): why does this feature exist?
- [premortem](https://github.com/yashkkapilesh/premortem): a red-team panel for product bets
- [spec-drift](https://github.com/yashkkapilesh/spec-drift): did we build what we specified?
- [decision-ledger](https://github.com/yashkkapilesh/decision-ledger): product decisions vanish into Slack
- [meeting-receipt](https://github.com/yashkkapilesh/meeting-receipt): the cost and outcome of every meeting
- [launch-gate](https://github.com/yashkkapilesh/launch-gate): launch readiness in CI
- [alignment-radar](https://github.com/yashkkapilesh/alignment-radar): do we actually agree?
- [exec-lens](https://github.com/yashkkapilesh/exec-lens): read any PRD or spec through three lenses: a 3-line exec brief, a sales FAQ and a legal/risk view, each line linked to its source paragraph
- [ab-sanity](https://github.com/yashkkapilesh/ab-sanity): would your A/B test survive a stats reviewer?
- [metric-tree](https://github.com/yashkkapilesh/metric-tree): north-star decomposition for PMs
- [post-launch-review](https://github.com/yashkkapilesh/post-launch-review): the post-launch review nobody runs, in one command
- [track-audit](https://github.com/yashkkapilesh/track-audit): tracking plan vs code
- [uat-runner](https://github.com/yashkkapilesh/uat-runner): from acceptance criteria to a recorded UAT run
- [screen2process](https://github.com/yashkkapilesh/screen2process): as-is processes from screen recordings and click logs
- [rules-archaeologist](https://github.com/yashkkapilesh/rules-archaeologist): business rules dug out of legacy code
- [change-impact](https://github.com/yashkkapilesh/change-impact): diff two versions of a BRD or PRD and see which Jira/Linear stories, tests and API endpoints the change reaches
- [pm-wrapped](https://github.com/yashkkapilesh/pm-wrapped): your year in product as eight bold story cards
- [pm-bench](https://github.com/yashkkapilesh/pm-bench): an open benchmark of LLMs on real PM work: 100 tasks across PRD critique, prioritisation, synthesis faithfulness, metric reasoning and requirement quality
- [product-sense-daily](https://github.com/yashkkapilesh/product-sense-daily): a daily product-sense puzzle for PMs
- [pm-interview-gym](https://github.com/yashkkapilesh/pm-interview-gym): mock PM interviews scored like a boxing judge
- [product-md](https://github.com/yashkkapilesh/product-md): product.md: an open standard for a /product/ folder (product, personas, metrics, strategy, decisions) that every agent and PM tool can read

Show your tension count in a README: `[![tensions](https://img.shields.io/badge/tensions-4%20found-red)](https://github.com/yashkkapilesh/contradiction-miner)`
(the CLI prints the snippet for your data).

If contradiction-miner helped you see a disagreement you would have missed, please consider giving it a star.

## License

[MIT](LICENSE) © 2026 yashkkapilesh

The HTML viewer and share card embed two fonts, bundled in `src/contradiction_miner/assets/fonts/` under the
SIL Open Font License 1.1: Schibsted Grotesk ([OFL-SchibstedGrotesk.txt](src/contradiction_miner/assets/fonts/OFL-SchibstedGrotesk.txt))
and JetBrains Mono ([OFL-JetBrainsMono.txt](src/contradiction_miner/assets/fonts/OFL-JetBrainsMono.txt)).
