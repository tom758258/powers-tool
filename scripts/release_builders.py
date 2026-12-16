"""Shared Python builders for the Powers Windows bundle, Desktop and release.

The four PowerShell entry points are thin wrappers around ``release_tool.py``;
the build logic itself lives here so ordinary builds and formal release
acceptance share exactly one implementation.  Builders call third-party tools
(PyInstaller, npm/Electron Builder and ``python -m build``) directly and never
chain through PowerShell.  The Release Builder calls the Desktop Builder,
which calls the Bundle Builder.
"""

from __future__ import annotations

import configparser
import email
import io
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
import zipfile
from pathlib import Path

from release_artifacts import (
    create_windows_zip,
    linked,
    release_names,
    write_checksums,
)

ROOT = Path(__file__).resolve().parents[1]
TMP = ROOT / ".tmp_tests"

LICENSE_NOTICES = (
    "LICENSE",
    "THIRD_PARTY_NOTICES.txt",
    "third_party/licenses/zeroconf-COPYING",
)
# The bundled zeroconf license notice was reviewed for this exact version.
REVIEWED_ZEROCONF_VERSION = "0.151.5"

CLI_HELP_FILES = (
    "cli.html",
    "cli.zh-TW.html",
    "supported-models.html",
    "supported-models.zh-TW.html",
    "help.css",
)
WEBUI_HELP_FILES = (
    "webui.html",
    "webui.zh-TW.html",
    "supported-models.html",
    "supported-models.zh-TW.html",
    "help.css",
)
WEBUI_STATIC_FILES = (
    "index.html",
    "styles.css",
    "app.js",
    *(f"help/{name}" for name in WEBUI_HELP_FILES),
)

# The Launcher is a Tkinter application; a usable Tcl/Tk runtime must exist
# before PyInstaller replaces any previous bundle output.
TK_PROBE = (
    "import sys\n"
    "import tkinter as tk\n"
    "root = None\n"
    "try:\n"
    "    root = tk.Tk()\n"
    "    root.withdraw()\n"
    "except Exception:\n"
    "    sys.exit(1)\n"
    "finally:\n"
    "    if root is not None:\n"
    "        root.destroy()\n"
)


class CommandError(RuntimeError):
    """A build/validation command failed; carries its exit code."""

    def __init__(self, name, exit_code):
        super().__init__(f"{name} failed (exit {exit_code})")
        self.exit_code = exit_code if isinstance(exit_code, int) and exit_code else 1


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def relative(path):
    return Path(path).relative_to(ROOT).as_posix()


def output_path(value, base=None, *, allow_base=False):
    """Resolve ``value`` under ``base`` (default: repository), rejecting links."""
    base = ROOT if base is None else Path(base)
    value = Path(value)
    path = Path(os.path.abspath(value if value.is_absolute() else ROOT / value))
    base = Path(os.path.abspath(base))
    require(
        path.is_relative_to(base) and (allow_base or path != base),
        "Release acceptance output must stay under the repository "
        f".tmp_tests directory: {path}"
        if base == TMP
        else f"Output must stay within its permitted root: {path}",
    )
    for parent in (path, *path.parents):
        require(not linked(parent), f"Linked output paths are not allowed: {parent}")
        if parent == ROOT:
            break
    resolved = path.resolve()
    require(
        resolved.is_relative_to(base.resolve())
        and resolved.is_relative_to(ROOT.resolve()),
        f"Output path escapes its permitted root: {path}",
    )
    return path


def _require_unlinked_under(path, root, label="build output"):
    """Reject ``path`` if it or any ancestor below ``root`` is a link.

    Checking only the final component is not enough: when an ancestor
    such as ``dist`` is a symlink/junction to outside the source tree, the
    lexical path still looks owned while deletion or writes would land in
    the linked target.  Validate every component before touching anything.
    """
    path = Path(os.path.abspath(path))
    root = Path(os.path.abspath(root))
    require(
        path.is_relative_to(root) and path != root,
        f"Desktop build path must stay under SourceRoot: {path}",
    )
    for component in (path, *path.parents):
        if component == root:
            break
        require(
            not linked(component),
            f"Refusing to use linked {label}: {component}",
        )
    require(
        path.resolve().is_relative_to(root.resolve()),
        f"Refusing to use {label} outside SourceRoot: {path}",
    )
    return path


