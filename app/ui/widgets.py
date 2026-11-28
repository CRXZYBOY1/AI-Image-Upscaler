"""Reusable themed widgets."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QImage, QMouseEvent, QPainter, QPainterPath, QPen, QPixmap, QWheelEvent
from PySide6.QtWidgets import (
    QAbstractButton,
    QDialog,
    QButtonGroup,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)


class ToggleSwitch(QAbstractButton):
    """Pill-shaped on/off switch, custom painted (no animation dependencies)."""

    def __init__(self, checked: bool = False, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setFixedSize(46, 24)
        self.setCursor(Qt.PointingHandCursor)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect().adjusted(1, 1, -2, -2)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#2680EB") if self.isChecked() else QColor("#3A3A3A"))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        p.setBrush(QColor("#FFFFFF") if self.isChecked() else QColor("#C0C0C0"))
        d = r.height() - 6
        x = r.right() - d - 3 if self.isChecked() else r.left() + 3
        p.drawEllipse(QRectF(x, r.top() + 3, d, d))

    def sizeHint(self) -> QSize:
        return QSize(46, 24)


class ToggleRow(QFrame):
    """Toggle + title + description, the reference UI's switch row."""

    def __init__(self, title: str, desc: str = "", checked: bool = False, parent=None):
        super().__init__(parent)
        self.setObjectName("ToggleRow")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 9, 12, 9)
        lay.setSpacing(10)
        self.switch = ToggleSwitch(checked)
        lay.addWidget(self.switch, 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(2)
        from app.core.i18n import wrap_thai

        self.lbl = QLabel(wrap_thai(title))
        self.lbl.setObjectName("ToggleTitle")
        self.lbl.setWordWrap(True)
        col.addWidget(self.lbl)
        self.desc: QLabel | None = None
        if desc:
            self.desc = QLabel(wrap_thai(desc))
            self.desc.setObjectName("Hint")
            self.desc.setWordWrap(True)
            col.addWidget(self.desc)
        lay.addLayout(col, 1)

    def retranslate(self, title: str, desc: str = ""):
        from app.core.i18n import wrap_thai

        self.lbl.setText(wrap_thai(title))
        if self.desc is not None and desc:
            self.desc.setText(wrap_thai(desc))

    def isChecked(self) -> bool:  # noqa: F811 — delegate for readability
        return self.switch.isChecked()

    def setChecked(self, on: bool):  # noqa: F811
        self.switch.setChecked(on)


class SectionLabel(QLabel):
    """Coloured section heading with an emoji prefix."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self.setObjectName("SectionLabel")


class Segmented(QWidget):
    """Row of mutually exclusive pill buttons — the reference UI's segmented control."""

    changed = Signal(str)

    def __init__(self, options: list[tuple[str, str]], selected: str | None = None, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.buttons: dict[str, QPushButton] = {}
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        for value, label in options:
            b = QPushButton(label)
            b.setCheckable(True)
            b.setObjectName("Segment")
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.NoFocus)
            self.group.addButton(b)
            b._seg_value = value
            self.buttons[value] = b
            lay.addWidget(b, 1)
            b.toggled.connect(lambda on, v=value: self.changed.emit(v) if on else None)
        if selected in self.buttons:
            self.buttons[selected].setChecked(True)

    def value(self) -> str | None:
        for v, b in self.buttons.items():
            if b.isChecked():
                return v
        return None

    def set_value(self, v: str):
        b = self.buttons.get(v)
        if b is not None:
            b.setChecked(True)

    def set_enabled_all(self, on: bool):
        for b in self.buttons.values():
            b.setEnabled(on)


class PresetTile(QFrame):
    """Big emoji tile for the preset grid (2-line label + click selection)."""

    clicked = Signal()

    def __init__(self, emoji: str, title: str, desc: str, parent=None):
        super().__init__(parent)
        self.setObjectName("PresetTile")
        self.setCursor(Qt.PointingHandCursor)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 10, 6, 10)
        lay.setSpacing(3)
        self.emoji_lbl = QLabel(emoji)
        self.emoji_lbl.setObjectName("TileEmoji")
        self.emoji_lbl.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.emoji_lbl)
        self.title_lbl = QLabel(title)
        self.title_lbl.setObjectName("TileTitle")
        self.title_lbl.setWordWrap(True)
        self.title_lbl.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.title_lbl)
        self.desc_lbl = QLabel(desc)
        self.desc_lbl.setObjectName("Hint")
        self.desc_lbl.setWordWrap(True)
        self.desc_lbl.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.desc_lbl)
        self._selected = False

    def is_selected(self) -> bool:
        return self._selected

    def set_selected(self, on: bool):
        self._selected = on
        self.setProperty("selected", "true" if on else "false")
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def mousePressEvent(self, ev: QMouseEvent):
        self.clicked.emit()
        super().mousePressEvent(ev)

    def retranslate(self, title: str, desc: str):
        self.title_lbl.setText(title)
        self.desc_lbl.setText(desc)


