"""Trang Xưởng Làm Phim AI: bố cục danh sách dự án bên trái + lưới Storyboard 3 cột có ảnh xem trước video thật,
nhập SRT/JSON, tạo phim bằng AI Agent CLI (Claude Code / Codex), tạo clip hàng loạt & ghép thành phim."""
from __future__ import annotations

import webbrowser
from pathlib import Path

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core import agent_cli, film_studio
from core.workflows import WorkflowError
from .. import icons, theme
from ..widgets import Pill, make_button, run_async
from .batch_video import open_file_os
from .runner import open_folder_os

CARD_PALETTES = [
    ("#0F766E", "#064E3B"),
    ("#0369A1", "#0C4A6E"),
    ("#B45309", "#78350F"),
    ("#BE123C", "#881337"),
    ("#4338CA", "#312E81"),
    ("#0D9488", "#134E4A"),
]


class SceneThumbWidget(QWidget):
    """Khung xem trước 16:9 của từng cảnh: hiển thị ảnh thật trích từ file MP4 hoặc khung storyboard tinh gọn."""

    clicked = Signal()

    def __init__(self, scene: dict, aspect: str = "16:9", parent=None):
        super().__init__(parent)
        self.scene = scene
        self.aspect = aspect
        self._pixmap: QPixmap | None = None
        self.setFixedHeight(162)
        self.setCursor(Qt.PointingHandCursor)
        thumb = scene.get("thumb_path") or ""
        if thumb and Path(thumb).is_file():
            pm = QPixmap(thumb)
            if not pm.isNull():
                self._pixmap = pm

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect())
        path = QPainterPath()
        path.addRoundedRect(rect, 11, 11)
        p.setClipPath(path)

        idx = int(self.scene.get("index") or 1)
        has_clip = bool(self.scene.get("clip_path") and Path(self.scene["clip_path"]).is_file())

        if self._pixmap is not None:
            scaled = self._pixmap.scaled(self.size(), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            x = (scaled.width() - self.width()) // 2
            y = (scaled.height() - self.height()) // 2
            p.drawPixmap(0, 0, scaled, x, y, self.width(), self.height())
            vignette = QLinearGradient(0, 0, 0, rect.height())
            vignette.setColorAt(0.0, QColor(0, 0, 0, 75))
            vignette.setColorAt(0.45, QColor(0, 0, 0, 0))
            vignette.setColorAt(1.0, QColor(0, 0, 0, 125))
            p.fillRect(rect, vignette)
        else:
            c1, c2 = CARD_PALETTES[(idx - 1) % len(CARD_PALETTES)]
            grad = QLinearGradient(0, 0, rect.width(), rect.height())
            grad.setColorAt(0.0, QColor(c1))
            grad.setColorAt(1.0, QColor(c2))
            p.fillRect(rect, grad)
            p.setPen(QPen(QColor(255, 255, 255, 22), 1))
            for gx in range(28, int(rect.width()), 28):
                p.drawLine(gx, 0, gx, int(rect.height()))
            for gy in range(28, int(rect.height()), 28):
                p.drawLine(0, gy, int(rect.width()), gy)
            p.setPen(QColor(255, 255, 255, 220))
            p.setFont(QFont("Segoe UI", 12, QFont.Bold))
            p.drawText(rect.adjusted(14, 0, -14, 0), Qt.AlignCenter, f"CẢNH #{idx:02d}")
            p.setPen(QColor(255, 255, 255, 165))
            p.setFont(QFont("Segoe UI", 9))
            status_txt = "Đang render clip…" if self.scene.get("status") == "rendering" else "Chưa tạo clip · Bấm Tạo clip"
            p.drawText(rect.adjusted(14, 38, -14, 0), Qt.AlignCenter, status_txt)

        # Góc trên trái: Timecode (0:00.0 · 5.5s)
        tc = f"{film_studio.fmt_tc(self.scene.get('start', 0))} · {float(self.scene.get('duration', 5)):.1f}s"
        p.setFont(QFont("Consolas", 9, QFont.Bold))
        fm = p.fontMetrics()
        tw = fm.horizontalAdvance(tc) + 16
        tc_rect = QRectF(10, 10, tw, 22)
        p.setBrush(QColor(8, 12, 18, 185))
        p.setPen(QPen(QColor(255, 255, 255, 40), 1))
        p.drawRoundedRect(tc_rect, 7, 7)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(tc_rect, Qt.AlignCenter, tc)

        # Góc dưới phải: Huy hiệu ▸ clip
        badge_txt = "▸ clip" if has_clip else ("⟳ tạo..." if self.scene.get("status") == "rendering" else "+ tạo clip")
        bw = fm.horizontalAdvance(badge_txt) + 18
        b_rect = QRectF(rect.width() - bw - 10, rect.height() - 32, bw, 22)
        p.setBrush(QColor(13, 148, 136, 225) if has_clip else QColor(12, 18, 26, 195))
        p.setPen(QPen(QColor(255, 255, 255, 55), 1))
        p.drawRoundedRect(b_rect, 7, 7)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(b_rect, Qt.AlignCenter, badge_txt)


class NewFilmDialog(QDialog):
    """Tạo dự án phim mới từ Mẫu Ngách hoặc Ý tưởng — chạy AI Agent CLI hoặc tạo bản nháp nhanh."""

    def __init__(self, niches: list[dict], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Tạo dự án Xưởng Làm Phim AI")
        self.resize(560, 480)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)

        head = QLabel("Khởi tạo bộ phim mới (Kịch bản → Khóa Nhân vật → Storyboard 3 cột)")
        head.setObjectName("sectionTitle")
        lay.addWidget(head)

        form = QFormLayout()
        form.setSpacing(10)

        self.niche_box = QComboBox()
        self.niche_box.addItem("— Tự nhập ý tưởng mới —", "")
        for n in niches:
            self.niche_box.addItem(f"{n['name']} ({n['category']})", n)
        self.niche_box.currentIndexChanged.connect(self._apply_niche)

        self.title_in = QLineEdit()
        self.title_in.setPlaceholderText("Ví dụ: Hành trình 1 ngày của người cổ đại / Review máy pha cà phê")

        self.topic_in = QPlainTextEdit()
        self.topic_in.setFixedHeight(96)
        self.topic_in.setPlaceholderText("Nhập ý tưởng câu chuyện, chủ đề sản phẩm hoặc dàn ý ngắn...")

        self.style_box = QComboBox()
        for st in film_studio.STYLES:
            self.style_box.addItem(st)

        row_opt = QHBoxLayout()
        self.scenes_spin = QSpinBox()
        self.scenes_spin.setRange(2, 30)
        self.scenes_spin.setValue(6)
        self.scenes_spin.setSuffix(" cảnh")
        self.aspect_box = QComboBox()
        for a in ("16:9", "9:16", "1:1"):
            self.aspect_box.addItem(a, a)
        self.engine_box = QComboBox()
        self.engine_box.addItem("CLI: Tự động", "auto")
        self.engine_box.addItem("Claude Code CLI", "claude")
        self.engine_box.addItem("Codex CLI", "codex")
        row_opt.addWidget(self.scenes_spin)
        row_opt.addWidget(self.aspect_box)
        row_opt.addWidget(self.engine_box, 1)

        form.addRow("Lấy từ Mẫu Ngách", self.niche_box)
        form.addRow("Tên dự án phim *", self.title_in)
        form.addRow("Ý tưởng / Kịch bản gốc *", self.topic_in)
        form.addRow("Phong cách hình ảnh", self.style_box)
        form.addRow("Cấu hình", row_opt)
        lay.addLayout(form)
        lay.addStretch(1)

        btns = QHBoxLayout()
        btns.addWidget(make_button("Tạo bản nháp nhanh (Offline)", lambda: self._finish("draft")))
        btns.addStretch(1)
        btns.addWidget(make_button("Hủy", self.reject, "ghost"))
        btns.addWidget(make_button("✦ Chạy AI Agent CLI tạo phim", lambda: self._finish("cli"), "primary"))
        lay.addLayout(btns)
        self.payload: dict | None = None

    def _apply_niche(self):
        data = self.niche_box.currentData()
        if isinstance(data, dict):
            self.title_in.setText(data.get("name", ""))
            self.topic_in.setPlainText(data.get("sample_prompt") or data.get("description") or "")

    def _finish(self, mode: str):
        title = self.title_in.text().strip()
        topic = self.topic_in.toPlainText().strip()
        if not title and not topic:
            self.title_in.setFocus()
            return
        self.payload = {
            "mode": mode,
            "title": title or topic[:55],
            "topic": topic or title,
            "num_scenes": self.scenes_spin.value(),
            "aspect": self.aspect_box.currentData() or "16:9",
            "style": self.style_box.currentText(),
            "engine": self.engine_box.currentData() or "auto",
        }
        self.accept()


class SceneEditorDialog(QDialog):
    """Chỉnh sửa nội dung 1 cảnh (Nhân vật, Thời lượng, Lời dẫn, Image Prompt, Video Prompt)."""

    def __init__(self, scene: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Chỉnh sửa Cảnh #{scene.get('index', 1)}")
        self.resize(620, 520)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(10)

        form = QFormLayout()
        form.setSpacing(10)
        self.char_in = QLineEdit(scene.get("character", ""))
        self.dur_spin = QSpinBox()
        self.dur_spin.setRange(2, 30)
        self.dur_spin.setValue(int(round(float(scene.get("duration") or 5))))
        self.dur_spin.setSuffix(" giây")
        self.narr_in = QPlainTextEdit(scene.get("narration_vi", ""))
        self.narr_in.setFixedHeight(78)
        self.img_in = QPlainTextEdit(scene.get("image_prompt", ""))
        self.img_in.setFixedHeight(96)
        self.vid_in = QPlainTextEdit(scene.get("video_prompt", ""))
        self.vid_in.setFixedHeight(96)

        form.addRow("Nhân vật / Khóa ngoại hình", self.char_in)
        form.addRow("Thời lượng cảnh", self.dur_spin)
        form.addRow("Lời dẫn / Kịch bản", self.narr_in)
        form.addRow("Image Prompt (Ảnh khung)", self.img_in)
        form.addRow("Video Motion Prompt", self.vid_in)
        lay.addLayout(form)

        btns = QHBoxLayout()
        btns.addStretch(1)
        btns.addWidget(make_button("Hủy", self.reject))
        btns.addWidget(make_button("Lưu cảnh", self._save, "primary"))
        lay.addLayout(btns)
        self.updates: dict | None = None

    def _save(self):
        self.updates = {
            "character": self.char_in.text().strip(),
            "duration": float(self.dur_spin.value()),
            "narration_vi": self.narr_in.toPlainText().strip(),
            "image_prompt": self.img_in.toPlainText().strip(),
            "video_prompt": self.vid_in.toPlainText().strip(),
        }
        self.accept()


class GitHubStudiosDialog(QDialog):
    """Bảng xếp hạng các Xưởng làm phim AI mã nguồn mở nhiều sao nhất GitHub theo ngôn ngữ + cài 1 chạm cho CLI."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Kho Xưởng Làm Phim Mã Nguồn Mở Nhiều Sao Nhất GitHub")
        self.resize(780, 560)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)

        t = QLabel("Top Xưởng Làm Phim AI Nhiều Sao Nhất GitHub Theo Từng Ngôn Ngữ")
        t.setObjectName("sectionTitle")
        sub = QLabel(
            "HanaFlow đã tích hợp sẵn luồng Visual Lock + Storyboard học hỏi từ zenstory-ai/drama-skills (5.5k★ MIT) "
            "& MoneyPrinterTurbo (148k★). Bạn có thể cài thêm gói skill trực tiếp vào Claude Code / Codex."
        )
        sub.setObjectName("muted")
        sub.setWordWrap(True)
        lay.addWidget(t)
        lay.addWidget(sub)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        inner = QWidget()
        inner.setObjectName("transparentBox")
        il = QVBoxLayout(inner)
        il.setSpacing(10)

        for item in film_studio.GITHUB_FILM_STUDIOS:
            card = QFrame()
            card.setObjectName("subCard")
            cl = QHBoxLayout(card)
            cl.setContentsMargins(14, 12, 14, 12)
            cl.setSpacing(12)

            left = QVBoxLayout()
            left.setSpacing(4)
            top = QHBoxLayout()
            name = QLabel(item["repo"])
            name.setObjectName("cardTitle")
            top.addWidget(name)
            top.addWidget(Pill(item["language"], "info"))
            top.addWidget(Pill(item["stars"], "ok"))
            top.addStretch(1)
            left.addLayout(top)

            desc = QLabel(item["role"])
            desc.setObjectName("muted")
            desc.setWordWrap(True)
            left.addWidget(desc)
            cl.addLayout(left, 1)

            if item["cli_install"]:
                cl.addWidget(
                    make_button(
                        "Cài CLI Skills",
                        lambda _=False, cmd=item["cli_install"]: self._install_cli_pack(cmd),
                        "primary",
                    )
                )
            cl.addWidget(make_button("Mở GitHub", lambda _=False, u=item["url"]: webbrowser.open(u)))
            il.addWidget(card)
        il.addStretch(1)
        scroll.setWidget(inner)
        lay.addWidget(scroll, 1)

        btns = QHBoxLayout()
        btns.addStretch(1)
        btns.addWidget(make_button("Đóng", self.accept, "primary"))
        lay.addLayout(btns)

    def _install_cli_pack(self, cmd: str):
        try:
            agent_cli.open_terminal(cmd, "HanaFlow - Cài drama-skills cho CLI")
            QMessageBox.information(self, "Đã mở terminal cài đặt", f"Đang chạy lệnh:\n{cmd}")
        except OSError as err:
            QMessageBox.warning(self, "Không mở được terminal", f"{err}\n\nBạn có thể chạy tay lệnh:\n{cmd}")


class FilmStudioPage(QWidget):
    key = "film_studio"
    title = "Xưởng Phim"

    def __init__(self, main_window):
        super().__init__()
        self.win = main_window
        self._active_project_id = ""
        self._last_snapshot = ""
        self.setObjectName("pageRoot")

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 16, 24, 16)
        root.setSpacing(14)

        # ---- Thanh tiêu đề & hành động nhanh (tựa bố cục studio chuyên nghiệp) ----
        head = QHBoxLayout()
        head.setSpacing(10)
        title_box = QHBoxLayout()
        title_box.setSpacing(12)
        t = QLabel("Xưởng Làm Phim AI")
        t.setObjectName("sectionTitle")
        sub = QLabel("Kịch bản · Khóa nhân vật · Storyboard 3 cột")
        sub.setObjectName("muted")
        title_box.addWidget(t)
        title_box.addWidget(sub)
        head.addLayout(title_box, 1)

        self.new_btn = make_button("✦ Tạo từ mẫu ngách / AI", self._new_project, "primary")
        self.srt_btn = make_button("↑ Nhập SRT / JSON", self._import_srt_or_json)
        self.render_engine_box = QComboBox()
        self.render_engine_box.addItem("FFmpeg nhanh", "ffmpeg")
        self.render_engine_box.addItem("Muse Chrome + Proxy", "muse")
        self.render_engine_box.setToolTip("Chọn bộ máy tạo clip cho các cảnh Storyboard")
        self.render_btn = make_button("▸ Tạo clip hàng loạt", self._render_selected, "primary")
        self.stitch_btn = make_button("Ghép thành phim", self._stitch_movie)
        self.hub_btn = make_button("★ Kho GitHub", self._open_github_hub, "ghost")
        for w in (self.hub_btn, self.srt_btn, self.new_btn, self.render_engine_box, self.render_btn, self.stitch_btn):
            head.addWidget(w)
        root.addLayout(head)

        # ---- Bố cục 2 phần: Trái (Danh sách dự án) | Phải (Lưới 3 cột Storyboard Video) ----
        body = QHBoxLayout()
        body.setSpacing(16)

        # Cột trái: Danh sách dự án phim
        left_panel = QFrame()
        left_panel.setObjectName("panel")
        left_panel.setFixedWidth(252)
        lp = QVBoxLayout(left_panel)
        lp.setContentsMargins(10, 12, 10, 12)
        lp.setSpacing(8)

        lp_head = QHBoxLayout()
        lpt = QLabel("DỰ ÁN PHIM")
        lpt.setObjectName("fieldLabel")
        lp_head.addWidget(lpt)
        lp_head.addStretch(1)
        lp_head.addWidget(make_button("+ Mới", self._new_project, "ghost"))
        lp.addLayout(lp_head)

        proj_scroll = QScrollArea()
        proj_scroll.setWidgetResizable(True)
        proj_scroll.setFrameShape(QFrame.NoFrame)
        proj_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.proj_list_host = QWidget()
        self.proj_list_host.setObjectName("transparentBox")
        self.proj_list_lay = QVBoxLayout(self.proj_list_host)
        self.proj_list_lay.setContentsMargins(0, 0, 0, 0)
        self.proj_list_lay.setSpacing(8)
        self.proj_list_lay.setAlignment(Qt.AlignTop)
        proj_scroll.setWidget(self.proj_list_host)
        lp.addWidget(proj_scroll, 1)

        body.addWidget(left_panel)

        # Cột phải: Lưới 3 cột Storyboard có video thumbnail
        right_scroll = QScrollArea()
        right_scroll.setWidgetResizable(True)
        right_scroll.setFrameShape(QFrame.NoFrame)
        self.grid_host = QWidget()
        self.grid_host.setObjectName("transparentBox")
        self.grid = QGridLayout(self.grid_host)
        self.grid.setContentsMargins(2, 2, 6, 12)
        self.grid.setHorizontalSpacing(14)
        self.grid.setVerticalSpacing(14)
        right_scroll.setWidget(self.grid_host)
        body.addWidget(right_scroll, 1)

        root.addLayout(body, 1)

        self._poll = QTimer(self, interval=1100, timeout=self._poll_updates)
        self._poll.start()
        self.reload()

    def _clear_layout(self, layout):
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
            elif item.layout() is not None:
                self._clear_layout(item.layout())

    def reload(self):
        projects = self.win.film_studio.list_projects()
        if not projects:
            self._active_project_id = ""
        elif not any(p["id"] == self._active_project_id for p in projects):
            self._active_project_id = projects[0]["id"]

        c = theme.palette(self.win.theme_name)

        # Render danh sách dự án bên trái
        self._clear_layout(self.proj_list_lay)
        active_proj = None
        for proj in projects:
            is_active = proj["id"] == self._active_project_id
            if is_active:
                active_proj = proj
            self.proj_list_lay.addWidget(self._build_project_card(proj, is_active, c))

        # Render lưới Storyboard 3 cột bên phải
        self._clear_layout(self.grid)
        if not active_proj:
            empty = QLabel("Chưa có dự án phim nào. Bấm «✦ Tạo từ mẫu ngách / AI» hoặc «↑ Nhập SRT / JSON».")
            empty.setObjectName("muted")
            self.grid.addWidget(empty, 0, 0)
            return

        scenes = active_proj.get("scenes") or []
        for idx, sc in enumerate(scenes):
            card = self._build_scene_card(active_proj, sc, c)
            self.grid.addWidget(card, idx // 3, idx % 3)
        for col in range(3):
            self.grid.setColumnStretch(col, 1)

        self.render_btn.setEnabled(not self.win.film_studio.rendering)
        self.render_btn.setText("⟳ Đang tạo clip…" if self.win.film_studio.rendering else "▸ Tạo clip hàng loạt")
        self._last_snapshot = self._snapshot_key(projects)

    def _snapshot_key(self, projects: list[dict]) -> str:
        return "|".join(
            f"{p['id']}:{len(p.get('scenes') or [])}:{sum(1 for s in p.get('scenes') or [] if s.get('status') == 'done')}:"
            f"{sum(1 for s in p.get('scenes') or [] if s.get('status') == 'rendering')}"
            for p in projects
        ) + f":{self.win.film_studio.rendering}"

    def _poll_updates(self):
        projects = self.win.film_studio.list_projects()
        snap = self._snapshot_key(projects)
        if snap != self._last_snapshot:
            self.reload()

    def _build_project_card(self, proj: dict, active: bool, c: dict) -> QFrame:
        st = self.win.film_studio.project_stats(proj)
        card = QFrame()
        card.setObjectName("projectCard")
        card.setProperty("active", active)
        card.setCursor(Qt.PointingHandCursor)
        card.mousePressEvent = lambda _e, pid=proj["id"]: self._select_project(pid)

        lay = QVBoxLayout(card)
        lay.setContentsMargins(11, 10, 10, 10)
        lay.setSpacing(5)

        top = QHBoxLayout()
        top.setSpacing(6)
        top.addWidget(Pill("Phim", "accent"))
        title = QLabel(proj["title"][:17] + ("…" if len(proj["title"]) > 17 else ""))
        title.setObjectName("cardTitle")
        title.setToolTip(proj["title"])
        top.addWidget(title, 1)
        lay.addLayout(top)

        meta = QLabel(f"{st['count']} cảnh · {st['duration_text']} · {st['clips']}/{st['count']} clip")
        meta.setObjectName("small")
        lay.addWidget(meta)

        bot = QHBoxLayout()
        if st["done"]:
            bot.addWidget(Pill("Hoàn thành", "ok"))
        elif st["clips"] > 0:
            bot.addWidget(Pill(f"Đã tạo {st['clips']}/{st['count']}", "info"))
        else:
            bot.addWidget(Pill("Bản nháp", "muted"))
        bot.addStretch(1)
        if proj.get("final_video") and Path(proj["final_video"]).is_file():
            play_btn = make_button(
                "", lambda _=False, p=proj["final_video"]: open_file_os(Path(p)), "ghost", icons.icon("play", c["accent"], size=13)
            )
            play_btn.setToolTip("Mở phim đã ghép")
            bot.addWidget(play_btn)
        del_btn = make_button(
            "", lambda _=False, p=proj: self._delete_project(p), "ghost", icons.icon("trash", c["muted"], size=13)
        )
        del_btn.setToolTip("Xóa dự án này")
        bot.addWidget(del_btn)
        lay.addLayout(bot)
        return card

    def _build_scene_card(self, proj: dict, sc: dict, c: dict) -> QFrame:
        card = QFrame()
        card.setObjectName("sceneCard")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(11, 11, 11, 12)
        lay.setSpacing(8)

        # 1. Ảnh xem trước 16:9 (khung hình thật trích từ video MP4 hoặc storyboard art)
        thumb = SceneThumbWidget(sc, aspect=proj.get("aspect", "16:9"))
        thumb.clicked.connect(lambda p=proj, s=sc: self._on_thumb_clicked(p, s))
        lay.addWidget(thumb)

        # 2. Thanh công cụ từng cảnh: [x] #1  |  Tạo lại · Sửa · Mở clip
        bar = QHBoxLayout()
        bar.setSpacing(6)
        cb = QCheckBox(f"#{sc['index']}")
        cb.setChecked(bool(sc.get("selected", True)))
        cb.toggled.connect(lambda checked, pid=proj["id"], sid=sc["id"]: self.win.film_studio.update_scene(pid, sid, {"selected": checked}))
        bar.addWidget(cb)
        bar.addStretch(1)

        regen_btn = make_button(
            "", lambda _=False, pid=proj["id"], sid=sc["id"]: self._render_single(pid, sid), "ghost", icons.icon("refresh", c["muted"], size=14)
        )
        regen_btn.setToolTip("Tạo / render lại clip cảnh này")
        edit_btn = make_button(
            "", lambda _=False, pid=proj["id"], s=sc: self._edit_scene(pid, s), "ghost", icons.icon("edit", c["muted"], size=14)
        )
        edit_btn.setToolTip("Chỉnh sửa lời dẫn & prompt cảnh này")
        open_btn = make_button(
            "", lambda _=False, s=sc: self._open_clip(s), "ghost", icons.icon("film", c["accent"] if sc.get("clip_path") else c["muted"], size=14)
        )
        open_btn.setToolTip("Mở file MP4 của cảnh này")
        for b in (regen_btn, edit_btn, open_btn):
            bar.addWidget(b)
        lay.addLayout(bar)

        # 3. Thẻ Nhân vật / Khóa ngoại hình
        char_row = QHBoxLayout()
        char_row.addWidget(Pill(sc.get("character") or f"Cảnh {sc['index']}", "warn"))
        char_row.addStretch(1)
        lay.addLayout(char_row)

        # 4. Lời dẫn tiếng Việt
        narr = QLabel(sc.get("narration_vi") or "")
        narr.setWordWrap(True)
        narr.setMaximumHeight(54)
        lay.addWidget(narr)

        # 5. Hộp Image Prompt (ảnh tĩnh keyframe)
        img_box = QFrame()
        img_box.setObjectName("promptWell")
        il = QVBoxLayout(img_box)
        il.setContentsMargins(9, 7, 9, 7)
        img_txt = sc.get("image_prompt") or ""
        il_lbl = QLabel(img_txt[:135] + ("…" if len(img_txt) > 135 else ""))
        il_lbl.setObjectName("small")
        il_lbl.setWordWrap(True)
        il.addWidget(il_lbl)
        lay.addWidget(img_box)

        # 6. Hộp Video Motion Prompt (chuyển động video)
        vid_box = QFrame()
        vid_box.setObjectName("promptWell")
        vl = QVBoxLayout(vid_box)
        vl.setContentsMargins(9, 7, 9, 7)
        vid_txt = sc.get("video_prompt") or ""
        vl_lbl = QLabel(vid_txt[:135] + ("…" if len(vid_txt) > 135 else ""))
        vl_lbl.setObjectName("small")
        vl_lbl.setWordWrap(True)
        vl.addWidget(vl_lbl)
        lay.addWidget(vid_box)

        return card

    def _select_project(self, project_id: str):
        self._active_project_id = project_id
        self.reload()

    def _on_thumb_clicked(self, proj: dict, sc: dict):
        clip = sc.get("clip_path") or ""
        if clip and Path(clip).is_file():
            open_file_os(Path(clip))
        else:
            self._render_single(proj["id"], sc["id"])

    def _open_clip(self, sc: dict):
        clip = sc.get("clip_path") or ""
        if clip and Path(clip).is_file():
            open_file_os(Path(clip))
        else:
            self.win.toast("Cảnh này chưa có clip MP4. Bấm biểu tượng tạo lại hoặc «▸ Tạo clip hàng loạt».", error=True)

    def _new_project(self):
        dlg = NewFilmDialog(self.win.showcase.list_niches(), self)
        if not dlg.exec() or not dlg.payload:
            return
        p = dlg.payload
        if p["mode"] == "draft":
            proj = self.win.film_studio.create_draft_project(
                p["title"], p["topic"], p["num_scenes"], p["aspect"], p["style"]
            )
            self._active_project_id = proj["id"]
            self.reload()
            self.win.toast(f"Đã tạo dự án nháp «{proj['title']}» ({len(proj['scenes'])} cảnh).")
        else:
            try:
                self.win.film_studio.launch_cli_film_agents(
                    self.win.workflows,
                    p["title"],
                    p["topic"],
                    num_scenes=p["num_scenes"],
                    aspect=p["aspect"],
                    style=p["style"],
                    engine=p["engine"],
                )
                self.win.show_page("runner")
                self.win.toast("Đã khởi chạy AI Agent Xưởng Phim qua CLI! Hoàn tất sẽ tự nạp vào Xưởng Phim.")
            except WorkflowError as err:
                self.win.toast(str(err), error=True)

    def _import_srt_or_json(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Nhập file phụ đề SRT hoặc Storyboard JSON", "", "SRT / JSON (*.srt *.json)"
        )
        if not path:
            return
        try:
            p = Path(path)
            if p.suffix.lower() == ".srt":
                proj = self.win.film_studio.create_from_srt(p)
            else:
                proj = self.win.film_studio.import_storyboard_json(p)
            self._active_project_id = proj["id"]
            self.reload()
            self.win.toast(f"Đã nhập dự án «{proj['title']}» ({len(proj['scenes'])} cảnh).")
        except (ValueError, OSError) as err:
            self.win.toast(str(err), error=True)

    def _edit_scene(self, project_id: str, sc: dict):
        dlg = SceneEditorDialog(sc, self)
        if dlg.exec() and dlg.updates:
            self.win.film_studio.update_scene(project_id, sc["id"], dlg.updates)
            self.reload()
            self.win.toast(f"Đã cập nhật cảnh #{sc['index']}.")

    def _render_single(self, project_id: str, scene_id: str):
        eng = self.render_engine_box.currentData() or "ffmpeg"
        try:
            self.win.film_studio.render_project_clips(project_id, only_scene_ids=[scene_id], engine=eng)
            self.reload()
            self.win.toast("Đang tạo clip bằng Muse Chrome…" if eng == "muse" else "Đang tạo clip & ảnh xem trước cho cảnh đã chọn…")
        except ValueError as err:
            self.win.toast(str(err), error=True)

    def _render_selected(self):
        if not self._active_project_id:
            return
        eng = self.render_engine_box.currentData() or "ffmpeg"
        try:
            self.win.film_studio.render_project_clips(self._active_project_id, engine=eng)
            self.reload()
            self.win.toast("Đang chạy hàng loạt cảnh bằng Muse Chrome + Proxy…" if eng == "muse" else "Đang tạo clip hàng loạt cho toàn bộ cảnh đã chọn…")
        except ValueError as err:
            self.win.toast(str(err), error=True)

    def _stitch_movie(self):
        if not self._active_project_id:
            return
        self.stitch_btn.setEnabled(False)
        self.stitch_btn.setText("Đang ghép phim…")

        def _work():
            return self.win.film_studio.stitch_project(self._active_project_id)

        def _ok(dest: Path):
            self.stitch_btn.setEnabled(True)
            self.stitch_btn.setText("Ghép thành phim")
            self.reload()
            self.win.toast(f"Đã dựng xong phim: {dest.name}")
            open_folder_os(dest.parent)

        def _err(msg: str):
            self.stitch_btn.setEnabled(True)
            self.stitch_btn.setText("Ghép thành phim")
            self.win.toast(msg, error=True)

        run_async(_work, _ok, _err)

    def _delete_project(self, proj: dict):
        reply = QMessageBox.question(
            self,
            "Xóa dự án phim",
            f"Bạn muốn xóa dự án «{proj['title']}»?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            self.win.film_studio.delete_project(proj["id"])
            self.reload()
            self.win.toast(f"Đã xóa dự án «{proj['title']}».")

    def _open_github_hub(self):
        GitHubStudiosDialog(self).exec()
