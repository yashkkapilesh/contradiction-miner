"""Optional, bring-your-own-key LLM pass.

Nothing here runs unless the user passes ``--llm``. The model may propose:

* better topic labels,
* a one-sentence phrasing of each tension,
* additional supporting quotes.

Every proposed quote goes through the same verbatim verifier as deterministic
claims and is rejected if it is not found word-for-word in the named source. All
model-written text is labelled "LLM-generated" in every output.

What is sent: the topic list and, per topic, the already-extracted claim
sentences with their source file name, participant id, segment and stance.
Whole transcripts are never sent. Use ``--llm-dry-run`` to print the exact payload.
"""

from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from collections.abc import Callable

from .claims import score_polarity
from .lexicon import Lexicon
from .models import Claim
from .pipeline import Result, reanalyze
from .verify import locate_quote

TIMEOUT_S = 60
MAX_RESPONSE_BYTES = 2_000_000
DEFAULT_MODELS = {
    "anthropic": "claude-sonnet-5-5",
    "openai": "gpt-4o-mini",
    "ollama": "llama3.1",
}

SYSTEM_PROMPT = (
    "You help product managers see disagreement in user research. You receive topics "
    "with verbatim claims from participants. Respond with JSON only, no prose. "
    "Never invent quotes: any quote you return must be copied exactly from the claims "
    "or sources provided, or it will be discarded."
)

Transport = Callable[[str, str], str]  # (system, user) -> raw text reply


class LLMError(RuntimeError):
    pass


def detect_provider(name: str) -> str:
    if name != "auto":
        return name
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "anthropic"
    if os.environ.get("OPENAI_API_KEY"):
        return "openai"
    if os.environ.get("OLLAMA_HOST"):
        return "ollama"
    raise LLMError("no provider configured: set ANTHROPIC_API_KEY, OPENAI_API_KEY or OLLAMA_HOST")


def _check_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    local = parsed.hostname in ("localhost", "127.0.0.1", "::1")
    if parsed.scheme != "https" and not (parsed.scheme == "http" and local):
        raise LLMError(f"refusing non-HTTPS endpoint: {parsed.scheme}://{parsed.hostname}")
    return url


