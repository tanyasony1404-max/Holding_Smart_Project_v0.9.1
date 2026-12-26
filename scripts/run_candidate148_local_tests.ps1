$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    throw "Python 3.11 or newer is required."
}

# Run independent groups as separate pytest processes. This avoids hiding
# per-group exit codes behind a long combined SQLite process shutdown.
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"
$groups = @(
    "tests/test_auth.py",
    "tests/test_document_ocr_worker.py",
    "tests/test_migration_runner_policy.py tests/test_release_manifest.py",
    "tests/test_document_extraction.py tests/test_run_document_ocr_worker.py tests/test_document_reconciler_worker.py",
    "tests/test_requirement_traceability.py tests/test_standards_register.py"
)
foreach ($group in $groups) {
    $paths = $group -split " "
    Write-Host "Running: $group"
    & python -m pytest -vv $paths
    if ($LASTEXITCODE -ne 0) {
        throw "Candidate148 focused tests failed for: $group (exit $LASTEXITCODE)."
    }
}

& python -m scripts.validate_requirement_traceability
if ($LASTEXITCODE -ne 0) { throw "Requirement traceability validation failed." }
& python -m scripts.validate_standards_register
if ($LASTEXITCODE -ne 0) { throw "Standards register validation failed." }
& python -m compileall -q app migrations scripts tests
if ($LASTEXITCODE -ne 0) { throw "Python compileall failed." }
& python scripts/release_manifest.py verify --root .
if ($LASTEXITCODE -ne 0) { throw "Release manifest verification failed." }
if (Get-Command node -ErrorAction SilentlyContinue) {
    & node --check app/static/app.js
    if ($LASTEXITCODE -ne 0) { throw "Dashboard JavaScript syntax check failed." }
    & node --check app/static/contract_assignments.js
    if ($LASTEXITCODE -ne 0) { throw "Contract assignment JavaScript syntax check failed." }
}
Write-Host "Candidate148 local focused test groups and static checks passed."
