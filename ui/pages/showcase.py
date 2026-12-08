"""Trang chính (Quảng bá): hiển thị Hero ngách nổi bật + danh mục ngách quảng bá + nút chạy CLI 1 chạm."""
import webbrowser

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from . import __name__ as _pkg  # noqa: F401
from .. import icons, theme
from ..dialogs import BrandEditorDialog, NicheEditorDialog
from ..widgets import BannerVisual, Pill, hbox, make_button


class ShowcasePage(QWidget):
    key = "showcase"
    title = "Quảng bá"

    def __init__(self, main_window):
        super().__init__()
        self.win = main_window
        self._category = "Tất cả"
        self.setObjectName("pageRoot")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        outer.addWidget(scroll)

        self.container = QWidget()
        self.container.setObjectName("scrollContent")
        scroll.setWidget(self.container)

        self.root_lay = QVBoxLayout(self.container)
        self.root_lay.setContentsMargins(32, 22, 32, 32)
        self.root_lay.setSpacing(20)
        self.root_lay.setAlignment(Qt.AlignTop)

        # 1. Thanh thông báo quảng bá trên cùng
        self.announce_bar = QFrame()
        self.announce_bar.setObjectName("announceBar")
        ab_lay = QHBoxLayout(self.announce_bar)
        ab_lay.setContentsMargins(16, 10, 14, 10)
        ab_lay.setSpacing(12)
        self.announce_pill = Pill("✦ MỚI", "accent")
        self.announce_text = QLabel()
        self.announce_text.setWordWrap(True)
        self.announce_cta = make_button("", self._open_promo_link, "ghost")
        ab_lay.addWidget(self.announce_pill)
        ab_lay.addWidget(self.announce_text, 1)
        ab_lay.addWidget(self.announce_cta)
        self.root_lay.addWidget(self.announce_bar)

        # 2. Hero Spotlight (Ngách được ghim hiển thị nổi bật nhất)
        self.hero_wrap = QVBoxLayout()
        self.hero_wrap.setSpacing(0)
        self.root_lay.addLayout(self.hero_wrap)

        # 3. Thanh công cụ lọc danh mục & quản lý ngách
        toolbar = QHBoxLayout()
        toolbar.setSpacing(10)
        self.catalog_title = QLabel("Khám phá các ngách & giải pháp nổi bật")
        self.catalog_title.setObjectName("sectionTitle")
        toolbar.addWidget(self.catalog_title)
        toolbar.addStretch(1)

        self.edit_brand_btn = make_button("Sửa thương hiệu", self.edit_brand, "ghost")
        self.add_niche_btn = make_button("+ Thêm ngách quảng bá", self.add_niche, "primary")
        toolbar.addWidget(self.edit_brand_btn)
        toolbar.addWidget(self.add_niche_btn)
        self.root_lay.addLayout(toolbar)

        self.filter_row = QHBoxLayout()
        self.filter_row.setSpacing(8)
        self.root_lay.addLayout(self.filter_row)

        # 4. Lưới 2 cột các ngách quảng bá
        self.grid_host = QWidget()
        self.grid_host.setObjectName("transparentBox")
        self.grid = QGridLayout(self.grid_host)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(18)
        self.grid.setVerticalSpacing(18)
        self.root_lay.addWidget(self.grid_host)

        # 5. Dải chạy nhanh CLI cuối trang (nhấn mạnh chạy được CLI trực tiếp)
        self.cli_strip = QFrame()
        self.cli_strip.setObjectName("cliStrip")
        cs_lay = QHBoxLayout(self.cli_strip)
        cs_lay.setContentsMargins(18, 14, 18, 14)
        cs_lay.setSpacing(12)
        cli_title = QLabel("Chạy trực tiếp từ dòng lệnh CLI:")
        cli_title.setObjectName("fieldLabel")
        self.cli_cmd_label = QLabel("python cli.py run ugc-san-pham")
        self.cli_cmd_label.setObjectName("mono")
        self.cli_cmd_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        copy_cli = make_button("Chép lệnh", self._copy_cli_snippet)
        open_runner = make_button("Mở bảng chạy CLI", lambda: self.win.show_page("runner"), "primary")
        cs_lay.addWidget(cli_title)
        cs_lay.addWidget(self.cli_cmd_label, 1)
        cs_lay.addWidget(copy_cli)
        cs_lay.addWidget(open_runner)
        self.root_lay.addWidget(self.cli_strip)

        self.root_lay.addStretch(1)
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
        brand = self.win.showcase.brand()
        niches = self.win.showcase.list_niches()
        presentation = self.win.presentation_mode
        c = theme.palette(self.win.theme_name)

        # Thanh thông báo
        ann = brand.get("announcement", "").strip()
        self.announce_bar.setVisible(bool(ann))
        self.announce_text.setText(ann)
        contact = brand.get("promo_contact", "").strip()
        self.announce_cta.setText(contact.replace("&", "&&"))
        self.announce_cta.setVisible(bool(contact))

        # Ẩn/hiện nút chỉnh sửa khi bật Chế độ Trình chiếu
        self.edit_brand_btn.setVisible(not presentation)
        self.add_niche_btn.setVisible(not presentation)

        # Hero Spotlight
        self._clear_layout(self.hero_wrap)
        featured = next((n for n in niches if n.get("featured")), niches[0] if niches else None)
        if featured:
            self.hero_wrap.addWidget(self._build_hero(featured, presentation, c))
            self.cli_cmd_label.setText(f"python cli.py run {featured['id']}")
        else:
            empty = QFrame()
            empty.setObjectName("card")
            el = QVBoxLayout(empty)
            el.setContentsMargins(28, 28, 28, 28)
            msg = QLabel("Chưa có ngách quảng bá nào. Bấm «+ Thêm ngách quảng bá» để tạo ngay.")
            msg.setObjectName("muted")
            el.addWidget(msg)
            self.hero_wrap.addWidget(empty)

        # Bộ lọc danh mục
        self._clear_layout(self.filter_row)
        cats = ["Tất cả"] + sorted({n["category"] for n in niches if n.get("category")})
        if self._category not in cats:
            self._category = "Tất cả"
        for cat in cats:
            btn = QPushButton(cat.replace("&", "&&"))
            btn.setObjectName("chip")
            btn.setCheckable(True)
            btn.setChecked(cat == self._category)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, chosen=cat: self._select_category(chosen))
            self.filter_row.addWidget(btn)
        self.filter_row.addStretch(1)

        # Lưới ngách (hiển thị các ngách còn lại, hoặc toàn bộ khi lọc theo danh mục cụ thể)
        self._clear_layout(self.grid)
        if self._category == "Tất cả":
            cards = [n for n in niches if not featured or n["id"] != featured["id"]]
            if not cards and featured:
                cards = [featured]
        else:
            cards = [n for n in niches if n.get("category") == self._category]

        for idx, niche in enumerate(cards):
            card = self._build_niche_card(niche, presentation, c)
            self.grid.addWidget(card, idx // 2, idx % 2)
        self.grid.setColumnStretch(0, 1)
        self.grid.setColumnStretch(1, 1)

    def _build_hero(self, niche: dict, presentation: bool, c: dict) -> QFrame:
        hero = QFrame()
        hero.setObjectName("heroCard")
        lay = QHBoxLayout(hero)
        lay.setContentsMargins(26, 24, 24, 24)
        lay.setSpacing(26)

        # Cột trái: Nội dung quảng bá chính
        left = QVBoxLayout()
        left.setSpacing(11)

        top_pills = hbox(
            Pill(niche.get("badge") or "NGÁCH MỚI", "accent"),
            Pill(niche.get("category") or "Sản phẩm", "muted"),
            Pill(f"Workflow: {niche.get('workflow_slug')}", "info"),
        )
        left.addWidget(top_pills)

        headline = QLabel(niche.get("headline") or niche["name"])
        headline.setObjectName("heroTitle")
        headline.setWordWrap(True)
        left.addWidget(headline)

        if niche.get("description"):
            desc = QLabel(niche["description"])
            desc.setObjectName("muted")
            desc.setWordWrap(True)
            left.addWidget(desc)

        for item in (niche.get("highlights") or [])[:3]:
            row = QHBoxLayout()
            row.setSpacing(8)
            dot = QLabel()
            dot.setPixmap(icons.pixmap("check", c["accent"], 15))
            dot.setFixedSize(16, 16)
            txt = QLabel(item)
            txt.setWordWrap(True)
            row.addWidget(dot, 0, Qt.AlignTop)
            row.addWidget(txt, 1)
            left.addLayout(row)

        if niche.get("metric"):
            left.addWidget(hbox(Pill(f"★ {niche['metric']}", "ok")))

        left.addStretch(1)

        actions = QHBoxLayout()
        actions.setSpacing(10)
        run_btn = make_button(
            niche.get("cta") or "Chạy CLI ngách này",
            lambda _=False, n=niche: self.win.launch_niche_in_runner(n),
            "primary",
            icons.icon("play", c["accent_text"], size=15),
        )
        run_btn.setMinimumHeight(40)
        actions.addWidget(run_btn)

        if not presentation:
            edit_btn = make_button(
                "Sửa Hero",
                lambda _=False, n=niche: self.edit_niche(n),
                icon_obj=icons.icon("edit", c["muted"], size=15),
            )
            edit_btn.setMinimumHeight(40)
            actions.addWidget(edit_btn)
        actions.addStretch(1)
        left.addLayout(actions)

        # Cột phải: Khung hình / Banner trực quan
        visual = BannerVisual(
            accent=niche.get("accent", "emerald"),
            title=niche["name"],
            subtitle=niche.get("category", ""),
            cli_hint=f"python cli.py run {niche['id']}",
            image_path=niche.get("image_path", ""),
            hero=True,
        )
        visual.setMinimumWidth(360)

        lay.addLayout(left, 6)
        lay.addWidget(visual, 5)
        return hero

    def _build_niche_card(self, niche: dict, presentation: bool, c: dict) -> QFrame:
        card = QFrame()
        card.setObjectName("nicheCard")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        visual = BannerVisual(
            accent=niche.get("accent", "emerald"),
            title=niche["name"],
            subtitle=niche.get("badge") or niche.get("category", ""),
            cli_hint=f"hanaflow run {niche['id']}",
            image_path=niche.get("image_path", ""),
            hero=False,
        )
        lay.addWidget(visual)

        title = QLabel(niche["name"])
        title.setObjectName("cardTitle")
        title.setWordWrap(True)
        lay.addWidget(title)

        desc_text = niche.get("description") or niche.get("headline") or ""
        desc = QLabel(desc_text[:170] + ("…" if len(desc_text) > 170 else ""))
        desc.setObjectName("muted")
        desc.setWordWrap(True)
        lay.addWidget(desc)

        meta_pills = [Pill(f"◈ {niche.get('workflow_slug')}", "muted")]
        if niche.get("metric"):
            meta_pills.append(Pill(niche["metric"], "ok"))
        lay.addWidget(hbox(*meta_pills))

        lay.addStretch(1)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        run_btn = make_button(
            niche.get("cta") or "Chạy CLI",
            lambda _=False, n=niche: self.win.launch_niche_in_runner(n),
            "primary",
            icons.icon("play", c["accent_text"], size=14),
        )
        actions.addWidget(run_btn)
        actions.addStretch(1)

        if not presentation:
            if not niche.get("featured"):
                pin_btn = make_button(
                    "Lên Hero",
                    lambda _=False, nid=niche["id"]: self._pin_hero(nid),
                    "ghost",
                    icons.icon("star", c["muted"], size=14),
                )
                pin_btn.setToolTip("Đưa ngách này lên vị trí Hero chính")
                actions.addWidget(pin_btn)
            edit_btn = make_button(
                "Sửa",
                lambda _=False, n=niche: self.edit_niche(n),
                "ghost",
                icons.icon("edit", c["muted"], size=14),
            )
            del_btn = make_button(
                "",
                lambda _=False, n=niche: self._delete_niche(n),
                "ghost",
                icons.icon("trash", c["muted"], size=14),
            )
            del_btn.setToolTip("Xóa ngách này")
            actions.addWidget(edit_btn)
            actions.addWidget(del_btn)

        lay.addLayout(actions)
        return card

    def _select_category(self, category: str):
        self._category = category
        self.reload()

    def _open_promo_link(self):
        url = self.win.showcase.brand().get("promo_url", "").strip()
        if url:
            webbrowser.open(url)
        else:
            self.edit_brand()

    def _copy_cli_snippet(self):
        QGuiApplication.clipboard().setText(self.cli_cmd_label.text())
        self.win.toast("Đã chép lệnh CLI vào clipboard.")

    def add_niche(self):
        dlg = NicheEditorDialog(self.win.showcase, self.win.workflows.list(), None, self)
        if dlg.exec() and dlg.result_payload:
            saved = self.win.showcase.save_niche(dlg.result_payload)
            self.reload()
            self.win.on_showcase_changed()
            self.win.toast(f"Đã thêm ngách quảng bá «{saved['name']}».")

    def edit_niche(self, niche: dict):
        dlg = NicheEditorDialog(self.win.showcase, self.win.workflows.list(), niche, self)
        if dlg.exec() and dlg.result_payload:
            saved = self.win.showcase.save_niche(dlg.result_payload)
            self.reload()
            self.win.on_showcase_changed()
            self.win.toast(f"Đã cập nhật «{saved['name']}».")

    def edit_brand(self):
        dlg = BrandEditorDialog(self.win.showcase.brand(), self)
        if dlg.exec() and dlg.result_payload:
            self.win.showcase.save_brand(dlg.result_payload)
            self.reload()
            self.win.refresh_brand()
            self.win.toast("Đã cập nhật thông tin thương hiệu.")

    def _pin_hero(self, niche_id: str):
        saved = self.win.showcase.set_featured(niche_id)
        self.reload()
        self.win.toast(f"Đã đưa «{saved['name']}» lên vị trí Hero chính.")

    def _delete_niche(self, niche: dict):
        reply = QMessageBox.question(
            self,
            "Xóa ngách quảng bá",
            f"Bạn muốn xóa ngách «{niche['name']}» khỏi giao diện quảng bá?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply == QMessageBox.Yes:
            self.win.showcase.delete_niche(niche["id"])
            self.reload()
            self.win.on_showcase_changed()
            self.win.toast(f"Đã xóa «{niche['name']}».")
