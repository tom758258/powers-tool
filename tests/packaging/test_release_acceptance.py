"""Behavior contracts for the Python release builders and formal acceptance.

These tests use fake build tools and a temporary Git repository. They protect
the release boundaries (one snapshot, one build, no overwrite, fixed full
test run, original-artifact handoff) without Windows, hardware, or a real
PyInstaller/Electron build; those run in the Windows packaging smoke and the
manual Build Windows workflow.
"""

from __future__ import annotations

import importlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import zipfile

import pytest

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python 3.10
    import tomli as tomllib


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "release-acceptance.ps1"
BUILD_RELEASE = ROOT / "scripts" / "build_release.ps1"
BUILD_DESKTOP = ROOT / "scripts" / "build_desktop.ps1"
BUILD_WINDOWS_BUNDLE = ROOT / "scripts" / "build_windows_bundle.ps1"
WINDOWS_SPEC = ROOT / "scripts" / "powers-tool-windows.spec"
DESKTOP_PACKAGE = ROOT / "desktop" / "package.json"
PACKAGING_DIR = ROOT / "tests" / "packaging"

if str(PACKAGING_DIR) not in sys.path:
    sys.path.insert(0, str(PACKAGING_DIR))
sys.path.insert(0, str(ROOT / "scripts"))

import desktop_bundle_smoke as runtime_smoke  # noqa: E402
import release_builders as builders  # noqa: E402
import release_tool as tool  # noqa: E402
from release_artifacts import (  # noqa: E402
    REQUIRED_BUNDLE_FILES,
    REQUIRED_EXES,
    release_names,
    verify_assets,
    write_checksums,
)

inspect_pyinstaller = importlib.import_module("inspect_pyinstaller")


def git_at(root, *args):
    return subprocess.run(
        ["git", "-C", str(root), *args], check=True, capture_output=True
    )


@pytest.fixture
def source_repo(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    monkeypatch.setattr(builders, "ROOT", root)
    monkeypatch.setattr(builders, "TMP", root / ".tmp_tests")
    monkeypatch.setattr(tool, "ROOT", root)
    monkeypatch.setattr(tool, "TMP", root / ".tmp_tests")
    monkeypatch.setattr(runtime_smoke, "ROOT", root)
    (root / "pyproject.toml").write_text(
        '[project]\nname = "powers-tool"\nversion = "4.0.0"\n'
        'requires-python = ">=3.10"\n'
        'dependencies = ["example-package>=1"]\n'
        "[project.optional-dependencies]\n"
        'all = ["extra-package>=2"]\n'
        'dev = ["windows-package; sys_platform == \'win32\'"]\n'
        "[project.scripts]\n"
        'powers-tool = "powers_tool_cli.cli:main"\n'
        'powers-tool-webui = "powers_tool_webui.server:main"\n'
        'powers-tool-webui-launcher = "powers_tool_webui.launcher:main"\n',
        encoding="utf-8",
    )
    (root / "uv.lock").write_text(
        'version = 1\nrequires-python = ">=3.10"\n\n'
        '[[package]]\nname = "powers-tool"\nversion = "4.0.0"\n'
        'source = { editable = "." }\n',
        encoding="utf-8",
    )
    (root / "desktop").mkdir()
    (root / "desktop/package.json").write_text(
        '{"version":"4.0.0","devDependencies":{"electron":"43.9.0"}}',
        encoding="utf-8",
    )
    (root / "desktop/package-lock.json").write_text(
        '{"version":"4.0.0","packages":{"":{"version":"4.0.0"},'
        '"node_modules/electron":{"version":"43.9.0"}}}',
        encoding="utf-8",
    )
    (root / "scripts").mkdir()
    (root / "scripts/powers-tool-windows.spec").write_text(
        "# fixture\n", encoding="utf-8"
    )
    for notice in builders.LICENSE_NOTICES:
        path = root / notice
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("notice\n", encoding="utf-8")
    (root / ".gitignore").write_text(
        ".tmp_tests/\ndist/\nbuild/\nrelease/\n", encoding="utf-8"
    )
    (root / "marker.txt").write_text("original", encoding="utf-8")
    git_at(root, "init")
    git_at(root, "config", "user.email", "fixture@example.invalid")
    git_at(root, "config", "user.name", "Fixture")
    git_at(root, "add", ".")
    git_at(root, "commit", "-m", "Fixture")
    return root


def make_bundle_files(bundle: Path, *, desktop: bool = True) -> None:
    for relative in REQUIRED_BUNDLE_FILES:
        if not desktop and relative == "Powers Tool.exe":
            continue
        path = bundle / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"fixture")
    metadata = bundle / "_internal/powers_tool-4.0.0.dist-info/METADATA"
    metadata.parent.mkdir(parents=True, exist_ok=True)
    metadata.write_text(
        "Metadata-Version: 2.1\nName: powers-tool\nVersion: 4.0.0\n",
        encoding="utf-8",
    )
    if desktop:
        (bundle / "resources").mkdir(parents=True, exist_ok=True)
        (bundle / "resources/app.asar").write_bytes(b"app")


DISTRIBUTION_METADATA = (
    b"Name: powers-tool\nVersion: 4.0.0\nRequires-Python: >=3.10\n"
    b"Requires-Dist: Example_Package>=1\n"
    b"Provides-Extra: all\nRequires-Dist: extra-package>=2; extra == \"all\"\n"
    b"Provides-Extra: dev\n"
    b"Requires-Dist: Windows_Package; sys_platform == \"win32\" and extra == \"dev\"\n\n"
)


def fake_distribution_build(
    destination,
    *,
    wheel_metadata=DISTRIBUTION_METADATA,
    sdist_metadata=DISTRIBUTION_METADATA,
):
    _, wheel, sdist, _ = release_names("4.0.0")
    with zipfile.ZipFile(destination / wheel, "w") as archive:
        archive.writestr("powers_tool-4.0.0.dist-info/METADATA", wheel_metadata)
        archive.writestr(
            "powers_tool-4.0.0.dist-info/entry_points.txt",
            "[console_scripts]\n"
            "powers-tool = powers_tool_cli.cli:main\n"
            "powers-tool-webui = powers_tool_webui.server:main\n"
            "powers-tool-webui-launcher = powers_tool_webui.launcher:main\n",
        )
        for package in ("powers_tool_core", "powers_tool_cli", "powers_tool_webui"):
            archive.writestr(f"{package}/__init__.py", "")
        archive.writestr(
            "powers_tool_core/build_profile.py",
            "PRODUCT_BUILD_IDENTITY = ProductBuildIdentity(profile=BuildProfile.PRODUCT)\n",
        )
        for filename in builders.CLI_HELP_FILES:
            archive.writestr(f"powers_tool_cli/help/{filename}", filename)
        for filename in builders.WEBUI_STATIC_FILES:
            archive.writestr(f"powers_tool_webui/static/{filename}", filename)
    with tarfile.open(destination / sdist, "w:gz") as archive:
        def add(name, payload):
            if isinstance(payload, str):
                payload = payload.encode("utf-8")
            info = tarfile.TarInfo(name)
            info.size = len(payload)
            archive.addfile(info, io.BytesIO(payload))

        add("powers_tool-4.0.0/PKG-INFO", sdist_metadata)
        for package in ("powers_tool_core", "powers_tool_cli", "powers_tool_webui"):
            add(f"powers_tool-4.0.0/src/{package}/__init__.py", "")
        for filename in builders.CLI_HELP_FILES:
            add(f"powers_tool-4.0.0/src/powers_tool_cli/help/{filename}", filename)
        for filename in builders.WEBUI_STATIC_FILES:
            add(f"powers_tool-4.0.0/src/powers_tool_webui/static/{filename}", filename)


