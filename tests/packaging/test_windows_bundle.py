from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
INSPECTOR_PATH = Path(__file__).with_name("inspect_windows_bundle.py")


def _load_inspector():
    spec = importlib.util.spec_from_file_location(
        "powers_tool_windows_bundle_inspector", INSPECTOR_PATH
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_shared_spec_has_three_onedir_executables_and_one_collect() -> None:
    text = (ROOT / "scripts" / "powers-tool-windows.spec").read_text(
        encoding="utf-8"
    )

    assert text.count("Analysis(") == 3
    assert text.count("PYZ(") == 3
    assert text.count("EXE(") == 3
    assert text.count("exclude_binaries=True") == 3
    assert text.count('contents_directory="_internal"') == 3
    assert "host_analysis = Analysis(" in text
    assert "host_pyz = PYZ(host_analysis.pure)" in text
    assert 'name="powers-tool-webui-host"' in text
    assert 'parser.add_argument("--source-root", required=True)' in text
    assert (
        'POWERS_ICON = source_root / "desktop" / "assets" / "powers-icon.ico"'
        in text
    )
    assert (
        'LAUNCHER_ICON_DATA = [(str(POWERS_ICON), "powers_tool_webui/assets")]'
        in text
    )
    assert "datas=[*PROJECT_METADATA, *WEBUI_STATIC, *LAUNCHER_ICON_DATA]" in text
    assert text.count("datas=[*PROJECT_METADATA, *WEBUI_STATIC]") == 1
    assert 'SRC_ROOT / "powers_tool_cli" / "help"' in text
    assert '"powers_tool_cli/help"' in text
    assert 'SRC_ROOT / "powers_tool_webui" / "static"' in text
    assert '"powers_tool_webui/static"' in text
    assert "collect_data_files" not in text
    assert "datas=[*PROJECT_METADATA, *CLI_HELP]" in text
    assert text.count("icon=str(POWERS_ICON)") == 2
    cli_exe = text[text.index("cli_exe = EXE(") : text.index("launcher_exe = EXE(")]
    launcher_exe = text[
        text.index("launcher_exe = EXE(") : text.index("host_exe = EXE(")
    ]
    host_exe = text[text.index("host_exe = EXE(") : text.index("\n\n\nCOLLECT(")]
    assert "icon=str(POWERS_ICON)" in cli_exe
    assert "icon=str(POWERS_ICON)" in launcher_exe
    assert "icon=" not in host_exe
    launcher_analysis = text[
        text.index("launcher_analysis = Analysis(") : text.index("host_analysis = Analysis(")
    ]
    host_analysis = text[
        text.index("host_analysis = Analysis(") : text.index("\n\n\ncli_pyz")
    ]
    assert "LAUNCHER_ICON_DATA" in launcher_analysis
    assert "LAUNCHER_ICON_DATA" not in host_analysis
    assert text.count("COLLECT(") == 1
    assert "MERGE" not in text


def test_windows_bundle_entry_delegates_to_python_builder() -> None:
    text = (ROOT / "scripts" / "build_windows_bundle.ps1").read_text(
        encoding="utf-8"
    )
    assert '[string]$DistPath = "dist"' in text
    assert " bundle " in text
    assert "release_tool.py" in text
    assert "PyInstaller" not in text
    assert "tkinter" not in text


def test_bundle_inspector_compares_the_complete_static_tree(tmp_path: Path) -> None:
    inspector = _load_inspector()
    source_static = tmp_path / "source-static"
    bundled_static = tmp_path / "bundle" / "_internal" / "powers_tool_webui" / "static"
    source_static.joinpath("nested").mkdir(parents=True)
    source_static.joinpath("index.html").write_text("index", encoding="utf-8")
    source_static.joinpath("nested", "app.js").write_text("app", encoding="utf-8")
    bundled_static.mkdir(parents=True)
    for source in source_static.rglob("*"):
        if source.is_file():
            target = bundled_static / source.relative_to(source_static)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(source.read_bytes())

    source_cli_help = tmp_path / "source-cli-help"
    bundled_cli_help = tmp_path / "bundle" / "_internal" / "powers_tool_cli" / "help"
    source_cli_help.mkdir(parents=True)
    source_cli_help.joinpath("cli.html").write_text("cli", encoding="utf-8")
    source_cli_help.joinpath("help.css").write_text("css", encoding="utf-8")
    bundled_cli_help.mkdir(parents=True)
    for source in source_cli_help.rglob("*"):
        if source.is_file():
            target = bundled_cli_help / source.relative_to(source_cli_help)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(source.read_bytes())

    bundle = tmp_path / "bundle"
    (bundle / "powers-tool.exe").write_bytes(b"")
    (bundle / "powers-tool-webui-launcher.exe").write_bytes(b"")
    (bundle / "powers-tool-webui-host.exe").write_bytes(b"")
    for relative_path in (
        "LICENSE",
        "THIRD_PARTY_NOTICES.txt",
        "third_party/licenses/zeroconf-COPYING",
    ):
        notice = bundle / relative_path
        notice.parent.mkdir(parents=True, exist_ok=True)
        notice.write_text("fixture license notice\n", encoding="utf-8")

    metadata_dir = bundle / "_internal" / "powers_tool-2.0.0.dist-info"
    metadata_dir.mkdir(parents=True)
    (metadata_dir / "METADATA").write_text(
        "Name: powers-tool\nVersion: 2.0.0\n", encoding="utf-8"
    )

    inspector.inspect_bundle(
        bundle,
        source_static=source_static,
        source_cli_help=source_cli_help,
        expected_version="2.0.0",
    )

    # A missing file inside the otherwise permitted third_party directory must
    # still fail the inspector, not just missing top-level root entries.
    copying = bundle / "third_party" / "licenses" / "zeroconf-COPYING"
    copying.unlink()
    with pytest.raises(AssertionError, match="missing bundled license notice"):
        inspector.inspect_bundle(
            bundle,
            source_static=source_static,
            source_cli_help=source_cli_help,
            expected_version="2.0.0",
        )


def test_bundle_inspector_desktop_root_mode(tmp_path: Path) -> None:
    inspector = _load_inspector()
    source_static = tmp_path / "source-static"
    source_static.mkdir()
    source_static.joinpath("index.html").write_text("index", encoding="utf-8")
    source_cli_help = tmp_path / "source-cli-help"
    source_cli_help.mkdir()
    source_cli_help.joinpath("cli.html").write_text("cli", encoding="utf-8")

    bundle = tmp_path / "desktop"
    bundled_static = bundle / "_internal" / "powers_tool_webui" / "static"
    bundled_static.mkdir(parents=True)
    bundled_static.joinpath("index.html").write_text("index", encoding="utf-8")
    bundled_cli_help = bundle / "_internal" / "powers_tool_cli" / "help"
    bundled_cli_help.mkdir(parents=True)
    bundled_cli_help.joinpath("cli.html").write_text("cli", encoding="utf-8")
    for name in (
        "Powers Tool.exe",
        "powers-tool.exe",
        "powers-tool-webui-launcher.exe",
        "powers-tool-webui-host.exe",
        "electron.dll",
    ):
        (bundle / name).write_bytes(b"")
    (bundle / "resources").mkdir()
    for relative_path in (
        "LICENSE",
        "THIRD_PARTY_NOTICES.txt",
        "third_party/licenses/zeroconf-COPYING",
    ):
        notice = bundle / relative_path
        notice.parent.mkdir(parents=True, exist_ok=True)
        notice.write_text("fixture license notice\n", encoding="utf-8")
    metadata_dir = bundle / "_internal" / "powers_tool-4.0.0.dist-info"
    metadata_dir.mkdir(parents=True)
    (metadata_dir / "METADATA").write_text(
        "Name: powers-tool\nVersion: 4.0.0\n", encoding="utf-8"
    )

    # The standalone bundle contract rejects Electron entries...
    with pytest.raises(AssertionError, match="expected shared bundle root"):
        inspector.inspect_bundle(
            bundle,
            source_static=source_static,
            source_cli_help=source_cli_help,
            expected_version="4.0.0",
        )
    # ...while Desktop root mode applies the same bundle checks to the
    # extracted release directory.
    inspector.inspect_bundle(
        bundle,
        source_static=source_static,
        source_cli_help=source_cli_help,
        expected_version="4.0.0",
        desktop_root=True,
    )
    (bundle / "resources" / "backend").mkdir()
    with pytest.raises(AssertionError):
        inspector.inspect_bundle(
            bundle,
            source_static=source_static,
            source_cli_help=source_cli_help,
            expected_version="4.0.0",
            desktop_root=True,
        )
