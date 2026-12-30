"""Horizontal navigation between screens and in-place expansion of Home cards."""
from PySide6.QtCore import QEasingCurve, QEvent, QPoint, QRect, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QPainter, QPainterPath, QRegion
from PySide6.QtWidgets import QApplication, QWidget


def _motion_allowed():
    hints = QApplication.styleHints()
    return hints.accessibility().motionPreference() != Qt.MotionPreference.ReducedMotion


def _bounds(container, widget):
    return QRect(widget.mapTo(container, QPoint()), widget.size()).intersected(container.rect())


def _capture(container):
    before = container.grab()
    # Capture an interrupted transition at its current frame, then retire it
    # before grabbing the destination. Never wait for the old animation.
    for layer in container.findChildren(_Overlay):
        if layer.isVisible():
            layer.finish()
    return before


def prepare_slide(container: QWidget, *, forward=True):
    """Keep Home on the left. Call the result after changing the visible screen."""
    if not container.isVisible() or not _motion_allowed():
        return lambda: None
    before = _capture(container)

    def play():
        if not container.isVisible() or before.isNull():
            return
        if container.layout():
            container.layout().activate()
        after = container.grab()
        if not after.isNull() and before.size() == after.size():
            _Slide(container, before, after, forward)

    return play


def prepare_transition(container: QWidget, origin: QWidget, *, expanding: bool = True):
    """Capture the starting state. Call the result after laying out the destination."""
    if not container.isVisible() or not origin.isVisible() or not _motion_allowed():
        return lambda target: None

    start = _bounds(container, origin)
    before = _capture(container)

    def play(target):
        if not target.isVisible() or before.isNull() or start.isEmpty():
            return
        if container.layout():
            container.layout().activate()
        after = container.grab()
        end = _bounds(container, target)
        if after.isNull() or before.size() != after.size() or end.isEmpty():
            return
        small, large = (before, start), (after, end)
        if not expanding:
            small, large = large, small
        _Transition(container, small, large, expanding)

    return play


class _Overlay(QWidget):
    def _start(self, forward, duration, easing):
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        # The base snapshot covers the whole container. Avoid repainting
        # the live PDF and all thumbnails underneath it on every frame.
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setGeometry(self.parentWidget().rect())
        self.animation = QVariantAnimation(self)
        self.animation.setStartValue(0.0 if forward else 1.0)
        self.animation.setEndValue(1.0 if forward else 0.0)
        self.animation.setDuration(duration)
        self.animation.setEasingCurve(easing)
        self.animation.valueChanged.connect(self.update)
        self.animation.finished.connect(self.finish)
        QApplication.instance().installEventFilter(self)
        self.show()
        self.animation.start()

    def eventFilter(self, watched, event):
        kind = event.type()
        if ((kind in (QEvent.Type.Resize, QEvent.Type.Hide) and watched is self.parentWidget())
                or kind in (QEvent.Type.KeyPress, QEvent.Type.MouseButtonPress, QEvent.Type.Wheel)):
            self.finish()
        return False

    def finish(self):
        QApplication.instance().removeEventFilter(self)
        self.animation.stop()
        self.hide()
        self.deleteLater()


class _Slide(_Overlay):
    def __init__(self, container, before, after, forward):
        super().__init__(container)
        self.left, self.right = (before, after) if forward else (after, before)
        self._start(forward, 240, QEasingCurve.Type.InOutQuad)

    def paintEvent(self, event):
        offset = round(self.width() * self.animation.currentValue())
        with QPainter(self) as painter:
            painter.drawPixmap(-offset, 0, self.left)
            painter.drawPixmap(self.width() - offset, 0, self.right)


class _Transition(_Overlay):
    def __init__(self, container, small, large, expanding):
        super().__init__(container)
        self.base, self.origin = small
        self.expanded, self.destination = large
        self._start(expanding, 220 if expanding else 195, QEasingCurve.Type.OutCubic)

    def paintEvent(self, event):
        t = self.animation.currentValue()
        with QPainter(self) as painter:
            if t >= 1:
                painter.drawPixmap(0, 0, self.expanded)
                return
            painter.drawPixmap(0, 0, self.base)
            if t <= 0:
                return
            # The toolbar and side panels enter independently of the page.
            if self.destination != self.rect():
                painter.save()
                painter.setClipRegion(QRegion(self.rect()) - QRegion(self.destination))
                painter.setOpacity(t * t)
                painter.drawPixmap(0, round(-8 * (1 - t)), self.expanded)
                painter.restore()

            # Morph the bounds, not the aspect ratio of the PDF or controls.
            frame = QRectF(self.origin)
            target = QRectF(self.destination)
            frame.translate((target.topLeft() - frame.topLeft()) * t)
            frame.setSize(frame.size() * (1 - t) + target.size() * t)
            radius = 8 * (1 - t)
            path = QPainterPath()
            path.addRoundedRect(frame, radius, radius)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setClipPath(path)
            painter.setOpacity(min(1.0, t * 3))
            zoom = max(frame.width() / target.width(), frame.height() / target.height(), 0.88 + 0.12 * t)
            painter.translate(frame.center() - target.center() * zoom)
            painter.scale(zoom, zoom)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawPixmap(0, 0, self.expanded)
