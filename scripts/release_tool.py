"""Build, accept and transfer Powers release artifacts without hardware."""

from __future__ import annotations

import argparse
import configparser
import email
import json
import os
import platform
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
import re
import zipfile
from uuid import uuid4
from pathlib import Path

from desktop_bundle_smoke import smoke
from release_artifacts import (
    create_windows_zip, extract_windows_zip, linked, release_names,
    verify_assets, write_checksums,
)
from release_test_evidence import select_evidence, valid_evidence

ROOT = Path(__file__).resolve().parents[1]
TMP = ROOT / ".tmp_tests"
STEPS = ("git-source", "required-tools", "versions", "tests", "build-release",
         "release-layout", "wheel-install", "sdist-install", "preflight",
         "source-unchanged")


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def relative(path):
    return path.relative_to(ROOT).as_posix()


def output_path(value, base=None, *, allow_base=False):
    base = ROOT if base is None else base
    path = Path(os.path.abspath(ROOT / value))
    base = Path(os.path.abspath(base))
    require(not path.is_relative_to(ROOT / "Local"), "Local is not a release output directory")
    require(path.is_relative_to(base) and (allow_base or path != base),
            "Release acceptance output must stay under the repository .tmp_tests directory"
            if base == TMP else "Output must stay within its permitted root")
    for parent in (path, *path.parents):
        require(not linked(parent), "Linked output paths are not allowed")
        if parent == ROOT:
            break
    resolved = path.resolve()
    require(resolved.is_relative_to(base.resolve()) and resolved.is_relative_to(ROOT.resolve()),
            "Output path escapes root")
    return path


def clean_env():
    env = os.environ.copy()
    for key in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV", "UV_INTERNAL__PYTHONHOME",
                "UV_PROJECT_ENVIRONMENT", "POWERS_RELEASE_CI_TOKEN", "GH_TOKEN",
                "GITHUB_TOKEN", "PYTEST_ADDOPTS", "PYTEST_PLUGINS"):
        env.pop(key, None)
    env.update(PYTHONNOUSERSITE="1", PYTHONUTF8="1")
    return env


class Runner:
    def __init__(self, logs=None):
        self.logs = logs
        self.commands = []
        self.env = clean_env()

    def __call__(self, name, *args, cwd=ROOT, timeout=1800):
        argv = [str(arg) for arg in args]
        started = time.monotonic()
        print(f"[start] {name}", flush=True)
        result = None
        timed_out = False
        stdout = stderr = ""
        try:
            result = subprocess.run(
                argv, cwd=cwd, env=self.env, capture_output=True,
                encoding="utf-8", errors="replace", timeout=timeout,
            )
            stdout, stderr = result.stdout, result.stderr
        except subprocess.TimeoutExpired as exc:
            timed_out = True
            stdout = (exc.stdout or b"").decode("utf-8", errors="replace")
            stderr = (exc.stderr or b"").decode("utf-8", errors="replace")
        finally:
            code = result.returncode if result is not None else -1
            success = code == 0 and not timed_out
            out_path = err_path = None
            if self.logs is not None:
                out_path = self.logs / f"{name}.stdout.txt"
                err_path = self.logs / f"{name}.stderr.txt"
                out_path.write_text(stdout, encoding="utf-8")
                err_path.write_text(stderr, encoding="utf-8")
            else:
                if stdout:
                    print(stdout, end="")
                if stderr:
                    print(stderr, end="", file=sys.stderr)
            # Public evidence carries relative log references, not local argv
            # or environment values. Detailed output stays in the run directory.
            self.commands.append({
                "name": name, "command": Path(argv[0]).name,
                "arguments": [arg if not Path(arg).is_absolute() else
                              (relative(Path(arg)) if Path(arg).is_relative_to(ROOT)
                               else Path(arg).name) for arg in argv[1:]],
                "exit_code": code, "duration_seconds": round(time.monotonic() - started, 3),
                "duration_ms": round((time.monotonic() - started) * 1000),
                "working_directory": relative(Path(cwd)) if Path(cwd).is_relative_to(ROOT) else ".",
                "interpreter": ".venv/Scripts/python.exe" if argv[0] == sys.executable else "",
                "python_version": sys.version if argv[0] == sys.executable else None,
                "output_tail": "",
                "stdout": relative(out_path) if out_path else None,
                "stderr": relative(err_path) if err_path else None,
                "stdout_text": None, "stderr_text": None, "success": success,
                "timed_out": timed_out, "error": None if success else "Command failed",
            })
        if not success:
            print(f"[failed] {name} (exit {code})", file=sys.stderr, flush=True)
        require(success, f"{name} failed (exit {code})")
        print(f"[passed] {name}", flush=True)
        return stdout


