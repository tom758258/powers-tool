[CmdletBinding()]
param(
    [string]$DistPath = "dist"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "..")).Path
$Python = Join-Path $RepoRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
    $Python = Join-Path $RepoRoot ".venv/bin/python"
}
if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
    throw "Python executable not found: $(Join-Path $RepoRoot '.venv\Scripts\python.exe')"
}
& $Python -E -s (Join-Path $PSScriptRoot "release_tool.py") bundle --dist-path $DistPath
exit $LASTEXITCODE