class Card(QFrame):
    """Titled container used across all panels."""

    def __init__(
        self,
        title: str = "",
        parent=None,
        icon: str = "",
        icon_color: str = "#8A8A8A",
    ):
        super().__init__(parent)
        self.setObjectName("Card")
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 14)
        lay.setSpacing(10)
        self.title_lbl: QLabel | None = None
        if title:
            head = QHBoxLayout()
            head.setSpacing(7)
            if icon:
                from app.ui.icons import icon_pixmap

                ic = QLabel()
                ic.setPixmap(icon_pixmap(icon, icon_color, 14))
                ic.setFixedSize(14, 14)
                head.addWidget(ic)
            lbl = QLabel(title)
            lbl.setObjectName("CardTitle")
            head.addWidget(lbl)
            head.addStretch(1)
            lay.addLayout(head)
            self.title_lbl = lbl
        self.body = QVBoxLayout()
        self.body.setSpacing(9)
        lay.addLayout(self.body)
        lay.addStretch(0)


class LabeledSlider(QWidget):
    """Slider with name, value readout and optional reset-to-zero."""

    valueChanged = Signal(float)

    def __init__(self, label: str, minimum=0, maximum=100, value=0, suffix="", parent=None):
        super().__init__(parent)
        self.suffix = suffix
        self.scale = 100.0
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        self.name_lbl = QLabel(label)
        self.name_lbl.setMinimumWidth(96)
        row.addWidget(self.name_lbl)
        self.slider = NoWheelSlider(Qt.Horizontal)
        self.slider.setRange(int(minimum * self.scale), int(maximum * self.scale))
        self.slider.setValue(int(value * self.scale))
        self.slider.valueChanged.connect(self._emit)
        row.addWidget(self.slider, 1)
        self.value_lbl = QLabel()
        self.value_lbl.setMinimumWidth(52)
        self.value_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        row.addWidget(self.value_lbl)
        self._refresh_label()

    def _emit(self, v: int):
        self._refresh_label()
        self.valueChanged.emit(v / self.scale)

    def _refresh_label(self):
        v = self.slider.value() / self.scale
        if self.suffix == "%":
            self.value_lbl.setText(f"{v * 100:.0f}%")
        else:
            self.value_lbl.setText(f"{v:.2f}".rstrip("0").rstrip(".") or "0")

    def value(self) -> float:
        return self.slider.value() / self.scale

    def setValue(self, v: float):
        self.slider.blockSignals(True)
        self.slider.setValue(int(v * self.scale))
        self.slider.blockSignals(False)
        self._refresh_label()

    def retranslate(self, label: str, desc: str | None = None):
        self.name_lbl.setText(label)
        if desc is not None and getattr(self, "desc_lbl", None) is not None:
            self.desc_lbl.setText(desc)


def _numpy_to_qimage(arr) -> QImage:
    """uint8 HxWx3 / HxWx4 / HxW -> QImage (copies data)."""
    import numpy as np

    if arr is None:
        return QImage()
    a = np.ascontiguousarray(arr)
    h, w = a.shape[:2]
    if a.ndim == 2:
        q = QImage(a.data, w, h, w, QImage.Format_Grayscale8)
    elif a.shape[2] == 3:
        # numpy RGB -> QImage RGB888 expects the same byte order
        q = QImage(a.data, w, h, 3 * w, QImage.Format_RGB888)
    elif a.shape[2] == 4:
        q = QImage(a.data, w, h, 4 * w, QImage.Format_RGBA8888)
    else:
        return QImage()
    return q.copy()  # detach from the numpy buffer


