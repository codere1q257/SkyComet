"""Uzaktan bağlantı: telefondan ya da başka bir bilgisayardan GitHub üzerinden görev ver.

Aracı, kullanıcının kendi GitHub hesabındaki GİZLİ bir depodur (skycomet-uzaktan). Bilgisayar internete açılmaz,
bağlantı noktası açılmaz, ek sunucu yoktur; yalnız GitHub'a giden şifreli istekler vardır.

Görev verme yolları:
  1. "SkyComet Görevler" konusuna yorum yaz (GitHub uygulaması ya da web).
  2. Actions sekmesinden "SkyComet görev" iş akışını çalıştır (workflow_dispatch; YAML depoya kurulur).

Güvenlik:
  - Yalnız depo sahibinin yorumu görev sayılır; Actions yorumunda iş akışını başlatanın sahip olduğu API'den doğrulanır.
  - Depo herkese açık olursa ya da başka bir ortak eklenirse uzaktan bağlantı kendini kapatır.
  - Uzaktan görevler hiçbir zaman "tam" modda çalışmaz; riskli adım tek kullanımlık 6 haneli kodla onaylanır.
  - Dakikada en çok 4 görev; gelen her şey denetim kaydına yazılır; "uzaktan kapat" bağlantıyı keser.
"""
from __future__ import annotations

import asyncio
import contextlib
import re
import secrets
import time

import aiohttp

from . import store
from .config import HOME, load, read_json, write_json
from .llm.http_engines import github_token

REPO = "skycomet-uzaktan"
STATE = HOME / "uzaktan.json"
MARK = "<!-- skycomet -->"
TICK = 6
API = "https://api.github.com"

WELCOME = f"""{MARK}
## SkyComet görevler

Bu konuya **yorum yaz**, bilgisayarındaki SkyComet yapsın.

- Görevi kendi cümlenle yaz. Örnek: `masaüstümdeki son Excel dosyasını özetle`
- `dur` çalışan görevi durdurur · `yeni` yeni sohbet açar · `ekran` ekran görüntüsü yollar · `durum` bilgisayarın özetini verir
- Riskli adımda sana 6 haneli kod sorulur: `onay 123456` ya da `hayır 123456` yaz.
- `uzaktan kapat` uzaktan bağlantıyı tamamen kapatır (yeniden açmak için bilgisayardan Ayarlar).

Ya da **Actions → SkyComet görev → Run workflow** ile görevi yaz.

> Güvenlik: Bu depoyu herkese açık yapma, kimseyi ortak ekleme. GitHub hesabında iki adımlı doğrulama açık olsun.
"""

WORKFLOW = """name: SkyComet görev
run-name: "SkyComet: ${{ inputs.gorev }}"
on:
  workflow_dispatch:
    inputs:
      gorev:
        description: "SkyComet ne yapsın?"
        required: true
        type: string
permissions:
  issues: write
  contents: read
jobs:
  gonder:
    runs-on: ubuntu-latest
    timeout-minutes: 2
    steps:
      - name: Görevi SkyComet konusuna yaz
        env:
          GH_TOKEN: ${{ github.token }}
          GOREV: ${{ inputs.gorev }}
          ISSUE: __ISSUE__
        run: |
          printf '<!-- skycomet-run:%s -->\\n%s\\n' "$GITHUB_RUN_ID" "$GOREV" > govde.md
          gh issue comment "$ISSUE" --repo "$GITHUB_REPOSITORY" --body-file govde.md
"""


