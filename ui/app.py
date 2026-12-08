"""Cửa sổ chính HanaFlow Studio: Quảng bá, Xưởng Phim AI (3 cột Storyboard), Tạo Video, Auto Edit, Chạy CLI, Workflow & Cài đặt."""
import os
import sys
import webbrowser
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from core.film_studio import FilmStudioStore
from core.muse_accounts import MuseAccountStore
from core.paths import resource_root
from core.settings import SettingsStore
from core.showcase import ShowcaseStore
from core.updater import Updater
from core.version import APP_VERSION
from core.video_batch import BatchVideoManager
from core.workflows import WorkflowManager
from . import icons, theme
from .pages.auto_edit import AutoEditPage
from .pages.batch_video import BatchVideoPage
from .pages.film_studio import FilmStudioPage
from .pages.muse_accounts import MuseAccountsPage
from .pages.runner import RunnerPage
from .pages.settings import SettingsPage
from .pages.showcase import ShowcasePage
from .pages.workflows import WorkflowsPage
from .widgets import Pill, Toast, make_button, run_async, wait_all_tasks

NAV_ITEMS = [
    ("showcase", "Quảng bá", "sparkles"),
    ("film_studio", "Xưởng Phim", "film"),
    ("batch", "Tạo Video", "play"),
    ("muse", "Muse Proxy", "users"),
    ("auto_edit", "Auto Edit", "scissors"),
    ("runner", "Chạy CLI", "terminal"),
    ("workflows", "Workflow", "layers"),
    ("settings", "Cài đặt", "settings"),
]