def git(*args):
    return subprocess.check_output(
        ["git", "-C", str(ROOT), *args], env=clean_env(), encoding="utf-8"
    ).strip()


def clean_head():
    require(not git("status", "--porcelain", "--untracked-files=all"),
            "Release acceptance requires a clean source worktree")
    flags = git("ls-files", "-v").splitlines()
    require(not any(line[:1] == "S" or line[:1].islower() for line in flags),
            "Hidden tracked-file changes are not allowed")
    return git("rev-parse", "HEAD")


def project(root=None):
    root = ROOT if root is None else root
    try:
        import tomllib
    except ImportError:  # Python 3.10 development environment (build depends on tomli).
        import tomli as tomllib
    return tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]


def version_of(root=None, requested=None, *, desktop=True):
    root = ROOT if root is None else root
    metadata = project(root)
    version = metadata["version"]
    release_names(version)
    require(metadata["name"] == "powers-tool", "Unexpected distribution name")
    require(not requested or requested == version,
            f"Release {requested} does not match package version {version}")
    if desktop:
        package = json.loads((root / "desktop/package.json").read_text(encoding="utf-8"))
        lock = json.loads((root / "desktop/package-lock.json").read_text(encoding="utf-8"))
        require(package["version"] == lock["version"] == lock["packages"][""]["version"]
                == version, "Python / Electron / lock version mismatch")
    return version


def windows():
    require(os.name == "nt" and struct.calcsize("P") == 8
            and platform.machine().lower() in {"amd64", "x86_64"},
            "Windows x64 build environment required")


def powershell(script, *args):
    return ("powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
            "-File", ROOT / "scripts" / script, *args)


def check_distribution_metadata(directory, version, root=None):
    # Only build/packaging needs packaging; Draft verification runs without it.
    from packaging.markers import Marker
    from packaging.requirements import Requirement
    from packaging.utils import canonicalize_name

    metadata = project(root)
    extras = metadata.get("optional-dependencies", {})
    expected_requirements = {Requirement(raw) for raw in metadata.get("dependencies", [])}
    for extra, dependencies in extras.items():
        for raw in dependencies:
            requirement = Requirement(raw)
            marker = f'extra == "{canonicalize_name(extra)}"'
            if requirement.marker:
                marker = f"({requirement.marker}) and {marker}"
            requirement.marker = Marker(marker)
            expected_requirements.add(requirement)
    expected_extras = {canonicalize_name(extra) for extra in extras}
    _, wheel, sdist, _ = release_names(version)
    with zipfile.ZipFile(directory / wheel) as archive:
        prefix = f"powers_tool-{version}.dist-info/"
        wheel_metadata = email.message_from_bytes(archive.read(prefix + "METADATA"))
        entry_points = configparser.ConfigParser(interpolation=None)
        entry_points.read_string(archive.read(prefix + "entry_points.txt").decode("utf-8"))
        require(dict(entry_points["console_scripts"]) == metadata["scripts"],
                "Wheel entry points differ from project metadata")
        require(all(any(name.startswith(package + "/") for name in archive.namelist())
                    for package in ("powers_tool_core", "powers_tool_cli", "powers_tool_webui")),
                "Wheel is missing an import package")
    with tarfile.open(directory / sdist, "r:gz") as archive:
        member = archive.getmember(f"powers_tool-{version}/PKG-INFO")
        require(member.isfile(), "Invalid sdist metadata member")
        with archive.extractfile(member) as stream:
            sdist_metadata = email.message_from_binary_file(stream)
    for info in (wheel_metadata, sdist_metadata):
        require(info["Name"] == metadata["name"] and info["Version"] == version
                and info["Requires-Python"] == metadata["requires-python"],
                "Distribution metadata mismatch")
        require({Requirement(raw) for raw in info.get_all("Requires-Dist", [])}
                == expected_requirements, "Distribution dependency metadata mismatch")
        require({canonicalize_name(extra) for extra in info.get_all("Provides-Extra", [])}
                == expected_extras, "Distribution extra metadata mismatch")


