"""Cầu nối Proxy cục bộ (ProxyBridge) + bộ phân tích / kiểm tra proxy cho từng tài khoản Muse.

- Hỗ trợ đầy đủ định dạng phổ biến:
  - `IP:port:user:pass` (HTTP proxy có xác thực)
  - `http://user:pass@host:port` (HTTP proxy có xác thực)
  - `http://host:port`, `https://host:port`, `socks5://host:port` (proxy không mật khẩu)
- Khi tài khoản Muse dùng proxy HTTP có tên đăng nhập / mật khẩu, mỗi tài khoản mở một `ProxyBridge`
  lắng nghe tại `127.0.0.1:<cổng ngẫu nhiên>` để tự chèn header `Proxy-Authorization: Basic ...`
  trước khi chuyển tiếp lên proxy gốc → Chrome chạy mượt, không bật popup đòi mật khẩu và không lộ
  mật khẩu trong tham số dòng lệnh Chrome.
"""
from __future__ import annotations

import base64
import select
import socket
import socketserver
import ssl
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import quote, unquote, urlparse, urlsplit

DEFAULT_CHECK_URL = "https://www.gstatic.com/generate_204"
CHECK_TIMEOUT = 15


class ProxyError(ValueError):
    """Lỗi định dạng hoặc kết nối proxy."""


def _ssl_context() -> ssl.SSLContext:
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def validate_proxy(value: str) -> str:
    """Kiểm tra địa chỉ proxy không chứa mật khẩu: http://host:port, https://host:port hoặc socks5://host:port."""
    if not isinstance(value, str):
        raise ProxyError("Địa chỉ proxy không hợp lệ.")
    value = value.strip()
    if not value:
        return ""
    try:
        parsed = urlparse(value)
        port = parsed.port
    except ValueError:
        raise ProxyError("Địa chỉ hoặc cổng proxy không hợp lệ.") from None
    if (
        parsed.scheme not in ("http", "https", "socks5")
        or not parsed.hostname
        or not port
        or not (1 <= port <= 65535)
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path
        or parsed.params
        or parsed.query
        or parsed.fragment
        or any(char.isspace() or ord(char) < 32 for char in value)
    ):
        raise ProxyError("Dùng proxy dạng IP:port:user:pass hoặc http://host:port, https://host:port, socks5://host:port.")
    return value


def parse_proxy(raw: str) -> tuple[str, str, str]:
    """Phân tích chuỗi proxy → (endpoint, username, password).

    Hỗ trợ:
      - rỗng → ("", "", "") (dùng kết nối trực tiếp)
      - `IP:port` → ("http://IP:port", "", "")
      - `IP:port:user:pass` → ("http://IP:port", user, pass)
      - `http://user:pass@host:port` → ("http://host:port", user, pass)
      - `http://host:port` / `https://host:port` / `socks5://host:port`
    """
    if raw is None:
        return "", "", ""
    if not isinstance(raw, str):
        raise ProxyError("Địa chỉ proxy không hợp lệ.")
    text = raw.strip()
    if not text:
        return "", "", ""

    if "://" not in text:
        parts = text.split(":")
        if len(parts) == 2:
            host, port = parts
            return validate_proxy(f"http://{host}:{port}"), "", ""
        if len(parts) == 4:
            host, port, username, password = parts
            endpoint = validate_proxy(f"http://{host}:{port}")
            if not username or not password or any(ord(c) < 33 or ord(c) > 126 for c in username + password):
                raise ProxyError("Tên đăng nhập hoặc mật khẩu proxy không hợp lệ.")
            return endpoint, username, password
        raise ProxyError("Nhập proxy dạng IP:port:user:pass, IP:port hoặc http://host:port / socks5://host:port.")

    try:
        parsed = urlsplit(text)
        port = parsed.port
    except ValueError:
        raise ProxyError("Địa chỉ hoặc cổng proxy không hợp lệ.") from None

    if parsed.username is not None or parsed.password is not None:
        if parsed.scheme != "http":
            raise ProxyError("Proxy có tên đăng nhập / mật khẩu cần dùng giao thức HTTP (http://...).")
        if not parsed.hostname or not port:
            raise ProxyError("Thiếu địa chỉ máy chủ hoặc cổng proxy.")
        username = unquote(parsed.username or "")
        password = unquote(parsed.password or "")
        if not username or not password:
            raise ProxyError("Thiếu tên đăng nhập hoặc mật khẩu proxy.")
        host_fmt = f"[{parsed.hostname}]" if ":" in parsed.hostname else parsed.hostname
        endpoint = validate_proxy(f"http://{host_fmt}:{port}")
        return endpoint, username, password

    return validate_proxy(text), "", ""


def mask_user(username: str) -> str:
    if not username:
        return ""
    if len(username) <= 2:
        return username[0] + "•••"
    return username[:2] + "•" * max(3, min(8, len(username) - 2))


def format_proxy_label(endpoint: str, username: str = "") -> str:
    if not endpoint:
        return "Trực tiếp (Không dùng Proxy)"
    if username:
        return f"{endpoint} ({mask_user(username)})"
    return endpoint


