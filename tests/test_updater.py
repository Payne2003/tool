"""Unit tests cho core/updater.py (tự cập nhật từ GitHub Releases)."""
import hashlib
import io
import tempfile
import unittest
from pathlib import Path

from core.updater import Updater, newer, parse_version


class _FakeResp(io.BytesIO):
    def __init__(self, body: bytes, url: str = "", status: int = 200):
        super().__init__(body)
        self._url = url
        self.status = status
        self.headers = {"Content-Length": str(len(body))}

    def geturl(self):
        return self._url

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class UpdaterTests(unittest.TestCase):
    def test_version_compare(self):
        self.assertEqual(parse_version("v1.0.5"), (1, 0, 5))
        self.assertTrue(newer("1.0.2", "1.0.1"))
        self.assertTrue(newer("v1.1.0", "1.0.9"))
        self.assertFalse(newer("1.0.0", "1.0.0"))
        self.assertFalse(newer("0.9.9", "1.0.0"))

    def test_check_download_verify_and_launch(self):
        payload = b"MZ-fake-hanaflow-installer-binary"
        sha = hashlib.sha256(payload).hexdigest()
        launched = []
        exited = []

        def fake_open(url, timeout=20, headers=None):
            if url.endswith("/releases/latest"):
                return _FakeResp(b"", url="https://github.com/Payne2003/tool/releases/tag/v9.9.9")
            if url.endswith(".sha256"):
                return _FakeResp(f"{sha}  HanaFlow-Setup-9.9.9.exe".encode("ascii"))
            if url.endswith(".exe"):
                return _FakeResp(payload)
            raise OSError("unexpected url: " + url)

        with tempfile.TemporaryDirectory() as tmp:
            upd = Updater(
                data=Path(tmp),
                repo="Payne2003/tool",
                opener=fake_open,
                launcher=launched.append,
                exit_app=lambda: exited.append(True),
                sleep=lambda _s: None,
                supported=True,
            )
            st = upd.check()
            self.assertTrue(st["available"])
            self.assertEqual(st["latest"], "9.9.9")

            upd._install_worker()
            self.assertEqual(len(launched), 1)
            self.assertTrue(Path(launched[0]).is_file())
            self.assertEqual(exited, [True])

    def test_sha256_mismatch_rejected(self):
        def fake_open(url, timeout=20, headers=None):
            if url.endswith("/releases/latest"):
                return _FakeResp(b"", url="https://github.com/Payne2003/tool/releases/tag/v9.9.9")
            if url.endswith(".sha256"):
                return _FakeResp(("0" * 64 + "  HanaFlow-Setup-9.9.9.exe").encode("ascii"))
            if url.endswith(".exe"):
                return _FakeResp(b"tampered-binary")
            raise OSError("unexpected url")

        with tempfile.TemporaryDirectory() as tmp:
            upd = Updater(data=Path(tmp), opener=fake_open, sleep=lambda _s: None, supported=True)
            upd.check()
            with self.assertRaises(ValueError):
                upd.download()


if __name__ == "__main__":
    unittest.main()