def clean_env(extra=None):
    env = os.environ.copy()
    for key in (
        "PYTHONPATH",
        "PYTHONHOME",
        "VIRTUAL_ENV",
        "UV_INTERNAL__PYTHONHOME",
        "UV_PROJECT_ENVIRONMENT",
        "GH_TOKEN",
        "GITHUB_TOKEN",
        "PYTEST_ADDOPTS",
        "PYTEST_PLUGINS",
    ):
        env.pop(key, None)
    env.update(PYTHONNOUSERSITE="1", PYTHONUTF8="1")
    if extra:
        env.update(extra)
    return env


class Runner:
    """Run a command, recording it in the acceptance report format."""

    def __init__(self, run_root=None):
        self.run_root = Path(run_root) if run_root is not None else None
        self.commands = []
        self.env = clean_env()
        self.python_version = None

    def _report_path(self, path):
        full = Path(os.path.abspath(path))
        if self.run_root is not None:
            run_root = Path(os.path.abspath(self.run_root))
            if full.is_relative_to(run_root) and full != run_root:
                return full.relative_to(run_root).as_posix()
        return str(full)

    def __call__(self, name, *args, cwd=ROOT, timeout=None, env=None, python=False):
        argv = [str(arg) for arg in args]
        started = time.monotonic()
        print(f"[start] {name}", flush=True)
        result = None
        timed_out = False
        stdout = stderr = ""
        try:
            result = subprocess.run(
                argv,
                cwd=cwd,
                env=self.env if env is None else clean_env(env),
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )
            stdout, stderr = result.stdout, result.stderr
        except subprocess.TimeoutExpired as exc:
            timed_out = True
            stdout = (exc.stdout or b"").decode("utf-8", errors="replace")
            stderr = (exc.stderr or b"").decode("utf-8", errors="replace")
        finally:
            if timed_out:
                code = -1
            elif result is not None:
                code = result.returncode
            else:
                code = 1
            output = stdout + stderr
            if len(output) > 12000:
                output = output[-12000:]
            self.commands.append(
                {
                    "name": name,
                    "command": " ".join(argv),
                    "working_directory": self._report_path(cwd),
                    "interpreter": argv[0] if python else "",
                    # Recorded separately like the interpreter so report
                    # validation can match the exact argv value even when
                    # the path contains spaces.
                    "basetemp": (
                        argv[argv.index("--basetemp") + 1]
                        if "--basetemp" in argv
                        and argv.index("--basetemp") + 1 < len(argv)
                        else ""
                    ),
                    "python_version": self.python_version if python else None,
                    "exit_code": code,
                    "duration_ms": int(round((time.monotonic() - started) * 1000)),
                    "output_tail": output,
                }
            )
            if stdout:
                print(stdout, end="" if stdout.endswith("\n") else "\n")
            if stderr:
                print(stderr, end="" if stderr.endswith("\n") else "\n", file=sys.stderr)
            duration = time.monotonic() - started
            status = "passed" if code == 0 and not timed_out else "failed"
            print(f"[{status}] {name} duration={duration:.3f}s", flush=True)
        if timed_out or code != 0:
            raise CommandError(name, code)
        return stdout


def git(*args):
    return subprocess.check_output(
        ["git", "-C", str(ROOT), *args], env=clean_env(), encoding="utf-8"
    ).strip()


def worktree_status():
    output = git("status", "--porcelain", "--untracked-files=all")
    return output.splitlines() if output else []


def clean_head():
    status = worktree_status()
    require(
        not status,
        "Release acceptance requires a clean source worktree: " + "; ".join(status),
    )
    flags = git("ls-files", "-v").splitlines()
    require(
        not any(line[:1] == "S" or line[:1].islower() for line in flags),
        "Hidden tracked-file changes are not allowed",
    )
    return git("rev-parse", "HEAD")


def _toml(path):
    try:
        import tomllib
    except ImportError:  # Python 3.10 development environment (build depends on tomli).
        import tomli as tomllib

    return tomllib.loads(Path(path).read_text(encoding="utf-8"))


def project(root=None):
    root = ROOT if root is None else Path(root)
    return _toml(root / "pyproject.toml")["project"]


