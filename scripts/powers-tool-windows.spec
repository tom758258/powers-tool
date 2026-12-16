# -*- mode: python ; coding: utf-8 -*-

import argparse
from pathlib import Path

from PyInstaller.building.api import COLLECT, EXE, PYZ
from PyInstaller.building.build_main import Analysis
from PyInstaller.utils.hooks import collect_submodules, copy_metadata


parser = argparse.ArgumentParser()
parser.add_argument("--source-root", required=True)
args = parser.parse_args()

source_root = Path(args.source_root).resolve()
SRC_ROOT = source_root / "src"
POWERS_ICON = source_root / "desktop" / "assets" / "powers-icon.ico"

PROJECT_METADATA = copy_metadata("powers-tool")
VISA_BACKENDS = collect_submodules(
    "pyvisa_py", filter=lambda name: not name.startswith("pyvisa_py.testsuite")
)
CLI_HELP = [
    (str(SRC_ROOT / "powers_tool_cli" / "help"), "powers_tool_cli/help"),
]
WEBUI_STATIC = [
    (str(SRC_ROOT / "powers_tool_webui" / "static"), "powers_tool_webui/static"),
]
LAUNCHER_ICON_DATA = [(str(POWERS_ICON), "powers_tool_webui/assets")]


cli_analysis = Analysis(
    [str(SRC_ROOT / "powers_tool_cli" / "cli.py")],
    pathex=[str(SRC_ROOT)],
    binaries=[],
    datas=[*PROJECT_METADATA, *CLI_HELP],
    hiddenimports=VISA_BACKENDS,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)

launcher_analysis = Analysis(
    [str(SRC_ROOT / "powers_tool_webui" / "launcher.py")],
    pathex=[str(SRC_ROOT)],
    binaries=[],
    datas=[*PROJECT_METADATA, *WEBUI_STATIC, *LAUNCHER_ICON_DATA],
    hiddenimports=VISA_BACKENDS,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)

host_analysis = Analysis(
    [str(SRC_ROOT / "powers_tool_webui" / "_desktop_host.py")],
    pathex=[str(SRC_ROOT)],
    binaries=[],
    datas=[*PROJECT_METADATA, *WEBUI_STATIC],
    hiddenimports=VISA_BACKENDS,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)


cli_pyz = PYZ(cli_analysis.pure)
launcher_pyz = PYZ(launcher_analysis.pure)
host_pyz = PYZ(host_analysis.pure)

cli_exe = EXE(
    cli_pyz,
    cli_analysis.scripts,
    exclude_binaries=True,
    name="powers-tool",
    console=True,
    contents_directory="_internal",
    icon=str(POWERS_ICON),
)

launcher_exe = EXE(
    launcher_pyz,
    launcher_analysis.scripts,
    exclude_binaries=True,
    name="powers-tool-webui-launcher",
    console=False,
    contents_directory="_internal",
    icon=str(POWERS_ICON),
)

host_exe = EXE(
    host_pyz,
    host_analysis.scripts,
    exclude_binaries=True,
    name="powers-tool-webui-host",
    console=True,
    contents_directory="_internal",
)


COLLECT(
    cli_exe,
    launcher_exe,
    host_exe,
    cli_analysis.binaries,
    cli_analysis.zipfiles,
    cli_analysis.datas,
    launcher_analysis.binaries,
    launcher_analysis.zipfiles,
    launcher_analysis.datas,
    host_analysis.binaries,
    host_analysis.zipfiles,
    host_analysis.datas,
    name="powers-tool",
)
