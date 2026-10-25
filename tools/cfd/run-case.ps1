param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('preflight', 'start', 'status', 'cancel', 'continue')]
    [string]$Action,
    [Parameter(Mandatory = $true)][string]$Job,
    [Parameter(Mandatory = $true)][string]$Python
)
$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
if (-not [IO.Path]::IsPathRooted($Job)) { throw 'Job must be an absolute JSON path' }
if (-not [IO.Path]::IsPathRooted($Python)) { throw 'Python must be an explicit verified absolute path' }
Push-Location -LiteralPath $repoRoot
try {
    $pythonArgv = @('-B', '-m', 'tools.cfd.job', $Action, '--job', $Job)
    & $Python @pythonArgv
    $nativeCode = $LASTEXITCODE
} finally {
    Pop-Location
}
exit $nativeCode
