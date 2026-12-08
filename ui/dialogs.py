"""Hộp thoại chỉnh sửa Ngách quảng bá, Thương hiệu và Xem nhanh file kết quả."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from core.showcase import ACCENTS, ShowcaseStore
from .widgets import BannerVisual, make_button


class NicheEditorDialog(QDialog):
    """Form thêm / sửa nội dung quảng bá cho một ngách hoặc sản phẩm mới."""

    def __init__(self, showcase: ShowcaseStore, workflows: list[dict], niche: dict | None = None, parent=None):
        super().__init__(parent)
        self.showcase = showcase
        self.niche = dict(niche) if niche else None
        self.setWindowTitle("Chỉnh sửa ngách quảng bá" if niche else "Thêm ngách quảng bá mới")
        self.resize(680, 740)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(14)

        head = QLabel("Tùy chỉnh nội dung quảng bá hiển thị ngay trên màn hình chính")
        head.setObjectName("sectionTitle")
        root.addWidget(head)

        # Xem trước trực quan banner
        self.preview = BannerVisual(
            accent=(niche or {}).get("accent", "emerald"),
            title=(niche or {}).get("name", "Ngách mới của bạn"),
            subtitle=(niche or {}).get("category", "Sản phẩm"),
            cli_hint=f"python cli.py run {(niche or {}).get('id') or 'ngach-moi'}",
            image_path=(niche or {}).get("image_path", ""),
            hero=False,
        )
        self.preview.setFixedHeight(112)
        root.addWidget(self.preview)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        form = QFormLayout(inner)
        form.setContentsMargins(4, 4, 12, 4)
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)

        self.name_in = QLineEdit((niche or {}).get("name", ""))
        self.name_in.setPlaceholderText("Ví dụ: Video Review Mỹ Phẩm AI")
        self.badge_in = QLineEdit((niche or {}).get("badge", "NGÁCH MỚI · NỔI BẬT"))
        self.category_in = QLineEdit((niche or {}).get("category", "Sản phẩm"))
        self.headline_in = QLineEdit((niche or {}).get("headline", ""))
        self.headline_in.setPlaceholderText("Câu tiêu đề bán hàng / quảng bá nổi bật nhất...")
        self.desc_in = QPlainTextEdit((niche or {}).get("description", ""))
        self.desc_in.setFixedHeight(74)
        self.desc_in.setPlaceholderText("Mô tả ngắn gọn giá trị sản phẩm / ngách mới này...")
        self.highlights_in = QPlainTextEdit("\n".join((niche or {}).get("highlights") or []))
        self.highlights_in.setFixedHeight(82)
        self.highlights_in.setPlaceholderText("Mỗi dòng 1 điểm nổi bật (tối đa 5 dòng)...")
        self.metric_in = QLineEdit((niche or {}).get("metric", ""))
        self.metric_in.setPlaceholderText("Ví dụ: Tiết kiệm 80% thời gian dựng kịch bản")
        self.cta_in = QLineEdit((niche or {}).get("cta", "Chạy CLI ngách này"))

        self.accent_box = QComboBox()
        for key, info in ACCENTS.items():
            self.accent_box.addItem(f"{info['name']} ({key})", key)
        cur_accent = (niche or {}).get("accent", "emerald")
        idx = self.accent_box.findData(cur_accent)
        if idx >= 0:
            self.accent_box.setCurrentIndex(idx)

        self.workflow_box = QComboBox()
        for w in workflows:
            self.workflow_box.addItem(f"{w['name']} ({w['slug']})", w["slug"])
        cur_wf = (niche or {}).get("workflow_slug", "product-promo")
        widx = self.workflow_box.findData(cur_wf)
        if widx >= 0:
            self.workflow_box.setCurrentIndex(widx)

        self.image_path = (niche or {}).get("image_path", "")
        img_row = QHBoxLayout()
        self.img_label = QLabel(Path(self.image_path).name if self.image_path else "Dùng đồ họa tự vẽ theo màu nhấn")
        self.img_label.setObjectName("small")
        pick_img = make_button("Chọn ảnh banner", self._pick_image)
        clear_img = make_button("Bỏ ảnh", self._clear_image, "ghost")
        img_row.addWidget(self.img_label, 1)
        img_row.addWidget(pick_img)
        img_row.addWidget(clear_img)

        self.prompt_in = QPlainTextEdit((niche or {}).get("sample_prompt", ""))
        self.prompt_in.setFixedHeight(92)
        self.prompt_in.setPlaceholderText("Prompt / mô tả sản phẩm mẫu sẽ tự điền khi bấm Chạy CLI ngách này...")

        self.featured_cb = QCheckBox("Ghim lên vị trí Hero chính (hiển thị nổi bật nhất trên màn hình chính)")
        self.featured_cb.setChecked(bool((niche or {}).get("featured", False)))

        form.addRow("Tên ngách / sản phẩm *", self.name_in)
        form.addRow("Nhãn nổi bật", self.badge_in)
        form.addRow("Danh mục", self.category_in)
        form.addRow("Tiêu đề quảng bá", self.headline_in)
        form.addRow("Mô tả ngắn", self.desc_in)
        form.addRow("Điểm nổi bật (mỗi dòng 1 ý)", self.highlights_in)
        form.addRow("Con số / Cam kết", self.metric_in)
        form.addRow("Chữ nút hành động (CTA)", self.cta_in)
        form.addRow("Màu nhấn", self.accent_box)
        form.addRow("Ảnh banner (tùy chọn)", img_row)
        form.addRow("Workflow CLI gắn kèm", self.workflow_box)
        form.addRow("Prompt chạy thử CLI", self.prompt_in)
        form.addRow("", self.featured_cb)

        scroll.setWidget(inner)
        root.addWidget(scroll, 1)

        btns = QHBoxLayout()
        btns.addStretch(1)
        btns.addWidget(make_button("Hủy", self.reject))
        btns.addWidget(make_button("Lưu ngách quảng bá", self._submit, "primary"))
        root.addLayout(btns)

        self.name_in.textChanged.connect(self._update_preview)
        self.category_in.textChanged.connect(self._update_preview)
        self.accent_box.currentIndexChanged.connect(self._update_preview)

        self.result_payload: dict | None = None

    def _update_preview(self):
        accent = self.accent_box.currentData() or "emerald"
        title = self.name_in.text().strip() or "Ngách mới"
        cat = self.category_in.text().strip() or "Sản phẩm"
        nid = (self.niche or {}).get("id") or "ngach-moi"
        self.preview.update_content(accent, title, cat, f"python cli.py run {nid}", self.image_path)

    def _pick_image(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Chọn ảnh banner quảng bá", "", "Ảnh (*.png *.jpg *.jpeg *.webp *.bmp)"
        )
        if not path:
            return
        try:
            saved = self.showcase.import_banner_image(path, self.name_in.text() or "banner")
        except ValueError:
            return
        self.image_path = saved
        self.img_label.setText(Path(saved).name)
        self._update_preview()

    def _clear_image(self):
        self.image_path = ""
        self.img_label.setText("Dùng đồ họa tự vẽ theo màu nhấn")
        self._update_preview()

    def _submit(self):
        name = self.name_in.text().strip()
        if not name:
            self.name_in.setFocus()
            return
        self.result_payload = {
            "id": (self.niche or {}).get("id", ""),
            "name": name,
            "badge": self.badge_in.text().strip() or "NGÁCH MỚI",
            "category": self.category_in.text().strip() or "Sản phẩm",
            "headline": self.headline_in.text().strip() or name,
            "description": self.desc_in.toPlainText().strip(),
            "highlights": self.highlights_in.toPlainText().strip(),
            "metric": self.metric_in.text().strip(),
            "cta": self.cta_in.text().strip() or "Chạy CLI ngay",
            "accent": self.accent_box.currentData() or "emerald",
            "image_path": self.image_path,
            "workflow_slug": self.workflow_box.currentData() or "product-promo",
            "sample_prompt": self.prompt_in.toPlainText().strip(),
            "featured": self.featured_cb.isChecked(),
        }
        self.accept()


class BrandEditorDialog(QDialog):
    """Chỉnh sửa tên thương hiệu, slogan và thanh thông báo quảng bá trên giao diện chính."""

    def __init__(self, brand: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Tùy chỉnh Thương hiệu & Thanh quảng bá")
        self.resize(520, 340)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(14)

        title = QLabel("Thương hiệu hiển thị trên thanh điều hướng & trang Quảng bá")
        title.setObjectName("sectionTitle")
        lay.addWidget(title)

        form = QFormLayout()
        form.setSpacing(10)
        self.name_in = QLineEdit(brand.get("name", ""))
        self.sub_in = QLineEdit(brand.get("subtitle", ""))
        self.announce_in = QLineEdit(brand.get("announcement", ""))
        self.contact_in = QLineEdit(brand.get("promo_contact", ""))
        self.url_in = QLineEdit(brand.get("promo_url", ""))
        self.url_in.setPlaceholderText("https://... (tùy chọn — mở khi bấm nút liên hệ)")

        form.addRow("Tên thương hiệu", self.name_in)
        form.addRow("Dòng phụ (Subtitle)", self.sub_in)
        form.addRow("Thanh thông báo đầu trang", self.announce_in)
        form.addRow("Chữ nút liên hệ / quảng bá", self.contact_in)
        form.addRow("Link đích (tùy chọn)", self.url_in)
        lay.addLayout(form)
        lay.addStretch(1)

        btns = QHBoxLayout()
        btns.addStretch(1)
        btns.addWidget(make_button("Hủy", self.reject))
        btns.addWidget(make_button("Lưu thương hiệu", self._submit, "primary"))
        lay.addLayout(btns)
        self.result_payload: dict | None = None

    def _submit(self):
        self.result_payload = {
            "name": self.name_in.text().strip() or "HanaFlow",
            "subtitle": self.sub_in.text().strip() or "AI NICHE STUDIO & CLI",
            "announcement": self.announce_in.text().strip(),
            "promo_contact": self.contact_in.text().strip(),
            "promo_url": self.url_in.text().strip(),
        }
        self.accept()


class FilePreviewDialog(QDialog):
    """Xem nhanh và sao chép nội dung file kết quả (.md, .json, .txt) do CLI tạo ra."""

    def __init__(self, file_path: Path, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Xem kết quả — {file_path.name}")
        self.resize(740, 560)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)

        head = QLabel(str(file_path))
        head.setObjectName("small")
        head.setWordWrap(True)
        lay.addWidget(head)

        text = ""
        try:
            text = file_path.read_text(encoding="utf-8", errors="replace")
        except OSError as err:
            text = f"Không đọc được file: {err}"

        editor = QPlainTextEdit(text)
        editor.setReadOnly(True)
        lay.addWidget(editor, 1)

        btns = QHBoxLayout()
        copy_btn = make_button("Sao chép toàn bộ", lambda: QGuiApplication.clipboard().setText(text))
        close_btn = make_button("Đóng", self.accept, "primary")
        btns.addWidget(copy_btn)
        btns.addStretch(1)
        btns.addWidget(close_btn)
        lay.addLayout(btns)
