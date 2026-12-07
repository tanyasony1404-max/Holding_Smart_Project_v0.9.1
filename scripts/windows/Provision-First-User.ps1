param(
    [string]$Email,
    [string]$FullName,
    [string]$CompanyId = "holding"
)

$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "Set-HoldingSmartEnvironment.ps1")
$Runtime = Set-HoldingSmartEnvironment

if ([string]::IsNullOrWhiteSpace($Email)) {
    $Email = Read-Host "Administrator email"
}
if ([string]::IsNullOrWhiteSpace($FullName)) {
    $FullName = Read-Host "Administrator full name"
}
if ([string]::IsNullOrWhiteSpace($CompanyId)) {
    throw "CompanyId cannot be empty."
}

$Executable = Join-Path $PSScriptRoot "HoldingSmart.exe"
if (-not (Test-Path $Executable)) {
    throw "HoldingSmart.exe is missing. Extract the complete Windows portable package first."
}

Write-Host "Creating the first local administrator account. The password is entered interactively."
& $Executable --provision-user --email $Email --full-name $FullName --company-id $CompanyId --role senior_manager
if ($LASTEXITCODE -ne 0) {
    throw "Administrator provisioning failed with exit code $LASTEXITCODE."
}
Write-Host "Administrator account provisioning completed. Start the application with Start-HoldingSmart.ps1."
