$ErrorActionPreference='Stop'
$repo=Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
function FileHash([string]$Path) {
    $sha=[Security.Cryptography.SHA256]::Create()
    try { return [BitConverter]::ToString($sha.ComputeHash([IO.File]::ReadAllBytes($Path))).Replace('-','').ToLowerInvariant() }
    finally { $sha.Dispose() }
}
Copy-Item -LiteralPath "$PSScriptRoot/build/components-qttest.txt" -Destination "$PSScriptRoot/final-verified/components-qttest.txt"
$files=@('qml/CardPanel.qml','qml/PartCard.qml','src/card_panel_bridge.cpp','src/card_panel_bridge.hpp','tests/card_panel_bridge_tests.cpp','include/vehicle/display_parts.hpp','.omo/q3/component_tests.cpp','.omo/q3/CMakeLists.txt','.omo/q3/actual.patch','.omo/q3/build/q3_bridge_tests.exe','.omo/q3/build/q3_component_tests.exe','.omo/q3/red-rate/qttest.txt','.omo/q3/red-wheel/qttest.txt','.omo/q3/red-thread/qttest.txt','.omo/q3/final-verified/components-qttest.txt')
$hashes=@{}
foreach($file in $files) { $hashes[$file]=FileHash "$repo/$file" }
$hashes | ConvertTo-Json | Out-File -Encoding utf8 "$PSScriptRoot/hashes.json"
$running=Get-Process -Name q3_bridge_tests,q3_component_tests -ErrorAction SilentlyContinue
if ($running) { throw 'An owned-named test process is still running; inspect before cleanup' }
$ownTmp=[IO.Path]::GetFullPath("$PSScriptRoot/tmp")
if ($ownTmp -ne [IO.Path]::GetFullPath("$repo/.omo/q3/tmp")) { throw 'Temporary path mismatch' }
if(Test-Path -LiteralPath $ownTmp) { Remove-Item -LiteralPath $ownTmp -Recurse -Force }
if((FileHash 'Y:/.git') -ne (FileHash "$repo/.git")) { throw 'Y: no longer belongs to Q3' }
& rtk subst Y: /D
if($LASTEXITCODE -ne 0) { throw 'Owned alias removal failed' }
@{ownedAlias='Y:';aliasAbsent=!(Test-Path 'Y:/');ownTmp=$ownTmp;tmpAbsent=!(Test-Path -LiteralPath $ownTmp);ownedProcesses=0;keptBuildArtifacts=$true;otherWorktreesTouched=$false;globalSettingsChanged=$false} | ConvertTo-Json | Out-File -Encoding utf8 "$PSScriptRoot/cleanup.json"
Write-Output 'Final hashes saved; own Y: and TMP removed; owned test processes absent.'
