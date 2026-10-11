<#
.SYNOPSIS
  External CFD task channel: stages an OpenFOAM case into an ASCII work root,
  runs explicit steps inside WSL2, and records per-step exit codes, logs, a JSON
  manifest and an advisory mesh quality gate.

.DESCRIPTION
  M0 decision-gate prototype for the "WSL2/Linux CFD task channel": process
  invocation + manifest + failure reporting. It does NOT couple CFD into the
  physics step and does NOT perform scientific validation.

  Two implementation constraints handled here:
   - PowerShell -> wsl.exe argument passing cannot carry non-ASCII reliably, so
     all WSL-visible paths live under an ASCII WorkRoot (cases are staged there).
   - Bash commands are written to .sh files and invoked as `wsl bash <file>` to
     avoid fragile multi-layer quoting.

.EXAMPLE
  .\run-case.ps1 -CasePath .\tools\cfd\cases\icoFoam-cavity -CaseName cavity-smoke
#>
param(
    [Parameter(Mandatory = $true)][string]$CasePath,
    [string]$CaseName = "case",
    [string]$Solver = "icoFoam",
    [string]$Distro = "Ubuntu-24.04",
    [string]$OpenFoamDir = "/usr/lib/openfoam/openfoam2606",
    [string]$ManifestDir = "",
    [string]$WorkRoot = "",
    [switch]$SkipCheckMesh,
    [switch]$KeepWork
)
$ErrorActionPreference = 'Stop'

$repoRoot = Split-Path $PSScriptRoot -Parent | Split-Path -Parent
if (-not $ManifestDir) { $ManifestDir = Join-Path $repoRoot 'external-cfd\manifests' }
if (-not $WorkRoot) { $WorkRoot = Join-Path $env:LOCALAPPDATA 'Temp\vehicle-cfd' }
New-Item -ItemType Directory -Path $ManifestDir -Force | Out-Null
New-Item -ItemType Directory -Path $WorkRoot -Force | Out-Null
if ($WorkRoot -match '[^\x20-\x7E]') { throw "WorkRoot must be ASCII-only: $WorkRoot" }

if (-not (Test-Path (Join-Path $CasePath 'system\controlDict'))) {
    throw "Not an OpenFOAM case (system\controlDict missing): $CasePath"
}
$caseAbs = (Resolve-Path $CasePath).Path
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$taskId = "$CaseName-$stamp"
$taskDir = Join-Path $WorkRoot $taskId
$workCase = Join-Path $taskDir 'case'
New-Item -ItemType Directory -Path $workCase -Force | Out-Null
Copy-Item -Path (Join-Path $caseAbs '*') -Destination $workCase -Recurse -Force

function Convert-ToWslPath([string]$WindowsPath) {
    $fwdslash = $WindowsPath -replace '\\', '/'
    $result = (& wsl -d $Distro -- wslpath -a -- $fwdslash 2>$null | Select-Object -First 1)
    if (-not $result) { throw "wslpath failed for $WindowsPath" }
    return $result
}
function Write-WslScript([string]$Path, [string]$Content) {
    $lf = $Content -replace "`r`n", "`n"
    [IO.File]::WriteAllText($Path, $lf, (New-Object System.Text.UTF8Encoding($false)))
}

$workCaseWsl = Convert-ToWslPath $workCase

# Version probes.
$probePath = Join-Path $taskDir 'probe-version.sh'
Write-WslScript $probePath "source $OpenFoamDir/etc/bashrc >/dev/null 2>&1 || true`necho `"of=`$WM_PROJECT_VERSION`"`nuname -r`n"
$probeOut = (& wsl -d $Distro -- bash (Convert-ToWslPath $probePath) 2>$null)
$ofVersion = (($probeOut | Where-Object { $_ -like 'of=*' }) -replace '^of=', '')
$kernel = ($probeOut | Where-Object { $_ -like '*-microsoft*' } | Select-Object -First 1)
$wslVersionText = ((& wsl --version 2>&1 | Out-String) -replace "`0", '')
$wslVersion = ([regex]::Match($wslVersionText, '(\d+\.\d+\.\d+\.\d+)')).Groups[1].Value

