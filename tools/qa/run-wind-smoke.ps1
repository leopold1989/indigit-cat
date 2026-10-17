[CmdletBinding()]
param([string]$BuildDir = "", [string]$EvidenceDir = "")
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot 'wind-smoke-evidence.ps1')
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
if ([string]::IsNullOrWhiteSpace($BuildDir)) { $BuildDir = Join-Path $root 'build' }
$requestedBuildDir = [IO.Path]::GetFullPath($BuildDir)
# The cache records the actual configured path, often V:/build on the reference
# machine. Use that spelling for CTest and artifact roots, not a guessed clone.
# Even a missing/stale build or an invalid output request leaves a failure record.
trap {
    $message = $_.Exception.Message
    try {
        if ([string]::IsNullOrWhiteSpace($runRoot)) {
            $runRoot = Join-Path $requestedBuildDir ('wind-smoke-qa\preflight-failed-' + [guid]::NewGuid().ToString('N'))
            New-Item -ItemType Directory -Path $runRoot -Force | Out-Null
        }
        $failureHead = (& git -C $root rev-parse HEAD | Out-String).Trim()
        & git -C $root status --short 1> (Join-Path $runRoot 'preflight-status.txt') 2> (Join-Path $runRoot 'preflight-status.stderr.log')
        & git -C $root diff --binary HEAD 1> (Join-Path $runRoot 'preflight-diff.patch') 2> (Join-Path $runRoot 'preflight-diff.stderr.log')
        Write-WindSmokeJson (Join-Path $runRoot 'preflight-failure.json') ([ordered]@{
            result='FAIL'; wrapperExit=1; failure=$message; head=$failureHead
            requestedBuildDir=$requestedBuildDir; evidenceRequest=$EvidenceDir; runRoot=$runRoot
            expectedTests=@(Get-WindSmokeExpectedTests); selectedTests=@(); executedTests=@()
            selectionExit=$null; ctestExit=$null; invocation=$MyInvocation.Line
        })
        Write-Output "Preflight failure artifacts: $runRoot"
    } catch { Write-Warning ('Could not persist preflight failure: ' + $_.Exception.Message) }
    Write-Warning $message
    exit 1
}
$cache = Join-Path $requestedBuildDir 'CMakeCache.txt'
if (-not (Test-Path -LiteralPath $cache -PathType Leaf)) { throw "No configured build: $cache. Pass -BuildDir (reference: V:\build); this wrapper never configures or builds." }
$cacheText = Get-Content -LiteralPath $cache -Raw
$binary = [regex]::Match($cacheText, '(?m)^CMAKE_CACHEFILE_DIR:INTERNAL=(.+)\r?$').Groups[1].Value.Trim()
$source = [regex]::Match($cacheText, '(?m)^CMAKE_HOME_DIRECTORY:INTERNAL=(.+)\r?$').Groups[1].Value.Trim()
if ([string]::IsNullOrWhiteSpace($binary) -or [string]::IsNullOrWhiteSpace($source)) { throw 'Build cache lacks binary/source identity' }
$BuildDir = (Resolve-Path -LiteralPath $binary).Path
if ((Get-FileHash -LiteralPath (Join-Path $BuildDir 'CMakeCache.txt') -Algorithm SHA256).Hash -ne (Get-FileHash -LiteralPath $cache -Algorithm SHA256).Hash) { throw 'Configured build path does not resolve to requested cache' }
if ([string]::IsNullOrWhiteSpace($EvidenceDir)) { $EvidenceDir = Join-Path $BuildDir 'wind-smoke-qa' }
$EvidenceDir = [IO.Path]::GetFullPath($EvidenceDir)
$binaryPrefix = $BuildDir.TrimEnd('\', '/') + [IO.Path]::DirectorySeparatorChar
if (-not $EvidenceDir.StartsWith($binaryPrefix, [StringComparison]::OrdinalIgnoreCase)) { throw 'EvidenceDir must be a dedicated child of the configured binary directory' }
New-Item -ItemType Directory -Path $EvidenceDir -Force | Out-Null
$runRoot = Join-Path $EvidenceDir ('run-' + (Get-Date).ToUniversalTime().ToString('yyyyMMddTHHmmssfffZ') + '-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $runRoot | Out-Null
$native = Join-Path $runRoot 'native'
New-Item -ItemType Directory -Path $native | Out-Null
$commands = New-Object System.Collections.ArrayList
$failures = New-Object System.Collections.ArrayList
$selectedNames = @()
$executedNames = @()
$nativeDirectories = @()
$selectionExit = $null
$ctestExit = $null
$exitCode = 1
$before = @(Get-Process vehicle_desktop -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Id)
$after = @()
$oldPath = $env:PATH
$oldGcc = $env:GCC_EXEC_PREFIX
$oldQpa = $env:QT_QPA_PLATFORM
$oldNative = $env:VEHICLE_TUNNEL_QA_ROOT
$ctest = Join-Path $source 'tools\.venv\Scripts\ctest.exe'
$pattern = '^scene\.smoke_qt_(shader|depth|presentation|matrix|lifecycle|paired|fallback)$'
$location = Get-Location
function Invoke-RecordedCtest([string[]]$Arguments, [string]$Stem) {
    $stdout = Join-Path $runRoot ($Stem + '.stdout.log')
    $stderr = Join-Path $runRoot ($Stem + '.stderr.log')
    [void]$commands.Add([ordered]@{ executable=$ctest; arguments=$Arguments; workingDirectory=$BuildDir; stdout=$stdout; stderr=$stderr })
    Write-WindSmokeJson (Join-Path $runRoot 'commands.json') @($commands)
    $savedPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        $global:LASTEXITCODE = $null
        & $ctest @Arguments 1> $stdout 2> $stderr
        $result = $LASTEXITCODE
    } finally { $ErrorActionPreference = $savedPreference }
    if ($null -eq $result) { throw "CTest did not return an exit code: $ctest" }
    [IO.File]::WriteAllText((Join-Path $runRoot ($Stem + '.exit.txt')), "$result`n")
    return $result
}
try {
    Set-Location -LiteralPath $root
    $head = (& git rev-parse HEAD | Out-String).Trim()
    if ($LASTEXITCODE -ne 0) { throw 'Cannot record source HEAD' }
    [IO.File]::WriteAllText((Join-Path $runRoot 'head.txt'), $head + "`n")
    & git status --short 1> (Join-Path $runRoot 'status.txt') 2> (Join-Path $runRoot 'git-status.stderr.log')
    if ($LASTEXITCODE -ne 0) { throw 'Cannot record source status' }
    & git diff --binary HEAD 1> (Join-Path $runRoot 'diff.patch') 2> (Join-Path $runRoot 'git-diff.stderr.log')
    if ($LASTEXITCODE -ne 0) { throw 'Cannot record source diff' }
    $configuredHead = (& git -C $source rev-parse HEAD | Out-String).Trim()
    if ($LASTEXITCODE -ne 0 -or $configuredHead -ne $head) { throw 'Configured source HEAD differs from this wrapper worktree' }
    & git -C $source status --short 1> (Join-Path $runRoot 'configured-status.txt') 2> (Join-Path $runRoot 'configured-status.stderr.log')
    if ($LASTEXITCODE -ne 0) { throw 'Cannot record configured source status' }
    & git -C $source diff --binary HEAD 1> (Join-Path $runRoot 'configured-diff.patch') 2> (Join-Path $runRoot 'configured-diff.stderr.log')
    if ($LASTEXITCODE -ne 0) { throw 'Cannot record configured source diff' }
    foreach ($pair in @(@('status.txt', 'configured-status.txt'), @('diff.patch', 'configured-diff.patch'))) {
        if ((Get-FileHash -LiteralPath (Join-Path $runRoot $pair[0]) -Algorithm SHA256).Hash -ne (Get-FileHash -LiteralPath (Join-Path $runRoot $pair[1]) -Algorithm SHA256).Hash) {
            throw 'Configured source working changes differ from wrapper worktree'
        }
    }
    foreach ($relative in @('CMakeLists.txt', 'tests\tunnel_qt_test.cmake', 'tools\qa\run-wind-smoke.ps1', 'tools\qa\wind-smoke-evidence.ps1')) {
        if ((Get-FileHash -LiteralPath (Join-Path $source $relative) -Algorithm SHA256).Hash -ne (Get-FileHash -LiteralPath (Join-Path $root $relative) -Algorithm SHA256).Hash) { throw "Configured source differs: $relative" }
    }
    if (-not (Test-Path -LiteralPath $ctest -PathType Leaf)) { throw "Project CTest is missing: $ctest" }
    $env:PATH = (Join-Path $source 'tools\qt\Tools\mingw1310_64\bin') + ';' + (Join-Path $source 'tools\qt\6.8.3\mingw_64\bin') + ';' + (Join-Path $source 'tools\.venv\Scripts') + ';' + $oldPath
    $env:GCC_EXEC_PREFIX = (Join-Path $source 'tools\qt\Tools\mingw1310_64\lib\gcc') + '\'
    $env:QT_QPA_PLATFORM = 'windows'
    $env:VEHICLE_TUNNEL_QA_ROOT = $native
    Set-Location -LiteralPath $BuildDir
    $selectionExit = Invoke-RecordedCtest @('--test-dir', $BuildDir, '-R', $pattern, '--show-only=json-v1', '--no-tests=error') 'selection'
    if ($selectionExit -ne 0) { throw "CTest selection failed: $selectionExit" }
    $selection = Get-Content -LiteralPath (Join-Path $runRoot 'selection.stdout.log') -Raw | ConvertFrom-Json
    $selectedNames = @($selection.tests | ForEach-Object { $_.name })
    Write-WindSmokeJson (Join-Path $runRoot 'selected-tests.json') $selectedNames
    [void](Assert-WindSmokeSelection (Join-Path $runRoot 'selection.stdout.log'))
    $ctestExit = Invoke-RecordedCtest @('--test-dir', $BuildDir, '-R', $pattern, '--no-tests=error', '--output-on-failure', '--output-log', (Join-Path $runRoot 'ctest.log'), '--output-junit', (Join-Path $runRoot 'junit.xml')) 'execution'
    # Always preserve actual executed names, including unsuccessful cases.
    [xml]$junit = Get-Content -LiteralPath (Join-Path $runRoot 'junit.xml') -Raw
    $executedNames = @($junit.SelectNodes('//testcase') | ForEach-Object { $_.GetAttribute('name') })
    Write-WindSmokeJson (Join-Path $runRoot 'executed-tests.json') $executedNames
    if ($ctestExit -ne 0) { throw "CTest failed: $ctestExit" }
    [void](Assert-WindSmokeExecution (Join-Path $runRoot 'junit.xml'))
    $nativeDirectories = @(Assert-WindSmokeArtifacts $native)
    $exitCode = 0
} catch {
    [void]$failures.Add($_.Exception.Message)
    Write-Warning $_.Exception.Message
} finally {
    $after = @(Get-Process vehicle_desktop -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Id)
    $remaining = @($after | Where-Object { $before -notcontains $_ })
    if ($remaining.Count -ne 0) { [void]$failures.Add('New desktop processes remain after CTest'); $exitCode = 1 }
    try {
        # No truncation, timestamp guessing, copying, cleaning, or historical paths.
        $artifacts = @(Get-ChildItem -LiteralPath $runRoot -Recurse -File | Sort-Object FullName | ForEach-Object {
            [ordered]@{ path=$_.FullName; relativePath=$_.FullName.Substring($runRoot.Length + 1); bytes=$_.Length; sha256=(Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash }
        })
        Write-WindSmokeJson (Join-Path $runRoot 'artifacts.json') $artifacts
    } catch { [void]$failures.Add('Artifact enumeration/hash failed: ' + $_.Exception.Message); $exitCode = 1 }
    $summary = [ordered]@{
        capturedAt=(Get-Date).ToUniversalTime().ToString('o'); result=$(if ($exitCode -eq 0) { 'PASS' } else { 'FAIL' })
        requestedBuildDir=$requestedBuildDir; buildDir=$BuildDir; configuredSource=$source; wrapperSource=$root
        runRoot=$runRoot; nativeRoot=$native; ctest=$ctest; commands=@($commands); head=$head
        expectedTests=@(Get-WindSmokeExpectedTests); selectedTests=$selectedNames; executedTests=$executedNames
        selectionExit=$selectionExit; ctestExit=$ctestExit; wrapperExit=$exitCode
        desktopProcessesBefore=$before.Count; desktopProcessesAfter=$after.Count; desktopPidsBefore=$before; desktopPidsAfter=$after
        nativeDirectories=$nativeDirectories; artifactsManifest=(Join-Path $runRoot 'artifacts.json'); failures=@($failures)
    }
    try { Write-WindSmokeJson (Join-Path $runRoot 'summary.json') $summary }
    finally {
        $env:PATH=$oldPath; $env:GCC_EXEC_PREFIX=$oldGcc; $env:QT_QPA_PLATFORM=$oldQpa; $env:VEHICLE_TUNNEL_QA_ROOT=$oldNative
        Set-Location -LiteralPath $location.Path
    }
    Write-Output "Wind smoke artifacts: $runRoot"
}
exit $exitCode
