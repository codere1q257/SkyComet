"""Motor zinciri: seçilen motor takılırsa sıradaki kaldığı yerden sürdürür; takılan bir süre dinlenir."""
from __future__ import annotations

import asyncio
import time
from typing import Callable

from ..config import load
from . import Dialog, Engine, EngineError, TextFn
from .gemini_web import GeminiWeb
from .http_engines import GeminiAPI, GitHubModels


class Router:
    def __init__(self, notify: Callable[[str], None]) -> None:
        self.notify = notify
        self.gemini = GeminiWeb(notify=lambda text: self.notify(text))
        self.engines: dict[str, Engine] = {e.id: e for e in (self.gemini, GitHubModels(), GeminiAPI())}
        self.rest: dict[str, float] = {}
        self.active = ""

    def order(self) -> list[Engine]:
        wanted = load().get("motor", "otomatik")
        chain = ["gemini-web", "gemini-api", "github-models"]
        if wanted in self.engines:
            chain = [wanted, *[c for c in chain if c != wanted]]
        rested = [c for c in chain if self.rest.get(c, 0) <= time.time()]
        tired = [c for c in chain if c not in rested]
        return [self.engines[c] for c in rested + tired]

    async def status(self) -> list[dict]:
        rows = []
        for engine in self.order():
            rows.append({"id": engine.id, "ad": engine.name, "hazir": await engine.available(),
                         "dinlenme": max(0, int(self.rest.get(engine.id, 0) - time.time()))})
        return rows

    async def ask(self, dialog: Dialog, *, on_text: TextFn, cancel: asyncio.Event, on_engine: Callable[[str, str], None]) -> str:
        errors = []
        for engine in self.order():
            if cancel.is_set():
                return ""
            if not await engine.available():
                continue
            if self.active != engine.id:
                if self.active:
                    self.notify(f"{self.engines[self.active].name} takıldı; {engine.name} kaldığı yerden sürdürüyor.")
                self.active = engine.id
                on_engine(engine.id, engine.name)
            try:
                text = await engine.ask(dialog, on_text=on_text, cancel=cancel)
                if text.strip() or cancel.is_set():
                    return text
                errors.append(f"{engine.name}: boş yanıt")
            except EngineError as error:
                errors.append(f"{engine.name}: {error}")
                minutes = 30 if error.kind == "sinir" else 2 if error.kind == "yogun" else 1
                self.rest[engine.id] = time.time() + minutes * 60
            except Exception as error:  # noqa: BLE001
                errors.append(f"{engine.name}: {str(error)[:160]}")
                self.rest[engine.id] = time.time() + 60
        raise EngineError("Hiçbir yapay zekâ yanıt vermedi. " + " · ".join(errors[-3:]), "yogun")

    async def close(self) -> None:
        for engine in self.engines.values():
            await engine.close()
