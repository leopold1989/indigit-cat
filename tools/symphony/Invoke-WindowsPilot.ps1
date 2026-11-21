[CmdletBinding(DefaultParameterSetName='Poll')]
param(
    [string]$WorkspaceRoot = (Join-Path $env:LOCALAPPDATA 'IndigitCat\SymphonyPilot'),
    [string]$CodexPath,
    [Parameter(ParameterSetName='Poll')][switch]$Watch,
    [Parameter(Mandatory,ParameterSetName='Manual')][ValidateRange(1,2147483647)][int]$IssueNumber,
    [Parameter(Mandatory,ParameterSetName='Manual')][ValidatePattern('^[A-Za-z0-9][A-Za-z0-9._-]{0,95}$')][string]$DispatchId
)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
$env:GIT_TERMINAL_PROMPT = '0'
. (Join-Path $PSScriptRoot 'claims\WindowsClaims.ps1')
$git = (Get-Command git.exe -CommandType Application | Select-Object -First 1).Source

function Find-NativeCodex {
    if ($CodexPath) {
        $file = Get-Item -LiteralPath $CodexPath
        if ($file.Extension -ine '.exe') { throw 'CodexPath must select a native .exe.' }
        return $file.FullName
    }
    $direct = Get-Command codex.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($direct) { return $direct.Source }
    $launcher = Get-Command codex.cmd -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($launcher) {
        $install = Join-Path (Split-Path $launcher.Source -Parent) 'node_modules\@openai\codex'
        $arch = [Runtime.InteropServices.RuntimeInformation]::OSArchitecture.ToString()
        $target = if ($arch -eq 'Arm64') {'aarch64'} elseif ($arch -eq 'X64') {'x86_64'}
        if ($target -and (Test-Path -LiteralPath $install)) {
            $suffix = "\$target-pc-windows-msvc\bin\codex.exe"
            $vendor = Get-ChildItem -LiteralPath $install -Recurse -File -Filter codex.exe | Where-Object { $_.FullName.EndsWith($suffix, [StringComparison]::OrdinalIgnoreCase) } | Select-Object -First 1
            if ($vendor) { return $vendor.FullName }
        }
    }
    throw 'Native Codex executable was not found. Supply -CodexPath to the installed executable.'
}

function Invoke-PinnedGit([string[]]$Arguments) {
    $old=$ErrorActionPreference
    try {
        $ErrorActionPreference='Continue'
        $result=@(& $git -c core.longpaths=true -c http.lowSpeedLimit=1024 -c http.lowSpeedTime=45 @Arguments 2>&1)
        $code=$LASTEXITCODE
    } finally { $ErrorActionPreference=$old }
    if ($code -ne 0) {
        $errorResult=[InvalidOperationException]::new("Git $($Arguments[0]) exit $code")
        if (($result -join [char]10) -match 'Operation too slow|connection reset|Connection timed out|Failed to connect|HTTP (429|502|503|504)') {
            $errorResult.Data['failure_class']='TRANSIENT_INFRA'
        }
        throw $errorResult
    }
    $result | Where-Object { $_ -isnot [Management.Automation.ErrorRecord] }
}

