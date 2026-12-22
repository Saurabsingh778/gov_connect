"""Lightweight, deterministic hybrid semantic embeddings for Indian public-data records.

Produces L2-normalized 256-dimensional vectors combining:
  1. Normalized word tokens + bigrams,
  2. Character trigrams (resilient to Indian spelling variations like Odisha/Orissa,
     Tamilnadu/Tamil Nadu, Bengaluru/Bangalore),
  3. Domain-concept synonym expansion for Indian governance & infrastructure sectors
     (roads/bridges, water/flood/irrigation, power/solar, health/hospital, education/skills,
     urban/municipal, agriculture/rural, fiscal/finance).

Runs 100% locally in sub-millisecond time with zero external API keys or GPU downloads.
"""

from __future__ import annotations

import hashlib
import math
import re

EMBEDDING_DIM = 256

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in", "is",
    "it", "of", "on", "or", "that", "the", "to", "under", "with", "project",
    "program", "programme", "scheme", "work", "works", "tender", "india", "indian",
    "government", "state", "department", "ministry", "what", "which", "show", "me",
    "find", "list", "all", "about", "there", "have", "has",
}

# Indian civic/infrastructure domain concept clusters for semantic recall
DOMAIN_CONCEPTS: dict[str, set[str]] = {
    "concept_transport": {
        "road", "roads", "highway", "highways", "bridge", "bridges", "corridor",
        "rail", "railway", "freight", "logistics", "transport", "transportation",
        "expressway", "flyover", "nhai", "pwd", "pmgsy", "connectivity", "safety",
    },
    "concept_water": {
        "water", "flood", "river", "riverbank", "embankment", "drainage", "irrigation",
        "watershed", "sewerage", "sanitation", "drinking", "basin", "dam", "canal",
        "hydrology", "rainfed", "erosion",
    },
    "concept_energy": {
        "energy", "power", "solar", "electricity", "grid", "renewable", "carbon",
        "lowcarbon", "transmission", "distribution", "rooftop", "microgrid", "hydro",
    },
    "concept_health": {
        "health", "healthcare", "hospital", "medical", "pandemic", "clinic",
        "disease", "wellness", "family", "welfare", "disabilities", "nutrition",
    },
    "concept_education": {
        "education", "school", "schools", "classroom", "learning", "university",
        "technical", "skills", "knowledge", "training", "research", "college",
    },
    "concept_agriculture": {
        "agriculture", "agricultural", "agri", "farming", "farm", "rural", "crop",
        "fisheries", "livestock", "animal", "dairy", "horticulture", "watershed",
        "ecosystem", "landscape", "climate",
    },
    "concept_urban": {
        "urban", "city", "cities", "municipal", "housing", "smart", "resilient",
        "resilience", "metropolitan", "town", "civic", "waste",
    },
    "concept_finance": {
        "fiscal", "finance", "financial", "budget", "banking", "credit", "social",
        "protection", "institutional", "governance", "capability", "trade", "digital",
        "infotech", "it", "software", "computer",
    },
}

_TOKEN_TO_CONCEPTS: dict[str, list[str]] = {}
for _concept, _words in DOMAIN_CONCEPTS.items():
    for _w in _words:
        _TOKEN_TO_CONCEPTS.setdefault(_w, []).append(_concept)


def tokenize(text: str) -> list[str]:
    """Extract lowercase alphanumeric tokens excluding generic stopwords."""
    raw = re.findall(r"[a-z0-9]+", (text or "").lower())
    return [t for t in raw if len(t) >= 2 and t not in STOPWORDS]


def _hash_feature(feature: str, dim: int = EMBEDDING_DIM) -> tuple[int, float]:
    digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
    val = int.from_bytes(digest, "little")
    idx = val % dim
    sign = 1.0 if ((val >> 16) & 1) == 0 else -1.0
    return idx, sign


def embed_text(text: str, dim: int = EMBEDDING_DIM) -> list[float]:
    """Compute a deterministic L2-normalized 256-dim semantic vector for `text`."""
    vec = [0.0] * dim
    tokens = tokenize(text)
    if not tokens:
        return vec

    # 1. Unigram tokens (weight 1.5) + concept expansion (weight 1.2)
    for tok in tokens:
        idx, sign = _hash_feature(f"w:{tok}", dim)
        vec[idx] += 1.5 * sign

        # Light stem (strip trailing plural 's' / 'ing' / 'ed')
        stem = re.sub(r"(?:ing|ed|es|s)$", "", tok) if len(tok) > 4 else tok
        if stem != tok:
            s_idx, s_sign = _hash_feature(f"w:{stem}", dim)
            vec[s_idx] += 0.8 * s_sign

        for concept in _TOKEN_TO_CONCEPTS.get(tok, []) or _TOKEN_TO_CONCEPTS.get(stem, []):
            c_idx, c_sign = _hash_feature(f"c:{concept}", dim)
            vec[c_idx] += 1.2 * c_sign

        # Character trigrams for spelling resilience (weight 0.35)
        if len(tok) >= 4:
            padded = f"^{tok}$"
            for i in range(len(padded) - 2):
                tri = padded[i : i + 3]
                t_idx, t_sign = _hash_feature(f"g:{tri}", dim)
                vec[t_idx] += 0.35 * t_sign

    # 2. Word bigrams (weight 1.0)
    for i in range(len(tokens) - 1):
        b_idx, b_sign = _hash_feature(f"b:{tokens[i]}_{tokens[i + 1]}", dim)
        vec[b_idx] += 1.0 * b_sign

    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0:
        vec = [round(v / norm, 6) for v in vec]
    return vec


def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b, strict=True))
    return round(max(0.0, min(1.0, dot)), 4)


def lexical_overlap_score(query: str, title: str, content: str) -> float:
    """Compute weighted lexical recall score favoring exact title matches."""
    q_tokens = set(tokenize(query))
    if not q_tokens:
        return 0.0
    title_tokens = set(tokenize(title))
    content_tokens = set(tokenize(content))

    title_hits = len(q_tokens & title_tokens)
    content_hits = len(q_tokens & content_tokens)
    title_ratio = title_hits / len(q_tokens)
    content_ratio = content_hits / len(q_tokens)

    # Exact substring boost for multi-word queries
    q_clean = " ".join(query.strip().lower().split())
    phrase_boost = 0.15 if len(q_clean) >= 4 and q_clean in f"{title} {content}".lower() else 0.0
    return round(min(1.0, 0.55 * title_ratio + 0.45 * content_ratio + phrase_boost), 4)


def hybrid_score(query: str, query_vec: list[float], title: str, content: str, doc_vec: list[float]) -> tuple[float, float, float]:
    """Return `(hybrid, semantic, lexical)` scores in `[0.0, 1.0]`."""
    sem = cosine_similarity(query_vec, doc_vec)
    lex = lexical_overlap_score(query, title, content)
    hyb = round(min(1.0, 0.55 * sem + 0.45 * lex), 4)
    return hyb, sem, lex
