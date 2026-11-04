param(
    [int]$Task,
    [string]$Case,
    [string]$Context,
    [switch]$List,
    [string]$PythonExecutable,
    [string]$PythonSha256
)
$ErrorActionPreference = 'Stop'
$python = 'C:/Users/94720/AppData/Local/Programs/Python/Python312/python.exe'
$root = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
if ((Get-Location).Path -ne $root) { throw 'Run three-qa from its source root' }

function Get-Task15AbsolutePath([string]$PathValue, [string]$Label) {
    if ([string]::IsNullOrWhiteSpace($PathValue) -or -not [IO.Path]::IsPathRooted($PathValue)) {
        throw "Task15 $Label must be an absolute path"
    }
    $pathRoot = [IO.Path]::GetPathRoot($PathValue)
    if ($pathRoot -notmatch '^(?:[A-Za-z]:[\\/]|\\\\[^\\]+\\[^\\]+\\?)$') {
        throw "Task15 $Label must be an absolute path"
    }
    return [IO.Path]::GetFullPath($PathValue)
}

$contextHandle = $null
$pythonHandle = $null
$originalNoUserSite = $env:PYTHONNOUSERSITE
$originalBytecode = $env:PYTHONDONTWRITEBYTECODE
try {
    if ($Task -eq 15 -and -not $List) {
        if ([string]::IsNullOrWhiteSpace($PythonExecutable) -or
            [string]::IsNullOrWhiteSpace($PythonSha256) -or
            $PythonSha256 -cnotmatch '^[a-f0-9]{64}$') {
            throw 'Task15 requires an explicit Python executable and lowercase SHA-256'
        }
        $contextPath = Get-Task15AbsolutePath $Context 'context'
        $python = Get-Task15AbsolutePath $PythonExecutable 'Python executable'
        if ([IO.Path]::GetExtension($python) -ine '.exe') {
            throw 'Task15 Python executable must be an .exe file'
        }
        $contextHandle = [IO.File]::Open($contextPath, [IO.FileMode]::Open,
            [IO.FileAccess]::Read, [IO.FileShare]::Read)
        $reader = [IO.StreamReader]::new($contextHandle, [Text.UTF8Encoding]::new($false, $true),
            $false, 1024, $true)
        try { $contextJson = $reader.ReadToEnd() } finally { $reader.Dispose() }
        if ($contextJson.StartsWith([string][char]0xfeff, [StringComparison]::Ordinal)) {
            $contextJson = $contextJson.Substring(1)
        }
        $registration = $contextJson | ConvertFrom-Json
        if ($registration -isnot [PSCustomObject] -or
            @($registration.PSObject.Properties.Name) -cnotcontains 'tools' -or
            $registration.tools -isnot [PSCustomObject] -or
            @($registration.tools.PSObject.Properties.Name) -cnotcontains 'python') {
            throw 'Task15 context lacks the registered Python binding'
        }
        $binding = $registration.tools.python
        if ($binding -isnot [PSCustomObject] -or
            @($binding.PSObject.Properties.Name).Count -ne 3 -or
            @($binding.PSObject.Properties.Name) -cnotcontains 'path' -or
            @($binding.PSObject.Properties.Name) -cnotcontains 'bytes' -or
            @($binding.PSObject.Properties.Name) -cnotcontains 'sha256' -or
            $binding.path -isnot [string] -or $binding.sha256 -isnot [string] -or
            ($binding.bytes -isnot [int] -and $binding.bytes -isnot [long]) -or
            $binding.bytes -le 0 -or $binding.sha256 -cnotmatch '^[a-f0-9]{64}$') {
            throw 'Task15 registered Python binding is invalid'
        }
        $registeredPython = Get-Task15AbsolutePath $binding.path 'registered Python'
        if ($registeredPython -ine $python -or $binding.sha256 -cne $PythonSha256) {
            throw 'Task15 Python parameters differ from the context'
        }
        $pythonHandle = [IO.File]::Open($python, [IO.FileMode]::Open,
            [IO.FileAccess]::Read, [IO.FileShare]::Read)
        $sha256 = [Security.Cryptography.SHA256]::Create()
        try {
            $actualSha256 = [BitConverter]::ToString($sha256.ComputeHash($pythonHandle)).Replace('-', '').ToLowerInvariant()
        } finally { $sha256.Dispose() }
        if ($pythonHandle.Length -ne $binding.bytes -or $actualSha256 -cne $PythonSha256) {
            throw 'Task15 Python bytes differ from the context'
        }
    } elseif ($PSBoundParameters.ContainsKey('PythonExecutable') -or $PSBoundParameters.ContainsKey('PythonSha256')) {
        throw 'Task15 Python binding parameters are only valid for a Task15 scenario'
    }
    if (-not (Test-Path -LiteralPath $python -PathType Leaf)) { throw 'Fixed Python missing' }
    $env:PYTHONNOUSERSITE = '1'
    $env:PYTHONDONTWRITEBYTECODE = '1'
    $arguments = @('-X', 'utf8', '-B', (Join-Path $root 'tools\three_qa.py'))
    if ($List) { $arguments += '--list' }
    else { $arguments += @('--task', "$Task", '--case', $Case, '--context', $Context) }
    & $python @arguments
    $result = $LASTEXITCODE
} finally {
    if ($null -ne $pythonHandle) { $pythonHandle.Dispose() }
    if ($null -ne $contextHandle) { $contextHandle.Dispose() }
    $env:PYTHONNOUSERSITE = $originalNoUserSite
    $env:PYTHONDONTWRITEBYTECODE = $originalBytecode
}
exit $result
