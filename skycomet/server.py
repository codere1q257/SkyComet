"""Yerel sunucu: arayüz, WebSocket olayları ve REST. Yalnız 127.0.0.1'e bağlanır.

Güvenlik: rastgele erişim anahtarı (çerez ya da başlık), Host ve Origin denetimi (DNS rebinding ve başka sitelerin
isteklerine karşı), sıkı içerik güvenliği politikası. Başka bir web sitesi SkyComet'e komut gönderemez.
"""
from __future__ import annotations

import asyncio
import base64
import contextlib
import hmac
import json
import os
import secrets
import time
import webbrowser
from pathlib import Path

from aiohttp import WSMsgType, web

from . import NAME, __version__, store
from .brain import Agent
from .config import HOME, WEB, WORK, load, save
from .kernel import Hands
from .llm.router import Router

KEY_FILE = HOME / "erisim.anahtar"
COOKIE = "skycomet_erisim"


def access_key() -> str:
    try:
        key = KEY_FILE.read_text("utf-8").strip()
        if len(key) >= 32:
            return key
    except OSError:
        pass
    key = secrets.token_urlsafe(32)
    KEY_FILE.write_text(key, "utf-8")
    return key


class App:
    def __init__(self, port: int) -> None:
        self.port = port
        self.key = access_key()
        self.clients: set[web.WebSocketResponse] = set()
        self.router = Router(notify=lambda text: self.broadcast({"type": "notice", "text": text}))
        self.hands = Hands(load().get("klasor"))
        self.agent = Agent(self.router, self.hands)
        self.chat: dict | None = None
        self.remote = None
        self.started = time.time()

    # ------------------------------------------------------------ olaylar --
    def broadcast(self, event: dict) -> None:
        event.setdefault("at", time.time())
        if self.chat and event.get("type") not in ("pong",):
            events = self.chat.setdefault("olaylar", [])
            if event["type"] == "delta" and events and events[-1].get("type") == "delta":
                events[-1] = event
            elif event["type"] == "tool_output" and events and events[-1].get("type") == "tool_output" and events[-1].get("id") == event.get("id"):
                prev = events[-1]
                prev["chunk"] = (prev["chunk"] + event["chunk"])[-20_000:]
            else:
                events.append(dict(event))
            if len(events) > 4000:
                del events[:1000]
        data = json.dumps(event, ensure_ascii=False, default=str)
        for ws in list(self.clients):
            if not ws.closed:
                asyncio.ensure_future(ws.send_str(data))
        if self.remote:
            self.remote.on_event(event)

    async def start_task(self, chat_id: str, text: str, *, images: list[str] | None = None, spoken: bool = False) -> None:
        chat = store.load_chat(chat_id) if chat_id else None
        if not chat:
            chat = store.new_chat()
            self.broadcast({"type": "chat", "id": chat["id"]})
        self.chat = chat
        self.broadcast({"type": "user", "text": text, "chat": chat["id"], "images": images or []})
        await self.agent.run_task(chat, text, self.broadcast, images=images, spoken=spoken)
        self.broadcast({"type": "chats", "items": store.list_chats()[:80]})

    # ---------------------------------------------------------- güvenlik --
    @web.middleware
    async def guard(self, request: web.Request, handler):
        host = request.headers.get("Host", "")
        if host not in (f"127.0.0.1:{self.port}", f"localhost:{self.port}"):
            return web.Response(status=421, text="Yanlış adres.")
        origin = request.headers.get("Origin")
        if origin and origin not in (f"http://127.0.0.1:{self.port}", f"http://localhost:{self.port}"):
            return web.Response(status=403, text="Başka sitelerden erişim yok.")
        path = request.path
        if path == "/" and request.query.get("t"):
            if hmac.compare_digest(request.query["t"], self.key):
                response = web.HTTPFound("/")
                response.set_cookie(COOKIE, self.key, httponly=True, samesite="Strict", max_age=60 * 60 * 24 * 365)
                raise response
            return web.Response(status=403, text="Anahtar geçersiz.")
        public = path.startswith("/web/") or path in ("/favicon.ico", "/manifest.webmanifest")
        if not public:
            given = request.cookies.get(COOKIE) or request.headers.get("X-SkyComet-Key") or ""
            if not hmac.compare_digest(given, self.key):
                if path == "/":
                    return web.Response(text=LOCKED, content_type="text/html")
                return web.json_response({"hata": "yetkisiz"}, status=401)
        response = await handler(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("X-Frame-Options", "DENY")
        if path == "/":
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; "
                "script-src 'self'; connect-src 'self' ws://127.0.0.1:* ws://localhost:*; frame-ancestors 'none'")
        return response

    # -------------------------------------------------------------- yollar --
    async def index(self, _request):
        return web.FileResponse(WEB / "index.html", headers={"Cache-Control": "no-store"})

    async def ws(self, request):
        ws = web.WebSocketResponse(heartbeat=25, max_msg_size=40 * 1024 * 1024)
        await ws.prepare(request)
        self.clients.add(ws)
        await ws.send_json({"type": "hello", "version": __version__, "busy": self.agent.busy, "chat": self.chat["id"] if self.chat else "",
                            "settings": load(), "chats": store.list_chats()[:80], "pending": []})
        try:
            async for msg in ws:
                if msg.type != WSMsgType.TEXT:
                    continue
                try:
                    data = json.loads(msg.data)
                except ValueError:
                    continue
                kind = data.get("type")
                if kind == "task":
                    images = [self._save_image(i) for i in data.get("images", [])[:6]]
                    asyncio.ensure_future(self.start_task(str(data.get("chat", "")), str(data.get("text", ""))[:100_000],
                                                          images=[i for i in images if i], spoken=bool(data.get("spoken"))))
                elif kind == "answer":
                    self.agent.answer(str(data.get("id")), data.get("value"))
                elif kind == "stop":
                    self.agent.stop()
                elif kind == "ping":
                    await ws.send_json({"type": "pong"})
        finally:
            self.clients.discard(ws)
        return ws

    def _save_image(self, data_url: str) -> str:
        try:
            head, _, body = data_url.partition(",")
            ext = "png" if "png" in head else "jpg"
            folder = WORK / "ekler"
            folder.mkdir(parents=True, exist_ok=True)
            file = folder / f"ek-{int(time.time() * 1000)}.{ext}"
            file.write_bytes(base64.b64decode(body))
            return str(file)
        except (ValueError, OSError):
            return ""

    async def status(self, _request):
        return web.json_response({"ad": NAME, "surum": __version__, "mesgul": self.agent.busy, "motorlar": await self.router.status(),
                                  "uzaktan": self.remote.state() if self.remote else {"acik": False}, "ayarlar": load(),
                                  "calisma_suresi": int(time.time() - self.started)})

    async def settings(self, request):
        if request.method == "POST":
            data = await request.json()
            result = save(data)
            if "uzaktan" in data:
                await self.toggle_remote(bool(data["uzaktan"]))
            if "klasor" in data and Path(data["klasor"]).is_dir():
                self.hands.cwd = data["klasor"]
            return web.json_response(result)
        return web.json_response(load())

    async def chats(self, request):
        if request.method == "POST":
            chat = store.new_chat()
            self.chat = chat
            return web.json_response(chat)
        return web.json_response(store.list_chats())

    async def chat_one(self, request):
        cid = request.match_info["cid"]
        if request.method == "DELETE":
            return web.json_response({"ok": store.delete_chat(cid)})
        chat = store.load_chat(cid)
        if not chat:
            return web.json_response({"hata": "yok"}, status=404)
        if not self.agent.busy:
            self.chat = chat
        return web.json_response({"id": chat["id"], "baslik": chat.get("baslik"), "olaylar": chat.get("olaylar", [])})

    async def memory(self, request):
        if request.method == "POST":
            store.remember((await request.json()).get("metin", ""))
        elif request.method == "DELETE":
            store.forget(int(request.query.get("i", -1)))
        return web.json_response(store.memory())

    async def vault(self, request):
        if request.method == "POST":
            data = await request.json()
            name = str(data.get("ad", "")).strip()[:60]
            if name and data.get("deger"):
                store.vault_set(name, str(data["deger"]), str(data.get("aciklama", ""))[:200])
                if name == "gemini_api":
                    save({"gemini_api_anahtar_var": True})
        elif request.method == "DELETE":
            store.vault_delete(request.query.get("ad", ""))
        return web.json_response(store.vault_list())

    async def gemini_login(self, _request):
        try:
            await self.router.gemini.show_login()
            return web.json_response({"ok": True})
        except Exception as error:  # noqa: BLE001
            return web.json_response({"ok": False, "hata": str(error)[:200]})

    async def health(self, _request):
        return web.json_response(await self.router.gemini.health())

    async def gemini_dom(self, _request):
        try:
            return web.Response(text=await self.router.gemini.dom())
        except Exception as error:  # noqa: BLE001
            return web.Response(text=str(error), status=500)

    async def screenshot(self, _request):
        try:
            import mss
            import mss.tools
            file = WORK / f"ekran-{int(time.time())}.png"
            with mss.mss() as shot:
                img = shot.grab(shot.monitors[0])
                png = mss.tools.to_png(img.rgb, img.size)
            file.write_bytes(png)
            return web.json_response({"yol": str(file), "veri": "data:image/png;base64," + base64.b64encode(png).decode()})
        except Exception as error:  # noqa: BLE001
            return web.json_response({"hata": str(error)}, status=500)

    async def remote_api(self, request):
        if request.method == "POST":
            data = await request.json()
            await self.toggle_remote(bool(data.get("acik")))
        return web.json_response(self.remote.state() if self.remote else {"acik": False})

    async def toggle_remote(self, on: bool) -> None:
        from .remote import Remote
        if on and not self.remote:
            self.remote = Remote(self)
            await self.remote.start()
        elif not on and self.remote:
            await self.remote.stop()
            self.remote = None
        save({"uzaktan": on})

    async def on_startup(self, _app):
        if load().get("uzaktan"):
            with contextlib.suppress(Exception):
                await self.toggle_remote(True)

    async def on_cleanup(self, _app):
        if self.remote:
            await self.remote.stop()
        self.hands.close()
        await self.router.close()

    def build(self) -> web.Application:
        app = web.Application(middlewares=[self.guard], client_max_size=50 * 1024 * 1024)
        app.router.add_get("/", self.index)
        app.router.add_static("/web/", WEB, show_index=False)
        app.router.add_get("/ws", self.ws)
        app.router.add_get("/api/durum", self.status)
        app.router.add_route("*", "/api/ayarlar", self.settings)
        app.router.add_route("*", "/api/sohbetler", self.chats)
        app.router.add_route("*", "/api/sohbet/{cid}", self.chat_one)
        app.router.add_route("*", "/api/hafiza", self.memory)
        app.router.add_route("*", "/api/kasa", self.vault)
        app.router.add_post("/api/gemini/giris", self.gemini_login)
        app.router.add_get("/api/gemini/saglik", self.health)
        app.router.add_get("/api/gemini/tani", self.gemini_dom)
        app.router.add_post("/api/ekran", self.screenshot)
        app.router.add_route("*", "/api/uzaktan", self.remote_api)
        app.on_startup.append(self.on_startup)
        app.on_cleanup.append(self.on_cleanup)
        return app


