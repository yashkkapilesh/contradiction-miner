# Security Policy

## Supported versions

| Version | Supported |
|---------|-----------|
| 0.1.x   | Yes       |
| < 0.1   | No        |

## Reporting a vulnerability

Please report vulnerabilities privately through GitHub: open the repository's
**Security** tab and choose **Report a vulnerability** (private vulnerability reporting).
Do not open a public issue for security problems.

We aim to acknowledge reports within **3 business days** and to ship a fix or mitigation for
confirmed issues within **30 days** (faster for high-severity issues). We will credit reporters
who want to be credited.

## Scope

In scope:
- Cross-site scripting or markup injection in the generated HTML viewer or SVG card
  (all input files are treated as untrusted).
- Path traversal or unexpected file access in `analyze` or `serve`.
- Leakage of API keys (keys must only be read from environment variables and never logged
  or written to disk).
- Data being sent over the network without the user passing `--llm`.
- Redaction bypasses for the documented patterns (emails, phone numbers, names list).

Out of scope: denial of service from deliberately huge inputs beyond the documented caps,
issues in third-party LLM providers, and quality of model output.

## Threat model (local-first)

- contradiction-miner runs entirely on your machine. It makes **no network calls** unless you
  pass `--llm`; then it sends only extracted claim sentences (not full transcripts) over HTTPS
  (plain HTTP is allowed only for a local Ollama on localhost).
- Inputs are parsed with the standard library only: no `eval`/`exec`, no pickle, no YAML loader,
  no shell. File sizes are capped (5 MB per file, 50 MB total, 2000 files).
- The HTML report embeds data as JSON and renders it with `textContent`; a strict Content
  Security Policy (`default-src 'none'`) blocks remote loads. The SVG has no scripts, fonts or images.
- `serve` binds to `127.0.0.1` only, disables directory listings and sends CSP headers.
- `--redact` is a best-effort, pattern-based safeguard, not a guarantee. File names and
  segment values are not redacted; name files by participant id.
