param(
    [string]$Version,
    [string]$ReleaseRoot = "release"
)
$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "..")).Path
$Python = Join-Path $RepoRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $Python)) { throw "Python executable not found: $Python" }
$arguments = @("build", "--release-root", $ReleaseRoot)
if ($Version) { $arguments += @("--version", $Version) }
& $Python -E -s (Join-Path $PSScriptRoot "release_tool.py") @arguments
exit $LASTEXITCODE
