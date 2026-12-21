$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "Set-HoldingSmartEnvironment.ps1")

$Runtime = Set-HoldingSmartEnvironment
$Executable = Join-Path $PSScriptRoot "HoldingSmart.exe"
if (-not (Test-Path $Executable)) {
    throw "HoldingSmart.exe is missing. Extract the complete Windows portable package before starting."
}

Write-Host ""
Write-Host "Holding Smart is starting in local Windows mode."
Write-Host "The operating system will select an available localhost port."
Write-Host "Data:      $($Runtime.DataRoot)"
Write-Host "Stop the application with Ctrl+C."
Write-Host ""

& $Executable --host 127.0.0.1 --port 0
if ($LASTEXITCODE -ne 0) {
    throw "Holding Smart stopped with exit code $LASTEXITCODE."
}
