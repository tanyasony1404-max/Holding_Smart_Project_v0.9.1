$ErrorActionPreference = "Stop"

function Set-HoldingSmartEnvironment {
    if ([string]::IsNullOrWhiteSpace($env:LOCALAPPDATA)) {
        throw "LOCALAPPDATA is not available for the current Windows user."
    }

    $DataRoot = Join-Path $env:LOCALAPPDATA "HoldingSmart"
    $DocumentRoot = Join-Path $DataRoot "Documents"
    New-Item -ItemType Directory -Force -Path $DataRoot,$DocumentRoot | Out-Null

    $RlsSecretPath = Join-Path $DataRoot "local-rls.secret"
    if (-not (Test-Path $RlsSecretPath)) {
        $Bytes = New-Object byte[] 32
        $Generator = [System.Security.Cryptography.RandomNumberGenerator]::Create()
        try { $Generator.GetBytes($Bytes) } finally { $Generator.Dispose() }
        $Secret = [BitConverter]::ToString($Bytes).Replace("-", "").ToLowerInvariant()
        [System.IO.File]::WriteAllText($RlsSecretPath, $Secret)
    }

    $DocumentKeyPath = Join-Path $DataRoot "document-key.secret"
    if (-not (Test-Path $DocumentKeyPath)) {
        $Bytes = New-Object byte[] 32
        $Generator = [System.Security.Cryptography.RandomNumberGenerator]::Create()
        try { $Generator.GetBytes($Bytes) } finally { $Generator.Dispose() }
        $DocumentKey = [Convert]::ToBase64String($Bytes).TrimEnd("=").Replace("+", "-").Replace("/", "_")
        [System.IO.File]::WriteAllText($DocumentKeyPath, $DocumentKey)
    }

    $env:HOLDING_SMART_ENV = "development"
    $env:HOLDING_SMART_AUTH_REQUIRED = "true"
    $env:HOLDING_SMART_DB = Join-Path $DataRoot "holding_smart_dev.sqlite3"
    $env:HOLDING_SMART_DOCUMENT_ROOT = $DocumentRoot
    $env:HOLDING_RLS_SECRET = (Get-Content -Raw -Path $RlsSecretPath).Trim()
    $env:HOLDING_SMART_DOCUMENT_KEY = (Get-Content -Raw -Path $DocumentKeyPath).Trim()

    return [PSCustomObject]@{
        DataRoot = $DataRoot
        Database = $env:HOLDING_SMART_DB
        Documents = $DocumentRoot
    }
}
