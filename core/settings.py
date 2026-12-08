"""Lưu cài đặt cục bộ của ứng dụng trong data/settings.json."""
import json
import os
import threading
from pathlib import Path

from .paths import data_root, default_workspace

DEFAULTS = {
    "theme": "light",
    "workspace": "",
    "engine": "auto",
    "presentation_mode": False,
    "video_output_dir": "",
    "gemini_api_key": "",
}


class SettingsStore:
    def __init__(self, root: Path | None = None):
        self.root = Path(root) if root else data_root()
        self.path = self.root / "settings.json"
        self._lock = threading.Lock()

    def load(self) -> dict:
        with self._lock:
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                data = raw if isinstance(raw, dict) else {}
            except (OSError, ValueError):
                data = {}
        merged = dict(DEFAULTS)
        merged.update(data)
        return merged

    def get(self, key: str, default=None):
        return self.load().get(key, default)

    def save(self, updates: dict) -> dict:
        with self._lock:
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                current = raw if isinstance(raw, dict) else {}
            except (OSError, ValueError):
                current = {}
            merged = dict(DEFAULTS)
            merged.update(current)
            merged.update(updates or {})
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, self.path)
            return merged

    def workspace(self) -> Path:
        saved = str(self.get("workspace", "") or "").strip()
        return Path(saved).expanduser().resolve() if saved else default_workspace()
