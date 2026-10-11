<#
.SYNOPSIS
  Captures a reference-machine fingerprint for performance acceptance (PRD 6.1).
  Writes docs/reference-machine.json. Omits serial numbers, user names and paths.
#>
$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path $PSScriptRoot -Parent | Split-Path -Parent
$outPath = Join-Path $repoRoot 'docs\reference-machine.json'

$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
$cs = Get-CimInstance Win32_ComputerSystem
$os = Get-CimInstance Win32_OperatingSystem
$gpus = Get-CimInstance Win32_VideoController | ForEach-Object {
    [ordered]@{
        name          = $_.Name
        driverVersion = $_.DriverVersion
        videoRamMB    = [math]::Round($_.AdapterRAM / 1MB, 0)
        currentModeW  = $_.CurrentHorizontalResolution
        currentModeH  = $_.CurrentVerticalResolution
    }
}
$disk = Get-CimInstance Win32_DiskDrive | Select-Object -First 1
$fingerprint = [ordered]@{
    schemaVersion = 1
    capturedAt    = (Get-Date).ToString('o')
    cpu           = [ordered]@{
        name             = $cpu.Name.Trim()
        cores            = $cpu.NumberOfCores
        logicalProcessors = $cpu.NumberOfLogicalProcessors
        maxClockMHz      = $cpu.MaxClockSpeed
    }
    memoryGB      = [math]::Round($cs.TotalPhysicalMemory / 1GB, 1)
    gpus          = @($gpus)
    storage       = [ordered]@{ model = $disk.Model.Trim(); sizeGB = [math]::Round($disk.Size / 1GB, 0) }
    os            = [ordered]@{ caption = $os.Caption; build = $os.BuildNumber; version = $os.Version }
    powerPlan     = (powercfg /getactivescheme 2>$null | Out-String).Trim()
    note          = 'Fingerprint of the frozen reference machine for PRD 6.1 timing. Changing any field requires a new measurement baseline.'
}
[IO.File]::WriteAllText($outPath, ($fingerprint | ConvertTo-Json -Depth 6), (New-Object System.Text.UTF8Encoding($false)))
"reference machine written: $outPath"
