$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'WindowsClaims.ps1')

function Assert-Equal($Actual, $Expected, [string]$Name) {
    if ($Actual -cne $Expected) { throw "$Name expected '$Expected', got '$Actual'" }
}

$script:now = [DateTimeOffset]::Parse('2026-11-22T01:00:00Z')
$script:stored = $null
$script:version = 0
$script:launches = 0
$script:posted = 0
$script:deleted = 0
$script:conflict = $false
$script:receiptError = $false
$script:outcome = 'DONE'
$sha = '4cbcadb5240ac27b7a6ada26eb7e497483e4a33b'
$script:freshMain = $sha
$issue = [pscustomobject]@{ number = 10001; state = 'open'; body = "dispatch_id: SCRATCH`nmain_sha: $sha`ncandidate_sha: $sha"; labels = @([pscustomobject]@{name='dispatch:ready'}, [pscustomobject]@{name='run:win-native'}, [pscustomobject]@{name='symphony:pilot'}) }
$script:freshIssue = $issue
$worker = @{host='scratch'; os='Windows'; executor='powershell'; version='test'; session_id='scratch'; model='unknown'; effort='unknown'}

function Get-WindowsUtcNow { $script:now }
function Get-WindowsIssue($Number) { $script:freshIssue }
function Get-WindowsMain { $script:freshMain }
function Read-WindowsClaim($Number, $Dispatch) {
    if ($null -ne $script:stored) {
        @{Record=($script:stored | ConvertFrom-Json); Blob=[string]$script:version}
    }
}
function Save-WindowsClaim($Claim, $Blob) {
    if ($script:conflict -or (($null -eq $Blob) -ne ($null -eq $script:stored)) -or ($null -ne $Blob -and $Blob -ne [string]$script:version)) { return $null }
    $script:stored = $Claim | ConvertTo-Json -Depth 14 -Compress
    $script:version++
    [string]$script:version
}
function Start-ScratchAttempt($Run) {
    Assert-Equal (Read-WindowsClaim 10001 SCRATCH).Record.state RUNNING 'claim before child launch'
    $script:launches++
    if ($script:driftDuringChild) { $script:freshIssue.body += ' changed' }
    @{State=$script:outcome; Detail='test result'; SideEffects='none'}
}
function Publish-WindowsReceipt($Claim, $Target) {
    if ($script:receiptError) { throw 'injected receipt error' }
    $script:posted++
    [long]8
}
function Remove-WindowsReady($Claim) {
    if ((Get-WindowsHash $script:freshIssue.body) -ceq $Claim.issue_body_sha256) { $script:deleted++ }
}

function Invoke-Case { Invoke-WindowsDispatch -Issue $issue -Dispatch SCRATCH -Worker $worker -Execute ${function:Start-ScratchAttempt} }
function Reset-Scratch {
    $script:now=[DateTimeOffset]::Parse('2026-11-22T01:00:00Z')
    $script:stored=$null; $script:version=0; $script:launches=0; $script:posted=0; $script:deleted=0
    $script:conflict=$false; $script:receiptError=$false; $script:outcome='DONE'; $script:driftDuringChild=$false
    $script:freshIssue=$issue | Select-Object *; $script:freshMain=$sha
}

$script:conflict=$true
Invoke-Case | Out-Null
Assert-Equal $script:launches 0 'loser never launches'
$script:conflict=$false
Invoke-Case | Out-Null
Invoke-Case | Out-Null
Assert-Equal $script:launches 1 'winner and second poll'
Assert-Equal $script:posted 1 'one receipt'
Assert-Equal (Read-WindowsClaim 10001 SCRATCH).Record.state DONE 'completed attempt'

Reset-Scratch
$script:receiptError=$true
try { Invoke-Case | Out-Null } catch { if ($_.Exception.Message -notmatch 'injected receipt error') { throw } }
Assert-Equal (Read-WindowsClaim 10001 SCRATCH).Record.state RECEIPT_PENDING 'receipt retry state'
Assert-Equal $script:deleted 0 'dispatch stays marked while receipt is pending'
$script:receiptError=$false
Invoke-Case | Out-Null
Assert-Equal $script:launches 1 'receipt repair does not rerun'
Assert-Equal $script:posted 1 'receipt repaired once'

