"""Build, accept and transfer Powers release artifacts without hardware.

Ordinary bundle/desktop/release builds and the formal release acceptance share
the Python builders in ``release_builders.py``.  Formal acceptance always runs
the complete no-hardware test suite once, in order, on a clean committed
tree; it never reuses results from an earlier run.  Only the artifacts built
and verified by that same acceptance run are handed off for an optional,
main-only Draft Release, which this tool never creates itself.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import sys
import time
from pathlib import Path
from uuid import uuid4

from desktop_bundle_smoke import smoke
from release_artifacts import (
    extract_windows_zip,
    release_names,
    verify_assets,
)
from release_builders import (
    ROOT,
    TMP,
    TK_PROBE,
    CommandError,
    Runner,
    build_bundle,
    build_desktop,
    build_release,
    check_distribution_metadata,
    check_versions,
    clean_head,
    git,
    linked,
    npm_command,
    output_path,
    powershell,
    project,
    require,
    require_project_python,
    snapshot,
    version_of,
    windows,
    worktree_status,
)

# Re-exported for the acceptance flow and its tests.
__all__ = [
    "STAGES",
    "acceptance",
    "build_bundle",
    "build_desktop",
    "build_release",
    "check_distribution_metadata",
    "clean_head",
    "installed_smoke",
    "main",
    "output_path",
    "stage",
    "verify_accepted",
    "verify_assets",
    "version_of",
]


STAGES = (
    "git-source",
    "required-tools",
    "versions",
    "tests",
    "build-release",
    "release-layout",
    "wheel-install",
    "sdist-install",
    "packaged-smoke",
    "preflight",
    "source-unchanged",
    "report-handoff",
    "draft-release",
)

FULL_TEST_COMMAND = (
    "-E",
    "-s",
    "-m",
    "pytest",
    "tests",
    "-q",
    "-rs",
    "-m",
    "not hardware",
    "-p",
    "no:cacheprovider",
)

ENTRY_POINTS = ("powers-tool", "powers-tool-webui", "powers-tool-webui-launcher")

REQUIRED_COMMANDS = {
    "python-metadata",
    "git-version",
    "uv-version",
    "node-version",
    "npm-version",
    "pyinstaller-version",
    "tkinter-check",
    "uv-lock-check",
    "pytest-full-no-hardware",
    "build-distributions",
    "build-windows-bundle",
    "npm-ci",
    "npm-check",
    "npm-dist-win",
    "inspect-distribution",
    "inspect-windows-bundle",
    "export-locked-runtime",
    "create-wheel-environment",
    "wheel-locked-dependencies",
    "install-final-wheel",
    "inspect-wheel-install",
    "create-sdist-environment",
    "sdist-locked-dependencies",
    "install-final-sdist",
    "inspect-sdist-install",
    "packaged-cli-version",
    "packaged-cli-help",
    "packaged-cli-user-guide",
    "packaged-cli-manifest",
    "packaged-cli-simulate",
    "packaged-webui-launcher-version",
    "preflight-cli-all-smoke",
    "preflight-cli-deep-representatives",
    "live-cli-plan-only",
    "git-diff-check",
} | {
    f"{kind}-{entry}-{option}"
    for kind in ("wheel", "sdist")
    for entry in ENTRY_POINTS
    for option in ("version", "help")
}


def required_checks(version):
    payloads = release_names(version)[:-1]
    return {
        "artifact_checks": {
            "versioned release folder contents",
            "checksum artifact coverage",
            "checksums UTF-8 without BOM",
            "distribution metadata",
            "windows bundle layout",
            *(f"SHA-256 {name}" for name in payloads),
        },
        "install_checks": {
            f"{kind} package identity, contents, and bundled Help"
            for kind in ("wheel", "sdist")
        },
        "entry_point_checks": {
            f"{kind} {entry} --{option}"
            for kind in ("wheel", "sdist")
            for entry in ENTRY_POINTS
            for option in ("version", "help")
        },
        "standalone_checks": {
            "CLI --version",
            "CLI --help",
            "CLI User Guide",
            "Manifest",
            "SIM identify",
            "WebUI --version",
            "Worker simulate",
            "Desktop Host",
        },
    }


INSTALL_CHECK = """
import sys
import importlib.metadata as metadata
from pathlib import Path
from unittest.mock import patch

