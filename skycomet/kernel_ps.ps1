# Hep açık PowerShell oturumu. "R <no> <base64>" okur, çıktıyı "O <no> <base64>" satırlarıyla yazar.
$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
[Console]::InputEncoding = [Text.UTF8Encoding]::new($false)
$OutputEncoding = [Text.UTF8Encoding]::new($false)
$__in = [Console]::In
$__out = [Console]::Out
function __Send([string]$no, [string]$line) {
    $__out.WriteLine("O $no " + [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($line)))
    $__out.Flush()
}
while ($true) {
    $__raw = $__in.ReadLine()
    if ($null -eq $__raw) { break }
    if (-not $__raw.StartsWith('R ')) { continue }
    $__parts = $__raw.Split(' ', 3)
    $__no = $__parts[1]
    $__code = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($__parts[2]))
    $__ok = $true
    $Error.Clear()
    try {
        . ([scriptblock]::Create($__code)) 2>&1 | Out-String -Stream -Width 220 | ForEach-Object { __Send $__no $_ }
        if ($Error.Count -gt 0) { $__ok = $false }
        if ($LASTEXITCODE -and $LASTEXITCODE -ne 0) { $__ok = $false; __Send $__no "(çıkış kodu $LASTEXITCODE)" }
    } catch {
        $__ok = $false
        __Send $__no ("HATA: " + $_.Exception.Message)
        if ($_.InvocationInfo) { __Send $__no ($_.InvocationInfo.PositionMessage) }
    }
    $global:LASTEXITCODE = 0
    $__out.WriteLine("E $__no " + $(if ($__ok) { 'ok' } else { 'hata' }))
    $__out.Flush()
}
