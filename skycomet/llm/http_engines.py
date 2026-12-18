"""API üzerinden çalışan motorlar: GitHub Models (gh girişiyle ücretsiz) ve isteğe bağlı Gemini API anahtarı."""
from __future__ import annotations

import asyncio
import json
import shutil
import subprocess

import aiohttp

from .. import store
from ..config import load
from . import Dialog, Engine, EngineError, TextFn
from ..textutil import clip_middle

GITHUB_URL = "https://models.github.ai/inference/chat/completions"
GITHUB_MODELS = ["openai/gpt-4.1", "openai/gpt-4o", "deepseek/DeepSeek-V3-0324", "openai/gpt-4.1-mini", "meta/Llama-4-Maverick-17B-128E-Instruct-FP8"]


def github_token() -> str:
    saved = store.vault_get("github_token")
    if saved:
        return saved
    exe = shutil.which("gh")
    if not exe:
        return ""
    try:
        out = subprocess.run([exe, "auth", "token"], capture_output=True, text=True, timeout=10, creationflags=0x08000000)
        return out.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def _messages(dialog: Dialog, max_chars: int = 90_000) -> list[dict]:
    turns = dialog.turns
    items = []
    for at, turn in enumerate(turns):
        body = turn.content if at >= len(turns) - 8 else clip_middle(turn.content, 2500)
        items.append({"role": turn.role, "content": body})
    while len(items) > 4 and sum(len(i["content"]) for i in items) > max_chars:
        items.pop(1)
    return [{"role": "system", "content": dialog.system}, *items]


async def _sse(response: aiohttp.ClientResponse):
    buffer = b""
    async for chunk in response.content.iter_any():
        buffer += chunk
        while b"\n" in buffer:
            line, buffer = buffer.split(b"\n", 1)
            line = line.strip()
            if line.startswith(b"data:"):
                data = line[5:].strip()
                if data and data != b"[DONE]":
                    try:
                        yield json.loads(data)
                    except ValueError:
                        continue


class GitHubModels(Engine):
    id = "github-models"
    name = "GitHub Models"

    def __init__(self) -> None:
        self.dead: set[str] = set()

    async def available(self) -> bool:
        return bool(github_token())

    async def ask(self, dialog: Dialog, *, on_text: TextFn, cancel: asyncio.Event) -> str:
        token = github_token()
        if not token:
            raise EngineError("GitHub girişi yok: 'gh auth login' çalıştır ya da Ayarlar'dan jeton ekle.", "giris")
        first = load().get("github_model") or GITHUB_MODELS[0]
        order = [first, *[m for m in GITHUB_MODELS if m != first]]
        last_error = ""
        for model in [m for m in order if m not in self.dead] or order:
            body = {"model": model, "messages": _messages(dialog), "stream": True, "temperature": 0.3}
            headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "text/event-stream",
                       "X-GitHub-Api-Version": "2026-03-10"}
            try:
                async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=600, sock_read=120)) as http:
                    async with http.post(GITHUB_URL, json=body, headers=headers) as response:
                        if response.status in (401, 403):
                            raise EngineError(f"GitHub Models izni yok ({response.status}). Jetonda 'models:read' izni olmalı.", "giris")
                        if response.status == 429:
                            last_error = f"{model} sınırı doldu"
                            self.dead.add(model)
                            continue
                        if response.status >= 400 or "json" not in response.headers.get("content-type", "") and "event-stream" not in response.headers.get("content-type", ""):
                            last_error = f"{model}: {response.status} {(await response.text())[:160]}"
                            continue
                        text = ""
                        async for event in _sse(response):
                            if cancel.is_set():
                                return text
                            for choice in event.get("choices", []):
                                piece = (choice.get("delta") or {}).get("content") or ""
                                if piece:
                                    text += piece
                                    on_text(text)
                        if text.strip():
                            return text
                        last_error = f"{model} boş yanıt verdi"
            except EngineError:
                raise
            except (aiohttp.ClientError, asyncio.TimeoutError) as error:
                last_error = f"{model}: {error.__class__.__name__}"
        raise EngineError(f"GitHub Models yanıt vermedi ({last_error}).", "sinir" if "sınır" in last_error else "yogun")


class GeminiAPI(Engine):
    """İsteğe bağlı: kullanıcı Ayarlar'dan ücretsiz Gemini API anahtarı eklerse en sağlam yedek."""

    id = "gemini-api"
    name = "Gemini API"
    MODELS = ["gemini-flash-latest", "gemini-pro-latest"]

    async def available(self) -> bool:
        return bool(store.vault_get("gemini_api"))

    async def ask(self, dialog: Dialog, *, on_text: TextFn, cancel: asyncio.Event) -> str:
        key = store.vault_get("gemini_api")
        if not key:
            raise EngineError("Gemini API anahtarı yok.", "giris")
        contents = [{"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
                    for m in _messages(dialog)[1:]]
        last_error = ""
        for model in self.MODELS:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:streamGenerateContent?alt=sse"
            body = {"systemInstruction": {"parts": [{"text": dialog.system}]}, "contents": contents,
                    "generationConfig": {"temperature": 0.3}}
            try:
                async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=600, sock_read=120)) as http:
                    async with http.post(url, json=body, headers={"x-goog-api-key": key}) as response:
                        if response.status == 429:
                            last_error = "sınır"
                            continue
                        if response.status >= 400:
                            last_error = f"{response.status} {(await response.text())[:160]}"
                            continue
                        text = ""
                        async for event in _sse(response):
                            if cancel.is_set():
                                return text
                            for cand in event.get("candidates", []):
                                for part in (cand.get("content") or {}).get("parts", []):
                                    text += part.get("text", "")
                            on_text(text)
                        if text.strip():
                            return text
            except (aiohttp.ClientError, asyncio.TimeoutError) as error:
                last_error = error.__class__.__name__
        raise EngineError(f"Gemini API yanıt vermedi ({last_error}).", "sinir" if last_error == "sınır" else "yogun")