class MainWindow(QMainWindow):
    def __init__(self, settings: SettingsStore, showcase: ShowcaseStore, workflows: WorkflowManager):
        super().__init__()
        self.settings = settings
        self.showcase = showcase
        self.workflows = workflows
        self.workflows.ensure_defaults()

        self.muse_accounts = MuseAccountStore(data=self.settings.root)

        self.batch_video = BatchVideoManager(
            data=self.settings.root,
            output_dir_getter=self.video_output_dir,
            api_key_getter=lambda: self.settings.get("gemini_api_key", ""),
            muse_store=self.muse_accounts,
        )
        self.film_studio = FilmStudioStore(
            data=self.settings.root,
            output_dir_getter=lambda: self.workflows.home / "output" / "films",
            api_key_getter=lambda: self.settings.get("gemini_api_key", ""),
            muse_store=self.muse_accounts,
        )

        self.updater = Updater(
            data=self.settings.root,
            busy=lambda: bool(self.workflows.any_running() or self.batch_video.running or self.film_studio.rendering),
            exit_app=self._exit_for_update,
        )

        self.theme_name = self.settings.get("theme", "light") or "light"
        self.presentation_mode = bool(self.settings.get("presentation_mode", False))

        logo_file = resource_root() / "ui" / "assets" / "logo.png"
        if logo_file.is_file():
            self.setWindowIcon(QIcon(str(logo_file)))

        self.resize(1400, 890)
        self.setMinimumSize(1080, 650)

        root = QWidget()
        lay = QVBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.setCentralWidget(root)

        # Thanh điều hướng ngang sạch đẹp, không khung hộp lồng ghép
        lay.addWidget(self._build_topbar())

        # Banner tự cập nhật
        lay.addWidget(self._build_update_banner())

        # Nội dung chính
        self.stack = QStackedWidget()
        lay.addWidget(self.stack, 1)

        # Thanh trạng thái dưới cùng (hiển thị hoạt động Xưởng Phim / Video / Muse / CLI trực tiếp)
        lay.addWidget(self._build_statusbar())

        self.pages = {
            "showcase": ShowcasePage(self),
            "film_studio": FilmStudioPage(self),
            "batch": BatchVideoPage(self),
            "muse": MuseAccountsPage(self),
            "auto_edit": AutoEditPage(self),
            "runner": RunnerPage(self),
            "workflows": WorkflowsPage(self),
            "settings": SettingsPage(self),
        }
        for page in self.pages.values():
            self.stack.addWidget(page)

        self._toast = Toast(root)

        self._update_poll = QTimer(self, interval=900, timeout=self._tick_status)
        self._update_poll.start()

        self.refresh_brand()
        self.apply_theme(self.theme_name, save=False)
        self.show_page("showcase")

        if os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            QTimer.singleShot(1800, lambda: self.check_updates(silent=True))

    def video_output_dir(self) -> Path:
        saved = str(self.settings.get("video_output_dir", "") or "").strip()
        return Path(saved).expanduser().resolve() if saved else (self.workflows.home / "output" / "videos")

    def _build_topbar(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("topbar")
        bar.setFixedHeight(56)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(16, 0, 14, 0)
        lay.setSpacing(2)

        # Thương hiệu bên trái
        brand_wrap = QWidget()
        brand_wrap.setObjectName("transparentBox")
        bl = QHBoxLayout(brand_wrap)
        bl.setContentsMargins(0, 0, 8, 0)
        bl.setSpacing(8)
        self.brand_logo = QLabel()
        self.brand_logo.setFixedSize(28, 28)
        bl.addWidget(self.brand_logo)

        btext = QVBoxLayout()
        btext.setSpacing(0)
        self.brand_title = QLabel("HanaFlow")
        self.brand_title.setObjectName("brandTitle")
        self.brand_sub = QLabel("AI FILM & CLI")
        self.brand_sub.setObjectName("brandSub")
        btext.addWidget(self.brand_title)
        btext.addWidget(self.brand_sub)
        bl.addLayout(btext)
        brand_wrap.setMinimumWidth(148)
        lay.addWidget(brand_wrap)

        # Dải tab ngang phẳng tinh gọn (underline active indicator)
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_buttons: dict[str, QPushButton] = {}
        for key, title, _icon_name in NAV_ITEMS:
            btn = QPushButton(title.replace("&", "&&"))
            btn.setObjectName("topNav")
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, k=key: self.show_page(k))
            self.nav_group.addButton(btn)
            self.nav_buttons[key] = btn
            lay.addWidget(btn)

        lay.addStretch(1)

        # Phiên bản + Trạng thái CLI + Trình chiếu + Đổi Sáng/Tối
        self.engine_pill = Pill("● CLI sẵn sàng", "muted")
        self.engine_pill.setCursor(Qt.PointingHandCursor)
        self.engine_pill.mousePressEvent = lambda _e: self.show_page("settings")
        lay.addWidget(self.engine_pill)

        lay.addSpacing(4)
        self.present_btn = QToolButton()
        self.present_btn.setObjectName("topIconBtn")
        self.present_btn.setText("Trình chiếu")
        self.present_btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.present_btn.setCheckable(True)
        self.present_btn.setChecked(self.presentation_mode)
        self.present_btn.setCursor(Qt.PointingHandCursor)
        self.present_btn.setToolTip("Ẩn các nút chỉnh sửa để quay video / trình chiếu quảng bá đẹp nhất")
        self.present_btn.toggled.connect(self.toggle_presentation)
        lay.addWidget(self.present_btn)

        lay.addSpacing(4)
        self.theme_btn = QToolButton()
        self.theme_btn.setObjectName("topIconBtn")
        self.theme_btn.setCursor(Qt.PointingHandCursor)
        self.theme_btn.setToolTip("Đổi giao diện Sáng / Tối")
        self.theme_btn.clicked.connect(self.toggle_theme)
        lay.addWidget(self.theme_btn)

        return bar

    def _build_statusbar(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("statusBar")
        bar.setFixedHeight(32)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(20, 0, 18, 0)
        lay.setSpacing(12)
        self.status_left = QLabel("Xưởng Làm Phim AI & CLI sẵn sàng.")
        self.status_left.setObjectName("small")
        self.status_right = QLabel(f"v{APP_VERSION} · Muse 0/0 · 0 luồng")
        self.status_right.setObjectName("small")
        log_btn = make_button("Nhật ký CLI", lambda: self.show_page("runner"), "ghost")
        log_btn.setFixedHeight(24)
        lay.addWidget(self.status_left, 1)
        lay.addWidget(self.status_right)
        lay.addWidget(log_btn)
        return bar

    def _build_update_banner(self) -> QWidget:
        wrap = QWidget()
        wrap.setObjectName("transparentBox")
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(24, 10, 24, 0)
        wl.setSpacing(0)

        bar = QFrame()
        bar.setObjectName("announceBar")
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(14, 8, 14, 8)
        bl.setSpacing(10)
        self.update_pill = Pill("CẬP NHẬT", "accent")
        self.update_label = QLabel("")
        self.update_label.setWordWrap(True)
        self.update_btn = make_button("⟳ Cập nhật ngay", self.install_update, "primary")
        self.update_release_btn = make_button("Xem Releases", lambda: webbrowser.open(self.updater.release_page()), "ghost")
        bl.addWidget(self.update_pill)
        bl.addWidget(self.update_label, 1)
        bl.addWidget(self.update_release_btn)
        bl.addWidget(self.update_btn)
        wl.addWidget(bar)
        wrap.hide()
        self.update_wrap = wrap
        return wrap

    def _tick_status(self):
        self._sync_update_ui()
        active_threads = int(bool(self.workflows.any_running())) + int(self.batch_video.running) + int(self.film_studio.rendering)
        ms = self.muse_accounts.summary()
        self.status_left.setText(self.film_studio.last_message)
        self.status_right.setText(f"v{APP_VERSION} · Muse {ms['ready']}/{ms['total']} ({ms['with_proxy']} proxy) · {active_threads} luồng")
        self.status_right.adjustSize()

    def check_updates(self, silent: bool = False):
        def _done(st: dict):
            self._sync_update_ui(st)
            if not silent:
                if st.get("available"):
                    self.toast(f"Có bản mới HanaFlow v{st.get('latest')}!")
                elif st.get("error"):
                    self.toast(st["error"], error=True)
                else:
                    self.toast(f"Bạn đang dùng phiên bản mới nhất (v{APP_VERSION}).")

        run_async(self.updater.check, _done, lambda err: None if silent else self.toast(err, error=True))

    def install_update(self):
        try:
            self.updater.start_install()
            self._sync_update_ui()
            if self.updater.status().get("supported"):
                self.toast("Đang tải bộ cài cập nhật từ GitHub…")
            else:
                self.toast("Đã mở trang GitHub Releases để tải bản .exe mới nhất.")
        except ValueError as err:
            self.toast(str(err), error=True)

    def _sync_update_ui(self, st: dict | None = None):
        st = st or self.updater.status()
        phase = st.get("phase")
        avail = bool(st.get("available"))
        show = avail or phase in ("downloading", "installing") or (phase == "error" and bool(st.get("error")))
        self.update_wrap.setVisible(show)
        if phase == "downloading":
            pct = int(st.get("progress") or 0)
            self.update_label.setText(f"Đang tải bản cập nhật v{st.get('latest')} ({pct}%)…")
            self.update_btn.setEnabled(False)
        elif phase == "installing":
            self.update_label.setText(f"Đang cài đặt v{st.get('latest')} — ứng dụng sẽ tự khởi động lại…")
            self.update_btn.setEnabled(False)
        elif phase == "error" and st.get("error"):
            self.update_label.setText(st["error"])
            self.update_btn.setEnabled(True)
            self.update_btn.setText("Thử lại")
        elif avail:
            self.update_label.setText(
                f"Có bản phát hành mới HanaFlow v{st.get('latest')} (đang dùng v{st.get('current')})."
            )
            self.update_btn.setEnabled(True)
            self.update_btn.setText("⟳ Cập nhật ngay" if st.get("supported") else "Tải bộ cài .exe")

        if "settings" in self.pages:
            self.pages["settings"].render_update_status(st)

    def _exit_for_update(self):
        QTimer.singleShot(0, self.close)

    def refresh_brand(self):
        brand = self.showcase.brand()
        name = brand.get("name") or "HanaFlow"
        self.brand_title.setText(name)
        self.brand_sub.setText((brand.get("subtitle") or "AI FILM & CLI STUDIO").upper())
        self.setWindowTitle(f"{name} {APP_VERSION} — Xưởng Làm Phim AI, Quảng bá & CLI Studio")

    def apply_theme(self, name: str, save: bool = True):
        self.theme_name = "dark" if name == "dark" else "light"
        c = theme.palette(self.theme_name)
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(theme.stylesheet(self.theme_name))
        self.brand_logo.setPixmap(icons.brand_pixmap(c["accent"], 30))

        for key, _title, icon_name in NAV_ITEMS:
            btn = self.nav_buttons[key]
            btn.setIcon(icons.icon(icon_name, c["muted"], c["accent_fg"], 15))
            btn.setIconSize(icons.qsize(15))

        present_fg = c["accent_text"] if self.presentation_mode else c["muted"]
        self.present_btn.setIcon(icons.icon("monitor", present_fg, size=14))
        self.theme_btn.setIcon(icons.icon("moon" if self.theme_name == "light" else "sun", c["muted"], size=15))

        if save:
            self.settings.save({"theme": self.theme_name})
        self.pages["showcase"].reload()
        self.pages["film_studio"].reload()

    def toggle_theme(self):
        target = "dark" if self.theme_name == "light" else "light"
        self.apply_theme(target, save=True)
        self.pages["settings"].reload()

    def toggle_presentation(self, enabled: bool):
        self.presentation_mode = bool(enabled)
        self.present_btn.blockSignals(True)
        self.present_btn.setChecked(self.presentation_mode)
        self.present_btn.blockSignals(False)
        self.settings.save({"presentation_mode": self.presentation_mode})
        c = theme.palette(self.theme_name)
        self.present_btn.setIcon(icons.icon("monitor", c["accent_text"] if enabled else c["muted"], size=14))
        self.pages["showcase"].reload()
        self.toast("Đã bật chế độ Trình chiếu quảng bá." if enabled else "Đã tắt chế độ Trình chiếu.")

    def show_page(self, key: str):
        if key not in self.pages:
            return
        self.stack.setCurrentWidget(self.pages[key])
        if key in self.nav_buttons:
            self.nav_buttons[key].setChecked(True)
        if key == "runner":
            self.pages["runner"].refresh_outputs()
        elif key == "batch":
            self.pages["batch"].refresh_queue()
        elif key == "muse":
            self.pages["muse"].refresh(force=True)
        elif key == "film_studio":
            self.pages["film_studio"].reload()

    def launch_niche_in_runner(self, niche: dict):
        self.pages["runner"].load_niche(niche)
        self.show_page("runner")

    def on_showcase_changed(self):
        self.pages["runner"].reload()

    def on_workflows_changed(self):
        self.pages["runner"].reload()
        self.pages["showcase"].reload()

    def update_engine_status(self, env: dict):
        eng = env.get("engines") or {}
        ready = []
        if (eng.get("claude") or {}).get("found"):
            ready.append("Claude")
        if (eng.get("codex") or {}).get("found"):
            ready.append("Codex")
        if ready:
            self.engine_pill.set("● CLI: " + " + ".join(ready), "ok")
        else:
            self.engine_pill.set("○ Chưa cài CLI", "warn")

    def toast(self, message: str, error: bool = False):
        self._toast.show_message(message, error=error)

    def closeEvent(self, event):
        running = self.workflows.any_running()
        if running:
            self.workflows.stop(running)
        if self.batch_video.running:
            self.batch_video.stop()
        if self.film_studio.rendering:
            self.film_studio.stop_render()
        wait_all_tasks(3000)
        super().closeEvent(event)


def launch_gui(
    settings: SettingsStore | None = None,
    showcase: ShowcaseStore | None = None,
    workflows: WorkflowManager | None = None,
) -> int:
    settings = settings or SettingsStore()
    showcase = showcase or ShowcaseStore()
    workflows = workflows or WorkflowManager(settings.workspace)

    app = QApplication.instance() or QApplication(sys.argv)
    win = MainWindow(settings, showcase, workflows)
    win.show()
    return app.exec()
