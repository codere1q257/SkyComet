"""SkyComet'in düşünen tarafı: Gemini (tarayıcı hesabı), GitHub Models ve isteğe bağlı Gemini API."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Callable

TextFn = Callable[[str], None]


class EngineError(Exception):
    """Motor yanıt veremedi. kind: giris | sinir | yogun | bozuk"""

    def __init__(self, message: str, kind: str = "yogun") -> None:
        super().__init__(message)
        self.kind = kind


@dataclass
class Turn:
    role: str  # user | assistant
    content: str
    images: list[str] = field(default_factory=list)


@dataclass
class Dialog:
    """Bir görevin konuşması. Durumlu motor (Gemini web) için yalnız yeni kısım gönderilir."""

    system: str
    turns: list[Turn] = field(default_factory=list)
    cursor: dict[str, int] = field(default_factory=dict)   # motor -> kaç tur gördü
    places: dict[str, str] = field(default_factory=dict)   # motor -> sohbet adresi (Gemini web)


class Engine:
    id = "motor"
    name = "Motor"
    stateful = False

    async def available(self) -> bool:
        return True

    async def ask(self, dialog: Dialog, *, on_text: TextFn, cancel: asyncio.Event) -> str:
        raise NotImplementedError

    async def close(self) -> None:
        return None


def flatten(dialog: Dialog, start: int = 0, max_chars: int = 60_000) -> str:
    """Konuşmayı tek metne çevirir (yeni açılan durumlu sohbet için). Eski çıktılar kısalır."""
    from ..textutil import clip_middle
    turns = dialog.turns[start:]
    parts = []
    for at, turn in enumerate(turns):
        body = turn.content if at >= len(turns) - 6 else clip_middle(turn.content, 1500)
        label = "" if turn.content.startswith(("[ÇIKTI", "[PROGRAM")) else ("[KULLANICI]\n" if turn.role == "user" else "[SEN]\n")
        parts.append(label + body)
    while len(parts) > 6 and sum(map(len, parts)) > max_chars:
        parts.pop(1)
    return "\n\n".join(parts)