def make_link(link: Path, target: Path) -> None:
    if sys.platform == "win32":
        # Junctions do not need the symlink privilege on Windows.
        subprocess.run(
            ["cmd.exe", "/d", "/c", "mklink", "/J", str(link), str(target)],
            check=True,
            capture_output=True,
        )
    else:
        link.symlink_to(target, target_is_directory=True)


def remove_link(link: Path) -> None:
    if sys.platform == "win32":
        link.rmdir()
    else:
        link.unlink()


def test_bundle_builder_checks_tk_before_pyinstaller_and_copies_notices(source_repo):
    root = source_repo
    # `python -m build` leaves this egg-info in the snapshot src; it must
    # not shadow the locked environment's dist-info during packaging.
    egg_info = root / "src/powers_tool.egg-info"
    egg_info.mkdir(parents=True)
    (egg_info / "PKG-INFO").write_text(
        "Metadata-Version: 2.1\nName: powers-tool\nVersion: 4.0.0\n",
        encoding="utf-8",
    )
    calls = []

    def invoke(name, *args, **kwargs):
        calls.append((name, args, kwargs))
        if name == "build-windows-bundle":
            bundle = root / "dist/powers-tool"
            bundle.mkdir(parents=True)
            for exe in REQUIRED_EXES - {"Powers Tool.exe"}:
                (bundle / exe).write_bytes(b"fixture")
            metadata = bundle / "_internal/powers_tool-4.0.0.dist-info/METADATA"
            metadata.parent.mkdir(parents=True)
            metadata.write_text(
                "Metadata-Version: 2.1\nName: powers-tool\nVersion: 4.0.0\n",
                encoding="utf-8",
            )
        return ""

    bundle = builders.build_bundle(invoke=invoke, require_windows=False)
    assert bundle == root / "dist/powers-tool"
    assert [call[0] for call in calls] == ["tkinter-check", "build-windows-bundle"]
    name, args, kwargs = calls[1]
    assert args[1:3] == ("-m", "PyInstaller")
    assert "--noconfirm" in args and "--clean" in args
    assert args[args.index("--distpath") + 1] == root / "dist"
    assert args[args.index("--workpath") + 1] == root / "build/pyinstaller-windows"
    assert args[-2:] == ("--source-root", root)
    # The spec pathex already points at the snapshot src; PYTHONPATH
    # there would let the egg-info shadow the real dist-info metadata.
    assert "env" not in kwargs
    for notice in builders.LICENSE_NOTICES:
        assert (bundle / notice).read_text(encoding="utf-8") == "notice\n"

    for bad in (
        {"dist_path": "../outside"},
        {"work_root": "../outside"},
        {"source_root": "../outside"},
    ):
        with pytest.raises(RuntimeError):
            builders.build_bundle(invoke=invoke, require_windows=False, **bad)
    assert len(calls) == 2


def test_bundle_builder_stops_when_tk_is_unavailable(source_repo):
    calls = []

    def invoke(name, *args, **kwargs):
        calls.append(name)
        raise builders.CommandError(name, 1)

    with pytest.raises(RuntimeError, match="Tcl/Tk"):
        builders.build_bundle(invoke=invoke, require_windows=False)
    assert calls == ["tkinter-check"]


def test_desktop_builder_merges_shared_bundle_and_validates_layout(source_repo):
    root = source_repo
    calls = []

    def bundle_builder(dist, work, source, *, invoke):
        calls.append(("bundle", dist, work, source))
        make_bundle_files(source / "dist/powers-tool", desktop=False)

    def invoke(name, *args, **kwargs):
        calls.append((name, args, kwargs.get("cwd")))
        if name == "npm-dist-win":
            desktop = root / "dist/desktop/win-unpacked"
            desktop.mkdir(parents=True)
            (desktop / "Powers Tool.exe").write_bytes(b"electron")
            (desktop / "resources").mkdir()
            (desktop / "resources/app.asar").write_bytes(b"app")
        return ""

    stale = root / "dist/desktop/win-unpacked"
    stale.mkdir(parents=True)
    (stale / "stale.txt").touch()
    (root / "dist/keep.txt").touch()

    directory = builders.build_desktop(
        invoke=invoke, require_windows=False, bundle_builder=bundle_builder
    )
    assert directory == root / "dist/desktop/win-unpacked"
    assert [call[0] for call in calls] == ["bundle", "npm-ci", "npm-check", "npm-dist-win"]
    assert calls[0][1:] == (root / "dist", root / "build", root)
    assert all(call[2] == root / "desktop" for call in calls[1:])
    assert not (directory / "stale.txt").exists()
    assert (root / "dist/keep.txt").exists()
    for relative in REQUIRED_BUNDLE_FILES:
        assert (directory / relative).is_file(), relative
    builders.validate_desktop_directory(directory)

    (directory / "_internal/powers_tool_cli/help/webui.html").touch()
    with pytest.raises(RuntimeError, match="must not contain"):
        builders.validate_desktop_directory(directory)


def test_desktop_validation_requires_exact_distribution_metadata(
    source_repo, tmp_path
):
    directory = tmp_path / "win-unpacked"
    make_bundle_files(directory)
    builders.validate_desktop_directory(directory, "4.0.0")

    metadata = directory / "_internal/powers_tool-4.0.0.dist-info/METADATA"
    metadata.write_text(
        "Metadata-Version: 2.1\nName: powers-tool\nVersion: 9.0.0\n",
        encoding="utf-8",
    )
    with pytest.raises(RuntimeError, match="Version: 4.0.0"):
        builders.validate_desktop_directory(directory, "4.0.0")

    metadata.write_text(
        "Metadata-Version: 2.1\nName: powers-tool\nVersion: 4.0.0\n",
        encoding="utf-8",
    )
    duplicate = directory / "_internal/powers_tool-9.0.0.dist-info/METADATA"
    duplicate.parent.mkdir(parents=True)
    duplicate.write_text(
        "Metadata-Version: 2.1\nName: powers-tool\nVersion: 9.0.0\n",
        encoding="utf-8",
    )
    with pytest.raises(RuntimeError, match="exactly one"):
        builders.validate_desktop_directory(directory, "4.0.0")

    duplicate.unlink()
    metadata.unlink()
    with pytest.raises(RuntimeError, match="exactly one"):
        builders.validate_desktop_directory(directory, "4.0.0")