$steps = [ordered]@{ blockMesh = 'blockMesh' }
$steps[$Solver] = $Solver
if (-not $SkipCheckMesh) { $steps['checkMesh'] = 'checkMesh' }

$results = [ordered]@{}
$failed = $false
foreach ($stepName in $steps.Keys) {
    $cmd = $steps[$stepName]
    $logName = "log.$stepName"
    $stepScript = Join-Path $taskDir "step-$stepName.sh"
    Write-WslScript $stepScript "source $OpenFoamDir/etc/bashrc >/dev/null 2>&1 || true`ncd '$workCaseWsl'`n$cmd > $logName 2>&1`nexit `$?`n"
    $sw = [Diagnostics.Stopwatch]::StartNew()
    & wsl -d $Distro -- bash (Convert-ToWslPath $stepScript)
    $code = $LASTEXITCODE
    $sw.Stop()
    $results[$stepName] = [ordered]@{
        command  = $cmd
        exitCode = $code
        seconds  = [math]::Round($sw.Elapsed.TotalSeconds, 2)
        workLog  = "$workCase\$logName"
    }
    if ($code -ne 0) { $failed = $true; break }
}

# Advisory mesh quality gate.
$meshGate = "not-run"
$meshCells = $null
if (-not $SkipCheckMesh -and -not $failed) {
    $logPath = Join-Path $workCase 'log.checkMesh'
    if (Test-Path $logPath) {
        $text = Get-Content $logPath -Raw
        $meshCells = ([regex]::Match($text, 'cells:\s+(\d+)')).Groups[1].Value
        if ($text -match 'Mesh OK') { $meshGate = 'mesh-ok' }
        elseif ($text -match 'Failed mesh check') { $meshGate = 'failed' }
        else { $meshGate = 'unknown' }
    }
}

$manifest = [ordered]@{
    schemaVersion   = 1
    taskId          = $taskId
    generatedAt     = (Get-Date).ToString('o')
    status          = if ($failed) { 'failed' } else { 'completed' }
    scientificState = 'unvalidated'
    case            = [ordered]@{
        name          = $CaseName
        sourceWindows = $caseAbs
        workWindows   = $workCase
        workWsl       = $workCaseWsl
        inputHashes   = [ordered]@{
            controlDict   = (Get-FileHash (Join-Path $caseAbs 'system\controlDict') -Algorithm SHA256).Hash
            blockMeshDict = (Get-FileHash (Join-Path $caseAbs 'system\blockMeshDict') -Algorithm SHA256).Hash
        }
    }
    environment     = [ordered]@{
        wslVersion      = $wslVersion
        distro          = $Distro
        openFoamVersion = $ofVersion
        openFoamDir     = $OpenFoamDir
        kernel          = $kernel
    }
    steps           = $results
    qualityGate     = [ordered]@{ mesh = $meshGate; meshCells = $meshCells; note = 'advisory; not scientific validation' }
}
$manifestPath = Join-Path $ManifestDir "$taskId.json"
[IO.File]::WriteAllText($manifestPath, ($manifest | ConvertTo-Json -Depth 8),
    (New-Object System.Text.UTF8Encoding($false)))

# Copy logs back next to the original case for convenient inspection.
Get-ChildItem $workCase -Filter 'log.*' -ErrorAction SilentlyContinue | ForEach-Object {
    Copy-Item $_.FullName -Destination $caseAbs -Force
}

"CFD task: $taskId"
"  status        : $($manifest.status)"
"  openfoam      : $ofVersion (wsl $wslVersion, $Distro)"
foreach ($k in $results.Keys) { "  step $k : exit=$($results[$k].exitCode) ($($results[$k].seconds)s)" }
"  quality gate  : $meshGate (cells=$meshCells)"
"  manifest      : $manifestPath"
if (-not $KeepWork) { Remove-Item $taskDir -Recurse -Force -ErrorAction SilentlyContinue }
if ($failed) { exit 1 }
