# Windows PowerShell 5.1 client for indigit.symphony.claim/v1.
$script:WindowsClaimsRepo = 'leopold1989/indigit-cat'
$script:WindowsClaimsRef = 'symphony-claims'
$script:WindowsTerminal = @('DONE','BLOCKED','FAIL','STALE','LOST','EXHAUSTED','CANCELLED')
$script:WindowsFailure = @{DONE=$null; BLOCKED='DETERMINISTIC_EXECUTOR_BLOCK'; FAIL='VALIDATION_FAIL'; STALE='STALE'; LOST='LOST'; EXHAUSTED='TRANSIENT_INFRA'; CANCELLED='CANCELLED'}

function Get-WindowsUtcNow { [DateTimeOffset]::UtcNow }
function Format-WindowsUtc([DateTimeOffset]$Time) { $Time.UtcDateTime.ToString('yyyy-MM-ddTHH:mm:ssZ') }
function Get-WindowsHash([string]$Body) {
    $hash = [Security.Cryptography.SHA256]::Create()
    try { ([BitConverter]::ToString($hash.ComputeHash([Text.Encoding]::UTF8.GetBytes($Body)))).Replace('-', '').ToLowerInvariant() }
    finally { $hash.Dispose() }
}

function Invoke-WindowsGh([string]$Method, [string]$Path, $Payload, [switch]$Paginate) {
    $exe = (Get-Command gh.exe -CommandType Application | Select-Object -First 1).Source
    $args = @('api', '--method', $Method, $Path)
    if ($Paginate) { $args += @('--paginate','--slurp') } else { $args += '--include' }
    $saved = [Console]::OutputEncoding
    $savedPipe = $OutputEncoding
    $old = $ErrorActionPreference
    try {
        [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
        $OutputEncoding = [Console]::OutputEncoding
        $ErrorActionPreference = 'Continue'
        if ($null -ne $Payload) {
            $lines = @((ConvertTo-Json -InputObject $Payload -Depth 16 -Compress) | & $exe @args --input - 2>$null)
        } else { $lines = @(& $exe @args 2>$null) }
        $exit = $LASTEXITCODE
    } finally { [Console]::OutputEncoding = $saved; $OutputEncoding = $savedPipe; $ErrorActionPreference = $old }
    $raw = $lines -join [char]10
    if ($Paginate) {
        if ($exit -ne 0) { throw "GitHub $Method pagination failed (exit $exit)" }
        return ,($raw | ConvertFrom-Json)
    }
    $parts = $raw -split '\r?\n\r?\n', 2
    $status = 0
    if ($parts[0] -match '^HTTP/\S+ ([0-9]{3})') { $status = [int]$Matches[1] }
    if ($status -eq 0) { throw "GitHub $Method produced no HTTP response (exit $exit)" }
    $data = if ($parts.Count -gt 1 -and $parts[1].Trim()) { $parts[1] | ConvertFrom-Json }
    [pscustomobject]@{Status=$status; ExitCode=$exit; Data=$data}
}

function Get-WindowsIssue([int]$Number) {
    $r = Invoke-WindowsGh GET "repos/$script:WindowsClaimsRepo/issues/$Number"
    if ($r.Status -ne 200) { throw "GET issue HTTP $($r.Status)" }
    $r.Data
}
function Get-WindowsMain {
    $r = Invoke-WindowsGh GET "repos/$script:WindowsClaimsRepo/commits/main"
    if ($r.Status -ne 200) { throw "GET main HTTP $($r.Status)" }
    $r.Data.sha
}
function Get-WindowsClaimPath([int]$Number, [string]$Dispatch) {
    if ($Number -le 0 -or $Dispatch -cnotmatch '^[A-Za-z0-9][A-Za-z0-9._-]{0,95}$') { throw 'Invalid claim identity.' }
    "repos/$script:WindowsClaimsRepo/contents/claims/GH-$Number-$Dispatch.json"
}
function Read-WindowsClaim([int]$Number, [string]$Dispatch) {
    $path = Get-WindowsClaimPath $Number $Dispatch
    $r = Invoke-WindowsGh GET ($path+'?ref='+$script:WindowsClaimsRef)
    if ($r.Status -eq 404) { return }
    if ($r.Status -ne 200) { throw "GET claim HTTP $($r.Status)" }
    $c = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($r.Data.content)) | ConvertFrom-Json
    if ($c.schema -cne 'indigit.symphony.claim/v1' -or $c.issue -ne $Number -or $c.dispatch_id -cne $Dispatch) { throw 'Claim schema or identity mismatch.' }
    @{Record=$c; Blob=$r.Data.sha}
}
function Save-WindowsClaim($Claim, $Blob) {
    $path = Get-WindowsClaimPath $Claim.issue $Claim.dispatch_id
    $json = ConvertTo-Json -InputObject $Claim -Depth 14
    $p = @{branch=$script:WindowsClaimsRef;message="claim: GH-$($Claim.issue) $($Claim.state)";content=[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($json+[char]10))}
    $expected = 201
    if ($null -ne $Blob) { $p.sha=$Blob; $expected=200 }
    $r = Invoke-WindowsGh PUT $path $p
    if ($r.Status -in 409,422) { Write-Host "CLAIM_CONFLICT HTTP $($r.Status)"; return $null }
    if ($r.Status -ne $expected -or $r.ExitCode -ne 0 -or $r.Data.content.sha -cnotmatch '^[0-9a-f]{40}$') { throw "PUT claim HTTP $($r.Status), exit $($r.ExitCode)" }
    Write-Host "GH-$($Claim.issue) $($Claim.state) HTTP $($r.Status) blob=$($r.Data.content.sha)"
    $r.Data.content.sha
}