def test_desktop_builder_refuses_linked_dist_ancestor(source_repo, tmp_path_factory):
    # Regression: dist itself is a symlink/junction to outside the source
    # tree while its children are ordinary directories. Cleanup must be
    # refused before anything is deleted, preserving external sentinels.
    root = source_repo
    external = tmp_path_factory.mktemp("desktop-linked-dist")
    for name in ("desktop", "powers-tool"):
        (external / name).mkdir()
        (external / name / "sentinel.txt").write_text("keep", encoding="utf-8")
    link = root / "dist"
    make_link(link, external)
    calls = []
    try:
        with pytest.raises(RuntimeError, match="linked"):
            builders.build_desktop(
                invoke=lambda *args, **kwargs: calls.append(args),
                require_windows=False,
                bundle_builder=lambda *args, **kwargs: calls.append(args),
            )
        assert calls == []
        for name in ("desktop", "powers-tool"):
            assert (external / name / "sentinel.txt").read_text(
                encoding="utf-8"
            ) == "keep"
    finally:
        remove_link(link)


def test_desktop_builder_stops_when_npm_step_fails(source_repo):
    calls = []

    def invoke(name, *args, **kwargs):
        calls.append(name)
        raise RuntimeError("npm failed")

    def bundle_builder(dist, work, source, *, invoke):
        make_bundle_files(source / "dist/powers-tool", desktop=False)

    with pytest.raises(RuntimeError, match="npm failed"):
        builders.build_desktop(
            invoke=invoke,
            require_windows=False,
            bundle_builder=bundle_builder,
        )
    assert calls == ["npm-ci"]


def test_release_build_uses_one_snapshot_and_never_overwrites(source_repo):
    root = source_repo
    calls = []

    def invoke(name, *args, **kwargs):
        assert name == "build-distributions"
        source, destination = args[3], args[5]
        assert source != root
        assert (source / "marker.txt").read_text(encoding="utf-8") == "original"
        calls.append(source)
        fake_distribution_build(destination)
        # The Desktop builder must use the same snapshot, not the working tree.
        (root / "marker.txt").write_text("changed", encoding="utf-8")
        return ""

    def desktop_builder(source, *, invoke):
        assert source == calls[0]
        assert (source / "marker.txt").read_text(encoding="utf-8") == "original"
        calls.append(source)
        make_bundle_files(source / "dist/desktop/win-unpacked")

    directory = builders.build_release(
        root / ".tmp_tests/release",
        invoke=invoke,
        require_windows=False,
        desktop_builder=desktop_builder,
    )
    assert directory == root / ".tmp_tests/release/4.0.0"
    assert len(calls) == 2
    assert len(verify_assets(directory, "4.0.0")) == 4
    with pytest.raises(RuntimeError, match="refusing to overwrite"):
        builders.build_release(
            root / ".tmp_tests/release",
            invoke=invoke,
            require_windows=False,
            desktop_builder=desktop_builder,
        )
    assert len(calls) == 2


def test_release_build_from_provided_snapshot_keeps_intermediates_there(source_repo):
    root = source_repo
    commit = builders.clean_head()
    snapshot = builders.snapshot(root / ".tmp_tests/run/source", commit=commit)
    (root / "marker.txt").write_text("changed after commit", encoding="utf-8")
    assert (snapshot / "marker.txt").read_text(encoding="utf-8") == "original"

    def invoke(name, *args, **kwargs):
        assert args[3] == snapshot
        fake_distribution_build(args[5])
        return ""

    def desktop_builder(source, *, invoke):
        assert source == snapshot
        make_bundle_files(source / "dist/desktop/win-unpacked")

    directory = builders.build_release(
        root / ".tmp_tests/run/artifacts/release",
        "4.0.0",
        source_root=snapshot,
        invoke=invoke,
        require_windows=False,
        desktop_builder=desktop_builder,
    )
    assert directory == root / ".tmp_tests/run/artifacts/release/4.0.0"
    assert (snapshot / "dist/desktop/win-unpacked").is_dir()
    assert not (root / "dist").exists()
    assert not (root / "build").exists()


@pytest.mark.parametrize("artifact", ["wheel_metadata", "sdist_metadata"])
@pytest.mark.parametrize(
    "missing, message",
    [
        (b"Requires-Dist: Example_Package>=1\n", "dependency metadata"),
        (b"Provides-Extra: all\n", "extra metadata"),
        (
            b'Requires-Dist: Windows_Package; sys_platform == "win32" and extra == "dev"\n',
            "dependency metadata",
        ),
    ],
)
def test_distribution_metadata_rejects_missing_declarations(
    source_repo, artifact, missing, message
):
    destination = source_repo / ".tmp_tests/metadata"
    destination.mkdir(parents=True)
    fake_distribution_build(destination)
    builders.check_distribution_metadata(destination, "4.0.0")
    fake_distribution_build(
        destination, **{artifact: DISTRIBUTION_METADATA.replace(missing, b"")}
    )
    with pytest.raises(RuntimeError, match=message):
        builders.check_distribution_metadata(destination, "4.0.0")


def test_source_version_and_output_guards(source_repo, tmp_path_factory):
    root = source_repo
    assert builders.clean_head()
    assert builders.version_of() == "4.0.0"
    assert builders.check_versions() == "4.0.0"
    with pytest.raises(RuntimeError):
        builders.version_of(requested="9.0.0")
    with pytest.raises(RuntimeError):
        builders.output_path(root / ".." / "outside")

    (root / "uv.lock").write_text(
        (root / "uv.lock").read_text(encoding="utf-8").replace("4.0.0", "3.0.0"),
        encoding="utf-8",
    )
    with pytest.raises(RuntimeError, match="uv.lock"):
        builders.check_versions()
    git_at(root, "checkout", "--", "uv.lock")

    (root / "desktop/package-lock.json").write_text(
        '{"version":"3.0.0","packages":{"":{"version":"3.0.0"},'
        '"node_modules/electron":{"version":"43.9.0"}}}',
        encoding="utf-8",
    )
    with pytest.raises(RuntimeError):
        builders.version_of()
    with pytest.raises(RuntimeError):
        builders.clean_head()
    git_at(root, "checkout", "--", "desktop/package-lock.json")

    # A linked .tmp_tests ancestor must be refused before creating output.
    outside = tmp_path_factory.mktemp("release-outside")
    link = root / ".tmp_tests"
    make_link(link, outside)
    try:
        with pytest.raises(RuntimeError, match="Linked output paths"):
            builders.output_path(link / "acceptance", link)
        with pytest.raises(RuntimeError):
            tool.acceptance(link / "acceptance")
        assert not list(outside.iterdir())
    finally:
        remove_link(link)


def test_acceptance_early_rejection_creates_no_output(source_repo):
    root = source_repo
    (root / "marker.txt").write_text("dirty", encoding="utf-8")
    output = root / ".tmp_tests/release_acceptance"
    with pytest.raises(RuntimeError, match="clean source worktree"):
        tool.acceptance(output)
    assert not output.exists()

    git_at(root, "checkout", "--", "marker.txt")
    for bad in ("dist/release_acceptance", ".git/release_acceptance", "../outside"):
        with pytest.raises(RuntimeError, match=r"must stay under.*\.tmp_tests"):
            tool.acceptance(bad)
    assert not (root / "dist").exists()
    assert not (root / ".tmp_tests").exists()


