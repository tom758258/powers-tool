param(
    [string]$SourceRoot
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "..")).Path
$WindowsBundleBuild = Join-Path $PSScriptRoot "build_windows_bundle.ps1"
$sourceRootFull = $RepoRoot
if (-not [string]::IsNullOrWhiteSpace($SourceRoot)) {
    $sourceRootFull = (Resolve-Path -LiteralPath $SourceRoot).Path
}
$DesktopRoot = Join-Path $sourceRootFull "desktop"
$DistRoot = Join-Path $sourceRootFull "dist"
$SharedBundle = Join-Path $DistRoot "powers-tool"
$DesktopDist = Join-Path $DistRoot "desktop"
$DesktopDirectory = Join-Path $DesktopDist "win-unpacked"

# Validate all owned paths before any deletion, using the shared release path guard.
$Python = Join-Path $RepoRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $Python)) {
    throw "Python executable not found: $Python"
}
& $Python -E -s (Join-Path $PSScriptRoot "release_tool.py") check-build-paths `
    --source-root $sourceRootFull --dist-root $DistRoot `
    $DesktopRoot $DesktopDist $SharedBundle $DesktopDirectory
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

foreach ($ownedPath in @($DesktopDist, $SharedBundle)) {
    if (Test-Path -LiteralPath $ownedPath) {
        Remove-Item -LiteralPath $ownedPath -Recurse -Force
    }
}

& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $WindowsBundleBuild `
    -DistPath $DistRoot -SourceRoot $sourceRootFull
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

$Npm = Get-Command -Name "npm.cmd" -CommandType Application -ErrorAction Stop |
    Select-Object -First 1
Push-Location $DesktopRoot
try {
    & $Npm.Source ci
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }

    & $Npm.Source run check
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }

    & $Npm.Source run dist:win
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
} finally {
    Pop-Location
}

if (-not (Test-Path -LiteralPath $DesktopDirectory -PathType Container)) {
    throw "Electron directory build did not produce: $DesktopDirectory"
}
if (-not (Test-Path -LiteralPath $SharedBundle -PathType Container)) {
    throw "Shared Windows bundle not found: $SharedBundle"
}

foreach ($entry in Get-ChildItem -LiteralPath $SharedBundle -Force) {
    Copy-Item -LiteralPath $entry.FullName -Destination $DesktopDirectory -Recurse -Force
}

foreach ($requiredPath in @(
    (Join-Path $DesktopDirectory "Powers Tool.exe"),
    (Join-Path $DesktopDirectory "powers-tool.exe"),
    (Join-Path $DesktopDirectory "powers-tool-webui-launcher.exe"),
    (Join-Path $DesktopDirectory "powers-tool-webui-host.exe")
)) {
    if (-not (Test-Path -LiteralPath $requiredPath -PathType Leaf)) {
        throw "Desktop directory is missing required executable: $requiredPath"
    }
}

foreach ($requiredDirectory in @(
    (Join-Path $DesktopDirectory "resources")
)) {
    if (-not (Test-Path -LiteralPath $requiredDirectory -PathType Container)) {
        throw "Desktop directory is missing required directory: $requiredDirectory"
    }
}

$internalDirectories = @(
    Get-ChildItem -LiteralPath $DesktopDirectory -Directory -Recurse -Force |
        Where-Object { $_.Name -eq "_internal" }
)
if ($internalDirectories.Count -ne 1) {
    throw "Desktop directory must contain exactly one _internal directory."
}
if (-not $internalDirectories[0].FullName.Equals(
    (Join-Path $DesktopDirectory "_internal"),
    [System.StringComparison]::OrdinalIgnoreCase
)) {
    throw "Desktop _internal directory must be shared at the application root."
}
if (Test-Path -LiteralPath (Join-Path $DesktopDirectory "resources\backend")) {
    throw "Desktop directory must not contain resources\backend."
}
if (@(Get-ChildItem -LiteralPath $DesktopDist -Filter "*-portable.exe" -File -Recurse).Count -ne 0) {
    throw "Desktop directory build must not produce a portable executable."
}

Write-Host "Desktop directory: $DesktopDirectory"