def version_of(root=None, requested=None, *, desktop=True):
    root = ROOT if root is None else Path(root)
    metadata = project(root)
    version = metadata["version"]
    release_names(version)
    require(metadata["name"] == "powers-tool", "Unexpected distribution name")
    require(
        not requested or requested == version,
        f"Version {requested} does not match project version {version}",
    )
    if desktop:
        package = json.loads((root / "desktop/package.json").read_text(encoding="utf-8"))
        lock = json.loads(
            (root / "desktop/package-lock.json").read_text(encoding="utf-8")
        )
        require(
            package["version"] == lock["version"] == lock["packages"][""]["version"]
            == version,
            "Python / Electron / lock version mismatch",
        )
        electron = package.get("devDependencies", {}).get("electron")
        locked_electron = (
            lock.get("packages", {}).get("node_modules/electron", {}).get("version")
        )
        require(
            electron is not None and electron == locked_electron,
            "Electron version does not match the Desktop lock file",
        )
    return version


def check_versions(root=None, requested=None):
    """Verify every version declaration agrees before the full test run."""
    root = ROOT if root is None else Path(root)
    version = version_of(root, requested)
    lock = _toml(root / "uv.lock")
    locked = [
        package
        for package in lock.get("package", [])
        if package.get("name") == "powers-tool"
    ]
    require(
        len(locked) == 1 and locked[0].get("version") == version,
        "uv.lock project version does not match the project version",
    )
    require(
        sys.version_info >= (3, 10),
        f"The project interpreter does not satisfy Python >=3.10: {sys.version}",
    )
    return version


def windows():
    require(
        os.name == "nt"
        and struct.calcsize("P") == 8
        and platform.machine().lower() in {"amd64", "x86_64"},
        "Windows x64 build environment required",
    )


def require_project_python():
    require(
        Path(sys.prefix).resolve() == (ROOT / ".venv").resolve(),
        "Run release tooling with the project .venv Python "
        "(uv sync --all-extras --locked --link-mode=copy)",
    )


def npm_command(*args):
    """Return an argv that runs npm without a shell.

    On Windows ``npm`` is a ``.cmd`` shim, which CreateProcess cannot launch
    directly, so run the bundled npm CLI with Node instead when available.
    """
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    require(npm, "npm executable not found")
    if os.name == "nt" and Path(npm).suffix.lower() in {".cmd", ".bat"}:
        cli = Path(npm).parent / "node_modules" / "npm" / "bin" / "npm-cli.js"
        node = shutil.which("node")
        if node and cli.is_file():
            return (node, cli, *args)
        return (os.environ.get("COMSPEC", "cmd.exe"), "/d", "/c", npm, *args)
    return (npm, *args)


def powershell(script, *args):
    return (
        "powershell.exe",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        ROOT / "scripts" / script,
        *args,
    )


