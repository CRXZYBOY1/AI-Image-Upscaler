"""Luxe round 2: glow CTAs, rounder corners, acrylic glass surfaces."""
from __future__ import annotations

from pathlib import Path


def once(s: str, old: str, new: str, label: str) -> str:
    c = s.count(old)
    assert c == 1, f"{label}: {c}"
    return s.replace(old, new)


# ---------- 1) soft glow on the two primary CTAs
m = Path("app/ui/main_window.py")
s = m.read_text(encoding="utf-8")
s = once(s, '''        self.add_image_btn = QPushButton()
        self.add_image_btn.setObjectName("Primary")
        self.add_image_btn.setCursor(Qt.PointingHandCursor)
        self.add_image_btn.setMinimumHeight(38)''',
'''        self.add_image_btn = QPushButton()
        self.add_image_btn.setObjectName("Primary")
        self.add_image_btn.setCursor(Qt.PointingHandCursor)
        self.add_image_btn.setMinimumHeight(38)
        from app.ui.effects import add_soft_glow

        add_soft_glow(self.add_image_btn)''', "add-image glow")
s = once(s, '''        self.start_btn = QPushButton()
        self.start_btn.setObjectName("Primary")
        self.start_btn.setCursor(Qt.PointingHandCursor)
        self.start_btn.setMinimumHeight(42)''',
'''        self.start_btn = QPushButton()
        self.start_btn.setObjectName("Primary")
        self.start_btn.setCursor(Qt.PointingHandCursor)
        self.start_btn.setMinimumHeight(42)
        from app.ui.effects import add_soft_glow as _glow

        _glow(self.start_btn, blur=34, alpha=130)''', "start glow")
m.write_text(s, encoding="utf-8")
print("glow wired")

# ---------- 2) rounder corners everywhere
t = Path("app/ui/theme.py")
u = t.read_text(encoding="utf-8")
radii = [
    ('    border-radius: 14px;\n}}\n\n/* colour-coded inspector', '    border-radius: 18px;\n}}\n\n/* colour-coded inspector', "card 18"),
    ('QPushButton#Primary {{\n    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,\n        stop:0 #2F6FE4, stop:1 #6D4FD8);\n    color: #FFFFFF;\n    font-weight: 700;\n    border: none;\n    border-radius: 8px;',
     'QPushButton#Primary {{\n    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,\n        stop:0 #2F6FE4, stop:1 #6D4FD8);\n    color: #FFFFFF;\n    font-weight: 700;\n    border: none;\n    border-radius: 11px;', "primary 11"),
    ('QFrame#Toolbar {{\n    background: #15181E;\n    border: 1px solid #24272F;\n    border-radius: 12px;\n}}',
     'QFrame#Toolbar {{\n    background: rgba(21, 24, 30, 0.92);\n    border: 1px solid #2A2E37;\n    border-radius: 16px;\n}}', "toolbar glass"),
    ('QFrame#Toolbar QPushButton {{\n    background: transparent;\n    border: none;\n    padding: 6px 12px;\n    color: #C0C0C0;\n    border-radius: 6px;',
     'QFrame#Toolbar QPushButton {{\n    background: transparent;\n    border: none;\n    padding: 6px 12px;\n    color: #C0C0C0;\n    border-radius: 9px;', "toolbar btn 9"),
    ('QFrame#ToolbarGroup {{\n    background: #1F232B;\n    border-radius: 9px;\n}}',
     'QFrame#ToolbarGroup {{\n    background: #1F232B;\n    border-radius: 11px;\n}}', "group 11"),
    ('QFrame#ToolbarGroup QPushButton {{\n    padding: 5px 10px;\n    border-radius: 6px;\n}}',
     'QFrame#ToolbarGroup QPushButton {{\n    padding: 5px 10px;\n    border-radius: 8px;\n}}', "group btn 8"),
    ('QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit {{\n    background: {c[\'bg_input\']};\n    border: 1px solid #2A2E36;\n    border-radius: 8px;',
     'QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit {{\n    background: {c[\'bg_input\']};\n    border: 1px solid #2A2E36;\n    border-radius: 10px;', "input 10"),
    ('QPushButton {{\n    background: #2D2D2D;\n    border: 1px solid #444444;\n    border-radius: 6px;',
     'QPushButton {{\n    background: #2D2D2D;\n    border: 1px solid #444444;\n    border-radius: 9px;', "button 9"),
    ('QPushButton#Segment {{\n    background: #1F1F1F;\n    border: 1px solid {c[\'border_strong\']};\n    border-radius: 6px;',
     'QPushButton#Segment {{\n    background: #1F1F1F;\n    border: 1px solid {c[\'border_strong\']};\n    border-radius: 9px;', "segment 9"),
    ('QFrame#ModeTile {{\n    background: #1F1F1F;\n    border: 1px solid {c[\'border\']};\n    border-radius: 8px;',
     'QFrame#ModeTile {{\n    background: #1F1F1F;\n    border: 1px solid {c[\'border\']};\n    border-radius: 12px;', "tile 12"),
    ('QPushButton#NavItem {{\n    text-align: left;\n    padding: 9px 10px;\n    margin: 2px 2px;\n    border: 1px solid transparent;\n    border-radius: 6px;',
     'QPushButton#NavItem {{\n    text-align: left;\n    padding: 9px 10px;\n    margin: 2px 2px;\n    border: 1px solid transparent;\n    border-radius: 9px;', "nav 9"),
    ('QFrame#HistoryCard {{\n    background: {c[\'bg_card\']};\n    border: 1px solid {c[\'border\']};\n    border-radius: 8px;',
     'QFrame#HistoryCard {{\n    background: {c[\'bg_card\']};\n    border: 1px solid {c[\'border\']};\n    border-radius: 12px;', "history 12"),
    ('QFrame#ToggleRow {{\n    background: #1F1F1F;\n    border: 1px solid {c[\'border\']};\n    border-radius: 8px;',
     'QFrame#ToggleRow {{\n    background: #1F1F1F;\n    border: 1px solid {c[\'border\']};\n    border-radius: 11px;', "toggle 11"),
]
for old, new, label in radii:
    u = once(u, old, new, label)
