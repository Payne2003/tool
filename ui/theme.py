"""Hệ màu Sáng & Tối tối giản, thanh điều hướng ngang trên cùng — khác hẳn giao diện tím/navy của HanaMedia."""

LIGHT = dict(
    bg="#F5F7F5",
    surface="#FFFFFF",
    surface2="#EEF2F0",
    border="#E2E8E4",
    border2="#CBD5CE",
    text="#11181C",
    muted="#58656E",
    faint="#87949E",
    input="#FFFFFF",
    accent="#0D9488",
    accent_hover="#0F766E",
    accent_text="#FFFFFF",
    accent_soft="#E6F7F5",
    accent_line="#99E2D8",
    accent_fg="#0F766E",
    success="#059669",
    success_soft="#DCFCE7",
    success_line="#86EFAC",
    warn="#B45309",
    warn_soft="#FEF3C7",
    warn_line="#FCD34D",
    danger="#DC2626",
    danger_soft="#FEE2E2",
    danger_line="#FCA5A5",
    info="#0284C7",
    info_soft="#E0F2FE",
    info_line="#7DD3FC",
    term_bg="#10151A",
    term_fg="#D1FAE5",
    term_border="#1F2933",
)

DARK = dict(
    bg="#0B0F13",
    surface="#121820",
    surface2="#19212C",
    border="#232D3B",
    border2="#334154",
    text="#F1F5F9",
    muted="#94A3B8",
    faint="#64748B",
    input="#0E141B",
    accent="#14B8A6",
    accent_hover="#2DD4BF",
    accent_text="#042F2E",
    accent_soft="#0F2D2B",
    accent_line="#1E5F5A",
    accent_fg="#5EEAD4",
    success="#34D399",
    success_soft="#0C2A22",
    success_line="#1A5C48",
    warn="#FBBF24",
    warn_soft="#2D220D",
    warn_line="#6B4E16",
    danger="#F87171",
    danger_soft="#2E1519",
    danger_line="#6B2630",
    info="#38BDF8",
    info_soft="#0F2638",
    info_line="#1E5075",
    term_bg="#070A0D",
    term_fg="#A7F3D0",
    term_border="#1C2430",
)

KINDS = ("ok", "warn", "danger", "info", "accent", "muted")


def palette(name: str = "light") -> dict[str, str]:
    return DARK if name == "dark" else LIGHT


def kind_colors(c: dict[str, str], kind: str) -> tuple[str, str, str]:
    return {
        "ok": (c["success"], c["success_soft"], c["success_line"]),
        "warn": (c["warn"], c["warn_soft"], c["warn_line"]),
        "danger": (c["danger"], c["danger_soft"], c["danger_line"]),
        "info": (c["info"], c["info_soft"], c["info_line"]),
        "accent": (c["accent_fg"], c["accent_soft"], c["accent_line"]),
    }.get(kind, (c["muted"], c["surface2"], c["border2"]))