@pytest.mark.parametrize(
    "failure, failed_stage",
    [
        (None, None),
        ("environment", "required-tools"),
        ("tests", "tests"),
        ("wheel", "wheel-install"),
        ("cli_version", "packaged-smoke"),
        ("manifest", "packaged-smoke"),
        ("worker", "packaged-smoke"),
        ("host", "packaged-smoke"),
        ("preflight", "preflight"),
    ],
)
def test_acceptance_report_and_staging(source_repo, monkeypatch, failure, failed_stage):
    root = source_repo
    calls = []

    class FakeRunner:
        def __init__(self, run_root=None):
            self.commands = []
            self.env = {}
            self.python_version = None

        def __call__(self, name, *args, **kwargs):
            calls.append(name)
            self.commands.append(
                {
                    "name": name,
                    "command": " ".join(str(arg) for arg in args),
                    "working_directory": ".",
                    # Mirror the real Runner: python commands record
                    # the interpreter path separately.
                    "interpreter": (
                        str(args[0]) if kwargs.get("python") and args else ""
                    ),
                    "basetemp": (
                        str(args[args.index("--basetemp") + 1])
                        if "--basetemp" in args
                        else ""
                    ),
                    "python_version": None,
                    "exit_code": 0,
                    "duration_ms": 1,
                    "output_tail": "",
                }
            )

            def fail(message):
                self.commands[-1]["exit_code"] = 1
                raise RuntimeError(message)

            if name == "python-metadata":
                return "3\n13\n3.13.0 fixture\n" + str(root / ".venv/Scripts/python.exe")
            if name == "uv-lock-check" and failure == "environment":
                fail("fixture environment not synchronized")
            if name == "pytest-full-no-hardware":
                # The formal gate is fixed: complete suite, no hardware, once.
                assert args[1:-2] == tool.FULL_TEST_COMMAND
                assert args[-2] == "--basetemp"
                assert Path(args[-1]).name == "pytest-no-hardware"
                if failure == "tests":
                    fail("fixture tests failed")
            if name.startswith("create-") and name.endswith("-environment"):
                environment = Path(args[2])
                (environment / "Scripts").mkdir(parents=True)
                (environment / "Scripts/python.exe").write_bytes(b"python")
                for entry in tool.ENTRY_POINTS:
                    (environment / "Scripts" / f"{entry}.exe").write_bytes(b"entry")
            for kind in ("wheel", "sdist"):
                for entry in tool.ENTRY_POINTS:
                    if name == f"{kind}-{entry}-version":
                        return f"{entry} 4.0.0"
                    if name == f"{kind}-{entry}-help":
                        return f"usage: {entry} [-h]"
            if name == "inspect-windows-bundle":
                assert "--desktop-root" in args
            if name == "packaged-cli-version":
                return "wrong" if failure == "cli_version" else "powers-tool 4.0.0"
            if name == "packaged-cli-help":
                return "usage: powers-tool [-h]"
            if name == "packaged-cli-manifest":
                if failure == "manifest":
                    return "{}"
                return json.dumps(
                    {
                        "event": "tool_manifest",
                        "schema_version": 2,
                        "tool_id": "powers",
                        "tool_version": "4.0.0",
                        "worker_protocol": {
                            "compatibility_policy": "v3-only",
                            "schema_versions": [3],
                        },
                    }
                )
            if name == "packaged-cli-simulate":
                return json.dumps({"ok": True})
            if name == "packaged-webui-launcher-version":
                return ""
            if name == "preflight-cli-all-smoke":
                assert "-Target" in args and "all" in args
                assert "smoke" in args
                if failure == "preflight":
                    fail("fixture preflight failed")
            if name == "preflight-cli-deep-representatives":
                assert "deep" in args
            if name == "live-cli-plan-only":
                assert "-PlanOnly" in args and "-SkipExternalPreflight" in args
                assert "SIM::E36312A" in args
            if failure == "wheel" and name == "install-final-wheel":
                fail("fixture wheel install failed")
            return ""

    def fake_build(release_root, version, source_root=None, invoke=None):
        calls.append("build")
        assert source_root is not None
        assert (source_root / "marker.txt").read_text(encoding="utf-8") == "original"
        directory = release_root / version
        directory.mkdir(parents=True)
        fake_distribution_build(directory)
        bundle = root / ".tmp_tests/built"
        make_bundle_files(bundle)
        tool_release_zip = directory / release_names(version)[0]
        from release_artifacts import create_windows_zip

        create_windows_zip(bundle, tool_release_zip, version)
        write_checksums(directory, version)
        # The shared builder records its own commands in the real flow.
        for name in (
            "build-distributions",
            "build-windows-bundle",
            "npm-ci",
            "npm-check",
            "npm-dist-win",
        ):
            invoke(name)
        return directory

    monkeypatch.setattr(tool, "Runner", FakeRunner)
    monkeypatch.setattr(tool, "windows", lambda: None)
    monkeypatch.setattr(tool, "require_project_python", lambda: None)
    monkeypatch.setattr(tool, "build_release", fake_build)

    def worker(*args):
        if failure == "worker":
            raise RuntimeError("fixture worker failed")

    def host(*args):
        if failure == "host":
            raise RuntimeError("fixture host failed")

    monkeypatch.setattr(runtime_smoke, "worker_smoke", worker)
    monkeypatch.setattr(runtime_smoke, "host_smoke", host)

    output = root / ".tmp_tests/acceptance"
    if failure:
        with pytest.raises(RuntimeError):
            tool.acceptance(output)
    else:
        tool.acceptance(output)
    report_path, = output.glob("*/report.json")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert (report_path.parent / "summary.md").is_file()
    assert calls.count("uv-lock-check") == 1
    assert calls.count("pytest-full-no-hardware") == (
        0 if failure == "environment" else 1
    )
    assert calls.count("build") == (0 if failure in {"environment", "tests"} else 1)
    assert report["schema_version"] == 1
    assert report["kind"] == "powers-tool-release-acceptance"
    assert report["acceptance_mode"] == "committed-clean-head"
    assert "test_mode" not in report
    assert "test_evidence" not in report
    commit = builders.clean_head()
    destination = root / ".tmp_tests/staged"
    stages = {item["name"]: item["status"] for item in report["stages"]}
    assert stages["draft-release"] == "NOT RUN"
    if failure:
        assert report["ok"] is False
        assert report["full_acceptance_completed"] is False
        assert report["failed_step"] == failed_stage
        assert stages[failed_stage] == "FAIL"
        later = tool.STAGES[tool.STAGES.index(failed_stage) + 1 :]
        assert all(stages[name] == "NOT RUN" for name in later)
        assert report["pytest"]["status"] == (
            "NOT RUN"
            if failure == "environment"
            else "FAIL"
            if failure == "tests"
            else "PASS"
        )
        with pytest.raises(RuntimeError):
            tool.stage(output, destination, "4.0.0", commit)
        assert not destination.exists()
    else:
        assert report["ok"] is True
        assert report["full_acceptance_completed"] is True
        assert report["pytest"]["status"] == "PASS"
        assert all(
            stages[name] == "PASS" for name in tool.STAGES[:-1]
        )
        assert set(report["artifact_hashes"]) == set(release_names("4.0.0"))
        assert report["build_artifacts"] == [
            f"artifacts/release/4.0.0/{name}" for name in release_names("4.0.0")
        ]
        for name in (
            "preflight-cli-all-smoke",
            "preflight-cli-deep-representatives",
            "live-cli-plan-only",
        ):
            assert calls.count(name) == 1
        tool.stage(output, destination, "4.0.0", commit)
        tool.verify_accepted(destination, report_path, "4.0.0", commit)
        with pytest.raises(RuntimeError):
            tool.verify_accepted(destination, report_path, "4.0.0", "b" * 40)
        with pytest.raises(RuntimeError):
            tool.verify_accepted(destination, report_path, "3.0.0", commit)
        # Recomputed checksums cannot substitute different originals.
        (destination / release_names("4.0.0")[0]).write_bytes(b"replacement")
        (destination / "checksums.txt").unlink()
        write_checksums(destination, "4.0.0")
        with pytest.raises(ValueError):
            tool.verify_accepted(destination, report_path, "4.0.0", commit)


