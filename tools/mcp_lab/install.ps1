param()
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$ProjectPython = Join-Path $Root 'tools/.venv/Scripts/python.exe'
$Runtime = Join-Path $Root 'experiments/mcp-lab-runtime/.venv'
if ((& $ProjectPython --version) -ne 'Python 3.12.6') { throw 'Python 3.12.6 required' }
if (-not (Test-Path $Runtime)) {
    & $ProjectPython -m venv $Runtime
    if ($LASTEXITCODE -ne 0) { throw 'venv creation failed' }
}
$LabPython = Join-Path $Runtime 'Scripts/python.exe'
& $LabPython -m pip --isolated install --index-url https://pypi.org/simple --only-binary=:all: --require-hashes --no-cache-dir -r (Join-Path $PSScriptRoot 'requirements-win-cp312.lock')
if ($LASTEXITCODE -ne 0) { throw 'BLOCKED: locked install failed' }
& $LabPython -m pip check
if ($LASTEXITCODE -ne 0) { throw 'BLOCKED: pip check failed' }
