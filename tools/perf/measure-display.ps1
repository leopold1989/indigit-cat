# Windows PowerShell 5.1; registered project SDK only. No build or science-status edits.
param([Parameter(Mandatory = $true)][string]$OutputDir)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$binary = Join-Path $root 'build\vehicle_desktop.exe'
if ([IO.Path]::IsPathRooted($OutputDir)) { throw 'Use a path relative to the repository.' }
$destination = [IO.Path]::GetFullPath((Join-Path $root $OutputDir))
$buildPrefix = (Join-Path $root 'build') + [IO.Path]::DirectorySeparatorChar
if (-not $destination.StartsWith($buildPrefix, [StringComparison]::OrdinalIgnoreCase)) { throw 'Output must be a dedicated child of build.' }
if (Test-Path -LiteralPath $destination) { throw 'Refusing to overwrite earlier evidence.' }
if (-not (Test-Path -LiteralPath $binary -PathType Leaf)) { throw 'Build vehicle_desktop first.' }
New-Item -ItemType Directory -Path $destination | Out-Null
$utf8 = New-Object Text.UTF8Encoding($false)
function Write-Json($Path, $Value) {
    [IO.File]::WriteAllText($Path, ($Value | ConvertTo-Json -Depth 12), $utf8)
}
function Number($Value) { return [double]::Parse($Value, [Globalization.CultureInfo]::InvariantCulture) }
function Stats($Values) {
    $sorted = @($Values | Sort-Object)
    if ($sorted.Count -eq 0) { return @{ count=0; p50_ms=$null; p95_ms=$null; max_ms=$null } }
    return @{ count=$sorted.Count; p50_ms=$sorted[[math]::Floor(.5 * $sorted.Count)];
        p95_ms=$sorted[[math]::Floor(.95 * $sorted.Count)]; max_ms=$sorted[-1] }
}
function Run-Native([string]$Name, [string[]]$Arguments) {
    Write-Output "Measuring $Name"
    $run = Join-Path $destination $Name
    New-Item -ItemType Directory -Path $run | Out-Null
    Write-Json (Join-Path $run 'command.json') @{ executable='build/vehicle_desktop.exe'; arguments=$Arguments; windowStyle='Normal' }
    # A visible native window is necessary for regular frame delivery on Windows.
    $quotedArguments = @($Arguments | ForEach-Object { '"' + $_ + '"' })
    $process = Start-Process -FilePath $binary -ArgumentList $quotedArguments -WorkingDirectory $root -WindowStyle Normal -PassThru -RedirectStandardOutput (Join-Path $run 'stdout.log') -RedirectStandardError (Join-Path $run 'stderr.log')
    $processHandle = $process.Handle # Keep the handle so PS 5.1 retains ExitCode.
    $deadline = [Diagnostics.Stopwatch]::StartNew()
    while (-not $process.WaitForExit(500)) {
        if ($deadline.Elapsed.TotalSeconds -gt 90) {
            Stop-Process -Id $process.Id # Only the process created by this function.
            Write-Json (Join-Path $run 'process.json') @{ timed_out=$true; pid=$process.Id }
            throw "Native benchmark timed out: $Name"
        }
    }
    Write-Json (Join-Path $run 'process.json') @{ exit=$process.ExitCode; elapsed_ms=$deadline.Elapsed.TotalMilliseconds }
    if ($process.ExitCode -ne 0) { throw "Native benchmark failed: $Name" }
}
$oldPath = $env:PATH
$oldScale = $env:QT_SCALE_FACTOR
$oldPlatform = $env:QT_QPA_PLATFORM
$summary = [ordered]@{ validation='unvalidated / no-independent-review'; cpu=@(); gpu=@(); feedback=@(); stress=@() }
try {
    $env:PATH = "$root\tools\qt\Tools\mingw1310_64\bin;$root\tools\qt\6.8.3\mingw_64\bin;$oldPath"
    $env:QT_SCALE_FACTOR = '1'
    $env:QT_QPA_PLATFORM = 'windows'
    Write-Json (Join-Path $destination 'source.json') @{ head=((& git -C $root rev-parse HEAD) | Out-String).Trim();
        status=@(& git -C $root status --short); executable_sha256=(Get-FileHash -LiteralPath $binary -Algorithm SHA256).Hash;
        utc=(Get-Date).ToUniversalTime().ToString('o'); powershell=$PSVersionTable.PSVersion.ToString() }
    foreach ($i in 1..6) {
        $name = if ($i -gt 3) { 'full-viewport-' + ($i - 3) } else { "cpu-$i" }
        $relative = ($OutputDir.TrimEnd('/', '\') + '/' + $name).Replace('\', '/')
        $arguments = @('--tunnel', '--wind', '-20', '--density', '3', '--bench-dir', $relative, '--bench-frames', '600', '--bench-size', '1920x1080')
        if ($i -gt 3) { $arguments += '--bench-full-viewport' }
        Run-Native $name $arguments
        $run = Join-Path $destination $name
        $metadata = Get-Content -LiteralPath (Join-Path $run 'desktop-bench.json') -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($metadata.window_width -ne 1920 -or $metadata.window_height -ne 1080 -or $metadata.frames -ne 600 -or
            $metadata.density -ne 3 -or $metadata.device_pixel_ratio -ne 1 -or -not $metadata.window_exposed -or -not $metadata.opengl_valid) { throw "Frozen measurement conditions failed: $name" }
        $content = @(Import-Csv -LiteralPath (Join-Path $run 'frame-content.csv'))
        if ($content.Count -ne 600) { throw "Frame content alignment failed: $name" }
        foreach ($frame in $content) {
            if ($frame.gl_valid -ne '1' -or $frame.wind_tunnel -ne '1' -or $frame.enhanced_smoke -ne '1' -or
                $frame.fallback -ne '0' -or $frame.input_current -ne '1' -or $frame.density -ne '3' -or
                $frame.ribbons -ne '27' -or $frame.samples -ne '1539' -or $frame.puffs -ne '648') {
                throw "Incomplete enhanced smoke workload at frame $($frame.frame): $name"
            }
        }
        if ((Number $content[-1].source_time_s) -le (Number $content[0].source_time_s) -or
            (Number $content[-1].generations) -le (Number $content[0].generations)) { throw "Frozen smoke workload: $name" }
        $cpu = & (Join-Path $PSScriptRoot 'analyze-frames.ps1') -Csv (Join-Path $run 'frames.csv')
        if ($cpu.frames -ne 600 -or -not $cpu.meetsP95_16_7) { throw "CPU frame gate failed: $name" }
        $gpuRows = @(Import-Csv -LiteralPath (Join-Path $run 'gpu-frames.csv') -Encoding UTF8)
        if ($gpuRows.Count -ne 600) { throw "GPU frame alignment failed: $name" }
        $values = @($gpuRows | Select-Object -Skip 10 | Where-Object { $_.status -eq 'measured' } | ForEach-Object { Number $_.gpu_ms })
        $gpu = @{ run=$name; warmup=10; missing_after_warmup=(590 - $values.Count); stats=(Stats $values); scope=$metadata.gpu.scope }
        if ($i -gt 3) { $summary.stress += @{ run=$name; cpu=$cpu; gpu=$gpu; scene_width=$metadata.scene_width; scene_height=$metadata.scene_height; workload_verified=$true } }
        else { $summary.cpu += $cpu; $summary.gpu += $gpu }
        Write-Json (Join-Path $destination 'summary.json') $summary
    }
    foreach ($i in 1..3) {
        $name = "feedback-$i"
        $relative = ($OutputDir.TrimEnd('/', '\') + '/' + $name).Replace('\', '/')
        Run-Native $name @('--tunnel', '--wind', '-20', '--density', '3', '--latency-dir', $relative, '--latency-samples', '1000')
        $run = Join-Path $destination $name
        $metadata = Get-Content -LiteralPath (Join-Path $run 'latency.json') -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($metadata.samples -ne 1000 -or -not $metadata.window_exposed -or $metadata.window_width -ne 1920 -or
            $metadata.window_height -ne 1080 -or $metadata.density -ne 3 -or $metadata.dpr -ne 1) { throw "Feedback conditions failed: $name" }
        $rows = @(Get-Content -LiteralPath (Join-Path $run 'latency.csv') | Where-Object { -not $_.StartsWith('#') } | ConvertFrom-Csv)
        $stats = Stats @($rows | ForEach-Object { Number $_.latency_ms })
        if ($stats.count -ne 1000 -or $stats.p95_ms -gt 100) { throw "Feedback gate failed: $name" }
        $summary.feedback += @{ run=$name; stats=$stats; scope=$metadata.scope }
        Write-Json (Join-Path $destination 'summary.json') $summary
    }
    Write-Output 'Three CPU/GPU runs per viewport, complete smoke workloads and three feedback runs completed.'
} catch {
    Write-Json (Join-Path $destination 'failure.json') @{ error=$_.Exception.Message; summary=$summary }
    throw
} finally {
    $env:PATH = $oldPath
    $env:QT_SCALE_FACTOR = $oldScale
    $env:QT_QPA_PLATFORM = $oldPlatform
}
