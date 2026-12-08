"""Trang Tạo Video Hàng Loạt: nhập 1–200 prompt, tạo bằng Google Veo 3 API hoặc FFmpeg Promo, ghép cảnh & gửi sang Auto Edit."""
import os
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.video_batch import VEO_MODELS
from core.video_tools import ASPECTS, RESOLUTIONS, VideoError
from ..widgets import Pill, hbox, make_button, run_async
from .runner import open_folder_os


def open_file_os(path: Path):
    if not path.is_file():
        return
    if os.name == "nt":
        os.startfile(str(path))
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])


STATUS_VN = {"waiting": "Chờ", "running": "Đang chạy", "done": "Xong", "error": "Lỗi"}


class BatchVideoPage(QWidget):
    key = "batch"
    title = "Tạo Video"

    def __init__(self, main_window):
        super().__init__()
        self.win = main_window
        self._source_media = ""
        self._filter = "all"
        self.setObjectName("pageRoot")

        root = QVBoxLayout(self)
        root.setContentsMargins(32, 22, 32, 24)
        root.setSpacing(16)

        # Đầu trang
        head = QHBoxLayout()
        lh = QVBoxLayout()
        lh.setSpacing(2)
        t = QLabel("Tạo Video Hàng Loạt")
        t.setObjectName("pageTitle")
        sub = QLabel(
            "Nhập hàng loạt prompt (TXT, JSON từ CLI hoặc dán trực tiếp) → chạy bằng Muse Chrome (nhiều nick + Proxy riêng), "
            "FFmpeg nhanh hoặc Google Veo 3 API → ghép cảnh."
        )
        sub.setObjectName("muted")
        sub.setWordWrap(True)
        lh.addWidget(t)
        lh.addWidget(sub)
        head.addLayout(lh, 1)
        head.addWidget(make_button("Tài khoản Muse & Proxy", lambda: self.win.show_page("muse")))
        head.addWidget(make_button("Đổi thư mục lưu", self._pick_out_dir))
        head.addWidget(make_button("Mở thư mục video", self._open_out_dir))
        root.addLayout(head)

        body = QHBoxLayout()
        body.setSpacing(18)

        # ---- Cột trái: Nhập hàng loạt & cấu hình ----
        left_card = QFrame()
        left_card.setObjectName("card")
        left_card.setMinimumWidth(410)
        left_card.setMaximumWidth(465)
        ll = QVBoxLayout(left_card)
        ll.setContentsMargins(20, 18, 20, 18)
        ll.setSpacing(10)

        ll.addWidget(self._fl("Chế độ tạo video"))
        self.engine_box = QComboBox()
        self.engine_box.addItem("Muse AI (Chrome · Nhiều tài khoản + Proxy riêng)", "muse")
        self.engine_box.addItem("FFmpeg Promo nhanh (Miễn phí · Offline)", "ffmpeg")
        self.engine_box.addItem("Google Veo 3 API (AI Video thật · cần API Key)", "veo")
        self.engine_box.setCurrentIndex(1)  # mặc định FFmpeg cho máy chưa thêm nick, hoặc đổi sang Muse 1 chạm
        self.engine_box.currentIndexChanged.connect(self._on_engine_changed)
        ll.addWidget(self.engine_box)

        # Cấu hình thông số hàng loạt
        grid_row = QHBoxLayout()
        grid_row.setSpacing(8)
        self.aspect_box = QComboBox()
        for a in ASPECTS:
            self.aspect_box.addItem(a, a)
        self.res_box = QComboBox()
        for r in RESOLUTIONS[:2]:
            self.res_box.addItem(r, r)
        self.dur_spin = QSpinBox()
        self.dur_spin.setRange(2, 20)
        self.dur_spin.setValue(5)
        self.dur_spin.setSuffix("s")
        grid_row.addWidget(self.aspect_box, 1)
        grid_row.addWidget(self.res_box, 1)
        grid_row.addWidget(self.dur_spin)
        ll.addLayout(grid_row)

        # Cấu hình riêng cho Muse Chrome + Proxy
        self.muse_row = QWidget()
        self.muse_row.setObjectName("transparentBox")
        msl = QVBoxLayout(self.muse_row)
        msl.setContentsMargins(0, 0, 0, 0)
        msl.setSpacing(6)
        mr1 = QHBoxLayout()
        mr1.setSpacing(6)
        self.muse_acc_box = QComboBox()
        mr1.addWidget(self.muse_acc_box, 1)
        mr1.addWidget(make_button("Quản lý nick", lambda: self.win.show_page("muse"), "ghost"))
        msl.addLayout(mr1)
        self.muse_headless_chk = QCheckBox("Chạy ẩn Chrome (Headless)")
        self.muse_headless_chk.setToolTip("Bỏ chọn để hiện trực tiếp các cửa sổ Chrome Muse khi tạo video")
        msl.addWidget(self.muse_headless_chk)
        self.muse_row.hide()
        ll.addWidget(self.muse_row)

        self.veo_row = QWidget()
        self.veo_row.setObjectName("transparentBox")
        vl = QHBoxLayout(self.veo_row)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(8)
        self.model_box = QComboBox()
        for m in VEO_MODELS:
            self.model_box.addItem(m, m)
        vl.addWidget(QLabel("Model Veo:"))
        vl.addWidget(self.model_box, 1)
        self.veo_row.hide()
        ll.addWidget(self.veo_row)

        # Ảnh / video nền (FFmpeg Promo) hoặc ảnh tham chiếu (Muse Chrome)
        self.media_row = QWidget()
        self.media_row.setObjectName("transparentBox")
        ml = QHBoxLayout(self.media_row)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.setSpacing(8)
        self.media_label = QLabel("Nền mặc định theo màu thương hiệu")
        self.media_label.setObjectName("small")
        self.media_label.setWordWrap(True)
        ml.addWidget(self.media_label, 1)
        ml.addWidget(make_button("Chọn ảnh/clip", self._pick_media))
        self.clear_media_btn = make_button("✕", self._clear_media, "ghost")
        self.clear_media_btn.hide()
        ml.addWidget(self.clear_media_btn)
        ll.addWidget(self.media_row)

        # Ô nhập hàng loạt prompt
        p_head = QHBoxLayout()
        p_head.addWidget(self._fl("Danh sách Prompt"))
        p_head.addStretch(1)
        p_head.addWidget(make_button("Nhập .txt/.json", self._import_file, "ghost"))
        p_head.addWidget(make_button("Lấy từ CLI", self._import_from_cli, "ghost"))
        ll.addLayout(p_head)

        self.prompts_in = QPlainTextEdit()
        self.prompts_in.setPlaceholderText(
            "Dán nhiều dòng prompt (hoặc JSON từ Claude/Codex):\n"
            "Hook 1: Pha espresso chuẩn quán chỉ trong 45 giây tại bàn làm việc\n"
            "Hook 2: Tạm biệt cà phê hòa tan với máy pha cầm tay nhỏ gọn\n"
            "Cảnh 3: Cận cảnh lớp crema vàng óng chảy ra tách thủy tinh"
        )
        ll.addWidget(self.prompts_in, 1)

        self.run_now_btn = make_button("▸ Thêm vào hàng đợi & Tạo ngay", lambda: self._enqueue(start=True), "primary")
        self.run_now_btn.setMinimumHeight(42)
        ll.addWidget(self.run_now_btn)
        ll.addWidget(make_button("+ Chỉ thêm vào hàng đợi", lambda: self._enqueue(start=False)))

        body.addWidget(left_card, 0)

        # ---- Cột phải: Hàng đợi & Hậu kỳ ----
        right = QVBoxLayout()
        right.setSpacing(14)

        # Thanh tổng quan & điều khiển
        top_card = QFrame()
        top_card.setObjectName("card")
        tl = QVBoxLayout(top_card)
        tl.setContentsMargins(18, 14, 18, 14)
        tl.setSpacing(10)

        stat_row = QHBoxLayout()
        stat_row.setSpacing(8)
        self.p_total = Pill("Tổng: 0", "muted")
        self.p_wait = Pill("Chờ: 0", "info")
        self.p_run = Pill("Đang chạy: 0", "accent")
        self.p_done = Pill("Xong: 0", "ok")
        self.p_err = Pill("Lỗi: 0", "danger")
        for p in (self.p_total, self.p_wait, self.p_run, self.p_done, self.p_err):
            stat_row.addWidget(p)
        stat_row.addStretch(1)
        self.start_btn = make_button("▸ Chạy hàng đợi", self._start_queue, "primary")
        self.stop_btn = make_button("■ Tạm dừng", self._stop_queue, "danger")
        self.stop_btn.setEnabled(False)
        stat_row.addWidget(self.start_btn)
        stat_row.addWidget(self.stop_btn)
        tl.addLayout(stat_row)

        post_row = QHBoxLayout()
        post_row.setSpacing(8)
        self.stitch_btn = make_button("Ghép tất cả video đã xong", self._stitch_done)
        self.to_edit_btn = make_button("Đưa sang Auto Edit →", self._send_to_auto_edit)
        self.retry_btn = make_button("Thử lại lỗi", self._retry_errors, "ghost")
        self.del_btn = make_button("Xóa mục chọn", self._delete_selected, "ghost")
        self.clear_done_btn = make_button("Dọn mục xong/lỗi", self._clear_finished, "ghost")
        for b in (self.stitch_btn, self.to_edit_btn):
            post_row.addWidget(b)
        post_row.addStretch(1)
        for b in (self.retry_btn, self.del_btn, self.clear_done_btn):
            post_row.addWidget(b)
        tl.addLayout(post_row)
        right.addWidget(top_card)

        # Danh sách tác vụ trong hàng đợi
        queue_card = QFrame()
        queue_card.setObjectName("card")
        ql = QVBoxLayout(queue_card)
        ql.setContentsMargins(16, 14, 16, 14)
        ql.setSpacing(8)
        qhead = QHBoxLayout()
        qt = QLabel("Hàng đợi tạo video (nhấp đúp mục Xong để mở file MP4)")
        qt.setObjectName("cardTitle")
        qhead.addWidget(qt)
        qhead.addStretch(1)
        self.out_dir_lbl = QLabel("")
        self.out_dir_lbl.setObjectName("small")
        qhead.addWidget(self.out_dir_lbl)
        ql.addLayout(qhead)

        self.queue_list = QListWidget()
        self.queue_list.setSelectionMode(QListWidget.ExtendedSelection)
        self.queue_list.itemDoubleClicked.connect(self._open_job_video)
        ql.addWidget(self.queue_list, 1)
        right.addWidget(queue_card, 1)

        body.addLayout(right, 1)
        root.addLayout(body, 1)

        self._poll = QTimer(self, interval=1000, timeout=self.refresh_queue)
        self._poll.start()
        self.refresh_queue()

    @staticmethod
    def _fl(text: str) -> QLabel:
        lb = QLabel(text)
        lb.setObjectName("fieldLabel")
        return lb

    def select_engine(self, engine: str):
        idx = self.engine_box.findData(engine)
        if idx >= 0:
            self.engine_box.setCurrentIndex(idx)
        self._on_engine_changed()

    def _on_engine_changed(self):
        eng = self.engine_box.currentData()
        is_veo = eng == "veo"
        is_muse = eng == "muse"
        self.veo_row.setVisible(is_veo)
        self.muse_row.setVisible(is_muse)
        self.media_row.setVisible(not is_veo)
        if not self._source_media:
            self.media_label.setText(
                "Ảnh nhân vật / sản phẩm đính kèm vào Muse (tùy chọn)" if is_muse else "Nền mặc định theo màu thương hiệu"
            )
        if is_muse:
            self._refresh_muse_accounts()

    def _refresh_muse_accounts(self):
        current = self.muse_acc_box.currentData() or ""
        accs = self.win.muse_accounts.list_runnable_accounts()
        self.muse_acc_box.blockSignals(True)
        self.muse_acc_box.clear()
        self.muse_acc_box.addItem(f"Tự động xoay vòng ({len(accs)} nick Muse)", "")
        for a in accs:
            px = a.get("proxy_endpoint") or "Trực tiếp"
            self.muse_acc_box.addItem(f"{a['email']} · {px}", a["id"])
        idx = self.muse_acc_box.findData(current)
        self.muse_acc_box.setCurrentIndex(idx if idx >= 0 else 0)
        self.muse_acc_box.blockSignals(False)

    def _pick_media(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Chọn ảnh hoặc video nền", "", "Media (*.png *.jpg *.jpeg *.webp *.mp4 *.mov *.mkv)"
        )
        if path:
            self._source_media = path
            self.media_label.setText(Path(path).name)
            self.clear_media_btn.show()

    def _clear_media(self):
        self._source_media = ""
        is_muse = self.engine_box.currentData() == "muse"
        self.media_label.setText(
            "Ảnh nhân vật / sản phẩm đính kèm vào Muse (tùy chọn)" if is_muse else "Nền mặc định theo màu thương hiệu"
        )
        self.clear_media_btn.hide()

    def _import_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Nhập danh sách prompt", "", "Prompt (*.txt *.json *.md)"
        )
        if not path:
            return
        try:
            self.prompts_in.setPlainText(Path(path).read_text(encoding="utf-8", errors="replace"))
            self.win.toast(f"Đã nạp nội dung từ {Path(path).name}.")
        except OSError as err:
            self.win.toast(str(err), error=True)

    def _import_from_cli(self):
        outputs = self.win.workflows.list_outputs(limit=10)
        for proj in outputs:
            for f in proj["files"]:
                if f["name"].endswith(".json") or f["name"].endswith(".txt"):
                    try:
                        text = Path(f["path"]).read_text(encoding="utf-8", errors="replace")
                        self.prompts_in.setPlainText(text)
                        self.win.toast(f"Đã nạp prompt từ {proj['project']}/{f['name']}.")
                        return
                    except OSError:
                        continue
        self.win.toast("Chưa thấy file kết quả .json/.txt trong thư mục output/ của CLI.", error=True)

    def _enqueue(self, start: bool = True):
        text = self.prompts_in.toPlainText().strip()
        if not text:
            self.win.toast("Hãy nhập ít nhất 1 dòng prompt trước.", error=True)
            return
        eng = self.engine_box.currentData() or "ffmpeg"
        try:
            added = self.win.batch_video.enqueue(
                text,
                engine=eng,
                model=self.model_box.currentData() or "Veo 3.1 - Fast",
                aspect=self.aspect_box.currentData() or "9:16",
                resolution=self.res_box.currentData() or "720p",
                duration=self.dur_spin.value(),
                source_media=self._source_media,
                account_id=(self.muse_acc_box.currentData() or "") if eng == "muse" else "",
                headless=self.muse_headless_chk.isChecked() if eng == "muse" else None,
            )
            self.prompts_in.clear()
            self.refresh_queue()
            self.win.toast(f"Đã thêm {len(added)} video vào hàng đợi.")
            if start:
                self._start_queue()
        except ValueError as err:
            self.win.toast(str(err), error=True)

    def _start_queue(self):
        try:
            self.win.batch_video.start()
            self.refresh_queue()
            self.win.toast("Đang chạy hàng đợi tạo video…")
        except ValueError as err:
            self.win.toast(str(err), error=True)

    def _stop_queue(self):
        self.win.batch_video.stop()
        self.win.toast("Đang tạm dừng sau video hiện tại…")

    def _retry_errors(self):
        n = self.win.batch_video.retry_errors()
        self.refresh_queue()
        self.win.toast(f"Đã đưa {n} video lỗi về hàng đợi." if n else "Không có video lỗi nào.")

    def _delete_selected(self):
        ids = [it.data(Qt.UserRole) for it in self.queue_list.selectedItems() if it.data(Qt.UserRole)]
        if not ids:
            return
        n = self.win.batch_video.delete_jobs(ids)
        self.refresh_queue()
        self.win.toast(f"Đã xóa {n} mục khỏi hàng đợi.")

    def _clear_finished(self):
        n = self.win.batch_video.delete_jobs(only_finished=True)
        self.refresh_queue()
        self.win.toast(f"Đã dọn {n} mục đã xong/lỗi (file MP4 vẫn giữ nguyên).")

    def _stitch_done(self):
        self.stitch_btn.setEnabled(False)
        self.stitch_btn.setText("Đang ghép video…")

        def _work():
            return self.win.batch_video.stitch_done()

        def _ok(dest: Path):
            self.stitch_btn.setEnabled(True)
            self.stitch_btn.setText("Ghép tất cả video đã xong")
            self.win.toast(f"Đã ghép xong: {dest.name}")
            open_folder_os(dest.parent)

        def _err(msg: str):
            self.stitch_btn.setEnabled(True)
            self.stitch_btn.setText("Ghép tất cả video đã xong")
            self.win.toast(msg, error=True)

        run_async(_work, _ok, _err)

    def _send_to_auto_edit(self):
        paths = self.win.batch_video.done_video_paths()
        if not paths:
            self.win.toast("Chưa có video nào hoàn thành để gửi sang Auto Edit.", error=True)
            return
        self.win.pages["auto_edit"].set_raw_clips(paths)
        self.win.show_page("auto_edit")
        self.win.toast(f"Đã nạp {len(paths)} clip sang trang Auto Edit.")

    def _open_job_video(self, item: QListWidgetItem):
        path = item.data(Qt.UserRole + 1)
        if path and Path(path).is_file():
            open_file_os(Path(path))

    def _pick_out_dir(self):
        folder = QFileDialog.getExistingDirectory(self, "Chọn thư mục lưu video", str(self.win.video_output_dir()))
        if folder:
            self.win.settings.save({"video_output_dir": folder})
            self.refresh_queue()
            self.win.toast("Đã đổi thư mục lưu video.")

    def _open_out_dir(self):
        open_folder_os(self.win.video_output_dir())

    def refresh_queue(self):
        if self.engine_box.currentData() == "muse":
            self._refresh_muse_accounts()
        s = self.win.batch_video.summary()
        self.p_total.set(f"Tổng: {s['total']}", "muted")
        self.p_wait.set(f"Chờ: {s['waiting']}", "info")
        self.p_run.set(f"Đang chạy: {s['running']}", "accent")
        self.p_done.set(f"Xong: {s['done']}", "ok")
        self.p_err.set(f"Lỗi: {s['error']}", "danger")
        self.start_btn.setEnabled(not s["is_running"] and s["waiting"] > 0)
        self.stop_btn.setEnabled(bool(s["is_running"]))
        self.out_dir_lbl.setText(f"Lưu tại: {self.win.video_output_dir()}")

        selected_ids = {it.data(Qt.UserRole) for it in self.queue_list.selectedItems()}
        jobs = self.win.batch_video.list_jobs()
        self.queue_list.clear()
        if not jobs:
            empty = QListWidgetItem("Hàng đợi đang trống. Nhập nhiều dòng prompt bên trái rồi bấm «Thêm vào hàng đợi & Tạo ngay».")
            empty.setFlags(Qt.NoItemFlags)
            self.queue_list.addItem(empty)
            return
        from PySide6.QtCore import QSize
        from PySide6.QtGui import QIcon, QPixmap

        self.queue_list.setIconSize(QSize(112, 64))
        for j in reversed(jobs):
            st = STATUS_VN.get(j["status"], j["status"])
            eng_map = {"veo": "Veo 3", "muse": "Muse Chrome", "ffmpeg": "FFmpeg"}
            eng = eng_map.get(j["engine"], j["engine"])
            if j.get("account_email"):
                eng += f" ({j['account_email']})"
            snippet = j["prompt"].replace("\n", " ")[:110]
            line1 = f"[{st}]  {j['title']}  ·  {eng} · {j['aspect']} · {j['duration']}s"
            line2 = f"    {snippet}  —  {j['detail']}"
            item = QListWidgetItem(f"{line1}\n{line2}")
            thumb = j.get("thumb_path") or ""
            if thumb and Path(thumb).is_file():
                pm = QPixmap(thumb)
                if not pm.isNull():
                    item.setIcon(QIcon(pm.scaled(112, 64, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)))
            item.setData(Qt.UserRole, j["id"])
            item.setData(Qt.UserRole + 1, j.get("output_path", ""))
            self.queue_list.addItem(item)
            if j["id"] in selected_ids:
                item.setSelected(True)
