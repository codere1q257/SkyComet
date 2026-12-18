"""`sky`: SkyComet'in Python oturumunda hazır duran yardımcılar.

Bunlar kısıt değil kısayoldur; yapay zekâ istediği her kütüphaneyi ve dili yine kullanabilir.
Claude Code'un araçlarının (oku, yaz, düzenle, bul, ara, web) karşılıkları ve bilgisayar kontrolü burada.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

_program = None
HOME = Path(os.environ.get("SKYCOMET_HOME") or Path.home() / ".skycomet")
YEDEK = HOME / "yedek"
TEMP = Path(os.environ.get("TEMP", str(HOME))) / "skycomet"
_SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "AppData", "$Recycle.Bin", ".cache"}


def _bind(program) -> None:
    global _program
    _program = program


def _ask(kind: str, **data):
    if _program is None:
        raise RuntimeError("Bu işlev yalnız SkyComet oturumunda çalışır.")
    return _program(kind, **data)


def _path(path) -> Path:
    return Path(os.path.expandvars(os.path.expanduser(str(path)))).resolve()


# ----------------------------------------------------------------- dosya --
def yedekle(path) -> str | None:
    """Var olan dosyanın kopyasını ~/.skycomet/yedek içine alır; yedeğin yolunu döndürür."""
    src = _path(path)
    if not src.is_file():
        return None
    YEDEK.mkdir(parents=True, exist_ok=True)
    dst = YEDEK / f"{_dt.datetime.now():%Y%m%d-%H%M%S}-{src.name}"
    shutil.copy2(src, dst)
    return str(dst)


def oku(path, bas: int = 1, satir: int = 400) -> str:
    """Dosyayı satır numaralarıyla okur (Claude Code'un Read aracı gibi). Uzun dosyada bas/satir ile parça oku."""
    p = _path(path)
    if p.is_dir():
        return "\n".join(sorted((("📁 " if c.is_dir() else "   ") + c.name) for c in p.iterdir()))
    for enc in ("utf-8", "utf-8-sig", "cp1254", "latin-1"):
        try:
            lines = p.read_text(enc).splitlines()
            break
        except UnicodeDecodeError:
            continue
    else:
        return f"{p} metin değil ({p.stat().st_size} bayt)."
    start = max(1, bas)
    chunk = lines[start - 1:start - 1 + satir]
    body = "\n".join(f"{start + i:>6}\t{line[:2000]}" for i, line in enumerate(chunk))
    more = len(lines) - (start - 1 + len(chunk))
    return body + (f"\n… {more} satır daha (oku(yol, bas={start + len(chunk)}))" if more > 0 else "")


def yaz(path, metin: str, ekle: bool = False) -> str:
    """Dosya yazar; var olanı önce yedekler. Klasörü yoksa oluşturur."""
    p = _path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    backup = yedekle(p)
    with open(p, "a" if ekle else "w", encoding="utf-8", newline="") as handle:
        handle.write(metin)
    return f"Yazıldı: {p} ({p.stat().st_size} bayt)" + (f", yedek: {backup}" if backup else "")


def duzenle(path, eski: str, yeni: str, hepsi: bool = False) -> str:
    """Dosyada birebir metin değiştirir (Claude Code'un Edit aracı gibi). Eski metin tek olmalı ya da hepsi=True."""
    p = _path(path)
    text = p.read_text("utf-8")
    count = text.count(eski)
    if count == 0:
        raise ValueError(f"Aranan metin {p.name} içinde yok. Önce oku() ile tam metni gör.")
    if count > 1 and not hepsi:
        raise ValueError(f"Aranan metin {count} yerde geçiyor; daha uzun bir parça ver ya da hepsi=True kullan.")
    backup = yedekle(p)
    p.write_text(text.replace(eski, yeni) if hepsi else text.replace(eski, yeni, 1), "utf-8")
    return f"Düzenlendi: {p} ({count if hepsi else 1} yer), yedek: {backup}"


def bul(desen: str = "*", kok=".", en_cok: int = 300) -> list[str]:
    """Glob ile dosya bulur: bul('**/*.py', 'C:/proje'). Son değişen önce."""
    root = _path(kok)
    found = [p for p in root.glob(desen) if not (_SKIP_DIRS & set(p.parts))]
    found.sort(key=lambda p: p.stat().st_mtime if p.exists() else 0, reverse=True)
    return [str(p) for p in found[:en_cok]]


def ara(desen: str, kok=".", dosya: str = "*", en_cok: int = 200, buyuk_kucuk: bool = False) -> list[str]:
    """Dosyaların içinde düzenli ifade arar (grep gibi): 'yol:satır: metin' döndürür."""
    rx = re.compile(desen, 0 if buyuk_kucuk else re.I)
    root = _path(kok)
    hits: list[str] = []
    files = [root] if root.is_file() else (p for p in root.rglob(dosya) if p.is_file())
    for p in files:
        if _SKIP_DIRS & set(p.parts):
            continue
        try:
            if p.stat().st_size > 5_000_000:
                continue
            with open(p, encoding="utf-8", errors="ignore") as handle:
                for no, line in enumerate(handle, 1):
                    if rx.search(line):
                        hits.append(f"{p}:{no}: {line.strip()[:300]}")
                        if len(hits) >= en_cok:
                            return hits
        except OSError:
            continue
    return hits


def sil(path) -> str:
    """Geri dönüşüm kutusuna gönderir (kalıcı silmez)."""
    p = _path(path)
    if not p.exists():
        return f"Yok: {p}"
    if os.name == "nt":
        from ctypes import Structure, byref, c_uint, c_void_p, c_wchar_p, windll
        from ctypes.wintypes import BOOL, HWND, UINT

        class SHFILEOPSTRUCTW(Structure):
            _fields_ = [("hwnd", HWND), ("wFunc", UINT), ("pFrom", c_wchar_p), ("pTo", c_wchar_p),
                        ("fFlags", c_uint), ("fAnyOperationsAborted", BOOL), ("hNameMappings", c_void_p),
                        ("lpszProgressTitle", c_wchar_p)]
        op = SHFILEOPSTRUCTW(None, 3, str(p) + "\0", None, 0x0040 | 0x0010 | 0x0004 | 0x0400, False, None, None)
        if windll.shell32.SHFileOperationW(byref(op)) != 0:
            raise OSError(f"Silinemedi: {p}")
        return f"Geri dönüşüm kutusuna gönderildi: {p}"
    shutil.rmtree(p) if p.is_dir() else p.unlink()
    return f"Silindi: {p}"


# ------------------------------------------------------------------- web --
_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"


def getir(url: str, ham: bool = False, en_cok: int = 30_000) -> str:
    """Web sayfasını indirir; ham=False ise okunur metne çevirir."""
    import requests
    r = requests.get(url, headers={"User-Agent": _UA, "Accept-Language": "tr,en;q=0.8"}, timeout=25)
    r.raise_for_status()
    if ham or "html" not in r.headers.get("content-type", ""):
        return r.text[:en_cok]
    try:
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(r.text, "html.parser")
        for tag in soup(["script", "style", "noscript", "svg", "nav", "footer"]):
            tag.decompose()
        text = soup.get_text("\n")
    except ImportError:
        text = re.sub(r"<[^>]+>", " ", r.text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()[:en_cok]


def web_ara(sorgu: str, adet: int = 8) -> list[dict]:
    """İnternette arar (DuckDuckGo): [{baslik, adres, ozet}]."""
    import requests
    from urllib.parse import parse_qs, unquote, urlparse
    r = requests.post("https://html.duckduckgo.com/html/", data={"q": sorgu, "kl": "tr-tr"},
                      headers={"User-Agent": _UA}, timeout=20)
    results = []
    try:
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(r.text, "html.parser")
        for item in soup.select(".result"):
            link = item.select_one(".result__a")
            if not link:
                continue
            href = link.get("href", "")
            if "uddg=" in href:
                href = unquote(parse_qs(urlparse(href).query).get("uddg", [href])[0])
            snippet = item.select_one(".result__snippet")
            results.append({"baslik": link.get_text(" ", strip=True), "adres": href,
                            "ozet": snippet.get_text(" ", strip=True) if snippet else ""})
            if len(results) >= adet:
                break
    except ImportError:
        pass
    return results


def indir(url: str, hedef=None) -> str:
    """Dosya indirir; yolunu döndürür."""
    import requests
    target = _path(hedef) if hedef else TEMP / "indirilen" / (url.split("?")[0].rstrip("/").split("/")[-1] or "dosya")
    target.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(url, headers={"User-Agent": _UA}, stream=True, timeout=60) as r:
        r.raise_for_status()
        with open(target, "wb") as handle:
            for chunk in r.iter_content(1 << 16):
                handle.write(chunk)
    return str(target)


# ------------------------------------------------------- ekran ve kontrol --
def ekran(yol=None, ekran_no: int = 0) -> str:
    """Ekran görüntüsü alır (0 = bütün ekranlar). Dosya yolunu döndürür."""
    import mss
    import mss.tools
    target = _path(yol) if yol else TEMP / f"ekran-{int(time.time())}.png"
    target.parent.mkdir(parents=True, exist_ok=True)
    with mss.mss() as shot:
        image = shot.grab(shot.monitors[ekran_no])
        mss.tools.to_png(image.rgb, image.size, output=str(target))
    return str(target)


def _gui():
    import pyautogui
    pyautogui.FAILSAFE = True
    return pyautogui


def tikla(x: int, y: int, sag: bool = False, cift: bool = False) -> str:
    g = _gui()
    g.click(x, y, clicks=2 if cift else 1, button="right" if sag else "left")
    return f"Tıklandı ({x}, {y})"


def klavye(metin: str, aralik: float = 0.01) -> str:
    """Türkçe karakterler dahil metni yazar (panodan yapıştırarak)."""
    if metin.isascii():
        _gui().write(metin, interval=aralik)
    else:
        pano_yaz(metin)
        _gui().hotkey("ctrl", "v")
    return "Yazıldı."


def tus(*keys: str) -> str:
    """tus('ctrl','c') ya da tus('enter')."""
    _gui().hotkey(*keys)
    return "+".join(keys)


def fare() -> tuple[int, int]:
    return tuple(_gui().position())


def pano() -> str:
    out = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"], capture_output=True, text=True, encoding="utf-8")
    return out.stdout.rstrip("\r\n")


def pano_yaz(metin: str) -> str:
    subprocess.run(["powershell", "-NoProfile", "-Command", "$input | Set-Clipboard"], input=metin, text=True, encoding="utf-8")
    return "Panoya kopyalandı."


def pencereler() -> list[dict]:
    """Açık pencereler: [{baslik, pid, program}]."""
    script = ("Get-Process | Where-Object { $_.MainWindowTitle } | "
              "Select-Object @{n='baslik';e={$_.MainWindowTitle}}, @{n='pid';e={$_.Id}}, @{n='program';e={$_.ProcessName}} | ConvertTo-Json")
    out = subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True, text=True, encoding="utf-8")
    data = json.loads(out.stdout or "[]")
    return data if isinstance(data, list) else [data]


def ac(hedef: str) -> str:
    """Program, dosya, klasör ya da adres açar."""
    os.startfile(hedef) if os.name == "nt" else subprocess.Popen(["xdg-open", hedef])
    return f"Açıldı: {hedef}"


def bildirim(baslik: str, metin: str) -> str:
    script = f"""
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null
$t = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
$x = $t.GetElementsByTagName('text'); $x.Item(0).AppendChild($t.CreateTextNode({json.dumps(baslik)})) > $null
$x.Item(1).AppendChild($t.CreateTextNode({json.dumps(metin)})) > $null
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('SkyComet').Show([Windows.UI.Notifications.ToastNotification]::new($t))
"""
    subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True)
    return "Bildirim gösterildi."