import powers_tool_cli
import powers_tool_cli.cli as cli
import powers_tool_core
import powers_tool_webui

expected_version = sys.argv[1]
assert metadata.version("powers-tool") == expected_version
assert powers_tool_core.__version__ == expected_version
assert powers_tool_cli.__version__ == expected_version
assert powers_tool_webui.__version__ == expected_version

environment = Path(sys.prefix).resolve()
package_directories = {
    "powers_tool_cli": Path(powers_tool_cli.__file__).resolve().parent,
    "powers_tool_core": Path(powers_tool_core.__file__).resolve().parent,
    "powers_tool_webui": Path(powers_tool_webui.__file__).resolve().parent,
}
for package_name, package_directory in package_directories.items():
    assert package_directory.is_relative_to(environment), (
        package_name,
        package_directory,
        environment,
    )

cli_help = package_directories["powers_tool_cli"].joinpath("help")
for filename in (
    "cli.html",
    "cli.zh-TW.html",
    "supported-models.html",
    "supported-models.zh-TW.html",
    "help.css",
):
    assert cli_help.joinpath(filename).is_file(), filename

webui_static = package_directories["powers_tool_webui"].joinpath("static")
for filename in ("index.html", "styles.css", "app.js"):
    assert webui_static.joinpath(filename).is_file(), filename
webui_help = webui_static.joinpath("help")
for filename in (
    "webui.html",
    "webui.zh-TW.html",
    "supported-models.html",
    "supported-models.zh-TW.html",
    "help.css",
):
    assert webui_help.joinpath(filename).is_file(), filename

opened = []


def capture_open(uri):
    opened.append(uri)
    return True


with patch("webbrowser.open", capture_open):
    assert cli.main(["user-guide"]) == 0
