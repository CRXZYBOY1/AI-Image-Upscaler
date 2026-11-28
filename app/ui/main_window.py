"""Main window: sidebar, workspace, right settings panel, bottom status panel."""
from __future__ import annotations

import logging
import sys
import time
from collections import deque

import numpy as np
from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QPoint,
    QPropertyAnimation,
    QSize,
    Qt,
    QThreadPool,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QAction,
    QDragEnterEvent,
    QDropEvent,
    QGuiApplication,
    QIcon,
    QKeySequence,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QDoubleSpinBox,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app.ai_engine.engine import Mode
from app.core.i18n import t, thai_error
from app.core.state import AppState
from app.print_engine.analyzer import Verdict
from app.ui.theme import qss
from app.ui.widgets import (
    Card,
    ImageCanvas,
    LabeledSlider,
    NoWheelComboBox,
    NoWheelDoubleSpinBox,
    NoWheelSpinBox,
)

log = logging.getLogger(__name__)

NAV_KEYS = [
    ("nav_upscaler", "upscaler"),
    ("nav_history", "history"),
    ("nav_enhance", "enhance"),
    ("nav_print_size", "print"),
    ("nav_color", "color"),
    ("nav_export", "export"),
    ("nav_models", "models"),
    ("nav_settings", "settings"),
]


