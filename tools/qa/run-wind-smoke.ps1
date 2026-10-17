[CmdletBinding()]
param([string]$EvidenceDir = "")
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $root
if ([string]::IsNullOrWhiteSpace($EvidenceDir)) {
    $EvidenceDir = Join-Path $root "build\wind-smoke-qa\task-09-native"
}
New-Item -ItemType Directory -Force -Path $EvidenceDir | Out-Null
$env:PATH = (Join-Path $root "tools\qt\Tools\mingw1310_64\bin") + ";" +
            (Join-Path $root "tools\qt\6.8.3\mingw_64\bin") + ";" +
            (Join-Path $root "tools\.venv\Scripts") + ";" + $env:PATH
$env:GCC_EXEC_PREFIX = (Join-Path $root "tools\qt\Tools\mingw1310_64\lib\gcc") + "\"
$env:QT_QPA_PLATFORM = "windows"
$before = @(Get-Process vehicle_desktop -ErrorAction SilentlyContinue).Count
$ctest = Join-Path $root "tools\.venv\Scripts\ctest.exe"
$log = Join-Path $EvidenceDir "ctest.log"
& $ctest --preset windows-mingw-debug -R '^scene\.smoke_qt_' --output-on-failure 2>&1 | Tee-Object -FilePath $log
$code = $LASTEXITCODE
$after = @(Get-Process vehicle_desktop -ErrorAction SilentlyContinue).Count
$native = Join-Path $root ".omo\evidence\task9\native"
$artifacts = @()
if (Test-Path $native) {
    $artifacts = @(Get-ChildItem $native -Recurse -File |
        Where-Object { $_.Extension -eq ".json" -or $_.Extension -eq ".png" } |
        Sort-Object LastWriteTime -Descending | Select-Object -First 40 |
        ForEach-Object { [ordered]@{ path = $_.FullName; bytes = $_.Length } })
}
$summary = [ordered]@{
    capturedAt = (Get-Date).ToString("o")
    head = ((git rev-parse HEAD) | Out-String).Trim()
    status = ((git status --short) | Out-String).Trim()
    ctestExit = $code
    desktopProcessesBefore = $before
    desktopProcessesAfter = $after
    log = $log
    artifacts = $artifacts
}
$summary | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $EvidenceDir "summary.json") -Encoding UTF8
exit $code

