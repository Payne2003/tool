"""Trang Cài đặt: kiểm tra Claude Code / Codex CLI, cài đặt, đăng nhập, chọn model, thư mục làm việc & giao diện."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from core import agent_cli
from ..widgets import Pill, make_button, run_async
from .runner import open_folder_os


class SettingsPage(QWidget):
    key = "settings"
    title = "Cài đặt"

    def __init__(self, main_window):
        super().__init__()
        self.win = main_window
        self.setObjectName("pageRoot")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        outer.addWidget(scroll)

        wrap = QWidget()
        wrap.setObjectName("scrollContent")
        scroll.setWidget(wrap)

        lay = QVBoxLayout(wrap)
        lay.setContentsMargins(32, 22, 32, 32)
        lay.setSpacing(18)
        lay.setAlignment(Qt.AlignTop)

        t = QLabel("Cài đặt CLI & Giao diện")
        t.setObjectName("pageTitle")
        sub = QLabel("Cấu hình Claude Code, Codex CLI, thư mục làm việc và phong cách hiển thị.")
        sub.setObjectName("muted")
        lay.addWidget(t)
        lay.addWidget(sub)

        # ---- Card 1: Môi trường CLI ----
        cli_card = QFrame()
        cli_card.setObjectName("card")
        cl = QVBoxLayout(cli_card)
        cl.setContentsMargins(20, 18, 20, 18)
        cl.setSpacing(12)

        chead = QHBoxLayout()
        ct = QLabel("Trạng thái Claude Code & Codex CLI")
        ct.setObjectName("sectionTitle")
        chead.addWidget(ct)
        chead.addStretch(1)
        self.check_btn = make_button("Kiểm tra lại", self.refresh_env)
        chead.addWidget(self.check_btn)
        cl.addLayout(chead)

        self.env_box = QVBoxLayout()
        self.env_box.setSpacing(8)
        cl.addLayout(self.env_box)

        # Cấu hình Model
        msep = QLabel("Chọn Model mặc định cho CLI (để trống = dùng mặc định của CLI)")
        msep.setObjectName("fieldLabel")
        cl.addWidget(msep)
        mrow = QHBoxLayout()
        mrow.setSpacing(10)
        self.claude_model = QLineEdit()
        self.claude_model.setPlaceholderText("Claude model (vd: sonnet, opus, haiku)")
        self.codex_model = QLineEdit()
        self.codex_model.setPlaceholderText("Codex model (vd: o3, gpt-5)")
        mrow.addWidget(QLabel("Claude:"))
        mrow.addWidget(self.claude_model, 1)
        mrow.addWidget(QLabel("Codex:"))
        mrow.addWidget(self.codex_model, 1)
        mrow.addWidget(make_button("Lưu Model", self._save_models, "primary"))
        cl.addLayout(mrow)

        lay.addWidget(cli_card)

        # ---- Card 2: Thư mục Workspace ----
        ws_card = QFrame()
        ws_card.setObjectName("card")
        wl = QVBoxLayout(ws_card)
        wl.setContentsMargins(20, 18, 20, 18)
        wl.setSpacing(10)
        wt = QLabel("Thư mục làm việc (Workspace)")
        wt.setObjectName("sectionTitle")
        wl.addWidget(wt)
        wdesc = QLabel("Chứa input/, output/, workflows/ và kỹ năng đồng bộ (.claude/skills, .agents/skills).")
        wdesc.setObjectName("muted")
        wl.addWidget(wdesc)

        wrow = QHBoxLayout()
        self.ws_label = QLabel(str(self.win.workflows.home))
        self.ws_label.setObjectName("mono")
        wrow.addWidget(self.ws_label, 1)
        wrow.addWidget(make_button("Mở thư mục", lambda: open_folder_os(self.win.workflows.home)))
        wrow.addWidget(make_button("Đổi thư mục", self._pick_workspace))
        wl.addLayout(wrow)

        ksep = QLabel("Google Gemini API Key (tùy chọn — dùng cho chế độ Tạo Video hàng loạt bằng Google Veo 3 API)")
        ksep.setObjectName("fieldLabel")
        wl.addWidget(ksep)
        krow = QHBoxLayout()
        krow.setSpacing(8)
        self.veo_key_in = QLineEdit()
        self.veo_key_in.setEchoMode(QLineEdit.Password)
        self.veo_key_in.setPlaceholderText("Dán khóa API từ aistudio.google.com/apikey (để trống nếu chỉ dùng FFmpeg Promo)...")
        krow.addWidget(self.veo_key_in, 1)
        krow.addWidget(make_button("Lưu API Key", self._save_veo_key, "primary"))
        wl.addLayout(krow)
        lay.addWidget(ws_card)

        # ---- Card 3: Giao diện & Quảng bá ----
        ui_card = QFrame()
        ui_card.setObjectName("card")
        ul = QVBoxLayout(ui_card)
        ul.setContentsMargins(20, 18, 20, 18)
        ul.setSpacing(12)
        ut = QLabel("Giao diện & Nội dung quảng bá")
        ut.setObjectName("sectionTitle")
        ul.addWidget(ut)

        trow = QHBoxLayout()
        trow.addWidget(QLabel("Chủ đề màu sắc:"))
        self.theme_box = QComboBox()
        self.theme_box.addItem("Sáng tối giản (Light Minimalist)", "light")
        self.theme_box.addItem("Tối sang trọng (Dark Studio)", "dark")
        self.theme_box.currentIndexChanged.connect(self._on_theme_picked)
        trow.addWidget(self.theme_box)
        trow.addStretch(1)
        trow.addWidget(make_button("Sửa Thương hiệu", lambda: self.win.pages["showcase"].edit_brand()))
        trow.addWidget(make_button("Khôi phục ngách mẫu", self._reset_showcase, "danger"))
        ul.addLayout(trow)
        lay.addWidget(ui_card)

        # ---- Card 4: Cập nhật ứng dụng (GitHub Releases) ----
        upd_card = QFrame()
        upd_card.setObjectName("card")
        up_lay = QVBoxLayout(upd_card)
        up_lay.setContentsMargins(20, 18, 20, 18)
        up_lay.setSpacing(10)

        uhead = QHBoxLayout()
        utitle = QLabel("Cập nhật ứng dụng & Bộ cài Windows (.exe)")
        utitle.setObjectName("sectionTitle")
        self.ver_pill = Pill("", "accent")
        uhead.addWidget(utitle)
        uhead.addWidget(self.ver_pill)
        uhead.addStretch(1)
        self.upd_check_btn = make_button("Kiểm tra cập nhật", lambda: self.win.check_updates(silent=False))
        self.upd_install_btn = make_button("⟳ Cập nhật ngay", self.win.install_update, "primary")
        self.upd_install_btn.hide()
        self.upd_page_btn = make_button("Trang Releases", self._open_releases, "ghost")
        uhead.addWidget(self.upd_page_btn)
        uhead.addWidget(self.upd_check_btn)
        uhead.addWidget(self.upd_install_btn)
        up_lay.addLayout(uhead)

        self.upd_info = QLabel("Kiểm tra bản phát hành .exe mới nhất từ GitHub Releases (dữ liệu và ngách quảng bá luôn được giữ nguyên).")
        self.upd_info.setObjectName("muted")
        self.upd_info.setWordWrap(True)
        up_lay.addWidget(self.upd_info)
        lay.addWidget(upd_card)

        lay.addStretch(1)
        self.reload()

    def _open_releases(self):
        import webbrowser
        webbrowser.open(self.win.updater.release_page())

    def render_update_status(self, st: dict):
        self.ver_pill.set(f"v{st.get('current', '1.0.0')}", "accent")
        phase = st.get("phase")
        if phase == "downloading":
            self.upd_info.setText(f"Đang tải HanaFlow-Setup-{st.get('latest')}.exe ({st.get('progress', 0)}%)…")
            self.upd_install_btn.hide()
        elif phase == "installing":
            self.upd_info.setText(f"Đang chạy bộ cài v{st.get('latest')} và tự mở lại app…")
            self.upd_install_btn.hide()
        elif st.get("available"):
            self.upd_info.setText(f"Đã có bản mới v{st.get('latest')} trên GitHub ({st.get('repo')}).")
            self.upd_install_btn.setText("⟳ Cập nhật ngay" if st.get("supported") else "Tải bộ cài .exe")
            self.upd_install_btn.show()
        elif st.get("error"):
            self.upd_info.setText(st["error"])
            self.upd_install_btn.hide()
        elif st.get("latest"):
            self.upd_info.setText(f"Đang dùng bản mới nhất (v{st.get('current')} · GitHub: v{st.get('latest')}).")
            self.upd_install_btn.hide()

    def reload(self):
        self.ws_label.setText(str(self.win.workflows.home))
        self.veo_key_in.setText(str(self.win.settings.get("gemini_api_key", "") or ""))
        m = agent_cli.models(self.win.workflows.home)
        self.claude_model.setText(m.get("claude", ""))
        self.codex_model.setText(m.get("codex", ""))
        self.theme_box.blockSignals(True)
        idx = self.theme_box.findData(self.win.theme_name)
        if idx >= 0:
            self.theme_box.setCurrentIndex(idx)
        self.theme_box.blockSignals(False)
        self.render_update_status(self.win.updater.status())
        self.refresh_env(fast=True)

    def refresh_env(self, fast: bool = False):
        self.check_btn.setEnabled(False)
        self.check_btn.setText("Đang kiểm tra…")
        run_async(
            lambda: agent_cli.environment(check_login=not fast),
            self._render_env,
            lambda err: self._env_failed(err),
        )

    def _env_failed(self, err: str):
        self.check_btn.setEnabled(True)
        self.check_btn.setText("Kiểm tra lại")
        self.win.toast(err, error=True)

    def _render_env(self, env: dict):
        self.check_btn.setEnabled(True)
        self.check_btn.setText("Kiểm tra lại")
        self.win.update_engine_status(env)

        while self.env_box.count():
            item = self.env_box.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

        for c in env.get("checks") or []:
            row_frame = QFrame()
            row_frame.setObjectName("subCard")
            rl = QHBoxLayout(row_frame)
            rl.setContentsMargins(14, 10, 14, 10)
            rl.setSpacing(10)

            name = QLabel(c["name"])
            name.setObjectName("cardTitle")
            name.setFixedWidth(150)
            pill = Pill("✓ Sẵn sàng" if c["ok"] else "Chưa cài", "ok" if c["ok"] else "warn")
            note = QLabel((c["version"] + " · " if c["version"] else "") + c["note"])
            note.setObjectName("small")
            note.setWordWrap(True)

            rl.addWidget(name)
            rl.addWidget(pill)
            rl.addWidget(note, 1)

            if c["key"] in ("claude", "codex"):
                if not c["ok"]:
                    rl.addWidget(make_button("Cài đặt", lambda _=False, k=c["key"]: self._install(k), "primary"))
                else:
                    rl.addWidget(make_button("Đăng nhập", lambda _=False, k=c["key"]: self._login(k)))
            elif not c["ok"] and c.get("install"):
                rl.addWidget(make_button("Hướng dẫn cài", lambda _=False, k=c["install"]: self._install(k)))

            self.env_box.addWidget(row_frame)

    def _install(self, key: str):
        try:
            agent_cli.install(key)
            self.win.toast(f"Đã mở cửa sổ cài đặt {key}.")
        except (ValueError, OSError) as err:
            self.win.toast(str(err), error=True)

    def _login(self, key: str):
        try:
            agent_cli.login(key)
            self.win.toast(f"Đã mở cửa sổ đăng nhập {key}.")
        except (ValueError, OSError) as err:
            self.win.toast(str(err), error=True)

    def _save_models(self):
        try:
            agent_cli.save_models(
                self.win.workflows.home,
                {"claude": self.claude_model.text().strip(), "codex": self.codex_model.text().strip()},
            )
            self.win.toast("Đã lưu cấu hình model CLI.")
        except ValueError as err:
            self.win.toast(str(err), error=True)

    def _save_veo_key(self):
        self.win.settings.save({"gemini_api_key": self.veo_key_in.text().strip()})
        self.win.toast("Đã lưu Google Gemini API Key cho Veo 3.")

    def _pick_workspace(self):
        folder = QFileDialog.getExistingDirectory(self, "Chọn thư mục làm việc", str(self.win.workflows.home))
        if not folder:
            return
        self.win.settings.save({"workspace": folder})
        self.win.workflows.ensure_defaults()
        self.ws_label.setText(str(Path(folder).resolve()))
        self.win.on_workflows_changed()
        self.win.toast("Đã đổi thư mục làm việc.")

    def _on_theme_picked(self):
        chosen = self.theme_box.currentData()
        if chosen:
            self.win.apply_theme(chosen, save=True)

    def _reset_showcase(self):
        reply = QMessageBox.question(
            self,
            "Khôi phục mẫu ngách quảng bá",
            "Đặt lại danh sách ngách quảng bá về 4 mẫu mặc định ban đầu?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            self.win.showcase.reset_defaults()
            self.win.pages["showcase"].reload()
            self.win.refresh_brand()
            self.win.on_showcase_changed()
            self.win.toast("Đã khôi phục bộ ngách quảng bá mẫu.")
