# Pure evidence validators shared by the native wrapper and fixture-only tests.
# Windows PowerShell 5.1, ASCII source, no external modules.
function Write-WindSmokeJson([string]$Path, $Value) {
    $json = ConvertTo-Json -InputObject $Value -Depth 30
    [IO.File]::WriteAllText($Path, $json, (New-Object Text.UTF8Encoding($false)))
}
function Get-WindSmokeExpectedTests {
    @('shader', 'depth', 'presentation', 'matrix', 'lifecycle', 'paired', 'fallback') |
        ForEach-Object { 'scene.smoke_qt_' + $_ }
}
function Assert-WindSmokeNames([string[]]$Names) {
    $expected = @(Get-WindSmokeExpectedTests | Sort-Object)
    $actual = @($Names | Sort-Object)
    if ($actual.Count -ne 7 -or (($actual -join '|') -cne ($expected -join '|'))) {
        throw "Expected exactly the seven native smoke tests; actual: $($actual -join ', ')"
    }
}
function Assert-WindSmokeSelection([string]$Path) {
    $selection = Get-Content -LiteralPath $Path -Raw | ConvertFrom-Json
    $names = @($selection.tests | ForEach-Object { $_.name })
    Assert-WindSmokeNames $names
    foreach ($test in $selection.tests) {
        foreach ($property in $test.properties) {
            if ($property.name -eq 'DISABLED' -and "$($property.value)" -match '^(true|on|1)$') {
                throw "Selected test is disabled: $($test.name)"
            }
        }
    }
    return $names
}
function Assert-WindSmokeExecution([string]$Path) {
    [xml]$report = Get-Content -LiteralPath $Path -Raw
    $cases = @($report.SelectNodes('//testcase'))
    $names = @($cases | ForEach-Object { $_.GetAttribute('name') })
    Assert-WindSmokeNames $names
    foreach ($case in $cases) {
        if ($case.GetAttribute('status') -ne 'run' -or $case.SelectNodes('skipped|failure|error').Count -ne 0) {
            throw "Test was skipped, disabled, failed or not executed: $($case.GetAttribute('name'))"
        }
    }
    return $names
}
function Assert-WindSmokePng([string]$Directory, [string]$Name) {
    if ([string]::IsNullOrWhiteSpace($Name) -or [IO.Path]::IsPathRooted($Name)) { throw 'Invalid PNG reference' }
    $path = [IO.Path]::GetFullPath((Join-Path $Directory $Name))
    $prefix = [IO.Path]::GetFullPath($Directory).TrimEnd('\', '/') + [IO.Path]::DirectorySeparatorChar
    if (-not $path.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) { throw 'PNG escapes current case' }
    $file = Get-Item -LiteralPath $path
    if ($file.Length -lt 1024) { throw "Empty PNG: $path" }
    $stream = [IO.File]::OpenRead($path)
    try {
        $bytes = New-Object byte[] 8
        if ($stream.Read($bytes, 0, 8) -ne 8 -or ([BitConverter]::ToString($bytes) -ne '89-50-4E-47-0D-0A-1A-0A')) {
            throw "Invalid PNG signature: $path"
        }
    } finally { $stream.Dispose() }
}
function Assert-WindSmokeArtifacts([string]$NativeRoot) {
    $directories = @(Get-ChildItem -LiteralPath $NativeRoot -Directory)
    if ($directories.Count -ne 8) { throw 'Expected eight current-run native process directories (including two DPR depth cases)' }
    $binaryHashes = @()
    foreach ($mode in @('shader', 'depth', 'presentation', 'matrix', 'lifecycle', 'paired', 'fallback')) {
        $pattern = '^' + $mode + '-[0-9a-f]{12}'
        if ($mode -eq 'depth') { $pattern += '-dpr[12]$' } else { $pattern += '$' }
        $cases = @($directories | Where-Object { $_.Name -match $pattern })
        $required = 1
        if ($mode -eq 'depth') { $required = 2 }
        if ($cases.Count -ne $required) { throw "Missing or duplicate native mode: $mode" }
        if ($mode -eq 'depth' -and @($cases | ForEach-Object { $_.Name.Substring($_.Name.Length - 4) } | Select-Object -Unique).Count -ne 2) {
            throw 'Both depth DPR1 and DPR2 are required'
        }
        foreach ($case in $cases) {
            foreach ($name in @('stdout.log', 'stderr.log', 'process-exit.txt', 'process-command.txt', 'desktop-metadata.json', ($mode + '.json'))) {
                if (-not (Test-Path -LiteralPath (Join-Path $case.FullName $name) -PathType Leaf)) { throw "Missing current process artifact: $($case.FullName)/$name" }
            }
            if ((Get-Content -LiteralPath (Join-Path $case.FullName 'process-exit.txt') -Raw).Trim() -ne '0') { throw "Native process failed: $($case.FullName)" }
            $binary = Get-Content -LiteralPath (Join-Path $case.FullName 'desktop-metadata.json') -Raw | ConvertFrom-Json
            if ([string]::IsNullOrWhiteSpace($binary.path) -or $binary.sha256 -notmatch '^[0-9a-fA-F]{64}$' -or [long]$binary.bytes -le 0) { throw 'Missing/invalid actual desktop binary identity' }
            $binaryHashes += $binary.sha256.ToLowerInvariant() + ':' + $binary.bytes
            $report = Get-Content -LiteralPath (Join-Path $case.FullName ($mode + '.json')) -Raw | ConvertFrom-Json
            $completed = @{ shader=3; depth=10; presentation=7; matrix=120; lifecycle=20; paired=2; fallback=2 }[$mode]
            if ($report.case -ne $mode -or $report.completed -ne $completed) { throw "Incomplete native report: $mode" }
            if ($mode -eq 'lifecycle') { $pngs = @('lifecycle-cycle0.png', 'lifecycle-cycle19.png') }
            elseif ($mode -eq 'paired') { $pngs = @('paired-0.png', 'paired-1.png', 'paired-peer.png') }
            else {
                $pngs = @($report.frames | ForEach-Object { $_.png })
                if ($pngs.Count -ne $completed -or @($pngs | Select-Object -Unique).Count -ne $completed) { throw "Missing/duplicate frame PNG references: $mode" }
                if ($mode -eq 'matrix') { $pngs += 'matrix-contact.png' }
            }
            foreach ($name in $pngs) { Assert-WindSmokePng $case.FullName $name }
        }
    }
    if (@($binaryHashes | Select-Object -Unique).Count -ne 1) { throw 'Native cases ran different desktop binaries' }
    return @($directories | ForEach-Object { $_.FullName })
}