function Get-WindowsDispatchField([string]$Body, [string]$Name) {
    $m = [regex]::Matches($Body, ('(?m)^[ \t]*{0}:[ \t]*([A-Za-z0-9._-]+)[ \t]*\r?$' -f [regex]::Escape($Name)))
    if ($m.Count -ne 1) { throw "Expected a single $Name line." }
    $m[0].Groups[1].Value
}
function Test-WindowsRoute($Issue, [switch]$RequirePilot) {
    $labels = @($Issue.labels.name)
    $route = @($labels | Where-Object { $_ -like 'run:*' })
    $Issue.state -eq 'open' -and -not $Issue.pull_request -and $labels -contains 'dispatch:ready' -and
        (-not $RequirePilot -or $labels -contains 'symphony:pilot') -and $route.Count -eq 1 -and $route[0] -ceq 'run:win-native'
}
function New-WindowsLease([DateTimeOffset]$Now) {
    $ts = Format-WindowsUtc $Now
    @{started_at=$ts; expires_at=(Format-WindowsUtc ($Now.AddMinutes(45))); ttl_seconds=2700; heartbeat_interval_seconds=300; last_heartbeat_at=$ts; missed_heartbeats=0}
}
function Renew-WindowsClaimLease($Claim, $Blob, [DateTimeOffset]$Now) {
    if ($Now -ge [DateTimeOffset]::Parse($Claim.lease.expires_at) -or $Claim.state -cne 'RUNNING') { return }
    $Claim.lease.last_heartbeat_at=Format-WindowsUtc $Now
    $Claim.lease.expires_at=Format-WindowsUtc ($Now.AddMinutes(45))
    $Claim.lease.missed_heartbeats=0
    $Claim.updated_at=$Claim.lease.last_heartbeat_at
    Save-WindowsClaim $Claim $Blob
}
function New-WindowsClaim($Issue, $Dispatch, $Worker, $Now) {
    $base = Get-WindowsDispatchField $Issue.body 'main_sha'
    $candidate = Get-WindowsDispatchField $Issue.body 'candidate_sha'
    if ($base -cnotmatch '^[0-9a-f]{40}$' -or $candidate -cnotmatch '^[0-9a-f]{40}$') { throw 'Invalid pinned commit SHA.' }
    [pscustomobject]@{schema='indigit.symphony.claim/v1';dispatch_id=$Dispatch;issue=[int]$Issue.number;
        issue_body_sha256=(Get-WindowsHash $Issue.body);route='run:win-native';main_sha=$base;candidate_sha=$candidate;
        claim_id=[guid]::NewGuid().ToString('N');worker=$Worker;state='CLAIMED';attempt=1;max_attempts=3;failure_class=$null;
        auto_retry=$false;lease=(New-WindowsLease $Now);next_retry_at=$null;
        receipt_marker="[symphony-claim-win GH-$($Issue.number) $Dispatch attempt=1/3]";receipt_comment_id=$null;
        side_effects='none';last_error=$null;updated_at=(Format-WindowsUtc $Now)}
}
function Get-WindowsInputState($Claim, $Issue, [switch]$RequirePilot) {
    if ($Issue.state -ne 'open' -or $Issue.labels.name -contains 'dispatch:cancelled') { return 'CANCELLED' }
    if (-not (Test-WindowsRoute $Issue -RequirePilot:$RequirePilot) -or (Get-WindowsHash $Issue.body) -cne $Claim.issue_body_sha256 -or (Get-WindowsMain) -cne $Claim.main_sha) { return 'STALE' }
    'MATCH'
}

