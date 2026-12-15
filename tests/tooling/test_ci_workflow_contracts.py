"""Guard targeted Windows CI job selection after using paths-filter."""

from __future__ import annotations

from fnmatch import fnmatchcase
import hashlib
import json
from pathlib import Path
import re
import sys

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "tests.yml"
sys.path.insert(0, str(ROOT / "scripts"))
import release_tool as tool  # noqa: E402
from release_test_evidence import PROFILE  # noqa: E402


def change_filters(workflow: str) -> dict[str, list[str]]:
    match = re.search(r"(?m)^\s{10}filters: \|\n((?:\s{12,}.*\n)+)", workflow)
    assert match, "Windows change filters missing"
    filters: dict[str, list[str]] = {}
    category = ""
    for raw in match.group(1).splitlines():
        line = raw.strip()
        if line.endswith(":"):
            category = line[:-1]
            filters[category] = []
        elif line.startswith("- '") and line.endswith("'"):
            filters[category].append(line[3:-1])
    assert set(filters) == {"validation", "packaging", "release_layout"}
    return filters


def affected(filters: dict[str, list[str]], path: str) -> tuple[bool, bool, bool]:
    return tuple(
        any(fnmatchcase(path, pattern) for pattern in filters[name])
        for name in ("validation", "packaging", "release_layout")
    )


def test_workflow_keeps_tests_automatic_and_windows_jobs_conditional() -> None:
    workflow = WORKFLOW.read_text(encoding="utf-8")
    assert "  pull_request:\n" in workflow
    assert "  push:\n" in workflow
    assert "  workflow_dispatch:" not in workflow
    assert "uses: dorny/paths-filter@v4" in workflow
    assert "pull-requests: read" in workflow
    assert "base: ${{ github.event.repository.default_branch }}" in workflow
    assert "run: python scripts/ci_change_detection.py" not in workflow
    assert "tests/tooling/test_ci_workflow_contracts.py" in workflow
    for job in (
        "quality-webui", "pytest-linux", "pytest-windows",
        "detect-validation-changes", "windows-validation", "windows-live-validation",
        "windows-release-acceptance", "windows-packaging-smoke",
    ):
        assert f"  {job}:" in workflow
    for name in ("validation", "packaging", "release_layout"):
        assert f"steps.filter.outputs.{name}" in workflow
    assert "needs.detect-validation-changes.outputs.validation == 'true'" in workflow
    assert "needs.detect-validation-changes.outputs.packaging == 'true'" in workflow
    assert "needs.detect-validation-changes.outputs.release_layout" in workflow
    jobs = yaml.safe_load(workflow)["jobs"]
    smoke = next(step for step in jobs["windows-packaging-smoke"]["steps"]
                 if step.get("name") == "Inspect real outputs and smoke executables")
    assert "$arguments += '--release-layout'" in smoke["run"]


def test_windows_powershell_jobs_are_focused_and_independent() -> None:
    jobs = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]
    owners = {
        "windows-validation": "tests/cli/test_cli_wrappers.py",
        "windows-live-validation": "tests/cli/test_live_cli_check_script.py",
        "windows-release-acceptance": "tests/packaging/test_release_acceptance.py",
    }
    for job_id, test_file in owners.items():
        job = jobs[job_id]
        assert job["needs"] == "detect-validation-changes"
        assert "needs.detect-validation-changes.outputs.validation == 'true'" in job["if"]
        assert job["runs-on"] == "windows-latest"
        assert any(step.get("name") == "Require Windows PowerShell" for step in job["steps"])
        step = next(s for s in job["steps"] if "windows_powershell and not hardware" in s.get("run", ""))
        command = step["run"]
        assert "--strict-markers" in command
        assert '-m "windows_powershell and not hardware"' in command
        assert f"--basetemp .tmp_tests/ci-{job_id}" in command
        assert command.split()[-1] == test_file
    full = next(s for s in jobs["windows-release-acceptance"]["steps"]
                if s.get("name") == "Full release test evidence")
    assert full["if"] == "github.event_name == 'push' && github.ref == 'refs/heads/main'"
    assert '-m "not hardware"' in full["run"]


