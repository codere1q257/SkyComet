"""SkyComet'in elleri: kodu gerçekten çalıştırır.

- python ve powershell: hep açık oturum; değişkenler ve klasör sonraki adımda durur.
- bash, cmd, node, ve diğer diller: her blok geçici dosyaya yazılıp kendi derleyicisi/yorumlayıcısıyla çalışır.
"""
from __future__ import annotations

import asyncio
import base64
import itertools
import json
import os
import shutil
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Awaitable, Callable

from .config import PACKAGE, WORK

LineFn = Callable[[str], None]
AskFn = Callable[[dict], Awaitable[object]]
MAX_OUTPUT = 40_000


@dataclass
class Result:
    ok: bool
    output: str
    ms: int
    code: int = 0


def _b64(text: str) -> str:
    return base64.b64encode(text.encode("utf-8")).decode()


def _unb64(text: str) -> str:
    return base64.b64decode(text).decode("utf-8", "replace")


def python_exe() -> str:
    """Paketle gelen gömülü Python önce, sonra bu programı çalıştıran Python."""
    bundled = PACKAGE.parent / "python" / "python.exe"
    return str(bundled) if bundled.exists() else sys.executable


class _Clip:
    """Uzun çıktının başını ve sonunu tutar, ortasını atar."""

    def __init__(self) -> None:
        self.parts: list[str] = []
        self.tail: list[str] = []
        self.size = 0
        self.dropped = 0

    def add(self, line: str) -> None:
        if self.size < MAX_OUTPUT:
            self.parts.append(line[:4000])
            self.size += min(len(line), 4000) + 1
            return
        self.tail.append(line[:2000])
        if len(self.tail) > 40:
            self.tail.pop(0)
            self.dropped += 1

    def text(self) -> str:
        body = "\n".join(self.parts)
        if self.dropped:
            body += f"\n… ({self.dropped} satır kısaltıldı) …"
        if self.tail:
            body += "\n" + "\n".join(self.tail)
        return body


class Session:
    """Hep açık oturum (python ya da powershell)."""

    def __init__(self, kind: str, cwd: str | None = None) -> None:
        self.kind = kind
        self.cwd = cwd or str(Path.home())
        self.proc: asyncio.subprocess.Process | None = None
        self.lock = asyncio.Lock()
        self.counter = itertools.count(1)

    async def start(self) -> None:
        if self.proc and self.proc.returncode is None:
            return
        env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1", "SKYCOMET_CHILD": "1"}
        if self.kind == "python":
            args = [python_exe(), "-u", str(PACKAGE / "kernel_child.py")]
        else:
            args = ["powershell.exe", "-NoLogo", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(PACKAGE / "kernel_ps.ps1")]
        flags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
        self.proc = await asyncio.create_subprocess_exec(
            *args, cwd=self.cwd, env=env, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT, limit=8 * 1024 * 1024, creationflags=flags,
        )

    def kill(self) -> None:
        if self.proc and self.proc.returncode is None:
            try:
                if os.name == "nt":
                    os.system(f"taskkill /F /T /PID {self.proc.pid} >nul 2>&1")
                else:
                    self.proc.kill()
            except Exception:  # noqa: BLE001
                pass
        self.proc = None

    async def run(self, code: str, *, on_line: LineFn, ask: AskFn | None = None, timeout: float = 900) -> Result:
        async with self.lock:
            await self.start()
            assert self.proc and self.proc.stdin and self.proc.stdout
            number = str(next(self.counter))
            start = time.monotonic()
            clip = _Clip()
            self.proc.stdin.write(f"R {number} {_b64(code)}\n".encode())
            await self.proc.stdin.drain()
            deadline = start + timeout
            while True:
                left = deadline - time.monotonic()
                if left <= 0:
                    self.kill()
                    clip.add(f"(Zaman aşımı: {int(timeout)} sn. Oturum yeniden başlatıldı; değişkenler sıfırlandı.)")
                    return Result(False, clip.text(), int((time.monotonic() - start) * 1000), -2)
                try:
                    raw = await asyncio.wait_for(self.proc.stdout.readline(), timeout=min(left, 5))
                except asyncio.TimeoutError:
                    continue
                if not raw:
                    self.proc = None
                    clip.add("(Oturum kapandı; yeniden başlatılacak.)")
                    return Result(False, clip.text(), int((time.monotonic() - start) * 1000), -1)
                line = raw.decode("utf-8", "replace").rstrip("\r\n")
                tag, _, rest = line.partition(" ")
                no, _, payload = rest.partition(" ")
                if tag == "O" and no == number:
                    text = _unb64(payload)
                    clip.add(text)
                    on_line(text)
                elif tag == "C" and no == number:
                    request = json.loads(_unb64(payload))
                    try:
                        answer = {"sonuc": await ask(request)} if ask else {"hata": "bu oturumda istek yapılamaz"}
                    except Exception as error:  # noqa: BLE001
                        answer = {"hata": str(error)}
                    self.proc.stdin.write(f"A {_b64(json.dumps(answer, ensure_ascii=False, default=str))}\n".encode())
                    await self.proc.stdin.drain()
                elif tag == "E" and no == number:
                    return Result(payload.strip() == "ok", clip.text(), int((time.monotonic() - start) * 1000))
                elif tag not in ("O", "C", "E"):
                    clip.add(line)  # oturumun kendi uyarısı
                    on_line(line)