def _valid_report(commit, hashes):
    report = {
        "schema_version": 1,
        "kind": "powers-tool-release-acceptance",
        "ok": True,
        "acceptance_mode": "committed-clean-head",
        "full_acceptance_completed": True,
        "source_commit": commit,
        "source_branch": "main",
        "project_version": "4.0.0",
        "distribution_name": "powers-tool",
        "python": {
            "requested_interpreter": ".venv\\Scripts\\python.exe",
            "resolved_interpreter": "python",
            "actual_version": "3.13.0 fixture",
            "actual_major": 3,
            "actual_minor": 13,
        },
        "initial_worktree_status": [],
        "final_worktree_status": [],
        "failed_step": None,
        "failure_message": None,
        "hardware_touched": False,
        "support_metadata_changed": False,
        "evidence_changed": False,
        "repository_renamed": False,
        "stages": [
            {
                "name": name,
                "status": "PASS",
                "exit_code": 0,
                "duration_seconds": 1.0,
            }
            for name in tool.STAGES[:-1]
        ]
        + [
            {
                "name": "draft-release",
                "status": "NOT RUN",
                "exit_code": None,
                "duration_seconds": None,
            }
        ],
        "pytest": {
            "command": "python "
            + " ".join(tool.FULL_TEST_COMMAND)
            + " --basetemp <run>/pytest-no-hardware",
            "status": "PASS",
            "exit_code": 0,
            "duration_seconds": 12.0,
        },
        "commands": [
            {
                "name": name,
                "command": (
                    "python "
                    + " ".join(tool.FULL_TEST_COMMAND)
                    + " --basetemp run/r_0123abcd/pytest-no-hardware"
                    if name == "pytest-full-no-hardware"
                    else name
                ),
                "interpreter": "python" if name == "pytest-full-no-hardware" else "",
                "basetemp": (
                    "run/r_0123abcd/pytest-no-hardware"
                    if name == "pytest-full-no-hardware"
                    else ""
                ),
                "exit_code": 0,
                "duration_ms": 1,
            }
            for name in sorted(tool.REQUIRED_COMMANDS)
        ],
        "build_artifacts": [
            f"artifacts/release/4.0.0/{name}" for name in release_names("4.0.0")
        ],
        "artifact_hashes": hashes,
    }
    for field, names in tool.required_checks("4.0.0").items():
        report[field] = [{"name": name, "passed": True} for name in sorted(names)]
    return report


def test_desktop_builder_rejects_extra_bundle_root_file_before_merge(source_repo):
    root = source_repo
    calls = []

    def bundle_builder(dist, work, source, *, invoke):
        make_bundle_files(source / "dist/powers-tool", desktop=False)
        (source / "dist/powers-tool/extra.txt").write_text("extra", encoding="utf-8")

    with pytest.raises(RuntimeError, match="exactly"):
        builders.build_desktop(
            invoke=lambda name, *args, **kwargs: calls.append(name),
            require_windows=False,
            bundle_builder=bundle_builder,
        )
    # Rejected before npm and before any merge into a Desktop directory.
    assert calls == []
    assert not (root / "dist/desktop/win-unpacked/extra.txt").exists()


def test_ordinary_snapshot_includes_untracked_source_but_not_ignored(source_repo):
    root = source_repo
    module = root / "src/powers_tool_core/new_module.py"
    module.parent.mkdir(parents=True)
    module.write_text("VALUE = 1\n", encoding="utf-8")
    (root / ".env").write_text("SECRET=1\n", encoding="utf-8")
    exclude = root / ".git/info/exclude"
    exclude.write_text(exclude.read_text(encoding="utf-8") + ".env\n", encoding="utf-8")

    snapshot = builders.snapshot(root / ".tmp_tests/ordinary-snapshot")
    assert (snapshot / "src/powers_tool_core/new_module.py").is_file()
    assert not (snapshot / ".env").exists()

    commit = builders.git("rev-parse", "HEAD")
    committed = builders.snapshot(root / ".tmp_tests/committed-snapshot", commit=commit)
    assert not (committed / "src/powers_tool_core/new_module.py").exists()


@pytest.mark.parametrize(
    "mutate",
    [
        lambda report: report.update(schema_version=True),
        lambda report: report.update(ok=1),
        lambda report: report.update(full_acceptance_completed=1),
        lambda report: report.update(hardware_touched=0),
        lambda report: report.pop("failed_step"),
        lambda report: report.pop("failure_message"),
        lambda report: report.update(failed_step="tests"),
        lambda report: report["pytest"].update(
            command="python -m pytest tests/packaging -q"
        ),
        lambda report: report["pytest"].pop("duration_seconds"),
        lambda report: report["pytest"].update(duration_seconds=True),
        lambda report: report["pytest"].update(exit_code=False),
        lambda report: report["pytest"].update(status="FAIL"),
        lambda report: report["commands"].append(
            {
                "name": "pytest-full-no-hardware",
                "command": "python "
                + " ".join(tool.FULL_TEST_COMMAND)
                + " --basetemp run/r_0123abcd/pytest-no-hardware",
                "interpreter": "python",
                "basetemp": "run/r_0123abcd/pytest-no-hardware",
                "exit_code": 0,
                "duration_ms": 1,
            }
        ),
        lambda report: [
            command.update(command="python -m pytest tests/packaging -q")
            for command in report["commands"]
            if command["name"] == "pytest-full-no-hardware"
        ],
        # The fixed command plus extra selection arguments still narrows
        # the suite, so substring containment must not accept it.
        lambda report: [
            command.update(
                command=command["command"].replace(
                    " --basetemp", " -k reviewer_subset --basetemp"
                )
            )
            for command in report["commands"]
            if command["name"] == "pytest-full-no-hardware"
        ],
        lambda report: [
            command.update(
                command=command["command"].replace(
                    " --basetemp", " --ignore=tests/core --basetemp"
                )
            )
            for command in report["commands"]
            if command["name"] == "pytest-full-no-hardware"
        ],
        lambda report: [
            command.update(
                command=command["command"].replace(
                    "run/r_0123abcd/pytest-no-hardware",
                    "elsewhere/pytest-no-hardware",
                )
            )
            for command in report["commands"]
            if command["name"] == "pytest-full-no-hardware"
        ],
        # Extra selection arguments hidden inside the basetemp segment
        # must not pass: --basetemp would only consume "run" literally.
        lambda report: [
            command.update(
                command=command["command"].replace(
                    "--basetemp run/r_0123abcd/pytest-no-hardware",
                    "--basetemp run -k reviewer_subset"
                    "/r_0123abcd/pytest-no-hardware",
                )
            )
            for command in report["commands"]
            if command["name"] == "pytest-full-no-hardware"
        ],
        lambda report: [
            command.pop("basetemp")
            for command in report["commands"]
            if command["name"] == "pytest-full-no-hardware"
        ],
        lambda report: [
            command.update(basetemp="elsewhere/pytest-no-hardware")
            for command in report["commands"]
            if command["name"] == "pytest-full-no-hardware"
        ],
        lambda report: report["pytest"].update(duration_seconds=float("inf")),
        lambda report: report["commands"][0].update(duration_ms=float("inf")),
        lambda report: [
            command.update(exit_code=False) for command in report["commands"][:1]
        ],
        lambda report: report["stages"][0].update(duration_seconds=None),
        lambda report: report["stages"][0].update(exit_code=False),
        lambda report: report.update(artifact_hashes={"x": "0" * 64}),
    ],
)
def test_validate_report_rejects_malformed_success_report(mutate):
    hashes = {name: "0" * 64 for name in release_names("4.0.0")}
    report = _valid_report("a" * 40, hashes)
    assert tool.validate_report(report, "4.0.0", "a" * 40) == hashes
    mutate(report)
    with pytest.raises(RuntimeError):
        tool.validate_report(report, "4.0.0", "a" * 40)


