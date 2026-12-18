"""Kodu çalışmadan önce okur: neyi geri alınamaz biçimde değiştirebilir?

agir: her modda sorulur.  orta: "siki" ve "normal" modda sorulur.  siki modda her adım sorulur.
Bu bir yardımcıdır, kusursuz bir süzgeç değildir; asıl güvence kullanıcının onayıdır.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

I = re.I | re.M
RULES: list[tuple[str, str, re.Pattern]] = [
    ("agir", "Diski biçimlendirir ya da bölümleri değiştirir",
     re.compile(r"\b(format-volume|clear-disk|remove-partition|initialize-disk|diskpart|bcdedit|bootrec|mkfs\.?\w*|dd\s+if=)\b|\bformat(?:\.com)?\s+[a-z]:|vssadmin[^\n]*delete|wbadmin[^\n]*delete", I)),
    ("agir", "Virüs korumasını ya da güvenlik duvarını zayıflatır",
     re.compile(r"set-mppreference[^\n]*(disable|exclusion)|add-mppreference[^\n]*exclusion|advfirewall[^\n]*\boff\b|set-netfirewallprofile[^\n]*false|(stop|set)-service[^\n]*(windefend|mpssvc|wuauserv|eventlog)|enablelua[^\n]*\b0\b|wevtutil\s+cl|clear-eventlog", I)),
    ("agir", "Kayıtlı parolalara ya da tarayıcı oturumlarına dokunur",
     re.compile(r"lsass|\\sam\b|mimikatz|login data|\\cookies\b|cookies\.sqlite|logins\.json|key4\.db|cryptunprotectdata|vaultcmd|cmdkey\s+/list|key=clear", I)),
    ("agir", "İnternetten indirdiğini görmeden çalıştırır",
     re.compile(r"(iex|invoke-expression)\b[\s\S]*(iwr|irm|invoke-webrequest|invoke-restmethod|downloadstring|frombase64string)|(iwr|irm|invoke-webrequest|invoke-restmethod|downloadstring)[^\n]*\|\s*(iex|invoke-expression)|-enc(odedcommand)?\s+[a-z0-9+/=]{20,}|exec\s*\([^\n]*(requests\.get|urlopen)|(curl|wget)[^\n]*\|\s*(ba)?sh\b", I)),
    ("agir", "Bilgisayarı kapatır ya da yeniden başlatır",
     re.compile(r"\b(stop-computer|restart-computer|shutdown(?:\.exe)?\s+[/-][srlhp]|logoff)\b", I)),
    ("agir", "Kullanıcı hesabı ya da yetki değiştirir",
     re.compile(r"\b(new|remove|set|disable|enable)-localuser\b|(add|remove)-localgroupmember|net(?:\.exe)?\s+(user|localgroup)\s+\S+[^\n]*(/add|/delete)", I)),
    ("agir", "Kayıt defterinde sistem geneli (HKLM) ayar değiştirir",
     re.compile(r"(set|new|remove)-item(property)?\w*[^\n]*(hklm:|hkey_local_machine)|reg(?:\.exe)?\s+(add|delete|import)\s+\"?(hklm|hkey_local_machine)|winreg\.(setvalue\w*|deletekey\w*|deletevalue|createkey\w*)\([^\n]*hkey_local_machine|sky\.kayit_(yaz|sil)\([^\n]*hklm", I)),
    ("agir", "Senin adına başkasına bir şey gönderir",
     re.compile(r"send-mailmessage|smtplib|\.sendmail\(|\.send_message\(|direct_send|photo_upload|video_upload", I)),
    ("orta", "Dosya ya da klasör siler",
     re.compile(r"\b(remove-item\w*|clear-content|clear-recyclebin|rmdir|erase)\b|(?:^|[;|&{(\n])\s*(rm|del|rd|ri)\s+\S|\.delete\(|os\.(remove|unlink|rmdir)|shutil\.rmtree|\.unlink\(|\.rmdir\(|sky\.sil\(", I)),
    ("orta", "Kayıt defterini değiştirir",
     re.compile(r"(set|new|remove|rename)-item(property)?\w*[^\n]*(hkcu:|hkcr:|hku:|registry::)|reg(?:\.exe)?\s+(add|delete|import)|winreg\.(setvalue\w*|deletekey\w*|deletevalue|createkey\w*)|sky\.kayit_(yaz|sil)\(", I)),
    ("orta", "Program ya da hizmet kapatır",
     re.compile(r"\b(stop-process|stop-service|taskkill|set-service|remove-service|sc(?:\.exe)?\s+(stop|delete|config))\b|(?:^|[;|&{\n])\s*(kill|pkill|killall)\s+\S|\.kill\(|\.terminate\(", I)),
    ("orta", "Sistem ayarı, görev ya da ağ kuralı değiştirir",
     re.compile(r"(new|set|remove|disable|enable)-(netfirewallrule|scheduledtask|netadapter|dnsclient\w*|netipaddress)|register-scheduledtask|schtasks[^\n]*/(create|delete|change)|netsh[^\n]*(add|set|delete)|set-executionpolicy|bcdedit", I)),
    ("orta", "Program kurar ya da kaldırır",
     re.compile(r"winget(?:\.exe)?\s+(install|uninstall|upgrade)|choco\s+(install|uninstall)|msiexec|uninstall-package|scoop\s+(install|uninstall)|-verb\s+runas", I)),
    ("orta", "Dışarı veri gönderir",
     re.compile(r"-method\s+['\"]?(post|put|patch|delete)|-infile\b|uploadfile|uploadstring|requests\.(post|put|patch|delete)|httpx\.(post|put|patch|delete)|ftplib|curl[^\n]*\s(-d|--data|-F|-T|--upload-file)\b|git\s+push", I)),
]
ORDER = {"agir": 0, "orta": 1}

# Yalnız geçici klasörü hedefleyen silme kullanıcının dosyasına dokunmaz.
_TEMP_DELETE = re.compile(
    r"^[ \t]*(?:remove-item|rm|del|ri)\b(?=[^\n]*(?:\$env:temp|%temp%|\\appdata\\local\\temp|\\temp\\skycomet))(?![^\n]*\.\.)(?![^\n]*[;|&,])[^\n]*$",
    I,
)


@dataclass
class Risk:
    seviye: str = ""
    nedenler: list[str] = field(default_factory=list)
    satirlar: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"seviye": self.seviye, "nedenler": self.nedenler, "satirlar": self.satirlar}


# Kayıt defteri yolu değişkene atanıp sonra yazılabilir: yol ve yazma komutu kodun herhangi bir yerinde olabilir.
_REG_PATH = re.compile(r"\b(hkcu|hkcr|hku|hkcc):|registry::|hkey_(current_user|classes_root|users|current_config)|winreg\.hkey_current_user", re.I)
_REG_PATH_LM = re.compile(r"\bhklm:|hkey_local_machine|winreg\.hkey_local_machine", re.I)
_REG_WRITE = re.compile(r"\b(new-item(property)?|set-item(property)?|remove-item(property)?|rename-item(property)?|clear-item(property)?|copy-item(property)?|move-item(property)?)\b|winreg\.(setvalue\w*|deletekey\w*|deletevalue|createkey\w*)|\breg(?:\.exe)?\s+(add|delete|import|copy|restore)\b", re.I)


def risk_of(code: str) -> Risk:
    plain = re.sub(r"`\r?\n\s*", " ", str(code))
    plain = re.sub(r"`(?=\w)", "", plain)
    plain = _TEMP_DELETE.sub("", plain)
    hits = [rule for rule in RULES if rule[2].search(plain)]
    if _REG_WRITE.search(plain):
        if _REG_PATH_LM.search(plain):
            hits.append(("agir", "Kayıt defterinde sistem geneli (HKLM) ayar değiştirir", _REG_WRITE))
        elif _REG_PATH.search(plain):
            hits.append(("orta", "Kayıt defterini değiştirir", _REG_WRITE))
    unique = {why: (level, why, rx) for level, why, rx in hits}
    hits = sorted(unique.values(), key=lambda r: ORDER[r[0]])
    lines = [ln.strip()[:400] for ln in plain.split("\n") if any(r[2].search(ln) for r in hits)]
    return Risk(hits[0][0] if hits else "", [r[1] for r in hits], lines[:8])


def needs_ask(mode: str, risk: Risk) -> bool:
    """siki = her adım; normal = riskli adımlar; tam = yalnız ağır adımlar."""
    return mode == "siki" or risk.seviye == "agir" or (mode in ("normal", "plan") and risk.seviye == "orta")
