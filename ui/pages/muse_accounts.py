"""Trang Tài khoản Muse & Proxy riêng cho từng tài khoản:
- Mỗi tài khoản Muse có 1 hồ sơ Chrome riêng + 1 Proxy độc lập (HTTP IP:port:user:pass hoặc http/https/socks5).
- Hỗ trợ thêm lẻ, nhập hàng loạt (email|proxy|mailbox), gán Proxy hàng loạt 1-1, kiểm tra tốc độ Proxy (ms),
  mở Chrome đăng nhập Muse theo đúng Proxy của từng nick và kiểm tra phiên LIVE.
"""
from __future__ import annotations

import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from core.muse_accounts import LOCKED_STATES, MuseAccountError
from core.proxy_bridge import ProxyError
from ..widgets import Pill, make_button, run_async

STATE_LABELS = {
    "new": ("Chưa đăng nhập", "muted"),
    "ready": ("Sẵn sàng", "ok"),
    "busy": ("Đang chạy Chrome", "accent"),
    "authenticating": ("Đang đăng nhập…", "accent"),
    "checking": ("Đang kiểm tra…", "info"),
    "attention": ("Cần kiểm tra", "warn"),
    "limited": ("Hết hạn mức", "warn"),
}

CHAT_CHOICES = [
    ("auto", "Tự động (khuyên dùng)"),
    ("main", "Đoạn chat chính"),
    ("side", "Đoạn chat phụ (nhiều luồng)"),
]


def _fmt_ago(ts: float) -> str:
    if not ts:
        return "chưa kiểm tra"
    s = max(0, int(time.time() - float(ts)))
    if s < 60:
        return "vừa xong"
    if s < 3600:
        return f"{s // 60} phút trước"
    if s < 86400:
        return f"{s // 3600} giờ trước"
    return time.strftime("%d/%m %H:%M", time.localtime(float(ts)))


class AccountEditorDialog(QDialog):
    """Thêm mới hoặc chỉnh sửa 1 tài khoản Muse + gắn Proxy riêng."""

    def __init__(self, parent, account: dict | None = None):
        super().__init__(parent)
        self.account = account
        self.setWindowTitle("Sửa Tài khoản Muse & Proxy" if account else "Thêm Tài khoản Muse & Proxy riêng")
        self.setMinimumWidth(520)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 20)
        lay.setSpacing(12)

        intro = QLabel(
            "Mỗi tài khoản Muse chạy trên <b>1 hồ sơ Chrome riêng</b> và đi qua <b>1 Proxy độc lập</b>. "
            "Hỗ trợ <code>IP:port:user:pass</code>, <code>http://user:pass@host:port</code>, "
            "<code>http://host:port</code> hoặc <code>socks5://host:port</code>."
        )
        intro.setObjectName("small")
        intro.setWordWrap(True)
        lay.addWidget(intro)

        form = QFormLayout()
        form.setSpacing(10)

        self.email_in = QLineEdit(account["email"] if account else "")
        self.email_in.setPlaceholderText("vd: creator01@gmail.com")
        if account:
            self.email_in.setReadOnly(True)
        form.addRow("Email tài khoản Muse:", self.email_in)

        self.label_in = QLineEdit(account.get("label", "") if account else "")
        self.label_in.setPlaceholderText("Tên gợi nhớ (tùy chọn, vd: Nick Mỹ 01)")
        form.addRow("Tên gợi nhớ:", self.label_in)

        self.proxy_in = QLineEdit("")
        if account and account.get("proxy_endpoint"):
            self.proxy_in.setPlaceholderText(f"Đang dùng: {account['proxy_label']} (để trống = giữ nguyên)")
        else:
            self.proxy_in.setPlaceholderText("IP:port:user:pass hoặc http://host:port (để trống = trực tiếp)")
        form.addRow("Proxy riêng cho nick:", self.proxy_in)

        self.clear_proxy_chk = QCheckBox("Gỡ Proxy (chuyển về kết nối trực tiếp)")
        self.clear_proxy_chk.setVisible(bool(account and account.get("proxy_endpoint")))
        form.addRow("", self.clear_proxy_chk)

        self.mailbox_in = QLineEdit(account.get("mailbox", "") if account else "")
        self.mailbox_in.setPlaceholderText("Link hộp thư nhận mã OTP (tùy chọn)")
        form.addRow("Link hộp thư OTP:", self.mailbox_in)

        self.chat_box = QComboBox()
        for val, text in CHAT_CHOICES:
            self.chat_box.addItem(text, val)
        if account:
            self.chat_box.setCurrentIndex(max(0, self.chat_box.findData(account.get("chat_mode", "auto"))))
        form.addRow("Chế độ chat Muse:", self.chat_box)

        self.headless_chk = QCheckBox("Chạy ẩn Chrome khi tạo video (không hiện cửa sổ trình duyệt)")
        self.headless_chk.setChecked(bool(account.get("headless", False)) if account else False)
        form.addRow("", self.headless_chk)

        self.enabled_chk = QCheckBox("Bật tài khoản này để tham gia chạy tạo video hàng loạt")
        self.enabled_chk.setChecked(bool(account.get("enabled", True)) if account else True)
        form.addRow("", self.enabled_chk)

        lay.addLayout(form)

        btns = QHBoxLayout()
        btns.addStretch(1)
        btns.addWidget(make_button("Hủy", self.reject))
        btns.addWidget(make_button("Lưu tài khoản", self.accept, "primary"))
        lay.addLayout(btns)

    def values(self) -> dict:
        return {
            "email": self.email_in.text().strip(),
            "label": self.label_in.text().strip(),
            "proxy": self.proxy_in.text().strip(),
            "clear_proxy": self.clear_proxy_chk.isChecked(),
            "mailbox": self.mailbox_in.text().strip(),
            "chat_mode": self.chat_box.currentData(),
            "headless": self.headless_chk.isChecked(),
            "enabled": self.enabled_chk.isChecked(),
        }


