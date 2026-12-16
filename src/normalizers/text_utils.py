from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher


def normalize_description(text: str, strip_prefixes: list[str] | None = None) -> str:
    """Limpia prefijos de pasarelas, tildes y caracteres no alfanuméricos."""
    if not text:
        return ""
    cleaned = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode("ascii")
    cleaned = cleaned.upper().strip()

    if strip_prefixes:
        for prefix in sorted(strip_prefixes, key=len, reverse=True):
            p = prefix.upper()
            if cleaned.startswith(p):
                cleaned = cleaned[len(p):].strip()

    cleaned = re.sub(r"\b\d{2}[-/]\d{2}[-/]\d{2,4}\b", " ", cleaned)
    cleaned = re.sub(r"[^A-Z0-9\s]", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def text_similarity(a: str, b: str) -> float:
    """Calcula similitud entre 0.0 y 1.0 usando SequenceMatcher y coincidencia de tokens."""
    if not a or not b:
        return 0.0
    seq_ratio = SequenceMatcher(None, a, b).ratio()
    tokens_a = set(a.split())
    tokens_b = set(b.split())
    if not tokens_a or not tokens_b:
        return seq_ratio
    overlap = len(tokens_a & tokens_b) / min(len(tokens_a), len(tokens_b))
    return round(max(seq_ratio, 0.5 * seq_ratio + 0.5 * overlap), 4)
