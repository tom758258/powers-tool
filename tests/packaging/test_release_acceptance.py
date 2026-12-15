from __future__ import annotations

import importlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
from uuid import uuid4
import zipfile

import pytest

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python 3.10
    import tomli as tomllib


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "release-acceptance.ps1"
DESKTOP_PACKAGE = ROOT / "desktop" / "package.json"
PACKAGING_DIR = ROOT / "tests" / "packaging"

if str(PACKAGING_DIR) not in sys.path:
    sys.path.insert(0, str(PACKAGING_DIR))

inspect_pyinstaller = importlib.import_module("inspect_pyinstaller")
sys.path.insert(0, str(ROOT / "scripts"))
import release_tool as tool  # noqa: E402
from release_artifacts import REQUIRED_EXES, release_names, verify_assets  # noqa: E402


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


def _run(
    command: list[str],
    *,
    cwd: Path,
    check: bool = True,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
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


def _powershell() -> str:
    executable = shutil.which("powershell.exe")
    if executable is None:
        pytest.skip(
            "Windows PowerShell is required for acceptance-script behavior tests"
        )
    return executable


def _make_acceptance_repository(request: pytest.FixtureRequest) -> Path:
    fixture_id = uuid4().hex
    repository = ROOT / ".tmp_tests" / "release_dirty_repo" / fixture_id
    git_directory = ROOT / ".tmp_tests" / "release_dirty_git" / fixture_id
    repository.mkdir(parents=True)
    git_directory.parent.mkdir(parents=True, exist_ok=True)
    request.addfinalizer(lambda: shutil.rmtree(repository, ignore_errors=True))
    request.addfinalizer(lambda: shutil.rmtree(git_directory, ignore_errors=True))
    scripts = repository / "scripts"
    scripts.mkdir(parents=True)
    for name in (SCRIPT.name, "release_tool.py", "release_artifacts.py",
                 "release_test_evidence.py", "desktop_bundle_smoke.py"):
        shutil.copy2(ROOT / "scripts" / name, scripts / name)
    (repository / ".gitignore").write_text(".venv/\n.tmp_tests/\n__pycache__/\n", encoding="utf-8")
    _run([sys.executable, "-m", "venv", "--without-pip", str(repository / ".venv")],
         cwd=repository)
    (repository / "pyproject.toml").write_text(
        '[project]\nname = "powers-tool"\nversion = "3.4.5"\n',
        encoding="utf-8",
    )
    (repository / "README.md").write_text("preflight fixture\n", encoding="utf-8")
    _run(
        [
            "git",
            "-c",
            "core.longpaths=true",
            "init",
            f"--separate-git-dir={git_directory}",
            "-b",
            "main",
        ],
        cwd=repository,
    )
    _run(["git", "config", "core.longpaths", "true"], cwd=repository)
    _run(["git", "config", "user.email", "release-tests@example.invalid"], cwd=repository)
    _run(["git", "config", "user.name", "Release Tests"], cwd=repository)
    _run(["git", "add", "."], cwd=repository)
    _run(["git", "commit", "-m", "preflight fixture"], cwd=repository)
    return repository


@pytest.mark.windows_powershell
def test_dirty_repository_fails_before_creating_acceptance_output(
    request: pytest.FixtureRequest,
) -> None:
    repository = _make_acceptance_repository(request)
    (repository / "README.md").write_text("dirty change\n", encoding="utf-8")
    output_root = repository / ".tmp_tests" / "release_acceptance"
    result = _run(
        [
            _powershell(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
            str(repository / "scripts" / SCRIPT.name),
        ],
        cwd=repository,
        check=False,
    )

    assert result.returncode == 1
    assert "requires a clean source worktree" in " ".join(
        (result.stdout + result.stderr).split()
    )
    assert not output_root.exists()


@pytest.mark.windows_powershell
def test_output_root_accepts_absolute_path_under_tmp_tests(
    request: pytest.FixtureRequest,
) -> None:
    repository = _make_acceptance_repository(request)
    output_root = repository / ".tmp_tests" / "accepted_release"
    result = _run(
        [
            _powershell(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
            str(repository / "scripts" / SCRIPT.name),
            "-OutputRoot", str(output_root),
        ],
        cwd=repository,
        check=False,
    )

    output = " ".join((result.stdout + result.stderr).split())
    assert result.returncode == 1
    assert output_root.is_dir()
    assert "Release acceptance failed" in output
    report_path, = output_root.glob("*/report.json")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["failed_step"] == "required-tools"
    assert report["test_evidence"] is None
    assert report["steps"][-1]["status"] == "NOT RUN"
    assert "must stay under the repository .tmp_tests directory" not in output


@pytest.mark.parametrize(
    "relative_output",
    [Path(".git") / "release_acceptance", Path("dist") / "release_acceptance"],
)
@pytest.mark.windows_powershell
def test_output_root_rejects_paths_outside_tmp_tests_without_creating_them(
    request: pytest.FixtureRequest,
    relative_output: Path,
) -> None:
    repository = _make_acceptance_repository(request)
    output_root = repository / relative_output
    result = _run(
        [
            _powershell(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
            str(repository / "scripts" / SCRIPT.name),
            "-OutputRoot", str(relative_output),
        ],
        cwd=repository,
        check=False,
    )

    output = " ".join((result.stdout + result.stderr).split())
    assert result.returncode == 1
    assert "must stay under the repository .tmp_tests directory" in output
    assert not output_root.exists()
    assert not (repository / ".tmp_tests").exists()


def test_desktop_package_matches_canonical_version_and_uses_directory_builder() -> None:
    package = json.loads(DESKTOP_PACKAGE.read_text(encoding="utf-8"))
    project = tomllib.loads(
        (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    )["project"]
    package_lock = json.loads(
        (DESKTOP_PACKAGE.parent / "package-lock.json").read_text(encoding="utf-8")
    )
    canonical_version = project["version"]

    assert package["version"] == canonical_version
    assert package_lock["version"] == canonical_version
    assert package_lock["packages"][""]["version"] == canonical_version
    assert package["scripts"]["dist:win"] == "electron-builder --dir --win --x64"
    assert package["build"]["directories"]["output"] == "../dist/desktop"
    assert package["build"]["files"] == ["main.cjs"]
    assert package["build"]["win"]["icon"] == "assets/powers-icon.ico"
    assert "electron-builder" in package["devDependencies"]
    assert "portable" not in package


@pytest.mark.windows_powershell
def test_builders_reject_linked_source_and_dist_before_deletion(request, tmp_path):
    repository = _make_acceptance_repository(request)
    builders = ("build_desktop.ps1", "build_windows_bundle.ps1")
    for builder in builders:
        shutil.copy2(ROOT / "scripts" / builder, repository / "scripts" / builder)

    # A parent DistPath must be rejected even if its powers-tool child is
    # inside the fixture repository (or happens to be the repository itself).
    result = _run(
        [_powershell(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
         str(repository / "scripts" / "build_windows_bundle.ps1"),
         "-DistPath", str(repository.parent)],
        cwd=repository, check=False,
    )
    assert result.returncode != 0
    assert "Output must stay within" in result.stdout + result.stderr
    assert (repository / "README.md").is_file()

    for linked_part in ("source", "dist"):
        source = repository / ".tmp_tests" / linked_part / "source"
        source.parent.mkdir(parents=True)
        junction = source if linked_part == "source" else source / "dist"
        junction.parent.mkdir(parents=True, exist_ok=True)
        outside = tmp_path / linked_part
        sentinel_dir = outside / "dist" if linked_part == "source" else outside
        for folder in ("desktop", "powers-tool"):
            path = sentinel_dir / folder / "sentinel.txt"
            path.parent.mkdir(parents=True)
            path.write_text("keep", encoding="utf-8")
        _run(["cmd.exe", "/d", "/c", "mklink", "/J", str(junction), str(outside)],
             cwd=repository)
        try:
            for builder in builders:
                command = [_powershell(), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                           str(repository / "scripts" / builder), "-SourceRoot", str(source)]
                if builder == "build_windows_bundle.ps1":
                    command += ["-DistPath", str(source / "dist")]
                result = _run(command, cwd=repository, check=False)
                assert result.returncode != 0
                output = result.stdout + result.stderr
                assert "Linked output paths" in output or "Output must stay within" in output
                for folder in ("desktop", "powers-tool"):
                    assert (sentinel_dir / folder / "sentinel.txt").read_text(
                        encoding="utf-8") == "keep"
        finally:
            junction.rmdir()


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


def git_at(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


@pytest.fixture
def source_repo(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    monkeypatch.setattr(tool, "ROOT", root)
    monkeypatch.setattr(tool, "TMP", root / ".tmp_tests")
    monkeypatch.setattr(tool, "windows", lambda: None)
    (root / "pyproject.toml").write_text(
        '[project]\nname = "powers-tool"\nversion = "4.0.0"\nrequires-python = ">=3.10"\n'
        'dependencies = ["example-package>=1"]\n'
        '[project.optional-dependencies]\nall = ["extra-package>=2"]\n'
        'dev = ["windows-package; sys_platform == \'win32\'"]\n'
        '[project.scripts]\npowers-tool = "powers_tool_cli.cli:main"\n',
        encoding="utf-8",
    )
    (root / "desktop").mkdir()
    (root / "desktop/package.json").write_text('{"version":"4.0.0"}', encoding="utf-8")
    (root / "desktop/package-lock.json").write_text(
        '{"version":"4.0.0","packages":{"":{"version":"4.0.0"}}}', encoding="utf-8",
    )
    (root / ".gitignore").write_text(".tmp_tests/\n", encoding="utf-8")
    (root / "marker.txt").write_text("original", encoding="utf-8")
    git_at(root, "init")
    git_at(root, "config", "user.email", "fixture@example.invalid")
    git_at(root, "config", "user.name", "Fixture")
    git_at(root, "add", ".")
    git_at(root, "commit", "-m", "Fixture")
    return root


DISTRIBUTION_METADATA = (
    b"Name: powers-tool\nVersion: 4.0.0\nRequires-Python: >=3.10\n"
    b"Requires-Dist: Example_Package>=1\n"
    b"Provides-Extra: all\nRequires-Dist: extra-package>=2; extra == \"all\"\n"
    b"Provides-Extra: dev\n"
    b"Requires-Dist: Windows_Package; sys_platform == \"win32\" and extra == \"dev\"\n\n"
)


def fake_distribution_build(destination, *, wheel_metadata=DISTRIBUTION_METADATA,
                            sdist_metadata=DISTRIBUTION_METADATA):
    _, wheel, sdist, _ = release_names("4.0.0")
    with zipfile.ZipFile(destination / wheel, "w") as archive:
        archive.writestr("powers_tool-4.0.0.dist-info/METADATA", wheel_metadata)
        archive.writestr("powers_tool-4.0.0.dist-info/entry_points.txt",
                         "[console_scripts]\npowers-tool = powers_tool_cli.cli:main\n")
        for package in ("powers_tool_core", "powers_tool_cli", "powers_tool_webui"):
            archive.writestr(f"{package}/__init__.py", "")
    with tarfile.open(destination / sdist, "w:gz") as archive:
        member = tarfile.TarInfo("powers_tool-4.0.0/PKG-INFO")
        member.size = len(sdist_metadata)
        archive.addfile(member, io.BytesIO(sdist_metadata))


def test_build_uses_one_snapshot_and_never_overwrites(source_repo):
    root = source_repo
    calls = []

    def invoke(name, *args):
        if name == "build_distributions":
            source, destination = args[3], args[5]
            assert source != root
            assert (source / "marker.txt").read_text() == "original"
            calls.append(source)
            fake_distribution_build(destination)
            # setuptools sdist leaves metadata in the snapshot's import path.
            egg_info = source / "src/powers_tool.egg-info"
            egg_info.mkdir(parents=True)
            (egg_info / "PKG-INFO").write_bytes(b"Name: powers-tool\nVersion: 4.0.0\n")
            # The Desktop builder must use the same snapshot, not the working tree.
            (root / "marker.txt").write_text("changed", encoding="utf-8")
        elif name == "build_desktop":
            source = args[-1]
            assert source == calls[0]
            assert (source / "marker.txt").read_text() == "original"
            assert not (source / "src/powers_tool.egg-info").exists()
            metadata = source / "src/powers_tool-4.0.0.dist-info/METADATA"
            assert metadata.read_bytes() == DISTRIBUTION_METADATA
            # The same lookup mechanism used by PyInstaller must see dist-info.
            from importlib.metadata import distributions

            discovered = list(distributions(path=[str(source / "src")]))
            assert len(discovered) == 1
            assert discovered[0].read_text("METADATA").encode() == DISTRIBUTION_METADATA
            calls.append(source)
            bundle = source / "dist/desktop/win-unpacked"
            (bundle / "_internal").mkdir(parents=True)
            (bundle / "resources").mkdir()
            for exe in REQUIRED_EXES:
                (bundle / exe).write_bytes(b"fixture")
            for name in ("LICENSE", "THIRD_PARTY_NOTICES.txt", "third_party/licenses/zeroconf-COPYING"):
                notice = bundle / name
                notice.parent.mkdir(parents=True, exist_ok=True)
                notice.write_bytes(b"notice")
        elif name in {"inspect_shared_bundle", "inspect_distribution"}:
            return
        else:
            pytest.fail(f"Unexpected command: {name}")

    directory = tool.build(root / ".tmp_tests/release", invoke=invoke)
    assert len(calls) == 2
    assert len(verify_assets(directory, "4.0.0")) == 4
    with pytest.raises(FileExistsError):
        tool.build(root / ".tmp_tests/release", invoke=invoke)
    assert len(calls) == 2


@pytest.mark.parametrize("artifact", ["wheel_metadata", "sdist_metadata"])
@pytest.mark.parametrize("missing, message", [
    (b"Requires-Dist: Example_Package>=1\n", "dependency metadata"),
    (b"Provides-Extra: all\n", "extra metadata"),
    (b'Requires-Dist: Windows_Package; sys_platform == "win32" and extra == "dev"\n',
     "dependency metadata"),
])
def test_distribution_metadata_rejects_missing_declarations(source_repo, artifact, missing, message):
    destination = source_repo / ".tmp_tests/metadata"
    destination.mkdir(parents=True)
    fake_distribution_build(destination)
    tool.check_distribution_metadata(destination, "4.0.0")
    fake_distribution_build(destination, **{artifact: DISTRIBUTION_METADATA.replace(missing, b"")})
    with pytest.raises(RuntimeError, match=message):
        tool.check_distribution_metadata(destination, "4.0.0")


def test_source_version_and_output_guards(source_repo, tmp_path_factory):
    root = source_repo
    assert tool.clean_head()
    assert tool.version_of() == "4.0.0"
    with pytest.raises(RuntimeError):
        tool.version_of(requested="9.0.0")
    (root / "desktop/package-lock.json").write_text(
        '{"version":"3.0.0","packages":{"":{"version":"3.0.0"}}}', encoding="utf-8",
    )
    with pytest.raises(RuntimeError):
        tool.version_of()
    with pytest.raises(RuntimeError):
        tool.clean_head()
    with pytest.raises(RuntimeError):
        tool.output_path(root / ".." / "outside")
    with pytest.raises(RuntimeError):
        tool.new_run(root / "outside-tmp")
    link = root / ".tmp_tests"
    assert tool.output_path(link / "run", link) == link / "run"
    outside = tmp_path_factory.mktemp("release-outside")
    if sys.platform == "win32":
        subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", str(link), str(outside)],
                       check=True, capture_output=True)
    else:
        link.symlink_to(outside, target_is_directory=True)
    try:
        with pytest.raises(RuntimeError, match="Linked output paths"):
            tool.new_run(link / "acceptance")
        assert not list(outside.iterdir())
    finally:
        if sys.platform == "win32":
            link.rmdir()
        else:
            link.unlink()


def test_runtime_failure_keeps_completed_checks(tmp_path, monkeypatch):
    import desktop_bundle_smoke as runtime

    bundle = tmp_path / "bundle"
    bundle.mkdir()
    for exe in REQUIRED_EXES:
        (bundle / exe).touch()
    static = bundle / "_internal/powers_tool_webui/static"
    for name in ("index.html", "styles.css", "app.js", "help/webui.html",
                 "help/webui.zh-TW.html", "help/supported-models.html",
                 "help/supported-models.zh-TW.html", "help/help.css"):
        path = static / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()

    def invoke(name, *args, **kwargs):
        if name == "packaged-cli-version":
            return "powers-tool 4.0.0"
        if name == "packaged-cli-help":
            return "usage: powers-tool"
        if name == "packaged-simulator-identify":
            return '{"ok":true}'
        if name == "packaged-cli-manifest":
            return json.dumps({"event": "tool_manifest", "schema_version": 2,
                               "tool_id": "powers", "tool_version": "4.0.0",
                               "worker_protocol": {"compatibility_policy": "v3-only",
                                                   "schema_versions": [3]}})
        return ""

    def fail(*args):
        raise RuntimeError("worker failure")

    monkeypatch.setattr(runtime, "worker_smoke", fail)
    report = {"standalone_checks": [],
              "runtime_checks": dict.fromkeys(("cli", "launcher", "worker", "host"), "NOT RUN")}
    with pytest.raises(RuntimeError, match="worker failure"):
        runtime.smoke(bundle, tmp_path / "work", "4.0.0", invoke, {}, report=report)
    assert report["runtime_checks"] == {"cli": "PASS", "launcher": "PASS",
                                        "worker": "FAIL", "host": "NOT RUN"}


def test_host_smoke_against_source_runtime(tmp_path):
    # Exercise the exact release smoke against the real source Host on all
    # primary test platforms; a mock cannot detect an API contract mismatch.
    from desktop_bundle_smoke import host_smoke

    env = tool.clean_env()
    env["PYTHONPATH"] = str(ROOT / "src")
    host_smoke([sys.executable, "-m", "powers_tool_webui._desktop_host"],
               tmp_path, tool.version_of(), env)


def test_runner_retains_failure_and_private_logs(tmp_path, monkeypatch):
    monkeypatch.setattr(tool, "ROOT", tmp_path)
    monkeypatch.setenv("POWERS_RELEASE_CI_TOKEN", "fixture-token")
    runner = tool.Runner(tmp_path)
    assert "POWERS_RELEASE_CI_TOKEN" not in runner.env
    with pytest.raises(RuntimeError):
        runner("fixture", sys.executable, "-c",
               "import sys; print('private diagnostic'); sys.exit(7)", cwd=tmp_path)
    assert runner.commands[-1]["exit_code"] == 7
    assert runner.commands[-1]["output_tail"] == ""
    assert (tmp_path / "fixture.stdout.txt").read_text(encoding="utf-8").strip() == "private diagnostic"


@pytest.mark.parametrize("failed_command,check_field,check_name,failed_step", [
    (None, None, None, None),
    ("artifact-checksum", "artifact_checks", "SHA-256 powers_tool-4.0.0.tar.gz", "release-layout"),
    ("packaged-cli-version", "standalone_checks", "CLI --version", "release-layout"),
    ("packaged-webui-launcher-version", "standalone_checks", "WebUI --version", "release-layout"),
    ("wheel-powers-tool-version", "entry_point_checks", "powers-tool --version", "wheel-install"),
    ("sdist-powers-tool-help", "entry_point_checks", "powers-tool --help", "sdist-install"),
])
def test_full_acceptance_produces_stageable_report(
    source_repo, monkeypatch, failed_command, check_field, check_name, failed_step,
):
    import desktop_bundle_smoke as runtime

    root = source_repo
    version = "4.0.0"
    commit = tool.clean_head()
    monkeypatch.setattr(tool, "sys", type("FixtureSys", (), {
        "executable": sys.executable, "prefix": str(root / ".venv"),
        "version": sys.version, "version_info": sys.version_info, "stderr": sys.stderr,
    }))
    from release_test_evidence import PROFILE

    def evidence(sha, mode, cache, full, **kwargs):
        full()
        return {"commit": sha, "profile": PROFILE, "source": "local",
                "status": "passed", "environment": "1" * 64}

    monkeypatch.setattr(tool, "select_evidence", evidence)
    monkeypatch.setattr(runtime, "worker_smoke", lambda *args: None)
    monkeypatch.setattr(runtime, "host_smoke", lambda *args: None)

    class FixtureRunner:
        def __init__(self, logs):
            self.commands = []
            self.env = {}

        def __call__(self, name, *args, **kwargs):
            self.commands.append({"name": name, "exit_code": 0, "duration_ms": 1})
            if name == failed_command:
                return "private fixture output"
            if name == "build_distributions":
                fake_distribution_build(args[5])
            elif name == "build_desktop":
                bundle = args[-1] / "dist/desktop/win-unpacked"
                (bundle / "_internal").mkdir(parents=True)
                (bundle / "resources").mkdir()
                for exe in REQUIRED_EXES:
                    (bundle / exe).write_bytes(b"fixture")
                for filename in ("LICENSE", "THIRD_PARTY_NOTICES.txt",
                                 "third_party/licenses/zeroconf-COPYING"):
                    notice = bundle / filename
                    notice.parent.mkdir(parents=True, exist_ok=True)
                    notice.write_bytes(b"notice")
                static = bundle / "_internal/powers_tool_webui/static"
                for filename in ("index.html", "styles.css", "app.js", "help/webui.html",
                                 "help/webui.zh-TW.html", "help/supported-models.html",
                                 "help/supported-models.zh-TW.html", "help/help.css"):
                    path = static / filename
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.touch()
            elif name.startswith("create-") and name.endswith("-environment"):
                scripts = args[-1] / "Scripts"
                scripts.mkdir(parents=True)
                for entry in ("powers-tool", "powers-tool-webui", "powers-tool-webui-launcher"):
                    (scripts / f"{entry}.exe").touch()
            elif name == "packaged-cli-manifest":
                return json.dumps({"event": "tool_manifest", "schema_version": 2,
                                   "tool_id": "powers", "tool_version": version,
                                   "worker_protocol": {"compatibility_policy": "v3-only",
                                                       "schema_versions": [3]}})
            elif name == "packaged-simulator-identify":
                return '{"ok":true}'
            elif name.endswith("-version") and args[-1] == "--version":
                return f"{Path(args[0]).stem} {version}"
            elif name.endswith("-help") and args[-1] == "--help":
                return f"usage: {Path(args[0]).stem}"
            return ""

    monkeypatch.setattr(tool, "Runner", FixtureRunner)
    if failed_command == "artifact-checksum":
        smoke_release = tool.smoke_release

        def damaged_release(directory, *args, **kwargs):
            (directory / release_names(version)[2]).write_bytes(b"private fixture output")
            return smoke_release(directory, *args, **kwargs)

        monkeypatch.setattr(tool, "smoke_release", damaged_release)
    output = root / ".tmp_tests/acceptance"
    if failed_command:
        with pytest.raises(RuntimeError, match="Release acceptance failed"):
            tool.acceptance(output, "Full")
    else:
        tool.acceptance(output, "Full")
    report_path, = output.glob("*/report.json")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    if failed_command:
        assert report["ok"] is False
        assert report["full_acceptance_completed"] is False
        assert report["failed_step"] == failed_step
        assert report[check_field][-1]["name"] == check_name
        assert report[check_field][-1]["passed"] is False
        assert all(check["passed"] is True for check in report[check_field][:-1])
        assert check_name in report["failure_message"]
        assert "private fixture output" not in json.dumps(report)
        assert report["steps"][-1]["status"] == "NOT RUN"
        if failed_command == "artifact-checksum":
            assert len(report["artifact_checks"]) == 6
            assert report["artifact_hashes"] is None
            assert all(status == "NOT RUN" for status in report["runtime_checks"].values())
        elif failed_step == "release-layout":
            runtime_check = "cli" if failed_command == "packaged-cli-version" else "launcher"
            assert report["runtime_checks"][runtime_check] == "FAIL"
            assert report["runtime_checks"]["worker"] == "NOT RUN"
        with pytest.raises(RuntimeError):
            tool.stage(output, root / ".tmp_tests/staged", version, commit, "Full")
        return
    assert report["ok"] is True
    assert report["full_acceptance_completed"] is True
    destination = root / ".tmp_tests/staged"
    tool.stage(output, destination, version, commit, "Full")
    assert tool.verify_accepted(destination, report_path, version, commit, "Full") == report["artifact_hashes"]