def test_change_paths_only_start_relevant_windows_jobs() -> None:
    filters = change_filters(WORKFLOW.read_text(encoding="utf-8"))
    expected = {
        "README.md": (False, False, False),
        "docs/testing-guidelines.md": (False, False, False),
        "src/powers_tool_core/safety.py": (True, True, False),
        "src/powers_tool_core/drivers/e36312a.py": (True, True, False),
        "src/powers_tool_cli/cli.py": (True, True, False),
        "src/powers_tool_cli/commands/output.py": (True, True, False),
        "src/powers_tool_cli/help/cli.html": (False, True, False),
        "src/powers_tool_webui/server.py": (False, True, False),
        "src/powers_tool_webui/static/app.js": (False, True, False),
        "desktop/main.cjs": (False, True, False),
        "desktop/package-lock.json": (False, True, True),
        "scripts/preflight-cli.ps1": (True, False, False),
        "scripts/live-cli-check.ps1": (True, False, False),
        "scripts/_validation_helpers.ps1": (True, False, False),
        "scripts/e36312a_trigger_validation.py": (True, False, False),
        "scripts/build_desktop.ps1": (False, True, False),
        "scripts/build_release.ps1": (False, True, True),
        "scripts/release_tool.py": (True, True, True),
        "scripts/release_artifacts.py": (True, True, True),
        "scripts/desktop_bundle_smoke.py": (True, True, True),
        "scripts/release_test_evidence.py": (True, False, False),
        "scripts/powers-tool-windows.spec": (False, True, False),
        "scripts/ci_packaging_smoke.py": (False, True, True),
        "tests/cli/test_cli_wrappers.py": (True, False, False),
        "tests/cli/test_live_cli_check_script.py": (True, False, False),
        "tests/packaging/test_release_acceptance.py": (True, False, False),
        "tests/packaging/inspect_windows_bundle.py": (False, True, False),
        "docs/help/help.css": (False, True, False),
        ".github/workflows/tests.yml": (True, True, False),
        ".github/workflows/build-windows.yml": (False, True, True),
        "pyproject.toml": (True, True, True),
        "uv.lock": (True, True, True),
    }
    for path, required in expected.items():
        assert affected(filters, path) == required, path


def test_release_layout_inputs_always_request_packaging() -> None:
    filters = change_filters(WORKFLOW.read_text(encoding="utf-8"))
    for pattern in filters["release_layout"]:
        assert affected(filters, pattern) == (affected(filters, pattern)[0], True, True), pattern


BUILD_WORKFLOW = yaml.safe_load(
    (ROOT / ".github/workflows/build-windows.yml").read_text(encoding="utf-8")
)
BUILD_JOBS = BUILD_WORKFLOW["jobs"]


def build_step(name: str) -> dict:
    return next(s for s in BUILD_JOBS["build"]["steps"] if s.get("name") == name)