def snapshot(destination):
    names = subprocess.check_output(
        ["git", "-C", str(ROOT), "ls-files", "-z"], env=clean_env()
    ).decode("utf-8").split("\0")
    for name in filter(None, names):
        source = ROOT / name
        require(source.resolve().is_relative_to(ROOT) and not linked(source),
                "Unsafe tracked source path")
        if not source.is_file():
            continue
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)


def prepare_snapshot_metadata(source, directory, version):
    """Expose the built wheel's metadata to PyInstaller, not setuptools egg-info."""
    src = source / "src"
    egg_info = src / "powers_tool.egg-info"
    if egg_info.exists():
        shutil.rmtree(egg_info)
    _, wheel, _, _ = release_names(version)
    prefix = f"powers_tool-{version}.dist-info/"
    with zipfile.ZipFile(directory / wheel) as archive:
        archive.extractall(src, members=[
            name for name in archive.namelist() if name.startswith(prefix)
        ])
    require((src / prefix / "METADATA").is_file(), "Missing snapshot wheel metadata")


def build(release_root, version=None, invoke=None):
    windows()
    invoke = invoke or Runner()
    version = version_of(requested=version)
    root = output_path(release_root, allow_base=True)
    root.mkdir(parents=True, exist_ok=True)
    destination = output_path(root / version)
    destination.mkdir(exist_ok=False)
    with tempfile.TemporaryDirectory(prefix=f".build-{version}-", dir=root) as temp:
        source = Path(temp) / "source"
        source.mkdir()
        snapshot(source)
        version_of(source, version)
        invoke("build_distributions", sys.executable, "-m", "build", source,
               "--outdir", destination)
        check_distribution_metadata(destination, version, source)
        prepare_snapshot_metadata(source, destination, version)
        invoke("build_desktop", *powershell("build_desktop.ps1", "-SourceRoot", source))
        invoke("inspect_shared_bundle", sys.executable,
               source / "tests/packaging/inspect_windows_bundle.py", "--expected-version",
               version, source / "dist/powers-tool")
        invoke("inspect_distribution", sys.executable,
               source / "tests/packaging/inspect_distribution.py", "--expected-version",
               version, destination)
        create_windows_zip(source / "dist/desktop/win-unpacked",
                           destination / release_names(version)[0], version)
        write_checksums(destination, version)
    print(f"release artifacts: {destination}")
    return destination


