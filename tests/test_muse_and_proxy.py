"""Kiểm thử Tài khoản Muse, Proxy riêng cho từng nick, ProxyBridge, chạy tạo video hàng loạt song song và CLI `muse`."""
import base64
import io
import json
import socket
import socketserver
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import cli
from core import proxy_bridge, video_tools
from core.muse_accounts import MuseAccountStore
from core.muse_chrome import MuseFailure
from core.video_batch import BatchVideoManager


class _FakeMuseBrowser:
    """Giả lập MuseBrowser để test tách biệt hồ sơ Chrome + Proxy riêng cho từng tài khoản & tự chuyển nick khi hết hạn mức."""

    opened_configs: list[dict] = []
    quota_on_email: str = ""

    def __init__(self, profile, downloads, headless=False, phase=None,
                 proxy_endpoint="", proxy_username="", proxy_password="", side_chat=False):
        self.profile = Path(profile)
        self.downloads = Path(downloads)
        self.downloads.mkdir(parents=True, exist_ok=True)
        self.phase = phase or (lambda _m: None)
        self.proxy_endpoint = proxy_endpoint
        self.proxy_username = proxy_username
        self.proxy_password = proxy_password
        self.closed = False
        _FakeMuseBrowser.opened_configs.append(
            {
                "profile": str(self.profile),
                "proxy_endpoint": proxy_endpoint,
                "proxy_username": proxy_username,
                "proxy_password": proxy_password,
                "headless": headless,
            }
        )

    def set_download_directory(self, downloads):
        self.downloads = Path(downloads)
        self.downloads.mkdir(parents=True, exist_ok=True)

    def login(self, email, mailbox="", wait_seconds=30):
        self.phase(f"Đăng nhập giả lập cho {email}")

    def check_session(self):
        return "LIVE", "Phiên Muse giả lập OK"

    def generate(self, prompt, aspect="9:16", duration=5, images=None, timeout=60, stop_event=None):
        if _FakeMuseBrowser.quota_on_email and _FakeMuseBrowser.quota_on_email in str(self.proxy_username):
            raise MuseFailure("Hết hạn mức tuần này", state="limited", kind="quota")
        out = self.downloads / f"muse_out_{abs(hash(prompt)) % 100000}.mp4"
        video_tools.render_promo_clip(prompt=prompt, destination=out, aspect=aspect, duration=1.5, resolution="720p")
        return out

    def close(self):
        self.closed = True


