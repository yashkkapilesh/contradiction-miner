"""Deterministic topic grouping: TF-IDF + cosine similarity + average-linkage
agglomerative clustering. Pure standard library."""

from __future__ import annotations

import math
from collections import Counter

from .lexicon import Lexicon
from .models import Claim, Topic
from .text import stem, tokenize

DEFAULT_THRESHOLD = 0.2
CONCEPT_WEIGHT = 2.0
MAX_CLAIMS = 4000


def claim_terms_with_surface(sentence: str, lex: Lexicon,
                             concept_index: dict[str, str] | None = None) -> list[tuple[str, str]]:
    """``(term, surface word)`` pairs: stopwords removed, concepts canonicalised, stemmed."""
    concept_index = concept_index if concept_index is not None else lex.concept_index()
    terms: list[tuple[str, str]] = []
    for tok in tokenize(sentence):
        if tok in concept_index:
            terms.append((concept_index[tok], concept_index[tok]))
            continue
        if tok in lex.stopwords or len(tok) < 3 or tok.isdigit():
            continue
        if tok in lex.negators or tok in lex.boosters:
            continue
        st = stem(tok)
        if st in concept_index:
            terms.append((concept_index[st], concept_index[st]))
        elif st not in lex.stopwords:
            terms.append((st, tok))
    return terms


def claim_terms(sentence: str, lex: Lexicon, concept_index: dict[str, str] | None = None) -> list[str]:
    """Content terms for a sentence (see :func:`claim_terms_with_surface`)."""
    return [t for t, _ in claim_terms_with_surface(sentence, lex, concept_index)]


def tfidf_vectors(docs: list[list[str]], boost: dict[str, float] | None = None) -> list[dict[str, float]]:
    """L2-normalised TF-IDF vectors (smooth idf, log-scaled tf).

    ``boost`` multiplies the weight of selected terms (used for product concepts).
    """
    boost = boost or {}
    n = len(docs)
    df: Counter[str] = Counter()
    for terms in docs:
        df.update(set(terms))
    vectors: list[dict[str, float]] = []
    for terms in docs:
        tf = Counter(terms)
        vec = {t: (1 + math.log(c)) * (math.log((1 + n) / (1 + df[t])) + 1) * boost.get(t, 1.0)
               for t, c in tf.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        vectors.append({t: v / norm for t, v in vec.items()})
    return vectors


def cosine(a: dict[str, float], b: dict[str, float]) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(v * b.get(t, 0.0) for t, v in a.items())


def agglomerate(vectors: list[dict[str, float]], threshold: float) -> list[list[int]]:
    """Average-linkage agglomerative clustering. Merges the most similar pair of
    clusters until no pair is at least ``threshold`` similar. Ties break on the
    lowest indices, so the result is fully deterministic."""
    n = len(vectors)
    if n == 0:
        return []
    sim = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            s = cosine(vectors[i], vectors[j])
            sim[i][j] = sim[j][i] = s
    clusters: dict[int, list[int]] = {i: [i] for i in range(n)}
    # summed pairwise similarity between clusters (for average linkage)
    total = {i: {j: sim[i][j] for j in range(n) if j != i} for i in range(n)}

    def best_pair() -> tuple[float, int, int]:
        best = (-1.0, -1, -1)
        keys = sorted(clusters)
        for a_pos, a in enumerate(keys):
            size_a = len(clusters[a])
            row = total[a]
            for b in keys[a_pos + 1:]:
                avg = row[b] / (size_a * len(clusters[b]))
                if avg > best[0] + 1e-12:
                    best = (avg, a, b)
        return best

    while len(clusters) > 1:
        score, a, b = best_pair()
        if score < threshold:
            break
        clusters[a].extend(clusters.pop(b))
        row_b = total.pop(b)
        for k in clusters:
            if k == a:
                continue
            total[a][k] = total[a][k] + row_b[k]
            total[k][a] = total[a][k]
            total[k].pop(b, None)
        total[a].pop(b, None)
    return sorted((sorted(c) for c in clusters.values()), key=lambda c: c[0])


def _label(terms: list[str], weights: list[float], concepts: set[str], taken: set[str]) -> str:
    """Prefer product-concept names; disambiguate repeated labels with a keyword.

    A second concept is only added when it carries at least half the weight of the first.
    """
    top_concepts = [t for t, w in zip(terms[:3], weights[:3], strict=False)
                    if t in concepts and w >= 0.5 * weights[0]][:2]
    others = [t for t in terms if t not in concepts]
    label = " / ".join(top_concepts) if top_concepts else " / ".join(terms[:2]) or "misc"
    if label in taken and others:
        label = f"{label} ({others[0]})"
    return label


def group_topics(claims: list[Claim], lex: Lexicon | None = None,
                 threshold: float = DEFAULT_THRESHOLD, min_claims: int = 2,
                 concept_weight: float = CONCEPT_WEIGHT) -> list[Topic]:
    """Group claims into topics; sets ``claim.terms`` and ``claim.topic_id``."""
    lex = lex or Lexicon()
    if len(claims) > MAX_CLAIMS:
        raise ValueError(f"too many claims to cluster ({len(claims)} > {MAX_CLAIMS})")
    index = lex.concept_index()
    concepts = set(lex.concepts)
    surface: dict[str, Counter[str]] = {}
    for c in claims:
        pairs = claim_terms_with_surface(c.quote, lex, index)
        c.terms = [t for t, _ in pairs]
        for t, word in pairs:
            surface.setdefault(t, Counter())[word] += 1
    usable = [c for c in claims if c.terms]
    vectors = tfidf_vectors([c.terms for c in usable], {k: concept_weight for k in concepts})
    groups = agglomerate(vectors, threshold)
    topics: list[Topic] = []
    taken: set[str] = set()
    for group in groups:
        members = [usable[i] for i in group]
        if len(members) < min_claims:
            continue
        weight: Counter[str] = Counter()
        for i in group:
            for t, v in vectors[i].items():
                weight[t] += v
        ranked = sorted(weight.items(), key=lambda kv: (-kv[1], kv[0]))
        # show readable words instead of stems ("frustrating", not "frustrat")
        terms = [min(surface[t].items(), key=lambda kv: (-kv[1], kv[0]))[0] if t in surface else t
                 for t, _ in ranked[:6]]
        label = _label(terms, [w for _, w in ranked[:6]], concepts, taken)
        taken.add(label)
        topic_id = f"T{len(topics) + 1:02d}"
        for m in members:
            m.topic_id = topic_id
        topics.append(Topic(topic_id, label, terms, [m.id for m in members]))
    return topics