def _tile_starts(size: int, tile: int, overlap: int):
    """Mirror of ai_engine._tile_starts so the canvas can highlight exactly
    the tile the worker is processing, in the same row-major order."""
    step = max(1, tile - overlap)
    starts = list(range(0, max(1, size - overlap), step))
    starts.append(max(0, size - tile))
    seen, out = set(), []
    for s in starts:
        s = min(max(0, s), max(0, size - tile)) if size > tile else 0
        if s in seen:
            continue
        seen.add(s)
        out.append((s, min(s + tile, size)))
    if not out:
        out = [(0, size)]
    return out


class ImageCanvas(QWidget):
    """Zoom / pan canvas with optional split compare and print-frame overlay."""

    zoomChanged = Signal(float)

    ZOOMS = (0.25, 0.5, 1.0, 2.0, 4.0)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(320, 240)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self._pix: QPixmap | None = None
        self._right_pix: QPixmap | None = None
        self.zoom = 0.0  # 0 = fit
        self.zoom_index = 2
        self.pan_x = 0
        self.pan_y = 0
        self.split_pos = 0.5
        self.split_enabled = False
        self.show_right = False
        self.print_frame_cm: tuple[float, float] | None = None
        self.print_frame_dpi = 0
        self._drag_from = None
        self.placeholder = ""  # shown when no image is loaded
        self._job: dict | None = None  # live AI-tile progress (begin_job)
        self.setAcceptDrops(False)

    # ---------- live job view ----------
    def begin_job(self, tile: int, overlap: int):
        """Show the AI worker chewing through this image tile by tile."""
        from app.core.i18n import t

        self._job = {
            "tile": max(64, int(tile)),
            "overlap": max(0, int(overlap)),
            "done": 0,
            "total": 0,
            "text": t("job_running"),
        }
        self.update()

    def job_progress(self, done: int, total: int, text: str = ""):
        if self._job:
            self._job.update(done=int(done), total=int(total), text=text)
            self.update()

    def end_job(self):
        if self._job:
            self._job = None
            self.update()

    # ---------- data ----------
    def set_image(self, arr):
        self._pix = None if arr is None else QPixmap.fromImage(_numpy_to_qimage(arr))
        self.update()

    def set_right_image(self, arr):
        self._right_pix = None if arr is None else QPixmap.fromImage(_numpy_to_qimage(arr))
        self.update()

    def clear(self):
        self._pix = None
        self._right_pix = None
        self.update()

    # ---------- view ----------
    def _fit_scale(self) -> float:
        if not self._pix:
            return 1.0
        pw, ph = self._pix.width(), self._pix.height()
        if pw == 0 or ph == 0:
            return 1.0
        mw, mh = self.width() - 24, self.height() - 24
        return min(mw / pw, mh / ph)

    def _scale(self) -> float:
        return self._fit_scale() if self.zoom == 0 else self.zoom

    def set_zoom(self, z: float):
        self.zoom = z
        self.zoomChanged.emit(z)
        self.update()

    def zoom_in(self):
        self.zoom_index = min(len(self.ZOOMS) - 1, self.zoom_index + 1)
        self.set_zoom(self.ZOOMS[self.zoom_index])

    def zoom_out(self):
        self.zoom_index = max(0, self.zoom_index - 1)
        self.set_zoom(self.ZOOMS[self.zoom_index])

    def zoom_fit(self):
        self.set_zoom(0.0)
        self.pan_x = self.pan_y = 0

    def zoom_100(self):
        self.zoom_index = 2
        self.set_zoom(1.0)

    def reset_pan(self):
        self.pan_x = self.pan_y = 0
        self.update()

    # ---------- painting ----------
    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        # photo well — a slightly raised surface with a rounded border so the
        # canvas reads as "images live here", distinct from the page behind it.
        # Same tone as the DropBtn so dashed = drop target in the user's mind.
        well = QPainterPath()
        well.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 16, 16)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#1A1A1A"))
        p.drawPath(well)

        if not self._pix:
            from app.ui.icons import icon_pixmap

            ic = icon_pixmap("image", "#4C4C4C", 44)
            p.drawPixmap(self.width() // 2 - 22, self.height() // 2 - 60, ic)
            p.setPen(QColor("#8A8A8A"))
            text = self.placeholder or "—"
            f = p.font()
            f.setPointSize(13)
            p.setFont(f)
            p.drawText(self.rect().adjusted(0, 40, 0, 0), Qt.AlignCenter, text)
            # dashed rim = "drop an image here" (matches the add-image button)
            p.setBrush(Qt.NoBrush)  # or the border stroke re-fills over the text
            p.setPen(QPen(QColor("#3A3A3A"), 1, Qt.DashLine))
            p.drawPath(well)
            return

        s = self._scale()
        w = int(self._pix.width() * s)
        h = int(self._pix.height() * s)
        ox = (self.width() - w) // 2 + self.pan_x
        oy = (self.height() - h) // 2 + self.pan_y
        target = QRectF(ox, oy, w, h)

        # keep the picture inside the well while zooming / panning
        p.setClipPath(well)

        # framed look: rounded corners + a soft offset shadow under the print
        radius = 12.0
        frame = QPainterPath()
        frame.addRoundedRect(target, radius, radius)
        for grow, alpha, dy in ((16, 26, 8), (9, 34, 4), (3, 46, 1)):
            sp = QPainterPath()
            sp.addRoundedRect(
                target.adjusted(-grow / 2, -grow / 2 + dy, grow / 2, grow / 2 + dy),
                radius + grow / 2,
                radius + grow / 2,
            )
            p.fillPath(sp, QColor(0, 0, 0, alpha))
        p.setClipPath(frame)

        if self.split_enabled and self._right_pix:
            cut = int(ox + w * self.split_pos)
            p.drawPixmap(target.toRect(), self._pix)
            src = QRectF(0, 0, self._right_pix.width() * self.split_pos, self._right_pix.height())
            p.drawPixmap(QRectF(ox, oy, cut - ox, h), self._right_pix, src)
            pen = QPen(QColor("#2680EB"), 2)
            p.setPen(pen)
            p.drawLine(cut, oy, cut, oy + h)
            p.setBrush(QColor("#2680EB"))
            p.drawEllipse(cut - 5, oy + h // 2 - 5, 10, 10)
            p.setBrush(Qt.NoBrush)  # drawRect below would fill with the green brush
        elif self.show_right and self._right_pix:
            p.drawPixmap(target.toRect(), self._right_pix)
        else:
            p.drawPixmap(target.toRect(), self._pix)

        # live job view — the original dims down and every finished AI tile
        # comes back bright, so it's obvious the worker is chewing through
        job = self._job
        if job and self._pix and job["total"] > 0:
            ih, iw = self._pix.height(), self._pix.width()
            ys = _tile_starts(ih, job["tile"], job["overlap"])
            xs = _tile_starts(iw, job["tile"], job["overlap"])
            total = len(ys) * len(xs)
            done = max(0, min(job["done"], total))
            p.fillRect(self.rect(), QColor(0, 0, 0, 140))
            idx = 0
            for (y0, y1) in ys:
                for (x0, x1) in xs:
                    rx = ox + x0 * s
                    ry = oy + y0 * s
                    rect = QRectF(rx, ry, (x1 - x0) * s, (y1 - y0) * s)
                    if idx < done:
                        # finished tile: show it at full brightness
                        p.drawPixmap(rect, self._pix, QRectF(x0, y0, x1 - x0, y1 - y0))
                    elif idx == done and done < total:
                        # the tile being processed right now
                        p.setPen(QPen(QColor("#2680EB"), 2, Qt.DashLine))
                        p.setBrush(QColor(38, 128, 235, 40))
                        p.drawRect(rect)
                    idx += 1

        p.setClipping(False)

        # progress pill (percent, tiles, ETA — text comes from the worker UI)
        job = self._job
        if job and self._pix and (job["total"] > 0 or job["text"]):
            text = job["text"] or f"{job['done']}/{job['total']}"
            f2 = p.font()
            f2.setPointSize(10)
            f2.setBold(True)
            p.setFont(f2)
            br = p.boundingRect(
                QRect(0, 0, self.width(), self.height()), Qt.AlignHCenter | Qt.AlignTop, text
            )
            pill = QRectF(br.x() - 16, 12, br.width() + 32, br.height() + 12)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(20, 20, 20, 230))
            p.drawRoundedRect(pill, 10, 10)
            p.setPen(QColor("#CFE4FF"))
            p.drawText(pill, Qt.AlignCenter, text)

        # print frame overlay (trim size in canvas pixels)
        if self.print_frame_cm and self.print_frame_dpi:
            fw_cm, fh_cm = self.print_frame_cm
            fw = fw_cm / 2.54 * self.print_frame_dpi * s
            fh = fh_cm / 2.54 * self.print_frame_dpi * s
            fx = (self.width() - fw) / 2 + self.pan_x
            fy = (self.height() - fh) / 2 + self.pan_y
            p.setPen(QPen(QColor("#F5A623"), 1.5, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawRect(QRectF(fx, fy, fw, fh))
            p.setPen(QColor("#F5A623"))
            p.drawText(int(fx) + 6, int(fy) - 6, f"{fw_cm:.1f} x {fh_cm:.1f} cm")

        # solid rim while an image is loaded
        p.setPen(QPen(QColor("#3A3A3A"), 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(well)

    # ---------- interaction ----------
    def wheelEvent(self, ev: QWheelEvent):
        """Mouse wheel = zoom in/out, anchored at the cursor."""
        delta = ev.angleDelta().y()
        if delta == 0:
            ev.ignore()
            return
        self._zoom_at(1.15 ** (delta / 120.0), ev.position())
        ev.accept()

    def _zoom_at(self, factor: float, pos) -> None:
        """Zoom by `factor` keeping the image point under `pos` stationary."""
        if not self._pix:
            return
        old = self._scale()
        new = max(0.05, min(16.0, old * factor))
        if abs(new - old) < 1e-6:
            return
        iw, ih = self._pix.width(), self._pix.height()
        ox = (self.width() - iw * old) / 2 + self.pan_x
        oy = (self.height() - ih * old) / 2 + self.pan_y
        ix = (pos.x() - ox) / old
        iy = (pos.y() - oy) / old
        self.zoom = new  # leaving fit mode
        ox2 = (self.width() - iw * new) / 2
        oy2 = (self.height() - ih * new) / 2
        self.pan_x = pos.x() - ix * new - ox2
        self.pan_y = pos.y() - iy * new - oy2
        self.zoomChanged.emit(self.zoom)
        self.update()

    def mousePressEvent(self, ev: QMouseEvent):
        if self.split_enabled and self._pix:
            s = self._scale()
            w = self._pix.width() * s
            ox = (self.width() - w) / 2 + self.pan_x
            if abs(ev.position().x() - (ox + w * self.split_pos)) < 8:
                self._drag_from = ("split", ev.position().x())
                ev.accept()
                return
        self._drag_from = ("pan", ev.position())
        super().mousePressEvent(ev)

    def mouseMoveEvent(self, ev: QMouseEvent):
        if self._drag_from:
            kind, start = self._drag_from
            if kind == "split" and self._pix:
                s = self._scale()
                w = self._pix.width() * s
                ox = (self.width() - w) / 2 + self.pan_x
                self.split_pos = max(0.02, min(0.98, (ev.position().x() - ox) / max(1, w)))
                self.update()
            else:
                dx = int(ev.position().x() - start.x())
                dy = int(ev.position().y() - start.y())
                self.pan_x += dx
                self.pan_y += dy
                self._drag_from = ("pan", ev.position())
                self.update()
            ev.accept()
            return
        super().mouseMoveEvent(ev)

    def mouseReleaseEvent(self, ev: QMouseEvent):
        self._drag_from = None
        super().mouseReleaseEvent(ev)


def show_toast(parent, text: str, ok: bool = True, ms: int = 3200):
    """Neon toast at the window's bottom-right that fades away by itself.

    Only one toast at a time per parent — a new one replaces the previous."""
    from PySide6.QtCore import QPropertyAnimation, QTimer
    from PySide6.QtWidgets import QGraphicsOpacityEffect, QLabel

    old = getattr(parent, "_toast", None)
    if old is not None:
        try:
            old.hide()
            old.deleteLater()
        except Exception:
            pass
        parent._toast = None

    toast = QLabel(text, parent)
    toast.setObjectName("ToastOk" if ok else "ToastErr")
    toast.setWordWrap(True)
    toast.setMaximumWidth(460)
    toast.adjustSize()
    margin = 26
    x = max(margin, parent.width() - toast.width() - margin)
    y = max(margin, parent.height() - toast.height() - margin - 84)  # clear bottom bar
    toast.move(x, y)
    eff = QGraphicsOpacityEffect(toast)
    eff.setOpacity(0.0)
    toast.setGraphicsEffect(eff)
    toast.show()
    toast.raise_()
    parent._toast = toast

    fin = QPropertyAnimation(eff, b"opacity", toast)
    fin.setDuration(220)
    fin.setStartValue(0.0)
    fin.setEndValue(1.0)
    fin.start()
    toast._fin = fin

    def _fade_out():
        if not toast.isVisible():
            return
        out = QPropertyAnimation(eff, b"opacity", toast)
        out.setDuration(420)
        out.setStartValue(1.0)
        out.setEndValue(0.0)
        out.finished.connect(toast.hide)
        out.finished.connect(toast.deleteLater)
        out.start()
        toast._out = out

    QTimer.singleShot(ms, _fade_out)


# ---------------------------------------------------------------- scroll safety
class NoWheelComboBox(QComboBox):
    """Combo that never hijacks the scroll wheel, and lights up with a neon
    glow around the field while its option list is open.

    Default Qt behaviour changes the selected item when the cursor happens
    to pass over the combo while scrolling a panel — values changed by
    accident while the user only meant to scroll."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._glow = None
        self.view().window().installEventFilter(self)

    def wheelEvent(self, ev):
        ev.ignore()  # let the parent scroll area keep scrolling

    def showPopup(self):
        # the popup's own border carries the elevation; the old neon halo was
        # pure decoration (and off-palette now)
        super().showPopup()

    def eventFilter(self, obj, ev):
        from PySide6.QtCore import QEvent

        if ev.type() == QEvent.Hide and obj is self.view().window():
            # popup closed — turn the field glow back off
            if self._glow is not None:
                self.setGraphicsEffect(None)
                self._glow = None
        return super().eventFilter(obj, ev)


class _SelectingSpinFilter(QObject):
    """Keep a numeric field in "replace the whole value" state.

    A print size is always REPLACED, never edited digit-by-digit: clicking
    selects the whole number (a click can never mean "insert here"), and the
    first keystroke into a field that already holds a value selects it too.
    Backspace/Delete and the arrows still edit the caret, and Ctrl/Cmd
    combinations (copy/paste) are left alone.

    Without this a field shows "2.0 cm" and, once the caret sits behind the
    suffix, typing lands AFTER "cm" — the spin box's validator rejects the
    text, and the widget silently puts the old value back. Every number the
    user types then "becomes" the old value instead of landing.
    """

    def __init__(self, spin):
        super().__init__(spin)
        self.spin = spin

    def eventFilter(self, obj, ev):
        le = self.spin.lineEdit()
        if obj is not le:
            return False
        if ev.type() == QEvent.MouseButtonPress and ev.button() == Qt.LeftButton:
            # take focus and select everything right now — the press is
            # swallowed (caret placement is pointless when all is selected).
            # Synchronous: a queued selectAll loses the race with the first
            # keystroke, which is how "200 into 22" produced "222".
            le.setFocus()
            self.spin.selectAll()
            return True
        if ev.type() == QEvent.KeyPress and ev.text():
            # typing a digit into an untouched value must start a fresh number,
            # not append behind the suffix or into the middle of the old one
            if not le.isModified():
                self.spin.selectAll()
        return False


def _install_select_all(spin):
    spin._select_filter = _SelectingSpinFilter(spin)  # kept as an attribute so
    spin.lineEdit().installEventFilter(spin._select_filter)  # it outlives __init__
    return spin


class NoWheelSpinBox(QSpinBox):
    def wheelEvent(self, ev):
        ev.ignore()

    def __init__(self, parent=None):
        super().__init__(parent)
        _install_select_all(self)

    def focusInEvent(self, ev):
        super().focusInEvent(ev)
        self.selectAll()


class NoWheelDoubleSpinBox(QDoubleSpinBox):
    def wheelEvent(self, ev):
        ev.ignore()

    def __init__(self, parent=None):
        super().__init__(parent)
        _install_select_all(self)

    def focusInEvent(self, ev):
        super().focusInEvent(ev)
        self.selectAll()


class NoWheelSlider(QSlider):
    def wheelEvent(self, ev):
        ev.ignore()


class UpdateDialog(QDialog):
    """Update-available card in the app's own theme — logo, neon version
    pill, wrapped notes, one clear primary action + a quiet 'later'."""

    def __init__(self, version: str, notes: str = "", parent=None):
        from PySide6.QtWidgets import QDialog

        super().__init__(parent)
        from app.core.constants import APP_ICON
        from app.core.i18n import t

        self.setWindowTitle(t("update_new_title"))
        self.setMinimumWidth(470)
        self.setStyleSheet(
            "QDialog { background: #1E1E1E; border: 1px solid #333333; }"
            "QLabel { background: transparent; }"
        )
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 20)
        lay.setSpacing(12)

        # ---- header: logo + title + neon version pill
        head = QHBoxLayout()
        head.setSpacing(14)
        if APP_ICON.exists():
            logo = QLabel()
            logo.setPixmap(
                QPixmap(str(APP_ICON)).scaled(46, 46, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            )
            head.addWidget(logo)
        col = QVBoxLayout()
        col.setSpacing(6)
        title = QLabel("  " + t("update_new_title"))
        title.setStyleSheet("color: #E9E9E9; font-size: 19px; font-weight: 700;")
        pill_row = QHBoxLayout()
        pill_row.setSpacing(0)
        pill = QLabel(f"  v{version}  ")
        pill.setStyleSheet(
            "QLabel { color: #FFFFFF; background: #0D66D0; border-radius: 11px;"
            "  padding: 3px 12px; font-weight: 800; font-size: 13px; }"
        )
        pill_row.addWidget(pill)
        pill_row.addStretch(1)
        col.addWidget(title)
        col.addLayout(pill_row)
        head.addLayout(col, 1)
        lay.addLayout(head)

        # ---- body
        body = QLabel(t("update_new_text").format(version))
        body.setWordWrap(True)
        body.setStyleSheet("color: #E9E9E9; font-size: 14px;")
        lay.addWidget(body)
        if notes:
            notes_lbl = QLabel(notes)
            notes_lbl.setWordWrap(True)
            notes_lbl.setStyleSheet(
                "color: #B0B0B0; font-size: 12.5px; background: #1A1A1A;"
                " border: 1px solid #333333; border-radius: 8px; padding: 10px 12px;"
            )
            lay.addWidget(notes_lbl)
        lay.addSpacing(4)

        # ---- actions
        btns = QHBoxLayout()
        btns.setSpacing(10)
        btns.addStretch(1)
        later = QPushButton(t("update_later"))
        later.setCursor(Qt.PointingHandCursor)
        later.setStyleSheet(
            "QPushButton { color: #B0B0B0; background: transparent;"
            " border: 1px solid #444444; border-radius: 8px; padding: 8px 20px; }"
            "QPushButton:hover { border-color: #4A4A4A; color: #E9E9E9; }"
        )
        dl = QPushButton("  " + t("update_download"))
        dl.setCursor(Qt.PointingHandCursor)
        dl.setDefault(True)
        dl.setStyleSheet(
            "QPushButton { color: #FFFFFF; background: #0D66D0; border: none;"
            " border-radius: 8px; padding: 9px 22px; font-weight: 800; }"
            "QPushButton:hover { background: #1473E6; }"
            "QPushButton:pressed { background: #0957B0; }"
        )
        later.clicked.connect(self.reject)
        dl.clicked.connect(self.accept)
        btns.addWidget(later)
        btns.addWidget(dl)
        lay.addLayout(btns)

class HistoryPreviewDialog(QDialog):
    """Preview popup for a history item.

    Opening from history used to replace the current work immediately — the
    new file loaded over the workspace with no warning. The popup makes the
    destructive step an explicit button ("โหลดเข้าสู่โปรแกรม") and leaves
    "open in the default program" and "close" as the safe choices."""

    def __init__(self, path: str, parent=None):
        super().__init__(parent)
        from pathlib import Path as _Path

        from app.core.i18n import t

        self._path = str(path)
        # QDialog is a separate window: it must carry the app stylesheet
        # explicitly or it renders in the light OS default
        if parent is not None and parent.styleSheet():
            self.setStyleSheet(parent.styleSheet())
        # frosted-glass card: frameless, translucent, real acrylic blur behind
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        from app.ui.effects import enable_acrylic

        enable_acrylic(self, tint_alpha=0xAA)
        self.setObjectName("HistoryPreview")
        self.setWindowTitle(t("history_preview"))
        self.setMinimumSize(560, 460)
        self.resize(760, 600)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 14)
        lay.setSpacing(10)

        pic = QLabel()
        pic.setObjectName("PreviewImage")
        pic.setAlignment(Qt.AlignCenter)
        pic.setMinimumHeight(260)
        p = _Path(path)
        ok = False
        try:
            from PIL import Image as PILImage

            with PILImage.open(path) as im:
                im.thumbnail((880, 560))
                mode = "RGBA" if im.mode in ("RGBA", "LA", "PA") else "RGB"
                im = im.convert(mode)
                data = im.tobytes()
                qim = QImage(
                    data,
                    im.width,
                    im.height,
                    im.width * (4 if mode == "RGBA" else 3),
                    QImage.Format_RGBA8888 if mode == "RGBA" else QImage.Format_RGB888,
                )
                pic.setPixmap(QPixmap.fromImage(qim.copy()))
                ok = True
        except Exception:
            pic.setText(t("file_missing"))
        self._image_ok = ok
        lay.addWidget(pic, 1)

        name = QLabel()
        name.setObjectName("HistoryName")
        from PySide6.QtGui import QFontMetrics as _FM

        name.setText(_FM(name.font()).elidedText(p.name, Qt.ElideMiddle, 620))
        name.setToolTip(str(p))
        lay.addWidget(name)

        meta = QLabel()
        meta.setObjectName("HistoryMeta")
        meta.setWordWrap(True)
        if ok and p.exists():
            try:
                from PIL import Image as PILImage
                import time as _time

                with PILImage.open(path) as im:
                    w, h = im.size
                mb = p.stat().st_size / 1048576
                when = _time.strftime("%d/%m/%Y %H:%M", _time.localtime(p.stat().st_mtime))
                meta.setText(f"{w}×{h} px  ·  {mb:.1f} MB  ·  {when}")
            except Exception:
                meta.setText(str(p))
        else:
            meta.setText(str(p))
            meta.setObjectName("Warning")
        lay.addWidget(meta)

        row = QHBoxLayout()
        row.setSpacing(8)
        ext_btn = QPushButton("↗  " + t("open_external"))
        ext_btn.setCursor(Qt.PointingHandCursor)
        ext_btn.clicked.connect(self._open_external)
        row.addWidget(ext_btn)
        row.addStretch(1)
        close_btn = QPushButton(t("close"))
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.clicked.connect(self.reject)
        row.addWidget(close_btn)
        load_btn = QPushButton("⤵  " + t("load_into_app"))
        load_btn.setObjectName("Primary")
        load_btn.setCursor(Qt.PointingHandCursor)
        load_btn.setDefault(True)
        load_btn.clicked.connect(self.accept)
        row.addWidget(load_btn)
        lay.addLayout(row)

    def _open_external(self):
        import os

        try:
            os.startfile(self._path)
        except Exception:
            pass

