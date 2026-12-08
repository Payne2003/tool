"""Thành phần UI dùng chung: Pill, Toast, BannerVisual (vẽ ảnh hoặc đồ họa quảng bá sắc nét), AsyncTask."""
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QWidget

from core.showcase import ACCENTS


class Pill(QLabel):
    def __init__(self, text: str = "", kind: str = "muted", parent=None):
        super().__init__(text, parent)
        self.setObjectName("pill")
        self.setProperty("kind", kind)
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)

    def set(self, text: str, kind: str | None = None):
        self.setText(text)
        if kind is not None and self.property("kind") != kind:
            self.setProperty("kind", kind)
            self.style().unpolish(self)
            self.style().polish(self)


class Toast(QLabel):
    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("toast")
        self.setAlignment(Qt.AlignCenter)
        self.hide()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def show_message(self, message: str, error: bool = False, duration: int = 3200):
        self.setText(str(message))
        self.setProperty("error", bool(error))
        self.style().unpolish(self)
        self.style().polish(self)
        self.adjustSize()
        parent = self.parentWidget()
        if parent:
            w = min(max(self.sizeHint().width() + 28, 200), parent.width() - 48)
            h = self.sizeHint().height()
            self.resize(w, h)
            self.move((parent.width() - w) // 2, parent.height() - h - 24)
        self.raise_()
        self.show()
        self._timer.start(duration)


class BannerVisual(QWidget):
    """Khung hình quảng bá ngách: hiển thị ảnh banner tự chọn hoặc đồ họa sản phẩm hiện đại tự vẽ."""

    def __init__(
        self,
        accent: str = "emerald",
        title: str = "",
        subtitle: str = "",
        cli_hint: str = "",
        image_path: str = "",
        hero: bool = False,
        parent=None,
    ):
        super().__init__(parent)
        self._accent = accent if accent in ACCENTS else "emerald"
        self._title = title
        self._subtitle = subtitle
        self._cli_hint = cli_hint
        self._image_path = image_path
        self._hero = hero
        self._pixmap: QPixmap | None = None
        self._load_pixmap()
        self.setMinimumHeight(250 if hero else 112)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding if hero else QSizePolicy.Fixed)

    def update_content(self, accent: str, title: str, subtitle: str, cli_hint: str, image_path: str = ""):
        self._accent = accent if accent in ACCENTS else "emerald"
        self._title = title
        self._subtitle = subtitle
        self._cli_hint = cli_hint
        self._image_path = image_path
        self._load_pixmap()
        self.update()

    def _load_pixmap(self):
        self._pixmap = None
        if self._image_path and Path(self._image_path).is_file():
            pm = QPixmap(self._image_path)
            if not pm.isNull():
                self._pixmap = pm

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect())
        radius = 16.0 if self._hero else 12.0
        clip = QPainterPath()
        clip.addRoundedRect(rect, radius, radius)
        p.setClipPath(clip)

        spec = ACCENTS.get(self._accent, ACCENTS["emerald"])
        c_main = QColor(spec["hex"])
        c_dark = QColor(spec["dark"])

        if self._pixmap is not None:
            scaled = self._pixmap.scaled(
                self.size(),
                Qt.KeepAspectRatioByExpanding,
                Qt.SmoothTransformation,
            )
            x = (scaled.width() - self.width()) // 2
            y = (scaled.height() - self.height()) // 2
            p.drawPixmap(0, 0, scaled, x, y, self.width(), self.height())
            # Lớp phủ tối nhẹ phía dưới để chữ nổi rõ
            overlay = QLinearGradient(0, rect.height() * 0.45, 0, rect.height())
            overlay.setColorAt(0.0, QColor(0, 0, 0, 0))
            overlay.setColorAt(1.0, QColor(8, 12, 18, 195))
            p.fillRect(rect, overlay)
        else:
            grad = QLinearGradient(0, 0, rect.width(), rect.height())
            grad.setColorAt(0.0, c_dark)
            grad.setColorAt(0.55, c_main)
            grad.setColorAt(1.0, c_dark.darker(130))
            p.fillRect(rect, grad)

            # Lưới chấm hình học nhẹ nhàng
            p.setPen(QPen(QColor(255, 255, 255, 22), 1))
            step = 26 if self._hero else 22
            for gx in range(step, int(rect.width()), step):
                p.drawLine(gx, 0, gx, int(rect.height()))
            for gy in range(step, int(rect.height()), step):
                p.drawLine(0, gy, int(rect.width()), gy)

            # Vòng sáng trang trí
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 28))
            orb_r = rect.height() * (0.48 if self._hero else 0.55)
            p.drawEllipse(QPointF(rect.width() * 0.86, rect.height() * 0.22), orb_r, orb_r)
            p.setBrush(QColor(255, 255, 255, 16))
            p.drawEllipse(QPointF(rect.width() * 0.14, rect.height() * 0.9), orb_r * 0.7, orb_r * 0.7)

        # Nhãn danh mục nhỏ góc trên trái
        pad = 18 if self._hero else 12
        if self._subtitle:
            tag_font = QFont("Segoe UI", 9 if self._hero else 8, QFont.Bold)
            p.setFont(tag_font)
            fm = p.fontMetrics()
            tw = fm.horizontalAdvance(self._subtitle.upper()) + 18
            th = 22 if self._hero else 20
            tag_rect = QRectF(pad, pad, min(tw, rect.width() - pad * 2), th)
            p.setBrush(QColor(0, 0, 0, 95))
            p.setPen(QPen(QColor(255, 255, 255, 65), 1))
            p.drawRoundedRect(tag_rect, 10, 10)
            p.setPen(QColor("#FFFFFF"))
            p.drawText(tag_rect, Qt.AlignCenter, self._subtitle.upper())

        # Khung mô phỏng lệnh CLI đẹp mắt (nhấn mạnh chạy được CLI)
        if self._hero:
            # Tiêu đề trực quan ở giữa dưới
            p.setPen(QColor("#FFFFFF"))
            title_font = QFont("Segoe UI", 13, QFont.Bold)
            p.setFont(title_font)
            p.drawText(
                QRectF(pad, rect.height() - 96, rect.width() - pad * 2, 34),
                Qt.AlignLeft | Qt.AlignVCenter,
                self._title,
            )
            # Hộp lệnh CLI nhỏ góc dưới
            cli_rect = QRectF(pad, rect.height() - 56, rect.width() - pad * 2, 38)
            p.setBrush(QColor(10, 15, 20, 215))
            p.setPen(QPen(QColor(255, 255, 255, 45), 1))
            p.drawRoundedRect(cli_rect, 10, 10)
            mono = QFont("Consolas", 10)
            p.setFont(mono)
            p.setPen(QColor("#6EE7B7"))
            cli_text = f"$ {self._cli_hint}" if self._cli_hint else "$ hanaflow run"
            p.drawText(cli_rect.adjusted(12, 0, -12, 0), Qt.AlignLeft | Qt.AlignVCenter, cli_text)
        else:
            if self._cli_hint:
                cli_rect = QRectF(pad, rect.height() - 34, rect.width() - pad * 2, 24)
                p.setBrush(QColor(10, 15, 20, 175))
                p.setPen(Qt.NoPen)
                p.drawRoundedRect(cli_rect, 7, 7)
                p.setFont(QFont("Consolas", 9))
                p.setPen(QColor("#A7F3D0"))
                p.drawText(cli_rect.adjusted(9, 0, -9, 0), Qt.AlignLeft | Qt.AlignVCenter, f"$ {self._cli_hint}")


