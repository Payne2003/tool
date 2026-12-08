# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec đóng gói HanaFlow Studio (Windows .exe + hanaflow-cli.exe + imageio-ffmpeg tích hợp)."""
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, collect_all

ROOT = Path(SPECPATH).resolve().parent
ICON = ROOT / "packaging" / "hanaflow.ico"
FF_DATAS, FF_BINS, FF_HIDDEN = collect_all("imageio_ffmpeg")
DATAS = [
    (str(ROOT / "ui" / "assets" / "logo.png"), "ui/assets"),
] + collect_data_files("certifi") + FF_DATAS

HIDDEN = [
    "PySide6.QtSvg",
    "certifi",
    "core.agent_cli",
    "core.auto_edit",
    "core.builtin_workflows",
    "core.film_studio",
    "core.paths",
    "core.settings",
    "core.showcase",
    "core.skill_sync",
    "core.updater",
    "core.version",
    "core.video_batch",
    "core.video_tools",
    "core.workflows",
    "ui.app",
    "ui.dialogs",
    "ui.icons",
    "ui.theme",
    "ui.widgets",
    "ui.pages.auto_edit",
    "ui.pages.batch_video",
    "ui.pages.film_studio",
    "ui.pages.runner",
    "ui.pages.settings",
    "ui.pages.showcase",
    "ui.pages.workflows",
] + FF_HIDDEN
EXCLUDES = ["selenium", "tkinter", "matplotlib", "numpy", "scipy", "pandas"]

a_gui = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=FF_BINS,
    datas=DATAS,
    hiddenimports=HIDDEN,
    excludes=EXCLUDES,
    noarchive=False,
)
a_cli = Analysis(
    [str(ROOT / "cli.py")],
    pathex=[str(ROOT)],
    binaries=FF_BINS,
    datas=collect_data_files("certifi") + FF_DATAS,
    hiddenimports=[
        "certifi",
        "core.agent_cli",
        "core.auto_edit",
        "core.film_studio",
        "core.showcase",
        "core.updater",
        "core.video_batch",
        "core.video_tools",
        "core.workflows",
    ] + FF_HIDDEN,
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