class _DropOverlay(QWidget):
    """Neon 'drop here' layer shown while a file is dragged over the canvas."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def paintEvent(self, _ev):
        from PySide6.QtGui import QColor, QPainter, QPen

        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect().adjusted(8, 8, -8, -8)
        p.setPen(QPen(QColor("#2680EB"), 3, Qt.DashLine))
        p.setBrush(QColor(38, 128, 235, 30))
        p.drawRoundedRect(r, 16, 16)
        p.setPen(QColor("#8CC3FF"))
        f = p.font()
        f.setPointSize(13)
        f.setBold(True)
        p.setFont(f)
        p.drawText(self.rect(), Qt.AlignCenter, t("drop_here"))


class DropArea(QWidget):
    """Drop target that wraps the canvas."""
    dropped = Signal(str)

    def __init__(self, canvas: ImageCanvas, parent=None):
        super().__init__(parent)
        self.canvas = canvas
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(canvas)
        self.setAcceptDrops(True)
        self._hint = QLabel()
        self._hint.setAlignment(Qt.AlignCenter)
        self._hint.setObjectName("Hint")
        self._overlay = _DropOverlay(self)
        self._overlay.hide()

    def set_hint(self, text: str):
        self._hint.setText(text)

    def set_drag_over(self, on: bool):
        if on:
            self._overlay.setGeometry(self.rect())
            self._overlay.raise_()
            self._overlay.show()
        else:
            self._overlay.hide()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if self._overlay.isVisible():
            self._overlay.setGeometry(self.rect())

    def dragEnterEvent(self, ev: QDragEnterEvent):
        if ev.mimeData().hasUrls():
            self.set_drag_over(True)
            ev.acceptProposedAction()

    def dragLeaveEvent(self, ev):
        self.set_drag_over(False)
        super().dragLeaveEvent(ev)

    def dropEvent(self, ev: QDropEvent):
        self.set_drag_over(False)
        for url in ev.mimeData().urls():
            p = url.toLocalFile()
            if p:
                self.dropped.emit(p)
                ev.acceptProposedAction()
                return


def fitted_window_size(scr_w: int, scr_h: int, saved_w: int, saved_h: int) -> tuple[int, int]:
    """Window size for this session: the remembered size, clamped so it
    always fits the customer's screen (720p laptops up to 4K monitors).
    First run (nothing saved) opens at the designed 1560x960."""
    w, h = int(saved_w or 0), int(saved_h or 0)
    if not w or not h:
        w, h = 1560, 960
    return min(w, int(scr_w * 0.96)), min(h, int(scr_h * 0.96))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.state = AppState()
        from app.core.constants import APP_NAME

        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(QSize(1024, 620))
        self._restore_window_size()
        self.setStyleSheet(qss(self.state.settings.font_scale))
        from app.core.constants import APP_ICON

        if APP_ICON.exists():
            self.setWindowIcon(QIcon(str(APP_ICON)))
        self.worker = None
        self.export_worker = None
        self.enhance_worker = None
        self.color_worker = None
        self.download_worker = None
        self._tile_times = deque(maxlen=6)  # recent tile timestamps → ETA
        self._last_export_path: str | None = None

        self._build_ui()
        self.current_page = "upscaler"
        self.retranslate_ui()
        self._apply_nav_mode()
        self._connect()
        self._refresh_hardware_chips()

        # periodic resource readout
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._refresh_hardware_chips)
        self.timer.start(5000)

        # auto-update check shortly after the window is up (auto_update_check on)
        self._update_worker = None
        self._update_dl_worker = None
        self._update_forced = False
        QTimer.singleShot(3500, self._auto_update_check)

    # ================================================================ UI build
    def _build_ui(self):
        # numeric fields must show Arabic digits (14.0, not ๑๔.๐) regardless
        # of the system locale — print shops work in plain numbers
        from PySide6.QtCore import QLocale

        self.setLocale(QLocale(QLocale.English))
        central = QWidget()
        central.setObjectName("Root")
        self.setCentralWidget(central)
        # outer column: [ sidebar | splitter ] on top, bottom status bar beneath
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # ---- top app bar: brand, version, language — app chrome, so the
        # sidebar stays a pure workspace rail
        from app.core.constants import APP_ICON

        self.topbar = QWidget()
        self.topbar.setObjectName("TopBar")
        self.topbar.setFixedHeight(56)
        tl = QHBoxLayout(self.topbar)
        tl.setContentsMargins(16, 8, 14, 8)
        tl.setSpacing(10)
        tlogo = QLabel()
        tlogo.setObjectName("BrandLogo")
        if APP_ICON.exists():
            tlogo.setPixmap(QIcon(str(APP_ICON)).pixmap(30, 30))
        tlogo.setFixedSize(30, 30)
        tlogo.setScaledContents(True)
        tlogo.installEventFilter(self)  # playful hop on hover (one small delight)
        self._brand_logo = tlogo
        tl.addWidget(tlogo)
        self.brand = QLabel("CZ-UPSCALER")
        self.brand.setObjectName("Brand")
        tl.addWidget(self.brand)
        self.brand_sub = QLabel("PRINT STUDIO")
        self.brand_sub.setObjectName("BrandSub")
        tl.addWidget(self.brand_sub)
        tl.addStretch(1)
        self.top_ver = QLabel("")
        self.top_ver.setObjectName("VersionChip")
        tl.addWidget(self.top_ver)
        self.lang_btn = QPushButton("EN / ไทย")
        self.lang_btn.setObjectName("TopBtn")
        self.lang_btn.setCursor(Qt.PointingHandCursor)
        tl.addWidget(self.lang_btn)
        outer.addWidget(self.topbar, 0)

        top = QWidget()
        root = QHBoxLayout(top)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        outer.addWidget(top, 1)

        # ---- workspace rail: add-image CTA + grouped navigation
        self.sidebar = QWidget()
        self.sidebar.setObjectName("Sidebar")
        self.sidebar.setFixedWidth(232)
        sl = QVBoxLayout(self.sidebar)
        sl.setContentsMargins(10, 12, 10, 12)
        sl.setSpacing(3)
        # every job starts here — the one primary CTA that never moves
        self.add_image_btn = QPushButton()
        self.add_image_btn.setObjectName("Primary")
        self.add_image_btn.setCursor(Qt.PointingHandCursor)
        self.add_image_btn.setMinimumHeight(38)
        from app.ui.effects import add_soft_glow

        add_soft_glow(self.add_image_btn)
        self.add_image_btn.clicked.connect(self.choose_file)
        sl.addWidget(self.add_image_btn)
        sl.addSpacing(6)
        self.nav_buttons: dict[str, QPushButton] = {}
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_group_labels: dict[str, tuple[QLabel, tuple[str, ...]]] = {}
        from app.ui.icons import icon_pixmap as _nav_pm

        # one soft hue per tool — colourful like a pro tool rail, but all
        # icons keep the same stroke weight and saturation family
        _NAV_ICONS = {
            "upscaler": ("bolt", "#6EA8FE"),
            "history": ("clock", "#6FD3C7"),
            "enhance": ("image", "#C4B5FD"),
            "print": ("ruler", "#F5C26B"),
            "color": ("palette", "#F0A6D8"),
            "export": ("upload", "#7FD9B5"),
            "models": ("cpu", "#9BE28A"),
            "settings": ("gear", "#9AA7B4"),
        }
        for gkey, pages in (
            ("nav_group_main", ("upscaler", "history")),
            ("nav_group_tools", ("enhance", "print", "color", "export")),
            ("nav_group_system", ("models", "settings")),
        ):
            glbl = QLabel()
            glbl.setObjectName("NavGroup")
            sl.addWidget(glbl)
            self.nav_group_labels[gkey] = (glbl, pages)
            for page in pages:
                b = QPushButton()
                b.setObjectName("NavItem")
                b.setCheckable(True)
                b.setCursor(Qt.PointingHandCursor)
                b.page = page
                _nav_spec = _NAV_ICONS.get(page)
                if _nav_spec:
                    _icon_name, _tint = _nav_spec
                    b.setIcon(QIcon(_nav_pm(_icon_name, _tint, 16)))
                    b.setIconSize(QSize(16, 16))
                self.nav_group.addButton(b)
                self.nav_buttons[page] = b
                sl.addWidget(b)
        sl.addStretch(1)
        # "more tools" disclosure: simple mode hides the specialist pages
        self.nav_more_btn = QPushButton()
        self.nav_more_btn.setObjectName("NavItem")
        self.nav_more_btn.setCheckable(True)
        self.nav_more_btn.setCursor(Qt.PointingHandCursor)
        self.nav_more_btn.toggled.connect(self._on_nav_more)
        sl.addWidget(self.nav_more_btn)
        # developer credit — always visible, quiet corner
        self.credit_lbl = QLabel()
        self.credit_lbl.setObjectName("Credit")
        self.credit_lbl.setAlignment(Qt.AlignCenter)
        sl.addWidget(self.credit_lbl)
        root.addWidget(self.sidebar)

        # ---- main splitter: center workspace | right panel
        self.splitter = QSplitter(Qt.Horizontal)
        root.addWidget(self.splitter, 1)

        # ---- center
        # The toolbar lives on `self` (not a throwaway local widget) so its
        # buttons cannot be garbage-collected when this function returns.
        self.toolbar_widget = QWidget()
        cl = QVBoxLayout(self.toolbar_widget)
        cl.setContentsMargins(16, 14, 10, 12)
        cl.setSpacing(10)

        # toolbar: a quiet floating surface with grouped controls
        tb = QFrame()
        tb.setObjectName("Toolbar")
        bar = QHBoxLayout(tb)
        bar.setContentsMargins(6, 5, 6, 5)
        bar.setSpacing(2)

        def _sep():
            line = QFrame()
            line.setObjectName("ToolbarSep")
            line.setFixedSize(1, 18)
            bar.addSpacing(4)
            bar.addWidget(line)
            bar.addSpacing(4)

        self.open_btn = QPushButton()
        self.open_btn.setCursor(Qt.PointingHandCursor)
        bar.addWidget(self.open_btn)
        # remove the current image from the workspace (file on disk untouched)
        self.clear_btn = QPushButton()
        self.clear_btn.setCursor(Qt.PointingHandCursor)
        self.clear_btn.clicked.connect(self.clear_image)
        self.clear_btn.setEnabled(False)
        bar.addWidget(self.clear_btn)
        _sep()
        self.view_original_btn = QPushButton()
        self.view_original_btn.setCheckable(True)
        self.view_original_btn.setCursor(Qt.PointingHandCursor)
        bar.addWidget(self.view_original_btn)
        self.split_btn = QPushButton()
        self.split_btn.setCheckable(True)
        self.split_btn.setCursor(Qt.PointingHandCursor)
        bar.addWidget(self.split_btn)
        bar.addStretch(1)
        # zoom lives in its own pill so the numbers read as one instrument
        self.zoom_group = QFrame()
        self.zoom_group.setObjectName("ToolbarGroup")
        zg = QHBoxLayout(self.zoom_group)
        zg.setContentsMargins(2, 1, 2, 1)
        zg.setSpacing(0)
        self.zoom_out_btn = QPushButton("−")
        self.zoom_out_btn.setFixedWidth(34)
        self.zoom_out_btn.setCursor(Qt.PointingHandCursor)
        self.zoom_fit_btn = QPushButton("Fit")
        self.zoom_fit_btn.setCursor(Qt.PointingHandCursor)
        self.zoom_100_btn = QPushButton("100%")
        self.zoom_100_btn.setCursor(Qt.PointingHandCursor)
        self.zoom_in_btn = QPushButton("+")
        self.zoom_in_btn.setFixedWidth(34)
        self.zoom_in_btn.setCursor(Qt.PointingHandCursor)
        for b in (self.zoom_out_btn, self.zoom_fit_btn, self.zoom_100_btn, self.zoom_in_btn):
            zg.addWidget(b)
        bar.addWidget(self.zoom_group)

        # glyphs for the view controls — icons read faster than labels alone
        from app.ui.icons import icon as _ticon

        for _b, _name in (
            (self.open_btn, "folder"),
            (self.clear_btn, "x"),
            (self.view_original_btn, "eye"),
            (self.split_btn, "split"),
        ):
            _b.setIcon(_ticon(_name, "#A9B7C6", 16))
            _b.setIconSize(QSize(16, 16))
        cl.addWidget(tb)

        # canvas + drop
        self.canvas = ImageCanvas()
        self.drop_area = DropArea(self.canvas)
        self.drop_area.set_hint(t("drop_hint"))
        cl.addWidget(self.drop_area, 1)

        # pages stack (toolbar+canvas view for the upscaler page, lists elsewhere)
        self.pages = QStackedWidget()
        self.pages.addWidget(self.toolbar_widget)  # index 0 = canvas
        self.pages.addWidget(self._build_history_page())
        self.pages.addWidget(self._build_enhance_page())
        self.pages.addWidget(self._build_print_page())
        self.pages.addWidget(self._build_color_page())
        self.pages.addWidget(self._build_export_page())
        self.pages.addWidget(self._build_models_page())
        self.pages.addWidget(self._build_settings_page())
        # soft fade when switching pages instead of an abrupt jump
        from PySide6.QtWidgets import QGraphicsOpacityEffect

        self._pages_fade = QGraphicsOpacityEffect(self.pages)
        self._pages_fade.setOpacity(1.0)
        self.pages.setGraphicsEffect(self._pages_fade)
        self._pages_anim = QPropertyAnimation(self._pages_fade, b"opacity", self)
        self._pages_anim.setDuration(170)
        self._pages_anim.setEasingCurve(QEasingCurve.OutCubic)
        self.splitter.addWidget(self.pages)

        # ---- right inspector: scrollable controls + a docked action footer,
        # so "start" never scrolls out of reach
        self.inspector = QWidget()
        insp = QVBoxLayout(self.inspector)
        insp.setContentsMargins(0, 0, 0, 0)
        insp.setSpacing(0)
        self.right = QScrollArea()
        self.right.setWidgetResizable(True)
        right_content = QWidget()
        rl = QVBoxLayout(right_content)
        rl.setContentsMargins(8, 12, 12, 12)
        rl.setSpacing(10)
        self._build_right_panel(rl)
        rl.addStretch(1)
        self.right.setWidget(right_content)
        insp.addWidget(self.right, 1)

        self.inspector_footer = QWidget()
        self.inspector_footer.setObjectName("InspectorFooter")
        fl = QVBoxLayout(self.inspector_footer)
        fl.setContentsMargins(8, 10, 12, 12)
        fl.setSpacing(8)
        # pops up only when print QC flagged the result: one click swaps to the
        # no-GAN safe model and re-runs the job (ตรวจงานอัตโนมัติ)
        self.qc_fix_btn = QPushButton()
        self.qc_fix_btn.setObjectName("Accent")
        self.qc_fix_btn.setCursor(Qt.PointingHandCursor)
        self.qc_fix_btn.setVisible(False)
        self.qc_fix_btn.clicked.connect(self._qc_fix_rerun)
        fl.addWidget(self.qc_fix_btn)
        # one-click download with a quick format choice (full options in Export)
        self.download_btn = QPushButton()
        self.download_btn.setObjectName("Accent")
        self.download_btn.setCursor(Qt.PointingHandCursor)
        self.download_btn.setVisible(False)
        self.download_btn.clicked.connect(self._quick_download)
        fl.addWidget(self.download_btn)
        self.start_btn = QPushButton()
        self.start_btn.setObjectName("Primary")
        self.start_btn.setCursor(Qt.PointingHandCursor)
        self.start_btn.setMinimumHeight(42)
        from app.ui.effects import add_soft_glow as _glow

        _glow(self.start_btn, blur=34, alpha=130)
        fl.addWidget(self.start_btn)
        insp.addWidget(self.inspector_footer, 0)

        # fixed width = its content width: squeezing it only adds a horizontal
        # scrollbar and clipped fields (the page content is what must shrink)
        self.inspector.setFixedWidth(340)
        self.splitter.addWidget(self.inspector)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 0)
        self.splitter.setSizes([10000, 340])

        # ---- bottom panel
        self.bottom = QWidget()
        self.bottom.setObjectName("BottomPanel")
        bl = QHBoxLayout(self.bottom)
        bl.setContentsMargins(16, 10, 16, 10)
        bl.setSpacing(10)
        self.status_label = QLabel()
        self.status_label.setObjectName("StatusChip")
        bl.addWidget(self.status_label)
        self.device_label = QLabel()
        self.device_label.setObjectName("StatusChip")
        bl.addWidget(self.device_label)
        self.mem_label = QLabel()
        self.mem_label.setObjectName("StatusChip")
        bl.addWidget(self.mem_label)
        self.progress = QProgressBar()
        self.progress.setTextVisible(True)
        self.progress.setFixedWidth(280)
        bl.addWidget(self.progress)
        self.cancel_btn = QPushButton()
        self.cancel_btn.setObjectName("Danger")
        self.cancel_btn.setEnabled(False)
        bl.addWidget(self.cancel_btn)
        self.msg_label = QLabel()
        self.msg_label.setObjectName("Warning")
        self.msg_label.setWordWrap(True)
        bl.addWidget(self.msg_label, 1)
        outer.addWidget(self.bottom, 0)

        self.open_shortcut = QAction(self)
        self.open_shortcut.setShortcut(QKeySequence("Ctrl+O"))
        self.addAction(self.open_shortcut)
        self.zoom_shortcut = QAction(self)
        self.zoom_shortcut.setShortcut(QKeySequence("Ctrl+0"))
        self.addAction(self.zoom_shortcut)

    # ---------------------------------------------------------------- right panel
    def _build_right_panel(self, rl):
        from PySide6.QtWidgets import QCheckBox, QComboBox, QGridLayout, QSpinBox
        from app.ui.widgets import (
            Card,
            LabeledSlider,
            PresetTile,
            SectionLabel,
            Segmented,
            ToggleRow,
        )

        # --- panel title
        self.panel_title = QLabel()
        self.panel_title.setObjectName("PanelTitle")
        rl.addWidget(self.panel_title)

        # --- print target (the one thing a print shop must set) ---
        tg = Card(t("print_target"), icon="ruler", icon_color="#6EA8FE")
        tg.setProperty("accent", "blue")
        self.print_card = tg
        tb = tg.body
        g2 = QGridLayout()
        g2.setHorizontalSpacing(8)
        g2.setVerticalSpacing(8)
        self.lbl_w = QLabel()
        self.w_spin = NoWheelDoubleSpinBox()
        self.w_spin.setRange(0.5, 2000.0)
        self.w_spin.setDecimals(2)
        self.w_spin.setSingleStep(1.0)
        self.w_spin.setSuffix(" cm")
        g2.addWidget(self.lbl_w, 0, 0)
        g2.addWidget(self.w_spin, 0, 1)
        self.lbl_h = QLabel()
        self.h_spin = NoWheelDoubleSpinBox()
        self.h_spin.setRange(0.5, 2000.0)
        self.h_spin.setDecimals(2)
        self.h_spin.setSingleStep(1.0)
        self.h_spin.setSuffix(" cm")
        g2.addWidget(self.lbl_h, 1, 0)
        g2.addWidget(self.h_spin, 1, 1)
        self.lbl_dpi = QLabel()
        self.dpi_combo = NoWheelComboBox()
        from app.core.constants import DPI_CHOICES

        for d in DPI_CHOICES:
            self.dpi_combo.addItem(f"{d} DPI", d)
        g2.addWidget(self.lbl_dpi, 2, 0)
        g2.addWidget(self.dpi_combo, 2, 1)
        tb.addLayout(g2)
        self.panel_px_readout = QLabel()
        self.panel_px_readout.setObjectName("Hint")
        self.panel_px_readout.setWordWrap(True)
        tb.addWidget(self.panel_px_readout)
        rl.addWidget(tg)

        # --- work mode: three big tiles (icon + name + one line) instead of a
        # dropdown — fewer choices, an obvious decision, and the best model
        # for the job is chosen automatically inside each mode. The combo
        # below stays as the state holder (signals, restore, audit); hidden.
        mode_card = Card(t("work_mode"), icon="megaphone", icon_color="#C4B5FD")
        mode_card.setProperty("accent", "violet")
        self.mode_card = mode_card
        mb = mode_card.body
        self.work_combo = NoWheelComboBox()
        self.work_combo.addItem(t("quick_sign"), "sign")
        self.work_combo.addItem(t("quick_sticker"), "sticker")
        self.work_combo.addItem(t("quick_photo"), "photo")
        self.work_combo.addItem(t("quick_old_photo"), "old_photo")
        self.work_combo.setVisible(False)
        rl.addWidget(self.work_combo)
        from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QVBoxLayout

        self.work_tiles: dict[str, QPushButton] = {}
        self.work_tile_labels: dict[str, tuple[QLabel, QLabel]] = {}
        self._work_tile_group = QButtonGroup(self)
        self._work_tile_group.setExclusive(True)
        from PySide6.QtWidgets import QGridLayout

        from app.ui.icons import icon_pixmap

        mode_grid = QGridLayout()
        mode_grid.setSpacing(8)
        for i, (key, icon_name, tint) in enumerate((
            ("sign", "megaphone", "#6EA8FE"),
            ("sticker", "tag", "#F5C26B"),
            ("photo", "camera", "#7FD9B5"),
            ("old_photo", "clock", "#C4B5FD"),
        )):
            from app.core.i18n import wrap_thai

            btn = QPushButton()
            btn.setObjectName("ModeTile")
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setMinimumHeight(78)
            body = QVBoxLayout(btn)
            body.setContentsMargins(10, 8, 10, 9)
            body.setSpacing(4)
            row = QHBoxLayout()
            row.setSpacing(8)
            icon_lbl = QLabel()
            icon_lbl.setObjectName("ModeTileIcon")
            icon_lbl.setPixmap(icon_pixmap(icon_name, tint, 18))
            icon_lbl.setFixedSize(18, 18)
            icon_lbl.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            row.addWidget(icon_lbl)
            title_lbl = QLabel(wrap_thai(t("tile_" + key)))
            title_lbl.setObjectName("ModeTileTitle")
            title_lbl.setWordWrap(True)
            title_lbl.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            row.addWidget(title_lbl, 1)
            body.addLayout(row)
            # the description stays visible — it is how a new user picks the
            # right mode — wrapped for Thai (no inter-word spaces)
            desc_lbl = QLabel(wrap_thai(t("tile_" + key + "_desc")))
            desc_lbl.setObjectName("ModeTileDesc")
            desc_lbl.setWordWrap(True)
            desc_lbl.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            body.addWidget(desc_lbl)
            btn.setToolTip(t("tile_" + key + "_desc"))
            btn.clicked.connect(lambda checked=False, k=key: self._on_work_tile(k))
            self._work_tile_group.addButton(btn)
            self.work_tiles[key] = btn
            self.work_tile_labels[key] = (title_lbl, desc_lbl)
            mode_grid.addWidget(btn, i // 2, i % 2)
        mb.addLayout(mode_grid)
        self.work_combo.currentIndexChanged.connect(self._sync_work_tiles)
        self._sync_work_tiles()
        rl.addWidget(mode_card)

        # --- finishing card: the controls the shop actually touches
        tune_card = Card(t("tuning"), icon="sparkle", icon_color="#F5C26B")
        tune_card.setProperty("accent", "amber")
        self.tune_card = tune_card
        ub = tune_card.body
        self.lbl_scale = SectionLabel()
        ub.addWidget(self.lbl_scale)
        self.scale_seg = Segmented(
            [("auto", t("scale_auto")), ("1", "1x"), ("2", "2x"), ("4", "4x"), ("8", "8x")],
            "auto",
        )
        ub.addWidget(self.scale_seg)

        # --- sharpness (the whole point of the app — never bury it in a menu;
        # each preset seeds it, the customer can then push it further)
        self.lbl_sharpen = SectionLabel()
        ub.addWidget(self.lbl_sharpen)
        self.sharpen_slider = LabeledSlider(
            t("sharpen"), 0.0, 1.0, float(self.state.settings.sharpen or 0.0), "%"
        )
        self.sharpen_slider.valueChanged.connect(self._on_sharpen_changed)
        ub.addWidget(self.sharpen_slider)

        # --- protection toggles
        self.face_toggle = ToggleRow(t("face_protection"), t("face_protection_desc"))
        self.face_toggle.switch.toggled.connect(self._on_face_toggle)
        ub.addWidget(self.face_toggle)
        self.alpha_toggle = ToggleRow(t("keep_alpha"), t("keep_alpha_desc"))
        ub.addWidget(self.alpha_toggle)
        rl.addWidget(tune_card)

        # --- advanced disclosure (collapsed) ---
        self.advanced_toggle = QPushButton()
        self.advanced_toggle.setObjectName("NavItem")
        self.advanced_toggle.setCheckable(True)
        self.advanced_toggle.setChecked(False)
        self.advanced_toggle.setCursor(Qt.PointingHandCursor)
        rl.addWidget(self.advanced_toggle)

        self.advanced_panel = QWidget()
        al = QVBoxLayout(self.advanced_panel)
        al.setContentsMargins(0, 2, 0, 0)
        al.setSpacing(8)

        # --- AI model override (advanced: the main panel picks the sharpest
        # model per job type automatically; this is for manual overrides)
        self.lbl_model = SectionLabel()
        al.addWidget(self.lbl_model)
        self.model_override = NoWheelComboBox()
        self._fill_model_override()
        al.addWidget(self.model_override)

        # --- use AI toggle
        self.ai_toggle = ToggleRow(t("use_ai"), t("use_ai_desc"), checked=True)
        al.addWidget(self.ai_toggle)

        # --- AI engine
        self.lbl_engine = QLabel()
        self.lbl_engine.setObjectName("Hint")
        al.addWidget(self.lbl_engine)
        self.engine_combo = NoWheelComboBox()
        self.engine_combo.addItem(t("engine_auto"), "auto")
        self.engine_combo.addItem(t("engine_cuda"), "cuda")
        self.engine_combo.addItem(t("engine_cpu"), "cpu")
        al.addWidget(self.engine_combo)

        # preset selection is automatic (content-based suggestion on load);
        # manual override lives in the mode/model combos below.
        self.preset_note = QLabel()
        self.preset_note.setObjectName("Hint")
        self.preset_note.setWordWrap(True)
        al.addWidget(self.preset_note)

        # --- compare toggle
        self.compare_toggle = ToggleRow(t("compare_after"), t("compare_after_desc"), checked=True)
        al.addWidget(self.compare_toggle)

        self.lbl_noise = SectionLabel()
        al.addWidget(self.lbl_noise)
        self.noise_seg = Segmented(
            [
                ("none", t("noise_none")),
                ("light", t("noise_light")),
                ("medium", t("noise_medium")),
                ("heavy", t("noise_heavy")),
                ("max", t("noise_max")),
            ],
            "light",
        )
        al.addWidget(self.noise_seg)

        self.save_toggle = ToggleRow(t("save_mode"), t("save_mode_desc"))
        al.addWidget(self.save_toggle)

        self.text_toggle = ToggleRow(t("text_protection"), checked=True)
        al.addWidget(self.text_toggle)

        self.lbl_tile = SectionLabel()
        al.addWidget(self.lbl_tile)
        self.tile_hint = QLabel()
        self.tile_hint.setObjectName("Hint")
        self.tile_hint.setWordWrap(True)
        al.addWidget(self.tile_hint)
        self.tile_seg = Segmented(
            [("auto", t("scale_auto")), ("128", "128"), ("256", "256"), ("512", "512")],
            "auto",
        )
        al.addWidget(self.tile_seg)

        self.lbl_tta = SectionLabel()
        al.addWidget(self.lbl_tta)
        self.tta_hint = QLabel()
        self.tta_hint.setObjectName("Hint")
        self.tta_hint.setWordWrap(True)
        al.addWidget(self.tta_hint)
        self.tta_seg = Segmented(
            [("0", t("tta_fast")), ("2", "2"), ("4", t("tta_quality"))],
            "0",
        )
        al.addWidget(self.tta_seg)

        self.advanced_panel.setVisible(False)
        rl.addWidget(self.advanced_panel)

        # start / download / QC-fix live in the inspector footer (docked)

    # ---------------------------------------------------------------- pages
    def _build_history_page(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 14, 10, 12)
        lay.setSpacing(10)
        head = QHBoxLayout()
        head_col = QVBoxLayout()
        head_col.setSpacing(2)
        self.history_title = QLabel()
        self.history_title.setObjectName("PanelTitle")
        head_col.addWidget(self.history_title)
        self.history_sub = QLabel()
        self.history_sub.setObjectName("Hint")
        head_col.addWidget(self.history_sub)
        head.addLayout(head_col, 1)
        self.clear_history_btn = QPushButton()
        self.clear_history_btn.setObjectName("Danger")
        self.clear_history_btn.setCursor(Qt.PointingHandCursor)
        self.clear_history_btn.clicked.connect(self._clear_history)
        head.addWidget(self.clear_history_btn)
        lay.addLayout(head)

        self.history_scroll = QScrollArea()
        self.history_scroll.setWidgetResizable(True)
        holder = QWidget()
        self.history_cards = QVBoxLayout(holder)
        self.history_cards.setContentsMargins(0, 0, 6, 0)
        self.history_cards.setSpacing(10)
        self.history_cards.addStretch(1)
        self.history_scroll.setWidget(holder)
        lay.addWidget(self.history_scroll, 1)

        self.history_empty = QLabel()
        self.history_empty.setObjectName("Hint")
        self.history_empty.setAlignment(Qt.AlignCenter)
        self.history_empty.setVisible(True)
        lay.addWidget(self.history_empty)
        return w

    def _build_enhance_page(self):
        """Canvas + one auto-enhance card, in the settings-page card style."""
        from app.ui.widgets import Card

        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 14, 10, 12)
        lay.setSpacing(10)

        head = QVBoxLayout()
        head.setSpacing(2)
        self.enhance_title = QLabel(t("nav_enhance"))
        self.enhance_title.setObjectName("PanelTitle")
        head.addWidget(self.enhance_title)
        self.enhance_sub = QLabel()
        self.enhance_sub.setObjectName("Hint")
        head.addWidget(self.enhance_sub)
        lay.addLayout(head)

        # scrollable body — cards must never be squeezed into overlapping
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        inner_lay = QVBoxLayout(inner)
        inner_lay.setContentsMargins(0, 0, 6, 0)
        inner_lay.setSpacing(10)
        lay.addWidget(scroll, 1)

        self.enhance_canvas = ImageCanvas()
        self.enhance_canvas.setMinimumHeight(360)
        inner_lay.addWidget(self.enhance_canvas, 1)

        card = Card(t("enhance_card"))
        self.enhance_hint = QLabel()
        self.enhance_hint.setObjectName("Hint")
        self.enhance_hint.setWordWrap(True)
        card.body.addWidget(self.enhance_hint)
        row = QHBoxLayout()
        self.auto_enhance_btn = QPushButton()
        self.auto_enhance_btn.setObjectName("Primary")
        self.auto_enhance_btn.setCursor(Qt.PointingHandCursor)
        row.addWidget(self.auto_enhance_btn)
        self.enhance_reset_btn = QPushButton()
        self.enhance_reset_btn.setCursor(Qt.PointingHandCursor)
        row.addWidget(self.enhance_reset_btn)
        row.addStretch(1)
        card.body.addLayout(row)
        inner_lay.addWidget(card)
        scroll.setWidget(inner)
        return w

    def _build_print_page(self):
        """Real job size in cards: size card + preparation card."""
        from PySide6.QtWidgets import QComboBox, QFormLayout, QSpinBox
        from app.ui.widgets import Card

        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 14, 10, 12)
        lay.setSpacing(10)

        head = QVBoxLayout()
        head.setSpacing(2)
        self.print_title = QLabel(t("nav_print_size"))
        self.print_title.setObjectName("PanelTitle")
        head.addWidget(self.print_title)
        self.print_sub = QLabel()
        self.print_sub.setObjectName("Hint")
        head.addWidget(self.print_sub)
        lay.addLayout(head)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        inner_lay = QVBoxLayout(inner)
        inner_lay.setContentsMargins(0, 0, 6, 0)
        inner_lay.setSpacing(10)
        lay.addWidget(scroll, 1)

        self.print_canvas = ImageCanvas()
        self.print_canvas.setMinimumHeight(320)
        inner_lay.addWidget(self.print_canvas, 1)

        card_size = Card(t("print_target"))
        self.print_card_size = card_size
        form1 = QFormLayout()
        form1.setSpacing(10)
        self.print_w = NoWheelDoubleSpinBox()
        self.print_w.setRange(0.1, 100000.0)
        self.print_w.setDecimals(2)
        self.print_w.setSingleStep(0.5)
        self.print_h = NoWheelDoubleSpinBox()
        self.print_h.setRange(0.1, 100000.0)
        self.print_h.setDecimals(2)
        self.print_h.setSingleStep(0.5)
        self.print_unit = NoWheelComboBox()
        self.print_unit.addItems(["cm", "mm", "in"])  # cm is the primary unit
        self.print_dpi = NoWheelComboBox()
        from app.core.constants import DPI_CHOICES

        for d in DPI_CHOICES:
            self.print_dpi.addItem(f"{d} DPI", d)
        form1.addRow(self._lbl("width"), self.print_w)
        form1.addRow(self._lbl("height"), self.print_h)
        form1.addRow(self._lbl("unit"), self.print_unit)
        form1.addRow(self._lbl("dpi"), self.print_dpi)
        card_size.body.addLayout(form1)
        self.print_px_readout = QLabel()
        self.print_px_readout.setObjectName("Hint")
        self.print_px_readout.setWordWrap(True)
        card_size.body.addWidget(self.print_px_readout)
        self.warn_label = QLabel()
        self.warn_label.setObjectName("Warning")
        self.warn_label.setWordWrap(True)
        card_size.body.addWidget(self.warn_label)
        inner_lay.addWidget(card_size)

        card_prep = Card(t("print_prep"))
        self.print_card_prep = card_prep
        form2 = QFormLayout()
        form2.setSpacing(10)
        self.print_fit = NoWheelComboBox()
        for m in ("fit", "fill", "crop", "stretch"):
            self.print_fit.addItem(t(m), m)
        self.print_bleed = NoWheelSpinBox()
        self.print_bleed.setRange(0, 100)
        self.print_bleed.setSuffix(" mm")
        self.print_margin = NoWheelSpinBox()
        self.print_margin.setRange(0, 200)
        self.print_margin.setSuffix(" mm")
        form2.addRow(self._lbl("fit"), self.print_fit)
        form2.addRow(self._lbl("bleed"), self.print_bleed)
        form2.addRow(self._lbl("safe_margin"), self.print_margin)
        card_prep.body.addLayout(form2)
        brow = QHBoxLayout()
        self.print_apply_btn = QPushButton()
        self.print_apply_btn.setObjectName("Primary")
        self.print_apply_btn.setCursor(Qt.PointingHandCursor)
        brow.addWidget(self.print_apply_btn)
        brow.addStretch(1)
        card_prep.body.addLayout(brow)
        inner_lay.addWidget(card_prep)
        scroll.setWidget(inner)
        return w

    def _build_color_page(self):
        """ICC conversion card under the canvas."""
        from PySide6.QtWidgets import QComboBox, QFormLayout
        from app.ui.widgets import Card, ToggleRow

        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 14, 10, 12)
        lay.setSpacing(10)

        head = QVBoxLayout()
        head.setSpacing(2)
        self.color_title = QLabel(t("nav_color"))
        self.color_title.setObjectName("PanelTitle")
        head.addWidget(self.color_title)
        self.color_sub = QLabel()
        self.color_sub.setObjectName("Hint")
        head.addWidget(self.color_sub)
        lay.addLayout(head)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        inner_lay = QVBoxLayout(inner)
        inner_lay.setContentsMargins(0, 0, 6, 0)
        inner_lay.setSpacing(10)
        lay.addWidget(scroll, 1)

        self.color_canvas = ImageCanvas()
        self.color_canvas.setMinimumHeight(320)
        inner_lay.addWidget(self.color_canvas, 1)

        card = Card(t("color_card"))
        self.color_card = card
        form = QFormLayout()
        form.setSpacing(10)
        self.src_profile = NoWheelComboBox()
        self.dst_profile = NoWheelComboBox()
        self.intent_combo = NoWheelComboBox()
        for k in ("intent_perceptual", "intent_relative", "intent_saturation", "intent_absolute"):
            self.intent_combo.addItem(t(k), k)
        self.bpc_check = ToggleRow(t("bpc"), t("bpc_desc"), checked=True)
        form.addRow(self._lbl("source_profile"), self.src_profile)
        form.addRow(self._lbl("target_profile"), self.dst_profile)
        form.addRow(self._lbl("rendering_intent"), self.intent_combo)
        card.body.addLayout(form)
        # bring in the RIP/printer media profiles that the Windows colour
        # folder does not contain (VersaWorks / RasterLink / vendor files)
        self.import_icc_btn = QPushButton()
        self.import_icc_btn.setCursor(Qt.PointingHandCursor)
        self.import_icc_btn.clicked.connect(self.import_icc_profile)
        row_icc = QHBoxLayout()
        row_icc.addWidget(self.import_icc_btn)
        row_icc.addStretch(1)
        card.body.addLayout(row_icc)
        card.body.addWidget(self.bpc_check)
        self.gamut_label = QLabel()
        self.gamut_label.setObjectName("Hint")
        self.gamut_label.setWordWrap(True)
        card.body.addWidget(self.gamut_label)
        crow = QHBoxLayout()
        self.convert_btn = QPushButton()
        self.convert_btn.setObjectName("Primary")
        self.convert_btn.setCursor(Qt.PointingHandCursor)
        crow.addWidget(self.convert_btn)
        crow.addStretch(1)
        card.body.addLayout(crow)
        inner_lay.addWidget(card)
        scroll.setWidget(inner)
        return w

    def _build_export_page(self):
        """Format card + preparation card + preflight card."""
        from PySide6.QtWidgets import QComboBox, QFormLayout, QSpinBox
        from app.ui.widgets import Card, ToggleRow

        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 14, 10, 12)
        lay.setSpacing(10)

        head = QVBoxLayout()
        head.setSpacing(2)
        self.export_title = QLabel(t("nav_export"))
        self.export_title.setObjectName("PanelTitle")
        head.addWidget(self.export_title)
        self.export_sub = QLabel()
        self.export_sub.setObjectName("Hint")
        head.addWidget(self.export_sub)
        lay.addLayout(head)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        inner_lay = QVBoxLayout(inner)
        inner_lay.setContentsMargins(0, 0, 6, 0)
        inner_lay.setSpacing(10)
        lay.addWidget(scroll, 1)

        self.export_canvas = ImageCanvas()
        self.export_canvas.setMinimumHeight(280)
        inner_lay.addWidget(self.export_canvas, 1)

        card_fmt = Card(t("export_card"))
        self.export_card_fmt = card_fmt
        form1 = QFormLayout()
        form1.setSpacing(10)
        self.export_format = NoWheelComboBox()
        self.export_format.addItems(["png", "tiff", "pdf"])
        self.export_preset = NoWheelComboBox()
        for k in (
            "preset_vinyl",
            "preset_sticker",
            "preset_banner",
            "preset_photo",
            "preset_archive",
            "preset_custom",
        ):
            self.export_preset.addItem(t(k), k)
        self.export_color = NoWheelComboBox()
        self.export_color.addItems(["RGB", "RGBA", "CMYK"])
        # the colour mode must survive restarts: a reset to RGB is how CMYK
        # work flowed out the door as RGB when the shop asked for CMYK
        self.export_color.setCurrentText(self.state.settings.default_export_color)
        self.export_comp = NoWheelComboBox()
        self.export_comp.addItems(["lzw", "zip", "none"])
        self.export_bits = NoWheelComboBox()
        self.export_bits.addItems(["8", "16"])
        form1.addRow(self._lbl("format"), self.export_format)
        form1.addRow(self._lbl("preset"), self.export_preset)
        form1.addRow(self._lbl("color_mode"), self.export_color)
        form1.addRow(self._lbl("compression"), self.export_comp)
        form1.addRow(self._lbl("bit_depth"), self.export_bits)
        card_fmt.body.addLayout(form1)
        inner_lay.addWidget(card_fmt)

        card_prep = Card(t("print_prep"))
        self.export_card_prep = card_prep
        form2 = QFormLayout()
        form2.setSpacing(10)
        self.export_bleed = NoWheelSpinBox()
        self.export_bleed.setRange(0, 100)
        self.export_bleed.setSuffix(" mm")
        self.export_marks = ToggleRow(t("bleed_marks"), t("bleed_marks_desc"), checked=True)
        form2.addRow(self._lbl("bleed"), self.export_bleed)
        card_prep.body.addLayout(form2)
        card_prep.body.addWidget(self.export_marks)
        inner_lay.addWidget(card_prep)

        brow = QHBoxLayout()
        self.export_btn = QPushButton()
        self.export_btn.setObjectName("Primary")
        self.export_btn.setCursor(Qt.PointingHandCursor)
        brow.addWidget(self.export_btn)
        # appears after a successful export — jump straight to the file
        self.open_export_folder_btn = QPushButton()
        self.open_export_folder_btn.setVisible(False)
        self.open_export_folder_btn.setCursor(Qt.PointingHandCursor)
        self.open_export_folder_btn.clicked.connect(self._open_export_folder)
        brow.addWidget(self.open_export_folder_btn)
        brow.addStretch(1)
        inner_lay.addLayout(brow)

        card_pf = Card(t("preflight"))
        self.export_card_pf = card_pf
        self.preflight_list = QListWidget()
        self.preflight_list.setMinimumHeight(150)
        card_pf.body.addWidget(self.preflight_list)
        self.export_report = QLabel()
        self.export_report.setWordWrap(True)
        self.export_report.setObjectName("Hint")
        card_pf.body.addWidget(self.export_report)
        inner_lay.addWidget(card_pf)
        scroll.setWidget(inner)
        return w

    def _build_models_page(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 14, 10, 12)
        lay.setSpacing(10)
        head = QVBoxLayout()
        head.setSpacing(2)
        self.models_title = QLabel()
        self.models_title.setObjectName("PanelTitle")
        head.addWidget(self.models_title)
        self.models_summary = QLabel()
        self.models_summary.setObjectName("Hint")
        head.addWidget(self.models_summary)
        lay.addLayout(head)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        cards_holder = QWidget()
        self.models_cards = QVBoxLayout(cards_holder)
        self.models_cards.setContentsMargins(0, 0, 6, 0)
        self.models_cards.setSpacing(10)
        self.models_cards.addStretch(1)
        scroll.setWidget(cards_holder)
        lay.addWidget(scroll, 1)
        dl_row = QHBoxLayout()
        dl_row.setSpacing(6)
        self.dl_progress = QProgressBar()
        self.dl_progress.setVisible(False)
        dl_row.addWidget(self.dl_progress, 1)
        self.dl_cancel_btn = QPushButton()
        self.dl_cancel_btn.setVisible(False)
        self.dl_cancel_btn.clicked.connect(self._cancel_model_download)
        dl_row.addWidget(self.dl_cancel_btn)
        lay.addLayout(dl_row)
        self.model_status = QLabel()
        self.model_status.setWordWrap(True)
        self.model_status.setObjectName("Hint")
        lay.addWidget(self.model_status)
        return w

    def _build_settings_page(self):
        """Settings grouped into themed cards, switches instead of checkboxes."""
        from PySide6.QtWidgets import QComboBox, QFormLayout, QLineEdit, QSpinBox
        from app.ui.widgets import Card, ToggleRow

        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(16, 14, 10, 12)
        lay.setSpacing(10)

        head = QVBoxLayout()
        head.setSpacing(2)
        self.settings_title = QLabel()
        self.settings_title.setObjectName("PanelTitle")
        head.addWidget(self.settings_title)
        self.settings_sub = QLabel()
        self.settings_sub.setObjectName("Hint")
        head.addWidget(self.settings_sub)
        lay.addLayout(head)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        col = QVBoxLayout(inner)
        col.setContentsMargins(0, 0, 6, 0)
        col.setSpacing(12)

        # ---- widgets
        self.set_lang_combo = NoWheelComboBox()
        self.set_lang_combo.addItems(["th", "en"])
        self.set_theme_combo = NoWheelComboBox()
        self.set_theme_combo.addItems(["halloween", "dark"])
        # fine-grained text size: 100–150%, live preview while dragging
        from app.ui.widgets import LabeledSlider

        # 80%–150%: below 100% compensates for render_scale 110/125% —
        # text keeps the extra pixels (crisper) at the same physical size
        self.set_fontscale = LabeledSlider(t("font_scale"), 0.8, 1.5, 1.0, "%")
        # app-wide render resolution — rasterizes everything at a higher
        # pixel density (applied in main.py before QApplication; restart)
        self.set_renderscale = NoWheelComboBox()
        for lbl, v in (("100%", 1.0), ("110%", 1.1), ("125%", 1.25)):
            self.set_renderscale.addItem(lbl, v)
        self.set_rendscale_hint = QLabel()
        self.set_rendscale_hint.setObjectName("Hint")
        self.set_rendscale_hint.setWordWrap(True)
        self.set_device = NoWheelComboBox()
        self.set_device.addItems(["auto", "cuda", "cpu"])
        self.set_tile = NoWheelSpinBox()
        self.set_tile.setRange(0, 2048)
        self.set_tile.setSingleStep(64)
        self.set_tile.setSuffix(" px (0 = auto)")
        self.set_overlap = NoWheelSpinBox()
        self.set_overlap.setRange(0, 256)
        self.set_threads = NoWheelSpinBox()
        self.set_threads.setRange(0, 64)
        self.set_threads.setSuffix(" (0 = auto)")
        self.set_output = QLineEdit()
        self.set_output_browse = QPushButton(t("browse"))
        self.set_output_browse.clicked.connect(self._browse_output_folder)
        self.set_temp = QLineEdit()
        self.set_dpi = NoWheelComboBox()
        from app.core.constants import DPI_CHOICES

        for d in DPI_CHOICES:
            self.set_dpi.addItem(f"{d} DPI", d)
        self.set_profile = NoWheelComboBox()
        self.set_format = NoWheelComboBox()
        self.set_format.addItems(["png", "tiff", "pdf"])
        self.set_autosave = ToggleRow(t("auto_save"), t("autosave_desc"))
        self.set_openfolder = ToggleRow(t("open_folder_after_save"), t("openfolder_desc"))

        def card(title_key: str, icon: str = "", icon_color: str = "#8A8A8A") -> Card:
            return Card(t(title_key), icon=icon, icon_color=icon_color)

        # ----  ทั่วไป
        self.set_card_general = card("set_general", "gear", "#9AA7B4")
        f1 = QFormLayout()
        f1.setSpacing(10)
        f1.addRow(self._lbl("language"), self.set_lang_combo)
        f1.addRow(self._lbl("theme"), self.set_theme_combo)
        f1.addRow(self._lbl("render_scale"), self.set_renderscale)
        self.set_card_general.body.addLayout(f1)
        self.set_card_general.body.addWidget(self.set_rendscale_hint)
        self.set_card_general.body.addWidget(self.set_fontscale)
        col.addWidget(self.set_card_general)

        # ----  ประสิทธิภาพ
        self.set_card_perf = card("set_performance", "bolt", "#6EA8FE")
        f2 = QFormLayout()
        f2.setSpacing(10)
        f2.addRow(self._lbl("device"), self.set_device)
        f2.addRow(self._lbl("tile_size"), self.set_tile)
        f2.addRow(self._lbl("tile_overlap"), self.set_overlap)
        f2.addRow(self._lbl("threads"), self.set_threads)
        self.set_card_perf.body.addLayout(f2)
        col.addWidget(self.set_card_perf)

        # ----  ไฟล์และการบันทึก
        self.set_card_files = card("set_files", "folder", "#7FD9B5")
        f3 = QFormLayout()
        f3.setSpacing(10)
        f3.addRow(self._lbl("output_folder"), self._output_folder_row())
        f3.addRow(self._lbl("temp_folder"), self.set_temp)
        self.set_card_files.body.addLayout(f3)
        self.set_card_files.body.addWidget(self.set_autosave)
        self.set_card_files.body.addWidget(self.set_openfolder)
        col.addWidget(self.set_card_files)

        # ----  งานพิมพ์เริ่มต้น
        self.set_card_print = card("set_print", "ruler", "#F5C26B")
        f4 = QFormLayout()
        f4.setSpacing(10)
        f4.addRow(self._lbl("default_dpi"), self.set_dpi)
        f4.addRow(self._lbl("default_profile"), self.set_profile)
        f4.addRow(self._lbl("default_format"), self.set_format)
        self.set_card_print.body.addLayout(f4)
        col.addWidget(self.set_card_print)

        # ----  อัปเดตโปรแกรม: forced auto-update + manual re-check
        self.set_card_update = card("set_update", "upload", "#C4B5FD")
        self.set_update_hint = QLabel()
        self.set_update_hint.setObjectName("Hint")
        self.set_update_hint.setWordWrap(True)
        self.set_card_update.body.addWidget(self.set_update_hint)
        self.update_now_btn = QPushButton()
        self.update_now_btn.setCursor(Qt.PointingHandCursor)
        self.update_now_btn.clicked.connect(self._check_updates_manual)
        self.set_card_update.body.addWidget(self.update_now_btn)
        self.update_msg = QLabel()
        self.update_msg.setObjectName("Hint")
        self.update_msg.setWordWrap(True)
        self.set_card_update.body.addWidget(self.update_msg)
        col.addWidget(self.set_card_update)

        col.addStretch(1)
        scroll.setWidget(inner)
        lay.addWidget(scroll, 1)

        self.settings_save_btn = QPushButton(t("save_settings"))
        self.settings_save_btn.setObjectName("Primary")
        self.settings_save_btn.setCursor(Qt.PointingHandCursor)
        lay.addWidget(self.settings_save_btn, 0, Qt.AlignLeft)
        self.about_lbl = QLabel()
        self.about_lbl.setObjectName("Hint")
        self.about_lbl.setAlignment(Qt.AlignCenter)
        self.about_lbl.setWordWrap(True)
        lay.addWidget(self.about_lbl)
        return w

    def _output_folder_row(self) -> QWidget:
        """Output folder field + Browse button on one row."""
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        row.addWidget(self.set_output, 1)
        row.addWidget(self.set_output_browse)
        holder = QWidget()
        holder.setLayout(row)
        return holder

    def _browse_output_folder(self):
        """Pick where auto-saved / exported results land."""
        start = self.set_output.text().strip() or str(self.state.settings.output_dir())
        d = QFileDialog.getExistingDirectory(self, t("output_folder"), start)
        if d:
            self.set_output.setText(d)

    def _lbl(self, key: str) -> QLabel:
        lbl = QLabel(t(key))
        lbl.setObjectName("Hint")
        return lbl

    # ================================================================ wiring
    def _connect(self):
        self.open_btn.clicked.connect(self.choose_file)
        self.open_shortcut.triggered.connect(self.choose_file)
        self.zoom_shortcut.triggered.connect(self.canvas.zoom_fit)
        self.drop_area.dropped.connect(self.open_file)
        self.view_original_btn.toggled.connect(self._on_view_toggle)
        self.split_btn.toggled.connect(self._on_split_toggle)
        self.zoom_in_btn.clicked.connect(self.canvas.zoom_in)
        self.zoom_out_btn.clicked.connect(self.canvas.zoom_out)
        self.zoom_fit_btn.clicked.connect(self.canvas.zoom_fit)
        self.zoom_100_btn.clicked.connect(self.canvas.zoom_100)
        self.start_btn.clicked.connect(self.start_upscale)
        self.cancel_btn.clicked.connect(self.cancel_current)
        self.advanced_toggle.toggled.connect(self._on_advanced_toggle)
        self.advanced_panel.setVisible(False)
        self.advanced_toggle.setText("▸ " + t("detail_adj"))
        # reference-style panel wiring
        self.work_combo.currentIndexChanged.connect(self._on_work_mode_changed)
        self.noise_seg.changed.connect(self._on_noise_changed)
        self.tile_seg.changed.connect(self._on_tile_changed)
        self.engine_combo.currentIndexChanged.connect(self._on_engine_changed)
        self.ai_toggle.switch.toggled.connect(self.engine_combo.setEnabled)
        self.lang_btn.clicked.connect(self.toggle_language)
        for page, b in self.nav_buttons.items():
            b.clicked.connect(lambda _=False, p=page: self.show_page(p))
        self.auto_enhance_btn.clicked.connect(self.auto_enhance)
        self.enhance_reset_btn.clicked.connect(self.reset_enhance)
        self.print_w.valueChanged.connect(self._on_print_dim_changed)
        self.print_h.valueChanged.connect(self._on_print_dim_changed)
        self.print_unit.currentIndexChanged.connect(self._on_print_unit_changed)
        self.print_dpi.currentIndexChanged.connect(self._update_print_readout)
        self.print_fit.currentIndexChanged.connect(self._update_print_readout)
        self.print_bleed.valueChanged.connect(self._update_print_readout)
        self.print_apply_btn.clicked.connect(self.apply_print_frame)
        # cm panel fields drive the print page (cm-first workflow)
        self.w_spin.valueChanged.connect(lambda: self._on_panel_size_changed("w"))
        self.h_spin.valueChanged.connect(lambda: self._on_panel_size_changed("h"))
        self.dpi_combo.currentIndexChanged.connect(self._on_panel_size_changed)
        self.convert_btn.clicked.connect(self.run_color_convert)
        self.export_btn.clicked.connect(self.run_export)
        self.export_format.currentIndexChanged.connect(self._on_export_format_changed)
        self.export_color.currentIndexChanged.connect(self._on_export_color_changed)
        self.settings_save_btn.clicked.connect(self.save_settings)
        self.set_fontscale.valueChanged.connect(self._on_fontscale_changed)

        # profile combos
        self._fill_profiles()
        self._select_profile(self.dst_profile, "Agfa : Swop Standard")

    def _fill_profiles(self):
        """(Re)build the ICC dropdowns from every scanned folder — imported
        profiles first, then bundled + Windows ones. Called at startup and
        after an import, so a new .icc appears everywhere without a restart."""
        from app.color_management.icc import list_profiles

        profiles = list_profiles(self.state.settings.icc_dirs())
        for combo in (self.src_profile, self.dst_profile, self.set_profile):
            keep = combo.currentText()
            combo.blockSignals(True)
            combo.clear()
            for pi in profiles:
                combo.addItem(pi.name, pi.name)
            i = combo.findText(keep)
            if i >= 0:
                combo.setCurrentIndex(i)
            combo.blockSignals(False)

    def import_icc_profile(self):
        """Bring an ICC profile in from anywhere — the RIP's media-profile
        folder, the printer driver's colour folder, a vendor download — and
        make it selectable right away."""
        from pathlib import Path

        from app.color_management.icc import ColorError, import_profile

        path, _ = QFileDialog.getOpenFileName(
            self, t("icc_import"), str(Path.home()), "ICC (*.icc *.icm)"
        )
        if not path:
            return
        try:
            dest = import_profile(path, self.state.settings.user_icc_dir())
        except (OSError, ColorError) as e:
            QMessageBox.warning(self, t("icc_import_failed"), thai_error(f"ColorError: {e}"))
            return
        self._fill_profiles()
        # select the freshly imported profile as the colour target — the
        # dropdown lists the profile DESCRIPTION, not the file name
        try:
            from PIL import ImageCms as _Cms

            _prof = _Cms.getOpenProfile(str(dest))
            name = _Cms.getProfileDescription(_prof).strip() or dest.stem
        except Exception:
            name = dest.stem
        self._select_profile(self.dst_profile, name)
        self._select_profile(self.set_profile, name)
        self.msg_label.setText(t("icc_import_ok").format(name=name))

    def _wrap_thai_labels(self, root):
        from app.core.i18n import wrap_thai

        # lock toolbar buttons at their polished (styled) size so a narrow
        # window can never squeeze a label into clipped text
        for _b in (
            self.open_btn,
            self.clear_btn,
            self.view_original_btn,
            self.split_btn,
            self.zoom_out_btn,
            self.zoom_fit_btn,
            self.zoom_100_btn,
            self.zoom_in_btn,
        ):
            _b.ensurePolished()
            _b.setMinimumWidth(max(_b.minimumWidth(), _b.sizeHint().width() + 2))

        # titles stay single-line (they are short and the card is wide
        # enough); only body copy may wrap
        wrap_names = {
            "Hint",
            "ToggleTitle",
            "HistoryName",
            "Warning",
            "ErrorLabel",
        }
        for lbl in root.findChildren(QLabel):
            txt = lbl.text()
            if not txt or "​" in txt:
                continue
            if not any("฀" <= ch <= "๿" for ch in txt):
                continue
            if lbl.objectName() in wrap_names:
                lbl.setWordWrap(True)
            if lbl.wordWrap():
                lbl.setText(wrap_thai(txt))

    def _select_profile(self, combo, name: str):
        i = combo.findText(name)
        if i >= 0:
            combo.setCurrentIndex(i)

    # ================================================================ pages
    def show_page(self, page: str):
        idx = {
            "upscaler": 0,
            "history": 1,
            "enhance": 2,
            "print": 3,
            "color": 4,
            "export": 5,
            "models": 6,
            "settings": 7,
        }[page]
        self.current_page = page
        self.pages.setCurrentIndex(idx)
        self.nav_buttons[page].setChecked(True)
        # quick soft fade on every page switch
        self._pages_anim.stop()
        self._pages_fade.setOpacity(0.4)
        self._pages_anim.setStartValue(0.4)
        self._pages_anim.setEndValue(1.0)
        self._pages_anim.start()
        if page == "history":
            self._refresh_history()
        if page == "models":
            self.refresh_models()
        if page == "settings":
            self.load_settings_ui()
        if page == "export":
            self.refresh_preflight()
        if page == "color":
            self.color_canvas.set_image(self._display_array())
        if page == "enhance":
            self.enhance_canvas.set_image(self._display_array())
        if page == "print":
            self.print_canvas.set_image(self._display_array())
            self._update_print_readout()
        if page == "export":
            self.export_canvas.set_image(self._display_array())

    def _push_recent(self, path: str):
        s = self.state.settings
        s.recent_files = ([str(path)] + [f for f in s.recent_files if f != str(path)])[:10]
        s.save()

    # ---------------------------------------------------------------- history page
    def _refresh_history(self):
        """Rebuild the history cards from settings.recent_files."""
        while self.history_cards.count() > 1:
            item = self.history_cards.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        files = list(self.state.settings.recent_files)
        self.history_empty.setVisible(not files)
        self.clear_history_btn.setEnabled(bool(files))
        for path in files:
            self.history_cards.insertWidget(self.history_cards.count() - 1, self._history_card(path))

    def _history_thumb(self, path: str) -> QLabel:
        """64px preview of the image file;  placeholder when unreadable."""
        from PySide6.QtGui import QImage, QPixmap

        from app.ui.icons import icon_pixmap as _icon_pm

        thumb = QLabel()
        thumb.setPixmap(_icon_pm("image", "#5A5A5A", 28))
        thumb.setObjectName("HistoryThumb")
        thumb.setAlignment(Qt.AlignCenter)
        thumb.setFixedSize(64, 64)
        try:
            from PIL import Image

            with Image.open(path) as im:
                im.thumbnail((128, 128))
                im = im.convert("RGBA")
            img = QImage(im.tobytes(), im.width, im.height, im.width * 4, QImage.Format_RGBA8888)
            pm = QPixmap.fromImage(img).scaled(
                64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
            if not pm.isNull():
                thumb.setPixmap(pm)
                thumb.setText("")
        except Exception:
            pass
        return thumb

    def _history_card(self, path: str) -> QFrame:
        from pathlib import Path

        card = QFrame()
        card.setObjectName("HistoryCard")
        card.setCursor(Qt.PointingHandCursor)
        row = QHBoxLayout(card)
        row.setContentsMargins(12, 10, 12, 10)
        row.setSpacing(12)

        row.addWidget(self._history_thumb(path))

        mid = QVBoxLayout()
        mid.setSpacing(3)
        p = Path(path)
        name = QLabel()
        name.setObjectName("HistoryName")
        # camera file names are long unbroken tokens — wordWrap cannot break
        # them, so they widened the card until the buttons fell off the page.
        # Elide in the middle (start and extension stay readable) + full path
        # in the tooltip.
        from PySide6.QtGui import QFontMetrics

        name.setText(QFontMetrics(name.font()).elidedText(p.name, Qt.ElideMiddle, 200))
        name.setToolTip(path)
        mid.addWidget(name)
        meta = QLabel()
        meta.setObjectName("HistoryMeta")
        meta.setWordWrap(True)
        exists = p.exists()
        if exists:
            try:
                from PIL import Image

                with Image.open(path) as im:
                    w, h = im.size
                mb = p.stat().st_size / 1048576
                when = time.strftime("%d/%m/%Y %H:%M", time.localtime(p.stat().st_mtime))
                meta.setText(f"{w}×{h} px  ·  {mb:.1f} MB  ·  {when}")
            except Exception:
                meta.setText(path)
            meta.setObjectName("HistoryMeta")
        else:
            # a missing-file path is one unbreakable token — elide it so it
            # can never widen the card (full path stays in the tooltip)
            from PySide6.QtGui import QFontMetrics as _FM

            short = _FM(meta.font()).elidedText(path, Qt.ElideMiddle, 260)
            meta.setText(f"{t('file_missing')}  ·  {short}")
            meta.setToolTip(path)
            meta.setObjectName("Warning")
        mid.addWidget(meta)
        mid.addStretch(1)
        row.addLayout(mid, 1)

        btns = QVBoxLayout()
        btns.setSpacing(6)
        open_btn = QPushButton("↗  " + t("open_now"))
        open_btn.setObjectName("Primary")
        open_btn.clicked.connect(lambda _=False, pp=str(path): self._open_history_item(pp))
        btns.addWidget(open_btn)
        del_btn = QPushButton(t("remove_from_history"))
        del_btn.setObjectName("Danger")
        del_btn.clicked.connect(lambda _=False, pp=str(path): self._remove_history_item(pp))
        btns.addWidget(del_btn)
        row.addLayout(btns)

        card.path = str(path)
        card.mousePressEvent = lambda ev, pp=str(path): self._open_history_item(pp)
        return card

    def _open_history_item(self, path: str):
        """Preview popup first: loading a history item replaces the current
        work, so that must be an explicit button, never a side effect."""
        from PySide6.QtWidgets import QDialog

        from app.ui.widgets import HistoryPreviewDialog

        dlg = HistoryPreviewDialog(path, self)
        if dlg.exec() == QDialog.Accepted:
            self.open_file(path)
            if self.state.doc.has_image and self.state.doc.path == path:
                self.show_page("upscaler")

    def _remove_history_item(self, path: str):
        s = self.state.settings
        s.recent_files = [f for f in s.recent_files if f != str(path)]
        s.save()
        self._refresh_history()

    def _clear_history(self):
        if not self.state.settings.recent_files:
            return
        if QMessageBox.question(
            self, t("clear_history"), t("clear_history_confirm")
        ) == QMessageBox.Yes:
            self.state.settings.recent_files = []
            self.state.settings.save()
            self._refresh_history()

    def _display_array(self):
        d = self.state.doc
        if self.view_original_btn.isChecked():
            return d.original
        return d.result if d.result is not None else d.original

    # ================================================================ image IO
    def choose_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            t("open_image"),
            "",
            "Images (*.png *.jpg *.jpeg *.tif *.tiff *.webp *.bmp);;All files (*.*)",
        )
        if path:
            self.open_file(path)

    def clear_image(self):
        """Remove the loaded image from the workspace — a fresh start
        without closing the app. The file on disk is untouched."""
        if not self.state.doc.has_image:
            return
        self.state.close_image()
        for b in (self.view_original_btn, self.split_btn):
            b.blockSignals(True)
            b.setChecked(False)
            b.blockSignals(False)
        self.canvas.show_right = False
        self.canvas.split_enabled = False
        self._refresh_canvas()
        self.download_btn.setVisible(False)
        self.qc_fix_btn.setVisible(False)
        self.status_label.setText(t("ready"))
        self.msg_label.setText("")
        self.refresh_preflight()

    def open_file(self, path: str):
        ok, err = self.state.load_image(path)
        if not ok:
            QMessageBox.critical(self, t("error"), err)
            return
        self._refresh_canvas()
        self._suggest_preset()
        self.download_btn.setVisible(False)  # fresh image: no upscaled result yet
        self._push_recent(path)
        self.status_label.setText(f"{self.state.doc.name} — {self._size_text()}")

    def _auto_preset_key(self) -> str:
        """Pick a preset from what is actually in the image."""
        from app.ai_engine.engine import content_profile, has_text_or_logo
        from app.face_protection.protect import detect_faces
        from app.image_processing.oldphoto import sepia_score

        d = self.state.doc
        profile = content_profile(d.original)
        faces = detect_faces(d.original)
        if has_text_or_logo(profile):
            # letterforms present — sticker/logo rules keep edges print-safe
            return "sticker" if profile["saturation"] < 90 else "sign"
        if sepia_score(d.original) >= 0.25:
            return "old_photo"  # aged print: colour recovery + dust pass
        if faces:
            return "photo"  # face restoration is a toggle, not a job type
        if profile["saturation"] > 90:
            return "photo"
        return "photo"

    def _on_work_mode_changed(self, *_):
        """Work-mode tile picked: apply that preset (mode/protections/enhance);
        the best model for the job is chosen inside the pipeline."""
        key = self.work_combo.currentData()
        if key and key != "auto":
            self.apply_preset(key)

    def _on_work_tile(self, key: str):
        """Tile click drives the hidden combo — single source of truth."""
        idx = self.work_combo.findData(key)
        if idx >= 0 and idx != self.work_combo.currentIndex():
            self.work_combo.setCurrentIndex(idx)
        else:
            self._sync_work_tiles()

    def _sync_work_tiles(self, *_):
        """Keep the three tiles reflecting the active work mode."""
        key = self.work_combo.currentData()
        for k, btn in self.work_tiles.items():
            btn.blockSignals(True)
            btn.setChecked(k == key)
            btn.blockSignals(False)

    def _suggest_preset(self):
        """On load: suggest from content and reflect it as the 'auto' choice."""
        from app.face_protection.protect import detect_faces

        d = self.state.doc
        if not d.has_image:
            return
        key = self._auto_preset_key()
        faces = detect_faces(d.original)
        # first-run print target that keeps the file's own DPI and true
        # physical size (150 DPI stays 150; 300 DPI stays 300). 2-decimal cm
        # so rounding cannot surface as a "changed" DPI at export.
        from app.core.presets import prefill_print_target

        sh, sw = d.original.shape[:2]
        cm_w, cm_h, dpi_choice = prefill_print_target(sw, sh, getattr(d, "src_dpi", 0.0))
        self.print_unit.setCurrentText("cm")
        self.print_w.setValue(cm_w)
        self.print_h.setValue(cm_h)
        self.print_dpi.setCurrentIndex(self.print_dpi.findData(dpi_choice))
        # pre-highlight the suggested tile from the actual image content
        self.work_combo.blockSignals(True)
        self.work_combo.setCurrentIndex(max(0, self.work_combo.findData(key)))
        self.work_combo.blockSignals(False)
        self.apply_preset(key)
        if faces:
            self.msg_label.setText(t("face_suggested"))
        else:
            self.msg_label.setText("")

    def _size_text(self) -> str:
        d = self.state.doc
        if d.original is None:
            return "-"
        h, w = d.original.shape[:2]
        return f"{w} x {h} px"

    def _refresh_canvas(self):
        if getattr(self, "clear_btn", None) is not None:
            self.clear_btn.setEnabled(
                self.state.doc.has_image and not self.state.busy
            )
        arr = self._display_array()
        self.canvas.set_image(arr)
        self.canvas.set_right_image(self.state.doc.result)
        self.enhance_canvas.set_image(arr)
        self.print_canvas.set_image(arr)
        self.color_canvas.set_image(arr)
        self.export_canvas.set_image(arr)

    def _on_view_toggle(self, checked: bool):
        self.canvas.show_right = checked
        if checked and self.split_btn.isChecked():
            # uncheck silently — a normal uncheck would re-fire the split
            # handler and cascade both toggles off
            self.split_btn.blockSignals(True)
            self.split_btn.setChecked(False)
            self.split_btn.blockSignals(False)
        self.canvas.split_enabled = False
        self._refresh_canvas()

    def _on_split_toggle(self, checked: bool):
        self.canvas.split_enabled = checked
        self.canvas.show_right = False
        if checked and self.view_original_btn.isChecked():
            self.view_original_btn.blockSignals(True)
            self.view_original_btn.setChecked(False)
            self.view_original_btn.blockSignals(False)
        self._refresh_canvas()

    def _on_advanced_toggle(self, checked: bool):
        self.advanced_panel.setVisible(checked)
        self.advanced_toggle.setText(("▾ " if checked else "▸ ") + t("detail_adj"))

    # --- sidebar: simple mode hides the specialist pages behind a disclosure
    SIMPLE_NAV = ("upscaler", "history", "settings")

    def _apply_nav_mode(self):
        simple = self.state.settings.simple_nav
        for page, b in self.nav_buttons.items():
            b.setVisible((not simple) or page in self.SIMPLE_NAV)
        for _glbl, pages in getattr(self, "nav_group_labels", {}).values():
            _glbl.setVisible((not simple) or any(p in self.SIMPLE_NAV for p in pages))
        self.nav_more_btn.setText(
            ("▾  " + t("nav_less")) if self.nav_more_btn.isChecked() else ("▸  " + t("nav_more"))
        )
        # don't leave the user stranded on a page whose menu entry is hidden
        if simple and self.current_page not in self.SIMPLE_NAV:
            self.show_page("upscaler")

    def _on_nav_more(self, checked: bool):
        self.state.settings.simple_nav = not checked
        self.state.settings.save()
        self._apply_nav_mode()

    # ================================================================ presets
    def _on_noise_changed(self, level: str):
        from app.core.presets import NOISE_LEVELS

        self.state.settings.noise_level = level
        self.state.settings.denoise = NOISE_LEVELS.get(level, 0.15)

    def _on_tile_changed(self, value: str):
        self.state.settings.tile_size = 0 if value == "auto" else int(value)

    def _on_engine_changed(self):
        self.state.settings.device = self.engine_combo.currentData() or "auto"

    def apply_preset(self, key: str):
        """One choice: resolves mode, protections, enhancement, colour, export."""
        from app.core.presets import BY_KEY

        p = BY_KEY.get(key)
        if p is None:
            return
        self._active_preset = key
        s = self.state.settings

        # mode / model / strength come from the work-mode preset — single
        # source of truth, no duplicate controls in the advanced panel
        self._active_mode = p.mode
        self._active_model_hint = p.model_hint
        self._active_strength = p.ai_strength
        # a preset that pins a heavy optional model (ไวนิล Max -> SwinIR) should
        # say so the moment it is picked, not after the job is blocked
        if p.model_hint != "auto" and not self.state.model_manager.is_installed(p.model_hint):
            self.msg_label.setText(t("preset_model_missing"))
        # preset application must not trigger the first-use download prompt —
        # only a real user click may do that (restored settings stay silent)
        self._face_toggle_silent = True
        self.face_toggle.setChecked(p.face_protection)
        self._face_toggle_silent = False
        self.text_toggle.setChecked(p.text_protection)
        self.noise_seg.set_value(p.noise)

        # enhancement values feed the Image Enhancement page (settings-driven)
        s = self.state.settings
        s.sharpen, s.denoise, s.deblur = p.sharpen, p.denoise, p.deblur
        s.edge_enhance, s.skin_protect = p.edge_enhance, p.skin_protect
        s.chroma_denoise, s.jpeg_fix = p.chroma_denoise, p.jpeg_fix
        s.anti_alias, s.output_sharpen = p.anti_alias, p.output_sharpen
        s.color_restore, s.dust_removal = p.color_restore, p.dust_removal
        # the main-panel sharpness slider follows the preset (user can then
        # push it higher; that override survives until another preset is picked)
        self.sharpen_slider.setValue(p.sharpen)

        # print + export
        self.print_fit.setCurrentIndex(
            {"fit": 0, "fill": 1, "crop": 2, "stretch": 3}[p.fit.value]
        )
        self.print_bleed.setValue(p.bleed_mm)
        self.export_color.setCurrentText(p.color_mode)
        self.export_format.setCurrentText(p.export_format)
        self.export_bleed.setValue(p.bleed_mm)

        # derive the upscale factor from the print size, not from a dropdown
        self.scale_seg.set_value("auto")
        self._derive_factor_from_print()
        self._refresh_preset_hint()
        self.refresh_preflight()

    def _derive_factor_from_print(self):
        """Mirror the print size (cm) into the panel and show the pixel result."""
        d = self.state.doc
        if not d.has_image:
            return
        from app.core.presets import print_output_preview

        cm_w = self.print_w.value() * {"mm": 0.1, "cm": 1.0, "in": 2.54}[self.print_unit.currentText()]
        cm_h = self.print_h.value() * {"mm": 0.1, "cm": 1.0, "in": 2.54}[self.print_unit.currentText()]
        dpi = self.print_dpi.currentData() or 300
        sh, sw = d.original.shape[:2]
        # honest numbers: what the exported file will contain (pixels and the
        # resolution metadata), mirroring the export print contract
        px_w, px_h, eff = print_output_preview(sw, sh, cm_w, cm_h, dpi)
        self.w_spin.blockSignals(True)
        self.h_spin.blockSignals(True)
        self.w_spin.setValue(round(cm_w, 2))
        self.h_spin.setValue(round(cm_h, 2))
        self.w_spin.blockSignals(False)
        self.h_spin.blockSignals(False)
        self.scale_seg.set_value("auto")
        txt = f"{px_w} × {px_h} px @ {round(eff)} DPI"
        self.panel_px_readout.setText(txt)
        self.print_px_readout.setText(txt)

    def _refresh_preset_hint(self):
        from app.core.presets import BY_KEY

        key = getattr(self, "_active_preset", None)
        if not key:
            self.preset_note.setText(t("simple_note"))
            return
        p = BY_KEY[key]
        dpi = self.print_dpi.currentData() or 300
        lines = [f"{t('processing_mode')}: {t('mode_' + p.mode.value)}", f"{t('dpi')}: {dpi}"]
        if p.text_protection:
            lines.append(t("text_protection") + " ✓")
        if p.face_protection:
            lines.append(t("face_protection") + " ✓")
        lines.append(f"{t('format')}: {p.export_format.upper()}")
        self.preset_note.setText(" · ".join(lines))

    # ================================================================ upscale
    def start_upscale(self):
        if self.state.busy:
            return
        d = self.state.doc
        if not d.has_image:
            QMessageBox.information(self, t("app_title"), t("drop_hint"))
            return
        self.download_btn.setVisible(False)  # reappears when the new result is ready
        self.qc_fix_btn.setVisible(False)  # print QC verdict comes with the result
        # warn about missing models
        key = getattr(self, "_active_model_hint", "auto")
        # explicit pick in the  dropdown wins over any preset hint
        override = self.model_override.currentData()
        if override and override != "auto":
            key = override
        if not self.ai_toggle.isChecked():
            key = "none"
        if key not in ("auto", "none") and not self.state.model_manager.is_installed(key):
            QMessageBox.warning(
                self, t("warning"), t("model_not_installed")
            )
            return

        mode = getattr(self, "_active_mode", Mode.BALANCED)
        scale_val = self.scale_seg.value() or "auto"
        # panel size fields are centimetres; convert to the pixel target here
        cm_w = float(self.w_spin.value() or 0)
        cm_h = float(self.h_spin.value() or 0)
        dpi_panel = self.dpi_combo.currentData() or self.print_dpi.currentData() or 300
        target_w = int(round(cm_w / 2.54 * dpi_panel)) if cm_w > 0 else 0
        target_h = int(round(cm_h / 2.54 * dpi_panel)) if cm_h > 0 else 0
        if scale_val == "auto":
            # auto: derive from the print target (fallback 2x if none set).
            # The target pixels are capped at 6x the source — a 300x120 cm
            # sheet from an 800 px file would otherwise mean a 44x
            # interpolated monster that takes minutes and gains nothing.
            from app.core.presets import auto_factor, auto_upscale_target

            cm_w = self.print_w.value() * {"mm": 0.1, "cm": 1.0, "in": 2.54}[self.print_unit.currentText()]
            cm_h = self.print_h.value() * {"mm": 0.1, "cm": 1.0, "in": 2.54}[self.print_unit.currentText()]
            dpi = self.print_dpi.currentData() or 300
            if cm_w > 0 and cm_h > 0:
                sh, sw = d.original.shape[:2]
                tw, th = auto_upscale_target(sw, sh, cm_w, cm_h, dpi)
                factor = min(auto_factor(sw, sh, tw, th), 6.0)
                target_w, target_h = tw, th
            else:
                factor = 2.0
        else:
            # an explicit scale choice wins over the target pixel fields
            factor = float(scale_val)
            target_w = target_h = 0
        if self.save_toggle.isChecked():
            factor = min(factor, 3.0)  # memory save mode caps the factor
            if target_w and target_h:
                # the pixel target must respect the cap too, or auto mode
                # (which derives target from the print size) ignores it
                sh, sw = d.original.shape[:2]
                target_w = min(target_w, int(sw * 3.0))
                target_h = min(target_h, int(sh * 3.0))
        if factor <= 1.0:
            target_w = target_h = 0  # enhance in place
        req = self.state.build_request(mode, key, factor, target_w, target_h)
        req.ai_strength = getattr(self, "_active_strength", 0.6)
        req.tta = int(self.tta_seg.value() or "0")
        req.face_protection = self.face_toggle.isChecked()
        req.text_protection = self.text_toggle.isChecked()
        # effective print DPI for the คมรอบสุดท้าย pass: with a pixel target
        # the chosen DPI IS the printed density (both axes scale together);
        # with an explicit scale the panel's cm target decides
        if req.enhance is not None and req.enhance.output_sharpen > 0:
            if target_w:
                req.enhance.output_dpi = float(dpi_panel)
            elif cm_w > 0:
                out_w = int(round(d.original.shape[1] * factor))
                req.enhance.output_dpi = out_w / (cm_w / 2.54)

        from app.workers.workers import UpscaleWorker

        self.worker = UpscaleWorker(self.state, req)
        self.worker.progress.connect(self._on_tile_progress)
        self.worker.finished_ok.connect(self._on_upscale_done)
        self.worker.failed.connect(self._on_upscale_failed)
        self.worker.cancelled.connect(self._on_upscale_cancelled)
        self._set_busy(True)
        # the canvas dims and reveals tiles as the worker finishes them
        self.canvas.begin_job(req.tile_size, req.tile_overlap)
        self.worker.start()

    def cancel_current(self):
        if self.worker and self.worker.isRunning():
            self.worker.cancel()

    def _on_tile_progress(self, done: int, total: int):
        self.progress.setRange(0, total)
        self.progress.setValue(done)
        pct = int(round(done * 100 / total)) if total else 0
        fmt = t("tile_progress", done=done, total=total, pct=pct)
        # ETA from the last few tile speeds (model-load time washes out)
        stamps = self._tile_times
        stamps.append(time.time())
        if done >= 2 and total > done and len(stamps) >= 2:
            per_tile = (stamps[-1] - stamps[0]) / (len(stamps) - 1)
            if per_tile > 0:
                eta = per_tile * (total - done)
                if eta >= 95:
                    fmt += f"  ·  {t('eta_min', m=max(1, int(round(eta / 60))))}"
                else:
                    fmt += f"  ·  {t('eta_sec', s=max(1, int(round(eta))))}"
        self.progress.setFormat(fmt)
        # mirror the progress on the canvas: finished tiles light up
        self.canvas.job_progress(done, total, fmt)

    def _on_upscale_done(self, out, stats):
        self._set_busy(False)
        self.state.doc.result = out
        self.state.doc.stats = stats
        # force-alpha option from the same-page toggle
        if self.alpha_toggle.isChecked():
            r = self.state.doc.result
            if r.ndim == 2:
                r = np.dstack([r] * 3)
            if r.shape[2] == 3:
                a = np.full(r.shape[:2], 255, np.uint8)
                self.state.doc.result = np.dstack([r, a])
        # keep the pristine upscaled result so คืนค่า never throws away a 4x
        self.state.doc.upscaled = self.state.doc.result
        self._refresh_canvas()
        from app.core.i18n import thai_warn

        msgs = [thai_warn(w) for w in stats.warnings]
        # one-click download on this page (quick format menu)
        self.download_btn.setVisible(True)
        saved = None
        # auto-save: the shop must never lose a finished upscale to a crash —
        # but it stays SILENT. Revealing Explorer here opened one window per
        # job: a 10-file batch flooded the desktop. The folder reveal belongs
        # to explicit saves (run_export), which honour the same toggle.
        if self.state.settings.auto_save_result:
            saved = self._autosave_result()
            if saved:
                msgs.append(t("autosaved") + f" → {saved.name}")
        if msgs:
            self.msg_label.setObjectName("Warning")
            self.msg_label.style().unpolish(self.msg_label)
            self.msg_label.style().polish(self.msg_label)
            self.msg_label.setText(" • ".join(msgs))
        else:
            self.msg_label.setText("")
        # celebratory toast bottom-right (replaces the old silent finish)
        from app.ui.widgets import show_toast

        show_toast(self, "✓  " + t("done") + (f"  ·  {saved.name}" if saved else ""), ok=True)
        dev_txt = "CUDA" if "cuda" in stats.device_used else "CPU"
        self.status_label.setText(
            f"{self.state.doc.name} — {self.state.doc.result.shape[1]}×{self.state.doc.result.shape[0]} px"
            f" — {t('model')}: {stats.model_used} · {dev_txt}"
        )
        # auto before/after comparison when finished
        if self.compare_toggle.isChecked():
            self.split_btn.setChecked(True)
        self._show_qc_verdict(stats)
        self.refresh_preflight()

    def _show_qc_verdict(self, stats):
        """Print QC verdict: a flagged result warns in Thai and offers the
        one-click safe-model re-run (only when a swap actually changes something)."""
        flag = getattr(stats, "qc_flag", "")
        if not flag:
            self.qc_fix_btn.setVisible(False)
            return
        self.msg_label.setText(t("qc_stair_warning"))
        swap = "realesrnet-x4plus"
        if stats.model_used != swap and self.state.model_manager.is_installed(swap):
            self.qc_fix_btn.setText(t("qc_fix_btn"))
            self.qc_fix_btn.setVisible(True)

    def _qc_fix_rerun(self):
        """One-click fix for a QC-flagged job: swap to the no-GAN safe model,
        whose edges never hallucinate, and redo the same job."""
        self.qc_fix_btn.setVisible(False)
        idx = self.model_override.findData("realesrnet-x4plus")
        if idx >= 0:
            self.model_override.setCurrentIndex(idx)
        self.start_upscale()

    def _autosave_result(self):
        """Write the upscaled result to the output folder (timestamped PNG)."""
        from pathlib import Path

        from PIL import Image

        d = self.state.doc
        if d.result is None:
            return None
        try:
            out_dir = Path(self.state.settings.output_dir())
            out_dir.mkdir(parents=True, exist_ok=True)
            arr = d.result
            img = Image.fromarray(arr[..., :3] if arr.ndim == 3 and arr.shape[2] == 4 else arr)
            dpi = self.dpi_combo.currentData() or self.state.settings.default_dpi
            ts = time.strftime("%Y%m%d_%H%M%S")
            path = out_dir / f"{Path(d.path).stem or 'untitled'}_upscaled_{ts}.png"
            img.save(path, dpi=(int(dpi), int(dpi)))
            return path
        except Exception as e:  # never let a save hiccup break the workflow
            log.warning("auto-save failed: %s", e)
            return None

    def _reveal_in_explorer(self, path):
        """Pop Windows Explorer with the saved file highlighted."""
        if sys.platform != "win32":
            return
        import subprocess

        try:
            subprocess.Popen(["explorer", "/select,", str(path)])
        except Exception as e:
            log.warning("could not open explorer: %s", e)

    def _on_upscale_failed(self, err: str):
        self._set_busy(False)
        from app.ui.widgets import show_toast

        show_toast(self, "✗  " + thai_error(err), ok=False, ms=4500)
        self.msg_label.setText(thai_error(err))
        self.msg_label.setObjectName("ErrorLabel")
        self.msg_label.style().unpolish(self.msg_label)
        self.msg_label.style().polish(self.msg_label)
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self._offer_model_repair(err)

    def _offer_model_repair(self, err: str):
        """A load failure usually means a damaged download — verify and offer
        a one-click re-download so a bad file never blocks the customer."""
        import re

        m = re.search(r"failed to load model ([A-Za-z0-9._-]+)", str(err or ""))
        if not m:
            return
        key = m.group(1)
        mgr = self.state.model_manager
        try:
            ok, _info = mgr.verify(key)
        except Exception:
            return
        if ok:
            return
        if QMessageBox.question(
            self, t("repair_model_title"), t("repair_model_body")
        ) == QMessageBox.Yes:
            self.repair_model(key)

    def _on_upscale_cancelled(self):
        self._set_busy(False)
        self.msg_label.setText(t("cancelled"))

    def _set_busy(self, busy: bool):
        self.state.busy = busy
        self.start_btn.setEnabled(not busy)
        self.download_btn.setEnabled(not busy)
        self.cancel_btn.setEnabled(busy)
        self.clear_btn.setEnabled(not busy and self.state.doc.has_image)
        if not busy:
            self.canvas.end_job()  # restores the canvas after done/fail/cancel
        self._tile_times.clear()  # fresh ETA for every job
        self.progress.setRange(0, 0 if busy else 100)
        # the cancel button breathes red while a job runs — "you can stop me"
        if busy:
            from PySide6.QtGui import QColor
            from PySide6.QtWidgets import QGraphicsDropShadowEffect

            eff = QGraphicsDropShadowEffect(self.cancel_btn)
            eff.setColor(QColor(255, 90, 90, 190))
            eff.setBlurRadius(12)
            self.cancel_btn.setGraphicsEffect(eff)
            pulse = QPropertyAnimation(eff, b"blurRadius", self)
            pulse.setStartValue(8)
            pulse.setKeyValueAt(0.5, 26)
            pulse.setEndValue(8)
            pulse.setDuration(1100)
            pulse.setLoopCount(-1)
            pulse.start()
            self._cancel_pulse = pulse
        else:
            self.cancel_btn.setGraphicsEffect(None)
            self._cancel_pulse = None
        if busy:
            # model load / export phases have no step count — show a label
            # instead of a percentage; tile progress takes over with real %
            self.progress.setFormat(t("processing"))
        else:
            self.progress.setValue(0)
            self.progress.setFormat("")

    # ---------------------------------------------------------------- title bar
    def showEvent(self, ev):
        super().showEvent(ev)
        self._apply_native_titlebar()

    def _apply_native_titlebar(self):
        """Windows 10/11: repaint the native title bar in the app's theme —
        dark caption, neon-green title text, subtle border. Silent no-op on
        systems without DWM support."""
        if sys.platform != "win32":
            return
        import ctypes

        def rgb(h: str) -> tuple[int, int, int]:
            h = h.lstrip("#")
            return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)

        try:
            hwnd = int(self.winId())
            dwm = ctypes.windll.dwmapi

            def color_attr(attr: int, value: tuple[int, int, int]) -> None:
                # COLORREF is 0x00BBGGRR
                c = ctypes.c_uint((value[2] << 16) | (value[1] << 8) | value[0])
                dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(c), 4)

            dark = ctypes.c_int(1)
            dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark), 4)  # dark caption mode
            color_attr(35, rgb("#1E1E1E"))  # caption background = theme panel
            color_attr(36, rgb("#E9E9E9"))  # caption text = theme text
            color_attr(34, rgb("#333333"))  # window border = theme border
        except Exception:
            pass

    # ================================================================ enhance
    def reset_enhance(self):
        if self.state.busy or not self.state.doc.has_image:
            return
        d = self.state.doc
        # back to the upscaled result — never throw away a finished 4x
        d.result = d.upscaled.copy() if d.upscaled is not None else d.original.copy()
        self._refresh_canvas()

    def auto_enhance(self):
        """One click: content-aware auto enhancement, applied immediately."""
        if self.state.busy or not self.state.doc.has_image:
            return
        from app.image_processing.enhance import auto_enhance as run_auto

        out, params = run_auto(self.state.doc.result)
        s = self.state.settings
        s.sharpen, s.denoise, s.deblur = params.sharpen, params.denoise, params.deblur
        s.chroma_denoise, s.edge_enhance = params.chroma_denoise, params.edge_enhance
        self.state.doc.result = out
        self._refresh_canvas()

    # ================================================================ print
    def _on_print_dim_changed(self):
        self._update_print_readout()

    def _on_print_unit_changed(self):
        """Unit switch: keep the PHYSICAL size and adapt the decimals.

        The old behaviour just re-labelled the same number (30 cm silently
        became 30 mm) and the integer fields could not even hold 2.5 cm —
        which is also how the panel's 2.25 cm target got truncated to 2 on
        the way to the print page."""
        old = getattr(self, "_print_unit_prev", "cm")
        new = self.print_unit.currentText()
        decimals = {"cm": 2, "mm": 1, "in": 2}[new]
        to_cm = {"mm": 0.1, "cm": 1.0, "in": 2.54}[old]
        from_cm = {"mm": 10.0, "cm": 1.0, "in": 1 / 2.54}[new]
        for f in (self.print_w, self.print_h):
            f.blockSignals(True)
            f.setValue(round(f.value() * to_cm * from_cm, decimals))
            f.setDecimals(decimals)
            f.blockSignals(False)
        self._print_unit_prev = new
        self._update_print_readout()

    def _update_print_readout(self):
        from app.print_engine.sizes import Unit

        unit = {"mm": Unit.MM, "cm": Unit.CM, "in": Unit.INCH}[self.print_unit.currentText()]
        dpi = self.print_dpi.currentData()
        w = self.print_w.value()
        h = self.print_h.value()
        if w <= 0 or h <= 0:
            return
        cm_w = w * {"mm": 0.1, "cm": 1.0, "in": 2.54}[self.print_unit.currentText()]
        cm_h = h * {"mm": 0.1, "cm": 1.0, "in": 2.54}[self.print_unit.currentText()]
        # honest numbers: pixels + resolution metadata the file will carry
        # (mirrors exporter._fit_print_cm; without an image the request is exact)
        d = self.state.doc
        if d.original is not None:
            sh, sw = d.original.shape[:2]
            from app.core.presets import print_output_preview

            px_w, px_h, eff = print_output_preview(sw, sh, cm_w, cm_h, dpi)
        else:
            px_w, px_h, eff = int(round(cm_w / 2.54 * dpi)), int(round(cm_h / 2.54 * dpi)), float(dpi)
        self.print_px_readout.setText(f"{px_w} × {px_h} px @ {round(eff)} DPI")
        if d.original is not None:
            sh, sw = d.original.shape[:2]
            need_x = px_w / max(1, sw)
            need_y = px_h / max(1, sh)
            ratio = max(need_x, need_y)
            if ratio > 8:
                self.warn_label.setText(
                    t("insufficient_pixels") + " — " + t("needs_from_source", x=f"{ratio:.1f}")
                )
            elif ratio > 4:
                self.warn_label.setText(t("low_res_hint", x=f"{ratio:.1f}"))
            else:
                self.warn_label.setText("")
        self.state.print_target = None
        self._sync_target_to_right_panel()

    def _sync_target_to_right_panel(self):
        """Mirror the print page's size (in cm) and DPI into the panel."""
        unit = {"mm": 0.1, "cm": 1.0, "in": 2.54}[self.print_unit.currentText()]
        cm_w = self.print_w.value() * unit
        cm_h = self.print_h.value() * unit
        self.w_spin.blockSignals(True)
        self.h_spin.blockSignals(True)
        self.w_spin.setValue(round(cm_w, 2))
        self.h_spin.setValue(round(cm_h, 2))
        self.w_spin.blockSignals(False)
        self.h_spin.blockSignals(False)
        self.dpi_combo.setCurrentIndex(self.print_dpi.currentIndex())

    def _on_panel_size_changed(self, _from: str = "w"):
        """Panel cm fields drive the print page too, so export stays consistent.

        Width and height are linked to the source aspect: the field the user
        just edited wins, the other follows. Both fields prefill from the
        loaded image (a small photo prefills a 1 cm target), and without this
        link a print job easily went out as a 30x1 cm pancake because the
        untouched field kept its default. Fit/CROP in the print page is where
        a non-aspect frame lives.
        """
        cm_w = float(self.w_spin.value() or 0)
        cm_h = float(self.h_spin.value() or 0)
        d = self.state.doc
        if d.has_image and not getattr(self, "_panel_linking", False):
            sh, sw = d.original.shape[:2]
            src_ratio = sh / max(1, sw)
            self._panel_linking = True
            try:
                if _from == "w" and cm_w > 0:
                    cm_h = round(cm_w * src_ratio, 2)
                    self.h_spin.setValue(cm_h)
                elif _from == "h" and cm_h > 0:
                    cm_w = round(cm_h / src_ratio, 2)
                    self.w_spin.setValue(cm_w)
            finally:
                self._panel_linking = False
        conv = {"mm": 10.0, "cm": 1.0, "in": 1 / 2.54}[self.print_unit.currentText()]
        self.print_w.blockSignals(True)
        self.print_h.blockSignals(True)
        self.print_w.setValue(cm_w * conv)
        self.print_h.setValue(cm_h * conv)
        self.print_w.blockSignals(False)
        self.print_h.blockSignals(False)
        self.print_dpi.setCurrentIndex(self.dpi_combo.currentIndex())

    def apply_print_frame(self):
        if not self.state.doc.has_image:
            return
        cm_w = self.print_w.value() * {"mm": 0.1, "cm": 1.0, "in": 2.54}[self.print_unit.currentText()]
        cm_h = self.print_h.value() * {"mm": 0.1, "cm": 1.0, "in": 2.54}[self.print_unit.currentText()]
        dpi = self.print_dpi.currentData()
        self.canvas.print_frame_cm = (cm_w, cm_h)
        self.canvas.print_frame_dpi = dpi
        self.print_canvas.print_frame_cm = (cm_w, cm_h)
        self.print_canvas.print_frame_dpi = dpi
        self.canvas.update()
        self.print_canvas.update()
        self.refresh_preflight()

    # ================================================================ color
    def run_color_convert(self):
        if self.state.busy or not self.state.doc.has_image:
            return
        from app.color_management.icc import ColorError, RenderingIntent, find_profile, load_profile

        src_info = find_profile(self.src_profile.currentText(), self.state.settings.icc_dirs())
        dst_info = find_profile(self.dst_profile.currentText(), self.state.settings.icc_dirs())
        if src_info is None or dst_info is None:
            missing = self.src_profile.currentText() if src_info is None else self.dst_profile.currentText()
            self.msg_label.setText(
                thai_error(f"ColorError: ICC profile not found: {missing}")
            )
            return
        src = load_profile(src_info)
        dst = load_profile(dst_info)
        intent = {
            "intent_perceptual": RenderingIntent.PERCEPTUAL,
            "intent_relative": RenderingIntent.RELATIVE,
            "intent_saturation": RenderingIntent.SATURATION,
            "intent_absolute": RenderingIntent.ABSOLUTE,
        }[self.intent_combo.currentData()]

        from app.workers.workers import ColorWorker

        self.color_worker = ColorWorker(self.state, src, dst, intent, self.bpc_check.isChecked())
        self.color_worker.finished_ok.connect(self._on_color_done)
        self.color_worker.failed.connect(lambda e: self.msg_label.setText(thai_error(e)))
        self.color_worker.start()

    def _on_color_done(self, cmyk, proof, gamut):
        self.state.doc.cmyk = cmyk
        self.state.doc.soft_proof = proof
        self.color_canvas.set_image(proof)
        self.export_canvas.set_image(proof)
        pct = gamut * 100
        if pct < 0:
            self.gamut_label.setText(t("gamut_unavailable"))
        elif pct > 5:
            self.gamut_label.setText(
                f"{t('gamut_warning')}: {pct:.1f}% {t('gamut_detail')}"
            )
        else:
            self.gamut_label.setText(f"{t('out_of_gamut_ok')}: {pct:.2f}% {t('gamut_detail')}")
        self.refresh_preflight()

    # ================================================================ export
    def _on_export_color_changed(self):
        """PNG cannot store CMYK — silently exporting it produced the confusing
        'cannot write mode CMYK as PNG' failure (and, through the old RGBA
        reinterpretation, random-coloured backgrounds). Switch to TIFF, which
        prints do want anyway."""
        if self.export_color.currentText() == "CMYK" and self.export_format.currentText() == "png":
            self.export_format.blockSignals(True)
            self.export_format.setCurrentText("tiff")
            self.export_format.blockSignals(False)
            self._on_export_format_changed()
            self.msg_label.setText(t("cmyk_needs_tiff"))
        self.state.settings.default_export_color = self.export_color.currentText()
        self.state.settings.save()

    def _on_export_format_changed(self):
        fmt = self.export_format.currentText()
        is_tiff = fmt == "tiff"
        self.export_comp.setEnabled(is_tiff)
        self.export_bits.setEnabled(is_tiff)
        is_pdf = fmt == "pdf"
        self.export_bleed.setEnabled(is_pdf)
        self.export_marks.setEnabled(is_pdf)

    def _quick_download(self):
        """One-click save of the current result, straight from the upscaler page."""
        if self.state.busy or self.state.doc.result is None:
            return
        menu = QMenu(self)
        for fmt_value, key in (("png", "dl_png"), ("tiff", "dl_tiff"), ("pdf", "dl_pdf")):
            act = menu.addAction(t(key))
            act.setData(fmt_value)
        chosen = menu.exec(self.download_btn.mapToGlobal(QPoint(0, -menu.sizeHint().height() - 6)))
        if chosen is not None:
            self._quick_export = True
            self.run_export(fmt_value=chosen.data())

    def _quick_export_mode(self) -> tuple[ColorModeOut, str | None]:
        """Colour mode for the one-click download: follow the Export Center,
        which the presets keep on CMYK. The old hardcoded RGB shipped
        "TIFF — ส่งโรงพิมพ์" as RGB and print shops flagged the file. Quick
        save must stay one click, so when CMYK cannot be honoured (never
        converted, or no ICC) we fall back to RGB and say so — no dialogs."""
        from app.color_management.icc import find_profile
        from app.export.exporter import ColorModeOut

        want = ColorModeOut(self.export_color.currentText())
        if want is not ColorModeOut.CMYK:
            return want, None
        if self.state.doc.cmyk is None:
            return ColorModeOut.RGB, t("quick_cmyk_not_converted")
        if not find_profile(self.dst_profile.currentText(), self.state.settings.icc_dirs()):
            return ColorModeOut.RGB, t("quick_cmyk_no_icc")
        return want, None

    def run_export(self, fmt_value: str | None = None):
        if self.state.busy or not self.state.doc.has_image:
            return
        from pathlib import Path

        from app.color_management.icc import find_profile, load_profile
        from app.export.exporter import ColorModeOut, ExportRequest, Format, file_extension

        if fmt_value:
            # quick download follows the Export Center colour mode (see
            # _quick_export_mode); the message is set before the save dialog
            fmt = Format(fmt_value)
            mode, quick_note = self._quick_export_mode()
            if quick_note:
                self.msg_label.setText(quick_note)
        else:
            fmt = Format(self.export_format.currentText())
            mode = ColorModeOut(self.export_color.currentText())
        if self.alpha_toggle.isChecked():
            # "คงพื้นหลังโปร่งใส (PNG)" is a promise: the exported file keeps
            # its transparency. Without this the preset's CMYK colour mode
            # silently flattened it (previously onto the junk colour stored
            # under the alpha — the random background users reported).
            mode = ColorModeOut.RGBA
            if fmt is not Format.PNG and fmt is not Format.TIFF:
                fmt = Format.PNG  # PDF cannot carry transparency
        dpi = self.print_dpi.currentData() or self.state.settings.default_dpi
        cm_w = self.print_w.value() * {"mm": 0.1, "cm": 1.0, "in": 2.54}[self.print_unit.currentText()]
        cm_h = self.print_h.value() * {"mm": 0.1, "cm": 1.0, "in": 2.54}[self.print_unit.currentText()]

        icc_bytes = None
        if mode is ColorModeOut.CMYK:
            name = self.dst_profile.currentText()
            info = find_profile(name, self.state.settings.icc_dirs())
            if info:
                try:
                    icc_bytes = info.bytes()
                except Exception as e:
                    self.msg_label.setText(f"ICC error: {e}")
                    return
            if not icc_bytes:
                QMessageBox.warning(self, t("warning"), t("no_icc_warning"))
                return
        else:
            name = self.src_profile.currentText()
            info = find_profile(name, self.state.settings.icc_dirs())
            if info:
                try:
                    icc_bytes = info.bytes()
                except Exception:
                    icc_bytes = None

        arr = self.state.doc.result
        if mode is ColorModeOut.CMYK:
            if self.state.doc.cmyk is None:
                QMessageBox.information(self, t("cmyk"), t("cmyk_first"))
                return
            arr = self.state.doc.cmyk

        ext = file_extension(fmt)  # TIFF -> .tif: RIP software only sees *.tif
        pats = f"*.{ext}" if ext == fmt.value else f"*.{ext} *.{fmt.value}"
        default_name = (
            f"{Path(self.state.doc.path).stem}_{cm_w:.0f}x{cm_h:.0f}cm_{dpi}dpi.{ext}"
        )
        # open where the user last saved (a vanished folder falls back safely)
        path, _ = QFileDialog.getSaveFileName(
            self, t("export"), str(self.state.settings.export_start_dir() / default_name),
            f"{fmt.value.upper()} ({pats})",
        )
        if not path:
            return
        # remember the chosen folder for the next save dialog
        self.state.settings.remember_export_dir(path)
        self.state.settings.save()
        req = ExportRequest(
            path=Path(path),
            format=fmt,
            color_mode=mode,
            dpi=dpi,
            icc_bytes=icc_bytes,
            icc_name=name,
            tiff_compression=self.export_comp.currentText(),
            tiff_bits=int(self.export_bits.currentText()),
            pdf_bleed_mm=self.export_bleed.value(),
            pdf_crop_marks=self.export_marks.isChecked(),
            pdf_page_cm=(cm_w, cm_h),
            print_cm=(cm_w, cm_h),
        )

        from app.workers.workers import ExportWorker

        self.export_worker = ExportWorker(self.state, req, arr)
        self.export_worker.finished_ok.connect(self._on_export_done)
        self.export_worker.failed.connect(lambda e: self.msg_label.setText(thai_error(e)))
        self._set_busy(True)
        self.export_worker.start()

    def _on_export_done(self, rep):
        self._set_busy(False)
        self.state.last_export_report = rep
        quick = getattr(self, "_quick_export", False)
        self._quick_export = False
        if rep.ok:
            self._last_export_path = rep.path
            self.open_export_folder_btn.setVisible(True)
            if self.state.settings.open_folder_after_save:
                self._reveal_in_explorer(rep.path)
            if quick:
                from app.ui.widgets import show_toast

                show_toast(self, "✓  " + t("export_ok"), ok=True)
            self.export_report.setObjectName("OkLabel")
            self.export_report.setText(
                t("export_ok") + f" → {rep.path}\n" + " | ".join(f"{k}={v}" for k, v in rep.checks.items())
            )
            if quick:
                # export page is not visible — flash the result in the status bar
                self.msg_label.setText(t("export_ok") + " → " + str(rep.path))
        else:
            self._last_export_path = None
            self.open_export_folder_btn.setVisible(False)
            if quick:
                from app.ui.widgets import show_toast

                show_toast(self, "✗  " + t("export_failed"), ok=False, ms=4200)
            self.export_report.setObjectName("ErrorLabel")
            self.export_report.setText(t("export_failed") + ": " + "; ".join(rep.errors))
            if quick:
                self.msg_label.setText(t("export_failed") + ": " + "; ".join(rep.errors))
        self.export_report.setObjectName("Hint")
        if rep.warnings:
            from app.core.i18n import thai_warn

            self.msg_label.setText(" • ".join(thai_warn(w) for w in rep.warnings))
        self.refresh_preflight()

    def _open_export_folder(self):
        """Reveal the last successfully exported file in Explorer."""
        if self._last_export_path:
            self._reveal_in_explorer(self._last_export_path)

    def refresh_preflight(self):
        self.preflight_list.clear()
        d = self.state.doc
        if not d.has_image or d.result is None:
            return
        from app.print_engine.analyzer import analyse, preflight

        cm_w = self.print_w.value() * {"mm": 0.1, "cm": 1.0, "in": 2.54}[self.print_unit.currentText()]
        cm_h = self.print_h.value() * {"mm": 0.1, "cm": 1.0, "in": 2.54}[self.print_unit.currentText()]
        dpi = self.print_dpi.currentData() or 300
        had_text = "text" in " ".join(d.stats.warnings).lower() or d.stats.content.get("line_count", 0) > 12
        had_faces = "face" in " ".join(d.stats.warnings).lower()
        analysis = analyse(
            d.original,
            d.result,
            cm_w,
            cm_h,
            dpi,
            src_icc=d.src_icc_name,
            dst_icc=self.dst_profile.currentText(),
            gamut_fraction=-1.0,
            had_faces=had_faces,
            had_text=bool(had_text),
        )
        self.state.last_analysis = analysis
        pf = preflight(
            d.result,
            cm_w,
            cm_h,
            dpi,
            self.export_color.currentText(),
            self.dst_profile.currentText(),
            analysis,
        )
        verdict_text = {
            Verdict.EXCELLENT: t("verdict_excellent"),
            Verdict.GOOD: t("verdict_good"),
            Verdict.ACCEPTABLE: t("verdict_acceptable"),
            Verdict.LOW: t("verdict_low"),
            Verdict.RISK: t("verdict_risk"),
        }[analysis.verdict]
        from app.core.i18n import thai_pf_name, thai_warn

        self.preflight_list.addItem(f"{t('quality_analyzer')}: {verdict_text}")
        self.preflight_list.addItem(
            f"{t('effective_ppi')}: {analysis.effective_ppi:.0f}   |   {t('upscale_ratio')}: {analysis.upscale_ratio:.2f}x"
        )
        for item in pf.items:
            mark = "PASS" if item.ok else ("WARN" if item.severity == "warning" else "FAIL")
            self.preflight_list.addItem(f"[{mark}] {thai_pf_name(item.name)}: {thai_warn(item.detail)}")
        for n in analysis.notes:
            self.preflight_list.addItem(f"• {thai_warn(n)}")

    # ================================================================ models
    def _fill_model_override(self):
        """Model dropdown: 'auto' + every installed model, keeping the
        current pick when the list changes (e.g. after a download)."""
        from app.model_manager.manager import CATALOG

        combo = self.model_override
        keep = combo.currentData() or "auto"
        combo.blockSignals(True)
        combo.clear()
        combo.addItem(t("model_auto"), "auto")
        installed = {i["file"] for i in self.state.model_manager.installed()}
        for spec in CATALOG:
            if spec.url.rsplit("/", 1)[-1] in installed:
                combo.addItem(spec.name, spec.key)
        combo.blockSignals(False)
        idx = combo.findData(keep)
        combo.setCurrentIndex(idx if idx >= 0 else 0)

    def refresh_models(self):
        """Rebuild the per-model cards (name, what it's for, actions)."""
        from app.model_manager.manager import CATALOG, _match_key

        while self.models_cards.count() > 1:
            item = self.models_cards.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        installed = {i["file"] for i in self.state.model_manager.installed()}
        n_installed = 0
        for spec in CATALOG:
            fname = spec.url.rsplit("/", 1)[-1]
            has = fname in installed
            n_installed += has
            self.models_cards.insertWidget(self.models_cards.count() - 1, self._model_card(spec, has))
        for extra in installed:
            if not _match_key(extra):
                lbl = QLabel(f"• {extra}  ({t('installed_badge')})")
                lbl.setObjectName("Hint")
                self.models_cards.insertWidget(self.models_cards.count() - 1, lbl)
        self.models_summary.setText(t("models_summary", n=n_installed, total=len(CATALOG)))

    def _model_card(self, spec, has: bool) -> QFrame:
        from app.ui.widgets import Card

        card = Card()
        cb = card.body
        cb.setSpacing(6)

        head = QHBoxLayout()
        from app.ui.icons import icon_pixmap

        mk = QLabel()
        mk.setPixmap(icon_pixmap("cpu", "#4CC79B" if has else "#8F97A5", 16))
        mk.setFixedSize(16, 16)
        head.addWidget(mk)
        name = QLabel(spec.name + ("  " if spec.key == "realesr-general-x4v3" else ""))
        name.setObjectName("ModelName")
        head.addWidget(name)
        head.addStretch(1)
        badge = QLabel(t("installed_badge") if has else t("not_installed_badge"))
        badge.setObjectName("ModelBadge")
        badge.setProperty("installed", "true" if has else "false")
        head.addWidget(badge)
        cb.addLayout(head)

        desc = QLabel(t("use_" + spec.key))
        desc.setObjectName("Hint")
        desc.setWordWrap(True)
        cb.addWidget(desc)

        meta = QLabel(f"{spec.license_note}  ·  x{spec.scale}  ·  VRAM ~{spec.vram_mb} MB  ·  {spec.size_mb} MB")
        meta.setObjectName("Hint")
        meta.setWordWrap(True)
        cb.addWidget(meta)

        btns = QHBoxLayout()
        btns.addStretch(1)
        if has:
            verify = QPushButton(t("verify"))
            verify.clicked.connect(lambda _=False, k=spec.key: self.verify_model(k))
            btns.addWidget(verify)
            remove = QPushButton(t("remove"))
            remove.setObjectName("Danger")
            remove.clicked.connect(lambda _=False, k=spec.key: self.remove_model(k))
            btns.addWidget(remove)
        else:
            dl = QPushButton(t("download"))
            dl.setObjectName("Accent")
            dl.clicked.connect(lambda _=False, k=spec.key: self.download_model(k))
            btns.addWidget(dl)
        cb.addLayout(btns)
        return card

    def download_model(self, key: str):
        from app.workers.workers import ModelDownloadWorker

        self.dl_progress.setVisible(True)
        self.dl_progress.setRange(0, 100)
        self.dl_progress.setValue(0)
        self.dl_cancel_btn.setText(t("cancel"))
        self.dl_cancel_btn.setEnabled(True)
        self.dl_cancel_btn.setVisible(True)
        self.download_worker = ModelDownloadWorker(self.state.model_manager, key)
        self.download_worker.progress.connect(
            lambda d, t_: self.dl_progress.setValue(int(d * 100 / max(1, t_)))
        )
        self.download_worker.finished_ok.connect(
            lambda p: (self.dl_progress.setVisible(False), self.dl_cancel_btn.setVisible(False),
                       self.refresh_models(), self._fill_model_override(),
                       self.model_status.setText(t("download_ok") + f" → {p}"))
        )
        self.download_worker.failed.connect(
            lambda e: (self.dl_progress.setVisible(False), self.dl_cancel_btn.setVisible(False),
                       self.model_status.setText(t("cancelled") if e == "cancelled" else thai_error(e)))
        )
        self.model_status.setText(t("downloading"))
        self.download_worker.start()

    def _cancel_model_download(self):
        """Stop an in-flight model download (the .part file is cleaned up)."""
        if self.download_worker and self.download_worker.isRunning():
            self.download_worker.cancel()
            self.dl_cancel_btn.setEnabled(False)

    # --------------------------------------------------- face restore (CodeFormer)
    def _on_sharpen_changed(self, v: float):
        """Manual sharpness override — feeds EnhanceParams on the next run."""
        self.state.settings.sharpen = float(v)

    def _on_face_toggle(self, on: bool):
        """First time the face toggle is switched on, fetch the 188 MB model.

        The weights are not shipped inside the installer (GitHub caps release
        assets at 2 GiB); switching the toggle on downloads them once, then
        every later run reuses the local copy.
        """
        if not on:
            return
        if getattr(self, "_face_toggle_silent", False):
            return
        from app.ai_engine import face_restore

        if face_restore.is_installed():
            return
        ans = QMessageBox.question(
            self,
            t("face_dl_title"),
            t("face_dl_body"),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes,
        )
        if ans != QMessageBox.Yes:
            self.face_toggle.setChecked(False)
            return
        from PySide6.QtWidgets import QProgressDialog

        dlg = QProgressDialog(t("face_dl_progress"), t("cancel"), 0, 100, self)
        dlg.setWindowTitle(t("face_dl_title"))
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(0)
        dlg.setAutoClose(False)
        dlg.setAutoReset(False)

        from app.workers.workers import FaceWeightsDownloadWorker

        self._face_dl_worker = FaceWeightsDownloadWorker()

        def on_progress(d: int, total: int):
            if total > 0:
                dlg.setValue(int(d * 100 / total))

        self._face_dl_worker.progress.connect(on_progress)
        self._face_dl_worker.done.connect(lambda p: (dlg.close(), self.model_status.setText(t("face_dl_ok"))))
        self._face_dl_worker.failed.connect(lambda e: (
            dlg.close(),
            self.face_toggle.setChecked(False),
            QMessageBox.warning(self, t("face_dl_title"), t("face_dl_fail") + f"\n{e}"),
        ))
        dlg.canceled.connect(self._face_dl_worker.cancel)
        self._face_dl_worker.start()
        dlg.show()

    def verify_model(self, key: str):
        ok, info = self.state.model_manager.verify(key)
        self.model_status.setText((t("verify_ok") if ok else t("verify_failed")) + f": {info}")
        if not ok and QMessageBox.question(
            self, t("repair_model_title"), t("repair_model_body")
        ) == QMessageBox.Yes:
            self.repair_model(key)

    def repair_model(self, key: str):
        """Delete a damaged model file and fetch a clean, checksum-verified copy."""
        mgr = self.state.model_manager
        if not mgr.remove(key):
            self.model_status.setText(t("repairing_model"))
        self.refresh_models()
        self._fill_model_override()
        self.model_status.setText(t("repairing_model"))
        self.download_model(key)

    def remove_model(self, key: str):
        if self.state.model_manager.remove(key):
            self.model_status.setText(t("removed"))
            self.refresh_models()
            self._fill_model_override()

    # ================================================================ settings
    def load_settings_ui(self):
        s = self.state.settings
        self.set_lang_combo.setCurrentText(s.language)
        self.set_theme_combo.setCurrentText(s.theme)
        self.set_fontscale.setValue(float(s.font_scale))
        idx = self.set_renderscale.findData(float(s.render_scale or 1.0))
        if idx >= 0:
            self.set_renderscale.setCurrentIndex(idx)
        self._render_scale_at_open = float(s.render_scale or 1.0)
        self.set_device.setCurrentText(s.device)
        self.set_tile.setValue(s.tile_size)
        self.set_overlap.setValue(s.tile_overlap)
        self.set_threads.setValue(s.threads)
        self.set_output.setText(s.default_output_folder)
        self.set_temp.setText(s.temp_folder)
        idx = self.set_dpi.findData(s.default_dpi)
        if idx >= 0:
            self.set_dpi.setCurrentIndex(idx)
        self._select_profile(self.set_profile, s.default_rgb_profile)
        # seed the export page from the saved defaults so the setting is live
        self._select_profile(self.src_profile, s.default_rgb_profile)
        if s.default_cmyk_profile:
            self._select_profile(self.dst_profile, s.default_cmyk_profile)
        self.set_format.setCurrentText(s.default_export_format)
        self.set_autosave.switch.setChecked(s.auto_save_result)
        self.set_openfolder.switch.setChecked(s.open_folder_after_save)

    def _on_fontscale_changed(self, v: float):
        """Live preview of the text-size slider (debounced so dragging
        doesn't repaint the whole window on every 1% tick)."""
        s = self.state.settings
        s.font_scale = float(v)
        if getattr(self, "_fontscale_timer", None) is None:
            self._fontscale_timer = QTimer(self)
            self._fontscale_timer.setSingleShot(True)
            self._fontscale_timer.setInterval(150)
            self._fontscale_timer.timeout.connect(
                lambda: self.setStyleSheet(qss(s.font_scale))
            )
        self._fontscale_timer.start()

    def save_settings(self):
        s = self.state.settings
        s.language = self.set_lang_combo.currentText()
        s.theme = self.set_theme_combo.currentText()
        s.font_scale = float(self.set_fontscale.value())
        # readability setting applies immediately, no restart needed
        self.setStyleSheet(qss(s.font_scale))
        new_rs = float(self.set_renderscale.currentData())
        if new_rs != getattr(self, "_render_scale_at_open", 1.0):
            from app.ui.widgets import show_toast

            show_toast(self, t("restart_required"), ok=True)
        s.render_scale = new_rs
        s.device = self.set_device.currentText()
        s.tile_size = self.set_tile.value()
        s.tile_overlap = self.set_overlap.value()
        s.threads = self.set_threads.value()
        s.default_output_folder = self.set_output.text().strip()
        s.temp_folder = self.set_temp.text().strip()
        s.default_dpi = self.set_dpi.currentData()
        s.default_rgb_profile = self.set_profile.currentText()
        # remember the export page's CMYK destination as its default
        s.default_cmyk_profile = self.dst_profile.currentText()
        s.default_export_format = self.set_format.currentText()
        s.auto_save_result = self.set_autosave.switch.isChecked()
        s.open_folder_after_save = self.set_openfolder.switch.isChecked()
        try:
            path = s.save()
            self.msg_label.setText(f"{t('settings_saved')} → {path}")
        except Exception as e:
            self.msg_label.setText(f"{t('error')}: {e}")

    # ================================================================ updates
    def _auto_update_check(self):
        """Startup check (fires 3.5 s after launch) — mandatory: opening the
        app always checks, and a newer build installs itself (forced update).
        Silent when already current."""
        if self.worker and self.worker.isRunning():
            return  # busy upscaling — don't compete; next launch will check
        self._start_update_check(manual=False)

    def _check_updates_manual(self):
        self.update_msg.setText("⏳ " + t("update_checking"))
        self._start_update_check(manual=True)

    def _start_update_check(self, manual: bool):
        if self._update_worker is not None and self._update_worker.isRunning():
            return
        from app.workers.workers import UpdateCheckWorker

        self._update_worker = UpdateCheckWorker(self.state.settings.update_manifest_url)
        self._update_worker.found.connect(lambda info, m=manual: self._on_update_found(info, m))
        self._update_worker.uptodate.connect(lambda m=manual: self._on_update_uptodate(m))
        self._update_worker.failed.connect(lambda e, m=manual: self._on_update_failed(e, m))
        self._update_worker.start()

    def _on_update_found(self, info, manual: bool):
        self.update_msg.setText("")
        if manual:
            # manually asked: keep the choice dialog
            self._show_update_dialog(info)
            return
        # forced update: opening the app is the consent — notify and go
        if self.state.busy:
            self.update_msg.setText(t("update_busy"))
            return
        self._start_update_download(info, forced=True)

    def _on_update_uptodate(self, manual: bool):
        if manual:
            from app.core.constants import APP_VERSION

            self.update_msg.setText(t("update_latest").format(APP_VERSION))

    def _on_update_failed(self, err: str, manual: bool):
        if manual:
            self.update_msg.setText(t("update_failed") + f" — {err}")

    def _show_update_dialog(self, info):
        from app.ui.widgets import UpdateDialog

        if self.state.busy:
            # installing replaces the exe while it runs — never mid-job
            self.update_msg.setText(t("update_busy"))
            return
        lang_th = self.state.settings.language != "en"
        notes = info.notes_th if lang_th else info.notes_en
        dlg = UpdateDialog(info.version, notes, self)
        if dlg.exec():
            self._start_update_download(info)

    def _start_update_download(self, info, forced: bool = False):
        from PySide6.QtWidgets import QProgressDialog

        from app.workers.workers import UpdateDownloadWorker

        self._update_forced = forced
        label = (
            t("update_forced").format(version=info.version)
            if forced
            else t("update_downloading")
        )
        self._update_progress = QProgressDialog(label, t("cancel"), 0, 100, self)
        self._update_progress.setWindowTitle(t("update_new_title"))
        self._update_progress.setMinimumDuration(0)
        self._update_progress.setAutoClose(False)
        self._update_progress.setFixedSize(460, 130)
        # the label above already shows MB progress — a % inside the bar
        # straddles green/dark halves and reads poorly, so blank the text
        # (PySide6 exposes no bar() getter; the format property does it)
        self._update_progress.setStyleSheet(
            "QProgressDialog { background: #1E1E1E; border: 1px solid #333333; }"
            "QProgressDialog QLabel { color: #E9E9E9; font-size: 13px; background: transparent;"
            " border: none; padding: 2px 4px; }"
            "QProgressDialog QProgressBar { background: #232323; border: 1px solid #3A3A3A;"
            " border-radius: 8px; text-align: center; color: #FFFFFF; font-weight: 700;"
            " min-height: 18px; qproperty-format: \"\"; }"
            "QProgressDialog QProgressBar::chunk { background: #2680EB; border-radius: 7px; }"
            "QProgressDialog QPushButton { color: #B0B0B0; background: transparent;"
            " border: 1px solid #444444; border-radius: 8px; padding: 6px 18px; }"
            "QProgressDialog QPushButton:hover { border-color: #4A4A4A; color: #E9E9E9; }"
        )
        self._update_dl_worker = UpdateDownloadWorker(info)
        self._update_progress.canceled.connect(self._update_dl_worker.cancel)
        self._update_dl_worker.progress.connect(self._on_update_dl_progress)
        self._update_dl_worker.done.connect(self._on_update_dl_done)
        self._update_dl_worker.failed.connect(self._on_update_dl_failed)
        self._update_dl_worker.start()

    def _on_update_dl_progress(self, done: int, total: int):
        if total > 0:
            self._update_progress.setRange(0, 100)
            self._update_progress.setValue(int(done * 100 / total))
            self._update_progress.setLabelText(
                f"{t('update_downloading')}  {done / 1048576:.0f} / {total / 1048576:.0f} MB"
            )
        else:
            self._update_progress.setRange(0, 0)  # unknown size -> busy bar

    def _on_update_dl_done(self, path):
        self._update_progress.close()
        if getattr(self, "_update_forced", False):
            # forced update: no extra ceremony — hand over and restart
            self._launch_update(path)
            return
        box = QMessageBox(self)
        box.setWindowTitle(t("update_new_title"))
        box.setText(t("update_launching"))
        box.setStyleSheet(
            "QMessageBox { background: #1E1E1E; border: 1px solid #333333; }"
            "QMessageBox QLabel { color: #E9E9E9; font-size: 13.5px; background: transparent;"
            " border: none; }"
            "QMessageBox QPushButton { color: #FFFFFF; background: #0D66D0; border: none;"
            " border-radius: 8px; padding: 8px 24px; font-weight: 800; min-width: 90px; }"
            "QMessageBox QPushButton:hover { background: #1473E6; }"
        )
        box.exec()
        self._launch_update(path)

    def _on_update_dl_failed(self, err: str):
        self._update_progress.close()
        if err == "cancelled":
            return  # user-initiated — not an error
        QMessageBox.warning(self, t("update_download_failed"), err)

    def _launch_update(self, path):
        """Hand over to the new installer.

        The old handoff built the command as a Python list: list quoting turns
        every quote into \" which cmd then mis-parses — on a real machine that
        surfaced as "Windows cannot find '\'" and the update never ran. The
        handoff now goes through PowerShell and WAITS for this exact process
        to exit (no blind 2 s race), so files are unlocked before the silent
        in-place update starts."""
        import os
        import subprocess

        from app.core.constants import RELEASES_PAGE

        if self.state.busy:
            self.update_msg.setText(t("update_busy"))
            return
        # if the installer can't start, open the releases page — the app is
        # about to close, so a failed launch must never end in silence
        installer = str(path).replace(chr(39), chr(39) * 2)
        ps_cmd = (
            f"Wait-Process -Id {os.getpid()} -Timeout 60 -ErrorAction SilentlyContinue; "
            f"try {{ Start-Process -FilePath '{installer}' -ArgumentList '/SILENT' }} "
            f"catch {{ Start-Process '{RELEASES_PAGE}' }}"
        )
        subprocess.Popen(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps_cmd],
            creationflags=subprocess.CREATE_NO_WINDOW,
            close_fds=True,
        )
        self.close()

    # ================================================================ misc
    def toggle_language(self):
        self.state.set_language("en" if self.state.settings.language == "th" else "th")
        self.retranslate_ui()

    def retranslate_ui(self):
        from app.core.constants import APP_NAME, APP_VERSION

        # title bar keeps it short — just the name and version
        self.setWindowTitle(f"{APP_NAME}  ·  v{APP_VERSION}")
        self.brand.setText("CZ-UPSCALER")
        self.brand_sub.setText("PRINT STUDIO")
        self.top_ver.setText("v" + APP_VERSION)
        for gkey, (glbl, _pages) in self.nav_group_labels.items():
            glbl.setText(t(gkey))
        for key, page in NAV_KEYS:
            self.nav_buttons[page].setText(t(key))
        self.lang_btn.setText("EN" if self.state.settings.language == "th" else "ไทย")
        self.nav_more_btn.setText(
            ("▾  " + t("nav_less")) if self.nav_more_btn.isChecked() else ("▸  " + t("nav_more"))
        )
        self.open_btn.setText(t("open_image"))
        self.clear_btn.setText(t("clear_image"))
        # the two view toggles are icon-only: their words never fit beside
        # everything else on a 1024-wide window; tooltips carry the labels
        self.view_original_btn.setText("")
        self.view_original_btn.setToolTip(t("original"))
        from app.core.i18n import wrap_thai as _wrap

        for key, (title_lbl, desc_lbl) in getattr(self, "work_tile_labels", {}).items():
            title_lbl.setText(_wrap(t("tile_" + key)))
            desc_lbl.setText(_wrap(t("tile_" + key + "_desc")))
            if key in getattr(self, "work_tiles", {}):
                self.work_tiles[key].setToolTip(t("tile_" + key + "_desc"))
        self.split_btn.setText("")
        self.split_btn.setToolTip(t("split_view"))
        self.zoom_fit_btn.setText(t("fit_short"))
        self.drop_area.set_hint(t("drop_hint"))
        for c in (self.canvas, self.enhance_canvas, self.print_canvas, self.color_canvas, self.export_canvas):
            c.placeholder = t("drop_hint") + "\n" + t("drop_sub")
        # presets / right panel (reference-style)
        self.panel_title.setText(t("panel_title"))
        self.add_image_btn.setText(t("add_image"))
        if getattr(self, "mode_card", None) is not None and self.mode_card.title_lbl is not None:
            self.mode_card.title_lbl.setText(t("work_mode"))
        if getattr(self, "tune_card", None) is not None and self.tune_card.title_lbl is not None:
            self.tune_card.title_lbl.setText(t("tuning"))
        self.lbl_model.setText(t("model"))
        self._fill_model_override()
        self.lbl_engine.setText(t("engine"))
        self.save_toggle.retranslate(t("save_mode"), t("save_mode_desc"))
        self.ai_toggle.retranslate(t("use_ai"), t("use_ai_desc"))
        self.compare_toggle.retranslate(t("compare_after"), t("compare_after_desc"))
        self.preset_note.setText(t("simple_note"))
        self.lbl_scale.setText(t("scale_x"))
        self.lbl_sharpen.setText(t("sharpen"))
        self.sharpen_slider.retranslate(t("sharpen"))
        self.lbl_noise.setText(t("noise"))
        self.lbl_tile.setText(t("tile_size"))
        self.tile_hint.setText(t("tile_hint"))
        self.lbl_tta.setText(t("tta"))
        self.tta_hint.setText(t("tta_hint"))
        self._on_advanced_toggle(self.advanced_toggle.isChecked())
        self._refresh_preset_hint()
        # right panel
        self.face_toggle.retranslate(t("face_protection"), t("face_protection_desc"))
        self.alpha_toggle.retranslate(t("keep_alpha"), t("keep_alpha_desc"))
        self.text_toggle.retranslate(t("text_protection"))
        self.auto_enhance_btn.setText(t("auto_enhance"))
        self.lbl_w.setText(t("width"))
        self.lbl_h.setText(t("height"))
        self.lbl_dpi.setText(t("dpi"))
        if self.print_card.title_lbl is not None:
            self.print_card.title_lbl.setText(t("print_target"))
        self.start_btn.setText(t("start"))
        self.download_btn.setText(t("download_result"))
        self.cancel_btn.setText(t("cancel"))
        self.status_label.setText(t("ready"))
        # enhance
        self.enhance_title.setText(t("nav_enhance"))
        self.enhance_sub.setText(t("enhance_sub"))
        self.enhance_reset_btn.setText("↩  " + t("reset"))
        self.enhance_hint.setText(t("enhance_hint"))
        self.auto_enhance_btn.setText(t("auto_enhance"))
        # history
        self.history_title.setText(t("history_title"))
        self.history_sub.setText(t("history_sub"))
        self.clear_history_btn.setText(t("clear_history"))
        self.history_empty.setText(t("history_empty"))
        # enhance
        self.enhance_title.setText(t("nav_enhance"))
        self.enhance_sub.setText(t("enhance_sub"))
        self.enhance_reset_btn.setText("↩  " + t("reset"))
        self.enhance_hint.setText(t("enhance_hint"))
        self.auto_enhance_btn.setText(t("auto_enhance"))
        # print
        self.print_title.setText(t("nav_print_size"))
        self.print_sub.setText(t("print_sub"))
        self.print_card_size.title_lbl.setText(t("print_target"))
        self.print_card_prep.title_lbl.setText(t("print_prep"))
        self.print_apply_btn.setText("✓  " + t("print_preview"))
        # color
        self.color_title.setText(t("nav_color"))
        self.color_sub.setText(t("color_sub"))
        self.color_card.title_lbl.setText(t("color_card"))
        self.bpc_check.retranslate(t("bpc"), t("bpc_desc"))
        self.convert_btn.setText(t("soft_proof"))
        self.import_icc_btn.setText(t("icc_import"))
        # export
        self.export_title.setText(t("nav_export"))
        self.export_sub.setText(t("export_sub"))
        self.export_card_fmt.title_lbl.setText(t("export_card"))
        self.export_card_prep.title_lbl.setText(t("print_prep"))
        self.export_card_pf.title_lbl.setText(t("preflight"))
        self.export_marks.retranslate(t("bleed_marks"), t("bleed_marks_desc"))
        self.export_btn.setText(t("export_now"))
        self.open_export_folder_btn.setText(t("open_folder"))
        # models
        self.model_status.setText("")
        self.models_title.setText(t("nav_models"))
        # settings
        self.settings_save_btn.setText(t("save_settings"))
        self.settings_title.setText(t("nav_settings"))
        self.settings_sub.setText(t("settings_sub"))
        self.set_card_update.title_lbl.setText(t("set_update"))
        self.set_update_hint.setText(t("update_auto_hint"))
        self.set_card_general.title_lbl.setText(t("set_general"))
        self.set_card_perf.title_lbl.setText(t("set_performance"))
        self.set_card_files.title_lbl.setText(t("set_files"))
        self.set_card_print.title_lbl.setText(t("set_print"))
        self.set_fontscale.retranslate(t("font_scale"))
        self.set_autosave.retranslate(t("auto_save"), t("autosave_desc"))
        self.set_openfolder.retranslate(t("open_folder_after_save"), t("openfolder_desc"))
        self.update_now_btn.setText(t("update_check_now"))
        self.set_rendscale_hint.setText(t("render_scale_desc"))
        self.set_output_browse.setText(t("browse"))
        from app.core.constants import APP_VERSION

        self.credit_lbl.setText(f"v{APP_VERSION}  ·  {t('credit')}")
        # Thai has no inter-word spaces: Qt treats a whole sentence as one
        # unbreakable word, so long labels force their panel wider than the
        # window (clipped UI on smaller screens). Allow wrapping + insert
        # zero-width spaces once the final texts are in place.
        self._wrap_thai_labels(self)
        self.about_lbl.setText(f"CZ-UPSCALER v{APP_VERSION}  ·  {t('credit')}  ·  © 2026 CZPrint")
        if self.state.doc.has_image:
            self.refresh_models()
            self.refresh_preflight()

    def _refresh_hardware_chips(self):
        import sys

        from app.core.hardware import detect, refresh_ram_only

        if "torch" in sys.modules:
            self.state.resources = detect()
        else:
            # torch import failed at startup — do NOT retry it from this
            # timer: a first import here could race a worker's own first
            # import and corrupt the interpreter
            self.state.resources = refresh_ram_only(self.state.resources)
        cuda = self.state.resources.cuda_available
        dot = "#4CC79B" if cuda else "#F5A623"
        self.device_label.setText(
            f'<span style="color:{dot};">●</span>  {t("gpu_cpu")}: {"CUDA" if cuda else "CPU"}'
        )
        res = self.state.resources
        used = max(0, res.total_ram_mb - res.free_ram_mb)
        self.mem_label.setText(
            f'<span style="color:#4C8DFF;">●</span>  {t("memory")}: '
            f"{used} / {res.total_ram_mb} MB"
        )

    # ================================================================ events
    def _restore_window_size(self):
        """Open at the remembered size, but never bigger than the screen.

        The dev machine is 2K, but customers run anything from 720p laptops
        (often with 150% Windows scaling, which leaves 1280x720 logical
        pixels) up to 4K monitors — so always clamp to real geometry."""
        s = self.state.settings
        scr = (self.screen() or QGuiApplication.primaryScreen()).availableGeometry()
        w, h = fitted_window_size(scr.width(), scr.height(), s.win_w, s.win_h)
        self.resize(w, h)
        if s.win_maximized and scr.width() >= 1024 and scr.height() >= 620:
            self.setWindowState(Qt.WindowMaximized)

    def closeEvent(self, ev):
        s = self.state.settings
        # remember the window size for the next session (per machine);
        # maximized closes keep the last normal size so un-maximizing
        # next time restores something sane
        s.win_maximized = self.isMaximized()
        if not self.isMaximized():
            s.win_w, s.win_h = self.width(), self.height()
        try:
            s.save()
        except Exception:
            pass
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
            self.worker.wait(3000)
        super().closeEvent(ev)

    def eventFilter(self, obj, ev):
        """Pumpkin logo does a little hop on hover."""
        if obj is self._brand_logo and ev.type() == QEvent.Enter:
            w = self._brand_logo
            running = getattr(w, "_bounce", None)
            if running is None or running.state() != QPropertyAnimation.Running:
                base = w.pos()
                anim = QPropertyAnimation(w, b"pos", w)
                anim.setKeyValueAt(0.0, base)
                anim.setKeyValueAt(0.5, base + QPoint(0, -6))
                anim.setKeyValueAt(1.0, base)
                anim.setDuration(420)
                anim.setEasingCurve(QEasingCurve.OutBounce)
                anim.finished.connect(lambda: setattr(w, "_bounce", None))
                w._bounce = anim
                anim.start()
        return super().eventFilter(obj, ev)

    def dragEnterEvent(self, ev: QDragEnterEvent):
        if ev.mimeData().hasUrls():
            self.drop_area.set_drag_over(True)
            ev.acceptProposedAction()

    def leaveEvent(self, ev):
        self.drop_area.set_drag_over(False)
        super().leaveEvent(ev)

    def dropEvent(self, ev: QDropEvent):
        self.drop_area.set_drag_over(False)
        for url in ev.mimeData().urls():
            p = url.toLocalFile()
            if p:
                self.open_file(p)
                return
