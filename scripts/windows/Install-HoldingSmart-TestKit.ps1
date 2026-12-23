[CmdletBinding()]
param(
    [string]$PortableArchivePath = (Join-Path $PSScriptRoot "HoldingSmart_Candidate140_Windows_Portable_ReadyToExtract.zip"),
    [string]$DestinationPath = (Join-Path $PSScriptRoot "Windows-Portable"),
    [switch]$ExtractOnly,
    [switch]$SkipFirstUser,
    [switch]$SkipStart
)

$ErrorActionPreference = "Stop"

if (-not [System.Environment]::Is64BitOperatingSystem) {
    throw "Holding Smart Candidate140 Portable requires 64-bit Windows."
}
if ([string]::IsNullOrWhiteSpace($env:LOCALAPPDATA)) {
    throw "LOCALAPPDATA is not available for the current Windows user."
}

$PortableArchivePath = [System.IO.Path]::GetFullPath($PortableArchivePath)
$DestinationPath = [System.IO.Path]::GetFullPath($DestinationPath)
if (-not (Test-Path -LiteralPath $PortableArchivePath -PathType Leaf)) {
    throw "Portable archive was not found: $PortableArchivePath"
}

$requiredFiles = @(
    "HoldingSmart.exe",
    "Provision-First-User.ps1",
    "Set-HoldingSmartEnvironment.ps1",
    "Start-HoldingSmart.ps1",
    "SHA256SUMS.txt"
)

if (Test-Path -LiteralPath $DestinationPath -PathType Container) {
    foreach ($required in $requiredFiles) {
        if (-not (Test-Path -LiteralPath (Join-Path $DestinationPath $required) -PathType Leaf)) {
            throw "The destination folder already exists but is incomplete. Rename it or choose another DestinationPath: $DestinationPath"
        }
    }
    Write-Host "An existing portable installation was found. It will be reused without overwriting local files."
} else {
    $parent = Split-Path -Parent $DestinationPath
    if (-not (Test-Path -LiteralPath $parent -PathType Container)) {
        New-Item -ItemType Directory -Force -Path $parent | Out-Null
    }
    $stagingPath = "$DestinationPath.installing"
    if (Test-Path -LiteralPath $stagingPath) {
        Remove-Item -LiteralPath $stagingPath -Recurse -Force
    }
    New-Item -ItemType Directory -Force -Path $stagingPath | Out-Null
    try {
        Expand-Archive -LiteralPath $PortableArchivePath -DestinationPath $stagingPath -Force
        foreach ($required in $requiredFiles) {
            if (-not (Test-Path -LiteralPath (Join-Path $stagingPath $required) -PathType Leaf)) {
                throw "Portable archive is missing required file: $required"
            }
        }
        Move-Item -LiteralPath $stagingPath -Destination $DestinationPath
    } catch {
        if (Test-Path -LiteralPath $stagingPath) {
            Remove-Item -LiteralPath $stagingPath -Recurse -Force
        }
        throw
    }
}

# Verify every payload file listed in the Portable package's SHA-256 manifest.
$rootPrefix = $DestinationPath.TrimEnd([char[]]@([System.IO.Path]::DirectorySeparatorChar, [System.IO.Path]::AltDirectorySeparatorChar)) + [System.IO.Path]::DirectorySeparatorChar
$manifestPath = Join-Path $DestinationPath "SHA256SUMS.txt"
$verifiedCount = 0
foreach ($line in Get-Content -LiteralPath $manifestPath) {
    if ([string]::IsNullOrWhiteSpace($line)) { continue }
    $manifestEntry = [regex]::Match($line, '^(?<hash>[0-9a-fA-F]{64})\s{2}(?<relative>.+)$')
    if (-not $manifestEntry.Success) {
        throw "Portable SHA-256 manifest contains an invalid entry."
    }
    $expectedHash = $manifestEntry.Groups['hash'].Value
    $relative = $manifestEntry.Groups['relative'].Value.Replace('/', [System.IO.Path]::DirectorySeparatorChar)
    $candidatePath = [System.IO.Path]::GetFullPath((Join-Path $DestinationPath $relative))
    if (-not $candidatePath.StartsWith($rootPrefix, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "Portable SHA-256 manifest contains a path outside the installation folder."
    }
    if (-not (Test-Path -LiteralPath $candidatePath -PathType Leaf)) {
        throw "Portable installation is missing a manifest file: $relative"
    }
    $actualHash = (Get-FileHash -LiteralPath $candidatePath -Algorithm SHA256).Hash
    if ($actualHash -ne $expectedHash) {
        throw "Portable file integrity check failed: $relative"
    }
    $verifiedCount++
}
if ($verifiedCount -lt 1) {
    throw "Portable SHA-256 manifest did not contain any files to verify."
}

Write-Host "Portable installation is ready: $DestinationPath"
Write-Host "SHA-256 verification passed for $verifiedCount files."

if ($ExtractOnly) {
    Write-Host "ExtractOnly was requested; first-user provisioning and application startup were skipped."
    return
}

$databasePath = Join-Path (Join-Path $env:LOCALAPPDATA "HoldingSmart") "holding_smart_dev.sqlite3"
if (-not $SkipFirstUser -and -not (Test-Path -LiteralPath $databasePath -PathType Leaf)) {
    $answer = Read-Host "Create the first local administrator now? [Y/n]"
    if ([string]::IsNullOrWhiteSpace($answer) -or $answer -match '^(y|yes)$') {
        $provisionScript = Join-Path $DestinationPath "Provision-First-User.ps1"
        & $provisionScript
        if ($LASTEXITCODE -ne 0) {
            throw "First-user provisioning failed with exit code $LASTEXITCODE."
        }
    } else {
        Write-Host "Administrator provisioning skipped. Run .\Provision-First-User.ps1 from the Portable folder before login."
    }
} elseif (Test-Path -LiteralPath $databasePath -PathType Leaf) {
    Write-Host "An existing local database was detected; automatic first-user provisioning was skipped to avoid unintended account changes."
}

if (-not $SkipStart) {
    $startAnswer = Read-Host "Start Holding Smart now? [Y/n]"
    if ([string]::IsNullOrWhiteSpace($startAnswer) -or $startAnswer -match '^(y|yes)$') {
        $startScript = Join-Path $DestinationPath "Start-HoldingSmart.ps1"
        & $startScript
        if ($LASTEXITCODE -ne 0) {
            throw "Holding Smart exited with code $LASTEXITCODE."
        }
    } else {
        Write-Host "To start later, run .\Start-HoldingSmart.ps1 from: $DestinationPath"
    }
}
