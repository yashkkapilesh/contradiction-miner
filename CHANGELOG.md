# Changelog

## Unreleased

- Add a script-free report section index, keyboard skip link, mobile navigation, print styles, and explicit table header scope.

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed
- Redesigned every visual surface around a tug of war: one rope per tension, people against pulling
  left, people for pulling right, one dot per participant coloured by segment.
- HTML viewer: the finding as the title in a cobalt band, key figures inline, the rope picture as a
  topic filter, server-rendered tensions and consensus, a source panel that docks under the quote on
  phones, dark mode (`prefers-color-scheme` or `data-theme`), embedded Schibsted Grotesk and JetBrains Mono.
- Share card: 1200x630 with measured text fitting and truncation, embedded font, family footer lockup.
- Terminal summary: bold finding, aligned rope per tension in 80 columns, colour only on a TTY
  (respects `NO_COLOR`), ASCII fallback.

## [0.1.0] - 2026-12-05

### Added
- `contradiction-miner analyze` for folders/files of `.txt`, `.md` (with front-matter), `.vtt`, `.srt`
  and `.csv` feedback exports, plus optional `segments.csv`.
- Deterministic pipeline: utterances with source + line refs, claim extraction from stance markers,
  stdlib TF-IDF + cosine agglomerative topic clustering, lexicon stance scoring with negation,
  boosters and contrastive weighting, tension scoring (balance x coverage x segment separation)
  and a consensus section.
- Word-for-word quote verification; unverifiable quotes are dropped and counted.
- Outputs: Markdown, JSON, self-contained interactive HTML viewer (filters, click-through to source
  lines, strict CSP) and a shareable SVG tension map card, plus a shields.io badge snippet.
- `--redact` for emails, phone numbers and speaker/participant names.
- Optional BYOK LLM pass (Anthropic, OpenAI-compatible, Ollama) for labels, tension phrasing and
  extra quote picks; every model quote must pass the same verbatim check and all model text is
  labelled LLM-generated. `--llm-dry-run` prints the exact payload.
- `contradiction-miner demo` on a bundled fictional corpus and `contradiction-miner serve`
  (127.0.0.1 only).
- `--max-tensions` CI gate, composite GitHub Action, Agent Skill.

[Unreleased]: https://github.com/yashkkapilesh/contradiction-miner/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/yashkkapilesh/contradiction-miner/releases/tag/v0.1.0
