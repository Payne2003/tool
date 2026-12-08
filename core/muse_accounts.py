"""Quản lý Tài khoản Muse & Proxy riêng cho từng tài khoản (1 tài khoản = 1 hồ sơ Chrome + 1 Proxy độc lập).

- Lưu siêu dữ liệu tài khoản tại `<data>/muse_accounts.json` (không chứa mật khẩu proxy).
- Lưu tên đăng nhập / mật khẩu proxy tách biệt tại `<data>/muse_proxy_secrets.json` (chỉ đọc cục bộ, không xuất ra log / JSON công khai).
- Hỗ trợ:
  - Thêm từng tài khoản kèm Proxy riêng (`IP:port:user:pass`, `http://...`, `socks5://...`, hoặc để trống = trực tiếp).
  - Nhập hàng loạt nhiều tài khoản kèm proxy (`email|IP:port:user:pass` hoặc `email|http://host:port|mailbox`).
  - Gán danh sách Proxy hàng loạt 1-1 cho các tài khoản đang có.
  - Kiểm tra kết nối Proxy riêng của từng tài khoản hoặc kiểm tra tất cả song song.
  - Mở Chrome đăng nhập Muse & kiểm tra phiên LIVE qua đúng Proxy của tài khoản đó.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import threading
import time
import uuid
from pathlib import Path

from . import muse_chrome, proxy_bridge
from .paths import data_root

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
CHAT_MODES = ("auto", "main", "side")
LOCKED_STATES = {"busy", "authenticating", "checking"}


class MuseAccountError(ValueError):
    """Lỗi thao tác tài khoản Muse."""


class MuseAccountStore:
    def __init__(self, data: Path | None = None, proxy_checker=None, browser_factory=None):
        self.root = Path(data) if data else data_root()
        self.path = self.root / "muse_accounts.json"
        self.secrets_path = self.root / "muse_proxy_secrets.json"
        self.profiles_dir = self.root / "muse_profiles"
        self.lock = threading.RLock()
        self._proxy_checker = proxy_checker or proxy_bridge.check_proxy
        self._browser_factory = browser_factory or muse_chrome.MuseBrowser
        self._checking_proxies: set[str] = set()
        self._active_tasks: set[str] = set()
        self._recover_interrupted()

    # ---- Đọc / ghi an toàn ----
    def _read_accounts(self) -> list[dict]:
        if not self.path.is_file():
            return []
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            return [dict(x) for x in raw if isinstance(x, dict) and x.get("id")] if isinstance(raw, list) else []
        except (OSError, ValueError):
            return []

    def _write_accounts(self, items: list[dict]):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)

    def _read_secrets(self) -> dict[str, dict]:
        if not self.secrets_path.is_file():
            return {}
        try:
            raw = json.loads(self.secrets_path.read_text(encoding="utf-8"))
            return raw if isinstance(raw, dict) else {}
        except (OSError, ValueError):
            return {}

    def _write_secrets(self, secrets: dict[str, dict]):
        self.secrets_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.secrets_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(secrets, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.secrets_path)
        if os.name != "nt":
            try:
                os.chmod(self.secrets_path, 0o600)
            except OSError:
                pass

    def _recover_interrupted(self):
        with self.lock:
            items = self._read_accounts()
            changed = False
            for a in items:
                if a.get("state") in LOCKED_STATES:
                    a["state"] = "ready" if a.get("health") == "LIVE" else "new"
                    a["detail"] = "Sẵn sàng (đã phục hồi sau lần đóng app trước)."
                    changed = True
            if changed:
                self._write_accounts(items)

    def profile_dir(self, acc_id: str) -> Path:
        return self.profiles_dir / str(acc_id)

    def _public_view(self, item: dict, secrets: dict[str, dict]) -> dict:
        out = dict(item)
        sec = secrets.get(item["id"]) or {}
        user = sec.get("username", "")
        out["proxy_has_auth"] = bool(user)
        out["proxy_user_masked"] = proxy_bridge.mask_user(user)
        out["proxy_label"] = proxy_bridge.format_proxy_label(item.get("proxy_endpoint", ""), user)
        if item["id"] in self._checking_proxies:
            chk = dict(out.get("proxy_check") or {})
            chk["state"] = "checking"
            out["proxy_check"] = chk
        return out

    # ---- Truy vấn ----
    def list_accounts(self) -> list[dict]:
        with self.lock:
            secrets = self._read_secrets()
            return [self._public_view(a, secrets) for a in self._read_accounts()]

    def get(self, id_or_email: str) -> dict | None:
        key = str(id_or_email or "").strip().lower()
        if not key:
            return None
        with self.lock:
            secrets = self._read_secrets()
            for a in self._read_accounts():
                if a["id"].lower() == key or a["email"].lower() == key:
                    return self._public_view(a, secrets)
        return None

    def get_proxy_credentials(self, acc_id: str) -> tuple[str, str, str]:
        """Trả (endpoint, username, password) của đúng tài khoản đó cho Chrome / ProxyBridge."""
        with self.lock:
            acc = next((a for a in self._read_accounts() if a["id"] == acc_id), None)
            if not acc:
                raise MuseAccountError("Không tìm thấy tài khoản Muse.")
            endpoint = acc.get("proxy_endpoint") or ""
            sec = self._read_secrets().get(acc_id) or {}
            return endpoint, sec.get("username", ""), sec.get("password", "")

    def summary(self) -> dict:
        accs = self.list_accounts()
        now = time.time()
        ready = sum(
            1
            for a in accs
            if a.get("enabled")
            and a.get("state") not in ("attention",)
            and not (a.get("state") == "limited" and float(a.get("limited_until") or 0) > now)
        )
        live = sum(1 for a in accs if a.get("health") == "LIVE" and a.get("enabled"))
        with_proxy = sum(1 for a in accs if a.get("proxy_endpoint"))
        busy = sum(1 for a in accs if a.get("state") in LOCKED_STATES)
        return {
            "total": len(accs),
            "ready": ready,
            "live": live,
            "with_proxy": with_proxy,
            "busy": busy,
        }

    def list_runnable_accounts(self, account_id: str = "") -> list[dict]:
        """Danh sách tài khoản Muse đang bật & sẵn sàng nhận job tạo video."""
        now = time.time()
        out = []
        for a in self.list_accounts():
            if account_id and a["id"] != account_id and a["email"].lower() != account_id.lower():
                continue
            if not a.get("enabled"):
                continue
            if a.get("state") == "attention":
                continue
            if a.get("state") == "limited":
                until = float(a.get("limited_until") or 0)
                if until == 0 or until > now:
                    continue
            out.append(a)
        return out

    # ---- Thêm / sửa / xóa ----
    def add_account(
        self,
        email: str,
        proxy: str = "",
        mailbox: str = "",
        label: str = "",
        chat_mode: str = "auto",
        headless: bool = False,
        enabled: bool = True,
    ) -> dict:
        em = str(email or "").strip().lower()
        if not EMAIL_RE.match(em):
            raise MuseAccountError(f"Email Muse không hợp lệ: {email!r}")
        endpoint, user, pwd = proxy_bridge.parse_proxy(proxy)
        mode = chat_mode if chat_mode in CHAT_MODES else "auto"
        with self.lock:
            items = self._read_accounts()
            if any(a["email"].lower() == em for a in items):
                raise MuseAccountError(f"Tài khoản Muse '{em}' đã tồn tại.")
            aid = uuid.uuid4().hex[:10]
            acc = {
                "id": aid,
                "email": em,
                "label": str(label or "").strip()[:50],
                "mailbox": str(mailbox or "").strip()[:400],
                "enabled": bool(enabled),
                "chat_mode": mode,
                "headless": bool(headless),
                "proxy_endpoint": endpoint,
                "proxy_check": None,
                "state": "new",
                "health": "UNKNOWN",
                "detail": "Chưa đăng nhập Chrome — bấm Đăng nhập để mở Muse với Proxy riêng.",
                "last_checked": 0.0,
                "limited_until": 0.0,
                "jobs_done": 0,
                "jobs_failed": 0,
                "created_at": int(time.time()),
            }
            items.append(acc)
            self._write_accounts(items)
            secrets = self._read_secrets()
            if endpoint and user:
                secrets[aid] = {"username": user, "password": pwd}
                self._write_secrets(secrets)
            return self._public_view(acc, secrets)

    def add_bulk(self, text: str) -> dict:
        """Nhập hàng loạt từng dòng:
        - `email`
        - `email|IP:port:user:pass`
        - `email|http://host:port`
        - `email|IP:port:user:pass|https://mailbox...`
        Trả {'added': [...], 'errors': [...]}.
        """
        added, errors = [], []
        for idx, raw_line in enumerate(str(text or "").splitlines(), start=1):
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            parts = [p.strip() for p in re.split(r"[|;\t]", line)]
            email = parts[0] if len(parts) >= 1 else ""
            px = parts[1] if len(parts) >= 2 else ""
            mb = parts[2] if len(parts) >= 3 else ""
            try:
                added.append(self.add_account(email=email, proxy=px, mailbox=mb))
            except (MuseAccountError, proxy_bridge.ProxyError) as err:
                errors.append(f"Dòng {idx}: {err}")
        return {"added": added, "errors": errors}

    def update_account(
        self,
        id_or_email: str,
        *,
        label: str | None = None,
        mailbox: str | None = None,
        proxy: str | None = None,
        clear_proxy: bool = False,
        enabled: bool | None = None,
        chat_mode: str | None = None,
        headless: bool | None = None,
    ) -> dict:
        key = str(id_or_email or "").strip().lower()
        with self.lock:
            items = self._read_accounts()
            acc = next((a for a in items if a["id"].lower() == key or a["email"].lower() == key), None)
            if not acc:
                raise MuseAccountError("Không tìm thấy tài khoản Muse.")
            if acc.get("state") in LOCKED_STATES:
                raise MuseAccountError("Tài khoản đang mở Chrome chạy tác vụ — đợi xong rồi sửa.")
            secrets = self._read_secrets()
            if clear_proxy:
                acc["proxy_endpoint"] = ""
                acc["proxy_check"] = None
                secrets.pop(acc["id"], None)
                self._write_secrets(secrets)
            elif proxy is not None:
                endpoint, user, pwd = proxy_bridge.parse_proxy(proxy)
                acc["proxy_endpoint"] = endpoint
                acc["proxy_check"] = None
                if endpoint and user:
                    secrets[acc["id"]] = {"username": user, "password": pwd}
                else:
                    secrets.pop(acc["id"], None)
                self._write_secrets(secrets)
            if label is not None:
                acc["label"] = str(label).strip()[:50]
            if mailbox is not None:
                acc["mailbox"] = str(mailbox).strip()[:400]
            if enabled is not None:
                acc["enabled"] = bool(enabled)
            if chat_mode in CHAT_MODES:
                acc["chat_mode"] = chat_mode
            if headless is not None:
                acc["headless"] = bool(headless)
            self._write_accounts(items)
            return self._public_view(acc, secrets)

    def assign_proxies_bulk(self, proxies_text: str, only_empty: bool = False) -> dict:
        """Gán danh sách Proxy (mỗi dòng 1 proxy) lần lượt 1-1 cho từng tài khoản Muse."""
        raw_lines = [ln.strip() for ln in str(proxies_text or "").splitlines() if ln.strip() and not ln.strip().startswith("#")]
        if not raw_lines:
            raise MuseAccountError("Nhập ít nhất 1 dòng proxy.")
        parsed = [proxy_bridge.parse_proxy(ln) for ln in raw_lines]
        assigned = 0
        with self.lock:
            items = self._read_accounts()
            secrets = self._read_secrets()
            targets = [a for a in items if a.get("state") not in LOCKED_STATES and (not only_empty or not a.get("proxy_endpoint"))]
            for acc, (endpoint, user, pwd) in zip(targets, parsed):
                acc["proxy_endpoint"] = endpoint
                acc["proxy_check"] = None
                if endpoint and user:
                    secrets[acc["id"]] = {"username": user, "password": pwd}
                else:
                    secrets.pop(acc["id"], None)
                assigned += 1
            self._write_accounts(items)
            self._write_secrets(secrets)
        return {"assigned": assigned, "total_proxies": len(parsed), "total_accounts": len(items)}

    def delete_account(self, id_or_email: str, remove_profile: bool = True):
        key = str(id_or_email or "").strip().lower()
        with self.lock:
            items = self._read_accounts()
            acc = next((a for a in items if a["id"].lower() == key or a["email"].lower() == key), None)
            if not acc:
                raise MuseAccountError("Không tìm thấy tài khoản Muse.")
            if acc.get("state") in LOCKED_STATES:
                raise MuseAccountError("Tài khoản đang chạy Chrome — dừng trước khi xóa.")
            self._write_accounts([a for a in items if a["id"] != acc["id"]])
            secrets = self._read_secrets()
            if secrets.pop(acc["id"], None) is not None:
                self._write_secrets(secrets)
        if remove_profile:
            prof = self.profile_dir(acc["id"])
            if prof.exists():
                shutil.rmtree(prof, ignore_errors=True)

    def set_runtime_state(self, acc_id: str, **fields):
        with self.lock:
            items = self._read_accounts()
            for a in items:
                if a["id"] == acc_id:
                    a.update(fields)
                    break
            self._write_accounts(items)

    def increment_stat(self, acc_id: str, done: int = 0, failed: int = 0):
        with self.lock:
            items = self._read_accounts()
            for a in items:
                if a["id"] == acc_id:
                    a["jobs_done"] = int(a.get("jobs_done") or 0) + done
                    a["jobs_failed"] = int(a.get("jobs_failed") or 0) + failed
                    break
            self._write_accounts(items)

    # ---- Kiểm tra Proxy riêng từng tài khoản ----
    def check_account_proxy(self, id_or_email: str, wait: bool = False) -> dict:
        acc = self.get(id_or_email)
        if not acc:
            raise MuseAccountError("Không tìm thấy tài khoản Muse.")
        aid = acc["id"]
        endpoint, user, pwd = self.get_proxy_credentials(aid)
        if not endpoint:
            res = {"state": "direct", "ms": None, "error": "Tài khoản đang dùng kết nối trực tiếp (không gắn proxy).", "at": time.time()}
            self.set_runtime_state(aid, proxy_check=res)
            return res

        with self.lock:
            if aid in self._checking_proxies and not wait:
                return {"state": "checking"}
            self._checking_proxies.add(aid)

        result_holder: dict = {}

        def work():
            try:
                raw = self._proxy_checker(endpoint, user, pwd)
            except Exception:
                raw = {"ok": False, "ms": None, "status": None, "error": "Lỗi kiểm tra proxy."}
            state = "ok" if raw.get("ok") is True else ("untested" if raw.get("ok") is None else "failed")
            rec = {
                "state": state,
                "ms": raw.get("ms"),
                "status": raw.get("status"),
                "error": str(raw.get("error") or "")[:200],
                "at": time.time(),
            }
            result_holder.update(rec)
            with self.lock:
                self.set_runtime_state(aid, proxy_check=rec)
                self._checking_proxies.discard(aid)

        if wait:
            work()
            return result_holder
        threading.Thread(target=work, daemon=True, name=f"proxy-check-{aid}").start()
        return {"state": "checking"}

    def check_all_proxies(self, wait: bool = False) -> int:
        accs = [a for a in self.list_accounts() if a.get("proxy_endpoint")]
        for a in accs:
            self.check_account_proxy(a["id"], wait=wait)
        return len(accs)

    # ---- Chrome gắn đúng hồ sơ & Proxy riêng ----
    def open_browser_for(self, acc_id: str, headless: bool | None = None, downloads: Path | None = None, phase=None):
        acc = self.get(acc_id)
        if not acc:
            raise MuseAccountError("Không tìm thấy tài khoản Muse.")
        endpoint, user, pwd = self.get_proxy_credentials(acc["id"])
        use_headless = acc.get("headless", False) if headless is None else bool(headless)
        dl = downloads or (self.root / "muse_downloads" / acc["id"])
        return self._browser_factory(
            profile=self.profile_dir(acc["id"]),
            downloads=dl,
            headless=use_headless,
            phase=phase or (lambda m: self.set_runtime_state(acc["id"], detail=str(m)[:220])),
            proxy_endpoint=endpoint,
            proxy_username=user,
            proxy_password=pwd,
            side_chat=(acc.get("chat_mode") == "side"),
        )

    def login_account(self, id_or_email: str, wait_seconds: int = 300) -> dict:
        """Mở Chrome có cửa sổ với đúng Proxy riêng của tài khoản để đăng nhập Muse."""
        acc = self.get(id_or_email)
        if not acc:
            raise MuseAccountError("Không tìm thấy tài khoản Muse.")
        aid = acc["id"]
        if acc.get("state") in LOCKED_STATES:
            raise MuseAccountError("Tài khoản này đang bận mở Chrome.")
        self.set_runtime_state(aid, state="authenticating", detail="Đang mở Chrome với Proxy riêng để đăng nhập…")
        browser = None
        try:
            browser = self.open_browser_for(aid, headless=False)
            browser.login(acc["email"], mailbox=acc.get("mailbox", ""), wait_seconds=wait_seconds)
            self.set_runtime_state(
                aid,
                state="ready",
                health="LIVE",
                last_checked=time.time(),
                limited_until=0.0,
                detail="Đã đăng nhập thành công · Sẵn sàng tạo video.",
            )
            return self.get(aid) or acc
        except Exception as err:
            self.set_runtime_state(aid, state="attention", health="LOGIN_REQUIRED", detail=str(err)[:220])
            raise
        finally:
            if browser:
                browser.close()

    def check_session(self, id_or_email: str, headless: bool = True) -> dict:
        """Kiểm tra phiên đăng nhập Muse bằng đúng Proxy riêng của tài khoản (không tốn credit)."""
        acc = self.get(id_or_email)
        if not acc:
            raise MuseAccountError("Không tìm thấy tài khoản Muse.")
        aid = acc["id"]
        if acc.get("state") in LOCKED_STATES:
            raise MuseAccountError("Tài khoản này đang bận mở Chrome.")
        prev_state = acc.get("state", "new")
        self.set_runtime_state(aid, state="checking", detail="Đang kiểm tra phiên Muse qua Proxy riêng…")
        browser = None
        try:
            browser = self.open_browser_for(aid, headless=headless)
            health_code, message = browser.check_session()
            new_state = "ready" if health_code == "LIVE" else ("attention" if health_code == "LOGIN_REQUIRED" else prev_state)
            self.set_runtime_state(
                aid,
                state=new_state,
                health=health_code,
                last_checked=time.time(),
                detail=message or f"Trạng thái phiên: {health_code}",
            )
            return {"health": health_code, "detail": message, "account": self.get(aid)}
        except Exception as err:
            self.set_runtime_state(aid, state=prev_state, health="NETWORK_ERROR", detail=str(err)[:220])
            raise
        finally:
            if browser:
                browser.close()
