"""Verify real, headless Windows build outputs; never certify a release."""

from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib

sys.path.insert(0, str(Path(__file__).resolve().parent))
from release_artifacts import extract_windows_zip, release_names, verify_assets  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
EXECUTABLES = (
    "Powers Tool.exe",
    "powers-tool.exe",
    "powers-tool-webui-launcher.exe",
    "powers-tool-webui-host.exe",
)


def run(*args: str) -> None:
    result = subprocess.run(
        args,
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=90,
        check=False,
    )
    if result.returncode:
        raise AssertionError(
            f"Command failed ({result.returncode}): {args!r}\n"
            f"stdout: {result.stdout[-2000:]}\nstderr: {result.stderr[-2000:]}"
        )


def desktop_smoke(
    version: str, desktop: Path, bundle: Path, *, desktop_root: bool = False
) -> None:
    assert desktop.is_dir(), desktop
    assert bundle.is_dir(), bundle
    for executable in EXECUTABLES:
        assert (desktop / executable).is_file(), executable
    assert (desktop / "resources").is_dir()
    assert (desktop / "_internal").is_dir()
    assert not (desktop / "resources" / "backend").exists()
    assert len([p for p in desktop.rglob("_internal") if p.is_dir()]) == 1

    inspector = [
        sys.executable,
        "tests/packaging/inspect_windows_bundle.py",
        "--expected-version",
        version,
    ]
    if desktop_root:
        inspector.append("--desktop-root")
    run(*inspector, str(bundle))
    run(
        sys.executable,
        "tests/packaging/inspect_pyinstaller.py",
        str(desktop / "powers-tool.exe"),
        str(desktop / "powers-tool-webui-launcher.exe"),
    )
    run(
        str(desktop / "powers-tool.exe"),
        "identify",
        "--simulate",
        "--json",
        "--resource",
        "USB0::SIM::E36312A::INSTR",
    )
    run(
        sys.executable,
        "scripts/smoke_cli_user_guide.py",
        "--exe",
        str(desktop / "powers-tool.exe"),
        "--help-root",
        str(desktop / "_internal" / "powers_tool_cli" / "help"),
        "--language-option=--language",
    )
    run(str(desktop / "powers-tool-webui-launcher.exe"), "--version")


def release_smoke(version: str) -> None:
    release = ROOT / "release" / version
    assert release.is_dir(), release
    # Shared verification covers the exact four files and checksum payloads.
    verify_assets(release, version)
    run(
        sys.executable,
        "tests/packaging/inspect_distribution.py",
        "--expected-version",
        version,
        str(release),
    )
    # The Release Builder builds from a snapshot, so the working tree has
    # no dist/ output for this branch. Extract this run's ZIP once and
    # apply the same Desktop checks to the extracted directory.
    expanded = ROOT / ".tmp_tests" / "ci-packaging-smoke" / f"expanded-{uuid4().hex[:8]}"
    expanded.parent.mkdir(parents=True, exist_ok=True)
    desktop = extract_windows_zip(
        release / release_names(version)[0], expanded, version
    )
    desktop_smoke(version, desktop, desktop, desktop_root=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--release-layout", action="store_true")
    args = parser.parse_args()
    assert sys.platform == "win32", "Windows packaging smoke requires Windows"
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
        "project"
    ]["version"]
    if args.release_layout:
        release_smoke(version)
    else:
        desktop_smoke(
            version,
            ROOT / "dist" / "desktop" / "win-unpacked",
            ROOT / "dist" / "powers-tool",
        )
    print("Windows headless packaging smoke passed; not formal release acceptance")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
