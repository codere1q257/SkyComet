"""SkyComet terminali: aynı ajana bağlanır, renkli ve animasyonlu çalışır.

  skycomet            pencereyi açar
  skycomet cli        terminalde sohbet
  skycomet "görev"    tek görev çalıştırıp çıkar
"""
from __future__ import annotations

import asyncio
import json
import math
import os
import random
import shutil
import subprocess
import sys
import time

import aiohttp

from . import __version__
from .config import HOME, load
from .server import access_key, running

if os.name == "nt":
    os.system("")  # ANSI renklerini aç
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        sys.stdin.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except (AttributeError, OSError):
        pass

R = "\x1b[0m"
B = "\x1b[1m"
DIM = "\x1b[2m"


def rgb(r: int, g: int, b: int) -> str:
    return f"\x1b[38;2;{r};{g};{b}m"


CYAN, VIOLET, PINK, GOLD, GREEN, RED, GREY = rgb(169, 226, 255), rgb(230, 240, 250), rgb(169, 226, 255), rgb(255, 173, 66), rgb(93, 255, 176), rgb(255, 59, 78), rgb(108, 117, 132)

LOGO = r"""
   ███████╗██╗  ██╗██╗   ██╗ ██████╗ ██████╗ ███╗   ███╗███████╗████████╗
   ██╔════╝██║ ██╔╝╚██╗ ██╔╝██╔════╝██╔═══██╗████╗ ████║██╔════╝╚══██╔══╝
   ███████╗█████╔╝  ╚████╔╝ ██║     ██║   ██║██╔████╔██║█████╗     ██║
   ╚════██║██╔═██╗   ╚██╔╝  ██║     ██║   ██║██║╚██╔╝██║██╔══╝     ██║
   ███████║██║  ██╗   ██║   ╚██████╗╚██████╔╝██║ ╚═╝ ██║███████╗   ██║
   ╚══════╝╚═╝  ╚═╝   ╚═╝    ╚═════╝ ╚═════╝ ╚═╝     ╚═╝╚══════╝   ╚═╝"""


def gradient(text: str, phase: float = 0.0) -> str:
    out = []
    for i, ch in enumerate(text):
        t = (i / 70 + phase) % 1
        k = 0.5 + 0.5 * math.sin(6.28 * t)
        r = int(120 + 135 * k)
        g = int(170 + 85 * k)
        b = 255
        out.append(f"{rgb(r, g, b)}{ch}")
    return "".join(out) + R


def intro() -> None:
    width = shutil.get_terminal_size((100, 30)).columns
    lines = LOGO.strip("\n").split("\n")
    # Kuyruklu yıldız ekranı geçer
    for x in range(0, min(width - 4, 90), 3):
        trail = "".join(rgb(60 + i * 16, 90 + i * 13, 120 + i * 11) + "━" for i in range(min(x, 12)))
        sys.stdout.write(f"\r{' ' * max(0, x - 12)}{trail}{rgb(240, 250, 255)}✦{R}   ")
        sys.stdout.flush()
        time.sleep(0.008)
    sys.stdout.write("\r" + " " * width + "\r")
    for frame in range(len(lines)):
        print(gradient(lines[frame], frame * 0.04))
        time.sleep(0.03)
    print(f"\n   {GREY}v{__version__} · yaz ya da söyle, bilgisayarında yapsın · {CYAN}/yardim{GREY} komutlar{R}\n")


SPIN = ["✦  ·  ·", "·  ✦  ·", "·  ·  ✦", "·  ✦  ·"]
STATE_TEXT = {"dusun": "düşünüyor", "calis": "çalışıyor", "sor": "senden onay bekliyor", "konus": "yazıyor"}


