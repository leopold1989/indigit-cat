$ErrorActionPreference = 'Stop'
$taskTempRoot = 'C:\Users\leiwu\AppData\Local\Temp\indigit-r9-r10.e4jFYJ'
$taskReceiptPath = Join-Path $PSScriptRoot 'cleanup.json'
if (Test-Path -LiteralPath $taskReceiptPath) { throw 'Cleanup receipt already exists' }
$taskResolvedRoot = (Resolve-Path -LiteralPath $taskTempRoot).ProviderPath
if ($taskResolvedRoot -cne $taskTempRoot) { throw 'Owned temporary root resolves elsewhere' }
$taskNames = @('r10-implementer.vzjuwk', 'r10-installed-kxdR10', 'r9-final-UUdGOA', 'r9-implementer.Vt0Jc3', 'r9-replay-diagnostic-Cy76uR', 'r9-root-ccIeZJ', 'r9-root-KQIpwS')
$taskInventory = @()
foreach ($taskName in $taskNames) {
    $taskTarget = Join-Path $taskResolvedRoot $taskName
    $taskResolved = (Resolve-Path -LiteralPath $taskTarget).ProviderPath
    if ($taskResolved -cne $taskTarget -or [IO.Path]::GetDirectoryName($taskResolved) -cne $taskResolvedRoot) { throw 'Cleanup target escaped its exact owned parent' }
    $taskPending = New-Object 'System.Collections.Generic.Stack[string]'
    $taskPending.Push($taskResolved)
    $taskFiles = 0
    $taskBytes = [long]0
    while ($taskPending.Count -gt 0) {
        $taskEntry = Get-Item -LiteralPath $taskPending.Pop() -Force
        if (($taskEntry.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) { throw ('Refusing reparse cleanup: ' + $taskEntry.FullName) }
        if ($taskEntry.PSIsContainer) {
            foreach ($taskChild in Get-ChildItem -LiteralPath $taskEntry.FullName -Force) { $taskPending.Push($taskChild.FullName) }
        } else { $taskFiles += 1; $taskBytes += $taskEntry.Length }
    }
    $taskInventory += [PSCustomObject]@{ path=$taskResolved; files=$taskFiles; bytes=$taskBytes; reparsePoints=0 }
}
$taskActive = @(Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -and $_.CommandLine.Contains($taskTempRoot) })
if ($taskActive.Count -ne 0) { throw 'A process still references the owned temporary tree' }
foreach ($taskItem in $taskInventory) {
    if ((Resolve-Path -LiteralPath $taskItem.path).ProviderPath -cne $taskItem.path) { throw 'Cleanup target moved after validation' }
    Remove-Item -LiteralPath $taskItem.path -Recurse -Force
    if (Test-Path -LiteralPath $taskItem.path) { throw 'Owned temporary target remains' }
}
if (@(Get-ChildItem -LiteralPath $taskResolvedRoot -Force).Count -ne 0) { throw 'Unknown entries remain; parent retained' }
Remove-Item -LiteralPath $taskResolvedRoot -Force
$taskReceipt = [ordered]@{ completedAt=[DateTime]::UtcNow.ToString('o'); removed=$taskInventory; parentRemoved=(!(Test-Path -LiteralPath $taskResolvedRoot)); activeOwnedProcesses=0; retained='Committed raw result/review/browser evidence and final native build/install trees'; untouched=@('raw Mean Results', 'old EVD-030 draft', 'shared SDK and V:', 'old denied cleanup targets', 'user Vessel session', 'other worktrees'); recovery='Deleted generated temporary copies are not a backup; relevant results are committed and runs can be regenerated.' }
[IO.File]::WriteAllText($taskReceiptPath, ($taskReceipt | ConvertTo-Json -Depth 8) + [Environment]::NewLine, (New-Object Text.UTF8Encoding($false)))
$taskReceipt | ConvertTo-Json -Depth 8
