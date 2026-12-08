"""Tests cho giao diện dòng lệnh cli.py."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import cli


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = str(Path(self.tmp.name) / "data")
        self.ws = str(Path(self.tmp.name) / "ws")

    def tearDown(self):
        self.tmp.cleanup()

    def _run_cli(self, *args) -> tuple[int, str]:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cli.main(["--data-dir", self.data, "--workspace", self.ws, *args])
        return code, buf.getvalue()

    def test_status_json(self):
        code, out = self._run_cli("status", "--fast", "--json")
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertIn("checks", data)
        self.assertEqual(data["workspace"], str(Path(self.ws).resolve()))

    def test_niches_lifecycle(self):
        code, out = self._run_cli("niches", "list", "--json")
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertGreaterEqual(len(payload["niches"]), 4)

        code, out = self._run_cli(
            "niches",
            "add",
            "--name",
            "Ngách Test CLI",
            "--headline",
            "Quảng bá siêu gọn",
            "--highlights",
            "Nhanh|Đẹp|Chạy CLI",
            "--featured",
            "--json",
        )
        self.assertEqual(code, 0)
        saved = json.loads(out)
        self.assertEqual(saved["id"], "ngach-test-cli")
        self.assertTrue(saved["featured"])

        code, _ = self._run_cli("niches", "delete", "ngach-test-cli")
        self.assertEqual(code, 0)

    def test_run_dry_run_from_niche_and_workflow(self):
        code, out = self._run_cli("run", "ugc-san-pham", "--dry-run", "--json")
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["niche"], "ugc-san-pham")
        self.assertEqual(data["workflow"], "product-promo")
        self.assertIn("Máy pha cà phê", data["prompt"])

        code, out = self._run_cli("run", "wildlife", "--engine", "codex", "--topic", "Hổ con vượt suối", "--dry-run", "--json")
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["engine"], "codex")
        self.assertIn("Hổ con vượt suối", data["prompt"])


if __name__ == "__main__":
    unittest.main()