Reset-Scratch
$script:outcome='TRANSIENT_INFRA'
Invoke-Case | Out-Null
$script:now=$script:now.AddSeconds(59)
Invoke-Case | Out-Null
Assert-Equal $script:launches 1 'first backoff'
$script:now=$script:now.AddSeconds(1)
Invoke-Case | Out-Null
Assert-Equal $script:launches 2 'second attempt'
$script:now=$script:now.AddSeconds(299)
Invoke-Case | Out-Null
Assert-Equal $script:launches 2 'second backoff'
$script:now=$script:now.AddSeconds(1)
Invoke-Case | Out-Null
Invoke-Case | Out-Null
Assert-Equal $script:launches 3 'execution budget'
Assert-Equal (Read-WindowsClaim 10001 SCRATCH).Record.state EXHAUSTED 'retry exhaustion'

foreach($state in 'BLOCKED','FAIL','CANCELLED') {
    Reset-Scratch
    $script:outcome=$state
    Invoke-Case | Out-Null
    Invoke-Case | Out-Null
    Assert-Equal $script:launches 1 "no rerun after $state"
    Assert-Equal (Read-WindowsClaim 10001 SCRATCH).Record.state $state 'terminal classification'
}

Reset-Scratch
$script:freshIssue.body += ' drift before launch'
Assert-Equal (Invoke-Case) STALE 'edited body detected before launch'
Assert-Equal $script:launches 0 'stale input cannot launch'

Reset-Scratch
$script:freshIssue.labels=@($script:freshIssue.labels)+@([pscustomobject]@{name='run:mac'})
Assert-Equal (Invoke-Case) STALE 'multiple routes detected before launch'
Assert-Equal $script:launches 0 'ambiguous route cannot launch'

Reset-Scratch
$script:freshMain='b'*40
Assert-Equal (Invoke-Case) STALE 'main changed before claim'
Assert-Equal $script:launches 0 'stale main cannot launch'

Reset-Scratch
$script:driftDuringChild=$true
Assert-Equal (Invoke-Case) STALE 'edited body detected after child exits'
Assert-Equal $script:deleted 0 'stale generation does not clear updated issue labels'

Reset-Scratch
$existing=New-WindowsClaim $issue SCRATCH $worker $script:now
$id=$existing.claim_id
$null=Save-WindowsClaim $existing $null
Assert-Equal (Invoke-Case) ACTIVE_CLAIM 'unexpired lease rejects a second holder'
$script:now=$script:now.AddMinutes(16)
Assert-Equal (Invoke-Case) LOST 'known no-effect lease records missed heartbeats'
Assert-Equal $script:launches 0 'no takeover before expiry'
$script:now=$script:now.AddMinutes(30)
Assert-Equal (Invoke-Case) DONE 'expired no-effect lease can be taken over'
$taken=Read-WindowsClaim 10001 SCRATCH
Assert-Equal $taken.Record.attempt 2 'takeover counts a new attempt'
if ($taken.Record.claim_id -ceq $id) { throw 'Expected a new holder identity after takeover' }

Reset-Scratch
$existing=New-WindowsClaim $issue SCRATCH $worker $script:now
$existing.state='RUNNING'; $existing.side_effects='unknown'
$null=Save-WindowsClaim $existing $null
$script:now=$script:now.AddMinutes(16)
Assert-Equal (Invoke-Case) LOST 'unknown effects require owner review after three missed heartbeats'
Assert-Equal $script:launches 0 'lost holder never relaunched'
Assert-Equal (Read-WindowsClaim 10001 SCRATCH).Record.needs_owner_review $true 'owner review flag'

Reset-Scratch
$heartbeat=New-WindowsClaim $issue SCRATCH $worker $script:now
$heartbeat.state='RUNNING'
$oldBlob=Save-WindowsClaim $heartbeat $null
$script:now=$script:now.AddMinutes(5)
$null=Renew-WindowsClaimLease $heartbeat $oldBlob $script:now
$saved=(Read-WindowsClaim 10001 SCRATCH).Record
Assert-Equal $saved.lease.last_heartbeat_at '2026-11-22T01:05:00Z' 'heartbeat written after five minutes'
Assert-Equal $saved.lease.expires_at '2026-11-22T01:50:00Z' 'heartbeat renews 45 minute TTL'
Assert-Equal $saved.attempt 1 'heartbeat does not consume an attempt'
Write-Output 'PASS: offline Windows claim lifecycle tests.'
