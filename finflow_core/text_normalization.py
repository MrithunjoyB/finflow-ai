"""Versioned text normalisation shared by governance and leakage controls."""

from __future__ import annotations

import hashlib
import re
import unicodedata


NORMALIZATION_VERSION = "2.0.0"


def normalise_text(text: str) -> str:
    """Return the canonical, non-semantic representation used for screening."""
    canonical = unicodedata.normalize("NFKC", text or "").casefold()
    canonical = re.sub(r"[^\w\s]", " ", canonical, flags=re.UNICODE)
    return " ".join(canonical.split())


def normalised_text_sha256(text: str) -> str:
    return hashlib.sha256(normalise_text(text).encode("utf-8")).hexdigest()
