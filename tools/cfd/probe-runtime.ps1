#requires -Version 5.1
<#
.SYNOPSIS
  Read-only probe of the optional Ubuntu-24.04 OpenCFD runtime. No case runs.
.EXAMPLE
  .\tools\cfd\probe-runtime.ps1 -Distro Ubuntu-24.04 -OpenFoamDir /usr/lib/openfoam/openfoam2606 -Output runtime.json
.NOTES
  Output and its .raw directory must both be new. Exit 0 means the requested
  runtime facts and resource preflight were observed; exit 3 means blocked.
  Neither result admits a CFD map or establishes scientific validity.
#>
[CmdletBinding(PositionalBinding = $false)]
param(
    [string]$Distro = 'Ubuntu-24.04',
    [string]$OpenFoamDir = '/usr/lib/openfoam/openfoam2606',
    [Parameter(Mandatory = $true)][string]$Output
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$utf8 = New-Object System.Text.UTF8Encoding($false)
$outputPath = [IO.Path]::GetFullPath($Output)
$rawPath = $outputPath + '.raw'
$sourceRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
$receipt = [ordered]@{
    schema = 'cfd-runtime-1'
    probeId = [guid]::NewGuid().ToString()
    startedUtc = [DateTime]::UtcNow.ToString('o')
    sourceRoot = $sourceRoot
    sourceSha256 = (Get-FileHash -LiteralPath $PSCommandPath -Algorithm SHA256).Hash.ToLowerInvariant()
    requested = [ordered]@{ distro = $Distro; openFoamDir = $OpenFoamDir }
    status = 'blocked'
    exitCode = 3
    blockers = @()
    windows = [ordered]@{ machine = $env:COMPUTERNAME; powerShell = $PSVersionTable.PSVersion.ToString(); wslPath = $null; wslSha256 = $null; wslVersion = $null; wslVersionReason = 'not probed'; distroListing = $null; distroListingReason = 'not probed' }
    linux = $null
    linuxReason = 'not probed'
    processes = @()
    solverLaunchCount = 0
    scientificStatus = 'unvalidated'
    qualityProfile = 'PROPOSED/UNFROZEN'
    mapEligible = $false
}

function Invoke-FixedProcess([string]$Name, [string]$Executable, [string[]]$Argv, [string]$InputText = '', [int]$TimeoutMs = 30000) {
    # Callers supply only fixed argv. No user-controlled text reaches a shell.
    $start = New-Object Diagnostics.ProcessStartInfo
    $start.FileName = $Executable
    $start.Arguments = $Argv -join ' '
    $start.WorkingDirectory = $sourceRoot
    $start.UseShellExecute = $false
    $start.CreateNoWindow = $true
    $start.RedirectStandardInput = $true
    $start.RedirectStandardOutput = $true
    $start.RedirectStandardError = $true
    $p = New-Object Diagnostics.Process
    $p.StartInfo = $start
    $record = [ordered]@{ name = $Name; executable = $Executable; argv = $Argv; cwd = $sourceRoot; pid = $null; startedUtc = [DateTime]::UtcNow.ToString('o'); exitCode = $null; timedOut = $false; error = $null; stdout = "$Name.stdout.bin"; stderr = "$Name.stderr.bin"; stdinSha256 = $null; linuxExitConfirmed = $null }
    if ($InputText) {
        $inputBytes = $utf8.GetBytes($InputText)
        $sha = [Security.Cryptography.SHA256]::Create()
        try { $record.stdinSha256 = ([BitConverter]::ToString($sha.ComputeHash($inputBytes))).Replace('-', '').ToLowerInvariant() } finally { $sha.Dispose() }
        [IO.File]::WriteAllBytes((Join-Path $rawPath "$Name.stdin.py"), $inputBytes)
    }
    $outFile = [IO.File]::Open((Join-Path $rawPath $record.stdout), 'CreateNew', 'Write', 'Read')
    $errFile = [IO.File]::Open((Join-Path $rawPath $record.stderr), 'CreateNew', 'Write', 'Read')
    try {
        [void]$p.Start()
        $record.pid = $p.Id
        $clock = [Diagnostics.Stopwatch]::StartNew()
        $outTask = $p.StandardOutput.BaseStream.CopyToAsync($outFile)
        $errTask = $p.StandardError.BaseStream.CopyToAsync($errFile)
        $inputReady = $true
        if ($InputText) { $inputReady = $p.StandardInput.WriteAsync($InputText).Wait($TimeoutMs) }
        if ($inputReady) { $p.StandardInput.Close() }
        $remainingMs = [Math]::Max(0, $TimeoutMs - [int]$clock.ElapsedMilliseconds)
        if (-not $inputReady -or -not $p.WaitForExit($remainingMs)) {
            $record.timedOut = $true
            $record.error = 'Probe timeout; only this Windows launcher is killed. Linux exit/descendant cleanup is unconfirmed; no shutdown or terminate-distro is allowed.'
            $p.Kill()
            [void]$p.WaitForExit(5000)
        }
        if ($p.HasExited) { $record.exitCode = $p.ExitCode }
        if (-not ($outTask.Wait(5000) -and $errTask.Wait(5000))) { throw 'Probe output pipes did not close; descendant exit is unconfirmed.' }
    } catch {
        $record.error = $_.Exception.Message
        if ($null -ne $record.pid -and -not $p.HasExited) {
            $p.Kill()
            [void]$p.WaitForExit(5000)
        }
        if ($null -ne $record.pid -and $p.HasExited) { $record.exitCode = $p.ExitCode }
    } finally {
        $outFile.Dispose()
        $errFile.Dispose()
        $p.Dispose()
    }
    $receipt.processes += $record
    [IO.File]::WriteAllText((Join-Path $rawPath "$Name.process.json"), ($record | ConvertTo-Json -Depth 8), $utf8)
    return $record
}

function Read-WslText([string]$File) {
    $bytes = [IO.File]::ReadAllBytes((Join-Path $rawPath $File))
    if ($bytes -contains 0) { return [Text.Encoding]::Unicode.GetString($bytes).Trim([char]0, [char]0xfeff).Trim() }
    return $utf8.GetString($bytes).Trim([char]0xfeff).Trim()
}

# This helper is shipped in this script and sent through stdin. Python isolated
# mode and env -i prevent user shell startup files and PYTHONPATH from executing.
$linuxProbe = @'
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys

ROOT = Path('/usr/lib/openfoam/openfoam2606')
blocked = []

def fact(value, reason=None):
    return {'value': value, 'reason': reason if value is None else None}

def read(path):
    try:
        return fact(Path(path).read_text(encoding='utf-8').strip())
    except (OSError, UnicodeError) as exc:
        return fact(None, str(exc))

def hashed(path):
    try:
        resolved = Path(path).resolve(strict=True)
        with resolved.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        return {'path': str(path), 'resolved': str(resolved), 'sha256': digest, 'reason': None}
    except OSError as exc:
        return {'path': str(path), 'resolved': None, 'sha256': None, 'reason': str(exc)}

os_release = read('/etc/os-release')
if not os_release['value'] or not re.search(r'^ID=ubuntu$', os_release['value'], re.M) or not re.search(r'^VERSION_ID="24\.04"$', os_release['value'], re.M):
    blocked.append('Selected distro is not verified Ubuntu 24.04.')
kernel = platform.release()
if 'microsoft-standard-WSL2' not in kernel:
    blocked.append('Kernel is not verified WSL2.')
bashrc = read(ROOT / 'etc/bashrc')
version_match = re.search(r'^\s*(?:export\s+)?WM_PROJECT_VERSION=[\'"]?([^\s\'";]+)', bashrc['value'] or '', re.M)
declared = fact(version_match.group(1) if version_match else None, 'WM_PROJECT_VERSION absent/unreadable; no shell script was sourced.')
api = read(ROOT / 'META-INFO/api-info')
build = read(ROOT / 'META-INFO/build-info')
package_argv = ['/usr/bin/dpkg-query', '-W', '-f=${binary:Package}\t${Version}\t${Status}\n', 'openfoam2606*']
try:
    package_proc = subprocess.run(package_argv, capture_output=True, text=True, timeout=10, env={'PATH': '/usr/bin:/bin', 'LC_ALL': 'C'})
    package_raw = {'argv': package_argv, 'exitCode': package_proc.returncode, 'stdout': package_proc.stdout, 'stderr': package_proc.stderr}
except (OSError, subprocess.TimeoutExpired) as exc:
    package_raw = {'argv': package_argv, 'exitCode': None, 'stdout': None, 'stderr': str(exc)}
packages = []
for line in (package_raw['stdout'] or '').splitlines():
    fields = line.split('\t')
    if len(fields) == 3:
        packages.append({'package': fields[0], 'version': fields[1], 'status': fields[2]})
installed = [p for p in packages if p['status'] == 'install ok installed']
if declared['value'] not in ('v2606', '2606') or package_raw['exitCode'] != 0 or not any(p['package'].split(':')[0] == 'openfoam2606' and p['version'].startswith('2606.') for p in installed):
    blocked.append('OpenCFD v2606 branch/package identity is absent or inconsistent.')
binaries = {}
for name in ('simpleFoam', 'blockMesh', 'checkMesh', 'postProcess', 'decomposePar', 'reconstructPar'):
    candidates = sorted(ROOT.glob('platforms/linux*Opt/bin/' + name))
    if len(candidates) == 1:
        binaries[name] = hashed(candidates[0])
    else:
        binaries[name] = {'path': None, 'resolved': None, 'sha256': None, 'reason': 'Expected exactly one fixed linux*Opt/bin candidate; found ' + str(len(candidates))}
    if name in ('simpleFoam', 'blockMesh', 'checkMesh', 'postProcess') and not binaries[name]['sha256']:
        blocked.append('Required binary missing/ambiguous: ' + name)
helper = {'version': platform.python_version(), 'binary': hashed(sys.executable), 'isolated': sys.flags.isolated, 'packages': 'stdlib only'}
if not helper['binary']['sha256']:
    blocked.append('Python helper binary identity could not be hashed.')
self_cgroup = read('/proc/self/cgroup')
cgroup_path = None
for line in (self_cgroup['value'] or '').splitlines():
    if line.startswith('0::/'):
        candidate = Path('/sys/fs/cgroup') / line[3:].lstrip('/')
        if candidate.is_relative_to('/sys/fs/cgroup'):
            cgroup_path = candidate
controls = {}
if cgroup_path:
    for name in ('cgroup.controllers', 'cgroup.subtree_control', 'cgroup.procs', 'cpu.max', 'cpu.stat', 'memory.max', 'memory.current', 'memory.peak'):
        controls[name] = {'content': read(cgroup_path / name), 'writable': os.access(cgroup_path / name, os.W_OK)}
controllers = (controls.get('cgroup.controllers', {}).get('content', {}).get('value') or '').split()
delegated = bool(cgroup_path and os.access(cgroup_path, os.W_OK) and {'cpu', 'memory'} <= set(controllers) and all(controls[n]['writable'] for n in ('cgroup.subtree_control', 'cgroup.procs', 'cpu.max', 'memory.max')))
if not delegated:
    blocked.append('No observable writable cgroup-v2 CPU/memory delegation for this user. Per-job limit enforcement is not available/verified.')
mem_raw = read('/proc/meminfo')
memory = {}
for key in ('MemTotal', 'MemAvailable'):
    match = re.search(r'^' + key + r':\s+(\d+) kB$', mem_raw['value'] or '', re.M)
    memory[key + 'Bytes'] = fact(int(match.group(1)) * 1024 if match else None, 'Absent in /proc/meminfo')
try:
    disk = shutil.disk_usage('/var/tmp')
    disk_fact = fact({'path': '/var/tmp', 'totalBytes': disk.total, 'freeBytes': disk.free, 'usedBytes': disk.used})
except OSError as exc:
    disk_fact = fact(None, str(exc))
try:
    affinity = fact(sorted(os.sched_getaffinity(0)))
except OSError as exc:
    affinity = fact(None, str(exc))
if not affinity['value']:
    blocked.append('CPU affinity unavailable.')
if memory['MemAvailableBytes']['value'] is None:
    blocked.append('Current Linux available memory is unavailable.')
if disk_fact['value'] is None:
    blocked.append('Current /var/tmp disk capacity is unavailable.')
result = {
    'osRelease': os_release, 'kernel': fact(kernel), 'uid': os.getuid(),
    'openFoam': {'root': str(ROOT), 'declaredBranch': declared, 'bashrc': bashrc, 'bashrcHash': hashed(ROOT / 'etc/bashrc'), 'apiInfo': api, 'apiInfoHash': hashed(ROOT / 'META-INFO/api-info'), 'buildInfo': build, 'buildInfoHash': hashed(ROOT / 'META-INFO/build-info'), 'packageProbe': package_raw, 'packages': fact(packages if installed else None, 'No installed openfoam2606 packages verified'), 'binaries': binaries, 'rcPatchIdentity': fact([{'package': p['package'], 'exactVersion': p['version']} for p in installed] if installed else None, 'Exact installed package version unavailable; do not infer final/rc/patch from directory name.')},
    'pythonHelper': helper,
    'mpi': {'binary': hashed('/usr/bin/mpirun'), 'executionVerified': fact(None, 'No parallel run requested; MPI version/allowed arguments must be verified before any multi-rank job.')},
    'cgroup': {'self': self_cgroup, 'path': fact(str(cgroup_path) if cgroup_path else None, 'Unified v2 membership not found'), 'controls': fact(controls if cgroup_path else None, 'No unified v2 membership'), 'delegationObservable': delegated, 'limitsEnforced': fact(None, 'Read-only snapshot; no cgroup is created/changed. Task7 must prove owned-job enforcement before a solver can start.')},
    'resources': {'cpuCount': fact(os.cpu_count(), 'os.cpu_count unavailable'), 'affinity': affinity, 'memory': memory, 'meminfo': mem_raw, 'disk': disk_fact, 'caseCapacityEstimate': fact(None, 'No case or capacity estimate supplied to this runtime-only probe. Quota ceilings are not reservations or minimum free capacity; task7 must preflight the actual case/output target.'), 'coverage': 'Current Linux /var/tmp filesystem and this process cgroup; no case/output filesystem selected; no global WSL limits changed.'},
    'budget': {'policy': 'cfd-offline-budget-1', 'workersMax': 6, 'defaultRanks': 1, 'threadsPerRank': 1, 'memoryBytes': 32 * 1024**3, 'outputBytes': 50 * 1024**3, 'blockWallSeconds': 7200, 'solverWallSeconds': 1800, 'solverLogBytes': 64 * 1024**2},
    'blockers': blocked, 'solverLaunchCount': 0, 'scientificStatus': 'unvalidated'
}
print(json.dumps(result, allow_nan=False))
sys.exit(3 if blocked else 0)
'@

try {
    if (Test-Path -LiteralPath $outputPath) { throw 'Output already exists; choose a fresh output path. Existing evidence is never overwritten.' }
    if (Test-Path -LiteralPath $rawPath) { throw 'Raw output directory already exists; choose a fresh output path (interrupted probes are not resumed).' }
    # CreateNew is the output ownership claim. An interruption leaves an invalid
    # empty claim, never a previous successful runtime receipt.
    $claim = [IO.File]::Open($outputPath, 'CreateNew', 'Write', 'None')
    try {
        [void][IO.Directory]::CreateDirectory($rawPath)
        if ($Distro -cnotin @('Ubuntu-24.04', 'cfd-intentionally-missing')) {
            throw 'Distro is not allowlisted: Ubuntu-24.04 or the deliberately missing negative probe only.'
        }
        if ($OpenFoamDir -cne '/usr/lib/openfoam/openfoam2606') { throw 'OpenFoamDir must be /usr/lib/openfoam/openfoam2606.' }
        $wsl = Join-Path $env:SystemRoot 'System32/wsl.exe'
        if (-not (Test-Path -LiteralPath $wsl -PathType Leaf)) { throw 'System wsl.exe unavailable.' }
        $receipt.windows.wslPath = $wsl
        $receipt.windows.wslSha256 = (Get-FileHash -LiteralPath $wsl -Algorithm SHA256).Hash.ToLowerInvariant()
        $version = Invoke-FixedProcess 'wsl-version' $wsl @('--version')
        if ($version.exitCode -eq 0 -and -not $version.timedOut -and -not $version.error) {
            $receipt.windows.wslVersion = Read-WslText $version.stdout
            $receipt.windows.wslVersionReason = $null
        } else { $receipt.blockers += 'WSL version probe failed.' }
        $listing = Invoke-FixedProcess 'wsl-list' $wsl @('--list', '--verbose')
        if ($listing.exitCode -ne 0 -or $listing.timedOut -or $listing.error) { throw 'WSL distro listing failed.' }
        $receipt.windows.distroListing = Read-WslText $listing.stdout
        $receipt.windows.distroListingReason = $null
        if ($Distro -eq 'Ubuntu-24.04' -and $receipt.windows.distroListing -notmatch '(?m)^\s*\*?\s*Ubuntu-24\.04\s+\S+\s+2\s*$') { throw 'Selected Ubuntu-24.04 is not registered as WSL2.' }
        $argsFixed = @('-d', $Distro, '--exec', '/usr/bin/env', '-i', 'PATH=/usr/bin:/bin', 'LC_ALL=C', 'OMP_NUM_THREADS=1', '/usr/bin/python3', '-I', '-')
        $linux = Invoke-FixedProcess 'linux-probe' $wsl $argsFixed $linuxProbe
        if ($linux.timedOut -or $linux.error) { throw ('Linux probe failed: ' + $linux.error) }
        if ($linux.exitCode -notin @(0, 3)) { throw ('WSL/helper exited ' + $linux.exitCode + '; inspect raw stdout/stderr.') }
        $parsed = Read-WslText $linux.stdout | ConvertFrom-Json
        if ($null -eq $parsed -or $null -eq $parsed.blockers -or $parsed.solverLaunchCount -ne 0) { throw 'Malformed Linux helper receipt.' }
        $expected = if (@($parsed.blockers).Count -gt 0) { 3 } else { 0 }
        if ($linux.exitCode -ne $expected) { throw 'Linux helper exit contradicts receipt blockers.' }
        $linux.linuxExitConfirmed = $true
        [IO.File]::WriteAllText((Join-Path $rawPath 'linux-probe.process.json'), ($linux | ConvertTo-Json -Depth 8), $utf8)
        $receipt.linux = $parsed
        $receipt.linuxReason = $null
        $receipt.blockers += @($parsed.blockers)
        if ($receipt.blockers.Count -eq 0) { $receipt.status = 'ready'; $receipt.exitCode = 0 }
    } catch {
        $receipt.blockers += $_.Exception.Message
        if ($null -eq $receipt.linux) { $receipt.linuxReason = $_.Exception.Message }
    } finally {
        $receipt.finishedUtc = [DateTime]::UtcNow.ToString('o')
        $bytes = $utf8.GetBytes(($receipt | ConvertTo-Json -Depth 24))
        try { $claim.Write($bytes, 0, $bytes.Length); $claim.Flush($true) } finally { $claim.Dispose() }
    }
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 3
}
Write-Output ("cfd-runtime-1 status={0} exit={1} output={2}" -f $receipt.status, $receipt.exitCode, $outputPath)
exit $receipt.exitCode