# Tek seferlik diller: (uzantı, komut). {f} dosya yolu, {d} klasör, {n} uzantısız ad.
LANGS: dict[str, tuple[str, list[str]]] = {
    "bash": (".sh", ["bash", "{f}"]),
    "cmd": (".cmd", ["cmd.exe", "/d", "/c", "{f}"]),
    "node": (".mjs", ["node", "{f}"]),
    "typescript": (".ts", ["npx", "--yes", "tsx", "{f}"]),
    "ruby": (".rb", ["ruby", "{f}"]),
    "php": (".php", ["php", "{f}"]),
    "perl": (".pl", ["perl", "{f}"]),
    "lua": (".lua", ["lua", "{f}"]),
    "r": (".R", ["Rscript", "{f}"]),
    "go": (".go", ["go", "run", "{f}"]),
    "java": (".java", ["java", "{f}"]),
    "c": (".c", ["gcc", "{f}", "-o", "{d}/{n}.exe", "&&", "{d}/{n}.exe"]),
    "cpp": (".cpp", ["g++", "{f}", "-std=c++20", "-o", "{d}/{n}.exe", "&&", "{d}/{n}.exe"]),
    "rust": (".rs", ["rustc", "{f}", "-o", "{d}/{n}.exe", "&&", "{d}/{n}.exe"]),
    "csharp": (".csx", ["dotnet-script", "{f}"]),
}
ALIASES = {
    "py": "python", "python3": "python", "pwsh": "powershell", "ps1": "powershell", "ps": "powershell",
    "sh": "bash", "shell": "bash", "zsh": "bash", "bat": "cmd", "batch": "cmd", "js": "node", "javascript": "node",
    "ts": "typescript", "rb": "ruby", "c++": "cpp", "rs": "rust", "cs": "csharp", "golang": "go",
}
RUNNABLE = {"python", "powershell", *LANGS}


def norm_lang(tag: str) -> str:
    low = tag.strip().lower()
    return ALIASES.get(low, low)


def _bash() -> str | None:
    for path in (r"C:\Program Files\Git\bin\bash.exe", r"C:\Program Files (x86)\Git\bin\bash.exe"):
        if Path(path).exists():
            return path
    found = shutil.which("bash")
    # WindowsApps içindeki bash WSL'dir; kurulu değilse takılır.
    return found if found and "windowsapps" not in found.lower() else None