def check_proxy(
    endpoint: str,
    username: str = "",
    password: str = "",
    url: str = DEFAULT_CHECK_URL,
    timeout: int = CHECK_TIMEOUT,
) -> dict:
    """Kiểm tra nhanh kết nối HTTPS qua HTTP proxy. Trả {'ok': bool|None, 'ms': int|None, 'status': int|None, 'error': str}."""
    if not endpoint:
        return {"ok": None, "ms": None, "status": None, "error": "Chưa gắn proxy."}
    parsed = urlsplit(endpoint)
    if parsed.scheme != "http":
        return {
            "ok": None,
            "ms": None,
            "status": None,
            "error": f"Proxy {parsed.scheme.upper()} sẽ được kiểm tra khi mở Chrome (test nhanh chỉ hỗ trợ HTTP).",
        }
    auth = f"{quote(username, safe='')}:{quote(password, safe='')}@" if username else ""
    host_fmt = f"[{parsed.hostname}]" if parsed.hostname and ":" in parsed.hostname else (parsed.hostname or "")
    proxy_url = f"http://{auth}{host_fmt}:{parsed.port}"
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({"https": proxy_url, "http": proxy_url}),
        urllib.request.HTTPSHandler(context=_ssl_context()),
    )
    started = time.monotonic()
    try:
        req = urllib.request.Request(url, method="GET", headers={"User-Agent": "HanaFlow-Proxy-Check"})
        with opener.open(req, timeout=timeout) as resp:
            status = resp.status
        return {
            "ok": 200 <= status < 400,
            "ms": round((time.monotonic() - started) * 1000),
            "status": status,
            "error": "",
        }
    except urllib.error.HTTPError as err:
        msg = "Proxy sai tên đăng nhập / mật khẩu (407)." if err.code == 407 else f"Proxy trả mã HTTP {err.code}."
        return {"ok": False, "ms": None, "status": err.code, "error": msg}
    except (urllib.error.URLError, OSError, ValueError) as err:
        reason = str(getattr(err, "reason", err))
        if password:
            reason = reason.replace(password, "•••")
        if username:
            reason = reason.replace(username, mask_user(username))
        return {"ok": False, "ms": None, "status": None, "error": ("Không kết nối được proxy: " + reason)[:200]}


class ProxyBridge:
    """Cầu nối proxy cục bộ 127.0.0.1:<port> tự thêm Proxy-Authorization: Basic cho Chrome của 1 tài khoản Muse."""

    def __init__(self, endpoint: str, username: str, password: str):
        parsed = urlsplit(endpoint)
        if parsed.scheme != "http" or not parsed.hostname or not parsed.port:
            raise ProxyError("Proxy có mật khẩu cần dùng giao thức HTTP (http://host:port).")
        self.endpoint = (parsed.hostname, parsed.port)
        self.authorization = base64.b64encode(f"{username}:{password}".encode("utf-8")).decode("ascii")
        bridge = self

        class Handler(socketserver.BaseRequestHandler):
            def handle(self):
                upstream = None
                try:
                    self.request.settimeout(20)
                    initial = b""
                    while b"\r\n\r\n" not in initial and len(initial) < 65536:
                        chunk = self.request.recv(4096)
                        if not chunk:
                            return
                        initial += chunk
                    if b"\r\n\r\n" not in initial:
                        return
                    header, rest = initial.split(b"\r\n\r\n", 1)
                    lines = header.split(b"\r\n")
                    if len(lines[0].split(b" ")) != 3:
                        return
                    lines = [
                        line
                        for index, line in enumerate(lines)
                        if index == 0 or not line.lower().startswith((b"proxy-authorization:", b"proxy-connection:"))
                    ]
                    lines.append(b"Proxy-Authorization: Basic " + bridge.authorization.encode("ascii"))
                    lines.append(b"Proxy-Connection: keep-alive" if lines[0].startswith(b"CONNECT ") else b"Proxy-Connection: close")
                    upstream = socket.create_connection(bridge.endpoint, timeout=20)
                    upstream.sendall(b"\r\n".join(lines) + b"\r\n\r\n" + rest)
                    self.request.settimeout(None)
                    upstream.settimeout(None)
                    while True:
                        readable, _, _ = select.select([self.request, upstream], [], [], 120)
                        if not readable:
                            return
                        for source in readable:
                            data = source.recv(65536)
                            if not data:
                                return
                            (upstream if source is self.request else self.request).sendall(data)
                except (OSError, ValueError):
                    return
                finally:
                    if upstream:
                        try:
                            upstream.close()
                        except OSError:
                            pass

        class Server(socketserver.ThreadingTCPServer):
            daemon_threads = True
            allow_reuse_address = False

        self.server = Server(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True, name="muse-proxy-bridge")
        self.thread.start()
        self.chrome_url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def close(self):
        try:
            self.server.shutdown()
            self.server.server_close()
            self.thread.join(timeout=5)
        except Exception:
            pass