function Publish-WindowsReceipt($Claim, [string]$Target, [string]$Blob) {
    $ep="repos/$script:WindowsClaimsRepo/issues/$($Claim.issue)"
    $marker=$Claim.receipt_marker
    $body=@($marker,'',"- state: $Target","- claim_id: $($Claim.claim_id)","- claim blob SHA (before final CAS): $Blob","- issue_body_sha256: $($Claim.issue_body_sha256)",
        "- main / candidate: $($Claim.main_sha) / $($Claim.candidate_sha)","- host / OS: $($Claim.worker.host) / $($Claim.worker.os)",
        "- executor / session: $($Claim.worker.executor) $($Claim.worker.version) / $($Claim.worker.session_id)",
        "- model / effort: $($Claim.worker.model) / $($Claim.worker.effort)","- actual attempt: $($Claim.attempt)/$($Claim.max_attempts)",
        "- failure_class: $($Claim.failure_class)","- auto_retry: $($Claim.auto_retry)","- side_effects: $($Claim.side_effects)",
        "- detail: $($Claim.last_error)",'- windows_build=NOT_RUN','- windows_ctest=NOT_RUN') -join [char]10
    # On a lost HTTP response, read back the marker before trying another POST.
    $last = $null
    for ($attempt=1; $attempt -le 3; $attempt++) {
        try {
            $pages = Invoke-WindowsGh GET "$ep/comments?per_page=100" -Paginate
            $found = @($pages | ForEach-Object { $_ } | Where-Object { ($_.body -split '\r?\n', 2)[0] -ceq $marker })
            if ($found.Count -gt 1) { throw 'Duplicate receipt markers require owner review.' }
            if ($found.Count -eq 1) {
                if ($found[0].body -ceq $body) { return [long]$found[0].id }
                $result = Invoke-WindowsGh PATCH "repos/$script:WindowsClaimsRepo/issues/comments/$($found[0].id)" @{body=$body}
                if ($result.Status -eq 200) { return [long]$result.Data.id }
            } else {
                $result = Invoke-WindowsGh POST "$ep/comments" @{body=$body}
                if ($result.Status -eq 201) { return [long]$result.Data.id }
            }
            $last="receipt HTTP $($result.Status)"
        } catch { $last=$_.Exception.Message }
    }
    throw "RECEIPT_WRITE_FAIL: $last"
}