class Terminal:
    def __init__(self, port: int) -> None:
        self.port = port
        self.ws: aiohttp.ClientWebSocketResponse | None = None
        self.chat = ""
        self.state = ""
        self.printed = ""
        self.spin_task: asyncio.Task | None = None
        self.done = asyncio.Event()
        self.prompt_lock = asyncio.Lock()
        self.line_open = False

    # ---------------------------------------------------------- çizim --
    def clear_spin(self) -> None:
        if self.line_open:
            sys.stdout.write("\r\x1b[2K")
            self.line_open = False

    async def spinner(self) -> None:
        if not sys.stdout.isatty():
            return
        i = 0
        while True:
            await asyncio.sleep(0.12)
            if self.state in STATE_TEXT and not self.printed:
                frame = SPIN[i % len(SPIN)]
                i += 1
                sys.stdout.write(f"\r\x1b[2K  {gradient(frame, i * 0.05)} {GREY}SkyComet {STATE_TEXT[self.state]}…{R}")
                sys.stdout.flush()
                self.line_open = True

    def write_delta(self, text: str) -> None:
        if not text:
            if self.printed:
                print()
            self.printed = ""
            return
        self.clear_spin()
        if not self.printed:
            sys.stdout.write(f"\n{VIOLET}◆ {R}")
        if text.startswith(self.printed):
            sys.stdout.write(text[len(self.printed):])
        else:
            sys.stdout.write("\n" + text)
        sys.stdout.flush()
        self.printed = text

    async def ask_line(self, prompt: str) -> str:
        loop = asyncio.get_running_loop()
        async with self.prompt_lock:
            self.clear_spin()
            return (await loop.run_in_executor(None, lambda: input(prompt))).strip()

    # ---------------------------------------------------------- olaylar --
    async def handle(self, event: dict) -> None:
        kind = event.get("type")
        if kind == "hello":
            self.chat = event.get("chat", "")
        elif kind == "chat":
            self.chat = event["id"]
        elif kind == "state":
            self.state = event["state"]
        elif kind == "delta":
            self.write_delta(event.get("text", ""))
        elif kind == "note":
            self.clear_spin()
            print(f"\n{GREY}› {event['text']}{R}")
        elif kind == "engine":
            self.clear_spin()
            print(f"{DIM}{GREY}  ⟡ {event['name']}{R}")
        elif kind == "tool_start":
            self.clear_spin()
            code = event["code"].splitlines()
            head = f"{CYAN}┌─ {event['kind']}{R}" + (f" {RED}⚠ riskli{R}" if event.get("risk") else "")
            print(f"\n{head}")
            for line in code[:14]:
                print(f"{CYAN}│{R} {DIM}{line[:160]}{R}")
            if len(code) > 14:
                print(f"{CYAN}│{R} {GREY}… {len(code) - 14} satır daha{R}")
        elif kind == "tool_output":
            self.clear_spin()
            for line in event["chunk"].rstrip("\n").split("\n"):
                print(f"{CYAN}│{R} {line[:220]}")
        elif kind == "tool_end":
            self.clear_spin()
            mark = f"{GREEN}✔ tamam{R}" if event.get("ok") else (f"{GOLD}⊘ reddedildi{R}" if event.get("refused") else f"{RED}✖ hata{R}")
            print(f"{CYAN}└─{R} {mark} {GREY}{event.get('ms', 0) / 1000:.1f} sn{R}")
        elif kind == "notice":
            self.clear_spin()
            print(f"\n{GOLD}✧ {event['text']}{R}")
        elif kind == "error":
            self.clear_spin()
            print(f"\n{RED}✖ {event['text']}{R}")
        elif kind == "confirm":
            risk = event.get("risk", {})
            self.clear_spin()
            print(f"\n{RED}{B}⚠ Onay gerekiyor{R} {GOLD}{', '.join(risk.get('nedenler', []))}{R}")
            for line in risk.get("satirlar", [])[:6]:
                print(f"  {RED}›{R} {line}")
            value = await self.ask_line(f"{B}Çalıştırılsın mı? [e/H] {R}")
            await self.send({"type": "answer", "id": event["id"], "value": value.lower() in ("e", "evet", "y", "yes")})
        elif kind == "question":
            print(f"\n{VIOLET}? {event['text']}{R}")
            for i, opt in enumerate(event.get("options", []), 1):
                print(f"  {CYAN}{i}.{R} {opt}")
            value = await self.ask_line(f"{B}Yanıt: {R}")
            opts = event.get("options", [])
            if value.isdigit() and 0 < int(value) <= len(opts):
                value = opts[int(value) - 1]
            await self.send({"type": "answer", "id": event["id"], "value": value})
        elif kind == "secret":
            import getpass
            loop = asyncio.get_running_loop()
            async with self.prompt_lock:
                self.clear_spin()
                print(f"\n{GOLD}[gizli] {event['name']}{R} {GREY}{event.get('about', '')}{R}")
                value = await loop.run_in_executor(None, lambda: getpass.getpass("Gizli değer (görünmez): "))
            await self.send({"type": "answer", "id": event["id"], "value": value})
        elif kind == "done":
            self.clear_spin()
            if self.printed:
                print("\n")
            self.printed = ""
            self.state = ""
            self.done.set()

    async def send(self, data: dict) -> None:
        if self.ws and not self.ws.closed:
            await self.ws.send_str(json.dumps(data, ensure_ascii=False))

    async def listen(self) -> None:
        assert self.ws
        async for msg in self.ws:
            if msg.type == aiohttp.WSMsgType.TEXT:
                try:
                    await self.handle(json.loads(msg.data))
                except Exception as error:  # noqa: BLE001
                    print(f"{RED}{error}{R}")

    # ------------------------------------------------------------ komutlar --
    async def api(self, method: str, path: str, **kw):
        async with aiohttp.ClientSession(headers={"X-SkyComet-Key": access_key()}) as http:
            async with http.request(method, f"http://127.0.0.1:{self.port}{path}", **kw) as r:
                return await r.json(content_type=None)

    async def command(self, line: str) -> bool:
        name, _, arg = line[1:].partition(" ")
        arg = arg.strip()
        if name in ("cik", "çık", "q", "exit"):
            return False
        if name == "yardim":
            print(f"""{CYAN}/yeni{R} yeni sohbet   {CYAN}/dur{R} çalışan görevi durdur   {CYAN}/mod{R} siki|normal|tam|plan
{CYAN}/motor{R} otomatik|gemini-web|github-models|gemini-api   {CYAN}/klasor{R} <yol>   {CYAN}/ekran{R} ekran görüntüsü ekle
{CYAN}/hafiza{R} [not]   {CYAN}/gecmis{R} sohbetler   {CYAN}/ac{R} <no> sohbeti aç   {CYAN}/pencere{R} arayüzü aç
{CYAN}/uzaktan{R} ac|kapat   {CYAN}/durum{R}   {CYAN}/gemini{R} giriş penceresi   {CYAN}/cik{R}""")
        elif name == "yeni":
            chat = await self.api("POST", "/api/sohbetler")
            self.chat = chat["id"]
            print(f"{GREEN}✦ Yeni sohbet{R}")
        elif name == "dur":
            await self.send({"type": "stop"})
        elif name in ("mod", "motor", "klasor") and arg:
            key = {"mod": "mod", "motor": "motor", "klasor": "klasor"}[name]
            data = await self.api("POST", "/api/ayarlar", json={key: arg})
            print(f"{GREEN}✦ {key}: {data.get(key)}{R}")
        elif name == "hafiza":
            data = await self.api("POST" if arg else "GET", "/api/hafiza", **({"json": {"metin": arg}} if arg else {}))
            for i, item in enumerate(data):
                print(f"  {GREY}{i}.{R} {item['metin']}")
        elif name == "gecmis":
            for i, item in enumerate((await self.api("GET", "/api/sohbetler"))[:20], 1):
                print(f"  {CYAN}{i:>2}.{R} {item['baslik'][:70]} {GREY}({item['adet']} mesaj){R}")
        elif name == "ac" and arg.isdigit():
            items = await self.api("GET", "/api/sohbetler")
            if 0 < int(arg) <= len(items):
                self.chat = items[int(arg) - 1]["id"]
                await self.api("GET", f"/api/sohbet/{self.chat}")
                print(f"{GREEN}✦ {items[int(arg) - 1]['baslik']}{R}")
        elif name == "ekran":
            data = await self.api("POST", "/api/ekran")
            self.pending_images = [data["veri"]] if data.get("veri") else []
            print(f"{GREEN}✦ Ekran görüntüsü sonraki mesaja eklenecek{R}")
        elif name == "pencere":
            from .server import open_window
            open_window(self.port)
        elif name == "uzaktan":
            data = await self.api("POST", "/api/uzaktan", json={"acik": arg != "kapat"})
            print(f"{GREEN}✦ Uzaktan: {'açık ' + data.get('konu', '') if data.get('acik') else 'kapalı'}{R} {RED}{data.get('hata', '')}{R}")
        elif name == "gemini":
            await self.api("POST", "/api/gemini/giris")
            print(f"{GREEN}✦ Gemini penceresi açıldı; giriş yap.{R}")
        elif name == "durum":
            data = await self.api("GET", "/api/durum")
            print(f"  mod {CYAN}{data['ayarlar']['mod']}{R} · motor {CYAN}{data['ayarlar']['motor']}{R} · klasör {data['ayarlar']['klasor']}")
            for e in data["motorlar"]:
                print(f"  {GREEN + '●' + R if e['hazir'] and not e['dinlenme'] else GOLD + '●' + R if e['hazir'] else GREY + '○' + R} {e['ad']}" + (f" {GREY}(dinleniyor {e['dinlenme']} sn){R}" if e["dinlenme"] else ""))
        else:
            print(f"{GREY}Bilinmeyen komut. /yardim{R}")
        return True

    async def run(self, once: str | None = None) -> None:
        self.pending_images: list[str] = []
        async with aiohttp.ClientSession() as http:
            self.ws = await http.ws_connect(f"http://127.0.0.1:{self.port}/ws", headers={"X-SkyComet-Key": access_key()}, heartbeat=25)
            listener = asyncio.create_task(self.listen())
            self.spin_task = asyncio.create_task(self.spinner())
            await asyncio.sleep(0.2)
            if once:
                self.done.clear()
                await self.send({"type": "task", "chat": self.chat, "text": once})
                await self.done.wait()
            else:
                while True:
                    try:
                        line = await self.ask_line(f"{gradient('❯', random.random())} ")
                    except (EOFError, KeyboardInterrupt):
                        break
                    if not line:
                        continue
                    if line.startswith("/"):
                        if not await self.command(line):
                            break
                        continue
                    self.done.clear()
                    await self.send({"type": "task", "chat": self.chat, "text": line, "images": self.pending_images})
                    self.pending_images = []
                    try:
                        await self.done.wait()
                    except KeyboardInterrupt:
                        await self.send({"type": "stop"})
            listener.cancel()
            self.spin_task.cancel()
            await self.ws.close()


def ensure_server(port: int) -> None:
    if running(port):
        return
    exe = sys.executable
    pyw = os.path.join(os.path.dirname(exe), "pythonw.exe")
    flags = 0x08000000 | 0x00000008 if os.name == "nt" else 0  # gizli + bağımsız
    log = open(HOME / "sunucu.log", "a", encoding="utf-8")  # noqa: SIM115
    subprocess.Popen([pyw if os.path.exists(pyw) else exe, "-m", "skycomet", "sunucu"], cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     stdout=log, stderr=log, stdin=subprocess.DEVNULL, creationflags=flags, close_fds=True)
    for _ in range(80):
        time.sleep(0.25)
        if running(port):
            return
    raise SystemExit("SkyComet sunucusu başlamadı. Ayrıntı: " + str(HOME / "sunucu.log"))


def main(args: list[str]) -> None:
    port = load()["port"]
    once = " ".join(args).strip() or None
    if not once:
        intro()
    ensure_server(port)
    if os.name == "nt":
        pass  # Windows varsayılanı zaten Proactor
    try:
        asyncio.run(Terminal(port).run(once))
    except KeyboardInterrupt:
        pass
    print(f"{GREY}Görüşürüz ✦{R}")
