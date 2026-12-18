"""Indian State & Union Territory Extractor for GovConnect.

Extracts canonical Indian State/UT names (matching the LGD `geo_regions` spine)
from free-text project titles, tender descriptions, and implementing agency names
using word-boundary matching to avoid false positives on short English words.
"""

from __future__ import annotations

import re

# Canonical 36 Indian States & UTs (aligned with LGD `geo_regions`)
# Ordered longest-first inside regex compilation so multi-word names match cleanly.
STATE_PATTERNS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Andaman and Nicobar Islands", ("andaman and nicobar islands", "andaman & nicobar islands", "andaman and nicobar", "andaman & nicobar")),
    ("Dadra and Nagar Haveli and Daman and Diu", ("the dadra and nagar haveli and daman and diu", "dadra and nagar haveli and daman and diu", "dadra & nagar haveli", "dadra and nagar haveli", "daman and diu", "daman & diu")),
    ("Jammu and Kashmir", ("jammu and kashmir", "jammu & kashmir")),
    ("Andhra Pradesh", ("andhra pradesh", "andhra's", "andhra")),
    ("Arunachal Pradesh", ("arunachal pradesh", "arunachal")),
    ("Himachal Pradesh", ("himachal pradesh", "himachal")),
    ("Madhya Pradesh", ("madhya pradesh", "m.p.")),
    ("Uttar Pradesh", ("uttar pradesh", "u.p.")),
    ("West Bengal", ("west bengal",)),
    ("Tamil Nadu", ("tamil nadu", "tamilnadu")),
    ("Chhattisgarh", ("chhattisgarh", "chattisgarh")),
    ("Uttarakhand", ("uttarakhand", "uttaranchal")),
    ("Maharashtra", ("maharashtra",)),
    ("Karnataka", ("karnataka",)),
    ("Rajasthan", ("rajasthan",)),
    ("Telangana", ("telangana",)),
    ("Jharkhand", ("jharkhand",)),
    ("Meghalaya", ("meghalaya",)),
    ("Puducherry", ("puducherry", "pondicherry")),
    ("Chandigarh", ("chandigarh",)),
    ("Lakshadweep", ("lakshadweep",)),
    ("Nagaland", ("nagaland",)),
    ("Manipur", ("manipur",)),
    ("Mizoram", ("mizoram",)),
    ("Tripura", ("tripura",)),
    ("Gujarat", ("gujarat",)),
    ("Haryana", ("haryana",)),
    ("Odisha", ("odisha", "orissa")),
    ("Kerala", ("kerala",)),
    ("Punjab", ("punjab",)),
    ("Sikkim", ("sikkim",)),
    ("Ladakh", ("ladakh",)),
    ("Assam", ("assam",)),
    ("Bihar", ("bihar",)),
    ("Delhi", ("nct of delhi", "new delhi", "delhi")),
    ("Goa", ("goa",)),
)

# Secondary fallback: unambiguous major cities / state capitals -> canonical state
CITY_TO_STATE: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Andhra Pradesh", ("amaravati", "visakhapatnam", "vijayawada", "tirupati")),
    ("Tamil Nadu", ("chennai", "coimbatore", "madurai")),
    ("Gujarat", ("ahmedabad", "surat", "vadodara", "rajkot", "gandhinagar")),
    ("Maharashtra", ("mumbai", "pune", "nagpur", "nashik", "thane")),
    ("Karnataka", ("bengaluru", "bangalore", "mysuru", "mysore", "mangaluru")),
    ("West Bengal", ("kolkata", "calcutta", "howrah", "siliguri")),
    ("Telangana", ("hyderabad", "warangal")),
    ("Rajasthan", ("jaipur", "jodhpur", "udaipur", "kota")),
    ("Uttar Pradesh", ("lucknow", "kanpur", "varanasi", "aligarh", "agra", "prayagraj", "noida", "ghaziabad")),
    ("Bihar", ("patna", "gaya", "muzaffarpur")),
    ("Madhya Pradesh", ("bhopal", "indore", "gwalior", "jabalpur")),
    ("Himachal Pradesh", ("shimla", "dharamshala")),
    ("Assam", ("guwahati", "dibrugarh", "silchar")),
    ("Kerala", ("kochi", "cochin", "thiruvananthapuram", "kozhikode")),
    ("Odisha", ("bhubaneswar", "cuttack", "rourkela")),
    ("Jharkhand", ("ranchi", "jamshedpur", "dhanbad")),
    ("Chhattisgarh", ("raipur", "bilaspur")),
    ("Uttarakhand", ("dehradun", "haridwar", "nainital")),
    ("Jammu and Kashmir", ("srinagar",)),
    ("Ladakh", ("leh", "kargil")),
    ("Meghalaya", ("shillong",)),
    ("Manipur", ("imphal",)),
    ("Tripura", ("agartala",)),
    ("Mizoram", ("aizawl",)),
    ("Nagaland", ("kohima", "dimapur")),
    ("Sikkim", ("gangtok",)),
    ("Arunachal Pradesh", ("itanagar",)),
    ("Goa", ("panaji",)),
)