def check_distribution_metadata(directory, version, root=None):
    # Only build/packaging needs packaging; Draft verification runs without it.
    from packaging.markers import Marker
    from packaging.requirements import Requirement
    from packaging.utils import canonicalize_name

    directory = Path(directory)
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
        names = set(archive.namelist())
        prefix = f"powers_tool-{version}.dist-info/"
        wheel_metadata = email.message_from_bytes(archive.read(prefix + "METADATA"))
        entry_points = configparser.ConfigParser(interpolation=None)
        entry_points.read_string(archive.read(prefix + "entry_points.txt").decode("utf-8"))
        require(
            dict(entry_points["console_scripts"]) == metadata["scripts"],
            "Wheel entry points differ from project metadata",
        )
        for package in ("powers_tool_core", "powers_tool_cli", "powers_tool_webui"):
            require(
                any(name.startswith(package + "/") for name in names),
                f"Wheel is missing an import package: {package}",
            )
        for legacy in ("keysight_power_core", "keysight_power_cli", "keysight_power_webui"):
            require(
                not any(name.startswith(legacy + "/") for name in names),
                f"Wheel contains a legacy package: {legacy}",
            )
        require(
            not any(
                name.startswith(("scripts/", "tests/", "private/", "candidate-evidence/"))
                for name in names
            ),
            "Wheel contains files outside the distribution packages",
        )
        require(
            "powers_tool_core/build_profile.py" in names
            and "BuildProfile.PRODUCT"
            in archive.read("powers_tool_core/build_profile.py").decode("utf-8"),
            "Wheel build profile is not the product profile",
        )
        for filename in CLI_HELP_FILES:
            require(
                f"powers_tool_cli/help/{filename}" in names,
                f"Wheel is missing CLI Help: {filename}",
            )
        for filename in WEBUI_STATIC_FILES:
            require(
                f"powers_tool_webui/static/{filename}" in names,
                f"Wheel is missing WebUI static asset: {filename}",
            )
    with tarfile.open(directory / sdist, "r:gz") as archive:
        names = set(archive.getnames())
        sdist_root = f"powers_tool-{version}"
        require(
            {name.split("/", 1)[0] for name in names} == {sdist_root},
            "sdist must contain exactly the versioned root",
        )
        member = archive.getmember(f"{sdist_root}/PKG-INFO")
        require(member.isfile(), "Invalid sdist metadata member")
        with archive.extractfile(member) as stream:
            sdist_metadata = email.message_from_binary_file(stream)
        for package in ("powers_tool_core", "powers_tool_cli", "powers_tool_webui"):
            require(
                any(name.startswith(f"{sdist_root}/src/{package}/") for name in names),
                f"sdist is missing an import package: {package}",
            )
        for filename in CLI_HELP_FILES:
            require(
                f"{sdist_root}/src/powers_tool_cli/help/{filename}" in names,
                f"sdist is missing CLI Help: {filename}",
            )
        for filename in WEBUI_STATIC_FILES:
            require(
                f"{sdist_root}/src/powers_tool_webui/static/{filename}" in names,
                f"sdist is missing WebUI static asset: {filename}",
            )
    for info in (wheel_metadata, sdist_metadata):
        require(
            info["Name"] == metadata["name"]
            and info["Version"] == version
            and info["Requires-Python"] == metadata["requires-python"],
            "Distribution metadata mismatch",
        )
        require(
            {Requirement(raw) for raw in info.get_all("Requires-Dist", [])}
            == expected_requirements,
            "Distribution dependency metadata mismatch",
        )
        require(
            {canonicalize_name(extra) for extra in info.get_all("Provides-Extra", [])}
            == expected_extras,
            "Distribution extra metadata mismatch",
        )


def snapshot(destination, commit=None):
    """Create one source snapshot, from a commit or the tracked working tree."""
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=False)
    if commit is not None:
        archive_bytes = subprocess.check_output(
            ["git", "-C", str(ROOT), "archive", "--format=tar", commit],
            env=clean_env(),
        )
        with tarfile.open(fileobj=io.BytesIO(archive_bytes), mode="r:") as archive:
            for member in archive.getmembers():
                parts = Path(member.name).parts
                require(
                    parts
                    and not Path(member.name).is_absolute()
                    and ".." not in parts
                    and (member.isfile() or member.isdir()),
                    f"Unsafe snapshot member: {member.name}",
                )
                target = destination.joinpath(*parts)
                if member.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with archive.extractfile(member) as source, target.open(
                        "xb"
                    ) as output:
                        shutil.copyfileobj(source, output)
        return destination
    # Ordinary local builds snapshot the working tree as the old
    # PowerShell builder saw it: tracked files plus untracked files that
    # .gitignore does not exclude (so a new source module is packaged,
    # while .env, caches and build outputs stay out). Formal acceptance
    # passes a commit above and never takes this path.
    names = subprocess.check_output(
        [
            "git",
            "-C",
            str(ROOT),
            "ls-files",
            "--cached",
            "--others",
            "--exclude-standard",
            "-z",
        ],
        env=clean_env(),
    ).decode("utf-8").split("\0")
    for name in filter(None, names):
        source = ROOT / name
        require(
            source.resolve().is_relative_to(ROOT.resolve()) and not linked(source),
            f"Unsafe tracked source path: {name}",
        )
        if not source.is_file():
            continue
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    return destination


def _source_root(source_root):
    if source_root is None or str(source_root).strip() == "":
        return ROOT
    source = output_path(source_root, allow_base=True)
    require(source.is_dir(), f"SourceRoot directory not found: {source}")
    return source.resolve()