# -------------------------------------------------------- kayıt defteri --
_HIVES = {"HKCU": "HKEY_CURRENT_USER", "HKLM": "HKEY_LOCAL_MACHINE", "HKCR": "HKEY_CLASSES_ROOT",
          "HKU": "HKEY_USERS", "HKCC": "HKEY_CURRENT_CONFIG"}


def _split_key(path: str):
    import winreg
    path = path.replace("/", "\\").replace(":", "")
    hive, _, sub = path.partition("\\")
    full = _HIVES.get(hive.upper(), hive.upper())
    return getattr(winreg, full), full, sub


def kayit_oku(yol: str, ad: str | None = None):
    """Kayıt defteri okur. ad verilmezse anahtardaki bütün değerleri ve alt anahtarları döndürür."""
    import winreg
    root, _, sub = _split_key(yol)
    with winreg.OpenKey(root, sub) as key:
        if ad is not None:
            return winreg.QueryValueEx(key, ad)[0]
        values, subs = {}, []
        count_sub, count_val, _ = winreg.QueryInfoKey(key)
        for i in range(count_val):
            name, value, _ = winreg.EnumValue(key, i)
            values[name or "(Varsayılan)"] = value
        for i in range(count_sub):
            subs.append(winreg.EnumKey(key, i))
        return {"degerler": values, "alt_anahtarlar": subs}