def _compile_patterns(mapping: tuple[tuple[str, tuple[str, ...]], ...]) -> list[tuple[str, re.Pattern[str]]]:
    compiled: list[tuple[str, re.Pattern[str]]] = []
    for canonical, aliases in mapping:
        escaped = [re.escape(alias) for alias in aliases]
        pattern = re.compile(r"(?<![A-Za-z0-9])(?:" + "|".join(escaped) + r")(?![A-Za-z0-9])", re.IGNORECASE)
        compiled.append((canonical, pattern))
    return compiled


_COMPILED_STATE_PATTERNS = _compile_patterns(STATE_PATTERNS)
_COMPILED_CITY_PATTERNS = _compile_patterns(CITY_TO_STATE)


def _match_ordered(text: str, patterns: list[tuple[str, re.Pattern[str]]]) -> list[str]:
    if not text or not text.strip():
        return []
    hits: list[tuple[int, str]] = []
    seen: set[str] = set()
    for canonical, pattern in patterns:
        m = pattern.search(text)
        if m and canonical not in seen:
            seen.add(canonical)
            hits.append((m.start(), canonical))
    hits.sort(key=lambda item: item[0])
    return [state for _, state in hits]


def extract_indian_states(text: str | None, *, include_city_hints: bool = True) -> list[str]:
    """Extract all canonical Indian State/UT names referenced in `text`, in order of appearance."""
    if not text:
        return []
    states = _match_ordered(text, _COMPILED_STATE_PATTERNS)
    if include_city_hints:
        for city_state in _match_ordered(text, _COMPILED_CITY_PATTERNS):
            if city_state not in states:
                states.append(city_state)
    return states


def extract_indian_state(
    title: str | None,
    agency_or_context: str | None = None,
) -> tuple[str | None, list[str]]:
    """Infer `(primary_state, all_matched_states)` from a project/tender title and implementing agency.

    Rules:
    - Direct state mentions in `title` take highest precedence.
    - If `title` mentions a single state, that is `primary_state`.
    - Otherwise, check `agency_or_context` for state mentions, then city hints in `title` and `agency_or_context`.
    - If a record clearly spans multiple states (e.g. Tripura + Nagaland) without a single title state,
      `primary_state` is `None` (so callers keep `"India"` for pan-India/multi-state rollups) while
      `all_matched_states` returns every matched state for `entity_links` graph edges.
    """
    title_str = title or ""
    ctx_str = agency_or_context or ""

    title_states = _match_ordered(title_str, _COMPILED_STATE_PATTERNS)
    agency_states = _match_ordered(ctx_str, _COMPILED_STATE_PATTERNS)
    title_city_states = _match_ordered(title_str, _COMPILED_CITY_PATTERNS)
    agency_city_states = _match_ordered(ctx_str, _COMPILED_CITY_PATTERNS)

    all_states: list[str] = []
    for bucket in (title_states, agency_states, title_city_states, agency_city_states):
        for st in bucket:
            if st not in all_states:
                all_states.append(st)

    primary: str | None = None
    if len(title_states) == 1:
        primary = title_states[0]
    elif len(title_states) == 0:
        if len(agency_states) == 1:
            primary = agency_states[0]
        elif len(agency_states) == 0:
            if len(title_city_states) == 1:
                primary = title_city_states[0]
            elif len(title_city_states) == 0 and len(agency_city_states) == 1:
                primary = agency_city_states[0]

    return primary, all_states
