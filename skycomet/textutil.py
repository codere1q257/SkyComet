"""Küçük metin yardımcıları."""
from __future__ import annotations


def clip_middle(text: str, limit: int) -> str:
    text = str(text)
    if len(text) <= limit:
        return text
    head = int(limit * 0.6)
    tail = limit - head
    return f"{text[:head]}\n… ({len(text) - limit} karakter kısaltıldı) …\n{text[-tail:]}"