def test_validate_report_accepts_windows_full_command_shape():
    # The real recorded command carries the .venv interpreter path and
    # this run's basetemp with Windows separators; exact validation
    # must still accept that shape.
    hashes = {name: "0" * 64 for name in release_names("4.0.0")}
    report = _valid_report("a" * 40, hashes)
    interpreter = r"C:\repo\.venv\Scripts\python.exe"
    for command in report["commands"]:
        if command["name"] == "pytest-full-no-hardware":
            command["interpreter"] = interpreter
            command["basetemp"] = (
                r"C:\repo with spaces\.tmp_tests\acceptance\r_0123abcd"
                r"\pytest-no-hardware"
            )
            command["command"] = (
                interpreter
                + " "
                + " ".join(tool.FULL_TEST_COMMAND)
                + " --basetemp "
                + command["basetemp"]
            )
    assert tool.validate_report(report, "4.0.0", "a" * 40) == hashes


def test_stage_copy_failure_leaves_no_partial_destination(source_repo, monkeypatch):
    root = source_repo
    commit = builders.clean_head()
    run = root / ".tmp_tests/acceptance/run1"
    artifacts = run / "artifacts/release/4.0.0"
    artifacts.mkdir(parents=True)
    for name in release_names("4.0.0")[:-1]:
        (artifacts / name).write_bytes(name.encode("utf-8"))
    hashes = write_checksums(artifacts, "4.0.0")
    (run / "report.json").write_text(
        json.dumps(_valid_report(commit, hashes)), encoding="utf-8"
    )
    (run / "summary.md").write_text("summary\n", encoding="utf-8")
    destination = root / ".tmp_tests/staged"

    real_copy2 = shutil.copy2
    attempts = {"count": 0}

    def flaky_copy2(source, target):
        attempts["count"] += 1
        if attempts["count"] == 2:
            raise OSError("injected copy failure")
        return real_copy2(source, target)

    monkeypatch.setattr(tool.shutil, "copy2", flaky_copy2)
    with pytest.raises(OSError, match="injected copy failure"):
        tool.stage(root / ".tmp_tests/acceptance", destination, "4.0.0", commit)
    assert not destination.exists()
    assert list(destination.parent.glob(".staged.stage-*")) == []

    monkeypatch.setattr(tool.shutil, "copy2", real_copy2)
    tool.stage(root / ".tmp_tests/acceptance", destination, "4.0.0", commit)
    assert {path.name for path in destination.iterdir()} == set(release_names("4.0.0"))
    tool.verify_accepted(destination, run / "report.json", "4.0.0", commit)
    with pytest.raises(RuntimeError, match="already exists"):
        tool.stage(root / ".tmp_tests/acceptance", destination, "4.0.0", commit)


def test_powershell_entries_are_thin_wrappers():
    entries = {
        BUILD_WINDOWS_BUNDLE: ('[string]$DistPath = "dist"', " bundle "),
        BUILD_DESKTOP: (" desktop",),
        BUILD_RELEASE: (
            "[string]$Version",
            '[string]$ReleaseRoot = "release"',
            '"release"',
        ),
        SCRIPT: ('[string]$OutputRoot = ".tmp_tests\\release_acceptance"', " acceptance "),
    }
    for path, contracts in entries.items():
        script = path.read_text(encoding="utf-8")
        for contract in contracts:
            assert contract in script, (path, contract)
        assert "release_tool.py" in script
        assert "exit $LASTEXITCODE" in script
        # No second PowerShell build/acceptance implementation remains.
        for forbidden in (
            "PyInstaller",
            "npm",
            "Compress-Archive",
            "Expand-Archive",
            "Get-FileHash",
            "build_windows_bundle.ps1",
            "build_desktop.ps1",
            "build_release.ps1",
            "Remove-Item",
        ):
            assert forbidden not in script, (path, forbidden)
    # Empty param() keeps the no-parameter entry contract; CmdletBinding
    # on every entry makes PowerShell reject unknown parameters before
    # any build starts instead of collecting them into $args.
    for path in entries:
        assert path.read_text(encoding="utf-8").startswith(
            "[CmdletBinding()]\nparam("
        ), path
    assert "TestMode" not in SCRIPT.read_text(encoding="utf-8")
    assert "test_mode" not in SCRIPT.read_text(encoding="utf-8")


def _powershell() -> str:
    executable = shutil.which("powershell.exe")
    if executable is None:
        pytest.skip("Windows PowerShell is required for entry-point behavior tests")
    return executable


def _run_entry(script: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            _powershell(),
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(script),
            *arguments,
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        check=False,
    )


@pytest.mark.windows_powershell
def test_powershell_entries_reject_invalid_paths_and_parameters():
    # These rejections happen before any build or acceptance output is
    # created, so they are safe to run in the real checkout.
    cases = [
        (SCRIPT, ("-OutputRoot", "dist/release_acceptance"), ".tmp_tests"),
        (BUILD_WINDOWS_BUNDLE, ("-DistPath", "../outside"), "permitted root"),
        (BUILD_RELEASE, ("-Version", "9.0.0"), "does not match"),
        (BUILD_RELEASE, ("-ReleaseRoot", "../outside"), "permitted root"),
        (BUILD_DESKTOP, ("-UnknownParameter", "x"), ""),
        (BUILD_WINDOWS_BUNDLE, ("-UnknownParameter", "x"), ""),
        (SCRIPT, ("-UnknownParameter", "x"), ""),
    ]
    rejected_output_existed = (ROOT / "dist" / "release_acceptance").exists()
    for script, arguments, expected in cases:
        result = _run_entry(script, *arguments)
        assert result.returncode != 0, (script, arguments, result.stdout)
        if expected:
            assert expected in result.stdout + result.stderr, (
                script,
                arguments,
                result.stdout + result.stderr,
            )
    assert (ROOT / "dist" / "release_acceptance").exists() == rejected_output_existed