function Remove-WindowsReady($Claim) {
    $i = Get-WindowsIssue $Claim.issue
    if ((Test-WindowsRoute $i) -and (Get-WindowsHash $i.body) -ceq $Claim.issue_body_sha256) {
        $r=Invoke-WindowsGh DELETE "repos/$script:WindowsClaimsRepo/issues/$($Claim.issue)/labels/dispatch%3Aready"
        if ($r.Status -notin 200,204,404) { throw "DELETE dispatch:ready HTTP $($r.Status)" }
    }
}
function Get-WindowsTerminal($Claim) {
    foreach ($state in $script:WindowsTerminal) {
        if ($script:WindowsFailure[$state] -ceq $Claim.failure_class) { return $state }
    }
    throw 'Unknown terminal classification.'
}
function Complete-WindowsReceipt($Claim, $Blob) {
    $target=Get-WindowsTerminal $Claim
    $Claim.receipt_comment_id=Publish-WindowsReceipt $Claim $target $Blob
    $Claim.state=$target
    $Claim.updated_at=Format-WindowsUtc (Get-WindowsUtcNow)
    if (Save-WindowsClaim $Claim $Blob) { Remove-WindowsReady $Claim; return $target }
    'CLAIM_CONFLICT'
}
function Finish-WindowsAttempt($Claim, $Blob, [string]$Outcome, [string]$Detail) {
    $now=Get-WindowsUtcNow
    $Claim.updated_at=Format-WindowsUtc $now
    $Claim.last_error=$Detail
    $Claim.auto_retry=$false
    $Claim.next_retry_at=$null
    if ($Outcome -ceq 'TRANSIENT_INFRA' -and $Claim.attempt -lt $Claim.max_attempts -and $Claim.side_effects -ceq 'none') {
        $Claim.state='RETRY_WAIT'; $Claim.failure_class='TRANSIENT_INFRA'; $Claim.auto_retry=$true
        $delay = if ($Claim.attempt -eq 1) {60} else {300}
        $Claim.next_retry_at=Format-WindowsUtc ($now.AddSeconds($delay))
        if (Save-WindowsClaim $Claim $Blob) { return 'RETRY_WAIT' }
        return 'CLAIM_CONFLICT'
    }
    if ($Outcome -ceq 'TRANSIENT_INFRA') {
        $Outcome=if($Claim.side_effects -ceq 'none'){'EXHAUSTED'}else{'LOST'}
    }
    if ($Outcome -ceq 'LOST') { $Claim | Add-Member -NotePropertyName needs_owner_review -NotePropertyValue $true -Force }
    if (-not $script:WindowsFailure.ContainsKey($Outcome)) { throw 'Unknown attempt outcome.' }
    $Claim.state='RECEIPT_PENDING'; $Claim.failure_class=$script:WindowsFailure[$Outcome]
    $pending=Save-WindowsClaim $Claim $Blob
    if ($pending) { return (Complete-WindowsReceipt $Claim $pending) }
    'CLAIM_CONFLICT'
}

