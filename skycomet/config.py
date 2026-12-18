"""Yollar ve kalıcı ayarlar. Her şey kullanıcının ~/.skycomet klasöründe durur."""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path

HOME = Path(os.environ.get("SKYCOMET_HOME") or Path.home() / ".skycomet")
PACKAGE = Path(__file__).resolve().parent
WEB = PACKAGE / "web"
BACKUP = HOME / "yedek"
WORK = Path(os.environ.get("TEMP", str(HOME))) / "skycomet"
for _dir in (HOME, BACKUP, WORK):
    _dir.mkdir(parents=True, exist_ok=True)

DEFAULTS = {
    "mod": "normal",            # siki | normal | tam | plan
    "motor": "otomatik",        # otomatik | gemini-web | github-models | gemini-api
    "gemini_pencere": False,    # Gemini tarayıcı penceresi görünsün mü
    "github_model": "openai/gpt-4.1",
    "gemini_api_anahtar_var": False,
    "ses_oku": True,
    "ses_efekt": True,
    "animasyon": "tam",         # tam | sakin
    "uzaktan": False,
    "port": 4870,
    "klasor": str(Path.home()),
}

_lock = threading.Lock()
_FILE = HOME / "ayarlar.json"


def load() -> dict:
    try:
        data = json.loads(_FILE.read_text("utf-8"))
    except (OSError, ValueError):
        data = {}
    return {**DEFAULTS, **{k: v for k, v in data.items() if k in DEFAULTS}}


def save(changes: dict) -> dict:
    with _lock:
        data = load()
        for key, value in changes.items():
            if key in DEFAULTS and type(value) is type(DEFAULTS[key]):
                data[key] = value
        if data["mod"] not in ("siki", "normal", "tam", "plan"):
            data["mod"] = "normal"
        tmp = _FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf-8")
        tmp.replace(_FILE)
        return data


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return default


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=1), "utf-8")
    tmp.replace(path)