def _validate_distribution_metadata(internal, version):
    """Require the bundled powers-tool dist-info the packaged runtime reads.

    The packaged CLI/Worker resolve their version from this METADATA;
    without it they report 0+unknown, so a missing, duplicated or
    mismatched copy must fail the build instead of reaching smoke tests.
    """
    internal = Path(internal)
    metadata_files = sorted(internal.glob("powers_tool-*.dist-info/METADATA"))
    require(
        len(metadata_files) == 1,
        "Bundled distribution metadata must contain exactly one "
        f"powers_tool-*.dist-info/METADATA under {internal}, "
        f"found {[str(path) for path in metadata_files]}",
    )
    metadata_file = metadata_files[0]
    require(
        metadata_file.parent.name == f"powers_tool-{version}.dist-info",
        f"Bundled distribution metadata {metadata_file.parent.name} does "
        f"not match project version {version}",
    )
    metadata = email.message_from_bytes(metadata_file.read_bytes())
    require(
        metadata.get("Name") == "powers-tool"
        and metadata.get("Version") == version,
        "Bundled distribution metadata must declare Name: powers-tool and "
        f"Version: {version}, found Name: {metadata.get('Name')!r} "
        f"Version: {metadata.get('Version')!r}",
    )


BUNDLE_ROOT_ENTRIES = {
    "powers-tool.exe",
    "powers-tool-webui-launcher.exe",
    "powers-tool-webui-host.exe",
    "_internal",
    "LICENSE",
    "THIRD_PARTY_NOTICES.txt",
    "third_party",
}


def validate_bundle_directory(bundle, version=None):
    """Require the exact standalone Bundle root before any Desktop merge.

    The merged Desktop/ZIP root legitimately carries extra Electron
    entries, so only this pre-merge check can reject stray files the
    Bundle build produced. It runs in the shared builder, so ordinary
    bundle/desktop/release builds, CI packaging smoke and formal
    acceptance all get the same exact-root contract the baseline
    inspector applied to dist/powers-tool.
    """
    bundle = Path(bundle)
    require(bundle.is_dir(), f"Shared bundle directory does not exist: {bundle}")
    entries = {path.name for path in bundle.iterdir()}
    require(
        entries == BUNDLE_ROOT_ENTRIES,
        "Shared bundle root entries must be exactly "
        f"{sorted(BUNDLE_ROOT_ENTRIES)!r}, found {sorted(entries)!r}",
    )
    for name in BUNDLE_ROOT_ENTRIES - {"_internal", "third_party"}:
        require((bundle / name).is_file(), f"Bundle entry is not a file: {name}")
    require((bundle / "_internal").is_dir(), "Bundle _internal is not a directory")
    require((bundle / "third_party").is_dir(), "Bundle third_party is not a directory")
    for notice in LICENSE_NOTICES:
        require((bundle / notice).is_file(), f"Missing bundled license notice: {notice}")
    internal = [
        path
        for path in bundle.rglob("*")
        if path.is_dir() and path.name.casefold() == "_internal"
    ]
    require(len(internal) == 1, "Bundle must contain exactly one _internal directory")
    if version is None:
        version = version_of()
    _validate_distribution_metadata(bundle / "_internal", version)


def build_bundle(
    dist_path="dist",
    work_root="build",
    source_root=None,
    *,
    invoke=None,
    require_windows=True,
):
    """Build the shared PyInstaller onedir bundle (CLI, Launcher, Host)."""
    if require_windows:
        windows()
    invoke = invoke or Runner()
    dist = output_path(dist_path, allow_base=True)
    work = output_path(work_root)
    source = _source_root(source_root)
    spec = source / "scripts" / "powers-tool-windows.spec"
    require(spec.is_file(), f"PyInstaller spec not found: {spec}")
    require(
        struct.calcsize("P") == 8,
        "Windows shared bundle requires 64-bit Python; "
        f"detected {struct.calcsize('P') * 8}-bit Python",
    )

    # Preserve project and LGPL library license notices in standalone and
    # Desktop bundles. Use the source snapshot so release builds use the
    # same source for the spec, static assets and notices.
    from importlib.metadata import version as installed_version

    zeroconf_version = installed_version("zeroconf")
    require(
        zeroconf_version == REVIEWED_ZEROCONF_VERSION,
        f"Installed zeroconf version '{zeroconf_version}' differs from the "
        f"reviewed {REVIEWED_ZEROCONF_VERSION} license notice. "
        "Update notices before building.",
    )
    for notice in LICENSE_NOTICES:
        require(
            (source / notice).is_file(),
            f"Required license notice not found: {source / notice}",
        )
    # PyInstaller --noconfirm replaces its output/work directories; a
    # linked child would redirect that deletion outside the source tree.
    # Validate every target before the Tk probe and before PyInstaller.
    _require_unlinked_under(dist / "powers-tool", dist if dist != ROOT else ROOT)
    _require_unlinked_under(work / "pyinstaller-windows", work)

    try:
        invoke("tkinter-check", sys.executable, "-c", TK_PROBE, python=True)
    except CommandError as exc:
        raise RuntimeError(
            "Windows shared bundle includes a Tkinter WebUI Launcher and "
            "requires a working Tcl/Tk runtime; no bundle was built."
        ) from exc

    invoke(
        "build-windows-bundle",
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--distpath",
        dist,
        "--workpath",
        work / "pyinstaller-windows",
        spec,
        "--",
        "--source-root",
        source,
        # No PYTHONPATH into the snapshot src: the spec pathex already
        # points there, and putting src on sys.path lets the egg-info
        # left by `python -m build` shadow the locked environment's
        # dist-info, so copy_metadata would bundle no METADATA.
        python=True,
    )

    bundle = dist / "powers-tool"
    require(bundle.is_dir(), f"Windows bundle directory not found: {bundle}")
    for notice in LICENSE_NOTICES:
        target = bundle / notice
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / notice, target)
        require(target.is_file(), f"License notice was not copied into the bundle: {target}")
    validate_bundle_directory(bundle, version_of(source))
    return bundle