INSTALL_CHECK = """
import importlib.metadata as metadata
import sys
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


def record_check(target, name, detail="", *, passed=True):
    target.append({"name": name, "passed": passed, "detail": detail})


def installed_smoke(artifact, work, version, requirements, invoke, report=None):
    work.mkdir()
    kind = work.name
    venv = work / "venv"
    invoke(f"create-{kind}-environment", sys.executable, "-m", "venv", venv)
    python = venv / "Scripts/python.exe"
    invoke(f"{kind}-locked-dependencies", "uv", "pip", "sync", "--require-hashes",
           "--python", python, "--link-mode", "copy", requirements, cwd=work)
    invoke(f"install-final-{kind}", "uv", "pip", "install", "--no-deps", "--python",
           python, "--link-mode", "copy", artifact, cwd=work)
    invoke(f"inspect-{kind}-install", python, "-I", "-c", INSTALL_CHECK, version, cwd=work)
    if report is not None:
        record_check(report["install_checks"], f"{kind} package identity, contents, and bundled Help")
    for entry in ("powers-tool", "powers-tool-webui", "powers-tool-webui-launcher"):
        exe = venv / "Scripts" / f"{entry}.exe"
        require(exe.is_file(), "Missing installed entry point")
        output = invoke(f"{kind}-{entry}-version", exe, "--version", cwd=work, timeout=30)
        passed = output.strip() == f"{entry} {version}"
        if report is not None:
            record_check(report["entry_point_checks"], f"{entry} --version", kind, passed=passed)
        require(passed, "Installed version mismatch")
        output = invoke(f"{kind}-{entry}-help", exe, "--help", cwd=work, timeout=30)
        passed = bool(re.search(r"(?im)^usage:\s*", output) and entry in output)
        if report is not None:
            record_check(report["entry_point_checks"], f"{entry} --help", kind, passed=passed)
        require(passed, "Missing installed usage output")


def export_runtime(work, invoke):
    requirements = work / "requirements.txt"
    invoke("export_locked_runtime", "uv", "export", "--locked", "--extra", "all",
           "--no-dev", "--no-emit-project", "--format", "requirements-txt",
           "--output-file", requirements)
    return requirements


def inspect_runtime(bundle, work, version, invoke, *, basic=False, report=None, shared_bundle=None):
    invoke("inspect_pyinstaller", sys.executable, ROOT / "tests/packaging/inspect_pyinstaller.py",
           bundle / "powers-tool.exe", bundle / "powers-tool-webui-launcher.exe")
    if shared_bundle is not None or not (bundle / "Powers Tool.exe").exists():
        invoke("inspect_windows_bundle", sys.executable,
               ROOT / "tests/packaging/inspect_windows_bundle.py", "--expected-version",
               version, shared_bundle if shared_bundle is not None else bundle)
    smoke(bundle, work, version, invoke, invoke.env, basic=basic, report=report)


def smoke_release(directory, work, version, invoke, *, basic=False, report=None):
    hashes = verify_assets(directory, version)
    if report is not None:
        report["artifact_hashes"] = hashes
        report["build_artifacts"] = [
            f"artifacts/release/{version}/{name}" for name in release_names(version)
        ]
        for name in ("versioned release folder contents", "checksum artifact coverage",
                     "checksums UTF-8 without BOM",
                     *(f"SHA-256 {name}" for name in release_names(version)[:-1])):
            record_check(report["artifact_checks"], name)
    check_distribution_metadata(directory, version)
    invoke("inspect_final_distribution", sys.executable,
           ROOT / "tests/packaging/inspect_distribution.py", "--expected-version", version, directory)
    bundle = extract_windows_zip(directory / release_names(version)[0],
                                 work / "Windows 封裝測試", version)
    inspect_runtime(bundle, work / "runtime", version, invoke, basic=basic, report=report)
    return hashes


def new_run(output_root):
    root = output_path(output_root, TMP)
    root.mkdir(parents=True, exist_ok=True)
    run = root / ("r_" + uuid4().hex[:8])
    run.mkdir()
    return run


def acceptance(output_root, mode):
    # Preserve the existing clean-source guard before creating an output directory.
    commit = clean_head()
    work = new_run(output_root)
    invoke = Runner(work)
    report = {
        "schema_version": 1, "kind": "powers-tool-release-acceptance", "ok": False,
        "acceptance_mode": "committed-clean-head", "full_acceptance_completed": False,
        "source_commit": commit, "final_source_commit": None,
        "source_branch": git("branch", "--show-current") or "detached",
        "project_version": None, "distribution_name": "powers-tool",
        "python": {"requested_interpreter": ".venv/Scripts/python.exe",
                   "resolved_interpreter": None, "actual_version": None,
                   "actual_major": None, "actual_minor": None},
        "initial_worktree_status": [], "final_worktree_status": None,
        "commands": invoke.commands, "build_artifacts": [], "artifact_checks": [],
        "install_checks": [], "entry_point_checks": [], "standalone_checks": [],
        "failed_step": None, "failure_message": None, "hardware_touched": False,
        "support_metadata_changed": False, "evidence_changed": False, "repository_renamed": False,
        "test_mode": mode, "test_evidence": None, "artifact_hashes": None,
        "runtime_checks": dict.fromkeys(("cli", "launcher", "worker", "host"), "NOT RUN"),
        "steps": [{"name": name, "status": "NOT RUN", "exit_code": None,
                   "duration_ms": None} for name in STEPS],
    }

    def step(name, operation):
        item = next(item for item in report["steps"] if item["name"] == name)
        started = time.monotonic()
        try:
            result = operation()
        except Exception as exc:
            item.update(status="FAIL", exit_code=1)
            report["failed_step"] = name
            failed_check = next((check["name"] for field in ("entry_point_checks", "standalone_checks")
                                 for check in report[field] if check["passed"] is False), None)
            detail = f": {failed_check}" if failed_check else ""
            report["failure_message"] = f"{name} failed{detail} ({type(exc).__name__}); see local logs."
            (work / "failure.txt").write_text(str(exc) + "\n", encoding="utf-8")
            print(str(exc), file=sys.stderr)
            raise
        else:
            item.update(status="PASS", exit_code=0)
            return result
        finally:
            item["duration_ms"] = round((time.monotonic() - started) * 1000)

    def tools():
        windows()
        require(sys.version_info >= (3, 10), "Python >=3.10 is required")
        require(Path(sys.prefix).resolve() == (ROOT / ".venv").resolve(),
                "Run release acceptance with the project .venv Python")
        report["python"].update(resolved_interpreter=".venv/Scripts/python.exe",
                                actual_version=sys.version, actual_major=sys.version_info.major,
                                actual_minor=sys.version_info.minor)
        for name, command in (
            ("git_version", ("git", "--version")), ("uv_version", ("uv", "--version")),
            ("python-metadata", (sys.executable, "--version")),
            ("node_version", ("node", "--version")), ("npm_version", ("npm.cmd", "--version")),
            ("powershell_version", ("powershell.exe", "-NoProfile", "-Command", "$PSVersionTable.PSVersion")),
            ("pyinstaller_version", (sys.executable, "-m", "PyInstaller", "--version")),
            ("tkinter_check", (sys.executable, "-c", "import tkinter")),
        ):
            invoke(name, *command)
        try:
            invoke("uv_environment_check", "uv", "sync", "--check", "--locked",
                   "--all-extras", "--python", sys.executable)
        except RuntimeError:
            print("Synchronize the project environment: "
                  "uv sync --all-extras --locked --link-mode=copy", file=sys.stderr)
            raise

    def tests():
        def full():
            invoke("pytest-full-no-hardware", sys.executable, "-m", "pytest", "tests", "-q",
                   "-rs", "--strict-markers", "-m", "not hardware", "-p", "no:cacheprovider",
                   "--basetemp", work / "pytest")
            require(clean_head() == commit, "Test source changed")
        report["test_evidence"] = select_evidence(
            commit, mode, output_path(TMP / "release_test_evidence.json", TMP),
            full, actions=os.environ.get("GITHUB_ACTIONS") == "true",
        )

    def preflight():
        for suite, name in (("smoke", "preflight-cli-all-smoke"),
                            ("deep", "preflight-cli-deep-representatives")):
            invoke(name, *powershell("preflight-cli.ps1", "-Target", "all", "-Suite", suite,
                                     "-OutputRoot", work / "preflight"))
        invoke("live-cli-plan-only", *powershell(
            "live-cli-check.ps1", "-Target", "keysight-e36312a", "-Connection", "USB",
            "-Resource", "SIM::E36312A", "-Suite", "readonly", "-PlanOnly",
            "-SkipExternalPreflight"))

    def unchanged():
        invoke("git-diff-check", "git", "diff", "--check")
        report["final_source_commit"] = clean_head()
        require(report["final_source_commit"] == commit, "HEAD changed during release acceptance")
        report["final_worktree_status"] = []
        verify_assets(directory, version, accepted_hashes=report["artifact_hashes"])

    try:
        step("git-source", lambda: require(clean_head() == commit, "Source changed"))
        step("required-tools", tools)
        version = step("versions", version_of)
        report["project_version"] = version
        step("tests", tests)
        directory = step("build-release", lambda: build(work / "artifacts/release", version, invoke))
        def layout():
            smoke_release(directory, work, version, invoke, report=report)
            return export_runtime(work, invoke)
        requirements = step("release-layout", layout)
        for kind, name in zip(("wheel", "sdist"), release_names(version)[1:3]):
            step(f"{kind}-install", lambda: installed_smoke(
                directory / name, work / kind, version, requirements, invoke, report))
        step("preflight", preflight)
        step("source-unchanged", unchanged)
        report["full_acceptance_completed"] = report["ok"] = True
    except Exception:
        pass  # Preserve the primary failed step and private diagnostics.
    finally:
        (work / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        summary = ["# Powers Tool Release Acceptance", "",
                   f"Result: **{'passed' if report['ok'] else 'failed'}**",
                   f"- Source commit: {commit}", f"- Version: {report['project_version']}",
                   f"- Test mode: {mode}", "- Hardware touched: false",
                   f"- Test evidence: {json.dumps(report['test_evidence'])}", "", "## Steps",
                   *[f"- {item['name']}: {item['status']}" for item in report["steps"]],
                   "", "## Artifacts",
                   *[f"- {name}: {digest}" for name, digest in
                     (report["artifact_hashes"] or {}).items()],
                   "", "## Commands", "| Command | Exit code | Duration ms |",
                   "| --- | --- | --- |",
                   *[f"| {item['name']} | {item['exit_code']} | {item['duration_ms']} |"
                     for item in invoke.commands]]
        if not report["ok"]:
            summary.append(f"Failure: {report['failure_message']}")
        (work / "summary.md").write_text("\n".join(summary) + "\n", encoding="utf-8")
    print(f"Acceptance report: {relative(work / 'report.json')}")
    require(report["ok"], "Release acceptance failed")


def validate_report(report, version, commit, mode=None):
    require(isinstance(report, dict), "Invalid acceptance report")
    require(type(report.get("schema_version")) is int and report["schema_version"] == 1,
            "Unsupported acceptance report schema")
    require(all(report.get(key) == value for key, value in {
        "kind": "powers-tool-release-acceptance", "distribution_name": "powers-tool",
        "acceptance_mode": "committed-clean-head", "source_commit": commit,
        "final_source_commit": commit, "project_version": version,
        "initial_worktree_status": [], "final_worktree_status": [],
    }.items()), "Acceptance report source/version mismatch")
    require(report.get("ok") is True and report.get("full_acceptance_completed") is True
            and report.get("hardware_touched") is False
            and all(key in report and report[key] is None for key in ("failed_step", "failure_message")),
            "Full no-hardware acceptance did not succeed")
    require([(item["name"], item["status"], item["exit_code"]) for item in report["steps"]]
            == [(name, "PASS", 0) for name in STEPS], "Acceptance steps incomplete")
    require(report.get("runtime_checks") == dict.fromkeys(("cli", "launcher", "worker", "host"), "PASS"),
            "Runtime checks incomplete")
    require(mode is None or report.get("test_mode") == mode, "Acceptance test mode mismatch")
    require(valid_evidence(report["test_evidence"], commit, report["test_mode"],
                           repository=os.environ.get("GITHUB_REPOSITORY")),
            "Invalid release test evidence")
    commands = report.get("commands")
    require(isinstance(commands, list) and commands and all(
        isinstance(item, dict) and type(item.get("exit_code")) is int and item["exit_code"] == 0
        for item in commands), "Failed or incomplete acceptance commands")
    required = {"uv_environment_check", "build_distributions", "build_desktop",
                "inspect_shared_bundle", "inspect_distribution", "inspect_final_distribution",
                "inspect_pyinstaller", "export_locked_runtime",
                "packaged-cli-version", "packaged-cli-help", "packaged-cli-user-guide",
                "packaged-cli-manifest", "packaged-simulator-identify",
                "packaged-webui-launcher-version", "preflight-cli-all-smoke",
                "preflight-cli-deep-representatives", "live-cli-plan-only", "git-diff-check"}
    for kind in ("wheel", "sdist"):
        required.update({f"create-{kind}-environment", f"{kind}-locked-dependencies",
                         f"install-final-{kind}", f"inspect-{kind}-install"})
        required.update(f"{kind}-{entry}-{option}" for entry in
                        ("powers-tool", "powers-tool-webui", "powers-tool-webui-launcher")
                        for option in ("version", "help"))
    if (report["test_mode"] == "Full"
            or (os.environ.get("GITHUB_ACTIONS") == "true"
                and report["test_evidence"]["source"] == "local")):
        required.add("pytest-full-no-hardware")
    require(required <= {item.get("name") for item in commands}, "Incomplete acceptance commands")
    for field, expected in {
        "artifact_checks": {"versioned release folder contents", "checksum artifact coverage",
                            "checksums UTF-8 without BOM",
                            *(f"SHA-256 {name}" for name in release_names(version)[:-1])},
        "install_checks": {f"{kind} package identity, contents, and bundled Help"
                           for kind in ("wheel", "sdist")},
        "entry_point_checks": {f"{entry} --{option}" for entry in
                               ("powers-tool", "powers-tool-webui", "powers-tool-webui-launcher")
                               for option in ("version", "help")},
        "standalone_checks": {"CLI --version", "WebUI --version"},
    }.items():
        checks = report.get(field)
        require(isinstance(checks, list) and all(
            isinstance(item, dict) and item.get("passed") is True for item in checks)
            and expected <= {item.get("name") for item in checks}, f"Incomplete {field}")
    require(report.get("build_artifacts") == [
        f"artifacts/release/{version}/{name}" for name in release_names(version)
    ], "Wrong report artifact paths")
    hashes = report.get("artifact_hashes")
    require(isinstance(hashes, dict) and set(hashes) == set(release_names(version))
            and all(isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest)
                    for digest in hashes.values()), "Missing accepted artifact hashes")
    return hashes


def verify_accepted(directory, report_path, version, commit, mode=None):
    require(report_path.is_file() and not linked(report_path)
            and (report_path.parent / "summary.md").is_file(), "Missing acceptance evidence")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    hashes = validate_report(report, version, commit, mode)
    return verify_assets(directory, version, accepted_hashes=hashes)


def stage(output_root, destination, version, commit, mode):
    root = output_path(output_root, TMP)
    reports = list(root.glob("*/report.json"))
    require(len(reports) == 1, "Expected exactly one acceptance report")
    report_path = output_path(reports[0], TMP)
    source = output_path(report_path.parent / "artifacts/release" / version, TMP)
    require(git("rev-parse", "HEAD") == commit, "Checkout commit mismatch")
    hashes = verify_accepted(source, report_path, version, commit, mode)
    destination = output_path(destination)
    destination.mkdir(parents=True, exist_ok=False)
    for name in release_names(version):
        shutil.copy2(source / name, destination / name)
    verify_assets(destination, version, accepted_hashes=hashes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("check-build-paths")
    p.add_argument("--source-root", required=True, type=Path)
    p.add_argument("--dist-root", required=True, type=Path)
    p.add_argument("paths", nargs="+", type=Path)
    p = commands.add_parser("build")
    p.add_argument("--release-root", default="release", type=Path)
    p.add_argument("--version")
    p = commands.add_parser("acceptance")
    p.add_argument("--output-root", default=".tmp_tests/release_acceptance", type=Path)
    p.add_argument("--test-mode", choices=("Auto", "Full"), default="Auto")
    p = commands.add_parser("smoke")
    folder = p.add_mutually_exclusive_group(required=True)
    folder.add_argument("--directory", type=Path)
    folder.add_argument("--bundle", type=Path)
    p.add_argument("--work", required=True, type=Path)
    p.add_argument("--basic", action="store_true")
    p = commands.add_parser("stage")
    p.add_argument("--output-root", required=True, type=Path)
    p.add_argument("--destination", required=True, type=Path)
    p.add_argument("--version", required=True)
    p.add_argument("--commit", required=True)
    p.add_argument("--test-mode", choices=("Auto", "Full"), required=True)
    p = commands.add_parser("verify-assets")
    p.add_argument("--directory", required=True, type=Path)
    p.add_argument("--version", required=True)
    p.add_argument("--report", type=Path)
    p.add_argument("--commit")
    p.add_argument("--test-mode", choices=("Auto", "Full"))
    args = parser.parse_args()
    if args.command == "check-build-paths":
        output_path(args.source_root, allow_base=True)
        output_path(args.dist_root, allow_base=True)
        for path in args.paths:
            output_path(path)
    elif args.command == "build":
        build(args.release_root, args.version)
    elif args.command == "acceptance":
        acceptance(args.output_root, args.test_mode)
    elif args.command == "smoke":
        windows()
        version = version_of()
        work = output_path(args.work, TMP)
        work.mkdir(parents=True, exist_ok=False)
        invoke = Runner()
        if args.directory:
            directory = output_path(args.directory)
            smoke_release(directory, work, version, invoke, basic=args.basic)
            if not args.basic:
                requirements = export_runtime(work, invoke)
                for kind, name in zip(("wheel", "sdist"), release_names(version)[1:3]):
                    installed_smoke(directory / name, work / kind, version, requirements, invoke)
        else:
            bundle = output_path(args.bundle)
            shared = (output_path(ROOT / "dist/powers-tool")
                      if bundle == ROOT / "dist/desktop/win-unpacked" else None)
            inspect_runtime(bundle, work / "runtime", version, invoke,
                            basic=args.basic, shared_bundle=shared)
    elif args.command == "stage":
        stage(args.output_root, args.destination, args.version, args.commit, args.test_mode)
    elif args.report:
        require(args.commit and args.test_mode, "A report requires expected commit and test mode")
        verify_accepted(output_path(args.directory), output_path(args.report),
                        args.version, args.commit, args.test_mode)
    else:
        require(not args.commit and not args.test_mode, "Commit/mode require an acceptance report")
        verify_assets(output_path(args.directory), args.version)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"Release tooling failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
