$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path -LiteralPath 'node_modules/typescript/bin/tsc')) {
    & npm.cmd ci --ignore-scripts --no-audit --no-fund
    if ($LASTEXITCODE -ne 0) { throw 'npm ci failed' }
}
& npm.cmd run build
if ($LASTEXITCODE -ne 0) { throw 'TypeScript build failed' }
& node server.mjs
