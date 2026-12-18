"""Kalıcı veri: sohbetler, kullanıcı notları (hafıza), gizli kasa (Windows DPAPI) ve denetim kaydı."""
from __future__ import annotations

import base64
import datetime as dt
import json
import os
import threading
import time
import uuid

from .config import HOME, read_json, write_json

CHATS = HOME / "sohbetler"
CHATS.mkdir(parents=True, exist_ok=True)
_lock = threading.Lock()


def now() -> str:
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ---------------------------------------------------------------- sohbet --
def new_chat(title: str = "Yeni görev") -> dict:
    chat = {"id": uuid.uuid4().hex[:12], "baslik": title, "olusturma": time.time(), "guncelleme": time.time(),
            "mesajlar": [], "olaylar": [], "gemini_url": ""}
    save_chat(chat)
    return chat


def save_chat(chat: dict) -> None:
    chat["guncelleme"] = time.time()
    with _lock:
        write_json(CHATS / f"{chat['id']}.json", chat)


def load_chat(chat_id: str) -> dict | None:
    if not chat_id.isalnum():
        return None
    return read_json(CHATS / f"{chat_id}.json", None)


def list_chats() -> list[dict]:
    items = []
    for file in CHATS.glob("*.json"):
        data = read_json(file, None)
        if data:
            items.append({"id": data["id"], "baslik": data.get("baslik", ""), "guncelleme": data.get("guncelleme", 0),
                          "adet": len(data.get("mesajlar", []))})
    return sorted(items, key=lambda c: c["guncelleme"], reverse=True)


def delete_chat(chat_id: str) -> bool:
    file = CHATS / f"{chat_id}.json"
    if chat_id.isalnum() and file.exists():
        file.unlink()
        return True
    return False


# ---------------------------------------------------------------- hafıza --
MEMORY = HOME / "hafiza.json"


def memory() -> list[dict]:
    return read_json(MEMORY, [])


def remember(text: str) -> str:
    text = text.strip()[:500]
    items = memory()
    if text and all(i["metin"] != text for i in items):
        items.append({"metin": text, "zaman": now()})
        write_json(MEMORY, items[-200:])
    return "Not alındı."


def forget(index: int) -> None:
    items = memory()
    if 0 <= index < len(items):
        items.pop(index)
        write_json(MEMORY, items)


def memory_text() -> str:
    return "\n".join(f"- {i['metin']}" for i in memory()[-60:])


# ------------------------------------------------------------ gizli kasa --
VAULT = HOME / "kasa.json"


def _protect(raw: bytes) -> bytes:
    if os.name == "nt":
        import win32crypt
        return win32crypt.CryptProtectData(raw, "SkyComet", None, None, None, 0)
    return raw


def _unprotect(raw: bytes) -> bytes:
    if os.name == "nt":
        import win32crypt
        return win32crypt.CryptUnprotectData(raw, None, None, None, 0)[1]
    return raw


def vault_get(name: str) -> str | None:
    data = read_json(VAULT, {})
    if name not in data:
        return None
    try:
        return _unprotect(base64.b64decode(data[name]["veri"])).decode("utf-8")
    except Exception:  # noqa: BLE001
        return None


def vault_set(name: str, value: str, about: str = "") -> None:
    data = read_json(VAULT, {})
    data[name] = {"veri": base64.b64encode(_protect(value.encode("utf-8"))).decode(), "aciklama": about, "zaman": now()}
    write_json(VAULT, data)


def vault_list() -> list[dict]:
    return [{"ad": k, "aciklama": v.get("aciklama", ""), "zaman": v.get("zaman", "")} for k, v in read_json(VAULT, {}).items()]


def vault_delete(name: str) -> None:
    data = read_json(VAULT, {})
    data.pop(name, None)
    write_json(VAULT, data)


# ---------------------------------------------------------- denetim kaydı --
AUDIT = HOME / "denetim.jsonl"


def audit(**event) -> None:
    event["zaman"] = now()
    try:
        with _lock, open(AUDIT, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(event, ensure_ascii=False, default=str) + "\n")
        if AUDIT.stat().st_size > 20_000_000:
            AUDIT.replace(AUDIT.with_suffix(".eski.jsonl"))
    except OSError:
        pass