def test_desktop_package_matches_canonical_version_and_uses_directory_builder():
    package = json.loads(DESKTOP_PACKAGE.read_text(encoding="utf-8"))
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
        "project"
    ]
    package_lock = json.loads(
        (DESKTOP_PACKAGE.parent / "package-lock.json").read_text(encoding="utf-8")
    )
    canonical_version = project["version"]

    assert package["version"] == canonical_version
    assert package_lock["version"] == canonical_version
    assert package_lock["packages"][""]["version"] == canonical_version
    assert (
        package["devDependencies"]["electron"]
        == package_lock["packages"]["node_modules/electron"]["version"]
    )
    assert package["scripts"]["dist:win"] == "electron-builder --dir --win --x64"
    assert package["build"]["directories"]["output"] == "../dist/desktop"
    assert package["build"]["files"] == ["main.cjs"]
    assert package["build"]["win"]["icon"] == "assets/powers-icon.ico"
    assert "electron-builder" in package["devDependencies"]
    assert "portable" not in package




def _run(command, *, cwd, check=True, env=None):
    return subprocess.run(
        command,
        cwd=cwd,
        check=check,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )


def _write_distribution_fixture(
    dist_dir: Path,
    *,
    artifact_version: str,
    metadata_version: str | None = None,
    sdist_root_version: str | None = None,
    include_sdist: bool = True,
) -> None:
    dist_dir.mkdir(parents=True, exist_ok=True)
    metadata_version = metadata_version or artifact_version
    dist_info = f"powers_tool-{artifact_version}.dist-info"
    wheel = dist_dir / f"powers_tool-{artifact_version}-py3-none-any.whl"
    metadata = (
        "Metadata-Version: 2.4\n"
        "Name: powers-tool\n"
        f"Version: {metadata_version}\n"
        "Requires-Python: >=3.10\n"
    )
    entry_points = (
        "[console_scripts]\n"
        "powers-tool = powers_tool_cli.cli:main\n"
        "powers-tool-webui = powers_tool_webui.server:main\n"
        "powers-tool-webui-launcher = powers_tool_webui.launcher:main\n"
    )
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr(f"{dist_info}/METADATA", metadata)
        archive.writestr(f"{dist_info}/entry_points.txt", entry_points)
        for package in ("powers_tool_core", "powers_tool_cli", "powers_tool_webui"):
            archive.writestr(f"{package}/__init__.py", "")
        archive.writestr(
            "powers_tool_core/build_profile.py",
            "PRODUCT_BUILD_IDENTITY = ProductBuildIdentity(profile=BuildProfile.PRODUCT)\n",
        )
        for filename in (
            "index.html",
            "styles.css",
            "app.js",
            "help/webui.html",
            "help/webui.zh-TW.html",
            "help/supported-models.html",
            "help/supported-models.zh-TW.html",
            "help/help.css",
        ):
            archive.writestr(f"powers_tool_webui/static/{filename}", filename)
        for filename in (
            "cli.html",
            "cli.zh-TW.html",
            "supported-models.html",
            "supported-models.zh-TW.html",
            "help.css",
        ):
            archive.writestr(f"powers_tool_cli/help/{filename}", filename)

    if not include_sdist:
        return
    root = f"powers_tool-{sdist_root_version or artifact_version}"
    with tarfile.open(dist_dir / f"powers_tool-{artifact_version}.tar.gz", "w:gz") as archive:
        for package in ("powers_tool_core", "powers_tool_cli", "powers_tool_webui"):
            _add_tar_text(archive, f"{root}/src/{package}/__init__.py", "")
        _add_tar_text(
            archive,
            f"{root}/src/powers_tool_core/build_profile.py",
            "PRODUCT_BUILD_IDENTITY = ProductBuildIdentity(profile=BuildProfile.PRODUCT)\n",
        )
        for filename in (
            "index.html",
            "styles.css",
            "app.js",
            "help/webui.html",
            "help/webui.zh-TW.html",
            "help/supported-models.html",
            "help/supported-models.zh-TW.html",
            "help/help.css",
        ):
            _add_tar_text(
                archive,
                f"{root}/src/powers_tool_webui/static/{filename}",
                filename,
            )
        for filename in (
            "cli.html",
            "cli.zh-TW.html",
            "supported-models.html",
            "supported-models.zh-TW.html",
            "help.css",
        ):
            _add_tar_text(
                archive,
                f"{root}/src/powers_tool_cli/help/{filename}",
                filename,
            )


def _add_tar_text(archive: tarfile.TarFile, name: str, text: str) -> None:
    payload = text.encode("utf-8")
    info = tarfile.TarInfo(name)
    info.size = len(payload)
    archive.addfile(info, io.BytesIO(payload))


def _run_distribution_inspector(
    dist_dir: Path, *arguments: str, inspector: Path | None = None
) -> subprocess.CompletedProcess[str]:
    return _run(
        [
            sys.executable,
            str(inspector or PACKAGING_DIR / "inspect_distribution.py"),
            *arguments,
            str(dist_dir),
        ],
        cwd=ROOT,
        check=False,
    )


class _FakePyz:
    def __init__(self, names: set[str]) -> None:
        self.toc = names


class _FakeCArchive:
    def __init__(
        self,
        *,
        pyz_names: set[str] | None = None,
    ) -> None:
        self.toc = {"PYZ.pyz": None}
        if pyz_names is None:
            self.pyz_names: set[str] = {
                "powers_tool_core",
                "powers_tool_core.driver",
                "powers_tool_cli",
                "powers_tool_cli.cli",
                "powers_tool_webui",
                "powers_tool_webui.server",
                "pyvisa_py",
                "pyvisa_py.highlevel",
                "psutil",
                "psutil._common",
                "zeroconf",
                "zeroconf._core",
                "ifaddr",
                "ifaddr._win32",
            }
        else:
            self.pyz_names = pyz_names

    def open_embedded_archive(self, name: str) -> _FakePyz:
        assert name == "PYZ.pyz"
        return _FakePyz(self.pyz_names)



def test_distribution_inspector_accepts_matching_explicit_future_version(
    tmp_path: Path,
) -> None:
    dist_dir = tmp_path / "dist"
    _write_distribution_fixture(dist_dir, artifact_version="3.4.5")

    result = _run_distribution_inspector(
        dist_dir, "--expected-version", "3.4.5"
    )

    assert result.returncode == 0, result.stdout + result.stderr


def test_distribution_inspector_rejects_mismatching_metadata(tmp_path: Path) -> None:
    dist_dir = tmp_path / "dist"
    _write_distribution_fixture(
        dist_dir, artifact_version="3.4.5", metadata_version="2.0.0"
    )

    result = _run_distribution_inspector(
        dist_dir, "--expected-version", "3.4.5"
    )

    assert result.returncode != 0
    assert "expected wheel metadata version '3.4.5'" in result.stderr
    assert "Version: 2.0.0" in result.stderr