class BulkImportDialog(QDialog):
    """Nhập hàng loạt nhiều tài khoản Muse kèm Proxy riêng (mỗi dòng 1 nick)."""

    def __init__(self, parent, mode: str = "accounts"):
        super().__init__(parent)
        self.mode = mode
        if mode == "proxies":
            self.setWindowTitle("Gán Proxy hàng loạt 1-1 cho tài khoản Muse")
        else:
            self.setWindowTitle("Nhập hàng loạt Tài khoản Muse + Proxy riêng")
        self.setMinimumSize(620, 420)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 20)
        lay.setSpacing(10)

        if mode == "proxies":
            desc = QLabel(
                "Dán danh sách Proxy (mỗi dòng 1 proxy) — hệ thống sẽ gán lần lượt 1-1 cho từng tài khoản Muse:\n"
                "Định dạng hỗ trợ: IP:port:user:pass  |  http://user:pass@host:port  |  http://host:port  |  socks5://host:port"
            )
            ph = "103.22.11.5:8080:user1:pass1\n45.12.90.8:3128:user2:pass2\nsocks5://192.168.1.50:1080"
        else:
            desc = QLabel(
                "Mỗi dòng 1 tài khoản theo dạng:  email|proxy|link_hộp_thư  (có thể bỏ qua proxy hoặc hộp thư):\n"
                "Ví dụ: nick1@gmail.com|103.22.11.5:8080:user1:pass1"
            )
            ph = (
                "nick1@gmail.com|103.22.11.5:8080:user1:pass1\n"
                "nick2@gmail.com|45.12.90.8:3128:user2:pass2|https://mailbox.example/nick2\n"
                "nick3@gmail.com|socks5://192.168.1.50:1080"
            )
        desc.setObjectName("small")
        desc.setWordWrap(True)
        lay.addWidget(desc)

        self.text = QPlainTextEdit()
        self.text.setPlaceholderText(ph)
        lay.addWidget(self.text, 1)

        self.only_empty_chk = QCheckBox("Chỉ gán cho các tài khoản chưa có Proxy")
        self.only_empty_chk.setChecked(True)
        self.only_empty_chk.setVisible(mode == "proxies")
        lay.addWidget(self.only_empty_chk)

        btns = QHBoxLayout()
        btns.addStretch(1)
        btns.addWidget(make_button("Hủy", self.reject))
        btns.addWidget(make_button("Áp dụng ngay", self.accept, "primary"))
        lay.addLayout(btns)


