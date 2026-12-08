"""Smoke tests cho giao diện PySide6 (chạy được ở chế độ QT_QPA_PLATFORM=offscreen)."""
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtWidgets import QApplication
    HAS_QT = True
except ImportError:
    HAS_QT = False


@unittest.skipUnless(HAS_QT, "PySide6 chưa được cài đặt")
class UiSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / "data"
        self.ws = Path(self.tmp.name) / "ws"

    def tearDown(self):
        self.tmp.cleanup()

    def test_main_window_pages_themes_and_presentation(self):
        from core.settings import SettingsStore
        from core.showcase import ShowcaseStore
        from core.workflows import WorkflowManager
        from ui.app import MainWindow
        from ui.dialogs import NicheEditorDialog

        settings = SettingsStore(self.data)
        showcase = ShowcaseStore(self.data)
        workflows = WorkflowManager(lambda: self.ws)

        win = MainWindow(settings, showcase, workflows)
        win.show()
        self.app.processEvents()

        # Kiểm tra chuyển đủ 8 tab điều hướng ngang
        for key in ("showcase", "film_studio", "batch", "muse", "auto_edit", "runner", "workflows", "settings"):
            win.show_page(key)
            self.app.processEvents()
            self.assertEqual(win.stack.currentWidget(), win.pages[key])

        # Thêm tài khoản Muse kèm Proxy riêng & kiểm tra bấm Đăng nhập Chrome + Check phiên + Tạo Video
        from ui.widgets import wait_all_tasks
        opened = []

        class _StubBrowser:
            def __init__(self, **kw):
                opened.append(kw)
            def login(self, email, mailbox="", wait_seconds=10):
                opened[-1]["logged_in"] = email
            def check_session(self):
                return "LIVE", "OK"
            def close(self):
                pass

        win.muse_accounts._browser_factory = _StubBrowser
        acc = win.muse_accounts.add_account("demo1@muse.local", proxy="10.1.2.3:8080:u1:p1", label="US-01")
        win.show_page("muse")
        self.app.processEvents()
        win.pages["muse"]._login(acc["id"])
        wait_all_tasks(5000)
        self.app.processEvents()
        self.assertEqual(len(opened), 1)
        self.assertEqual(opened[0]["logged_in"], "demo1@muse.local")
        self.assertEqual(opened[0]["proxy_endpoint"], "http://10.1.2.3:8080")
        self.assertFalse(opened[0]["headless"])

        win.pages["muse"]._check_session(acc["id"])
        wait_all_tasks(5000)
        self.app.processEvents()
        self.assertEqual(len(opened), 2)

        win.show_page("batch")
        win.pages["batch"].select_engine("muse")
        self.app.processEvents()
        self.assertTrue(win.pages["batch"].muse_row.isVisible())
        self.assertGreaterEqual(win.pages["batch"].muse_acc_box.count(), 2)

        # Kiểm tra chuyển Sáng / Tối
        win.apply_theme("dark", save=True)
        self.assertEqual(win.theme_name, "dark")
        win.apply_theme("light", save=True)
        self.assertEqual(win.theme_name, "light")

        # Kiểm tra Chế độ Trình chiếu quảng bá
        win.toggle_presentation(True)
        self.assertTrue(win.presentation_mode)
        self.assertFalse(win.pages["showcase"].add_niche_btn.isVisible())
        win.toggle_presentation(False)

        # Kiểm tra nạp ngách quảng bá sang trang Chạy CLI
        hero = showcase.featured_niche()
        win.launch_niche_in_runner(hero)
        self.assertEqual(win.stack.currentWidget(), win.pages["runner"])
        self.assertIn("Máy pha cà phê", win.pages["runner"].topic_in.toPlainText())

        # Kiểm tra hộp thoại chỉnh sửa ngách
        dlg = NicheEditorDialog(showcase, workflows.list(), hero, win)
        dlg.name_in.setText("Ngách Cập Nhật")
        dlg._submit()
        self.assertEqual(dlg.result_payload["name"], "Ngách Cập Nhật")

        win.close()
        self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