def _reg_backup(full: str, sub: str) -> str:
    YEDEK.mkdir(parents=True, exist_ok=True)
    target = YEDEK / f"kayit-{_dt.datetime.now():%Y%m%d-%H%M%S}.reg"
    subprocess.run(["reg", "export", f"{full}\\{sub}", str(target), "/y"], capture_output=True)
    return str(target) if target.exists() else ""


def kayit_yaz(yol: str, ad: str, deger, tur: str = "REG_SZ") -> str:
    """Kayıt defterine yazar. Önce kullanıcıya sorulur, anahtar .reg olarak yedeklenir."""
    import winreg
    root, full, sub = _split_key(yol)
    if not _ask("onay", baslik="Kayıt defteri değişecek", ayrinti=f"{full}\\{sub}\n{ad} = {deger!r} ({tur})", anahtar="kayit"):
        return "Kullanıcı onaylamadı; değişiklik yapılmadı."
    backup = _reg_backup(full, sub)
    with winreg.CreateKeyEx(root, sub, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, ad, 0, getattr(winreg, tur), deger)
    return f"Yazıldı: {full}\\{sub} → {ad}" + (f" (yedek: {backup}; geri almak için: reg import \"{backup}\")" if backup else "")


def kayit_sil(yol: str, ad: str | None = None) -> str:
    """Kayıt defterinden değer (ad verilirse) ya da boş anahtar siler. Önce sorulur ve yedeklenir."""
    import winreg
    root, full, sub = _split_key(yol)
    what = f"{full}\\{sub}" + (f" → {ad}" if ad else " (anahtar)")
    if not _ask("onay", baslik="Kayıt defterinden silinecek", ayrinti=what, anahtar="kayit"):
        return "Kullanıcı onaylamadı; silinmedi."
    backup = _reg_backup(full, sub)
    if ad is None:
        parent, _, leaf = sub.rpartition("\\")
        with winreg.OpenKey(root, parent, 0, winreg.KEY_WRITE) as key:
            winreg.DeleteKey(key, leaf)
    else:
        with winreg.OpenKey(root, sub, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, ad)
    return f"Silindi: {what}" + (f" (yedek: {backup})" if backup else "")