class MuseAccountsPage(QWidget):
    key = "muse"
    title = "Muse & Proxy"

    def __init__(self, main_window):
        super().__init__()
        self.win = main_window
        self._last_sig = None
        self.setObjectName("pageRoot")

        root = QVBoxLayout(self)
        root.setContentsMargins(32, 22, 32, 24)
        root.setSpacing(14)

        # Header
        head = QHBoxLayout()
        lh = QVBoxLayout()
        lh.setSpacing(2)
        t = QLabel("Tài khoản Muse & Proxy riêng")
        t.setObjectName("pageTitle")
        sub = QLabel(
            "Mỗi tài khoản Muse chạy 1 hồ sơ Chrome độc lập + 1 Proxy riêng (HTTP user:pass hoặc SOCKS5) "
            "để tạo video hàng loạt song song không trùng IP."
        )
        sub.setObjectName("muted")
        sub.setWordWrap(True)
        lh.addWidget(t)
        lh.addWidget(sub)
        head.addLayout(lh, 1)

        head.addWidget(make_button("+ Thêm nick & Proxy", self._add_single, "primary"))
        head.addWidget(make_button("Nhập hàng loạt", self._import_bulk))
        head.addWidget(make_button("Gán Proxy 1-1", self._assign_proxies_bulk))
        head.addWidget(make_button("Tạo Video bằng Muse →", self._go_batch_muse))
        root.addLayout(head)

        # KPI + Toolbar lọc
        bar_card = QFrame()
        bar_card.setObjectName("card")
        bl = QHBoxLayout(bar_card)
        bl.setContentsMargins(18, 12, 18, 12)
        bl.setSpacing(10)

        self.p_total = Pill("Tổng: 0 nick", "muted")
        self.p_ready = Pill("Sẵn sàng: 0", "ok")
        self.p_proxy = Pill("Có Proxy: 0", "info")
        self.p_busy = Pill("Đang chạy Chrome: 0", "accent")
        for p in (self.p_total, self.p_ready, self.p_proxy, self.p_busy):
            bl.addWidget(p)

        bl.addStretch(1)
        self.search_in = QLineEdit()
        self.search_in.setPlaceholderText("Tìm email hoặc IP proxy…")
        self.search_in.setFixedWidth(220)
        self.search_in.textChanged.connect(lambda _t: self.refresh(force=True))
        bl.addWidget(self.search_in)
        bl.addWidget(make_button("Test tất cả Proxy", self._check_all_proxies))
        root.addWidget(bar_card)

        # Danh sách tài khoản (scrollable cards)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list_host = QWidget()
        self.list_host.setObjectName("transparentBox")
        self.list_lay = QVBoxLayout(self.list_host)
        self.list_lay.setContentsMargins(0, 0, 4, 0)
        self.list_lay.setSpacing(10)
        self.scroll.setWidget(self.list_host)
        root.addWidget(self.scroll, 1)

        self._poll = QTimer(self, interval=1400, timeout=self.refresh)
        self._poll.start()
        self.refresh(force=True)

    @staticmethod
    def _clear_layout(lay):
        while lay.count():
            item = lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

    def refresh(self, force: bool = False):
        store = self.win.muse_accounts
        accs = store.list_accounts()
        sm = store.summary()
        q = self.search_in.text().strip().lower()
        filtered = [
            a for a in accs
            if not q
            or q in a["email"].lower()
            or q in (a.get("label") or "").lower()
            or q in (a.get("proxy_endpoint") or "").lower()
        ]
        sig = (
            q,
            sm["total"],
            sm["ready"],
            sm["with_proxy"],
            sm["busy"],
            tuple(
                (
                    a["id"],
                    a.get("enabled"),
                    a.get("state"),
                    a.get("health"),
                    a.get("proxy_endpoint"),
                    a.get("proxy_user_masked"),
                    (a.get("proxy_check") or {}).get("state"),
                    (a.get("proxy_check") or {}).get("ms"),
                    a.get("detail"),
                    a.get("jobs_done"),
                    a.get("jobs_failed"),
                )
                for a in filtered
            ),
        )
        if not force and sig == self._last_sig:
            return
        self._last_sig = sig

        self.p_total.setText(f"Tổng: {sm['total']} nick")
        self.p_ready.setText(f"Sẵn sàng: {sm['ready']}")
        self.p_proxy.setText(f"Có Proxy: {sm['with_proxy']}")
        self.p_busy.setText(f"Đang chạy Chrome: {sm['busy']}")

        self._clear_layout(self.list_lay)
        if not filtered:
            empty = QFrame()
            empty.setObjectName("card")
            el = QVBoxLayout(empty)
            el.setContentsMargins(28, 36, 28, 36)
            el.setSpacing(8)
            h = QLabel("Chưa có tài khoản Muse nào" if not accs else "Không tìm thấy tài khoản khớp từ khóa")
            h.setObjectName("cardTitle")
            h.setAlignment(Qt.AlignCenter)
            d = QLabel(
                "Bấm «+ Thêm nick & Proxy» hoặc «Nhập hàng loạt» để thêm tài khoản Muse kèm Proxy riêng cho từng nick.\n"
                "Sau đó bấm «Đăng nhập Chrome» → nhập OTP một lần → quay sang tab Tạo Video chọn Muse AI để chạy hàng loạt."
            )
            d.setObjectName("muted")
            d.setAlignment(Qt.AlignCenter)
            d.setWordWrap(True)
            el.addWidget(h)
            el.addWidget(d)
            self.list_lay.addWidget(empty)
            self.list_lay.addStretch(1)
            return

        for acc in filtered:
            self.list_lay.addWidget(self._build_account_card(acc))
        self.list_lay.addStretch(1)

    def _build_account_card(self, acc: dict) -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(8)

        locked = acc.get("state") in LOCKED_STATES

        # Dòng 1: Email + Nhãn + Trạng thái + Nút hành động chính
        top = QHBoxLayout()
        top.setSpacing(8)

        title_str = acc["email"]
        if acc.get("label"):
            title_str += f"  ·  {acc['label']}"
        title = QLabel(title_str)
        title.setObjectName("cardTitle")
        top.addWidget(title)

        if not acc.get("enabled"):
            top.addWidget(Pill("Đang tắt", "muted"))
        else:
            st_lbl, st_kind = STATE_LABELS.get(acc.get("state", "new"), ("Chưa rõ", "muted"))
            if acc.get("health") == "LIVE" and acc.get("state") == "new":
                st_lbl, st_kind = "Sẵn sàng (LIVE)", "ok"
            top.addWidget(Pill(f"● {st_lbl}", st_kind))

        if acc.get("health") == "LIVE":
            top.addWidget(Pill("Phiên LIVE", "ok"))
        elif acc.get("health") == "LOGIN_REQUIRED":
            top.addWidget(Pill("Cần đăng nhập", "warn"))
        elif acc.get("health") == "NETWORK_ERROR":
            top.addWidget(Pill("Lỗi mạng / Proxy", "danger"))

        top.addStretch(1)

        btn_login = make_button("Đăng nhập Chrome", lambda _=False, aid=acc["id"]: self._login(aid), "primary")
        btn_edit = make_button("Sửa / Proxy", lambda _=False, a=acc: self._edit_single(a))
        btn_test = make_button("Test Proxy", lambda _=False, aid=acc["id"]: self._test_proxy(aid))
        btn_chk = make_button("Check phiên", lambda _=False, aid=acc["id"]: self._check_session(aid), "ghost")
        btn_toggle = make_button(
            "Tắt" if acc.get("enabled") else "Bật",
            lambda _=False, a=acc: self._toggle_enabled(a),
            "ghost",
        )
        btn_del = make_button("Xóa", lambda _=False, a=acc: self._delete(a), "danger")

        for b in (btn_login, btn_edit, btn_chk, btn_toggle, btn_del):
            b.setEnabled(not locked)
        btn_test.setEnabled(bool(acc.get("proxy_endpoint")))

        for b in (btn_login, btn_edit, btn_test, btn_chk, btn_toggle, btn_del):
            top.addWidget(b)
        lay.addLayout(top)

        # Dòng 2: Thông tin Proxy riêng + Kết quả Ping Proxy + Thống kê
        mid = QHBoxLayout()
        mid.setSpacing(8)
        px_lbl = acc.get("proxy_label") or "Trực tiếp (Không dùng Proxy)"
        px_pill = Pill(f"Proxy: {px_lbl}", "info" if acc.get("proxy_endpoint") else "muted")
        mid.addWidget(px_pill)

        chk = acc.get("proxy_check") or {}
        if chk.get("state") == "checking":
            mid.addWidget(Pill("Đang test proxy…", "info"))
        elif chk.get("state") == "ok":
            ms = chk.get("ms")
            mid.addWidget(Pill(f"✓ Proxy OK · {ms}ms" if ms is not None else "✓ Proxy OK", "ok"))
        elif chk.get("state") == "failed":
            mid.addWidget(Pill(f"✕ Lỗi Proxy: {(chk.get('error') or 'Thất bại')[:45]}", "danger"))
        elif chk.get("state") == "untested":
            mid.addWidget(Pill("SOCKS5/HTTPS (dùng khi mở Chrome)", "muted"))

        mid.addStretch(1)
        mode_vn = {"auto": "Chat tự động", "main": "Chat chính", "side": "Chat phụ"}.get(acc.get("chat_mode", "auto"), "Tự động")
        vis_vn = "Ẩn Chrome" if acc.get("headless") else "Hiện Chrome"
        meta = QLabel(
            f"Xong: {int(acc.get('jobs_done') or 0)}  ·  Lỗi: {int(acc.get('jobs_failed') or 0)}  ·  "
            f"{mode_vn}  ·  {vis_vn}  ·  Kiểm tra: {_fmt_ago(acc.get('last_checked', 0))}"
        )
        meta.setObjectName("small")
        mid.addWidget(meta)
        lay.addLayout(mid)

        # Dòng 3: Chi tiết hoạt động
        if acc.get("detail"):
            dt = QLabel(str(acc["detail"]))
            dt.setObjectName("muted")
            dt.setWordWrap(True)
            lay.addWidget(dt)

        return card

    # ---- Hành động ----
    def _add_single(self):
        dlg = AccountEditorDialog(self)
        if dlg.exec() != QDialog.Accepted:
            return
        v = dlg.values()
        try:
            acc = self.win.muse_accounts.add_account(
                email=v["email"],
                proxy=v["proxy"],
                mailbox=v["mailbox"],
                label=v["label"],
                chat_mode=v["chat_mode"],
                headless=v["headless"],
                enabled=v["enabled"],
            )
            self.refresh(force=True)
            self.win.toast(f"Đã thêm tài khoản Muse {acc['email']}.")
        except (MuseAccountError, ProxyError) as err:
            self.win.toast(str(err), True)

    def _edit_single(self, acc: dict):
        dlg = AccountEditorDialog(self, account=acc)
        if dlg.exec() != QDialog.Accepted:
            return
        v = dlg.values()
        try:
            self.win.muse_accounts.update_account(
                acc["id"],
                label=v["label"],
                mailbox=v["mailbox"],
                proxy=(v["proxy"] if v["proxy"] else None),
                clear_proxy=v["clear_proxy"],
                enabled=v["enabled"],
                chat_mode=v["chat_mode"],
                headless=v["headless"],
            )
            self.refresh(force=True)
            self.win.toast(f"Đã cập nhật cấu hình & Proxy cho {acc['email']}.")
        except (MuseAccountError, ProxyError) as err:
            self.win.toast(str(err), True)

    def _import_bulk(self):
        dlg = BulkImportDialog(self, mode="accounts")
        if dlg.exec() != QDialog.Accepted:
            return
        res = self.win.muse_accounts.add_bulk(dlg.text.toPlainText())
        self.refresh(force=True)
        msg = f"Đã thêm {len(res['added'])} tài khoản Muse."
        if res["errors"]:
            msg += f" ({len(res['errors'])} dòng lỗi: {res['errors'][0]})"
        self.win.toast(msg, bool(res["errors"] and not res["added"]))

    def _assign_proxies_bulk(self):
        dlg = BulkImportDialog(self, mode="proxies")
        if dlg.exec() != QDialog.Accepted:
            return
        try:
            res = self.win.muse_accounts.assign_proxies_bulk(
                dlg.text.toPlainText(),
                only_empty=dlg.only_empty_chk.isChecked(),
            )
            self.refresh(force=True)
            self.win.toast(f"Đã gán Proxy riêng cho {res['assigned']}/{res['total_accounts']} tài khoản Muse.")
        except (MuseAccountError, ProxyError) as err:
            self.win.toast(str(err), True)

    def _test_proxy(self, acc_id: str):
        try:
            self.win.muse_accounts.check_account_proxy(acc_id, wait=False)
            self.refresh(force=True)
            self.win.toast("Đang kiểm tra kết nối Proxy…")
        except Exception as err:
            self.win.toast(str(err), True)

    def _check_all_proxies(self):
        n = self.win.muse_accounts.check_all_proxies(wait=False)
        self.refresh(force=True)
        self.win.toast(f"Đang kiểm tra {n} Proxy…" if n else "Chưa có tài khoản nào gắn Proxy.", n == 0)

    def _login(self, acc_id: str):
        self.win.toast("Đang mở Chrome với Proxy riêng của tài khoản… Nhập OTP trên cửa sổ Chrome.")

        def _ok(acc):
            self.refresh(force=True)
            self.win.toast(f"Đăng nhập Muse thành công: {acc['email']}")

        def _err(err):
            self.refresh(force=True)
            self.win.toast(f"Đăng nhập Muse lỗi: {err}", True)

        run_async(lambda: self.win.muse_accounts.login_account(acc_id), _ok, _err)
        QTimer.singleShot(250, lambda: self.refresh(force=True))

    def _check_session(self, acc_id: str):
        self.win.toast("Đang kiểm tra phiên Muse qua Proxy riêng…")

        def _ok(res):
            self.refresh(force=True)
            self.win.toast(f"Kết quả kiểm tra phiên: {res['health']}")

        def _err(err):
            self.refresh(force=True)
            self.win.toast(f"Kiểm tra phiên lỗi: {err}", True)

        run_async(lambda: self.win.muse_accounts.check_session(acc_id, headless=True), _ok, _err)
        QTimer.singleShot(250, lambda: self.refresh(force=True))

    def _toggle_enabled(self, acc: dict):
        try:
            self.win.muse_accounts.update_account(acc["id"], enabled=not acc.get("enabled"))
            self.refresh(force=True)
        except Exception as err:
            self.win.toast(str(err), True)

    def _delete(self, acc: dict):
        reply = QMessageBox.question(
            self,
            "Xóa tài khoản Muse",
            f"Xóa tài khoản {acc['email']} cùng Proxy & hồ sơ Chrome riêng của nick này?",
        )
        if reply != QMessageBox.Yes:
            return
        try:
            self.win.muse_accounts.delete_account(acc["id"])
            self.refresh(force=True)
            self.win.toast(f"Đã xóa tài khoản {acc['email']}.")
        except Exception as err:
            self.win.toast(str(err), True)

    def _go_batch_muse(self):
        self.win.show_page("batch")
        batch_page = self.win.pages.get("batch")
        if batch_page and hasattr(batch_page, "select_engine"):
            batch_page.select_engine("muse")
