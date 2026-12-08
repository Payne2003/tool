"""Tự cập nhật HanaFlow Studio từ GitHub Releases (Payne2003/tool).

- Kiểm tra bản mới nhất qua https://github.com/<UPDATE_REPO>/releases/latest (không bị giới hạn 60 req/giờ như API).
- Khi người dùng bấm Cập nhật trên Windows bản .exe: tải HanaFlow-Setup-<version>.exe, xác minh SHA-256,
  chạy bộ cài im lặng với /RELAUNCH=1 rồi tắt app để bộ cài chép đè và tự mở lại app.
- Toàn bộ dữ liệu (%LOCALAPPDATA%\\HanaFlow\\data) được giữ nguyên khi cập nhật.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path
from typing import Callable

from .paths import data_root, frozen
from .version import APP_VERSION, UPDATE_REPO

CHECK_INTERVAL = 6 * 3600
ASSET_RE = re.compile(r"^HanaFlow-Setup-[0-9][0-9.]*\.exe$")
RETRY_WAITS = (2, 5)


def parse_version(text: str | None) -> tuple[int, ...] | None:
    match = re.fullmatch(r"v?(\d+(?:\.\d+){0,3})", str(text or "").strip())
    return tuple(int(part) for part in match.group(1).split(".")) if match else None


def newer(candidate: str | None, current: str = APP_VERSION) -> bool:
    a, b = parse_version(candidate), parse_version(current)
    if not a or not b:
        return False
    width = max(len(a), len(b))
    return a + (0,) * (width - len(a)) > b + (0,) * (width - len(b))


def _ssl_context() -> ssl.SSLContext:
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def http_get(url: str, timeout: int = 20, headers: dict | None = None):
    req = urllib.request.Request(
        url,
        headers={"User-Agent": f"HanaFlow-Updater/{APP_VERSION}", **(headers or {})},
    )
    return urllib.request.urlopen(req, timeout=timeout, context=_ssl_context())


def curl_path() -> str | None:
    if os.name != "nt":
        return None
    system = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "curl.exe"
    return str(system) if system.is_file() else shutil.which("curl.exe")


def curl_fetch(url: str, target: Path, timeout: int = 60, resume: bool = False) -> str:
    curl = curl_path()
    if not curl:
        raise OSError("Máy không có curl.exe")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    base = [
        curl, "-sS", "-L", "--fail", "--proto", "=https", "--proto-redir", "=https",
        "--retry", "2", "--connect-timeout", "20", "--max-time", str(int(timeout)),
        "-A", f"HanaFlow-Updater/{APP_VERSION}", "-w", "%{url_effective}", "-o", str(target),
    ] + (["-C", "-"] if resume else [])
    for extra in (["--ssl-revoke-best-effort"], []):
        result = subprocess.run(base + extra + [url], capture_output=True, text=True, timeout=timeout + 30, creationflags=flags)
        if result.returncode == 2 and extra:
            continue
        if result.returncode:
            raise OSError(f"curl mã {result.returncode}: {result.stderr.strip()[:160]}")
        return result.stdout.strip()
    raise OSError("curl không chạy được")


class Updater:
    def __init__(
        self,
        data: Path | None = None,
        busy: Callable[[], bool] = lambda: False,
        exit_app: Callable[[], None] | None = None,
        repo: str = UPDATE_REPO,
        opener=http_get,
        clock=time.time,
        launcher=None,
        sleep=time.sleep,
        curl=curl_fetch,
        supported: bool | None = None,
    ):
        self.data = Path(data) if data else data_root()
        self.dir = self.data / "updates"
        self.log_file = self.data / "logs" / "update.log"
        self.busy = busy
        self.exit_app = exit_app
        self.repo = repo
        self.opener = opener
        self.clock = clock
        self.launcher = launcher or self.launch_installer
        self.sleep = sleep
        self.curl = curl
        self.lock = threading.Lock()
        is_supported = (frozen() and os.name == "nt") if supported is None else bool(supported)
        self.state = {
            "current": APP_VERSION,
            "latest": None,
            "available": False,
            "checked_at": None,
            "error": "",
            "phase": "idle",
            "progress": 0,
            "supported": is_supported,
            "repo": repo,
        }
        self.asset: dict | None = None
        self._check_previous()

    def log(self, text: str):
        try:
            self.log_file.parent.mkdir(parents=True, exist_ok=True)
            with self.log_file.open("a", encoding="utf-8") as handle:
                handle.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] (v{APP_VERSION}) {text}\n")
        except OSError:
            pass

    def _check_previous(self):
        marker = self.dir / "pending.json"
        try:
            pending = json.loads(marker.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        marker.unlink(missing_ok=True)
        if newer(pending.get("version"), APP_VERSION):
            self.state.update(
                phase="error",
                error=f"Lần cập nhật lên v{pending.get('version')} chưa hoàn tất. Bấm Tải bộ cài để cài thủ công.",
            )
            self.log(f"Phát hiện cập nhật v{pending.get('version')} chưa thành công.")
        else:
            self.log("Cập nhật phiên bản mới thành công.")

    def status(self) -> dict:
        with self.lock:
            return dict(self.state)

    def _set(self, **values):
        with self.lock:
            self.state.update(values)

    def release_page(self) -> str:
        return f"https://github.com/{self.repo}/releases/latest"

    def check(self) -> dict:
        if not self.repo:
            self._set(error="Chưa cấu hình kho phát hành cập nhật.")
            return self.status()
        base = f"https://github.com/{self.repo}/releases"
        try:
            tag = self._latest_tag(base)
            version = tag.lstrip("v")
            name = f"HanaFlow-Setup-{version}.exe"
            digest = self._release_digest(base, tag, name)
            asset = {
                "name": name,
                "browser_download_url": f"{base}/download/{tag}/{name}",
                "size": 0,
                "digest": digest,
            }
            self.asset = asset if ASSET_RE.match(name) else None
            avail = bool(self.asset) and newer(tag)
            self._set(latest=version, available=avail, checked_at=self.clock(), error="", phase="idle")
            self.log(f"Kiểm tra: mới nhất {tag}, available={avail}.")
        except urllib.error.HTTPError as err:
            msg = "Chưa có bản phát hành .exe trên GitHub Releases." if err.code == 404 else f"GitHub trả mã {err.code}."
            self._set(checked_at=self.clock(), error=msg, available=False)
            self.log("Kiểm tra lỗi: " + msg)
        except (OSError, ValueError) as err:
            msg = str(err) if "Chưa có bản phát hành" in str(err) else f"Không kiểm tra được cập nhật: {str(err)[:160]}"
            self._set(checked_at=self.clock(), error=msg, available=False)
            self.log("Kiểm tra lỗi: " + msg)
        return self.status()

    def _latest_tag(self, base: str) -> str:
        errors = []
        try:
            with self.opener(f"{base}/latest") as resp:
                match = re.search(r"/releases/tag/(v?[0-9][0-9.]*)$", resp.geturl() or "")
            if match:
                return match.group(1)
            errors.append("Chưa có bản phát hành nào trên GitHub.")
        except (OSError, ValueError) as err:
            errors.append(str(err)[:100])
        try:
            with self.opener(f"https://api.github.com/repos/{self.repo}/releases/latest") as resp:
                tag = str(json.loads(resp.read(1_000_000)).get("tag_name") or "")
            if parse_version(tag):
                return tag
        except urllib.error.HTTPError as err:
            if err.code == 404:
                raise ValueError("Chưa có bản phát hành nào trên GitHub.") from None
            errors.append(f"API mã {err.code}")
        except (OSError, ValueError) as err:
            errors.append(str(err)[:100])
        if os.name == "nt":
            try:
                self.dir.mkdir(parents=True, exist_ok=True)
                tmp = self.dir / "latest.html"
                try:
                    final = self.curl(f"{base}/latest", tmp, timeout=30)
                finally:
                    tmp.unlink(missing_ok=True)
                match = re.search(r"/releases/tag/(v?[0-9][0-9.]*)$", final or "")
                if match:
                    return match.group(1)
            except (OSError, subprocess.SubprocessError):
                pass
        raise ValueError("; ".join(errors) or "Không tìm thấy bản phát hành.")

    def _release_digest(self, base: str, tag: str, name: str) -> str:
        try:
            with self.opener(f"{base}/download/{tag}/{name}.sha256") as resp:
                found = re.search(r"\b([0-9a-fA-F]{64})\b", resp.read(4096).decode("ascii", "ignore"))
                if found:
                    return "sha256:" + found.group(1).lower()
        except (OSError, ValueError):
            pass
        return ""

    def start_install(self) -> dict:
        st = self.status()
        if not st["available"] or not self.asset:
            raise ValueError("Chưa có bản cập nhật mới. Bấm Kiểm tra cập nhật trước.")
        if not st["supported"]:
            webbrowser.open(self.release_page())
            return self.status()
        if st["phase"] in ("downloading", "installing"):
            raise ValueError("Đang tải hoặc cài đặt bản cập nhật.")
        if self.busy():
            raise ValueError("Đang có workflow CLI chạy. Hãy đợi xong rồi cập nhật.")
        self._set(phase="downloading", progress=0, error="")
        threading.Thread(target=self._install_worker, daemon=True).start()
        return self.status()

    def download(self) -> Path:
        assert self.asset is not None
        name = str(self.asset["name"])
        digest = str(self.asset.get("digest") or "")
        expected = digest.split(":", 1)[1].lower() if digest.startswith("sha256:") else ""
        self.dir.mkdir(parents=True, exist_ok=True)
        target = self.dir / name
        part = self.dir / (name + ".part")
        part.unlink(missing_ok=True)

        for wait in (*RETRY_WAITS, None):
            try:
                self._download_part(self.asset["browser_download_url"], part)
                break
            except urllib.error.HTTPError:
                raise
            except (OSError, ValueError) as err:
                self.log(f"Tải lỗi, thử lại: {str(err)[:200]}")
            if wait:
                self.sleep(wait)
        else:
            if os.name == "nt":
                self.curl(self.asset["browser_download_url"], part, timeout=1800, resume=part.exists())
            else:
                part.unlink(missing_ok=True)
                raise ValueError("Không tải được bộ cài từ GitHub.")

        hasher = hashlib.sha256()
        with open(part, "rb") as handle:
            for chunk in iter(lambda: handle.read(1 << 20), b""):
                hasher.update(chunk)
        if expected and hasher.hexdigest() != expected:
            part.unlink(missing_ok=True)
            raise ValueError("Bộ cài tải về không khớp mã SHA-256 của GitHub. Đã hủy cài đặt.")
        os.replace(part, target)
        return target

    def _download_part(self, url: str, part: Path):
        have = part.stat().st_size if part.exists() else 0
        headers = {"Range": f"bytes={have}-"} if have else None
        with (self.opener(url, timeout=60, headers=headers) if headers else self.opener(url, timeout=60)) as resp:
            resumed = bool(have and getattr(resp, "status", None) == 206)
            length = int(resp.headers.get("Content-Length") or 0)
            total = (have + length) if resumed else length
            done = have if resumed else 0
            with open(part, "ab" if resumed else "wb") as handle:
                while True:
                    chunk = resp.read(1 << 20)
                    if not chunk:
                        break
                    handle.write(chunk)
                    done += len(chunk)
                    if total:
                        self._set(progress=min(99, int(done * 100 / total)))
        if total and done < total:
            raise ValueError(f"Mạng ngắt giữa chừng ({done}/{total} byte).")

    def _install_worker(self):
        try:
            installer = self.download()
            self.log(f"Đã tải xong bộ cài: {installer}")
            if self.busy():
                raise ValueError("Có workflow CLI đang chạy, tạm hoãn cập nhật.")
            self._set(phase="installing", progress=100)
            try:
                (self.dir / "pending.json").write_text(
                    json.dumps({"version": self.status()["latest"]}), encoding="utf-8"
                )
            except OSError:
                pass
            self.launcher(installer)
            if self.exit_app:
                self.sleep(1.0)
                self.exit_app()
        except (OSError, ValueError) as err:
            self.log(f"Cập nhật lỗi: {err}")
            self._set(phase="error", error=str(err)[:280])

    def launch_installer(self, installer: Path):
        flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        setup_log = self.log_file.parent / "update-setup.log"
        setup_log.parent.mkdir(parents=True, exist_ok=True)
        subprocess.Popen(
            [
                str(installer),
                "/SILENT",
                "/SUPPRESSMSGBOXES",
                "/NORESTART",
                "/CLOSEAPPLICATIONS",
                "/RELAUNCH=1",
                f"/LOG={setup_log}",
            ],
            creationflags=flags,
            close_fds=True,
        )