LOCKED = """<!doctype html><meta charset=utf-8><title>SkyComet</title><body style="background:#05060d;color:#cfd8ff;font:16px system-ui;display:grid;place-items:center;height:100vh;margin:0">
<div style="text-align:center"><h2>SkyComet kilitli</h2><p>Güvenlik için SkyComet'i masaüstü kısayolundan ya da <code>skycomet</code> komutuyla aç.</p></div>"""


def url(port: int) -> str:
    return f"http://127.0.0.1:{port}/?t={access_key()}"


def running(port: int) -> bool:
    import socket
    with socket.socket() as sock:
        sock.settimeout(0.4)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def serve(open_browser: bool = True, port: int | None = None) -> None:
    port = port or load()["port"]
    if running(port):
        if open_browser:
            open_window(port)
        print(f"SkyComet zaten çalışıyor: http://127.0.0.1:{port}")
        return
    if os.name == "nt":
        pass  # Windows varsayılanı zaten Proactor
    (HOME / "port").write_text(str(port), "utf-8")
    app = App(port)
    if open_browser:
        import threading
        threading.Timer(1.0, open_window, [port]).start()
    print(f"SkyComet {__version__} → http://127.0.0.1:{port}")
    web.run_app(app.build(), host="127.0.0.1", port=port, print=None, access_log=None)


def open_window(port: int) -> None:
    """Uygulama penceresi gibi açar (adres çubuğu olmadan): Edge ya da Chrome --app."""
    target = url(port)
    for exe in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                r"C:\Program Files\Google\Chrome\Application\chrome.exe"):
        if Path(exe).exists():
            import subprocess
            profile = HOME / "pencere-profil"
            subprocess.Popen([exe, f"--app={target}", f"--user-data-dir={profile}", "--window-size=1440,920",
                              "--no-first-run", "--no-default-browser-check"], close_fds=True)
            return
    webbrowser.open(target)