@pytest.fixture
def acceptance_run(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(tool, "ROOT", tmp_path)
    monkeypatch.setattr(tool, "TMP", tmp_path / ".tmp_tests")
    monkeypatch.setattr(tool, "git", lambda *args: "a" * 40)
    (tmp_path / "pyproject.toml").write_text('[project]\nversion = "4.0.0"\n', encoding="utf-8")
    root = tmp_path / ".tmp_tests" / "acceptance"
    run = root / "r_current"
    release = run / "artifacts" / "release" / "4.0.0"
    release.mkdir(parents=True)
    names = [
        "powers-tool-4.0.0-windows-x64.zip",
        "powers_tool-4.0.0-py3-none-any.whl",
        "powers_tool-4.0.0.tar.gz",
    ]
    checksums = []
    for name in names:
        (release / name).write_bytes(name.encode())
        checksums.append(f"{hashlib.sha256(name.encode()).hexdigest()}  {name}\n")
    (release / "checksums.txt").write_text("".join(checksums), encoding="utf-8")
    commands = [
        "uv_environment_check", "build_distributions", "build_desktop",
        "inspect_shared_bundle", "inspect_distribution", "inspect_final_distribution",
        "inspect_pyinstaller", "export_locked_runtime",
        "packaged-cli-version", "packaged-cli-help", "packaged-cli-user-guide",
        "packaged-cli-manifest", "packaged-simulator-identify", "packaged-webui-launcher-version",
        "preflight-cli-all-smoke", "preflight-cli-deep-representatives", "live-cli-plan-only",
        "git-diff-check", "pytest-full-no-hardware",
        *[f"{kind}-{entry}-{option}" for kind in ("wheel", "sdist") for entry in (
            "powers-tool", "powers-tool-webui", "powers-tool-webui-launcher"
        ) for option in ("version", "help")],
        *[name for kind in ("wheel", "sdist") for name in (
            f"create-{kind}-environment", f"{kind}-locked-dependencies",
            f"install-final-{kind}", f"inspect-{kind}-install")],
    ]
    report = {
        "schema_version": 1, "kind": "powers-tool-release-acceptance",
        "ok": True, "full_acceptance_completed": True,
        "acceptance_mode": "committed-clean-head", "distribution_name": "powers-tool",
        "source_commit": "a" * 40, "final_source_commit": "a" * 40, "project_version": "4.0.0",
        "hardware_touched": False, "test_mode": "Auto",
        "test_evidence": {"commit": "a" * 40, "profile": PROFILE, "source": "local",
                          "status": "passed", "environment": "1" * 64},
        "artifact_hashes": {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                            for p in release.iterdir()},
        "steps": [{"name": name, "status": "PASS", "exit_code": 0} for name in tool.STEPS],
        "runtime_checks": dict.fromkeys(("cli", "launcher", "worker", "host"), "PASS"),
        "initial_worktree_status": [], "final_worktree_status": [],
        "commands": [{"name": name, "exit_code": 0} for name in commands],
        "build_artifacts": [f"artifacts/release/4.0.0/{name}" for name in [*names, "checksums.txt"]],
        "failed_step": None, "failure_message": None,
        "artifact_checks": [{"name": name, "passed": True} for name in (
            "versioned release folder contents", "checksum artifact coverage",
            "checksums UTF-8 without BOM", *[f"SHA-256 {name}" for name in names]
        )],
        "install_checks": [{"name": f"{kind} package identity, contents, and bundled Help",
                            "passed": True} for kind in ("wheel", "sdist")],
        "entry_point_checks": [{"name": f"{entry} --{option}", "passed": True} for entry in
                               ("powers-tool", "powers-tool-webui", "powers-tool-webui-launcher")
                               for option in ("version", "help")],
        "standalone_checks": [{"name": f"{entry} --version", "passed": True}
                              for entry in ("CLI", "WebUI")],
    }
    (run / "summary.md").write_text("Acceptance summary", encoding="utf-8")
    return root, run, release, report


def verify_acceptance(run, report):
    (run / "report.json").write_text(json.dumps(report), encoding="utf-8")
    tool.stage(run.parent, tool.ROOT / "action-artifacts", "4.0.0", "a" * 40, "Auto")


def test_acceptance_gate_uses_current_original_artifacts(acceptance_run):
    root, run, release, report = acceptance_run
    # Full pytest creates nested report fixtures; they are not invocation reports.
    nested = run / "pytest" / "fixture"
    nested.mkdir(parents=True)
    (nested / "report.json").write_text("{}", encoding="utf-8")
    before = {p.name: p.read_bytes() for p in release.iterdir()}
    verify_acceptance(run, report)
    staged = tool.ROOT / "action-artifacts"
    assert before == {p.name: p.read_bytes() for p in staged.iterdir()}
    tool.verify_accepted(staged, run / "report.json", "4.0.0", "a" * 40, "Auto")
    assert before == {p.name: p.read_bytes() for p in release.iterdir()}


@pytest.mark.parametrize("actions,source,mode,allowed", [
    (True, "local", "Auto", False),
    (True, "github", "Auto", True),
    (False, "local", "Auto", True),
    (False, "local", "Full", False),
])
def test_acceptance_gate_requires_fresh_test_record_when_needed(
    acceptance_run, monkeypatch, actions, source, mode, allowed,
):
    _, run, release, report = acceptance_run
    monkeypatch.setenv("GITHUB_ACTIONS", "true" if actions else "false")
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    report["test_mode"] = mode
    if source == "github":
        report["test_evidence"] = dict(
            commit="a" * 40, profile=PROFILE, source="github", status="passed",
            repository="owner/repo", run_id=12, run_attempt=1, job_id=33,
        )
    report["commands"] = [command for command in report["commands"]
                          if command["name"] != "pytest-full-no-hardware"]
    report_path = run / "report.json"
    report_path.write_text(json.dumps(report), encoding="utf-8")
    destination = tool.ROOT / "action-artifacts"
    if allowed:
        tool.stage(run.parent, destination, "4.0.0", "a" * 40, mode)
        tool.verify_accepted(destination, report_path, "4.0.0", "a" * 40, mode)
    else:
        with pytest.raises(RuntimeError, match="Incomplete acceptance commands"):
            tool.stage(run.parent, destination, "4.0.0", "a" * 40, mode)
        with pytest.raises(RuntimeError, match="Incomplete acceptance commands"):
            tool.verify_accepted(release, report_path, "4.0.0", "a" * 40, mode)
        assert not destination.exists()


@pytest.mark.parametrize("field,value", [
    ("ok", False), ("ok", "true"), ("full_acceptance_completed", False),
    ("acceptance_mode", "dirty-head"), ("source_commit", "b" * 40),
    ("project_version", "3.1.2"), ("initial_worktree_status", [" M tracked"]),
    ("final_worktree_status", ["?? untracked"]), ("final_worktree_status", None),
    ("failed_step", "build"), ("failure_message", "failure"),
    ("artifact_checks", [{"passed": False}]),
    ("artifact_checks", [{"name": "checksum artifact coverage", "passed": True}]), ("install_checks", []),
    ("entry_point_checks", None), ("standalone_checks", [{"passed": "true"}]),
    ("commands", [{"name": "build-versioned-release", "exit_code": 0}]),
    ("build_artifacts", []), ("artifact_hashes", {}), ("test_evidence", {}),
    ("test_mode", "Full"), ("steps", []), ("hardware_touched", True),
])
def test_acceptance_gate_rejects_failed_or_incomplete_report(acceptance_run, field, value):
    _, run, _, report = acceptance_run
    report[field] = value
    with pytest.raises((RuntimeError, ValueError, TypeError, KeyError)):
        verify_acceptance(run, report)
    assert not (tool.ROOT / "action-artifacts").exists()


@pytest.mark.parametrize("damage", [
    "missing-report", "multiple-reports", "invalid-json", "non-object", "missing-summary",
    "failed-command", "missing-artifact", "empty-artifact", "wrong-version",
    "checksum-mismatch", "missing-checksum", "duplicate-checksum", "checksum-path",
    "extra-artifact",
])
def test_acceptance_gate_rejects_invalid_evidence_and_artifacts(acceptance_run, damage):
    root, run, release, report = acceptance_run
    report_path = run / "report.json"
    report_path.write_text(json.dumps(report), encoding="utf-8")
    checksum_path = release / "checksums.txt"
    if damage == "missing-report":
        report_path.unlink()
    elif damage == "multiple-reports":
        other = root / "r_old"
        other.mkdir()
        (other / "report.json").write_text(json.dumps(report), encoding="utf-8")
    elif damage in {"invalid-json", "non-object"}:
        report_path.write_text("{" if damage == "invalid-json" else "[]", encoding="utf-8")
    elif damage == "missing-summary":
        (run / "summary.md").unlink()
    elif damage == "failed-command":
        report["commands"][0]["exit_code"] = 1
        report_path.write_text(json.dumps(report), encoding="utf-8")
    elif damage in {"missing-artifact", "empty-artifact", "checksum-mismatch"}:
        artifact = release / "powers_tool-4.0.0.tar.gz"
        if damage == "missing-artifact":
            artifact.unlink()
        else:
            artifact.write_bytes(b"" if damage == "empty-artifact" else b"corrupt")
    elif damage == "wrong-version":
        release.rename(release.with_name("3.1.2"))
    elif damage == "extra-artifact":
        (release / "report.json").write_text("{}", encoding="utf-8")
    else:
        lines = checksum_path.read_text(encoding="utf-8").splitlines(keepends=True)
        if damage == "missing-checksum":
            lines.pop()
        elif damage == "duplicate-checksum":
            lines.append(lines[0])
        else:
            lines[0] = "0" * 64 + "  ../outside.zip\n"
        checksum_path.write_text("".join(lines), encoding="utf-8")
    with pytest.raises((RuntimeError, ValueError, FileNotFoundError)):
        tool.stage(root, tool.ROOT / "action-artifacts", "4.0.0", "a" * 40, "Auto")
    assert not (tool.ROOT / "action-artifacts").exists()


def test_draft_job_requires_verified_acceptance_and_preserves_evidence_boundary():
    dispatch = BUILD_WORKFLOW.get("on", BUILD_WORKFLOW.get(True))["workflow_dispatch"]["inputs"]
    assert dispatch["build_mode"]["options"] == ["bundle", "desktop", "release", "release-acceptance"]
    assert dispatch["create_draft"]["type"] == "boolean"
    assert dispatch["create_draft"]["default"] is False
    build = BUILD_JOBS["build"]
    steps = build["steps"]
    assert steps.index(build_step("Validate options")) < steps.index(build_step("Set up Python"))
    verify = build_step("Verify acceptance report and release artifacts")
    assert verify["if"] == "${{ inputs.build_mode == 'release-acceptance' }}"
    assert "always()" not in verify["if"]  # Failed acceptance cannot reach verification.
    assert build["outputs"]["acceptance_verified"] == "${{ steps.acceptance.outputs.verified }}"
    draft = BUILD_JOBS["draft-release"]
    for requirement in (
        "needs.build.result == 'success'", "inputs.build_mode == 'release-acceptance'",
        "inputs.create_draft", "github.ref == 'refs/heads/main'",
        "needs.build.outputs.acceptance_verified == 'true'",
    ):
        assert requirement in draft["if"]
    create = draft["steps"][-1]
    assert '--target "$ACCEPTED_COMMIT"' in create["run"]
    assert create["env"]["ACCEPTED_COMMIT"] == "${{ needs.build.outputs.source_commit }}"
    assert "--draft" in create["run"] and "--notes-file .tmp_tests/release-notes.md" in create["run"]
    assert dispatch["test_mode"]["options"] == ["Auto", "Full"]
    assert dispatch["test_mode"]["default"] == "Auto"
    assert "release_tool.py stage" in verify["run"]
    assert "--test-mode $env:TEST_MODE" in verify["run"]
    downloaded = next(s for s in draft["steps"] if s.get("name") == "Verify downloaded assets and acceptance report")
    assert "release_tool.py verify-assets" in downloaded["run"]
    assert '--report "${reports[0]}"' in downloaded["run"]
    assert '--test-mode "$TEST_MODE"' in downloaded["run"]
    guard = next(s for s in draft["steps"] if s.get("name") == "Check current main and unused release tag")
    assert "refs/heads/main" in guard["run"] and 'if [[ "$status" != 2 ]]' in guard["run"]
    evidence = build_step("Upload acceptance evidence")
    assert "always()" in evidence["if"]
    assert set(evidence["with"]["path"].splitlines()) == {
        "${{ env.ACCEPTANCE_ROOT }}/*/report.json",
        "${{ env.ACCEPTANCE_ROOT }}/*/summary.md",
    }
    assert evidence["with"]["include-hidden-files"] is True
    assert evidence["with"]["if-no-files-found"] == "error"
    upload = build_step("Upload downloadable ZIP artifact")
    assert upload["with"]["path"] == "action-artifacts/*"


def test_draft_release_notes_use_only_selected_changelog_section(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("VERSION", "4.0.0")
    (tmp_path / "CHANGELOG.md").write_text(
        "# Changelog\n\n## Unreleased\n\n## 4.0.0\n\n### Changed\n\n- Current.\n\n"
        "## 3.1.2\n\n- Previous.\n", encoding="utf-8",
    )
    step = next(s for s in BUILD_JOBS["draft-release"]["steps"]
                if s.get("name") == "Prepare changelog release notes")
    exec(step["run"], {})
    assert (tmp_path / ".tmp_tests/release-notes.md").read_text(encoding="utf-8") == (
        "### Changed\n\n- Current.\n"
    )
    monkeypatch.setenv("VERSION", "9.0.0")
    with pytest.raises(SystemExit):
        exec(step["run"], {})
