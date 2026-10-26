param(
    [Parameter(Mandatory=$true)][string]$Executable,
    [Parameter(Mandatory=$true)][string]$ArgumentsJson,
    [Parameter(Mandatory=$true)][string]$StdoutPath,
    [Parameter(Mandatory=$true)][string]$StderrPath,
    [Parameter(Mandatory=$true)][string]$ProcessReceipt,
    [Parameter(Mandatory=$true)][ValidateRange(1,600)][int]$TimeoutSeconds
)
$ErrorActionPreference='Stop'
$native=$null; $output=$null; $errorOutput=$null; $receipt=$null; $exitCode=7
try {
    $exe=(Resolve-Path -LiteralPath $Executable).Path
    $json=Get-Content -LiteralPath $ArgumentsJson -Raw -Encoding UTF8
    if(-not $json.TrimStart().StartsWith('[')){throw 'Native arguments must be a JSON array'}
    $arguments=ConvertFrom-Json -InputObject $json
    if($null -eq $arguments){$arguments=@()}
    $quoted=@(foreach($argument in $arguments){
        if($argument -isnot [string]){throw 'Native arguments must be strings'}
        # Windows argv quoting, including embedded quotes and trailing slashes.
        '"'+[regex]::Replace([regex]::Replace($argument,'(\\*)"','$1$1\"'),'(\\+)$','$1$1')+'"'
    })
    $info=New-Object Diagnostics.ProcessStartInfo
    $info.FileName=$exe
    $info.Arguments=$quoted -join ' '
    $info.WorkingDirectory=(Get-Location).Path
    $info.UseShellExecute=$false
    $info.CreateNoWindow=$false
    $info.WindowStyle=[Diagnostics.ProcessWindowStyle]::Normal
    $info.RedirectStandardOutput=$true
    $info.RedirectStandardError=$true
    $native=New-Object Diagnostics.Process
    $native.StartInfo=$info
    if(-not $native.Start()){throw 'Native QA process did not start'}
    $identity=$native.StartTime.ToUniversalTime().ToString('o')
    $receipt=[ordered]@{pid=$native.Id;startTimeUtc=$identity;executable=$exe;arguments=[string[]]$arguments;windowStyle='Normal';timedOut=$false;exitCode=$null;terminatedOwnedPid=$false}
    $output=[IO.File]::Open($StdoutPath,[IO.FileMode]::Create,[IO.FileAccess]::Write,[IO.FileShare]::Read)
    $errorOutput=[IO.File]::Open($StderrPath,[IO.FileMode]::Create,[IO.FileAccess]::Write,[IO.FileShare]::Read)
    $outTask=$native.StandardOutput.BaseStream.CopyToAsync($output)
    $errTask=$native.StandardError.BaseStream.CopyToAsync($errorOutput)
    if(-not $native.WaitForExit($TimeoutSeconds*1000)){
        $receipt.timedOut=$true
        # The Process retains its original native handle. Never terminate a
        # process found only by a reused PID or by its executable basename.
        if($native.StartTime.ToUniversalTime().ToString('o') -ne $identity){throw 'Native process identity changed'}
        if(-not $native.HasExited){$native.Kill();$receipt.terminatedOwnedPid=$true}
        if(-not $native.WaitForExit(5000)){throw 'Owned native process did not terminate'}
    }
    if(-not [Threading.Tasks.Task]::WaitAll([Threading.Tasks.Task[]]@($outTask,$errTask),5000)){throw 'Native output streams did not finish'}
    if($null -eq $native.ExitCode){throw 'Native exit code unavailable'}
    $receipt.exitCode=$native.ExitCode
    $exitCode=if($receipt.timedOut){8}else{$native.ExitCode}
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    if($receipt){$receipt.error=$_.Exception.Message}
} finally {
    if($native -and $receipt -and -not $native.HasExited){
        if($native.StartTime.ToUniversalTime().ToString('o') -eq $receipt.startTimeUtc){
            $native.Kill();$receipt.terminatedOwnedPid=$true
            [void]$native.WaitForExit(5000)
        }
    }
    if($output){$output.Dispose()};if($errorOutput){$errorOutput.Dispose()}
    if($receipt){
        $receipt.wrapperExit=$exitCode
        [IO.File]::WriteAllText($ProcessReceipt,($receipt|ConvertTo-Json -Depth 5),[Text.UTF8Encoding]::new($false))
    }
    if($native){$native.Dispose()}
}
exit $exitCode