async def run_once(kind: str, code: str, *, cwd: str, on_line: LineFn, timeout: float = 900) -> Result:
    ext, template = LANGS[kind]
    start = time.monotonic()
    exe = _bash() if kind == "bash" else shutil.which(template[0])
    if not exe:
        hint = {"bash": "Git for Windows (winget install Git.Git)", "node": "Node.js (winget install OpenJS.NodeJS.LTS)",
                "go": "Go (winget install GoLang.Go)", "ruby": "Ruby (winget install RubyInstallerTeam.Ruby.3.3)",
                "rust": "Rust (winget install Rustlang.Rustup)", "java": "Java (winget install Microsoft.OpenJDK.21)",
                "c": "MinGW (winget install BrechtSanders.WinLibs.POSIX.UCRT)", "cpp": "MinGW (winget install BrechtSanders.WinLibs.POSIX.UCRT)"}
        return Result(False, f"{kind} bu bilgisayarda kurulu değil. Kurmak için: {hint.get(kind, 'winget search ' + kind)}", 0, -1)
    folder = WORK / "kod"
    folder.mkdir(parents=True, exist_ok=True)
    name = f"blok_{int(time.time() * 1000)}"
    file = folder / f"{name}{ext}"
    if kind == "java":
        import re
        found = re.search(r"public\s+class\s+(\w+)", code)
        if found:
            file = folder / f"{found.group(1)}.java"
    body = code if kind != "cmd" else "@echo off\r\nchcp 65001 >nul\r\n" + code.replace("\n", "\r\n")
    file.write_text(body, "utf-8")
    args = [part.format(f=str(file), d=str(folder), n=name) for part in template]
    args[0] = exe
    clip = _Clip()
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "CHERE_INVOKING": "1"}
    flags = 0x08000000 if os.name == "nt" else 0
    if "&&" in args:
        line = " ".join(f'"{a}"' if a != "&&" else "&&" for a in args)
        proc = await asyncio.create_subprocess_shell(line, cwd=cwd, env=env, stdout=asyncio.subprocess.PIPE,
                                                     stderr=asyncio.subprocess.STDOUT, stdin=asyncio.subprocess.DEVNULL, creationflags=flags)
    else:
        proc = await asyncio.create_subprocess_exec(*args, cwd=cwd, env=env, stdout=asyncio.subprocess.PIPE,
                                                    stderr=asyncio.subprocess.STDOUT, stdin=asyncio.subprocess.DEVNULL, creationflags=flags)
    assert proc.stdout
    try:
        async def pump() -> None:
            async for raw in proc.stdout:  # type: ignore[union-attr]
                text = raw.decode("utf-8", "replace").rstrip("\r\n")
                clip.add(text)
                on_line(text)
        await asyncio.wait_for(pump(), timeout)
        code_ = await proc.wait()
    except asyncio.TimeoutError:
        os.system(f"taskkill /F /T /PID {proc.pid} >nul 2>&1") if os.name == "nt" else proc.kill()
        clip.add(f"(Zaman aşımı: {int(timeout)} sn, durduruldu.)")
        code_ = -2
    except asyncio.CancelledError:
        os.system(f"taskkill /F /T /PID {proc.pid} >nul 2>&1") if os.name == "nt" else proc.kill()
        raise
    if code_ not in (0, -2):
        clip.add(f"(çıkış kodu {code_})")
    return Result(code_ == 0, clip.text(), int((time.monotonic() - start) * 1000), code_)


class Hands:
    """Bütün dilleri tek kapıdan çalıştırır."""

    def __init__(self, cwd: str | None = None) -> None:
        self.cwd = cwd or str(Path.home())
        self.python = Session("python", self.cwd)
        self.powershell = Session("powershell", self.cwd)
        self.current: asyncio.Task | None = None

    async def run(self, kind: str, code: str, *, on_line: LineFn, ask: AskFn | None = None, timeout: float = 900) -> Result:
        kind = norm_lang(kind)
        if kind == "python":
            return await self.python.run(code, on_line=on_line, ask=ask, timeout=timeout)
        if kind == "powershell":
            return await self.powershell.run(code, on_line=on_line, timeout=timeout)
        if kind in LANGS:
            return await run_once(kind, code, cwd=self.cwd, on_line=on_line, timeout=timeout)
        return Result(False, f"'{kind}' dili tanınmadı. Kullanılabilenler: {', '.join(sorted(RUNNABLE))}", 0, -1)

    def stop(self) -> None:
        """Çalışan adımı durdurur: oturumlar yeniden başlar."""
        for one in (self.python, self.powershell):
            if one.lock.locked():
                one.kill()

    def close(self) -> None:
        self.python.kill()
        self.powershell.kill()
