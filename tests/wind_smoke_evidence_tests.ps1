param([Parameter(Mandatory = $true)][string]$Work)
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "..\tools\qa\wind-smoke-evidence.ps1")
function Check([bool]$Ok) { if (-not $Ok) { throw "Evidence regression" } }
function Rejects([scriptblock]$Action) {
    $rejected = $false
    try { & $Action | Out-Null } catch { $rejected = $true }
    Check $rejected
}
# Fixtures only. Never runs CTest, a desktop executable, or a compiler.
$run = Join-Path $Work ([guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $run -Force | Out-Null
$expected = @(Get-WindSmokeExpectedTests)
$selected = Join-Path $run "selected.json"
$tests = @($expected | ForEach-Object { @{ name = $_; properties = @() } })
Write-WindSmokeJson $selected @{ tests = $tests }
Check (@(Assert-WindSmokeSelection $selected).Count -eq 7)
Write-WindSmokeJson $selected @{ tests = @() }
Rejects { Assert-WindSmokeSelection $selected }
Write-WindSmokeJson $selected @{ tests = $tests[0..5] }
Rejects { Assert-WindSmokeSelection $selected }
$tests[0].properties = @(@{ name = "DISABLED"; value = $true })
Write-WindSmokeJson $selected @{ tests = $tests }
Rejects { Assert-WindSmokeSelection $selected }
$tests[0].properties = @()
$cases = ($expected | ForEach-Object { '<testcase name="' + $_ + '" status="run" />' }) -join ""
$junit = Join-Path $run "junit.xml"
[IO.File]::WriteAllText($junit, '<testsuite tests="7">' + $cases + '</testsuite>')
Check (@(Assert-WindSmokeExecution $junit).Count -eq 7)
[IO.File]::WriteAllText($junit, '<testsuite tests="0" />')
Rejects { Assert-WindSmokeExecution $junit }
[IO.File]::WriteAllText($junit, '<testsuite tests="7">' + $cases.Replace('status="run" />', 'status="notrun"><skipped /></testcase>') + '</testsuite>')
Rejects { Assert-WindSmokeExecution $junit }
$native = Join-Path $run "native"
New-Item -ItemType Directory -Path $native | Out-Null
$pngBytes = New-Object byte[] 1024
[byte[]]$signature = @(137,80,78,71,13,10,26,10)
[Array]::Copy($signature, $pngBytes, 8)
foreach ($mode in @("shader", "depth", "presentation", "matrix", "lifecycle", "paired", "fallback")) {
    $runs = @('')
    if ($mode -eq "depth") { $runs = @('-dpr1', '-dpr2') }
    foreach ($suffix in $runs) {
        $directory = Join-Path $native ($mode + '-012345abcdef' + $suffix)
        New-Item -ItemType Directory -Path $directory | Out-Null
        foreach ($name in @('stdout.log', 'stderr.log', 'process-command.txt')) { [IO.File]::WriteAllText((Join-Path $directory $name), '') }
        [IO.File]::WriteAllText((Join-Path $directory 'process-exit.txt'), '0')
        Write-WindSmokeJson (Join-Path $directory 'desktop-metadata.json') @{ path='X:/synthetic/vehicle_desktop.exe'; sha256=('a' * 64); bytes=12345 }
        $completed = @{ shader=3; depth=10; presentation=7; matrix=120; lifecycle=20; paired=2; fallback=2 }[$mode]
        $frames = @()
        $pngs = @()
        if ($mode -eq 'lifecycle') { $pngs = @('lifecycle-cycle0.png', 'lifecycle-cycle19.png') }
        elseif ($mode -eq 'paired') { $pngs = @('paired-0.png', 'paired-1.png', 'paired-peer.png') }
        else {
            for ($i = 0; $i -lt $completed; $i++) {
                $name = $mode + '-' + $i + '.png'
                $frames += @{ png = $name }
                $pngs += $name
            }
            if ($mode -eq 'matrix') { $pngs += 'matrix-contact.png' }
        }
        foreach ($name in $pngs) { [IO.File]::WriteAllBytes((Join-Path $directory $name), $pngBytes) }
        Write-WindSmokeJson (Join-Path $directory ($mode + '.json')) @{ case=$mode; completed=$completed; frames=$frames }
    }
}
$directories = @(Assert-WindSmokeArtifacts $native)
Check ($directories.Count -eq 8)
Check (@(Get-ChildItem -LiteralPath $native -Recurse -File -Filter '*.png').Count -eq 158)
$victim = Join-Path $native 'matrix-012345abcdef\matrix-119.png'
Remove-Item -LiteralPath $victim
Rejects { Assert-WindSmokeArtifacts $native } # >40 files must not truncate coverage
[IO.File]::WriteAllBytes($victim, $pngBytes)
$exitFile = Join-Path $native 'shader-012345abcdef\process-exit.txt'
[IO.File]::WriteAllText($exitFile, '4')
Rejects { Assert-WindSmokeArtifacts $native }
[IO.File]::WriteAllText($exitFile, '0')
$binaryFile = Join-Path $native 'shader-012345abcdef\desktop-metadata.json'
Write-WindSmokeJson $binaryFile @{ path='X:/synthetic/vehicle_desktop.exe'; sha256=('b' * 64); bytes=12345 }
Rejects { Assert-WindSmokeArtifacts $native } # mixed actual binaries must not pass
Write-WindSmokeJson $binaryFile @{ path='X:/synthetic/vehicle_desktop.exe'; sha256=('a' * 64); bytes=12345 }
$current = Join-Path $run 'second-invocation-native'
New-Item -ItemType Directory -Path $current | Out-Null
Rejects { Assert-WindSmokeArtifacts $current } # old complete root cannot cover a new empty run
Check (@(Assert-WindSmokeArtifacts $native).Count -eq 8)
Write-Output 'Evidence fixture checks passed'