def make_button(text: str, slot=None, kind: str = "", icon_obj=None) -> QPushButton:
    btn = QPushButton(str(text).replace("&", "&&"))
    if kind:
        btn.setObjectName(kind)
    if icon_obj is not None:
        btn.setIcon(icon_obj)
    btn.setCursor(Qt.PointingHandCursor)
    if slot is not None:
        btn.clicked.connect(slot)
    return btn


def hbox(*widgets, spacing: int = 8, stretch_end: bool = True) -> QWidget:
    w = QWidget()
    w.setObjectName("transparentBox")
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(spacing)
    for item in widgets:
        if item is None:
            lay.addStretch(1)
        else:
            lay.addWidget(item)
    if stretch_end:
        lay.addStretch(1)
    return w


class AsyncTask(QThread):
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self._fn = fn

    def run(self):
        try:
            result = self._fn()
            self.succeeded.emit(result)
        except Exception as err:
            self.failed.emit(str(err))


_ACTIVE_TASKS: set[AsyncTask] = set()


def run_async(fn, on_ok=None, on_err=None, *, on_done=None, on_error=None):
    ok_cb = on_ok or on_done
    err_cb = on_err or on_error
    task = AsyncTask(fn)
    _ACTIVE_TASKS.add(task)

    def _cleanup():
        _ACTIVE_TASKS.discard(task)
        task.deleteLater()

    if ok_cb:
        task.succeeded.connect(ok_cb)
    if err_cb:
        task.failed.connect(err_cb)
    task.finished.connect(_cleanup)
    task.start()
    return task


def wait_all_tasks(timeout_ms: int = 3000):
    for task in list(_ACTIVE_TASKS):
        if task.isRunning():
            task.wait(timeout_ms)