expected_uri = cli_help.joinpath("cli.html").resolve().as_uri()
assert opened == [expected_uri], opened
assert opened[0].startswith("file:")
"""


def installed_smoke(kind, artifact, environment, version, requirements, invoke, checks):
    """Install one artifact into a fresh environment with locked dependencies."""
    invoke(
        f"create-{kind}-environment",
        "uv",
        "venv",
        environment,
        "--python",
        sys.executable,
        cwd=environment.parent,
    )
    python = environment / "Scripts" / "python.exe"
    require(python.is_file(), f"Missing installed environment Python: {python}")
    invoke(
        f"{kind}-locked-dependencies",
        "uv",
        "pip",
        "sync",
        "--require-hashes",
        "--python",
        python,
        "--link-mode",
        "copy",
        requirements,
        cwd=environment.parent,
    )
    invoke(
        f"install-final-{kind}",
        "uv",
        "pip",
        "install",
        "--no-deps",
        "--python",
        python,
        "--link-mode",
        "copy",
        artifact,
        cwd=environment.parent,
    )
    invoke(
        f"inspect-{kind}-install",
        python,
        "-I",
        "-c",
        INSTALL_CHECK,
        version,
        cwd=environment.parent,
        python=True,
    )
    checks["install_checks"].append(
        {
            "name": f"{kind} package identity, contents, and bundled Help",
            "passed": True,
            "detail": (
                f"Installed final {kind} with locked dependencies and verified "
                "package metadata, imports, load location, and runtime assets"
            ),
        }
    )
    scripts = environment / "Scripts"
    for entry in ENTRY_POINTS:
        executable = scripts / f"{entry}.exe"
        require(executable.is_file(), f"Missing installed entry point: {executable}")
        version_output = invoke(
            f"{kind}-{entry}-version",
            executable,
            "--version",
            cwd=environment.parent,
            timeout=30,
        ).strip()
        passed = version_output == f"{entry} {version}"
        checks["entry_point_checks"].append(
            {
                "name": f"{kind} {entry} --version",
                "passed": passed,
                "detail": version_output,
            }
        )
        require(passed, f"Installed entry point version mismatch: {entry}")
        help_output = invoke(
            f"{kind}-{entry}-help",
            executable,
            "--help",
            cwd=environment.parent,
            timeout=30,
        )
        passed = (
            bool(help_output.strip())
            and re.search(r"(?im)^usage:\s*", help_output) is not None
            and entry in help_output
        )
        checks["entry_point_checks"].append(
            {
                "name": f"{kind} {entry} --help",
                "passed": passed,
                "detail": f"Non-empty usage output for {entry}",
            }
        )
        require(passed, f"Installed entry point Help mismatch: {entry}")


def acceptance(output_root, requested_version=None):
    # Early source/output rejection keeps the previous behavior: no run
    # directory and no report are created for a dirty tree or an output
    # root outside .tmp_tests.
    try:
        commit = clean_head()
    except FileNotFoundError as exc:
        raise RuntimeError("Git is required") from exc
    root = output_path(output_root, TMP, allow_base=True)
    root.mkdir(parents=True, exist_ok=True)
    while True:
        work = root / f"r_{uuid4().hex[:8]}"
        try:
            work.mkdir(parents=False, exist_ok=False)
            break
        except FileExistsError:
            continue
    (work / "uv-cache").mkdir()
    invoke = Runner(work)
    invoke.env["UV_CACHE_DIR"] = str(work / "uv-cache")

    try:
        metadata = project()
        project_version = metadata.get("version")
        distribution_name = metadata.get("name")
    except Exception:
        project_version = None
        distribution_name = None
    branch = git("branch", "--show-current") or "detached"
    checks = {
        "artifact_checks": [],
        "install_checks": [],
        "entry_point_checks": [],
        "standalone_checks": [],
    }
    report = {
        "schema_version": 1,
        "kind": "powers-tool-release-acceptance",
        "ok": False,
        "acceptance_mode": "committed-clean-head",
        "full_acceptance_completed": False,
        "source_commit": commit,
        "source_branch": branch,
        "project_version": project_version,
        "distribution_name": distribution_name,
        "python": {
            "requested_interpreter": ".venv\\Scripts\\python.exe",
            "resolved_interpreter": None,
            "actual_version": None,
            "actual_major": None,
            "actual_minor": None,
        },
        "initial_worktree_status": [],
        "final_worktree_status": [],
        "commands": invoke.commands,
        "build_artifacts": [],
        "artifact_checks": checks["artifact_checks"],
        "install_checks": checks["install_checks"],
        "entry_point_checks": checks["entry_point_checks"],
        "standalone_checks": checks["standalone_checks"],
        "failed_step": None,
        "failure_message": None,
        "hardware_touched": False,
        "support_metadata_changed": False,
        "evidence_changed": False,
        "repository_renamed": False,
        "stages": [
            {
                "name": name,
                "status": "NOT RUN",
                "exit_code": None,
                "duration_seconds": None,
            }
            for name in STAGES
        ],
        "pytest": {
            "command": (
                "python "
                + " ".join(FULL_TEST_COMMAND)
                + " --basetemp <run>/pytest-no-hardware"
            ),
            "status": "NOT RUN",
            "exit_code": None,
            "duration_seconds": None,
        },
        "artifact_hashes": None,
    }
    version = project_version
    directory = None
    extracted = None
    hashes = None

    def run_stage(name, operation):
        item = next(item for item in report["stages"] if item["name"] == name)
        started = time.monotonic()
        try:
            result = operation()
        except Exception as exc:
            item.update(status="FAIL", exit_code=1)
            report["failed_step"] = name
            report["failure_message"] = str(exc)
            print(
                f"Powers Tool release acceptance failed during {name}: {exc}",
                file=sys.stderr,
            )
            raise
        else:
            item.update(status="PASS", exit_code=0)
            return result
        finally:
            item["duration_seconds"] = round(time.monotonic() - started, 3)

    def git_source():
        locked = clean_head()
        require(locked == commit, "HEAD changed before release acceptance started")
        report["initial_worktree_status"] = worktree_status()
        require(not report["initial_worktree_status"], "Source worktree is not clean")
        return locked

    def tools():
        windows()
        require_project_python()
        code = (
            "import sys; print(sys.version_info.major); "
            "print(sys.version_info.minor); print(sys.version); "
            "print(sys.executable)"
        )
        output = invoke(
            "python-metadata",
            sys.executable,
            "-c",
            code,
            cwd=work,
            python=True,
        )
        lines = output.splitlines()
        require(len(lines) >= 4, "The project interpreter returned invalid metadata")
        major, minor = int(lines[0]), int(lines[1])
        require(
            major == 3 and minor >= 10,
            f"The project interpreter does not satisfy Python >=3.10: {lines[2]}",
        )
        invoke.python_version = lines[2]
        report["python"].update(
            resolved_interpreter=str(Path(lines[3]).resolve()),
            actual_version=lines[2],
            actual_major=major,
            actual_minor=minor,
        )
        invoke("git-version", "git", "--version", cwd=work)
        invoke("uv-version", "uv", "--version", cwd=work)
        invoke("node-version", "node", "--version", cwd=work)
        invoke("npm-version", *npm_command("--version"), cwd=work)
        invoke(
            "pyinstaller-version",
            sys.executable,
            "-m",
            "PyInstaller",
            "--version",
            cwd=work,
            python=True,
        )
        try:
            invoke(
                "tkinter-check",
                sys.executable,
                "-c",
                TK_PROBE,
                cwd=work,
                python=True,
            )
        except CommandError as exc:
            raise RuntimeError(
                "Release acceptance requires a working Tcl/Tk runtime"
            ) from exc
        try:
            invoke(
                "uv-lock-check",
                "uv",
                "sync",
                "--check",
                "--locked",
                "--all-extras",
                "--python",
                sys.executable,
                cwd=ROOT,
            )
        except CommandError:
            print(
                "Synchronize the project environment: "
                "uv sync --all-extras --locked --link-mode=copy",
                file=sys.stderr,
            )
            raise

    def versions():
        nonlocal version
        version = check_versions(ROOT, requested_version)
        report["project_version"] = version
        report["distribution_name"] = "powers-tool"
        return version

    def tests():
        # Fixed formal gate: the complete no-hardware suite, once, in order.
        # No earlier result is consulted and no subset is substituted.
        report["pytest"]["status"] = "FAIL"
        started = time.monotonic()
        try:
            invoke(
                "pytest-full-no-hardware",
                sys.executable,
                *FULL_TEST_COMMAND,
                "--basetemp",
                work / "pytest-no-hardware",
                cwd=ROOT,
                python=True,
            )
        finally:
            record = invoke.commands[-1]
            report["pytest"].update(
                exit_code=record["exit_code"],
                duration_seconds=round(time.monotonic() - started, 3),
            )
        require(clean_head() == commit, "Test source changed during the full suite")
        report["pytest"]["status"] = "PASS"

    def build():
        source = snapshot(work / "source", commit=commit)
        return build_release(
            work / "artifacts" / "release",
            version,
            source_root=source,
            invoke=invoke,
        )

    def layout():
        nonlocal hashes, extracted
        hashes = verify_assets(directory, version)
        report["artifact_hashes"] = hashes
        report["build_artifacts"] = [
            f"artifacts/release/{version}/{name}" for name in release_names(version)
        ]
        checks["artifact_checks"].append(
            {
                "name": "versioned release folder contents",
                "passed": True,
                "detail": ", ".join(sorted(release_names(version))),
            }
        )
        for name in release_names(version)[:-1]:
            checks["artifact_checks"].append(
                {"name": f"SHA-256 {name}", "passed": True, "detail": hashes[name]}
            )
        checks["artifact_checks"].append(
            {
                "name": "checksum artifact coverage",
                "passed": True,
                "detail": ", ".join(release_names(version)[:-1]),
            }
        )
        checks["artifact_checks"].append(
            {
                "name": "checksums UTF-8 without BOM",
                "passed": True,
                "detail": "checksums.txt lists only the three payloads",
            }
        )
        check_distribution_metadata(directory, version)
        checks["artifact_checks"].append(
            {
                "name": "distribution metadata",
                "passed": True,
                "detail": "wheel/sdist metadata, entry points, and contents",
            }
        )
        invoke(
            "inspect-distribution",
            sys.executable,
            ROOT / "tests" / "packaging" / "inspect_distribution.py",
            "--expected-version",
            version,
            directory,
            cwd=ROOT,
            python=True,
        )
        extracted = extract_windows_zip(
            directory / release_names(version)[0], work / "windows-bundle", version
        )
        invoke(
            "inspect-windows-bundle",
            sys.executable,
            ROOT / "tests" / "packaging" / "inspect_windows_bundle.py",
            "--expected-version",
            version,
            "--desktop-root",
            extracted,
            cwd=ROOT,
            python=True,
        )
        checks["artifact_checks"].append(
            {
                "name": "windows bundle layout",
                "passed": True,
                "detail": "single version root, shared _internal, Help, and licenses",
            }
        )

    def install(kind):
        if kind == "wheel":
            invoke(
                "export-locked-runtime",
                "uv",
                "export",
                "--locked",
                "--extra",
                "all",
                "--no-dev",
                "--no-emit-project",
                "--format",
                "requirements-txt",
                "--output-file",
                work / "requirements.txt",
                cwd=ROOT,
            )
        artifact = directory / release_names(version)[1 if kind == "wheel" else 2]
        (work / "envs").mkdir(parents=True, exist_ok=True)
        installed_smoke(
            kind,
            artifact,
            work / "envs" / kind,
            version,
            work / "requirements.txt",
            invoke,
            checks,
        )

    def packaged_smoke():
        smoke(
            extracted,
            work / "runtime",
            version,
            invoke,
            invoke.env,
            checks=checks["standalone_checks"],
        )

    def preflight():
        preflight_root = ROOT / ".tmp_tests" / "cli_preflight" / work.name
        invoke(
            "preflight-cli-all-smoke",
            *powershell(
                "preflight-cli.ps1",
                "-Target",
                "all",
                "-Suite",
                "smoke",
                "-OutputRoot",
                preflight_root,
            ),
            cwd=ROOT,
        )
        invoke(
            "preflight-cli-deep-representatives",
            *powershell(
                "preflight-cli.ps1",
                "-Target",
                "all",
                "-Suite",
                "deep",
                "-OutputRoot",
                preflight_root,
            ),
            cwd=ROOT,
        )
        invoke(
            "live-cli-plan-only",
            *powershell(
                "live-cli-check.ps1",
                "-Target",
                "keysight-e36312a",
                "-Connection",
                "USB",
                "-Resource",
                "SIM::E36312A",
                "-Suite",
                "readonly",
                "-PlanOnly",
                "-SkipExternalPreflight",
            ),
            cwd=ROOT,
        )

    def unchanged():
        invoke("git-diff-check", "git", "-C", ROOT, "diff", "--check", cwd=ROOT)
        require(clean_head() == commit, "HEAD changed during release acceptance")
        report["final_worktree_status"] = worktree_status()
        require(
            not report["final_worktree_status"],
            "Acceptance commands changed tracked or untracked source paths",
        )
        verify_assets(directory, version, accepted_hashes=hashes)

    def handoff():
        require(report["pytest"]["status"] == "PASS", "Full pytest did not pass")
        require(
            report["build_artifacts"]
            == [f"artifacts/release/{version}/{name}" for name in release_names(version)],
            "Report artifact paths do not match this run",
        )
        for field, names in required_checks(version).items():
            recorded = {check["name"] for check in checks[field] if check["passed"]}
            require(names <= recorded, f"Incomplete {field}")
        verify_assets(directory, version, accepted_hashes=hashes)

    try:
        run_stage("git-source", git_source)
        run_stage("required-tools", tools)
        run_stage("versions", versions)
        run_stage("tests", tests)
        directory = run_stage("build-release", build)
        run_stage("release-layout", layout)
        run_stage("wheel-install", lambda: install("wheel"))
        run_stage("sdist-install", lambda: install("sdist"))
        run_stage("packaged-smoke", packaged_smoke)
        run_stage("preflight", preflight)
        run_stage("source-unchanged", unchanged)
        run_stage("report-handoff", handoff)
        report["ok"] = True
        report["full_acceptance_completed"] = True
    except Exception:
        pass  # The failed stage is recorded above; later stages stay NOT RUN.
    finally:
        (work / "report.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n"
        )
        summary = [
            "# Powers Tool Release Acceptance",
            "",
            f"Result: **{'passed' if report['ok'] else 'failed'}**",
            "",
            "- Acceptance mode: `committed-clean-head`",
            "- Full acceptance completed: "
            f"`{str(report['full_acceptance_completed']).lower()}`",
            f"- Source branch: `{report['source_branch']}`",
            f"- Source commit: `{report['source_commit']}`",
            f"- Distribution: `{report['distribution_name']}` {report['project_version']}",
            f"- Python: `{report['python']['actual_version'] or 'unavailable'}`",
            f"- Full no-hardware pytest: `{report['pytest']['status']}`",
            "- Hardware touched: `false`",
            "",
            "## Stages",
            "",
            "| Stage | Status | Duration seconds |",
            "| --- | --- | ---: |",
            *(
                f"| `{item['name']}` | {item['status']} | "
                f"{item['duration_seconds']} |"
                for item in report["stages"]
            ),
            "",
            "## Artifacts",
            "",
            *(
                f"- `{name}`: `{digest}`"
                for name, digest in (report["artifact_hashes"] or {}).items()
            ),
            "",
            "## Commands",
            "",
            "| Command | Exit code | Duration ms |",
            "| --- | ---: | ---: |",
            *(
                f"| `{command['name']}` | {command['exit_code']} | "
                f"{command['duration_ms']} |"
                for command in invoke.commands
            ),
        ]
        if not report["ok"]:
            summary.extend(
                [
                    "",
                    f"Failed step: `{report['failed_step']}`",
                    f"Failure: {report['failure_message']}",
                ]
            )
        (work / "summary.md").write_text(
            "\n".join(summary) + "\n", encoding="utf-8", newline="\n"
        )
        print(f"Acceptance report: {work / 'report.json'}")
    require(
        report["ok"],
        f"Release acceptance failed during {report['failed_step']}: "
        f"{report['failure_message']}",
    )
    print(f"release acceptance passed: {version}")
    return work


def _is_number(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def _is_exact_full_command(record):
    """The recorded full-suite command must be the fixed sequence exactly.

    Only two parts may vary: the interpreter path and this run's
    ``--basetemp <run>/pytest-no-hardware`` directory, both recorded
    separately by the runner so paths containing spaces stay
    unambiguous. The recorded command must equal the interpreter, the
    fixed sequence and ``--basetemp <recorded basetemp>`` exactly, and
    the basetemp must end in the ``r_<8 hex>`` run folder acceptance
    creates. Extra selection arguments such as ``-k`` or ``--ignore``
    anywhere -- including hidden inside the basetemp segment -- therefore
    break the exact match.
    """
    command = record.get("command")
    interpreter = record.get("interpreter")
    basetemp = record.get("basetemp")
    if (
        not isinstance(command, str)
        or not isinstance(interpreter, str)
        or not isinstance(basetemp, str)
        or not basetemp
    ):
        return False
    basename = re.split(r"[/\\]", interpreter)[-1]
    if not re.fullmatch(r"python(\d+(\.\d+)?)?(\.exe)?", basename, re.IGNORECASE):
        return False
    if not re.search(
        r"(?:^|[/\\])r_[0-9a-f]{8}[/\\]pytest-no-hardware$", basetemp
    ):
        return False
    expected = (
        interpreter
        + " "
        + " ".join(FULL_TEST_COMMAND)
        + " --basetemp "
        + basetemp
    )
    return command == expected


def validate_report(report, version, commit):
    """Strictly validate a successful schema v1 acceptance report.

    Types are checked exactly (JSON true is not schema 1, 1 is not a
    boolean success, a missing failure field is not a null one), and
    the fixed full-suite run must be recorded exactly once with its
    exact command, passing result and duration. This restores the
    baseline workflow checks the shared Python handoff replaced.
    """
    require(isinstance(report, dict), "Invalid acceptance report object")
    require(
        type(report.get("schema_version")) is int
        and report["schema_version"] == 1,
        "Unsupported report schema",
    )
    require(
        report.get("ok") is True
        and report.get("full_acceptance_completed") is True,
        "Full acceptance did not succeed",
    )
    require(
        report.get("kind") == "powers-tool-release-acceptance"
        and report.get("acceptance_mode") == "committed-clean-head"
        and report.get("distribution_name") == "powers-tool"
        and report.get("project_version") == version
        and report.get("source_commit") == commit
        and isinstance(report.get("source_branch"), str)
        and bool(report["source_branch"]),
        "Acceptance report does not pass for this version and commit",
    )
    for field in ("initial_worktree_status", "final_worktree_status"):
        require(report.get(field) == [], f"Missing or dirty {field}")
    for field in ("failed_step", "failure_message"):
        require(
            field in report and report[field] is None,
            f"Acceptance failure field missing or set: {field}",
        )
    require(
        report.get("hardware_touched") is False
        and report.get("support_metadata_changed") is False
        and report.get("evidence_changed") is False
        and report.get("repository_renamed") is False,
        "Acceptance report records a forbidden side effect",
    )
    python = report.get("python")
    require(
        isinstance(python, dict)
        and isinstance(python.get("actual_version"), str)
        and bool(python["actual_version"])
        and type(python.get("actual_major")) is int
        and type(python.get("actual_minor")) is int,
        "Acceptance report Python metadata missing or invalid",
    )
    stages = report.get("stages")
    require(
        isinstance(stages, list)
        and all(isinstance(item, dict) for item in stages)
        and [(item.get("name"), item.get("status")) for item in stages]
        == [(name, "PASS") for name in STAGES[:-1]]
        + [("draft-release", "NOT RUN")],
        "Acceptance stages incomplete",
    )
    require(
        all(
            type(item.get("exit_code")) is int
            and item["exit_code"] == 0
            and _is_number(item.get("duration_seconds"))
            for item in stages[:-1]
        )
        and stages[-1].get("exit_code") is None
        and stages[-1].get("duration_seconds") is None,
        "Acceptance stage exit codes or durations invalid",
    )
    pytest_result = report.get("pytest")
    expected_pytest_command = (
        "python "
        + " ".join(FULL_TEST_COMMAND)
        + " --basetemp <run>/pytest-no-hardware"
    )
    require(
        isinstance(pytest_result, dict)
        and pytest_result.get("command") == expected_pytest_command
        and pytest_result.get("status") == "PASS"
        and type(pytest_result.get("exit_code")) is int
        and pytest_result["exit_code"] == 0
        and _is_number(pytest_result.get("duration_seconds")),
        "Acceptance report does not record exactly the fixed full test run",
    )
    commands = report.get("commands")
    require(
        isinstance(commands, list)
        and commands
        and all(
            isinstance(command, dict)
            and isinstance(command.get("name"), str)
            and type(command.get("exit_code")) is int
            and command["exit_code"] == 0
            and _is_number(command.get("duration_ms"))
            for command in commands
        )
        and REQUIRED_COMMANDS <= {command["name"] for command in commands},
        "Incomplete or invalid acceptance commands",
    )
    full_runs = [
        command for command in commands if command["name"] == "pytest-full-no-hardware"
    ]
    require(
        len(full_runs) == 1 and _is_exact_full_command(full_runs[0]),
        "Acceptance commands must record exactly one fixed full test run",
    )
    for field, names in required_checks(version).items():
        recorded = report.get(field)
        require(
            isinstance(recorded, list)
            and recorded
            and all(
                isinstance(check, dict) and check.get("passed") is True
                for check in recorded
            )
            and names <= {check.get("name") for check in recorded},
            f"Incomplete {field}",
        )
    require(
        report.get("build_artifacts")
        == [f"artifacts/release/{version}/{name}" for name in release_names(version)],
        "Report artifact paths do not match this run",
    )
    hashes = report.get("artifact_hashes")
    require(
        isinstance(hashes, dict)
        and set(hashes) == set(release_names(version))
        and all(
            isinstance(digest, str)
            and re.fullmatch(r"[0-9a-f]{64}", digest)
            for digest in hashes.values()
        ),
        "Missing or invalid accepted artifact hashes",
    )
    return hashes


def verify_accepted(directory, report_path, version, commit):
    report_path = Path(report_path)
    require(
        (report_path.parent / "summary.md").is_file(),
        "Missing acceptance summary",
    )
    report = json.loads(report_path.read_text(encoding="utf-8"))
    hashes = validate_report(report, version, commit)
    return verify_assets(Path(directory), version, accepted_hashes=hashes)


def stage(output_root, destination, version, commit):
    """Copy only the original artifacts of the single passed acceptance run.

    Files land in a temporary sibling directory first and are
    re-verified there; the destination appears only through one
    rename of the complete set, so a copy failure leaves no partial
    destination and the same destination can be retried.
    """
    root = output_path(output_root, TMP, allow_base=True)
    reports = list(root.glob("*/report.json"))
    require(len(reports) == 1, "Expected exactly one acceptance run report")
    report_path = output_path(reports[0], TMP)
    require(
        (report_path.parent / "summary.md").is_file(),
        "Missing acceptance summary",
    )
    report = json.loads(report_path.read_text(encoding="utf-8"))
    hashes = validate_report(report, version, commit)
    require(git("rev-parse", "HEAD") == commit, "Checkout commit mismatch")
    source = output_path(
        report_path.parent / "artifacts" / "release" / version, TMP
    )
    verify_assets(source, version, accepted_hashes=hashes)
    destination = output_path(destination)
    require(
        not destination.exists() and not linked(destination),
        f"Stage destination already exists; refusing to overwrite: {destination}",
    )
    destination.parent.mkdir(parents=True, exist_ok=True)
    require(
        not linked(destination.parent),
        f"Linked stage destination parent: {destination.parent}",
    )
    staging = destination.parent / f".{destination.name}.stage-{uuid4().hex[:8]}"
    require(
        not staging.exists() and not linked(staging),
        f"Stage temporary path already exists: {staging}",
    )
    staging.mkdir(parents=False, exist_ok=False)
    try:
        for name in release_names(version):
            shutil.copy2(source / name, staging / name)
        verify_assets(staging, version, accepted_hashes=hashes)
        require(
            not destination.exists() and not linked(destination),
            f"Stage destination already exists; refusing to overwrite: {destination}",
        )
        os.rename(staging, destination)
    except BaseException:
        # Remove only the temporary directory created above; its name
        # and parent were just validated and it is not a link.
        if staging.is_dir() and not linked(staging):
            shutil.rmtree(staging, ignore_errors=True)
        raise
    verify_assets(destination, version, accepted_hashes=hashes)
    return destination


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    p = commands.add_parser("bundle", help="Build the shared Windows onedir bundle")
    p.add_argument("--dist-path", default="dist", type=Path)

    commands.add_parser("desktop", help="Build the Electron Desktop directory")

    p = commands.add_parser("release", help="Build the ordinary release artifacts")
    p.add_argument("--release-root", default="release", type=Path)
    p.add_argument("--version")

    p = commands.add_parser("acceptance", help="Run formal release acceptance")
    p.add_argument(
        "--output-root", default=".tmp_tests/release_acceptance", type=Path
    )
    p.add_argument("--version")

    p = commands.add_parser("stage", help="Stage accepted artifacts for upload")
    p.add_argument("--output-root", required=True, type=Path)
    p.add_argument("--destination", required=True, type=Path)
    p.add_argument("--version", required=True)
    p.add_argument("--commit", required=True)

    p = commands.add_parser("verify-assets", help="Verify release artifact hashes")
    p.add_argument("--directory", required=True, type=Path)
    p.add_argument("--version", required=True)
    p.add_argument("--report", type=Path)
    p.add_argument("--commit")

    args = parser.parse_args(argv)
    if args.command == "bundle":
        windows()
        require_project_python()
        build_bundle(args.dist_path)
    elif args.command == "desktop":
        windows()
        require_project_python()
        build_desktop()
    elif args.command == "release":
        windows()
        require_project_python()
        build_release(args.release_root, args.version)
    elif args.command == "acceptance":
        acceptance(args.output_root, args.version)
    elif args.command == "stage":
        stage(args.output_root, args.destination, args.version, args.commit)
    elif args.report:
        require(args.commit, "A report requires an expected commit")
        verify_accepted(args.directory, args.report, args.version, args.commit)
    else:
        require(not args.commit, "A commit requires an acceptance report")
        verify_assets(args.directory, args.version)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except CommandError as exc:
        print(f"Release tooling failed: {exc}", file=sys.stderr)
        raise SystemExit(exc.exit_code)
    except Exception as exc:
        print(f"Release tooling failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