def _post(url: str, headers: dict[str, str], body: dict[str, object]) -> dict[str, object]:
    req = urllib.request.Request(_check_url(url), data=json.dumps(body).encode("utf-8"),  # noqa: S310
                                 headers={"content-type": "application/json", **headers}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:  # noqa: S310
            raw = resp.read(MAX_RESPONSE_BYTES + 1)
    except Exception as exc:  # pragma: no cover - network
        # never echo headers (they hold the key)
        raise LLMError(f"LLM request failed: {type(exc).__name__}: {getattr(exc, 'reason', exc)}") from None
    if len(raw) > MAX_RESPONSE_BYTES:
        raise LLMError("LLM response too large")
    return json.loads(raw.decode("utf-8"))


def make_transport(provider: str, model: str | None = None) -> Transport:  # pragma: no cover - network
    provider = detect_provider(provider)
    model = model or os.environ.get("CONTRADICTION_MINER_MODEL") or DEFAULT_MODELS[provider]

    if provider == "anthropic":
        key = os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            raise LLMError("ANTHROPIC_API_KEY is not set")

        def call(system: str, user: str) -> str:
            data = _post("https://api.anthropic.com/v1/messages",
                         {"x-api-key": key, "anthropic-version": "2023-06-01"},
                         {"model": model, "max_tokens": 4000, "system": system,
                          "messages": [{"role": "user", "content": user}]})
            return "".join(b.get("text", "") for b in data.get("content", []) if isinstance(b, dict))
        return call

    if provider == "openai":
        key = os.environ.get("OPENAI_API_KEY")
        if not key:
            raise LLMError("OPENAI_API_KEY is not set")
        base = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")

        def call(system: str, user: str) -> str:
            data = _post(f"{base}/chat/completions", {"authorization": f"Bearer {key}"},
                         {"model": model, "temperature": 0,
                          "messages": [{"role": "system", "content": system},
                                       {"role": "user", "content": user}]})
            return str(data["choices"][0]["message"]["content"])  # type: ignore[index]
        return call

    if provider == "ollama":
        host = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
        if "://" not in host:
            host = f"http://{host}"

        def call(system: str, user: str) -> str:
            data = _post(f"{host}/api/chat", {},
                         {"model": model, "stream": False, "options": {"temperature": 0},
                          "messages": [{"role": "system", "content": system},
                                       {"role": "user", "content": user}]})
            return str(data["message"]["content"])  # type: ignore[index]
        return call

    raise LLMError(f"unknown provider: {provider}")


def build_payload(result: Result, max_claims_per_topic: int = 25) -> str:
    """The exact user message sent to the model (claims only, never whole files)."""
    by_id = result.claim_map
    topics = []
    for t in result.topics:
        claims = [by_id[c] for c in t.claim_ids if c in by_id][:max_claims_per_topic]
        topics.append({
            "topic_id": t.id,
            "deterministic_label": t.label,
            "claims": [{"source": c.doc_id, "participant": c.participant, "segment": c.segment,
                        "stance": {1: "for", -1: "against", 0: "neutral"}[c.stance], "quote": c.quote}
                       for c in claims],
        })
    instructions = {
        "task": ("For each topic: give a short human label (2-5 words); if the claims show "
                 "opposing stances, write one neutral sentence phrasing the tension as "
                 "'Segment A wants X; Segment B wants not-X'; optionally list extra quotes copied "
                 "verbatim from the claims that support a side."),
        "response_schema": {"topics": [{"topic_id": "T01", "label": "...", "tension": "... or empty",
                                        "extra_quotes": [{"source": "file", "participant": "id",
                                                          "quote": "verbatim text"}]}]},
    }
    return json.dumps({"instructions": instructions, "topics": topics}, indent=1, ensure_ascii=False)


def _parse_json(text: str) -> dict[str, object]:
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise LLMError("model did not return JSON")
    data = json.loads(text[start:end + 1])
    if not isinstance(data, dict):
        raise LLMError("model returned non-object JSON")
    return data


def _clip(value: object, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit]


def enrich(result: Result, transport: Transport, lex: Lexicon | None = None) -> dict[str, object]:
    """Ask the model for labels/phrasing/quotes and merge only what verifies."""
    lex = lex or Lexicon()
    payload = build_payload(result)
    reply = transport(SYSTEM_PROMPT, payload)
    data = _parse_json(reply)
    topics = {t.id: t for t in result.topics}
    summaries: dict[str, str] = {}
    accepted: list[str] = []
    rejected: list[dict[str, str]] = []
    next_id = len(result.claims) + len(result.rejected) + 1
    known = {(c.doc_id, " ".join(c.quote.split())) for c in result.claims}
    for item in data.get("topics", []) if isinstance(data.get("topics"), list) else []:
        if not isinstance(item, dict):
            continue
        topic = topics.get(str(item.get("topic_id", "")))
        if topic is None:
            continue
        label = _clip(item.get("label"), 60)
        if label:
            topic.llm_label = label
        tension = _clip(item.get("tension"), 300)
        if tension:
            summaries[topic.id] = tension
        quotes = item.get("extra_quotes") if isinstance(item.get("extra_quotes"), list) else []
        for q in quotes[:10]:
            if not isinstance(q, dict):
                continue
            source, quote = str(q.get("source", "")), str(q.get("quote", ""))[:1000]
            doc = result.docs.get(source)
            lines = locate_quote(doc, quote) if doc else None
            if not lines or (source, " ".join(quote.split())) in known:
                if not lines:
                    rejected.append({"topic_id": topic.id, "source": source, "quote": quote})
                continue
            template = next((c for c in result.claims if c.doc_id == source and min(lines) in c.lines), None)
            participant = template.participant if template else str(q.get("participant", "unknown"))[:60]
            segment = template.segment if template else result.participants.get(participant, "unsegmented")
            pol = score_polarity(quote, lex)
            claim = Claim(id=f"L{next_id:03d}", doc_id=source, participant=participant, segment=segment,
                          attrs=dict(template.attrs) if template else {"segment": segment}, lines=lines,
                          quote=quote, score=pol.score, stance=pol.stance, intensity=pol.intensity,
                          markers=pol.markers, topic_id=topic.id, verified=True, origin="llm")
            next_id += 1
            result.claims.append(claim)
            topic.claim_ids.append(claim.id)
            known.add((source, " ".join(quote.split())))
            accepted.append(claim.id)
    reanalyze(result)
    for t in result.tensions:
        t.llm_summary = summaries.get(t.topic_id, "")
    for q in rejected:
        result.rejected.append(Claim(id=f"X{next_id:03d}", doc_id=q["source"], participant="", segment="",
                                     attrs={}, lines=[], quote=q["quote"], score=0, stance=0,
                                     intensity=0, markers=[], origin="llm"))
        next_id += 1
    info = {"used": True, "labels": sum(1 for t in result.topics if t.llm_label),
            "summaries": len(summaries), "quotes_accepted": len(accepted),
            "quotes_rejected": len(rejected),
            "note": "Labels and tension phrasing marked LLM-generated were written by a model; "
                    "every quote was verified verbatim against the source."}
    result.llm = info
    return info