# --------------------------------------------------- kullanıcıyla konuşma --
def onay(soru: str, ayrinti: str = "") -> bool:
    """Kullanıcıya evet/hayır sorar; yanıtı bekler."""
    return bool(_ask("onay", baslik=soru, ayrinti=ayrinti))


def sor(soru: str, secenekler: list[str] | None = None) -> str:
    """Kullanıcıya soru sorar; yazdığı ya da seçtiği yanıtı döndürür."""
    return str(_ask("soru", soru=soru, secenekler=secenekler or []))


def gizli(ad: str, aciklama: str = "") -> str:
    """Parola/anahtar/jetonu gizli kutuyla alır; şifreli saklar, çıktıda gizler. Asla print etme."""
    return _ask("gizli", ad=ad, aciklama=aciklama)


def hatirla(not_: str) -> str:
    """Kullanıcı hakkında kalıcı not ekler (sonraki görevlerde hatırlanır)."""
    return str(_ask("hafiza", metin=not_))


# ---------------------------------------------------------------- github --
def gh(komut: str) -> str:
    """GitHub CLI: gh('repo list'), gh('issue create -t baslik -b metin'). Giriş gh auth login ile."""
    exe = shutil.which("gh")
    if not exe:
        return "GitHub CLI kurulu değil: winget install GitHub.cli"
    import shlex
    out = subprocess.run([exe, *shlex.split(komut, posix=False)], capture_output=True, text=True, encoding="utf-8")
    return (out.stdout + out.stderr).strip()


def resim_ciz(istem: str, yol=None, genislik: int = 1024, yukseklik: int = 1024) -> str:
    """Yazıdan resim üretir (ücretsiz pollinations). İstemi İngilizce yaz. Dosya yolunu döndürür."""
    from urllib.parse import quote
    url = f"https://image.pollinations.ai/prompt/{quote(istem)}?width={genislik}&height={yukseklik}&nologo=true"
    return indir(url, yol or TEMP / f"resim-{int(time.time())}.jpg")


def sistem() -> dict:
    """Bilgisayarın özeti: işletim sistemi, işlemci, bellek, diskler."""
    import platform
    info = {"sistem": platform.platform(), "python": sys.version.split()[0], "kullanici": os.environ.get("USERNAME")}
    try:
        import psutil
        info["islemci_yuzde"] = psutil.cpu_percent(0.3)
        info["bellek"] = f"{psutil.virtual_memory().used / 2**30:.1f}/{psutil.virtual_memory().total / 2**30:.1f} GB"
        info["diskler"] = {p.device: f"{psutil.disk_usage(p.mountpoint).free / 2**30:.0f} GB boş"
                           for p in psutil.disk_partitions() if "fixed" in p.opts or os.name != "nt"}
    except Exception:  # noqa: BLE001
        pass
    return info


def kur(*paketler: str) -> str:
    """Eksik Python paketini kurar."""
    out = subprocess.run([sys.executable, "-m", "pip", "install", "-q", *paketler], capture_output=True, text=True)
    return (out.stdout + out.stderr).strip() or f"Kuruldu: {', '.join(paketler)}"


def yardim() -> str:
    names = [n for n, v in globals().items() if callable(v) and not n.startswith("_") and v.__module__ == __name__]
    return "\n".join(f"sky.{n}{_sig(globals()[n])}: {(globals()[n].__doc__ or '').strip().splitlines()[0] if globals()[n].__doc__ else ''}" for n in names)


def _sig(fn) -> str:
    import inspect
    try:
        return str(inspect.signature(fn))
    except (TypeError, ValueError):
        return "()"
