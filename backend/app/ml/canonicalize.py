import difflib
import re

_UK_TO_US: dict[str, str] = {
    "aeroplane": "airplane",
    "armour": "armor",
    "behaviour": "behavior",
    "centre": "center",
    "colour": "color",
    "favour": "favor",
    "flavour": "flavor",
    "grey": "gray",
    "harbour": "harbor",
    "honour": "honor",
    "humour": "humor",
    "jewellery": "jewelry",
    "labour": "labor",
    "metre": "meter",
    "neighbour": "neighbor",
    "odour": "odor",
    "parlour": "parlor",
    "rumour": "rumor",
    "savour": "savor",
    "splendour": "splendor",
    "theatre": "theater",
    "vapour": "vapor",
}

# Irregular & invariant singularization guards
_IRREGULAR_SINGULAR: dict[str, str] = {
    "aurorae": "aurora",
    "cacti": "cactus",
    "children": "child",
    "fireflies": "firefly",
    "fungi": "fungus",
    "geese": "goose",
    "halves": "half",
    "knives": "knife",
    "leaves": "leaf",
    "lenses": "lens",
    "lives": "life",
    "loaves": "loaf",
    "men": "man",
    "mice": "mouse",
    "nebulae": "nebula",
    "octopi": "octopus",
    "oxen": "ox",
    "phenomena": "phenomenon",
    "shelves": "shelf",
    "teeth": "tooth",
    "volcanoes": "volcano",
    "waves": "wave",
    "wolves": "wolf",
    "women": "woman",
}

_KEEP_FINAL_S = {
    "abyss",
    "alias",
    "albatross",
    "atlas",
    "aurora",
    "cactus",
    "canvas",
    "chaos",
    "chorus",
    "cirrus",
    "compass",
    "cosmos",
    "cypress",
    "focus",
    "gas",
    "glass",
    "iris",
    "lens",
    "lotus",
    "moss",
    "nimbus",
    "oasis",
    "octopus",
    "opus",
    "phosphorus",
    "status",
    "stratus",
    "walrus",
}


def lemmatize_token(token: str) -> str:
    t = _UK_TO_US.get(token, token)
    if t in _IRREGULAR_SINGULAR:
        return _IRREGULAR_SINGULAR[t]
    if t in _KEEP_FINAL_S or len(t) <= 3:
        return t
    if t.endswith("ies") and len(t) > 4:
        return t[:-3] + "y"
    if t.endswith(("ches", "shes", "xes", "zes")) and len(t) > 4:
        return t[:-2]
    if t.endswith("ves") and len(t) > 4:
        return t[:-3] + "f"
    if t.endswith("s") and not t.endswith(("ss", "us", "is", "as", "os")):
        return t[:-1]
    return t


def canonicalize_answer(raw: str) -> str:
    """Normalize punctuation/case, convert UK->US spellings, and lemmatize tokens."""
    cleaned = re.sub(r"[^a-zA-Z0-9\s'-]", " ", raw.strip().lower())
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" '-")
    if not cleaned:
        return ""
    tokens = [lemmatize_token(tok) for tok in cleaned.split() if tok]
    return " ".join(tokens)


def fuzzy_match_candidate(
    canonical: str,
    candidates: list[str],
    *,
    min_ratio: float = 0.84,
) -> str | None:
    """Return the closest candidate word if input looks like a close typo (e.g. strawbery -> strawberry)."""
    if not canonical or len(canonical) < 4 or not candidates:
        return None
    best_word: str | None = None
    best_ratio = 0.0
    for cand in candidates:
        if abs(len(cand) - len(canonical)) > 2:
            continue
        ratio = difflib.SequenceMatcher(None, canonical, cand).ratio()
        if ratio >= min_ratio and ratio > best_ratio:
            best_ratio = ratio
            best_word = cand
    return best_word
