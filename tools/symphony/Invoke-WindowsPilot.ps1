[CmdletBinding()]
param(
    [string]$WorkspaceRoot = (Join-Path $env:LOCALAPPDATA 'IndigitCat\SymphonyPilot'),
    [switch]$Watch
)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
$env:GIT_TERMINAL_PROMPT = '0'
$repo = 'leopold1989/indigit-cat'
$gh = (Get-Command gh -CommandType Application).Source
$git = (Get-Command git -CommandType Application).Source
$codex = Get-Command codex -CommandType Application,ExternalScript

function Invoke-GitHub {
    param([string[]]$Arguments)

    $output = & $gh api @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "GitHub request failed with exit code $LASTEXITCODE."
    }
    $output
}

function Test-WindowsRoute {
    param($Issue)

    $labels = @($Issue.labels | ForEach-Object { $_.name })
    $routes = @($labels | Where-Object { $_ -like 'run:*' })
    $Issue.state -eq 'open' -and -not $Issue.pull_request -and
        $labels -contains 'symphony:pilot' -and $labels -contains 'dispatch:ready' -and
        $routes.Count -eq 1 -and $routes[0] -eq 'run:win-native'
}

function Invoke-Pilot {
    $numbers = @(Invoke-GitHub -Arguments @(
        "--method", "GET", "repos/$repo/issues", "-f", "state=open",
        "-f", "labels=symphony:pilot,dispatch:ready,run:win-native",
        "--paginate", "--jq", ".[].number"
    ))
    foreach ($number in $numbers) {
        if ($number -notmatch '^[1-9][0-9]*$') { continue }
        $endpoint = "repos/$repo/issues/$number"
        $issue = (Invoke-GitHub -Arguments @($endpoint)) | ConvertFrom-Json
        if (-not (Test-WindowsRoute $issue)) { continue }

        $marker = "[symphony-pilot windows-native GH-$number]"
        $existingLines = @(Invoke-GitHub -Arguments @(
            "$endpoint/comments", "--paginate", "--jq", ".[].body"
        ))
        if ($existingLines -notcontains $marker) {
            Publish-PilotReceipt -Issue $issue -Endpoint $endpoint -Marker $marker
        }

        $current = (Invoke-GitHub -Arguments @($endpoint)) | ConvertFrom-Json
        if (Test-WindowsRoute $current) {
            Invoke-GitHub -Arguments @("--method", "DELETE", "$endpoint/labels/dispatch%3Aready") | Out-Null
        }
        Write-Host "GH-$number receipt recorded."
        return
    }
    Write-Host 'No eligible native Windows pilot issue.'
}

function Publish-PilotReceipt {
    param($Issue, [string]$Endpoint, [string]$Marker)

    $result = 'BLOCKED'
    $expected = '(missing or ambiguous)'
    $head = '(unavailable)'
    $detail = 'The issue must contain exactly one Input SHA line with a full 40-character commit ID.'
    $shaLines = [regex]::Matches([string]$Issue.body, '(?im)^[ \t]*Input SHA:[ \t]*([0-9a-f]{40})[ \t]*\r?$')
    if ($shaLines.Count -eq 1) {
        $expected = $shaLines[0].Groups[1].Value.ToLowerInvariant()
        $runId = [guid]::NewGuid().ToString('N')
        $runRoot = Join-Path $WorkspaceRoot "GH-$($Issue.number)-$runId"
        New-Item -ItemType Directory -Path $runRoot -Force | Out-Null
        $checkout = Join-Path $runRoot 'repo'
        & $git clone --quiet "https://github.com/$repo.git" $checkout
        if ($LASTEXITCODE -ne 0) { throw "Git clone failed. Workspace: $runRoot" }

        $head = & $git -C $checkout rev-parse HEAD
        if ($LASTEXITCODE -ne 0) { throw "Could not resolve HEAD. Workspace: $runRoot" }

        $detail = 'Cloned HEAD differs from Input SHA.'
        if ($head -eq $expected) {
            $prompt = "Read the repository Git HEAD using git rev-parse HEAD. It must equal $expected. If equal, print exactly WINDOWS-PILOT-OK $expected on its own line. This is a read-only pilot."
            $saved = @{}
            try {
                foreach ($name in 'GH_TOKEN', 'GITHUB_TOKEN', 'GH_ENTERPRISE_TOKEN', 'GITHUB_ENTERPRISE_TOKEN') {
                    $saved[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
                    [Environment]::SetEnvironmentVariable($name, $null, 'Process')
                }
                $output = & $codex exec --cd $checkout --sandbox read-only $prompt
                $codexExit = $LASTEXITCODE
            } finally {
                foreach ($name in $saved.Keys) {
                    [Environment]::SetEnvironmentVariable($name, $saved[$name], 'Process')
                }
            }
            $output | Set-Content -LiteralPath (Join-Path $runRoot 'codex.stdout.log') -Encoding utf8
            $detail = "Codex returned exit code $codexExit or did not emit the expected verification line."
            if ($codexExit -eq 0 -and $output -contains "WINDOWS-PILOT-OK $expected") {
                $result = 'PASS'
                $detail = 'Native Codex verified the pinned HEAD in read-only mode.'
            }
        }
    }

    $current = (Invoke-GitHub -Arguments @($Endpoint)) | ConvertFrom-Json
    if ((-not (Test-WindowsRoute $current)) -or ($current.body -cne $Issue.body)) {
        throw 'Issue routing or input changed while the check was running.'
    }

    $body = @(
        $Marker, '', "- Result: $result", "- Host: $env:COMPUTERNAME",
        "- OS: $([Environment]::OSVersion.VersionString)",
        "- Input SHA: $expected", "- Observed HEAD: $head",
        "- Commands: git rev-parse HEAD; codex exec --sandbox read-only",
        '- Model: unverified in this pilot', "- Notes: $detail"
    ) -join [Environment]::NewLine
    Invoke-GitHub -Arguments @("--method", "POST", "$Endpoint/comments", "-f", "body=$body") | Out-Null
}

$mutex = [Threading.Mutex]::new($false, 'Global\IndigitCat.WindowsPilot')
$locked = $false
try {
    try { $locked = $mutex.WaitOne(0) } catch [Threading.AbandonedMutexException] { $locked = $true }
    if (-not $locked) { throw 'Another Windows pilot worker is running.' }
    do {
        try {
            Invoke-Pilot
        } catch {
            if (-not $Watch) { throw }
            Write-Warning $_.Exception.Message
        }
        if ($Watch) { Start-Sleep -Seconds 60 }
    } while ($Watch)
} finally {
    if ($locked) { $mutex.ReleaseMutex() }
    $mutex.Dispose()
}
