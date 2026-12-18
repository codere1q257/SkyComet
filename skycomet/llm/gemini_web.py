"""Gemini, kullanıcının tarayıcıdaki hesabıyla (gemini.google.com).

Comet çerezleri alıp Gemini'nin iç adresine istek atıyordu; çerez yenilenince ya da Google değiştirince kopuyordu.
SkyComet gerçek Chrome'u kendi profiliyle açar, sayfayı bir insan gibi kullanır:
- Sohbet açık kalır; her adımda yalnız yeni çıktı gönderilir (hızlı).
- Yanıt, kod blokları dilleriyle birlikte Markdown olarak okunur.
- Kutu/düğme bulunamazsa yedek seçiciler; sayfa takılırsa yenileme; oturum kapandıysa pencere öne gelir.
"""
from __future__ import annotations

import asyncio
import os
import shutil
import time
from pathlib import Path

from ..config import HOME, load
from . import Dialog, Engine, EngineError, TextFn, flatten

APP = "https://gemini.google.com/app"
PROFILE = HOME / "gemini-profil"
COMET_PROFILE = Path.home() / ".gemini-terminal" / "gemini-login-profile"
HIDDEN_POS = "--window-position=-32000,-32000"

COMPOSER = [
    "rich-textarea .ql-editor[contenteditable='true']",
    "div.ql-editor[contenteditable='true']",
    "[contenteditable='true'][role='textbox']",
    "[contenteditable='true'][aria-label]",
    "textarea",
]
SEND = [
    "button.send-button:not([disabled])",
    "button[aria-label*='Send' i]:not([disabled])",
    "button[aria-label*='Gönder' i]:not([disabled])",
    "button[aria-label*='İstem gönder' i]:not([disabled])",
]
STOP = "button[aria-label*='Stop' i], button[aria-label*='Durdur' i], button.stop, .send-button.stop"

# Son model yanıtını Markdown'a çevirir; kod bloklarının dilini başlığından ya da sınıfından bulur.
READ_JS = r"""
() => {
  const nodes = [...document.querySelectorAll('model-response, .model-response-text, message-content.model-response-text')];
  const responses = nodes.filter(n => !nodes.some(o => o !== n && o.contains(n)));
  const outer = responses[responses.length - 1];
  // Asıl yanıt iç markdown alanındadır; dış kutuda gizli başlık ("Gemini şunu dedi") ve sohbet özeti de durur.
  const last = outer && (outer.querySelector('message-content .markdown, .markdown-main-panel, .markdown, message-content') || outer);
  const stop = document.querySelector("button[aria-label*='Stop' i], button[aria-label*='Durdur' i], .send-button.stop");
  const limit = /(limit|sınır|sinir)[^.]{0,60}(reached|ulaştı|doldu|dolu)|try again later|daha sonra tekrar dene/i;
  const out = { count: responses.length, text: '', streaming: Boolean(stop), url: location.href, login: false, limit: false };
  const body = document.body ? document.body.innerText.slice(0, 3000) : '';
  out.login = /\b(Sign in|Oturum aç|Giriş yap)\b/.test(body) && !document.querySelector("[contenteditable='true']");
  if (!last) return out;
  const langOf = (pre) => {
    const block = pre.closest('code-block, .code-block') || pre.parentElement;
    const head = block && block.querySelector('.code-block-decoration, .code-block-header, [class*="header"] span, span');
    const cls = (pre.querySelector('code') || pre).className || '';
    const m = cls.match(/language-([\w+#-]+)/);
    let lang = (m && m[1]) || (head && head.innerText.trim()) || '';
    return lang.split(/\s/)[0].toLowerCase().replace(/[^a-z0-9+#-]/g, '');
  };
  const md = (el) => {
    let s = '';
    for (const n of el.childNodes) {
      if (n.nodeType === 3) { s += n.textContent; continue; }
      if (n.nodeType !== 1) continue;
      const t = n.tagName;
      if (t === 'PRE') { s += '\n```' + langOf(n) + '\n' + (n.innerText || '').replace(/\n$/, '') + '\n```\n'; continue; }
      if (t === 'CODE-BLOCK' || n.classList.contains('code-block')) {
        const pre = n.querySelector('pre');
        if (pre) { s += '\n```' + langOf(pre) + '\n' + (pre.innerText || '').replace(/\n$/, '') + '\n```\n'; continue; }
      }
      if (n.matches('.code-block-decoration, button, mat-icon, .button-container, sources-list, .response-footer, .cdk-visually-hidden, [class*="visually-hidden"], [class*="screen-reader"], [aria-hidden="true"], [hidden]')) continue;
      if (t === 'BR') { s += '\n'; continue; }
      if (t === 'CODE') { s += '`' + n.innerText + '`'; continue; }
      if (t === 'STRONG' || t === 'B') { s += '**' + md(n) + '**'; continue; }
      if (t === 'EM' || t === 'I') { s += '*' + md(n) + '*'; continue; }
      if (/^H[1-6]$/.test(t)) { s += '\n' + '#'.repeat(+t[1]) + ' ' + md(n).trim() + '\n'; continue; }
      if (t === 'LI') { const ol = n.parentElement && n.parentElement.tagName === 'OL'; s += '\n' + (ol ? ([...n.parentElement.children].indexOf(n) + 1) + '. ' : '- ') + md(n).trim(); continue; }
      if (t === 'UL' || t === 'OL') { s += md(n) + '\n'; continue; }
      if (t === 'TABLE') {
        const rows = [...n.querySelectorAll('tr')].map(r => '| ' + [...r.children].map(c => c.innerText.trim().replace(/\|/g, '\\|')).join(' | ') + ' |');
        if (rows.length) rows.splice(1, 0, '|' + ' --- |'.repeat(rows[0].split(' | ').length));
        s += '\n' + rows.join('\n') + '\n'; continue;
      }
      if (t === 'A') { s += '[' + n.innerText + '](' + n.href + ')'; continue; }
      if (t === 'P' || t === 'DIV' || t === 'SECTION') { s += '\n' + md(n) + '\n'; continue; }
      s += md(n);
    }
    return s;
  };
  out.text = md(last).replace(/^\s*#{1,6}\s*Gemini (şunu dedi|said):?\s*/i, '').replace(/\n{3,}/g, '\n\n').trim();
  out.limit = limit.test(out.text) && out.text.length < 400;
  return out;
}
"""