def _remove_owned(path, source):
    """Remove a builder-owned output directory without following links."""
    path = _require_unlinked_under(path, source)
    if not path.exists():
        return
    if path.is_dir():
        shutil.rmtree(path)
    else:
        path.unlink()


def validate_desktop_directory(directory, version=None):
    directory = Path(directory)
    require(directory.is_dir(), f"Desktop directory not found: {directory}")
    for name in (
        "Powers Tool.exe",
        "powers-tool.exe",
        "powers-tool-webui-launcher.exe",
        "powers-tool-webui-host.exe",
    ):
        require(
            (directory / name).is_file(),
            f"Desktop directory is missing required executable: {directory / name}",
        )
    require(
        (directory / "resources").is_dir(),
        f"Desktop directory is missing required directory: {directory / 'resources'}",
    )
    for notice in LICENSE_NOTICES:
        require(
            (directory / notice).is_file(),
            f"Desktop directory is missing license notice: {directory / notice}",
        )
    internal = [
        path
        for path in directory.rglob("*")
        if path.is_dir() and path.name.casefold() == "_internal"
    ]
    require(
        len(internal) == 1,
        "Desktop directory must contain exactly one _internal directory.",
    )
    require(
        internal[0].resolve() == (directory / "_internal").resolve(),
        "Desktop _internal directory must be shared at the application root.",
    )
    cli_help = directory / "_internal" / "powers_tool_cli" / "help"
    webui_help = directory / "_internal" / "powers_tool_webui" / "static" / "help"
    for help_dir, names, label in (
        (cli_help, CLI_HELP_FILES, "CLI"),
        (webui_help, WEBUI_HELP_FILES, "WebUI"),
    ):
        require(help_dir.is_dir(), f"{label} Help directory missing: {help_dir}")
        for name in names:
            require(
                (help_dir / name).is_file(),
                f"{label} Help file missing: {help_dir / name}",
            )
    require(
        not (cli_help / "webui.html").exists()
        and not (cli_help / "webui.zh-TW.html").exists(),
        "CLI Help must not contain WebUI Help files.",
    )
    require(
        not (webui_help / "cli.html").exists()
        and not (webui_help / "cli.zh-TW.html").exists(),
        "WebUI Help must not contain CLI Help files.",
    )
    require(
        not (directory / "powers_tool_cli" / "help").exists()
        and not (directory / "powers_tool_webui" / "static" / "help").exists(),
        "Duplicate Help outside _internal.",
    )
    require(
        not (directory / "resources" / "backend").exists(),
        "Desktop directory must not contain resources\\backend.",
    )
    require(
        not any(directory.rglob("*-portable.exe")),
        "Desktop directory build must not produce a portable executable.",
    )
    if version is None:
        version = version_of()
    _validate_distribution_metadata(directory / "_internal", version)