class MuseAndProxyTests(unittest.TestCase):
    def test_parse_proxy_formats(self):
        ep, u, p = proxy_bridge.parse_proxy("103.22.11.5:8080:alice:secret99")
        self.assertEqual((ep, u, p), ("http://103.22.11.5:8080", "alice", "secret99"))

        ep, u, p = proxy_bridge.parse_proxy("http://bob:pw%21@10.0.0.2:3128")
        self.assertEqual((ep, u, p), ("http://10.0.0.2:3128", "bob", "pw!"))

        ep, u, p = proxy_bridge.parse_proxy("socks5://127.0.0.1:1080")
        self.assertEqual((ep, u, p), ("socks5://127.0.0.1:1080", "", ""))

        ep, u, p = proxy_bridge.parse_proxy("45.10.20.30:8888")
        self.assertEqual((ep, u, p), ("http://45.10.20.30:8888", "", ""))

        self.assertEqual(proxy_bridge.parse_proxy(""), ("", "", ""))

        with self.assertRaises(proxy_bridge.ProxyError):
            proxy_bridge.parse_proxy("ftp://1.2.3.4:21")

    def test_proxy_bridge_injects_basic_auth(self):
        captured: dict[str, bytes] = {}

        class DummyUpstream(socketserver.BaseRequestHandler):
            def handle(self):
                data = self.request.recv(4096)
                captured["req"] = data
                self.request.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nOK")

        server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), DummyUpstream)
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        port = server.server_address[1]
        bridge = proxy_bridge.ProxyBridge(f"http://127.0.0.1:{port}", "muse_user", "muse_pass")
        try:
            bport = int(bridge.chrome_url.rsplit(":", 1)[1])
            with socket.create_connection(("127.0.0.1", bport), timeout=5) as sock:
                sock.sendall(b"GET http://example.com/ HTTP/1.1\r\nHost: example.com\r\n\r\n")
                resp = sock.recv(4096)
            self.assertIn(b"200 OK", resp)
            expected_b64 = base64.b64encode(b"muse_user:muse_pass")
            self.assertIn(b"Proxy-Authorization: Basic " + expected_b64, captured.get("req", b""))
        finally:
            bridge.close()
            server.shutdown()
            server.server_close()

    def test_muse_account_store_per_account_proxy_and_secrets_isolation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            checked_calls = []

            def fake_checker(ep, u, p):
                checked_calls.append((ep, u, p))
                return {"ok": True, "ms": 88, "status": 204, "error": ""}

            store = MuseAccountStore(data=root, proxy_checker=fake_checker, browser_factory=_FakeMuseBrowser)
            a1 = store.add_account("nick1@example.com", proxy="10.0.0.1:8080:u1:supersecret1", label="US 01")
            self.assertEqual(a1["proxy_endpoint"], "http://10.0.0.1:8080")
            self.assertTrue(a1["proxy_has_auth"])
            self.assertNotIn("supersecret1", json.dumps(a1))

            # Mật khẩu không được lọt vào muse_accounts.json công khai
            raw_meta = (root / "muse_accounts.json").read_text(encoding="utf-8")
            self.assertNotIn("supersecret1", raw_meta)
            self.assertEqual(store.get_proxy_credentials(a1["id"]), ("http://10.0.0.1:8080", "u1", "supersecret1"))

            # Nhập hàng loạt + gán proxy 1-1
            res = store.add_bulk(
                "nick2@example.com|10.0.0.2:8080:u2:p2|https://box.local/2\n"
                "nick3@example.com\n"
            )
            self.assertEqual(len(res["added"]), 2)
            self.assertEqual(len(res["errors"]), 0)

            assigned = store.assign_proxies_bulk("socks5://10.0.0.3:1080", only_empty=True)
            self.assertEqual(assigned["assigned"], 1)
            a3 = store.get("nick3@example.com")
            self.assertEqual(a3["proxy_endpoint"], "socks5://10.0.0.3:1080")

            # Kiểm tra proxy của từng nick
            chk = store.check_account_proxy(a1["id"], wait=True)
            self.assertEqual(chk["state"], "ok")
            self.assertEqual(chk["ms"], 88)
            self.assertEqual(checked_calls[0], ("http://10.0.0.1:8080", "u1", "supersecret1"))

            # Đăng nhập và check session dùng đúng proxy riêng
            _FakeMuseBrowser.opened_configs.clear()
            store.login_account("nick1@example.com")
            self.assertEqual(store.get("nick1@example.com")["health"], "LIVE")
            self.assertEqual(_FakeMuseBrowser.opened_configs[-1]["proxy_endpoint"], "http://10.0.0.1:8080")
            self.assertEqual(_FakeMuseBrowser.opened_configs[-1]["proxy_username"], "u1")

    def test_batch_video_muse_multi_account_parallel_and_quota_failover(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _FakeMuseBrowser.opened_configs.clear()
            _FakeMuseBrowser.quota_on_email = "user_quota"

            store = MuseAccountStore(data=root, browser_factory=_FakeMuseBrowser)
            a1 = store.add_account("acc1@example.com", proxy="10.0.1.1:8080:user_quota:pw1")
            a2 = store.add_account("acc2@example.com", proxy="10.0.1.2:8080:user_ok:pw2")
            store.set_runtime_state(a1["id"], state="ready", health="LIVE")
            store.set_runtime_state(a2["id"], state="ready", health="LIVE")

            mgr = BatchVideoManager(
                data=root,
                output_dir_getter=lambda: root / "videos",
                muse_store=store,
            )
            mgr.enqueue("Cảnh 1 mèo máy\nCảnh 2 cà phê sáng", engine="muse", aspect="9:16", duration=3)
            mgr.start()
            mgr.wait(timeout=45)

            jobs = mgr.list_jobs()
            self.assertEqual(len(jobs), 2)
            # acc1 bị hết hạn mức → job tự chuyển sang acc2 hoàn thành toàn bộ!
            self.assertTrue(all(j["status"] == "done" for j in jobs), jobs)
            self.assertTrue(all(j["account_email"] == "acc2@example.com" for j in jobs))
            self.assertTrue(all(video_tools.valid_mp4(j["output_path"]) for j in jobs))
            self.assertEqual(store.get(a1["id"])["state"], "limited")
            self.assertEqual(store.get(a2["id"])["jobs_done"], 2)

            # Kiểm tra mỗi nick mở Chrome với Proxy & Profile riêng
            seen_proxies = {c["proxy_endpoint"] for c in _FakeMuseBrowser.opened_configs}
            self.assertIn("http://10.0.1.2:8080", seen_proxies)
            _FakeMuseBrowser.quota_on_email = ""

    def test_cli_muse_commands(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "data"
            ws = Path(tmp) / "ws"
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli.main([
                    "--data-dir", str(data), "--workspace", str(ws),
                    "muse", "add", "cli1@example.com",
                    "--proxy", "1.2.3.4:8080:ucli:pcli",
                    "--json",
                ])
            self.assertEqual(rc, 0)
            added = json.loads(buf.getvalue())
            self.assertEqual(added["proxy_endpoint"], "http://1.2.3.4:8080")
            self.assertNotIn("pcli", buf.getvalue())

            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc2 = cli.main(["--data-dir", str(data), "--workspace", str(ws), "muse", "list", "--json"])
            self.assertEqual(rc2, 0)
            listed = json.loads(buf2.getvalue())
            self.assertEqual(listed["summary"]["total"], 1)
            self.assertEqual(listed["summary"]["with_proxy"], 1)

            rc3 = cli.main([
                "--data-dir", str(data), "--workspace", str(ws),
                "video", "add", "Prompt test Muse", "--engine", "muse", "--account", "cli1@example.com",
            ])
            self.assertEqual(rc3, 0)


if __name__ == "__main__":
    unittest.main()