def test_distribution_inspector_rejects_mismatching_artifact_filenames(
    tmp_path: Path,
) -> None:
    dist_dir = tmp_path / "dist"
    _write_distribution_fixture(dist_dir, artifact_version="2.0.0")

    result = _run_distribution_inspector(
        dist_dir, "--expected-version", "3.4.5"
    )

    assert result.returncode != 0
    assert "expected wheel filename 'powers_tool-3.4.5-py3-none-any.whl'" in result.stderr
    assert "powers_tool-2.0.0-py3-none-any.whl" in result.stderr


def test_distribution_inspector_rejects_mismatching_sdist_filename(
    tmp_path: Path,
) -> None:
    dist_dir = tmp_path / "dist"
    _write_distribution_fixture(dist_dir, artifact_version="3.4.5")
    (dist_dir / "powers_tool-3.4.5.tar.gz").rename(
        dist_dir / "powers_tool-2.0.0.tar.gz"
    )

    result = _run_distribution_inspector(
        dist_dir, "--expected-version", "3.4.5"
    )

    assert result.returncode != 0
    assert "expected sdist filename 'powers_tool-3.4.5.tar.gz'" in result.stderr
    assert "powers_tool-2.0.0.tar.gz" in result.stderr


def test_distribution_inspector_rejects_mismatching_sdist_root(tmp_path: Path) -> None:
    dist_dir = tmp_path / "dist"
    _write_distribution_fixture(
        dist_dir, artifact_version="3.4.5", sdist_root_version="2.0.0"
    )

    result = _run_distribution_inspector(
        dist_dir, "--expected-version", "3.4.5"
    )

    assert result.returncode != 0
    assert "expected sdist root 'powers_tool-3.4.5'" in result.stderr
    assert "powers_tool-2.0.0" in result.stderr


def test_distribution_inspector_wheel_only_accepts_explicit_version(
    tmp_path: Path,
) -> None:
    dist_dir = tmp_path / "dist"
    _write_distribution_fixture(
        dist_dir, artifact_version="3.4.5", include_sdist=False
    )

    result = _run_distribution_inspector(
        dist_dir, "--wheel-only", "--expected-version", "3.4.5"
    )

    assert result.returncode == 0, result.stdout + result.stderr


def test_distribution_inspector_resolves_future_version_from_fixture_pyproject(
    tmp_path: Path,
) -> None:
    repository = tmp_path / "repository"
    packaging = repository / "tests" / "packaging"
    packaging.mkdir(parents=True)
    (repository / "pyproject.toml").write_text(
        '[project]\nname = "powers-tool"\nversion = "3.4.5"\n', encoding="utf-8"
    )
    for name in ("_inspector_utils.py", "inspect_distribution.py"):
        shutil.copy2(PACKAGING_DIR / name, packaging / name)
    dist_dir = repository / "dist"
    _write_distribution_fixture(dist_dir, artifact_version="3.4.5")

    result = _run_distribution_inspector(
        dist_dir, inspector=packaging / "inspect_distribution.py"
    )

    assert result.returncode == 0, result.stdout + result.stderr


def test_pyinstaller_cli_inspects_cli_launcher_and_host_executables(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    archive = _FakeCArchive()
    calls: list[str] = []

    def fake_reader(path: str):
        calls.append(Path(path).name)
        return archive

    monkeypatch.setattr(inspect_pyinstaller, "CArchiveReader", fake_reader)
    assert inspect_pyinstaller.main(["cli.exe", "webui.exe"]) == 0
    assert calls == ["cli.exe", "webui.exe", "powers-tool-webui-host.exe"]


@pytest.mark.parametrize("package", ("psutil", "zeroconf", "ifaddr"))
def test_pyinstaller_inspector_rejects_missing_discovery_dependency(
    monkeypatch: pytest.MonkeyPatch,
    package: str,
) -> None:
    archive = _FakeCArchive()
    archive.pyz_names.remove(package)
    monkeypatch.setattr(inspect_pyinstaller, "CArchiveReader", lambda path: archive)

    with pytest.raises(AssertionError, match=package):
        inspect_pyinstaller.main(["cli.exe", "webui.exe"])


def test_pyinstaller_inspector_retains_package_and_legacy_checks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    missing_package = _FakeCArchive(
        pyz_names={"powers_tool_core", "powers_tool_core.driver"}
    )
    monkeypatch.setattr(
        inspect_pyinstaller, "CArchiveReader", lambda path: missing_package
    )
    with pytest.raises(AssertionError, match="powers_tool_cli"):
        inspect_pyinstaller.inspect_executable(
            Path("missing-package.exe"),
            ("powers_tool_core", "powers_tool_cli"),
        )

    legacy = _FakeCArchive(
        pyz_names={
            "powers_tool_core",
            "powers_tool_core.driver",
            "keysight_power_core",
        },
    )
    monkeypatch.setattr(inspect_pyinstaller, "CArchiveReader", lambda path: legacy)
    with pytest.raises(AssertionError):
        inspect_pyinstaller.inspect_executable(
            Path("legacy.exe"),
            ("powers_tool_core",),
        )


def test_worker_smoke_uses_status_last_job_result_correlation(tmp_path, monkeypatch):
    # The status last_job snapshot carries correlation inside its result;
    # the ready/status/stop envelopes carry the same run_id.
    from contextlib import contextmanager

    ready = {
        "event": "ready",
        "schema_version": 3,
        "run_id": "run-1",
        "status_url": "http://127.0.0.1:1234/status",
        "command_url": "http://127.0.0.1:1234/command",
        "stop_url": "http://127.0.0.1:1234/stop",
        "cancel_url": "http://127.0.0.1:1234/cancel",
    }
    summary = {
        "event": "summary",
        "schema_version": 3,
        "run_id": "run-1",
        "ok": True,
        "exit_code": 0,
    }
    events = iter([ready, summary])

    class FakeProcess:
        def wait(self, timeout=None):
            return 0

    @contextmanager
    def fake_process_events(args, work, label, env):
        assert args[1:] == [
            "worker",
            "--mode",
            "simulate",
            "--artifact-mode",
            "memory",
            "--control-port",
            "0",
        ]
        yield FakeProcess(), lambda name, timeout=30: next(events)

    responses = iter(
        [
            (
                200,
                {
                    "schema_version": 3,
                    "service": "powers-tool",
                    "run_id": "run-1",
                    "status": "ready",
                    "worker_state": "running",
                },
            ),
            (
                202,
                {
                    "schema_version": 3,
                    "status": "accepted",
                    "run_id": "run-1",
                    "worker_job_id": "job-1",
                    "error": None,
                },
            ),
            (
                200,
                {
                    "run_id": "run-1",
                    "active_job": None,
                    "last_job": {
                        "worker_job_id": "job-1",
                        "state": "succeeded",
                        "ok": True,
                        "result": {
                            "run_id": "run-1",
                            "worker_job_id": "job-1",
                            "ok": True,
                        },
                    },
                },
            ),
            (
                200,
                {
                    "schema_version": 3,
                    "status": "accepted",
                    "run_id": "run-1",
                    "error": None,
                },
            ),
        ]
    )
    monkeypatch.setattr(runtime_smoke, "process_events", fake_process_events)
    monkeypatch.setattr(
        runtime_smoke, "request", lambda url, payload=None, raw=False: next(responses)
    )
    runtime_smoke.worker_smoke(Path("powers-tool.exe"), tmp_path, {})
