param(
    [int]$Task,
    [string]$Case,
    [string]$Context,
    [switch]$List
)
$ErrorActionPreference = 'Stop'
$python = 'C:/Users/94720/AppData/Local/Programs/Python/Python312/python.exe'
$root = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
if ((Get-Location).Path -ne $root) { throw 'Run three-qa from its source root' }
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) { throw 'Fixed Python missing' }
$originalNoUserSite = $env:PYTHONNOUSERSITE
$originalBytecode = $env:PYTHONDONTWRITEBYTECODE
try {
    $env:PYTHONNOUSERSITE = '1'
    $env:PYTHONDONTWRITEBYTECODE = '1'
    $arguments = @('-X', 'utf8', '-B', (Join-Path $root 'tools/three_qa.py'))
    if ($List) { $arguments += '--list' }
    else { $arguments += @('--task', "$Task", '--case', $Case, '--context', $Context) }
    & $python @arguments
    $result = $LASTEXITCODE
} finally {
    $env:PYTHONNOUSERSITE = $originalNoUserSite
    $env:PYTHONDONTWRITEBYTECODE = $originalBytecode
}
exit $result
