<#
.SYNOPSIS
  Frame-time statistics for the VTK benchmark CSVs (PRD 6.1 method).
  Rule (frozen in docs/ACCEPTANCE_CONDITIONS.md): discard the first 10 frames as
  warm-up, then report P50/P95/max over the remaining frames.
#>
param([Parameter(Mandatory = $true)][string[]]$Csv, [int]$WarmupFrames = 10)
$ErrorActionPreference = 'Stop'
foreach ($file in $Csv) {
    $rows = Get-Content $file | Where-Object { $_ -notmatch '^#' -and $_ -notmatch '^frame,' }
    $ms = @($rows | ForEach-Object { [double](($_ -split ',')[4]) })
    $kept = @($ms | Select-Object -Skip $WarmupFrames | Sort-Object)
    $n = $kept.Count
    $pct = { param($p) $kept[[math]::Min($n - 1, [int][math]::Floor($p / 100.0 * $n))] }
    [pscustomobject]@{
        file        = (Split-Path $file -Leaf)
        frames      = $ms.Count
        warmup      = $WarmupFrames
        p50ms       = [math]::Round((& $pct 50), 3)
        p95ms       = [math]::Round((& $pct 95), 3)
        maxMs       = [math]::Round($kept[-1], 3)
        meetsP95_16_7 = ((& $pct 95) -le 16.7)
    }
}