def import_comet_profile() -> bool:
    """Comet'teki Gemini girişini SkyComet'e kopyalar (Comet'e dokunmaz). İlk açılışta bir kez."""
    if PROFILE.exists() or not COMET_PROFILE.exists():
        return False
    skip = {"Cache", "Code Cache", "GPUCache", "ShaderCache", "GrShaderCache", "Crashpad", "CacheStorage", "DawnCache", "component_crx_cache"}

    def ignore(_dir, names):
        return [n for n in names if n in skip or n.startswith("Singleton") or n.endswith(".lock") or n == "lockfile"]

    try:
        shutil.copytree(COMET_PROFILE, PROFILE, ignore=ignore, ignore_dangling_symlinks=True, dirs_exist_ok=True)
        return True
    except shutil.Error:
        return True  # kilitli birkaç dosya atlanır; giriş çerezleri yine gelir
    except OSError:
        return False


def _chrome() -> str | None:
    for path in (r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                 r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                 os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
                 r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"):
        if Path(path).exists():
            return path
    return None


class GeminiWeb(Engine):
    id = "gemini-web"
    name = "Gemini"
    stateful = True

    def __init__(self, notify=None) -> None:
        self.pw = None
        self.context = None
        self.page = None
        self.lock = asyncio.Lock()
        self.notify = notify or (lambda text: None)
        self.visible = False
        self.last_send = 0.0

    async def available(self) -> bool:
        return _chrome() is not None

    # ---------------------------------------------------------- tarayıcı --
    async def _ensure(self) -> None:
        if self.context and self.page and not self.page.is_closed():
            return
        await self.close()
        from playwright.async_api import async_playwright
        if import_comet_profile():
            self.notify("Comet'teki Gemini girişi SkyComet'e kopyalandı.")
        PROFILE.mkdir(parents=True, exist_ok=True)
        show = load().get("gemini_pencere", False)
        args = ["--no-first-run", "--no-default-browser-check", "--disable-blink-features=AutomationControlled",
                "--window-size=1100,900"]
        if not show:
            args.append(HIDDEN_POS)
        self.pw = await async_playwright().start()
        try:
            self.context = await self.pw.chromium.launch_persistent_context(
                str(PROFILE), executable_path=_chrome(), headless=False, args=args, no_viewport=True,
                ignore_default_args=["--enable-automation"], locale="tr-TR",
            )
        except Exception as error:  # noqa: BLE001
            await self.close()
            text = str(error)
            if "user data directory is already in use" in text.lower() or "ProcessSingleton" in text:
                raise EngineError("Gemini profili başka bir pencerede açık. SkyComet'in açtığı Chrome penceresini kapatıp yeniden dene.", "bozuk") from error
            raise EngineError(f"Chrome açılamadı: {text[:200]}", "bozuk") from error
        self.visible = show
        self.context.on("close", lambda *_: setattr(self, "page", None))
        self.page = self.context.pages[0] if self.context.pages else await self.context.new_page()

    async def _window(self, show: bool) -> None:
        """Pencereyi öne getirir ya da ekran dışına saklar (CDP)."""
        if not self.page or self.visible == show:
            return
        try:
            cdp = await self.context.new_cdp_session(self.page)
            info = await cdp.send("Browser.getWindowForTarget")
            bounds = {"left": 120, "top": 60, "width": 1100, "height": 900, "windowState": "normal"} if show else {"left": -32000, "top": -32000}
            await cdp.send("Browser.setWindowBounds", {"windowId": info["windowId"], "bounds": bounds})
            if show:
                await self.page.bring_to_front()
            self.visible = show
        except Exception:  # noqa: BLE001
            pass

    async def show_login(self) -> None:
        async with self.lock:
            await self._ensure()
            if "gemini.google.com" not in self.page.url:
                await self.page.goto(APP, wait_until="domcontentloaded")
            await self._window(True)

    async def _composer(self, timeout: float = 25):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            for selector in COMPOSER:
                loc = self.page.locator(selector).last
                try:
                    if await loc.count() and await loc.is_visible():
                        return loc
                except Exception:  # noqa: BLE001
                    pass
            state = await self._read()
            if state.get("login"):
                raise EngineError("Gemini'de oturum kapalı.", "giris")
            await asyncio.sleep(0.4)
        raise EngineError("Gemini yazı kutusu bulunamadı (sayfa değişmiş olabilir).", "bozuk")

    async def _read(self) -> dict:
        try:
            return await self.page.evaluate(READ_JS)
        except Exception:  # noqa: BLE001
            return {"count": 0, "text": "", "streaming": False, "url": "", "login": False, "limit": False}

    async def _open(self, place: str) -> None:
        target = place or APP
        current = self.page.url
        if place and current.split("?")[0] == place.split("?")[0]:
            return
        if not place and current.rstrip("/").endswith("/app") and (await self._read())["count"] == 0:
            return
        await self.page.goto(target, wait_until="domcontentloaded", timeout=45_000)

    async def _send(self, text: str) -> None:
        box = await self._composer()
        await box.click()
        await self.page.keyboard.press("Control+A")
        await self.page.keyboard.press("Delete")
        await self.page.keyboard.insert_text(text)
        await asyncio.sleep(0.25)
        for selector in SEND:
            button = self.page.locator(selector).last
            try:
                if await button.count() and await button.is_enabled():
                    await button.click(timeout=4000)
                    return
            except Exception:  # noqa: BLE001
                continue
        await self.page.keyboard.press("Enter")

    # ------------------------------------------------------------- iste --
    async def ask(self, dialog: Dialog, *, on_text: TextFn, cancel: asyncio.Event) -> str:
        async with self.lock:
            for attempt in range(3):
                try:
                    return await self._ask_once(dialog, on_text=on_text, cancel=cancel, fresh=attempt > 0)
                except EngineError as error:
                    if error.kind == "giris":
                        await self._window(True)
                        self.notify("Gemini'de oturumun kapalı. Açılan Chrome penceresinde Google hesabınla giriş yap; ben bekliyorum.")
                        if await self._wait_login(cancel):
                            continue
                        raise
                    if error.kind == "sinir" or attempt == 2:
                        raise
                    self.notify("Gemini sayfası takıldı, yenileyip kaldığım yerden sürdürüyorum.")
                except EngineError:
                    raise
                except Exception as error:  # noqa: BLE001  (Playwright hataları)
                    if attempt == 2:
                        raise EngineError(f"Gemini sayfası yanıt vermedi: {str(error)[:160]}", "bozuk") from error
                    self.page = None
                    self.notify("Gemini bağlantısı koptu, yeniden kuruyorum.")
            raise EngineError("Gemini yanıt vermedi.", "bozuk")

    async def _wait_login(self, cancel: asyncio.Event, minutes: int = 10) -> bool:
        end = time.monotonic() + minutes * 60
        while time.monotonic() < end and not cancel.is_set():
            await asyncio.sleep(2)
            try:
                if "gemini.google.com" not in self.page.url:
                    continue
                for selector in COMPOSER[:3]:
                    if await self.page.locator(selector).count():
                        await self._window(load().get("gemini_pencere", False))
                        self.notify("Gemini girişi tamam, devam ediyorum.")
                        return True
            except Exception:  # noqa: BLE001
                return False
        return False

    async def _ask_once(self, dialog: Dialog, *, on_text: TextFn, cancel: asyncio.Event, fresh: bool) -> str:
        await self._ensure()
        place = "" if fresh else dialog.places.get(self.id, "")
        seen = 0 if fresh or not place else dialog.cursor.get(self.id, 0)
        await self._open(place)
        if fresh and dialog.places.get(self.id):
            dialog.places.pop(self.id, None)
            seen = 0
        if seen == 0:
            message = f"{dialog.system}\n\n=== KONUŞMA ===\n\n{flatten(dialog)}\n\n=== ŞİMDİ ===\nSon mesajı karşıla."
        else:
            message = flatten(dialog, seen)
        await self._composer()
        before = await self._read()
        # Aynı hesaba arka arkaya çok hızlı istek gitmesin.
        gap = time.monotonic() - self.last_send
        if gap < 1.2:
            await asyncio.sleep(1.2 - gap)
        await self._send(message)
        self.last_send = time.monotonic()
        text = await self._wait_answer(before["count"], on_text, cancel)
        state = await self._read()
        if "/app/" in state.get("url", ""):
            dialog.places[self.id] = state["url"]
        dialog.cursor[self.id] = len(dialog.turns) + 1  # yanıt da eklenecek
        return text

    async def _wait_answer(self, before: int, on_text: TextFn, cancel: asyncio.Event) -> str:
        start = time.monotonic()
        last, stable_since, shown = "", 0.0, ""
        while True:
            if cancel.is_set():
                try:
                    await self.page.locator(STOP).first.click(timeout=1500)
                except Exception:  # noqa: BLE001
                    pass
                return ""
            state = await self._read()
            if state.get("login"):
                raise EngineError("Gemini'de oturum kapalı.", "giris")
            text = state["text"] if state["count"] > before else ""
            if state.get("limit"):
                raise EngineError(f"Gemini kullanım sınırı: {text[:200]}", "sinir")
            if text and text != shown:
                shown = text
                on_text(text)
            if text != last:
                last, stable_since = text, time.monotonic()
            elif text and not state["streaming"] and time.monotonic() - stable_since > 1.1:
                return text
            elapsed = time.monotonic() - start
            if not text and elapsed > 90:
                raise EngineError("Gemini 90 saniyede yanıt yazmaya başlamadı.", "yogun")
            if elapsed > 600:
                if text:
                    return text
                raise EngineError("Gemini yanıtı 10 dakikada bitmedi.", "yogun")
            await asyncio.sleep(0.25)

    async def dom(self) -> str:
        """Tanı: son yanıtın HTML iskeleti (seçiciler bozulursa neyin değiştiğini görmek için)."""
        async with self.lock:
            await self._ensure()
            return await self.page.evaluate(r"""() => {
              const all = [...document.querySelectorAll('model-response, .model-response-text')];
              const last = all[all.length - 1];
              if (!last) return 'yanıt yok';
              const walk = (n, d) => n.nodeType === 3 ? (n.textContent.trim() ? '  '.repeat(d) + JSON.stringify(n.textContent.trim().slice(0, 60)) + '\n' : '')
                : n.nodeType !== 1 ? '' : '  '.repeat(d) + '<' + n.tagName.toLowerCase() + (n.className && typeof n.className === 'string' ? '.' + n.className.trim().split(/\s+/).join('.') : '') + (n.getAttribute('aria-hidden') ? ' aria-hidden' : '') + '>\n' + [...n.childNodes].map(c => walk(c, d + 1)).join('');
              return walk(last, 0).slice(0, 12000);
            }""")

    async def health(self) -> dict:
        """Açılış testi: tarayıcı, oturum ve yazı kutusu."""
        try:
            async with self.lock:
                await self._ensure()
                if "gemini.google.com" not in self.page.url:
                    await self.page.goto(APP, wait_until="domcontentloaded", timeout=45_000)
                await self._composer(timeout=20)
            return {"ok": True, "metin": "Gemini hazır"}
        except EngineError as error:
            return {"ok": False, "tur": error.kind, "metin": str(error)}
        except Exception as error:  # noqa: BLE001
            return {"ok": False, "tur": "bozuk", "metin": str(error)[:200]}

    async def close(self) -> None:
        for closer in (getattr(self.context, "close", None), getattr(self.pw, "stop", None)):
            if closer:
                try:
                    await closer()
                except Exception:  # noqa: BLE001
                    pass
        self.context = self.pw = self.page = None