class Remote:
    def __init__(self, app) -> None:
        self.app = app
        self.owner = ""
        self.issue = 0
        self.task: asyncio.Task | None = None
        self.http: aiohttp.ClientSession | None = None
        self.since = ""
        self.error = ""
        self.recent: list[float] = []
        self.waiting: dict[str, asyncio.Future] = {}
        self.buffer: list[str] = []
        self.steps: list[str] = []
        self.final = ""

    def state(self) -> dict:
        return {"acik": bool(self.task and not self.task.done()), "depo": f"{self.owner}/{REPO}" if self.owner else "",
                "konu": f"https://github.com/{self.owner}/{REPO}/issues/{self.issue}" if self.issue else "", "hata": self.error}

    # ---------------------------------------------------------------- API --
    async def api(self, method: str, path: str, **kwargs):
        assert self.http
        headers = {"Authorization": f"Bearer {github_token()}", "Accept": "application/vnd.github+json",
                   "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "SkyComet"}
        async with self.http.request(method, API + path, headers=headers, **kwargs) as response:
            if response.status == 204:
                return None
            data = await response.json(content_type=None)
            if response.status >= 400:
                raise RuntimeError(f"GitHub {response.status}: {str(data)[:200]}")
            return data

    async def start(self) -> None:
        self.http = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=40))
        self.task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        if self.task:
            self.task.cancel()
            with contextlib.suppress(BaseException):
                await self.task
        if self.http:
            await self.http.close()
        self.task = None

    async def _setup(self) -> None:
        if not github_token():
            raise RuntimeError("GitHub girişi yok. Terminalde 'gh auth login' çalıştır.")
        me = await self.api("GET", "/user")
        self.owner = me["login"]
        saved = read_json(STATE, {})
        try:
            repo = await self.api("GET", f"/repos/{self.owner}/{REPO}")
        except RuntimeError:
            repo = await self.api("POST", "/user/repos", json={"name": REPO, "private": True, "has_issues": True,
                                                                "description": "SkyComet: telefondan görev (gizli tut)", "auto_init": True})
            await asyncio.sleep(2)
        if not repo.get("private"):
            raise RuntimeError(f"{REPO} deposu herkese açık; güvenlik için uzaktan bağlantı açılmadı.")
        self.issue = int(saved.get("konu") or 0)
        if self.issue:
            try:
                one = await self.api("GET", f"/repos/{self.owner}/{REPO}/issues/{self.issue}")
                if one.get("state") != "open":
                    self.issue = 0
            except RuntimeError:
                self.issue = 0
        if not self.issue:
            made = await self.api("POST", f"/repos/{self.owner}/{REPO}/issues", json={"title": "SkyComet Görevler", "body": WELCOME})
            self.issue = made["number"]
        await self._install_workflow()
        self.since = saved.get("since") or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        write_json(STATE, {"konu": self.issue, "since": self.since})

    async def _install_workflow(self) -> None:
        import base64
        path = ".github/workflows/skycomet-gorev.yml"
        body = WORKFLOW.replace("__ISSUE__", str(self.issue))
        content = base64.b64encode(body.encode()).decode()
        sha = None
        with contextlib.suppress(RuntimeError):
            old = await self.api("GET", f"/repos/{self.owner}/{REPO}/contents/{path}")
            if base64.b64decode(old["content"]).decode() == body:
                return
            sha = old["sha"]
        payload = {"message": "SkyComet görev iş akışı", "content": content, **({"sha": sha} if sha else {})}
        with contextlib.suppress(RuntimeError):
            await self.api("PUT", f"/repos/{self.owner}/{REPO}/contents/{path}", json=payload)

    async def _guard(self) -> None:
        repo = await self.api("GET", f"/repos/{self.owner}/{REPO}")
        if not repo.get("private"):
            raise PermissionError("Depo herkese açık yapılmış")
        people = await self.api("GET", f"/repos/{self.owner}/{REPO}/collaborators?affiliation=direct")
        if any(p["login"] != self.owner for p in people or []):
            raise PermissionError("Depoya başka biri eklenmiş")

    async def say(self, text: str) -> None:
        await self.api("POST", f"/repos/{self.owner}/{REPO}/issues/{self.issue}/comments",
                       json={"body": f"{MARK}\n{text[:60_000]}"})

    # ------------------------------------------------------------- döngü --
    async def _run(self) -> None:
        try:
            await self._setup()
            self.error = ""
            await self.say(f"**SkyComet bağlandı** ({time.strftime('%d.%m %H:%M')}). Görevini yaz.")
            checks = 0
            while True:
                if checks % 10 == 0:
                    await self._guard()
                checks += 1
                comments = await self.api("GET", f"/repos/{self.owner}/{REPO}/issues/{self.issue}/comments?since={self.since}&per_page=50")
                for comment in comments or []:
                    if comment["created_at"] <= self.since and comment.get("updated_at", "") <= self.since:
                        continue
                    self.since = max(self.since, comment["created_at"])
                    write_json(STATE, {"konu": self.issue, "since": self.since})
                    await self._handle(comment)
                await asyncio.sleep(TICK)
        except asyncio.CancelledError:
            raise
        except PermissionError as error:
            self.error = f"Güvenlik: {error}. Uzaktan bağlantı kapatıldı."
            store.audit(tur="uzaktan_guvenlik", neden=str(error))
            self.app.broadcast({"type": "error", "text": self.error})
        except Exception as error:  # noqa: BLE001
            self.error = str(error)[:300]
            self.app.broadcast({"type": "notice", "text": f"Uzaktan bağlantı durdu: {self.error}"})

    async def _trusted(self, comment: dict) -> bool:
        body = comment.get("body", "")
        user = comment.get("user", {}).get("login", "")
        if body.startswith(MARK):
            return False  # kendi yorumumuz
        if user == self.owner:
            return True
        found = re.match(r"<!-- skycomet-run:(\d+) -->", body)
        if user == "github-actions[bot]" and found:
            run = await self.api("GET", f"/repos/{self.owner}/{REPO}/actions/runs/{found.group(1)}")
            actor = (run.get("triggering_actor") or run.get("actor") or {}).get("login")
            return actor == self.owner and run.get("event") == "workflow_dispatch"
        return False

    async def _handle(self, comment: dict) -> None:
        if not await self._trusted(comment):
            if not comment.get("body", "").startswith(MARK):
                store.audit(tur="uzaktan_red", kim=comment.get("user", {}).get("login"))
            return
        text = re.sub(r"^<!-- skycomet-run:\d+ -->\s*", "", comment["body"]).strip()
        low = text.lower()
        store.audit(tur="uzaktan_gorev", metin=text[:500])
        code = re.match(r"^(onay|evet|hayır|hayir|red)\s+(\d{6})$", low)
        if code:
            future = self.waiting.pop(code.group(2), None)
            if future and not future.done():
                future.set_result(code.group(1) in ("onay", "evet"))
            return
        if low == "uzaktan kapat":
            await self.say("Uzaktan bağlantı kapatıldı. Yeniden açmak için bilgisayardan Ayarlar → Uzaktan.")
            from .config import save
            save({"uzaktan": False})
            self.app.remote = None
            asyncio.get_running_loop().call_soon(lambda: asyncio.ensure_future(self.stop()))
            return
        if low == "dur":
            self.app.agent.stop()
            await self.say("Durduruldu.")
            return
        if low == "yeni":
            self.app.chat = store.new_chat()
            await self.say("Yeni sohbet açıldı.")
            return
        if low == "ekran":
            await self._screenshot()
            return
        if low == "durum":
            text = "bilgisayarın durumunu kısaca özetle: işlemci, bellek, disk, açık önemli programlar"
        now = time.time()
        self.recent = [t for t in self.recent if now - t < 60]
        if len(self.recent) >= 4:
            await self.say("Çok hızlı görev geliyor; bir dakika bekle.")
            return
        self.recent.append(now)
        if self.app.agent.busy:
            await self.say("Şu an başka bir görev sürüyor. Bitince yaz ya da `dur` yaz.")
            return
        asyncio.ensure_future(self._task(text))

    async def _task(self, text: str) -> None:
        await self.say(f"**Başladım:** _{text[:200]}_")
        self.buffer, self.steps, self.final = [], [], ""
        self.app.agent.remote_asker = self._ask
        previous_mode = load()["mod"]
        from .config import save
        if previous_mode == "tam":
            save({"mod": "normal"})
        try:
            chat_id = self.app.chat["id"] if self.app.chat else ""
            await self.app.start_task(chat_id, text)
        finally:
            self.app.agent.remote_asker = None
            if previous_mode == "tam":
                save({"mod": "tam"})
        answer = "\n".join(self.buffer).strip() or "(yanıt yok)"
        await self.say(answer)

    def on_event(self, event: dict) -> None:
        """Sunucudaki olayları toplar; görev bitince tek yorum olarak gönderilir."""
        if not self.app.agent.remote_asker:
            return
        kind = event.get("type")
        if kind == "delta":
            self.final = event.get("text", "")
        elif kind == "tool_start":
            self.steps.append(f"<details><summary>adım · {event.get('kind')}</summary>\n\n```{event.get('kind')}\n{event.get('code', '')[:3000]}\n```\n</details>")
        elif kind == "error":
            self.final = f"**Hata:** {event.get('text')}"
        self.buffer = [*self.steps[-12:], self.final]

    async def _ask(self, request: dict) -> object:
        number = f"{secrets.randbelow(900000) + 100000}"
        future = asyncio.get_running_loop().create_future()
        self.waiting[number] = future
        if request["tur"] == "onay":
            risk = request.get("risk", {})
            await self.say(f"**Onay gerekiyor**: {', '.join(risk.get('nedenler', [])) or request.get('baslik') or 'riskli adım'}\n\n"
                           f"```{request.get('dil', '')}\n{str(request.get('kod', ''))[:4000]}\n```\n\nOnaylamak için `onay {number}`, reddetmek için `hayır {number}` yaz. (10 dakika)")
        else:
            options = "\n".join(f"- {o}" for o in request.get("secenekler", []))
            await self.say(f"**Soru:** {request.get('soru')}\n{options}\n\nUzaktan soru yanıtlanamıyor; bu görev için `onay {number}` = ilk seçenek, `hayır {number}` = iptal.")
        try:
            value = await asyncio.wait_for(future, 600)
        except asyncio.TimeoutError:
            value = False
        finally:
            self.waiting.pop(number, None)
        if request["tur"] == "soru":
            options = request.get("secenekler") or []
            return options[0] if value and options else ("evet" if value else "hayır")
        return value

    async def _screenshot(self) -> None:
        import base64
        import mss
        import mss.tools
        with mss.mss() as shot:
            img = shot.grab(shot.monitors[0])
            png = mss.tools.to_png(img.rgb, img.size)
        path = f"ekran/{time.strftime('%Y%m%d-%H%M%S')}.png"
        await self.api("PUT", f"/repos/{self.owner}/{REPO}/contents/{path}",
                       json={"message": "ekran görüntüsü", "content": base64.b64encode(png).decode()})
        await self.say(f"**Ekran görüntüsü:** [{path}](../blob/main/{path})\n\n![ekran](../blob/main/{path}?raw=true)")
