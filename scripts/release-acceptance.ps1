param(
    [string]$OutputRoot = ".tmp_tests\release_acceptance",
    [ValidateSet("Auto", "Full")][string]$TestMode = "Auto"
)
$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "..")).Path
$Python = Join-Path $RepoRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $Python)) { throw "Python executable not found: $Python" }
& $Python -E -s (Join-Path $PSScriptRoot "release_tool.py") acceptance --output-root $OutputRoot --test-mode $TestMode
exit $LASTEXITCODE