function Start-ClaimedWindowsCodex($Run) {
    $c=$Run.Claim
    $dir=Join-Path $WorkspaceRoot "GH-$($c.issue)-$($c.claim_id)"
    $checkout=Join-Path $dir 'repo'
    New-Item -ItemType Directory -Path $dir -Force | Out-Null
    try {
        Invoke-PinnedGit @('clone','--quiet','--no-checkout','--single-branch','--branch','main',"https://github.com/$script:WindowsClaimsRepo.git",$checkout) | Out-Null
        $base=Invoke-PinnedGit @('-C',$checkout,'rev-parse','refs/remotes/origin/main')
        if ($base -cne $c.main_sha) { return @{State='STALE';Detail='Cloned main differs from pinned main.';SideEffects='none'} }
        if ($c.candidate_sha -cne $base) { Invoke-PinnedGit @('-C',$checkout,'fetch','--quiet','origin',$c.candidate_sha) | Out-Null }
        Invoke-PinnedGit @('-C',$checkout,'checkout','--quiet','--detach',$c.candidate_sha) | Out-Null
        $head=Invoke-PinnedGit @('-C',$checkout,'rev-parse','HEAD')
        if ($head -cne $c.candidate_sha) { return @{State='STALE';Detail='Checked out candidate SHA differs.';SideEffects='none'} }
    } catch {
        $failure=if($_.Exception.Data['failure_class'] -ceq 'TRANSIENT_INFRA'){'TRANSIENT_INFRA'}else{'BLOCKED'}
        return @{State=$failure;Detail=$_.Exception.Message;SideEffects='none'}
    }

    # Check the live claim immediately before launching the child, including after a slow clone.
    $now=Get-WindowsUtcNow
    $latest=Read-WindowsClaim $c.issue $c.dispatch_id
    if ($null -eq $latest -or $latest.Record.claim_id -cne $c.claim_id -or $latest.Blob -cne $Run.Blob -or
        $now -ge [DateTimeOffset]::Parse($c.lease.expires_at) -or ($now-[DateTimeOffset]::Parse($c.lease.last_heartbeat_at)).TotalSeconds -ge 900) {
        return @{State='LOST';Detail='Claim no longer live at launch.';SideEffects='none'}
    }
    $inputState=Get-WindowsInputState $c (Get-WindowsIssue $c.issue) -RequirePilot:$Run.Pilot
    if ($inputState -ne 'MATCH') { return @{State=$inputState;Detail='Inputs changed before native Codex launch.';SideEffects='none'} }
    $heartbeat=Renew-WindowsClaimLease $c $Run.Blob $now
    if (-not $heartbeat) { return @{State='LOST';Detail='Pre-launch CAS lost.';SideEffects='none'} }
    $Run.Blob=$heartbeat

    $expected="WINDOWS-PILOT-OK $head"
    $safePath=$checkout.Replace([char]92,[char]47).Replace("'", "''")
    $check="Run git -c 'safe.directory=$safePath' rev-parse HEAD. It must equal $head."
    $sandbox='read-only'
    if ($Run.Pilot) {
        $prompt="$check Print exactly $expected on its own line. This is a read-only pilot."
    } else {
        $sandbox='workspace-write'
        $prompt="$check Perform only the work explicitly authorized in the pinned Issue below. Do not handle claims, receipts, labels, credentials, or other Issue assignments. Preserve repository instructions and write a factual final report. End the report with exactly one line windows_claim_outcome=<DONE, BLOCKED, FAIL, STALE, or CANCELLED>.`n`n$($Run.Issue.body)"
    }
    $promptFile=Join-Path $dir 'codex-input.txt'
    $report=Join-Path $dir 'codex-report.txt'
    $stderr=Join-Path $dir 'codex-stderr.log'
    [IO.File]::WriteAllText($promptFile,$prompt,[Text.UTF8Encoding]::new($false))
    $ghHome=Join-Path $dir 'child-gh-config'
    New-Item -ItemType Directory -Path $ghHome | Out-Null
    $saved=@{}
    try {
        foreach ($name in 'GH_TOKEN','GITHUB_TOKEN','GH_ENTERPRISE_TOKEN','GITHUB_ENTERPRISE_TOKEN','INDIGIT_CLAIM_TOKEN','INDIGIT_TRACKER_TOKEN','GH_CONFIG_DIR') {
            $saved[$name]=[Environment]::GetEnvironmentVariable($name,'Process')
            $value=if($name -eq 'GH_CONFIG_DIR'){$ghHome}else{$null}
            [Environment]::SetEnvironmentVariable($name,$value,'Process')
        }
        $cli=@('--ask-for-approval','never','exec','--ignore-user-config','--sandbox',$sandbox,'-c','windows.sandbox="elevated"','-o',('"'+$report+'"'),'-')
        $child=Start-Process -FilePath $script:NativeCodex -WorkingDirectory $checkout -ArgumentList $cli -WindowStyle Hidden -PassThru `
            -RedirectStandardInput $promptFile -RedirectStandardOutput (Join-Path $dir 'codex-stdout.log') -RedirectStandardError $stderr
    } catch { return @{State='BLOCKED';Detail="Native Codex launch denied: $($_.Exception.Message); exit_code=NONE";SideEffects='none'} }
    finally { foreach ($name in $saved.Keys) { [Environment]::SetEnvironmentVariable($name,$saved[$name],'Process') } }
    Write-Host "GH-$($c.issue) native Codex PID $($child.Id) (sandbox=$sandbox)"

    $missed=0
    $state='DONE'
    try {
        # PowerShell 5.1 otherwise loses ExitCode after a redirected child exits.
        try { $null=$child.Handle } catch { Write-Warning 'Native process handle could not be retained.' }
        while (-not $child.WaitForExit(300000)) {
            try {
                $latest=Read-WindowsClaim $c.issue $c.dispatch_id
                if ($null -eq $latest -or $latest.Record.claim_id -cne $c.claim_id -or $latest.Blob -cne $Run.Blob) { $state='LOST'; break }
                $inputState=Get-WindowsInputState $c (Get-WindowsIssue $c.issue) -RequirePilot:$Run.Pilot
                if ($inputState -ne 'MATCH') { $state=$inputState; break }
                $now=Get-WindowsUtcNow
                if ($now -ge [DateTimeOffset]::Parse($c.lease.expires_at)) { $state='LOST'; break }
                $next=Renew-WindowsClaimLease $c $Run.Blob $now
                if (-not $next) { $state='LOST'; break }
                $Run.Blob=$next; $missed=0
            } catch {
                $missed++
                if ($missed -ge 3) { $c.lease.missed_heartbeats=$missed; $state='LOST'; break }
            }
        }
    } finally {
        if (-not $child.HasExited) {
            # Stop only this attempt's process tree before any terminal receipt.
            & (Join-Path $env:SystemRoot 'System32\taskkill.exe') /PID $child.Id /T /F | Out-Null
            if (-not $child.WaitForExit(10000)) { throw 'Native Codex stop could not be verified.' }
        }
    }
    $exit=$child.ExitCode
    $detail="native codex exec --sandbox $sandbox; exit=$exit; logs=$dir"
    $effects=if($Run.Pilot){'none'}else{'local isolated workspace; review output before any retry'}
    if ($state -ne 'DONE') { return @{State=$state;Detail=$detail;SideEffects=$effects} }
    $answer=if(Test-Path -LiteralPath $report){Get-Content -LiteralPath $report -Raw -Encoding UTF8}else{''}
    $blocked=Select-String -LiteralPath $stderr -Pattern 'blocked by policy|execution policy|CreateProcess.*(?:Rejected|Access is denied)' -Quiet
    if ($blocked -or $answer -match '(?m)^windows_toolchain_preflight=BLOCKED\s*$') { $state='BLOCKED' }
    elseif ($exit -ne 0 -and $Run.Pilot -and (Select-String -LiteralPath $stderr -Pattern 'transport error|request timed out|connection reset|HTTP (429|502|503|504)' -Quiet)) { $state='TRANSIENT_INFRA' }
    elseif ($null -eq $exit) { $state='LOST'; $detail+='; native exit code unavailable' }
    elseif ($exit -ne 0 -or -not $answer -or ($Run.Pilot -and $answer.Trim() -cne $expected)) { $state='FAIL' }
    elseif (-not $Run.Pilot) {
        $outcomes=[regex]::Matches($answer,'(?m)^windows_claim_outcome=(DONE|BLOCKED|FAIL|STALE|CANCELLED)[ \t]*\r?$')
        if ($outcomes.Count -ne 1) { $state='FAIL'; $detail+='; missing or ambiguous formal outcome' }
        else { $state=$outcomes[0].Groups[1].Value }
    }
    @{State=$state;Detail=$detail;SideEffects=$effects}
}

function Invoke-PilotPoll($Worker) {
    $path="repos/$script:WindowsClaimsRepo/issues?state=open&labels=symphony%3Apilot%2Cdispatch%3Aready%2Crun%3Awin-native&per_page=100"
    $pages=Invoke-WindowsGh GET $path -Paginate
    foreach ($issue in ($pages | ForEach-Object { $_ })) {
        if (-not (Test-WindowsRoute $issue -RequirePilot)) { continue }
        try { $dispatch=Get-WindowsDispatchField $issue.body dispatch_id }
        catch { Write-Warning "GH-$($issue.number): $($_.Exception.Message)"; continue }
        $result=Invoke-WindowsDispatch $issue $dispatch $Worker ${function:Start-ClaimedWindowsCodex} -Pilot
        Write-Host "GH-$($issue.number): $result"
        if ($result -notin 'NOT_READY','ACTIVE_CLAIM','CLAIM_CONFLICT','RETRY_WAIT') { return }
    }
    Write-Host 'No runnable native Windows pilot issue.'
}

$mutex=[Threading.Mutex]::new($false,'Global\IndigitCat.WindowsPilot')
$locked=$false
try {
    try { $locked=$mutex.WaitOne(0) } catch [Threading.AbandonedMutexException] { $locked=$true }
    if (-not $locked) { throw 'Another Windows pilot worker is running.' }
    $script:NativeCodex=Find-NativeCodex
    $version=& $script:NativeCodex --version
    if ($LASTEXITCODE -ne 0) { throw 'Could not read the native Codex version.' }
    $worker=@{host=$env:COMPUTERNAME;os=[Environment]::OSVersion.VersionString;executor='windows-native-codex';version=[string]$version;session_id=[guid]::NewGuid().ToString('N');model='unknown';effort='unknown'}
    if ($PSCmdlet.ParameterSetName -eq 'Manual') {
        do {
            $issue=Get-WindowsIssue $IssueNumber
            $isPilot=Test-WindowsRoute $issue -RequirePilot
            $result=Invoke-WindowsDispatch $issue $DispatchId $worker ${function:Start-ClaimedWindowsCodex} -Pilot:$isPilot
            Write-Host "GH-$IssueNumber : $result"
            if ($result -eq 'RETRY_WAIT') {
                $snapshot=Read-WindowsClaim $IssueNumber $DispatchId
                if ($null -eq $snapshot -or $snapshot.Record.state -ne 'RETRY_WAIT') { break }
                $left=([DateTimeOffset]::Parse($snapshot.Record.next_retry_at)-(Get-WindowsUtcNow)).TotalSeconds
                if ($left -gt 300) { throw 'Retry deadline exceeds the dispatch budget.' }
                if ($left -gt 0) { Start-Sleep -Seconds ([int][math]::Ceiling($left)) }
            }
        } while ($result -eq 'RETRY_WAIT')
        return
    }
    do {
        try { Invoke-PilotPoll $worker }
        catch { if (-not $Watch) { throw }; Write-Warning $_.Exception.Message }
        if ($Watch) { Start-Sleep -Seconds 60 }
    } while ($Watch)
} finally {
    if ($locked) { $mutex.ReleaseMutex() }
    $mutex.Dispose()
}
