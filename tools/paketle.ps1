# SkyComet dağıtım paketi: gömülü Python + bağımlılıklar + SkyComet + kurulum.
# Çıktı: dist\SkyComet-<sürüm>-windows-x64.zip  (indirip açınca Python ayrıca kurulmaz)
# Kullanım: powershell -ExecutionPolicy Bypass -File tools\paketle.ps1 [-PythonVersion 3.12.10]
param([string]$PythonVersion = '3.12.10')
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$root = Split-Path -Parent $PSScriptRoot
$version = (Select-String -Path "$root\skycomet\__init__.py" -Pattern '__version__ = "(.+)"').Matches[0].Groups[1].Value
$build = Join-Path $root 'build\SkyComet'
$dist = Join-Path $root 'dist'
if (Test-Path $build) { Remove-Item $build -Recurse -Force }
New-Item -ItemType Directory -Force $build, $dist | Out-Null

Write-Host "1/5 Gömülü Python $PythonVersion indiriliyor (python.org)"
$zip = Join-Path $env:TEMP "python-$PythonVersion-embed-amd64.zip"
if (-not (Test-Path $zip)) {
    Invoke-WebRequest "https://www.python.org/ftp/python/$PythonVersion/python-$PythonVersion-embed-amd64.zip" -OutFile $zip
}
Expand-Archive $zip -DestinationPath "$build\python" -Force
# site-packages ve üst klasör (skycomet paketi) yolu açılır
$pth = Get-ChildItem "$build\python" -Filter 'python*._pth' | Select-Object -First 1
$zipName = 'python' + ($PythonVersion -replace '^(\d+)\.(\d+).*', '$1$2') + '.zip'
@($zipName, '.', 'Lib\site-packages', '..', 'import site') | Set-Content $pth.FullName -Encoding ascii

Write-Host '2/5 pip kuruluyor'
$getpip = Join-Path $env:TEMP 'get-pip.py'
if (-not (Test-Path $getpip)) { Invoke-WebRequest 'https://bootstrap.pypa.io/get-pip.py' -OutFile $getpip }
& "$build\python\python.exe" $getpip --no-warn-script-location -q
if ($LASTEXITCODE) { throw 'pip kurulamadı' }

Write-Host '3/5 Bağımlılıklar kuruluyor'
& "$build\python\python.exe" -m pip install --no-warn-script-location -q setuptools wheel
& "$build\python\python.exe" -m pip install --no-warn-script-location -q -r "$root\requirements.txt"
if ($LASTEXITCODE) { throw 'bağımlılıklar kurulamadı' }

Write-Host '4/5 SkyComet kopyalanıyor'
Copy-Item "$root\skycomet" "$build\skycomet" -Recurse
Get-ChildItem "$build\skycomet" -Recurse -Directory -Filter '__pycache__' | Remove-Item -Recurse -Force
Copy-Item "$root\kur.ps1", "$root\README.md", "$root\LICENSE" $build
@'
@echo off
chcp 65001 >nul
"%~dp0python\python.exe" -m skycomet %*
'@ | Set-Content "$build\skycomet.cmd" -Encoding ascii
@'
@echo off
start "" "%~dp0python\pythonw.exe" -m skycomet pencere
'@ | Set-Content "$build\SkyComet.cmd" -Encoding ascii
@'
@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0kur.ps1"
pause
'@ | Set-Content "$build\KUR.cmd" -Encoding ascii
& "$build\python\python.exe" -c "import skycomet, aiohttp, playwright, mss, psutil; print('SkyComet', skycomet.__version__, 'hazır')"
if ($LASTEXITCODE) { throw 'paket denetimi başarısız' }

Write-Host '5/5 Zip yapılıyor'
$out = Join-Path $dist "SkyComet-$version-windows-x64.zip"
if (Test-Path $out) { Remove-Item $out }
Compress-Archive -Path "$build\*" -DestinationPath $out -CompressionLevel Optimal
$hash = (Get-FileHash $out -Algorithm SHA256).Hash
"$hash  $(Split-Path $out -Leaf)" | Set-Content "$out.sha256" -Encoding ascii
Write-Host "Hazır: $out ($([math]::Round((Get-Item $out).Length / 1MB)) MB)  SHA256 $hash"
