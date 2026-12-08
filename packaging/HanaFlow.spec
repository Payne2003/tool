# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec đóng gói HanaFlow Studio (Windows .exe + hanaflow-cli.exe dùng chung _internal)."""
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files

ROOT = Path(SPECPATH).resolve().parent
ICON = ROOT / "packaging" / "hanaflow.ico"
DATAS = [
    (str(ROOT / "ui" / "assets" / "logo.png"), "ui/assets"),
] + collect_data_files("certifi")

HIDDEN = [
    "PySide6.QtSvg",
    "certifi",
    "core.agent_cli",
    "core.builtin_workflows",
    "core.paths",
    "core.settings",
    "core.showcase",
    "core.skill_sync",
    "core.updater",
    "core.version",
    "core.workflows",
    "ui.app",
    "ui.dialogs",
    "ui.icons",
    "ui.theme",
    "ui.widgets",
    "ui.pages.showcase",
    "ui.pages.runner",
    "ui.pages.workflows",
    "ui.pages.settings",
]
EXCLUDES = ["selenium", "tkinter", "matplotlib", "numpy", "scipy", "pandas"]

a_gui = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=DATAS,
    hiddenimports=HIDDEN,
    excludes=EXCLUDES,
    noarchive=False,
)
a_cli = Analysis(
    [str(ROOT / "cli.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=collect_data_files("certifi"),
    hiddenimports=["certifi", "core.agent_cli", "core.showcase", "core.updater", "core.workflows"],
    excludes=EXCLUDES,
    noarchive=False,
)
MERGE((a_gui, "HanaFlow", "HanaFlow"), (a_cli, "hanaflow-cli", "hanaflow-cli"))

pyz_gui = PYZ(a_gui.pure)
exe_gui = EXE(
    pyz_gui,
    a_gui.scripts,
    [],
    exclude_binaries=True,
    name="HanaFlow",
    icon=str(ICON) if ICON.is_file() else None,
    debug=False,
    strip=False,
    upx=True,
    console=False,
)

pyz_cli = PYZ(a_cli.pure)
exe_cli = EXE(
    pyz_cli,
    a_cli.scripts,
    [],
    exclude_binaries=True,
    name="hanaflow-cli",
    icon=str(ICON) if ICON.is_file() else None,
    debug=False,
    strip=False,
    upx=True,
    console=True,
)

coll = COLLECT(
    exe_gui,
    a_gui.binaries,
    a_gui.datas,
    exe_cli,
    a_cli.binaries,
    a_cli.datas,
    strip=False,
    upx=True,
    name="HanaFlow",
)
