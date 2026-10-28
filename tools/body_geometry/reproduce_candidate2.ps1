param(
    [Parameter(Mandatory = $true)][string]$ProjectRoot,
    [Parameter(Mandatory = $true)][string]$BaselineRoot,
    [Parameter(Mandatory = $true)][string]$OutputRoot
)
$ErrorActionPreference = 'Stop'
$project = [IO.Path]::GetFullPath($ProjectRoot)
$baseline = [IO.Path]::GetFullPath($BaselineRoot)
$output = [IO.Path]::GetFullPath($OutputRoot)
if (Test-Path -LiteralPath $output) { throw 'OutputRoot must be new.' }
$python = Join-Path $project 'tools/.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Verified project Python 3.12.6 is required.' }
Push-Location -LiteralPath $project
try {
    & $python -B -m unittest tools.body_geometry.test_package tools.body_geometry.test_engineering tools.body_geometry.test_panel_repair -v
    if ($LASTEXITCODE -ne 0) { throw 'Regression failed.' }
    New-Item -ItemType Directory -Path $output | Out-Null
    foreach ($name in @('coupe','fastback','track')) {
        & $python -B -m tools.body_geometry.repair_package --baseline (Join-Path $baseline $name) --output (Join-Path $output $name)
        if ($LASTEXITCODE -ne 0) { throw "Candidate generation failed: $name" }
    }
} finally { Pop-Location }
# OpenFOAM checks are separate reviewed commands; this script does not invoke
# WSL, install anything, change permissions, or silently overwrite old evidence.
