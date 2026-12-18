"""Build display text for the dashboard and the ESP32 (Section 7, 11.3)."""
from __future__ import annotations

import re
import unicodedata
from typing import Dict, Optional

from .rules import FORBIDDEN_PHRASES, rule


def to_ascii(text: str) -> str:
    text = text.replace("–", "-").replace("—", "-")
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"\s+", " ", text).strip()


def validate_message(text: str) -> str:
    upper = f" {text.upper()} "
    for phrase in FORBIDDEN_PHRASES:
        if re.search(rf"\b{re.escape(phrase)}\b", upper):
            raise ValueError(f"Message contains a forbidden instruction: {phrase!r}")
    return text


class MessageBuilder:
    def __init__(self, overrides: Optional[Dict[str, str]] = None, max_chars: int = 48):
        self.overrides = {k: validate_message(to_ascii(v)) for k, v in (overrides or {}).items()}
        self.max_chars = max_chars

    def message(self, code: str) -> str:
        return self.overrides.get(code) or rule(code).message

    def short(self, code: str) -> str:
        text = rule(code).short_message if code not in self.overrides else self.overrides[code]
        return to_ascii(text)[: self.max_chars]
