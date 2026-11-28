"""Adobe-inspired modern dark stylesheet.

Design language (2024 Creative Cloud era): neutral charcoal surfaces that
layer by elevation, hairline borders instead of glow, one confident blue
accent reserved for actions/selection/focus, gray micro-labels above content,
and modest 6px radii. No neon, no gradients on controls.
"""
from __future__ import annotations

from app.core.constants import COLORS

C = COLORS

# app-wide typeface (bundled in assets/fonts, registered by load_app_fonts)
FONT_FAMILY = "Segoe UI"


def load_app_fonts() -> str:
    """Register the bundled LINE Seed Sans TH weights and return the family.

    Falls back to Segoe UI when the font files are missing (dev edge cases)."""
    from PySide6.QtGui import QFontDatabase

    from app.core.constants import FONTS_DIR

    global FONT_FAMILY
    if FONTS_DIR.exists():
        for f in sorted(FONTS_DIR.glob("*.ttf")):
            QFontDatabase.addApplicationFont(str(f))
    if "LINE Seed Sans TH" in QFontDatabase.families():
        FONT_FAMILY = "LINE Seed Sans TH"
    return FONT_FAMILY


def qss(scale: float = 1.0) -> str:
    """Stylesheet. `scale` multiplies every font size (Settings → General →
    Font size) so shop staff can pick their own readability level."""
    c = C
    css = f"""
* {{
    font-family: "{FONT_FAMILY}", "Segoe UI", "Noto Sans Thai", "Leelawadee UI", sans-serif;
    font-size: 13px;
    font-weight: 500;
    color: {c['text_primary']};
}}

QMainWindow, QWidget#Root {{
    background: {c['bg_main']};
}}

QWidget {{
    background: transparent;
}}

/* ---------- Preset buttons ---------- */
QPushButton#Preset {{
    text-align: center;
    padding: 12px 14px;
    margin: 2px 0px;
    border-radius: 6px;
    background: {c['bg_card']};
    border: 1px solid {c['border']};
    color: {c['text_primary']};
    font-size: 13px;
    font-weight: 600;
}}

QPushButton#Preset:hover {{
    background: {c['bg_hover']};
    border-color: {c['border_hover']};
    color: {c['text_primary']};
}}

QPushButton#Preset:checked {{
    background: rgba(38, 128, 235, 0.14);
    border: 1px solid {c['neon_green']};
    color: {c['light_purple']};
}}

QPushButton#NavItem:!checked {{
    /* used by the "advanced settings" disclosure */
    color: {c['text_muted']};
    font-size: 13px;
    padding: 8px 14px;
    margin: 2px 8px;
}}

/* ---------- Reference-style panel controls ---------- */
QPushButton#DropBtn {{
    background: {c['bg_input']};
    border: 1px dashed {c['border_strong']};
    border-radius: 8px;
    padding: 16px 14px;
    color: {c['text_muted']};
    font-size: 14px;
    font-weight: 600;
}}

QPushButton#DropBtn:hover {{
    border-color: {c['neon_green']};
    color: {c['light_purple']};
    background: {c['bg_card']};
}}

QLabel#PanelTitle {{
    font-size: 19px;
    font-weight: 700;
    color: {c['text_primary']};
    padding: 2px 2px 4px 2px;
    background: transparent;
}}

QLabel#SectionLabel {{
    font-size: 11px;
    font-weight: 700;
    color: {c['text_muted']};
    letter-spacing: 0.8px;
    padding: 8px 2px 2px 2px;
    background: transparent;
}}

QFrame#ToggleRow {{
    background: #1F1F1F;
    border: 1px solid {c['border']};
    border-radius: 11px;
}}

QLabel#ToggleTitle {{
    font-size: 13px;
    font-weight: 600;
    color: {c['text_primary']};
    background: transparent;
}}

QPushButton#Segment {{
    background: #1F1F1F;
    border: 1px solid {c['border_strong']};
    border-radius: 9px;
    padding: 7px 4px;
    color: {c['text_muted']};
    font-weight: 600;
    font-size: 12px;
}}

QPushButton#Segment:hover {{
    background: {c['bg_hover']};
    color: {c['text_primary']};
}}

QPushButton#Segment:checked {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #2F6FE4, stop:1 #6D4FD8);
    border: 1px solid #2F6FE4;
    color: #FFFFFF;
    font-weight: 700;
}}

QFrame#PresetTile {{
    background: #1F1F1F;
    border: 1px solid {c['border']};
    border-radius: 8px;
}}

QFrame#PresetTile:hover {{
    border-color: {c['border_hover']};
    background: {c['bg_card']};
}}

QFrame#PresetTile[selected="true"] {{
    border: 1px solid {c['neon_green']};
    background: rgba(38, 128, 235, 0.12);
}}

QLabel#TileEmoji {{
    font-size: 22px;
    background: transparent;
    border: none;
}}

QLabel#TileTitle {{
    font-size: 12px;
    font-weight: 600;
    color: {c['text_primary']};
    background: transparent;
    border: none;
}}

/* ---------- Left sidebar ---------- */
QWidget#Sidebar {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #14171D, stop:1 #0F1116);
    border-right: 1px solid #20242B;
}}

/* ---------- Top app bar ---------- */
QWidget#TopBar {{
    background: rgba(18, 20, 25, 0.92);
    border-bottom: 1px solid #20242B;
}}

QWidget#TopBar QLabel#Brand {{
    color: {c['text_primary']};
    font-size: 15px;
    font-weight: 700;
    letter-spacing: 1px;
    background: transparent;
}}

QWidget#TopBar QLabel#BrandSub {{
    color: #6E6E6E;
    font-size: 9px;
    letter-spacing: 3px;
    padding-top: 3px;
    background: transparent;
}}

QWidget#TopBar QLabel#BrandLogo {{
    background: transparent;
    border: none;
}}

QLabel#VersionChip {{
    background: rgba(216, 179, 106, 0.10);
    color: #E6CD9C;
    border: 1px solid rgba(216, 179, 106, 0.38);
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 10px;
    font-weight: 600;
    letter-spacing: 0.5px;
}}

QPushButton#TopBtn {{
    background: transparent;
    border: 1px solid {c['border']};
    border-radius: 6px;
    padding: 5px 12px;
    color: {c['text_secondary']};
    font-size: 12px;
}}

QPushButton#TopBtn:hover {{
    background: {c['bg_hover']};
    border-color: {c['border_hover']};
    color: {c['text_primary']};
}}

QWidget#Sidebar QLabel#Credit {{
    color: #5A5A5A;
    font-size: 10px;
    padding: 8px 4px 2px 4px;
    background: transparent;
}}

/* ---------- Model manager cards ---------- */
QLabel#ModelName {{
    color: {c['text_primary']};
    font-size: 13px;
    font-weight: 700;
    background: transparent;
}}

QLabel#ModelBadge {{
    border-radius: 9px;
    padding: 3px 12px;
    font-size: 11px;
    font-weight: 600;
}}

QLabel#ModelBadge[installed="true"] {{
    background: rgba(76, 199, 155, 0.14);
    color: {c['success']};
    border: 1px solid rgba(76, 199, 155, 0.55);
}}

QLabel#ModelBadge[installed="false"] {{
    background: #2A2A2A;
    color: {c['text_muted']};
    border: 1px solid {c['border_strong']};
}}

/* ---------- Job history cards ---------- */
QFrame#HistoryCard {{
    background: {c['bg_card']};
    border: 1px solid {c['border']};
    border-radius: 12px;
}}

QFrame#HistoryCard:hover {{
    border: 1px solid {c['border_hover']};
    background: #272727;
}}

QLabel#HistoryName {{
    color: {c['text_primary']};
    font-size: 13px;
    font-weight: 600;
    background: transparent;
}}

QLabel#HistoryMeta {{
    color: {c['text_muted']};
    font-size: 11px;
    background: transparent;
}}

QLabel#HistoryThumb {{
    background: {c['bg_input']};
    border: 1px solid {c['border']};
    border-radius: 6px;
    color: {c['text_muted']};
    font-size: 20px;
}}

QLabel#NavGroup {{
    color: #6E6E6E;
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 1px;
    padding: 12px 10px 3px 10px;
    background: transparent;
}}

QPushButton#NavItem {{
    text-align: left;
    padding: 9px 10px;
    margin: 2px 2px;
    border: 1px solid transparent;
    border-radius: 9px;
    color: {c['text_muted']};
    font-size: 14px;
    font-weight: 600;
    background: transparent;
    min-height: 30px;
}}

QPushButton#NavItem:hover {{
    background: #262626;
    color: {c['text_primary']};
}}

QPushButton#NavItem:checked {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 rgba(76, 141, 255, 0.16), stop:1 rgba(124, 92, 245, 0.10));
    color: #B9D5FF;
    border: 1px solid rgba(76, 141, 255, 0.38);
    font-weight: 600;
}}

/* ---------- Work-mode tiles: icon + name + one line, decide at a glance ---------- */
QPushButton#ModeTile {{
    text-align: left;
    padding: 9px 12px;
    border: 1px solid {c['border']};
    border-radius: 12px;
    background: #1F1F1F;
    color: {c['text_primary']};
    min-height: 44px;
}}

QPushButton#ModeTile:hover {{
    border-color: {c['border_hover']};
    background: {c['bg_card']};
}}

QPushButton#ModeTile:checked {{
    border: 1px solid {c['neon_green']};
    background: rgba(38, 128, 235, 0.12);
}}

QLabel#ModeTileIcon {{
    font-size: 22px;
    background: transparent;
}}

QLabel#ModeTileTitle {{
    color: {c['text_primary']};
    font-size: 15px;
    font-weight: 600;
    background: transparent;
}}

QLabel#ModeTileDesc {{
    color: {c['text_muted']};
    font-size: 12px;
    background: transparent;
}}

/* ---------- Canvas toolbar (floating surface) ---------- */
QFrame#Toolbar {{
    background: rgba(21, 24, 30, 0.92);
    border: 1px solid #2A2E37;
    border-radius: 16px;
}}

QFrame#Toolbar QPushButton {{
    background: transparent;
    border: none;
    padding: 6px 10px;
    color: #C0C0C0;
    border-radius: 9px;
    font-weight: 500;
}}

QFrame#Toolbar QPushButton:hover {{
    background: #2A2A2A;
    color: {c['text_primary']};
}}

QFrame#Toolbar QPushButton:pressed {{
    background: #232323;
}}

QFrame#Toolbar QPushButton:checked {{
    background: rgba(38, 128, 235, 0.16);
    color: {c['light_purple']};
}}

QFrame#ToolbarSep {{
    background: #333333;
}}

QFrame#ToolbarGroup {{
    background: #1F232B;
    border-radius: 11px;
}}

QFrame#ToolbarGroup QPushButton {{
    padding: 5px 8px;
    border-radius: 8px;
}}

/* ---------- Cards ---------- */
QFrame#Card {{
    background: {c['bg_card']};
    border: 1px solid {c['border']};
    border-radius: 18px;
}}

/* colour-coded inspector sections — professional, not loud */
QFrame#Card[accent="blue"] {{
    border-color: rgba(38, 128, 235, 0.38);
}}

QFrame#Card[accent="blue"] QLabel#CardTitle {{
    color: {c['light_purple']};
}}

QFrame#Card[accent="violet"] {{
    border-color: rgba(167, 139, 250, 0.38);
}}

QFrame#Card[accent="violet"] QLabel#CardTitle {{
    color: #C4B5FD;
}}

QFrame#Card[accent="amber"] {{
    border-color: rgba(245, 166, 35, 0.34);
}}

QFrame#Card[accent="amber"] QLabel#CardTitle {{
    color: #F5C26B;
}}

QWidget#InspectorFooter {{
    background: rgba(18, 20, 25, 0.92);
    border-top: 1px solid #20242B;
}}

/* ---------- History preview popup ---------- */
QDialog#HistoryPreview {{
    background: rgba(19, 22, 28, 0.86);
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-radius: 18px;
}}

QLabel#PreviewImage {{
    background: {c['bg_input']};
    border: 1px solid {c['border']};
    border-radius: 8px;
    color: {c['text_muted']};
}}

QFrame#Card > QLabel#CardTitle {{
    color: {c['text_muted']};
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 1.0px;
    padding: 4px 2px;
    background: transparent;
}}

QLabel#Hint {{
    color: {c['text_muted']};
    font-size: 12px;
    background: transparent;
}}

/* ---------- Buttons ---------- */
QPushButton {{
    background: #2D2D2D;
    border: 1px solid #444444;
    border-radius: 9px;
    padding: 7px 14px;
    color: {c['text_primary']};
    font-weight: 600;
}}

QPushButton:hover {{
    background: #383838;
    border-color: {c['border_hover']};
}}

QPushButton:pressed {{
    background: #262626;
}}

QPushButton:disabled {{
    color: #5A5A5A;
    background: #232323;
    border-color: {c['border']};
}}

QPushButton#Primary {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #2F6FE4, stop:1 #6D4FD8);
    color: #FFFFFF;
    font-weight: 700;
    border: none;
    border-radius: 11px;
    padding: 9px 20px;
    letter-spacing: 0.2px;
}}

QPushButton#Primary:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #3D7CF0, stop:1 #7B5FE6);
}}

QPushButton#Primary:pressed {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #275ECB, stop:1 #5B41BD);
}}

QPushButton#Primary:disabled {{
    background: #2D2D2D;
    color: #5A5A5A;
}}

QPushButton#Accent {{
    background: rgba(38, 128, 235, 0.14);
    color: {c['light_purple']};
    border: 1px solid rgba(38, 128, 235, 0.55);
    font-weight: 600;
}}

QPushButton#Accent:hover {{
    background: rgba(38, 128, 235, 0.22);
    color: #D6EAFF;
}}

QPushButton#Danger {{
    background: transparent;
    border: 1px solid {c['danger']};
    color: {c['danger']};
}}

QPushButton#Danger:hover {{
    background: rgba(227, 72, 80, 0.12);
}}

/* ---------- Combo / Spin / Line ---------- */
QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit {{
    background: {c['bg_input']};
    border: 1px solid #2A2E36;
    border-radius: 10px;
    padding: 6px 10px;
    min-height: 24px;
    selection-background-color: {c['accent_press']};
    selection-color: #FFFFFF;
}}

QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover, QLineEdit:hover {{
    border-color: {c['border_hover']};
}}

QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QLineEdit:focus {{
    border-color: #5B9BFF;
}}

QComboBox::drop-down {{
    border: none;
    width: 22px;
}}

QComboBox::down-arrow {{
    image: none;
    border-left: 5px solid transparent;
    border-right: 5px solid transparent;
    border-top: 6px solid {c['text_secondary']};
    margin-right: 8px;
}}

QComboBox QAbstractItemView {{
    /* the popup must clearly float above the page */
    background: #252525;
    border: 1px solid #3F3F3F;
    border-radius: 8px;
    padding: 4px;
    outline: none;
    selection-background-color: {c['accent_press']};
    selection-color: #FFFFFF;
}}

QComboBox QAbstractItemView::item {{
    color: {c['text_primary']};
    background: transparent;
    border: none;
    padding: 8px 12px;
    margin: 1px 2px;
    border-radius: 4px;
    min-height: 22px;
}}

QComboBox QAbstractItemView::item:hover {{
    background: #333333;
    color: {c['text_primary']};
}}

QComboBox QAbstractItemView::item:selected {{
    background: {c['accent_press']};
    color: #FFFFFF;
}}

QSpinBox::up-button, QSpinBox::down-button,
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
    width: 16px;
    background: transparent;
    border: none;
}}

/* ---------- Sliders ---------- */
QSlider::groove:horizontal {{
    height: 4px;
    background: {c['border_strong']};
    border-radius: 2px;
}}

QSlider::sub-page:horizontal {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #4C8DFF, stop:1 #7C5CF5);
    border-radius: 2px;
}}

QSlider::handle:horizontal {{
    background: #FFFFFF;
    width: 14px;
    height: 14px;
    margin: -6px 0;
    border-radius: 7px;
}}

QSlider::handle:horizontal:hover {{
    background: #FFFFFF;
    border: 2px solid {c['neon_green']};
    width: 14px;
    height: 14px;
    margin: -7px 0;
    border-radius: 7px;
}}

/* ---------- Progress ---------- */
QProgressBar {{
    background: {c['bg_hover']};
    border: none;
    border-radius: 5px;
    height: 14px;
    text-align: center;
    color: {c['text_primary']};
    font-size: 11px;
}}

QProgressBar::chunk {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #4C8DFF, stop:1 #7C5CF5);
    border-radius: 5px;
}}

/* ---------- Tabs ---------- */
QTabWidget::pane {{
    border: 1px solid {c['border']};
    border-radius: 8px;
    background: {c['bg_card']};
    top: -1px;
}}

QTabBar::tab {{
    background: transparent;
    color: {c['text_muted']};
    padding: 8px 14px;
    margin-right: 4px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
}}

QTabBar::tab:hover {{
    color: {c['text_primary']};
}}

QTabBar::tab:selected {{
    color: {c['text_primary']};
    background: {c['bg_card']};
    border-bottom: 2px solid {c['neon_green']};
}}

/* ---------- Checkbox ---------- */
QCheckBox {{
    spacing: 8px;
    background: transparent;
}}

QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid {c['border_hover']};
    background: {c['bg_input']};
}}

QCheckBox::indicator:hover {{
    border-color: {c['neon_green']};
}}

QCheckBox::indicator:checked {{
    background: {c['accent_press']};
    border-color: {c['accent_press']};
}}

/* ---------- Scroll / Tooltip ---------- */
QScrollArea {{
    border: none;
    background: transparent;
}}

QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 4px;
}}

QScrollBar::handle:vertical {{
    background: #2E333B;
    border-radius: 4px;
    min-height: 30px;
}}

QScrollBar::handle:vertical:hover {{
    background: #3D434D;
}}

QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{
    background: none;
    height: 0;
}}

QToolTip {{
    background: #2E2E2E;
    color: {c['text_primary']};
    border: 1px solid #444444;
    padding: 6px;
    border-radius: 4px;
}}

/* ---------- Tables ---------- */
QTableWidget, QTreeWidget {{
    background: #1E1E1E;
    border: 1px solid {c['border']};
    border-radius: 8px;
    gridline-color: {c['border']};
}}

QHeaderView::section {{
    background: #262626;
    color: {c['text_secondary']};
    padding: 7px;
    border: none;
    border-bottom: 1px solid {c['border']};
    font-weight: 600;
}}

QTableWidget::item, QTreeWidget::item {{
    padding: 4px;
}}

QTableWidget::item:selected, QTreeWidget::item:selected {{
    background: rgba(38, 128, 235, 0.28);
}}

/* ---------- Quick-download menu ---------- */
QMenu {{
    background: #252525;
    border: 1px solid #3F3F3F;
    border-radius: 8px;
    padding: 4px;
}}

QMenu::item {{
    background: transparent;
    color: {c['text_primary']};
    padding: 9px 20px;
    border-radius: 4px;
    font-size: 13px;
}}

QMenu::item:selected {{
    background: {c['accent_press']};
    color: #FFFFFF;
}}

QMenu::separator {{
    height: 1px;
    background: {c['border_strong']};
    margin: 4px 8px;
}}

/* ---------- Bottom panel ---------- */
QWidget#BottomPanel {{
    background: {c['bg_secondary']};
    border-top: 1px solid #20242B;
}}

QWidget#BottomPanel QLabel#StatusChip {{
    background: transparent;
    border: none;
    padding: 2px 4px;
    color: {c['text_muted']};
    font-size: 11px;
}}

QLabel#Warning {{
    color: {c['warning']};
    font-size: 11px;
    background: transparent;
}}

QLabel#ErrorLabel {{
    color: {c['danger']};
    font-size: 11px;
    background: transparent;
}}

QLabel#OkLabel {{
    color: {c['success']};
    font-size: 11px;
    background: transparent;
}}

/* ---------- Toasts ---------- */
QLabel#ToastOk {{
    background: rgba(30, 30, 30, 0.97);
    border: 1px solid rgba(76, 199, 155, 0.60);
    border-radius: 8px;
    padding: 11px 16px;
    color: {c['success']};
    font-size: 13px;
    font-weight: 600;
}}

QLabel#ToastErr {{
    background: rgba(30, 30, 30, 0.97);
    border: 1px solid rgba(227, 72, 80, 0.60);
    border-radius: 8px;
    padding: 11px 16px;
    color: #FF7B81;
    font-size: 13px;
    font-weight: 600;
}}
"""

    if scale != 1.0:
        import re as _re

        def _bump(m):
            return "font-size: %dpx" % max(9, round(int(m.group(1)) * scale))

        css = _re.sub(r"font-size: (\d+)px", _bump, css)
    return css
