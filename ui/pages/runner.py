"""Trang Chạy CLI: nạp nhanh từ ngách quảng bá hoặc chọn workflow, chạy Claude Code / Codex trực tiếp & xem kết quả."""
import os
import shlex
import subprocess
import sys
import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QProgressBar,
    QVBoxLayout,
    QWidget,
)

from core import agent_cli
from core.workflows import WorkflowError
from .. import icons, theme
from ..dialogs import FilePreviewDialog
from ..widgets import Pill, hbox, make_button


def open_folder_os(path: Path):
    path.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        os.startfile(str(path))
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])


class RunnerPage(QWidget):
    key = "runner"
    title = "Chạy CLI"

    def __init__(self, main_window):
        super().__init__()
        self.win = main_window
        self._video_path = ""
        self._active_slug = ""
        self.setObjectName("pageRoot")

        root = QVBoxLayout(self)
        root.setContentsMargins(32, 22, 32, 24)
        root.setSpacing(16)

        # Đầu trang gọn gàng
        head = QHBoxLayout()
        left_h = QVBoxLayout()
        left_h.setSpacing(2)
        t = QLabel("Không gian chạy CLI")
        t.setObjectName("pageTitle")
        sub = QLabel("Khởi chạy Claude Code hoặc Codex CLI trực tiếp từ ngách quảng bá hoặc video tham khảo.")
        sub.setObjectName("muted")
        left_h.addWidget(t)
        left_h.addWidget(sub)
        head.addLayout(left_h, 1)
        head.addWidget(make_button("Mở thư mục output/", self._open_output_dir))
        root.addLayout(head)

        # Bố cục 2 cột: Trái (Cấu hình chạy) | Phải (Terminal trực tiếp + Kết quả)
        body = QHBoxLayout()
        body.setSpacing(18)

        # ---- Cột trái ----
        left_card = QFrame()
        left_card.setObjectName("card")
        left_card.setMinimumWidth(390)
        left_card.setMaximumWidth(450)
        ll = QVBoxLayout(left_card)
        ll.setContentsMargins(20, 18, 20, 18)
        ll.setSpacing(10)

        ll.addWidget(self._field_label("Nạp nhanh từ Ngách quảng bá"))
        self.niche_box = QComboBox()
        self.niche_box.currentIndexChanged.connect(self._on_niche_selected)
        ll.addWidget(self.niche_box)

        ll.addWidget(self._field_label("Workflow thực thi"))
        self.wf_box = QComboBox()
        self.wf_box.currentIndexChanged.connect(self._refresh_cmd_preview)
        ll.addWidget(self.wf_box)

        ll.addWidget(self._field_label("CLI Engine"))
        self.engine_box = QComboBox()
        self.engine_box.addItem("Tự động (Claude Code ưu tiên → Codex)", "auto")
        self.engine_box.addItem("Claude Code CLI (claude)", "claude")
        self.engine_box.addItem("Codex CLI (codex)", "codex")
        self.engine_box.currentIndexChanged.connect(self._refresh_cmd_preview)
        ll.addWidget(self.engine_box)

        ll.addWidget(self._field_label("Chủ đề / Thông tin sản phẩm đầu vào"))
        self.topic_in = QPlainTextEdit()
        self.topic_in.setPlaceholderText("Mô tả sản phẩm, ngách mới hoặc yêu cầu cụ thể muốn CLI tạo kịch bản & prompt...")
        self.topic_in.setMinimumHeight(110)
        ll.addWidget(self.topic_in, 1)

        ll.addWidget(self._field_label("Video tham khảo (tùy chọn)"))
        vrow = QHBoxLayout()
        vrow.setSpacing(8)
        self.video_label = QLabel("Chưa chọn video (chạy thuần theo chủ đề)")
        self.video_label.setObjectName("small")
        self.video_label.setWordWrap(True)
        vrow.addWidget(self.video_label, 1)
        vrow.addWidget(make_button("Chọn video", self._pick_video))
        self.clear_video_btn = make_button("✕", self._clear_video, "ghost")
        self.clear_video_btn.hide()
        vrow.addWidget(self.clear_video_btn)
        ll.addLayout(vrow)

        # Nút hành động chính
        self.run_btn = make_button("▸ Chạy CLI ngay", self.start_run, "primary")
        self.run_btn.setMinimumHeight(42)
        ll.addWidget(self.run_btn)

        sec_row = QHBoxLayout()
        sec_row.setSpacing(8)
        self.chat_btn = make_button("Mở terminal", self.open_interactive)
        self.copy_btn = make_button("Chép lệnh", self.copy_command)
        self.stop_btn = make_button("Dừng", self.stop_run, "danger")
        self.stop_btn.setEnabled(False)
        sec_row.addWidget(self.chat_btn, 1)
        sec_row.addWidget(self.copy_btn)
        sec_row.addWidget(self.stop_btn)
        ll.addLayout(sec_row)

        body.addWidget(left_card, 0)

        # ---- Cột phải ----
        right = QVBoxLayout()
        right.setSpacing(14)

        # Thẻ trạng thái & tiến độ
        stat_card = QFrame()
        stat_card.setObjectName("card")
        sl = QVBoxLayout(stat_card)
        sl.setContentsMargins(18, 14, 18, 14)
        sl.setSpacing(8)

        shead = QHBoxLayout()
        self.status_pill = Pill("● Sẵn sàng", "muted")
        self.status_note = QLabel("Chọn ngách hoặc nhập chủ đề rồi bấm Chạy CLI ngay.")
        self.status_note.setObjectName("muted")
        self.status_note.setWordWrap(True)
        self.pct_label = QLabel("0%")
        self.pct_label.setObjectName("fieldLabel")
        shead.addWidget(self.status_pill)
        shead.addWidget(self.status_note, 1)
        shead.addWidget(self.pct_label)
        sl.addLayout(shead)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        sl.addWidget(self.progress)

        self.cmd_preview = QLabel("")
        self.cmd_preview.setObjectName("mono")
        self.cmd_preview.setWordWrap(True)
        self.cmd_preview.setTextInteractionFlags(Qt.TextSelectableByMouse)
        sl.addWidget(self.cmd_preview)
        right.addWidget(stat_card)

        # Thẻ Nhật ký CLI trực tiếp
        log_card = QFrame()
        log_card.setObjectName("card")
        lg = QVBoxLayout(log_card)
        lg.setContentsMargins(16, 12, 16, 14)
        lg.setSpacing(8)
        lhead = QHBoxLayout()
        lt = QLabel("Nhật ký CLI trực tiếp")
        lt.setObjectName("cardTitle")
        lhead.addWidget(lt)
        lhead.addStretch(1)
        lhead.addWidget(make_button("Chép log", self._copy_log, "ghost"))
        lhead.addWidget(make_button("Xóa màn hình", lambda: self.terminal.clear(), "ghost"))
        lg.addLayout(lhead)

        self.terminal = QPlainTextEdit()
        self.terminal.setObjectName("terminal")
        self.terminal.setReadOnly(True)
        self.terminal.setPlaceholderText("Nhật ký thực thi Claude Code / Codex CLI sẽ hiển thị theo thời gian thực tại đây...")
        lg.addWidget(self.terminal, 1)
        right.addWidget(log_card, 3)

        # Thẻ Kết quả đầu ra (output/)
        out_card = QFrame()
        out_card.setObjectName("card")
        ol = QVBoxLayout(out_card)
        ol.setContentsMargins(16, 12, 16, 14)
        ol.setSpacing(8)
        ohead = QHBoxLayout()
        ot = QLabel("Kết quả đã xuất (nhấp đúp để xem nhanh)")
        ot.setObjectName("cardTitle")
        ohead.addWidget(ot)
        ohead.addStretch(1)
        ohead.addWidget(make_button("Tải lại", self.refresh_outputs, "ghost"))
        ol.addLayout(ohead)

        self.outputs_list = QListWidget()
        self.outputs_list.setMaximumHeight(150)
        self.outputs_list.itemDoubleClicked.connect(self._preview_output)
        ol.addWidget(self.outputs_list)
        right.addWidget(out_card, 1)

        body.addLayout(right, 1)
        root.addLayout(body, 1)

        # Bộ đếm cập nhật trạng thái khi đang chạy CLI
        self._poll = QTimer(self, interval=700, timeout=self._poll_status)
        self._poll.start()

        self.reload()

    @staticmethod
    def _field_label(text: str) -> QLabel:
        lb = QLabel(text)
        lb.setObjectName("fieldLabel")
        return lb

    def reload(self):
        self.niche_box.blockSignals(True)
        self.niche_box.clear()
        self.niche_box.addItem("— Tự nhập thủ công —", "")
        for n in self.win.showcase.list_niches():
            star = "★ " if n.get("featured") else ""
            self.niche_box.addItem(f"{star}{n['name']} ({n['workflow_slug']})", n["id"])
        self.niche_box.blockSignals(False)

        cur_wf = self.wf_box.currentData()
        self.wf_box.blockSignals(True)
        self.wf_box.clear()
        for w in self.win.workflows.list():
            self.wf_box.addItem(f"{w['name']} [{w['slug']}]", w["slug"])
        if cur_wf:
            idx = self.wf_box.findData(cur_wf)
            if idx >= 0:
                self.wf_box.setCurrentIndex(idx)
        self.wf_box.blockSignals(False)

        saved_engine = self.win.settings.get("engine", "auto")
        eidx = self.engine_box.findData(saved_engine)
        if eidx >= 0:
            self.engine_box.setCurrentIndex(eidx)

        self._refresh_cmd_preview()
        self.refresh_outputs()

    def load_niche(self, niche: dict):
        self.reload()
        nidx = self.niche_box.findData(niche["id"])
        if nidx >= 0:
            self.niche_box.blockSignals(True)
            self.niche_box.setCurrentIndex(nidx)
            self.niche_box.blockSignals(False)
        widx = self.wf_box.findData(niche.get("workflow_slug"))
        if widx >= 0:
            self.wf_box.setCurrentIndex(widx)
        self.topic_in.setPlainText(niche.get("sample_prompt") or niche.get("headline") or "")
        self.status_note.setText(f"Đã nạp sẵn ngách «{niche['name']}». Bấm «Chạy CLI ngay» để thực thi.")
        self._refresh_cmd_preview()

    def _on_niche_selected(self):
        nid = self.niche_box.currentData()
        if not nid:
            return
        niche = self.win.showcase.get_niche(nid)
        if niche:
            self.load_niche(niche)

    def _pick_video(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Chọn video tham khảo", "", "Video (*.mp4 *.mov *.mkv *.webm)"
        )
        if path:
            self._video_path = path
            self.video_label.setText(Path(path).name)
            self.clear_video_btn.show()
            self._refresh_cmd_preview()

    def _clear_video(self):
        self._video_path = ""
        self.video_label.setText("Chưa chọn video (chạy thuần theo chủ đề)")
        self.clear_video_btn.hide()
        self._refresh_cmd_preview()

    def _refresh_cmd_preview(self):
        slug = self.wf_box.currentData() or "product-promo"
        nid = self.niche_box.currentData() or slug
        eng = self.engine_box.currentData() or "auto"
        chosen = eng if eng in ("claude", "codex") else (agent_cli.pick("auto") or "claude")
        video_flag = f" --video {shlex.quote(Path(self._video_path).name)}" if self._video_path else ""
        self.cmd_preview.setText(f"$ python cli.py run {nid} --engine {chosen}{video_flag}")

    def start_run(self):
        slug = self.wf_box.currentData()
        if not slug:
            self.win.toast("Chưa chọn workflow.", error=True)
            return
        engine = self.engine_box.currentData() or "auto"
        topic = self.topic_in.toPlainText().strip()
        try:
            self.win.workflows.run(
                slug,
                engine=engine,
                mode="run",
                topic=topic,
                video_path=self._video_path or None,
            )
            self._active_slug = slug
            self.terminal.clear()
            self.status_pill.set("● Đang chạy CLI…", "accent")
            self.status_note.setText(f"Đang chạy workflow «{slug}»…")
            self.progress.setValue(12)
            self.pct_label.setText("12%")
            self.run_btn.setEnabled(False)
            self.stop_btn.setEnabled(True)
            self.win.toast(f"Đã khởi chạy CLI cho workflow «{slug}».")
        except WorkflowError as err:
            self.win.toast(str(err), error=True)

    def open_interactive(self):
        slug = self.wf_box.currentData()
        if not slug:
            return
        try:
            self.win.workflows.open_chat(slug, engine=self.engine_box.currentData() or "auto", topic=self.topic_in.toPlainText().strip())
            self.win.toast("Đã mở cửa sổ CLI tương tác.")
        except (WorkflowError, OSError) as err:
            self.win.toast(str(err), error=True)

    def copy_command(self):
        slug = self.wf_box.currentData() or "product-promo"
        nid = self.niche_box.currentData() or slug
        eng = self.engine_box.currentData() or "auto"
        cmd = f"python cli.py run {nid}" + (f" --engine {eng}" if eng != "auto" else "")
        QGuiApplication.clipboard().setText(cmd)
        self.win.toast("Đã chép lệnh chạy CLI.")

    def stop_run(self):
        if self._active_slug:
            self.win.workflows.stop(self._active_slug)
            self.win.toast("Đã gửi lệnh dừng CLI.")

    def _poll_status(self):
        slug = self._active_slug or self.win.workflows.any_running()
        if not slug:
            return
        st = self.win.workflows.status(slug)
        log = st.get("log") or ""
        if log and log != self.terminal.toPlainText():
            bar = self.terminal.verticalScrollBar()
            at_bottom = bar.value() >= bar.maximum() - 8
            self.terminal.setPlainText(log)
            if at_bottom:
                bar.setValue(bar.maximum())

        prog = st.get("progress") or {}
        if st.get("running"):
            self.run_btn.setEnabled(False)
            self.stop_btn.setEnabled(True)
            pct = int(prog.get("percent") or 20)
            self.progress.setValue(max(5, min(98, pct)))
            self.pct_label.setText(f"{max(5, min(98, pct))}%")
            self.status_pill.set(f"● Đang chạy ({st.get('engine')})", "accent")
            self.status_note.setText(prog.get("note") or f"Workflow «{slug}» đang xử lý…")
        else:
            code = st.get("code")
            if code is not None and not self.run_btn.isEnabled():
                self.run_btn.setEnabled(True)
                self.stop_btn.setEnabled(False)
                if code == 0:
                    self.progress.setValue(100)
                    self.pct_label.setText("100%")
                    self.status_pill.set("✓ Hoàn tất", "ok")
                    self.status_note.setText(f"Workflow «{slug}» đã chạy xong. Xem kết quả ở danh sách bên dưới.")
                else:
                    self.status_pill.set(f"✕ Lỗi (mã {code})", "danger")
                    self.status_note.setText("CLI kết thúc với lỗi. Kiểm tra nhật ký phía trên.")
                self.refresh_outputs()

    def refresh_outputs(self):
        self.outputs_list.clear()
        items = self.win.workflows.list_outputs()
        if not items:
            empty = QListWidgetItem("Chưa có file kết quả trong output/. Chạy CLI để tạo kịch bản & prompt.")
            empty.setFlags(Qt.NoItemFlags)
            self.outputs_list.addItem(empty)
            return
        for proj in items:
            stamp = time.strftime("%d/%m %H:%M", time.localtime(proj["updated"]))
            for f in proj["files"]:
                it = QListWidgetItem(f"{proj['project']}  /  {f['name']}   ({stamp})")
                it.setData(Qt.UserRole, f["path"])
                self.outputs_list.addItem(it)

    def _preview_output(self, item: QListWidgetItem):
        path = item.data(Qt.UserRole)
        if not path:
            return
        FilePreviewDialog(Path(path), self).exec()

    def _copy_log(self):
        QGuiApplication.clipboard().setText(self.terminal.toPlainText())
        self.win.toast("Đã chép nhật ký CLI.")

    def _open_output_dir(self):
        try:
            open_folder_os(self.win.workflows.home / "output")
        except OSError as err:
            self.win.toast(str(err), error=True)
