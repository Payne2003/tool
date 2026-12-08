"""Đường dẫn dữ liệu và thư mục làm việc của HanaFlow Studio.

- Chạy từ mã nguồn: dữ liệu lưu ở data/ cạnh main.py.
- Chạy bản đóng gói (.exe): dữ liệu lưu ở %LOCALAPPDATA%\\HanaFlow\\data (Windows) hoặc
  ~/Library/Application Support/HanaFlow/data (macOS), tránh mất dữ liệu khi cập nhật.
- Có thể ghi đè qua biến môi trường HANAFLOW_DATA và HANAFLOW_WORKSPACE.
"""
import os
import sys
from pathlib import Path

APP_NAME = "HanaFlow"
DISPLAY_NAME = "HanaFlow"
SOURCE_ROOT = Path(__file__).resolve().parent.parent


def frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def resource_root() -> Path:
    if frozen():
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    return SOURCE_ROOT


def data_root() -> Path:
    configured = os.environ.get("HANAFLOW_DATA", "").strip()
    if configured:
        return Path(configured).expanduser().resolve()
    if frozen():
        if sys.platform == "darwin":
            return Path.home() / "Library" / "Application Support" / APP_NAME / "data"
        if os.name == "nt":
            base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
            return Path(base) / APP_NAME / "data"
        return Path.home() / ".local" / "share" / APP_NAME / "data"
    return SOURCE_ROOT / "data"


def default_workspace() -> Path:
    configured = os.environ.get("HANAFLOW_WORKSPACE", "").strip()
    if configured:
        return Path(configured).expanduser().resolve()
    return Path.home() / "HanaFlow"