function Invoke-WindowsDispatch {
    param($Issue, [string]$Dispatch, $Worker, [scriptblock]$Execute, [switch]$Pilot)
    $now=Get-WindowsUtcNow
    if (-not (Test-WindowsRoute $Issue -RequirePilot:$Pilot)) { return 'NOT_READY' }
    if ((Get-WindowsDispatchField $Issue.body dispatch_id) -cne $Dispatch) { throw 'STALE dispatch_id.' }
    $snapshot=Read-WindowsClaim $Issue.number $Dispatch
    if ($null -eq $snapshot) {
        $c=New-WindowsClaim $Issue $Dispatch $Worker $now
        if ((Get-WindowsMain) -cne $c.main_sha) { return 'STALE' }
        $blob=Save-WindowsClaim $c $null
        if (-not $blob) { $null=Read-WindowsClaim $Issue.number $Dispatch; return 'CLAIM_CONFLICT' }
    } else {
        $c=$snapshot.Record; $blob=$snapshot.Blob
        if ($c.state -eq 'RECEIPT_PENDING') {
            if ($c.worker.session_id -cne $Worker.session_id) {
                if ($now -lt [DateTimeOffset]::Parse($c.lease.expires_at)) { return 'RECEIPT_PENDING' }
                $c.last_error="Execution session $($c.worker.session_id). Receipt repair session $($Worker.session_id). $($c.last_error)"
                $c.worker=$Worker; $c.lease=New-WindowsLease $now; $c.updated_at=Format-WindowsUtc $now
                $blob=Save-WindowsClaim $c $blob
                if (-not $blob) { return 'CLAIM_CONFLICT' }
            }
            return (Complete-WindowsReceipt $c $blob)
        }
        $recoverableLost=$c.state -eq 'LOST' -and $c.side_effects -ceq 'none' -and -not $c.needs_owner_review
        if ($c.state -in $script:WindowsTerminal -and -not $recoverableLost) { Remove-WindowsReady $c; return $c.state }
        if ($c.state -eq 'RETRY_WAIT') {
            if ($now -lt [DateTimeOffset]::Parse($c.next_retry_at)) { return 'RETRY_WAIT' }
        } elseif ($c.state -in 'CLAIMED','RUNNING' -or $recoverableLost) {
            $expired=$now -ge [DateTimeOffset]::Parse($c.lease.expires_at)
            $missed=[math]::Floor(($now-[DateTimeOffset]::Parse($c.lease.last_heartbeat_at)).TotalSeconds/300)
            if ($missed -ge 3 -and $c.side_effects -cne 'none') {
                $c.lease.missed_heartbeats=[int]$missed
                return (Finish-WindowsAttempt $c $blob LOST 'Missed three heartbeats and side effects are unknown.')
            }
            if (-not $expired -and $missed -ge 3) {
                if ($recoverableLost) { return 'LOST' }
                # Keep the generation eligible for CAS takeover only after lease expiry.
                $c.state='LOST'; $c.failure_class='LOST'; $c.lease.missed_heartbeats=[int]$missed
                $c.updated_at=Format-WindowsUtc $now; $c.last_error='Missed three heartbeats; waiting for the known no-effect lease to expire.'
                if (Save-WindowsClaim $c $blob) { return 'LOST' }
                return 'CLAIM_CONFLICT'
            }
            if (-not $expired) { return 'ACTIVE_CLAIM' }
        } else { throw "Unsupported prior state $($c.state)" }
        $inputState=Get-WindowsInputState $c (Get-WindowsIssue $c.issue) -RequirePilot:$Pilot
        if ($inputState -ne 'MATCH') { return (Finish-WindowsAttempt $c $blob $inputState 'Inputs changed before a retry or takeover.') }
        if ($c.attempt -ge $c.max_attempts) { return (Finish-WindowsAttempt $c $blob EXHAUSTED 'Execution budget exhausted.') }
        $c.claim_id=[guid]::NewGuid().ToString('N'); $c.worker=$Worker; $c.attempt++
        $c.lease=New-WindowsLease $now; $c.auto_retry=$false; $c.next_retry_at=$null
    }
    $inputState=Get-WindowsInputState $c (Get-WindowsIssue $c.issue) -RequirePilot:$Pilot
    if ($inputState -ne 'MATCH') { return (Finish-WindowsAttempt $c $blob $inputState 'Inputs changed before launch.') }
    $c.state='RUNNING'; $c.failure_class=$null; $c.updated_at=Format-WindowsUtc (Get-WindowsUtcNow)
    if (-not $Pilot) { $c.side_effects='unknown' }
    $blob=Save-WindowsClaim $c $blob
    if (-not $blob) { return 'CLAIM_CONFLICT' }
    # Work is invoked directly in the winning execution path, not via a second poll.
    $run=@{Claim=$c;Blob=$blob;Issue=$Issue;Pilot=[bool]$Pilot}
    try { $result = & $Execute $run }
    catch { $result=@{State='LOST';Detail=('Execution stopped before an exit could be verified: '+$_.Exception.Message)} }
    if ($result.ContainsKey('SideEffects')) { $c.side_effects=$result.SideEffects }
    if ($result.State -notin 'STALE','CANCELLED','LOST') {
        $inputState=Get-WindowsInputState $c (Get-WindowsIssue $c.issue) -RequirePilot:$Pilot
        if ($inputState -ne 'MATCH') { $result.State=$inputState }
    }
    Finish-WindowsAttempt $c $run.Blob $result.State $result.Detail
}