def stylesheet(name: str = "light") -> str:
    c = palette(name)
    pills = "\n".join(
        f'QLabel#pill[kind="{k}"] {{ color: {fg}; background: {bg}; border: 1px solid {line}; }}'
        for k in KINDS
        for fg, bg, line in [kind_colors(c, k)]
    )
    return f"""
QWidget {{
    color: {c['text']};
    font-family: "Segoe UI", "Inter", "Ubuntu", "Noto Sans", sans-serif;
    font-size: 13px;
}}
QMainWindow, QDialog, QMessageBox, QStackedWidget, QAbstractScrollArea {{
    background: {c['bg']};
}}
QScrollArea, QWidget#pageRoot, QWidget#scrollContent {{
    background: {c['bg']};
    border: none;
}}
QWidget#transparentBox {{
    background: transparent;
    border: none;
}}
QLabel {{
    background: transparent;
}}
QToolTip {{
    background: {c['surface']};
    color: {c['text']};
    border: 1px solid {c['border2']};
    padding: 5px 8px;
    border-radius: 6px;
}}

/* ---- Thanh điều hướng ngang tối giản (không khung hộp thừa) ---- */
QFrame#topbar {{
    background: {c['surface']};
    border-bottom: 1px solid {c['border']};
}}
QLabel#brandTitle {{
    font-size: 16px;
    font-weight: 800;
    letter-spacing: -0.3px;
    color: {c['text']};
}}
QLabel#brandSub {{
    font-size: 9px;
    font-weight: 700;
    letter-spacing: 1.4px;
    color: {c['muted']};
}}
QPushButton#topNav {{
    background: transparent;
    color: {c['muted']};
    border: none;
    border-bottom: 2.5px solid transparent;
    border-radius: 0px;
    padding: 0px 9px;
    height: 54px;
    font-size: 12.5px;
    font-weight: 600;
}}
QPushButton#topNav:hover:!checked {{
    color: {c['text']};
    background: {c['surface2']};
}}
QPushButton#topNav:checked {{
    background: transparent;
    color: {c['accent_fg']};
    border-bottom: 2.5px solid {c['accent']};
    font-weight: 700;
}}
QToolButton#topIconBtn {{
    background: transparent;
    border: 1px solid {c['border']};
    border-radius: 8px;
    padding: 5px 10px;
    color: {c['muted']};
    font-weight: 600;
    font-size: 12px;
}}
QToolButton#topIconBtn:hover {{
    border-color: {c['accent_line']};
    background: {c['accent_soft']};
    color: {c['text']};
}}
QToolButton#topIconBtn:checked {{
    background: {c['accent']};
    color: {c['accent_text']};
    border-color: {c['accent']};
}}

/* ---- Banner thông báo & Hero quảng bá ---- */
QFrame#announceBar {{
    background: {c['accent_soft']};
    border: 1px solid {c['accent_line']};
    border-radius: 12px;
}}
QFrame#heroCard {{
    background: {c['surface']};
    border: 1px solid {c['border']};
    border-radius: 20px;
}}
QFrame#card, QFrame#nicheCard, QFrame#panel, QFrame#sceneCard {{
    background: {c['surface']};
    border: 1px solid {c['border']};
    border-radius: 16px;
}}
QFrame#nicheCard:hover, QFrame#sceneCard:hover {{
    border-color: {c['accent_line']};
}}
QFrame#projectCard {{
    background: {c['surface2']};
    border: 1px solid {c['border']};
    border-radius: 12px;
}}
QFrame#projectCard[active="true"] {{
    background: {c['accent_soft']};
    border: 1.5px solid {c['accent']};
}}
QFrame#promptWell {{
    background: {c['bg']};
    border: 1px solid {c['border']};
    border-radius: 9px;
}}
QFrame#statusBar {{
    background: {c['surface']};
    border-top: 1px solid {c['border']};
}}
QFrame#subCard {{
    background: {c['surface2']};
    border: 1px solid {c['border']};
    border-radius: 12px;
}}
QFrame#cliStrip {{
    background: {c['surface']};
    border: 1px solid {c['border']};
    border-radius: 14px;
}}

/* ---- Kiểu chữ ---- */
QLabel#heroTitle {{
    font-size: 24px;
    font-weight: 800;
    color: {c['text']};
}}
QLabel#pageTitle {{
    font-size: 22px;
    font-weight: 800;
    color: {c['text']};
}}
QLabel#sectionTitle {{
    font-size: 16px;
    font-weight: 700;
    color: {c['text']};
}}
QLabel#cardTitle {{
    font-size: 15px;
    font-weight: 700;
    color: {c['text']};
}}
QLabel#muted {{
    color: {c['muted']};
    font-size: 13px;
}}
QLabel#small {{
    color: {c['muted']};
    font-size: 12px;
}}
QLabel#fieldLabel {{
    color: {c['muted']};
    font-size: 12px;
    font-weight: 700;
}}
QLabel#mono {{
    font-family: "Cascadia Code", "JetBrains Mono", "Consolas", monospace;
    font-size: 12px;
    color: {c['accent_fg']};
    background: {c['surface2']};
    border: 1px solid {c['border']};
    border-radius: 8px;
    padding: 6px 10px;
}}
QLabel#pill {{
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 700;
}}
{pills}

/* ---- Nút bấm ---- */
QPushButton {{
    background: {c['surface']};
    color: {c['text']};
    border: 1px solid {c['border2']};
    border-radius: 10px;
    padding: 8px 15px;
    font-weight: 600;
    font-size: 13px;
}}
QPushButton:hover {{
    background: {c['surface2']};
    border-color: {c['accent_line']};
}}
QPushButton:disabled {{
    opacity: 0.5;
    color: {c['faint']};
}}
QPushButton#primary {{
    background: {c['accent']};
    color: {c['accent_text']};
    border: 1px solid {c['accent']};
    font-weight: 700;
}}
QPushButton#primary:hover {{
    background: {c['accent_hover']};
    border-color: {c['accent_hover']};
}}
QPushButton#danger {{
    background: {c['danger_soft']};
    color: {c['danger']};
    border: 1px solid {c['danger_line']};
    font-weight: 700;
}}
QPushButton#danger:hover {{
    background: {c['danger']};
    color: #FFFFFF;
}}
QPushButton#ghost {{
    background: transparent;
    color: {c['muted']};
    border: 1px solid transparent;
    padding: 6px 10px;
}}
QPushButton#ghost:hover {{
    background: {c['surface2']};
    color: {c['text']};
}}
QPushButton#chip {{
    background: {c['surface']};
    color: {c['muted']};
    border: 1px solid {c['border']};
    border-radius: 14px;
    padding: 5px 14px;
    font-size: 12px;
    font-weight: 600;
}}
QPushButton#chip:hover {{
    color: {c['text']};
    border-color: {c['border2']};
}}
QPushButton#chip:checked {{
    background: {c['accent_soft']};
    color: {c['accent_fg']};
    border-color: {c['accent_line']};
    font-weight: 700;
}}

/* ---- Ô nhập liệu ---- */
QLineEdit, QPlainTextEdit, QTextEdit, QComboBox {{
    background: {c['input']};
    color: {c['text']};
    border: 1px solid {c['border2']};
    border-radius: 10px;
    padding: 8px 11px;
    selection-background-color: {c['accent_soft']};
    selection-color: {c['text']};
}}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus {{
    border: 1.5px solid {c['accent']};
}}
QComboBox::drop-down {{
    border: none;
    width: 24px;
}}
QComboBox QAbstractItemView {{
    background: {c['surface']};
    color: {c['text']};
    border: 1px solid {c['border2']};
    selection-background-color: {c['accent_soft']};
    selection-color: {c['text']};
    padding: 4px;
}}

/* ---- Terminal Log ---- */
QPlainTextEdit#terminal {{
    background: {c['term_bg']};
    color: {c['term_fg']};
    border: 1px solid {c['term_border']};
    border-radius: 12px;
    padding: 12px;
    font-family: "Cascadia Code", "JetBrains Mono", "Consolas", monospace;
    font-size: 12px;
}}

/* ---- Danh sách & Thanh tiến độ ---- */
QListWidget {{
    background: {c['surface']};
    border: 1px solid {c['border']};
    border-radius: 12px;
    padding: 4px;
    outline: 0;
}}
QListWidget::item {{
    padding: 9px 11px;
    border-radius: 8px;
    margin: 2px 0;
}}
QListWidget::item:selected {{
    background: {c['accent_soft']};
    color: {c['accent_fg']};
    font-weight: 700;
}}
QListWidget::item:hover:!selected {{
    background: {c['surface2']};
}}
QProgressBar {{
    background: {c['surface2']};
    border: none;
    border-radius: 4px;
    height: 7px;
}}
QProgressBar::chunk {{
    background: {c['accent']};
    border-radius: 4px;
}}
QCheckBox {{
    spacing: 8px;
    font-weight: 600;
}}

/* ---- Thanh cuộn tối giản ---- */
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 4px 2px;
}}
QScrollBar::handle:vertical {{
    background: {c['border2']};
    border-radius: 4px;
    min-height: 28px;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}

/* ---- Toast ---- */
QLabel#toast {{
    background: {c['text']};
    color: {c['surface']};
    border-radius: 12px;
    padding: 10px 18px;
    font-weight: 600;
    font-size: 13px;
}}
QLabel#toast[error="true"] {{
    background: {c['danger']};
    color: #FFFFFF;
}}
"""
