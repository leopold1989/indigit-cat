[CmdletBinding()]
param([Parameter(Mandatory)][string]$EvidenceDirectory)

$ErrorActionPreference='Stop'
$PSNativeCommandUseErrorActionPreference=$false
. (Join-Path $PSScriptRoot 'WindowsClaims.ps1')
New-Item -ItemType Directory -Force -Path $EvidenceDirectory | Out-Null
$dir=(Get-Item -LiteralPath $EvidenceDirectory).FullName
$runLog=Join-Path $dir 'live-windows-claims.log'
function Write-ScratchEvidence([string]$Message) {
    Add-Content -LiteralPath $runLog -Value $Message -Encoding utf8
    Write-Output $Message
}
$main=Get-WindowsMain
$dispatch='WIN-SCRATCH-'+[guid]::NewGuid().ToString('N').Substring(0,16)
$body=@('Disposable Windows claims integration test. Read-only smoke only.',"dispatch_id: $dispatch","main_sha: $main","candidate_sha: $main") -join [char]10
$issuePath="repos/$script:WindowsClaimsRepo/issues"
$creation=Invoke-WindowsGh POST $issuePath @{title="[scratch] Windows claims acceptance $dispatch";body=$body}
if ($creation.Status -ne 201) { throw "Scratch issue create HTTP $($creation.Status)" }
$scratch=$creation.Data
"Scratch issue HTTP 201 $($scratch.html_url)" | Set-Content -LiteralPath $runLog -Encoding utf8
Write-Host "Scratch GH-$($scratch.number): $dispatch"
try {
    $jobs=@()
    $lib=Join-Path $PSScriptRoot 'WindowsClaims.ps1'
    $race="$dispatch-RACE"
    try {
        foreach ($workerId in 'scratch-racer-a','scratch-racer-b') {
            $jobs+=Start-Job -ArgumentList $lib,$scratch.number,$body,$race,$workerId -ScriptBlock {
                param($Library,$Number,$Body,$Dispatch,$WorkerId)
                $ErrorActionPreference='Stop'
                . $Library
                $w=@{host=$env:COMPUTERNAME;os=[Environment]::OSVersion.VersionString;executor='windows-scratch';version=$PSVersionTable.PSVersion.ToString();session_id=$WorkerId;model='unknown';effort='unknown'}
                $issue=[pscustomobject]@{number=[int]$Number;body=$Body}
                $claim=New-WindowsClaim $issue $Dispatch $w (Get-WindowsUtcNow)
                if (Save-WindowsClaim $claim $null) {'RACE_WON'} else {'RACE_CONFLICT'}
            }
        }
        $results=@($jobs | Receive-Job -Wait)
        if (@($results | Where-Object {$_ -ceq 'RACE_WON'}).Count -ne 1 -or @($results | Where-Object {$_ -ceq 'RACE_CONFLICT'}).Count -ne 1) {throw 'Scratch race did not produce one winner and one conflict.'}
        Write-ScratchEvidence "CAS race PASS: $($results -join ', ')"
    } finally { if ($jobs){ $jobs | Remove-Job -Force } }
    $winner=Read-WindowsClaim $scratch.number $race
    $winner.Record.state='CANCELLED'
    $winner.Record.failure_class='CANCELLED'
    $winner.Record.last_error='Scratch race only. No Codex invocation.'
    $winner.Record.updated_at=Format-WindowsUtc (Get-WindowsUtcNow)
    if (-not (Save-WindowsClaim $winner.Record $winner.Blob)) { throw 'Could not archive the scratch race claim.' }

    $runner=Join-Path (Split-Path $PSScriptRoot -Parent) 'Invoke-WindowsPilot.ps1'
    $guard=[Threading.Mutex]::new($false,'Global\IndigitCat.WindowsPilot')
    $held=$false
    try {
        $held=$guard.WaitOne(0)
        if (-not $held) { throw 'An existing native Windows worker has the local mutex.' }
        $childError=Join-Path $dir 'mutex-competitor.err'
        $args=@('-NoProfile','-File',('"'+$runner+'"'),'-IssueNumber',$scratch.number,'-DispatchId',$dispatch)
        $competitor=Start-Process -FilePath (Get-Command powershell.exe).Source -ArgumentList $args -WindowStyle Hidden -PassThru -RedirectStandardError $childError
        $null=$competitor.Handle
        if (-not $competitor.WaitForExit(10000)) { throw 'Mutex competitor did not exit.' }
        if ($competitor.ExitCode -eq 0 -or -not (Select-String -LiteralPath $childError -SimpleMatch 'Another Windows pilot worker is running.' -Quiet)) { throw 'Local mutex did not block the competitor.' }
        Write-ScratchEvidence "Mutex PASS: competitor exit $($competitor.ExitCode)"
    } finally { if ($held) { $guard.ReleaseMutex() }; $guard.Dispose() }

    $labels=Invoke-WindowsGh POST "$issuePath/$($scratch.number)/labels" @{labels=@('symphony:pilot','dispatch:ready','run:win-native')}
    if ($labels.Status -ne 200) { throw "Scratch route labels HTTP $($labels.Status)" }
    foreach ($round in 1,2) {
        $lines=@(& powershell.exe -NoProfile -File $runner -IssueNumber $scratch.number -DispatchId $dispatch -WorkspaceRoot $dir)
        $exit=$LASTEXITCODE
        foreach ($line in $lines) { Write-ScratchEvidence $line }
        if ($exit -ne 0) { throw "Scratch runner round $round exited $exit" }
    }
    $result=Read-WindowsClaim $scratch.number $dispatch
    if ($null -eq $result -or $result.Record.state -ne 'DONE' -or $result.Record.attempt -ne 1 -or -not $result.Record.receipt_comment_id) {
        $what=if($result){$result.Record.state}else{'NO_CLAIM'}
        throw "Native scratch pilot did not pass: $what"
    }
    $current=Get-WindowsIssue $scratch.number
    if ($current.labels.name -contains 'dispatch:ready') { throw 'Terminal scratch issue still has dispatch:ready.' }
    $pages=Invoke-WindowsGh GET "$issuePath/$($scratch.number)/comments?per_page=100" -Paginate
    $receipts=@($pages | ForEach-Object {$_} | Where-Object {($_.body -split '\r?\n',2)[0] -ceq $result.Record.receipt_marker})
    if ($receipts.Count -ne 1) { throw 'Scratch rounds did not produce exactly one matching receipt.' }
    $sourcePath=(Get-WindowsClaimPath $scratch.number $dispatch)+'?ref=main'
    if ((Invoke-WindowsGh GET $sourcePath).Status -ne 404) { throw 'Scratch record is not isolated to the claims branch.' }
    Write-ScratchEvidence "PASS scratch native launch, terminal receipt and second pass: $($receipts[0].html_url)"
} finally {
    $cleanup=Invoke-WindowsGh PATCH "$issuePath/$($scratch.number)" @{state='closed';state_reason='completed'}
    "Close scratch issue HTTP $($cleanup.Status)" | Add-Content -LiteralPath $runLog -Encoding utf8
}