def build_desktop(
    source_root=None,
    *,
    invoke=None,
    require_windows=True,
    bundle_builder=None,
):
    """Build the shared bundle plus the Electron Desktop directory."""
    if require_windows:
        windows()
    invoke = invoke or Runner()
    source = _source_root(source_root)
    desktop_root = source / "desktop"
    dist_root = source / "dist"
    build_root = source / "build"
    desktop_dist = dist_root / "desktop"
    shared_bundle = dist_root / "powers-tool"
    desktop_directory = desktop_dist / "win-unpacked"

    # Validate every path that will be deleted, built into, or used as a
    # working directory before removing anything, so a linked ancestor
    # (for example dist -> outside the repository) cannot redirect the
    # cleanup or the npm build into the linked target.
    for owned in (desktop_dist, shared_bundle):
        _require_unlinked_under(owned, source)
    _require_unlinked_under(desktop_root, source, "Desktop directory")
    _require_unlinked_under(build_root, source)
    for owned in (desktop_dist, shared_bundle):
        _remove_owned(owned, source)

    if bundle_builder is None:
        build_bundle(
            dist_root,
            build_root,
            source,
            invoke=invoke,
            require_windows=require_windows,
        )
    else:
        bundle_builder(dist_root, build_root, source, invoke=invoke)

    # Exact standalone Bundle root, checked before the Desktop merge
    # (and before npm) so stray Bundle files cannot slip into the ZIP
    # under the merged root's subset checks.
    require(shared_bundle.is_dir(), f"Shared Windows bundle not found: {shared_bundle}")
    validate_bundle_directory(shared_bundle, version_of(source))

    invoke("npm-ci", *npm_command("ci"), cwd=desktop_root)
    invoke("npm-check", *npm_command("run", "check"), cwd=desktop_root)
    invoke("npm-dist-win", *npm_command("run", "dist:win"), cwd=desktop_root)

    require(
        desktop_directory.is_dir(),
        f"Electron directory build did not produce: {desktop_directory}",
    )
    require(shared_bundle.is_dir(), f"Shared Windows bundle not found: {shared_bundle}")
    _require_unlinked_under(desktop_directory, source)
    _require_unlinked_under(shared_bundle, source)
    for entry in sorted(shared_bundle.iterdir()):
        require(not linked(entry), f"Linked build output: {entry}")
        target = desktop_directory / entry.name
        require(not linked(target), f"Linked build output: {target}")
        if entry.is_dir():
            shutil.copytree(entry, target, dirs_exist_ok=True)
        else:
            shutil.copy2(entry, target)

    validate_desktop_directory(desktop_directory, version_of(source))
    print(f"Desktop directory: {desktop_directory}")
    return desktop_directory


def build_release(
    release_root="release",
    version=None,
    source_root=None,
    *,
    invoke=None,
    require_windows=True,
    desktop_builder=None,
):
    """Build wheel, sdist, Windows ZIP and checksums from one source snapshot.

    An existing version directory is never overwritten or deleted; the caller
    must move or remove it explicitly before rebuilding the same version.
    Formal acceptance passes the snapshot it created from the accepted
    commit; ordinary builds snapshot the tracked working tree.
    """
    if require_windows:
        windows()
    invoke = invoke or Runner()
    provided_source = None if source_root is None else _source_root(source_root)
    version = version_of(provided_source or ROOT, requested=version)
    root = output_path(release_root, allow_base=True)
    destination = root / version
    require(
        not destination.exists() and not linked(destination),
        f"Release output already exists; refusing to overwrite: {destination}. "
        "Move or remove that version directory yourself before rebuilding.",
    )
    root.mkdir(parents=True, exist_ok=True)

    def build_from(source):
        version_of(source, version)
        destination.mkdir(parents=False, exist_ok=False)
        invoke(
            "build-distributions",
            sys.executable,
            "-m",
            "build",
            source,
            "--outdir",
            destination,
            python=True,
        )
        if desktop_builder is None:
            build_desktop(
                source,
                invoke=invoke,
                require_windows=require_windows,
            )
        else:
            desktop_builder(source, invoke=invoke)
        create_windows_zip(
            source / "dist" / "desktop" / "win-unpacked",
            destination / release_names(version)[0],
            version,
        )
        check_distribution_metadata(destination, version, source)
        write_checksums(destination, version)
        return destination

    if provided_source is not None:
        result = build_from(provided_source)
    else:
        with tempfile.TemporaryDirectory(
            prefix=f".build-{version}-", dir=root
        ) as temp:
            source = snapshot(Path(temp) / "source")
            result = build_from(source)
    print(f"release artifacts: {result}")
    return result