t.write_text(u, encoding="utf-8")
print("radii bumped")

# ---------- 3) frosted glass: dialog + splash + translucent chrome strips
w = Path("app/ui/widgets.py")
s = w.read_text(encoding="utf-8")
s = once(s, '''        self._path = str(path)
        # QDialog is a separate window: it must carry the app stylesheet
        # explicitly or it renders in the light OS default
        if parent is not None and parent.styleSheet():
            self.setStyleSheet(parent.styleSheet())
        self.setObjectName("HistoryPreview")''',
'''        self._path = str(path)
        # QDialog is a separate window: it must carry the app stylesheet
        # explicitly or it renders in the light OS default
        if parent is not None and parent.styleSheet():
            self.setStyleSheet(parent.styleSheet())
        # frosted-glass card: frameless, translucent, real acrylic blur behind
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        from app.ui.effects import enable_acrylic

        enable_acrylic(self, tint_alpha=0xAA)
        self.setObjectName("HistoryPreview")''', "glass dialog")
s = once(s, '''        frame = QPainterPath()
        frame.addRoundedRect(target, radius, radius)''',
'''        frame = QPainterPath()
        frame.addRoundedRect(target, 12.0, 12.0)''', "canvas radius 12")
s = once(s, "        radius = 8.0", "        radius = 12.0", "canvas shadow radius")
w.write_text(s, encoding="utf-8")
print("widgets glass patched")

sp = Path("app/ui/splash.py")
s = sp.read_text(encoding="utf-8")
s = once(s, "        self._fade = QGraphicsOpacityEffect(self)",
'''        self._fade = QGraphicsOpacityEffect(self)
        # frosted glass over the desktop while the engine boots
        from app.ui.effects import enable_acrylic

        enable_acrylic(self, tint_alpha=0x99)''', "splash acrylic")
s = once(s, 'p.fillPath(path, QColor("#0B0D11"))',
         'p.fillPath(path, QColor(11, 13, 17, 205))', "splash glass fill")
s = once(s, 'p.setPen(QColor("#23262C"))',
         'p.setPen(QColor(255, 255, 255, 26))', "splash glass rim")
sp.write_text(s, encoding="utf-8")
print("splash glass patched")

# chrome strips become translucent glass tints
t = Path("app/ui/theme.py")
u = t.read_text(encoding="utf-8")
u = once(u, 'QWidget#TopBar {{\n    background: {c[\'bg_secondary\']};\n    border-bottom: 1px solid #20242B;\n}}',
         'QWidget#TopBar {{\n    background: rgba(18, 20, 25, 0.92);\n    border-bottom: 1px solid #20242B;\n}}', "topbar glass")
u = once(u, 'QWidget#InspectorFooter {{\n    background: {c[\'bg_secondary\']};\n    border-top: 1px solid #20242B;\n}}',
         'QWidget#InspectorFooter {{\n    background: rgba(18, 20, 25, 0.92);\n    border-top: 1px solid #20242B;\n}}', "footer glass")
u = once(u, 'QDialog#HistoryPreview {{\n    background: {c[\'bg_card\']};\n}}',
         'QDialog#HistoryPreview {{\n    background: rgba(19, 22, 28, 0.86);\n    border: 1px solid rgba(255, 255, 255, 0.10);\n    border-radius: 18px;\n}}', "dialog glass qss")
t.write_text(u, encoding="utf-8")
print("theme glass patched")
