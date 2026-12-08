"""Trang Auto Edit: tự động edit video theo video mẫu bằng workflow Claude Code / Codex CLI hoặc dựng nhanh FFmpeg."""
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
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

from core import auto_edit
from core.workflows import WorkflowError
from ..widgets import Pill, make_button, run_async
from .batch_video import open_file_os
from .runner import open_folder_os


class AutoEditPage(QWidget):
    key = "auto_edit"
    title = "Auto Edit"

    def __init__(self, main_window):
        super().__init__()
        self.win = main_window
        self._sample_path = ""
        self._raw_clips: list[str] = []
        self._blueprint: dict | None = None
        self._manifest: dict | None = None
        self.setObjectName("pageRoot")

        root = QVBoxLayout(self)
        root.setContentsMargins(32, 22, 32, 24)
        root.setSpacing(16)

        # Đầu trang
        head = QHBoxLayout()
        lh = QVBoxLayout()
        lh.setSpacing(2)
        t = QLabel("Tự Động Edit Video Theo Video Mẫu")
        t.setObjectName("pageTitle")
        sub = QLabel(
            "Phân tích tự động nhịp cắt cảnh & khung hình video mẫu → giao cho workflow Claude Code / Codex CLI "
            "(hoặc FFmpeg trực tiếp) tự cắt ghép kho clip thô thành video hoàn chỉnh."
        )
        sub.setObjectName("muted")
        sub.setWordWrap(True)
        lh.addWidget(t)
        lh.addWidget(sub)
        head.addLayout(lh, 1)
        head.addWidget(make_button("Mở output/auto-edit/", self._open_out_dir))
        root.addLayout(head)

        body = QHBoxLayout()
        body.setSpacing(18)

        # ---- Cột trái: Chọn video mẫu + kho clip thô + tùy chọn ----
        left_card = QFrame()
        left_card.setObjectName("card")
        left_card.setMinimumWidth(410)
        left_card.setMaximumWidth(460)
        ll = QVBoxLayout(left_card)
        ll.setContentsMargins(20, 18, 20, 18)
        ll.setSpacing(11)

        # 1. Video mẫu
        ll.addWidget(self._fl("① Video mẫu muốn học nhịp dựng"))
        srow = QHBoxLayout()
        srow.setSpacing(8)
        self.sample_lbl = QLabel("Chưa chọn video mẫu (.mp4 / .mov / .mkv)")
        self.sample_lbl.setObjectName("small")
        self.sample_lbl.setWordWrap(True)
        srow.addWidget(self.sample_lbl, 1)
        srow.addWidget(make_button("Chọn video mẫu", self._pick_sample))
        ll.addLayout(srow)

        self.analyze_btn = make_button("Phân tích nhịp cắt video mẫu", self._analyze_sample)
        ll.addWidget(self.analyze_btn)

        # 2. Kho clip thô
        ch = QHBoxLayout()
        ch.addWidget(self._fl("② Clip thô"))
        ch.addStretch(1)
        ch.addWidget(make_button("+ Chọn clip", self._pick_clips, "ghost"))
        ch.addWidget(make_button("Từ Tạo Video", self._load_from_batch, "ghost"))
        ch.addWidget(make_button("Xóa", self._clear_clips, "ghost"))
        ll.addLayout(ch)

        self.clips_list = QListWidget()
        self.clips_list.setMaximumHeight(140)
        self.clips_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        ll.addWidget(self.clips_list)

        # 3. Tỷ lệ + Engine AI + Ghi chú
        opt_row = QHBoxLayout()
        opt_row.setSpacing(8)
        self.aspect_box = QComboBox()
        self.aspect_box.addItem("Giữ tỷ lệ mẫu", "auto")
        self.aspect_box.addItem("9:16 (TikTok / Reels)", "9:16")
        self.aspect_box.addItem("16:9 (YouTube)", "16:9")
        self.aspect_box.addItem("1:1 (Vuông)", "1:1")

        self.engine_box = QComboBox()
        self.engine_box.addItem("AI: Tự động", "auto")
        self.engine_box.addItem("Claude Code CLI", "claude")
        self.engine_box.addItem("Codex CLI", "codex")
        opt_row.addWidget(self.aspect_box, 1)
        opt_row.addWidget(self.engine_box, 1)
        ll.addLayout(opt_row)

        ll.addWidget(self._fl("③ Yêu cầu dựng bổ sung cho Claude / Codex"))
        self.note_in = QPlainTextEdit()
        self.note_in.setPlaceholderText(
            "Ví dụ: Bám sát nhịp cắt nhanh của video mẫu, ưu tiên cảnh cận sản phẩm ở 3 giây đầu, "
            "giữ âm thanh mượt và xuất 1080p sắc nét."
        )
        self.note_in.setFixedHeight(78)
        ll.addWidget(self.note_in)

        # Nút chạy chính
        self.ai_edit_btn = make_button("✦ Tự động Edit bằng Claude / Codex CLI", self._run_ai_edit, "primary")
        self.ai_edit_btn.setMinimumHeight(42)
        ll.addWidget(self.ai_edit_btn)

        sec = QHBoxLayout()
        sec.setSpacing(8)
        self.fast_edit_btn = make_button("⚡ Dựng nhanh đúng nhịp (FFmpeg)", self._run_fast_ffmpeg)
        self.stop_btn = make_button("Dừng", self._stop_edit, "danger")
        self.stop_btn.setEnabled(False)
        sec.addWidget(self.fast_edit_btn, 1)
        sec.addWidget(self.stop_btn)
        ll.addLayout(sec)

        body.addWidget(left_card, 0)

        # ---- Cột phải: Blueprint nhịp cắt + Terminal Auto-Edit + Thành phẩm ----
        right = QVBoxLayout()
        right.setSpacing(14)

        # Thẻ Blueprint nhịp dựng
        bp_card = QFrame()
        bp_card.setObjectName("card")
        bpl = QVBoxLayout(bp_card)
        bpl.setContentsMargins(18, 14, 18, 14)
        bpl.setSpacing(8)

        bh = QHBoxLayout()
        bt = QLabel("Bảng nhịp cắt cảnh (Blueprint từ video mẫu)")
        bt.setObjectName("cardTitle")
        bh.addWidget(bt)
        bh.addStretch(1)
        self.bp_res_pill = Pill("Chưa phân tích", "muted")
        self.bp_cuts_pill = Pill("0 cảnh", "info")
        self.bp_pace_pill = Pill("— s/cảnh", "accent")
        for p in (self.bp_res_pill, self.bp_cuts_pill, self.bp_pace_pill):
            bh.addWidget(p)
        bpl.addLayout(bh)

        self.shots_list = QListWidget()
        self.shots_list.setMaximumHeight(155)
        bpl.addWidget(self.shots_list)
        right.addWidget(bp_card)

        # Thẻ Tiến độ & Terminal Auto-Edit
        log_card = QFrame()
        log_card.setObjectName("card")
        lgl = QVBoxLayout(log_card)
        lgl.setContentsMargins(16, 12, 16, 14)
        lgl.setSpacing(8)

        lh2 = QHBoxLayout()
        self.status_pill = Pill("● Sẵn sàng", "muted")
        self.status_lbl = QLabel("Chọn video mẫu và kho clip thô bên trái để bắt đầu.")
        self.status_lbl.setObjectName("muted")
        self.status_lbl.setWordWrap(True)
        self.open_final_btn = make_button("▶ Mở video thành phẩm", self._open_final, "primary")
        self.open_final_btn.hide()
        lh2.addWidget(self.status_pill)
        lh2.addWidget(self.status_lbl, 1)
        lh2.addWidget(self.open_final_btn)
        lgl.addLayout(lh2)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        lgl.addWidget(self.progress)

        self.terminal = QPlainTextEdit()
        self.terminal.setObjectName("terminal")
        self.terminal.setReadOnly(True)
        self.terminal.setPlaceholderText("Nhật ký phân tích & chạy workflow Auto Edit (Claude Code / Codex / FFmpeg)...")
        lgl.addWidget(self.terminal, 1)
        right.addWidget(log_card, 1)

        body.addLayout(right, 1)
        root.addLayout(body, 1)

        self._poll = QTimer(self, interval=700, timeout=self._poll_cli)
        self._poll.start()
        self._render_clips()

    @staticmethod
    def _fl(text: str) -> QLabel:
        lb = QLabel(text)
        lb.setObjectName("fieldLabel")
        return lb

    def _pick_sample(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Chọn video mẫu", "", "Video (*.mp4 *.mov *.mkv *.webm)"
        )
        if path:
            self._sample_path = path
            self.sample_lbl.setText(Path(path).name)
            self._analyze_sample()

    def _analyze_sample(self):
        if not self._sample_path:
            self.win.toast("Chưa chọn file video mẫu.", error=True)
            return
        self.analyze_btn.setEnabled(False)
        self.analyze_btn.setText("Đang đo điểm cắt…")
        self.status_pill.set("● Đang phân tích…", "accent")

        def _work():
            return auto_edit.analyze_sample(self._sample_path)

        def _ok(bp: dict):
            self.analyze_btn.setEnabled(True)
            self.analyze_btn.setText("Phân tích nhịp cắt video mẫu")
            self._blueprint = bp
            s = bp["sample"]
            self.bp_res_pill.set(f"{s['width']}×{s['height']} · {s['duration']:.1f}s", "ok")
            self.bp_cuts_pill.set(f"{bp['shot_count']} cảnh", "info")
            self.bp_pace_pill.set(f"{bp['avg_shot_seconds']}s/cảnh", "accent")
            self.shots_list.clear()
            for sh in bp["shots"]:
                self.shots_list.addItem(
                    f"Cảnh {sh['index']:02d}   ·   {sh['start']:.2f}s → {sh['end']:.2f}s   (thời lượng {sh['duration']:.2f}s)"
                )
            self.status_pill.set("✓ Đã đọc nhịp mẫu", "ok")
            self.status_lbl.setText(
                f"Đã phát hiện {bp['shot_count']} cảnh (trung bình {bp['avg_shot_seconds']}s/cảnh). "
                "Giờ bạn có thể chạy Auto Edit bằng Claude/Codex hoặc FFmpeg!"
            )

        def _err(msg: str):
            self.analyze_btn.setEnabled(True)
            self.analyze_btn.setText("Phân tích nhịp cắt video mẫu")
            self.status_pill.set("✕ Lỗi phân tích", "danger")
            self.win.toast(msg, error=True)

        run_async(_work, _ok, _err)

    def set_raw_clips(self, paths: list[str]):
        seen = set(self._raw_clips)
        for p in paths:
            if p not in seen and Path(p).is_file():
                self._raw_clips.append(p)
                seen.add(p)
        self._render_clips()

    def _pick_clips(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Chọn các clip / video thô cần dựng", "", "Video (*.mp4 *.mov *.mkv *.webm)"
        )
        if paths:
            self.set_raw_clips(paths)

    def _load_from_batch(self):
        paths = self.win.batch_video.done_video_paths()
        if not paths:
            self.win.toast("Chưa có video nào hoàn thành ở tab Tạo Video.", error=True)
            return
        self.set_raw_clips(paths)
        self.win.toast(f"Đã nạp {len(paths)} clip từ tab Tạo Video.")

    def _clear_clips(self):
        self._raw_clips.clear()
        self._render_clips()

    def _render_clips(self):
        self.clips_list.clear()
        if not self._raw_clips:
            empty = QListWidgetItem("Chưa chọn clip thô (bấm + Chọn clip hoặc Từ Tạo Video).")
            empty.setFlags(Qt.NoItemFlags)
            self.clips_list.addItem(empty)
            return
        for idx, p in enumerate(self._raw_clips, start=1):
            self.clips_list.addItem(f"{idx:02d}. {Path(p).name}")

    def _prepare_and_then(self, callback):
        if not self._sample_path:
            self.win.toast("Vui lòng chọn video mẫu trước.", error=True)
            return
        if not self._raw_clips:
            self.win.toast("Vui lòng chọn ít nhất 1 clip thô cần dựng.", error=True)
            return
        self.ai_edit_btn.setEnabled(False)
        self.fast_edit_btn.setEnabled(False)
        self.open_final_btn.hide()
        self.progress.setValue(18)
        self.status_pill.set("● Chuẩn bị blueprint…", "accent")
        self.status_lbl.setText("Đang trích khung hình video mẫu & đóng gói clip thô…")

        aspect = self.aspect_box.currentData() or "auto"
        note = self.note_in.toPlainText().strip()

        def _work():
            return auto_edit.prepare_edit_project(
                self.win.workflows.home,
                self._sample_path,
                self._raw_clips,
                target_aspect=aspect,
                instructions=note,
            )

        def _ok(manifest: dict):
            self._manifest = manifest
            callback(manifest)

        def _err(msg: str):
            self.ai_edit_btn.setEnabled(True)
            self.fast_edit_btn.setEnabled(True)
            self.status_pill.set("✕ Lỗi", "danger")
            self.win.toast(msg, error=True)

        run_async(_work, _ok, _err)

    def _run_ai_edit(self):
        def _launch(manifest: dict):
            try:
                auto_edit.run_auto_edit_cli(
                    self.win.workflows,
                    manifest,
                    engine=self.engine_box.currentData() or "auto",
                )
                self.terminal.clear()
                self.stop_btn.setEnabled(True)
                self.progress.setValue(35)
                self.status_pill.set("● AI đang Auto Edit…", "accent")
                self.status_lbl.setText(f"Claude/Codex đang phân tích & dựng video vào {manifest['output_rel']}…")
                self.win.toast("Đã khởi chạy workflow Auto Edit bằng CLI!")
            except WorkflowError as err:
                self.ai_edit_btn.setEnabled(True)
                self.fast_edit_btn.setEnabled(True)
                self.status_pill.set("✕ Chưa chạy được CLI", "danger")
                self.win.toast(str(err), error=True)

        self._prepare_and_then(_launch)

    def _run_fast_ffmpeg(self):
        def _launch(manifest: dict):
            self.status_pill.set("● Đang dựng FFmpeg…", "accent")
            self.status_lbl.setText("Đang cắt ghép các clip thô theo đúng từng mốc giây của video mẫu…")
            self.terminal.setPlainText(
                f"# Dựng nhanh FFmpeg theo blueprint «{manifest['project']}»\n"
                f"• Video mẫu: {manifest['blueprint']['shot_count']} cảnh "
                f"(TB {manifest['blueprint']['avg_shot_seconds']}s/cảnh)\n"
                f"• Kho clip thô: {len(manifest['raw_clips'])} file\n"
                f"• Đầu ra: {manifest['output_abs']}\n"
            )

            def _work():
                return auto_edit.quick_ffmpeg_edit(manifest, resolution="1080p")

            def _ok(dest: Path):
                self.ai_edit_btn.setEnabled(True)
                self.fast_edit_btn.setEnabled(True)
                self.progress.setValue(100)
                self.status_pill.set("✓ Dựng xong!", "ok")
                self.status_lbl.setText(f"Thành phẩm đã lưu tại: {dest}")
                self.terminal.appendPlainText(f"\n✓ HOÀN TẤT! File MP4: {dest}")
                self.open_final_btn.show()
                self.win.toast(f"Đã dựng xong video: {dest.name}")

            def _err(msg: str):
                self.ai_edit_btn.setEnabled(True)
                self.fast_edit_btn.setEnabled(True)
                self.status_pill.set("✕ Lỗi FFmpeg", "danger")
                self.terminal.appendPlainText(f"\n✕ LỖI: {msg}")
                self.win.toast(msg, error=True)

            run_async(_work, _ok, _err)

        self._prepare_and_then(_launch)

    def _stop_edit(self):
        self.win.workflows.stop("auto-edit")
        self.win.toast("Đã gửi lệnh dừng Auto Edit.")

    def _poll_cli(self):
        st = self.win.workflows.status("auto-edit")
        if not st.get("started"):
            return
        log = st.get("log") or ""
        if log and log != self.terminal.toPlainText():
            self.terminal.setPlainText(log)
            bar = self.terminal.verticalScrollBar()
            bar.setValue(bar.maximum())
        if st.get("running"):
            prog = st.get("progress") or {}
            pct = max(35, min(96, int(prog.get("percent") or 50)))
            self.progress.setValue(pct)
            self.stop_btn.setEnabled(True)
        elif self.stop_btn.isEnabled():
            self.stop_btn.setEnabled(False)
            self.ai_edit_btn.setEnabled(True)
            self.fast_edit_btn.setEnabled(True)
            if st.get("code") == 0:
                self.progress.setValue(100)
                self.status_pill.set("✓ Hoàn tất Auto Edit", "ok")
                if self._manifest and Path(self._manifest["output_abs"]).is_file():
                    self.open_final_btn.show()
                    self.status_lbl.setText(f"Thành phẩm sẵn sàng: {self._manifest['output_abs']}")
            else:
                self.status_pill.set(f"✕ Lỗi (mã {st.get('code')})", "danger")

    def _open_final(self):
        if self._manifest and Path(self._manifest["output_abs"]).is_file():
            open_file_os(Path(self._manifest["output_abs"]))

    def _open_out_dir(self):
        open_folder_os(self.win.workflows.home / "output" / "auto-edit")
