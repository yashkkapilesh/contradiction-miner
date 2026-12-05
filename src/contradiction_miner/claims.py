"""Claim extraction and stance polarity (lexicon + negation + intensity)."""

from __future__ import annotations

from dataclasses import dataclass

from .lexicon import Lexicon
from .models import Claim, Utterance
from .text import split_sentences, tokenize

MIN_WORDS = 4
MAX_WORDS = 80
NEGATION_WINDOW = 3


@dataclass
class Polarity:
    score: float
    intensity: float
    markers: list[str]

    @property
    def stance(self) -> int:
        if self.score >= 0.5:
            return 1
        if self.score <= -0.5:
            return -1
        return 0


def _phrase_tables(lex: Lexicon) -> list[tuple[list[str], float]]:
    table = [(p.split(), w) for p, w in lex.positive_phrases.items()]
    table += [(p.split(), -w) for p, w in lex.negative_phrases.items()]
    # longest phrases first so "too expensive" beats "too"
    table.sort(key=lambda item: (-len(item[0]), " ".join(item[0])))
    return table


def score_polarity(sentence: str, lex: Lexicon | None = None) -> Polarity:
    """Score a sentence's stance towards its subject.

    * phrases ("not enough", "too many") are matched first, then single words;
    * a negator ("don't", "never", ...) flips the first polarity term within the
      next three tokens;
    * boosters ("really", "way") multiply the next polarity term;
    * text after a contrastive ("but", "however") weighs 1.5x and text before 0.5x;
    * a bare "too <word>" (e.g. "too slow", "too fiddly") counts as negative;
    * "!" adds a little intensity.
    """
    lex = lex or Lexicon()
    tokens = tokenize(sentence)
    phrases = _phrase_tables(lex)
    terms: list[tuple[int, float, str]] = []  # (token index, weight, marker)
    i = 0
    while i < len(tokens):
        matched = False
        for words, weight in phrases:
            n = len(words)
            if tokens[i:i + n] == words:
                terms.append((i, weight, " ".join(words)))
                i += n
                matched = True
                break
        if matched:
            continue
        tok = tokens[i]
        if tok in lex.positive_words:
            terms.append((i, lex.positive_words[tok], tok))
        elif tok in lex.negative_words:
            terms.append((i, -lex.negative_words[tok], tok))
        elif tok == "too" and i + 1 < len(tokens) and tokens[i + 1] not in lex.stopwords:
            terms.append((i, -1.0, f"too {tokens[i + 1]}"))
            i += 1
        i += 1

    terms = [t for t in terms if t[1] != 0.0]
    contrast_at = max((k for k, t in enumerate(tokens) if t in lex.contrastives), default=-1)
    # each negator flips only the first polarity term within the window after it
    flips: set[int] = set()
    for k, tok in enumerate(tokens):
        if tok not in lex.negators:
            continue
        for idx, _, marker in terms:
            if 0 < idx - k <= NEGATION_WINDOW:
                # phrases that already encode the negation ("don't need") are not flipped
                if marker.split()[0] not in lex.negators and marker != "not enough":
                    flips.add(idx)
                break
            if idx == k:  # the negator starts a phrase such as "don't need"
                break
    score = 0.0
    markers: list[str] = []
    for idx, weight, marker in terms:
        if idx in flips:
            weight = -weight
            marker = f"NOT {marker}"
        if idx > 0 and tokens[idx - 1] in lex.boosters:
            weight *= lex.boosters[tokens[idx - 1]]
        elif idx > 1 and tokens[idx - 2] in lex.boosters and tokens[idx - 1] == "too":
            weight *= lex.boosters[tokens[idx - 2]]
        if contrast_at >= 0:
            weight *= 1.5 if idx > contrast_at else 0.5
        score += weight
        markers.append(marker)
    intensity = sum(abs(w) for _, w, _ in terms)
    if "!" in sentence:
        intensity += 0.25 * min(sentence.count("!"), 3)
        score *= 1.1
    return Polarity(round(score, 3), round(intensity, 3), markers)


def is_claim(sentence: str, lex: Lexicon) -> bool:
    """A claim is a declarative sentence with a stance/preference marker."""
    stripped = sentence.strip()
    if stripped.endswith("?"):
        return False
    tokens = tokenize(stripped)
    if not (MIN_WORDS <= len(tokens) <= MAX_WORDS):
        return False
    if any(t in lex.claim_markers for t in tokens):
        return True
    joined = " ".join(tokens)
    if any(p in joined for p in list(lex.positive_phrases) + list(lex.negative_phrases)):
        return True
    return any(t in lex.positive_words or t in lex.negative_words for t in tokens)


def extract_claims(utts: list[Utterance], lex: Lexicon | None = None) -> list[Claim]:
    """Split participant utterances into sentences and keep the claims."""
    lex = lex or Lexicon()
    claims: list[Claim] = []
    for u in utts:
        if u.is_interviewer:
            continue
        text = u.text
        for start, end in split_sentences(text):
            sentence = text[start:end]
            if not is_claim(sentence, lex):
                continue
            pol = score_polarity(sentence, lex)
            first, last = u.line_for_offset(start), u.line_for_offset(max(start, end - 1))
            line_nos = [ln for ln, _ in u.fragments if first <= ln <= last]
            claims.append(Claim(
                id=f"C{len(claims) + 1:03d}",
                doc_id=u.doc_id,
                participant=u.participant,
                segment=u.attrs.get("segment", "unsegmented"),
                attrs=dict(u.attrs),
                lines=line_nos,
                quote=sentence,
                score=pol.score,
                stance=pol.stance,
                intensity=pol.intensity,
                markers=pol.markers,
            ))
    return claims
