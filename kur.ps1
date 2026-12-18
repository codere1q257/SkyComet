# SkyComet kurulumu: dosyaları %LOCALAPPDATA%\SkyComet içine kopyalar, masaüstü ve Başlat kısayolu açar,
# terminalde "skycomet" komutunu ekler. Yönetici izni gerekmez. Var olan ayarlar ve sohbetler (~\.skycomet) korunur.
$ErrorActionPreference = 'Stop'
$src = $PSScriptRoot
$dst = Join-Path $env:LOCALAPPDATA 'SkyComet'
Write-Host ''
Write-Host '  SKYCOMET kurulumu' -ForegroundColor Cyan
Write-Host ''

if (-not (Test-Path "$src\python\python.exe")) {
    # Kaynak koddan kurulum: sistemdeki Python ile
    Write-Host '  Gömülü Python yok; bu klasör kaynak kod. Bağımlılıklar sistem Python''una kuruluyor...'
    if (Get-Command py -ErrorAction SilentlyContinue) { py -m pip install -q -r "$src\requirements.txt" } else { python -m pip install -q -r "$src\requirements.txt" }
    $dst = $src
} else {
    Get-Process pythonw, python -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$dst*" } | Stop-Process -Force -ErrorAction SilentlyContinue
    New-Item -ItemType Directory -Force $dst | Out-Null
    robocopy $src $dst /E /NFL /NDL /NJH /NJS /NP /XD __pycache__ | Out-Null
}

$launcher = if (Test-Path "$dst\python\pythonw.exe") { "$dst\python\pythonw.exe" } else { (Get-Command pythonw -ErrorAction SilentlyContinue).Source }
if (-not $launcher) { $launcher = (Get-Command py -ErrorAction SilentlyContinue).Source }
$icon = "$dst\skycomet\app.ico"
$shell = New-Object -ComObject WScript.Shell
foreach ($place in @([Environment]::GetFolderPath('Desktop'), (Join-Path ([Environment]::GetFolderPath('Programs')) ''))) {
    $lnk = $shell.CreateShortcut((Join-Path $place 'SkyComet.lnk'))
    $lnk.TargetPath = $launcher
    $lnk.Arguments = '-m skycomet pencere'
    $lnk.WorkingDirectory = $dst
    $lnk.IconLocation = $icon
    $lnk.Description = 'SkyComet - kişisel bilgisayar ajanı'
    $lnk.Save()
}

# Terminal komutu: skycomet
$bin = Join-Path $env:LOCALAPPDATA 'SkyComet\bin'
New-Item -ItemType Directory -Force $bin | Out-Null
$python = if (Test-Path "$dst\python\python.exe") { "$dst\python\python.exe" } else { 'py' }
@"
@echo off
chcp 65001 >nul
cd /d "$dst"
"$python" -m skycomet %*
"@ | Set-Content "$bin\skycomet.cmd" -Encoding ascii
$userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
if (($userPath -split ';') -notcontains $bin) {
    [Environment]::SetEnvironmentVariable('Path', ($userPath.TrimEnd(';') + ';' + $bin), 'User')
}

Write-Host '  Kuruldu.' -ForegroundColor Green
Write-Host "  Klasör   : $dst"
Write-Host '  Pencere  : masaüstündeki SkyComet kısayolu'
Write-Host '  Terminal : yeni bir terminal aç ve  skycomet cli  yaz'
Write-Host ''
Start-Process $launcher -ArgumentList '-m skycomet pencere' -WorkingDirectory $dst
