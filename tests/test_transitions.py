import os
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtCore import QEasingCurve, QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFrame, QPushButton, QWidget

from bluepencil.transitions import _Slide, _Transition, prepare_slide, prepare_transition


class TransitionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        motion = patch('bluepencil.transitions._motion_allowed', return_value=True)
        self.motion = motion.start()
        self.addCleanup(motion.stop)
        self.panel = QWidget()
        self.panel.resize(480, 340)
        self.grid = QFrame(self.panel)
        self.grid.setGeometry(self.panel.rect())
        self.grid.setStyleSheet('background: white')
        self.button = QPushButton(self.grid)
        self.button.setGeometry(20, 20, 140, 62)
        self.button.setStyleSheet('background: red; border: 0')
        self.detail = QPushButton(self.panel)
        self.detail.setGeometry(self.panel.rect())
        self.detail.setStyleSheet('background: blue; border: 0')
        self.detail.hide()
        self.panel.show()
        self.addCleanup(self.panel.close)
        self.app.processEvents()

    def layers(self, kind=_Transition):
        return [layer for layer in self.panel.findChildren(kind) if layer.isVisible()]

    def slide(self, forward=True):
        play = prepare_slide(self.panel, forward=forward)
        self.grid.setVisible(not forward)
        self.detail.setVisible(forward)
        (self.detail if forward else self.button).setFocus()
        play()

    def switch(self, expanding=True):
        origin, target = (self.button, self.detail) if expanding else (self.detail, self.button)
        start = prepare_transition(self.panel, origin, expanding=expanding)
        self.grid.setVisible(not expanding)
        self.detail.setVisible(expanding)
        target.setFocus()
        start(target)

    def color(self, x, y):
        frame = self.panel.grab()
        return frame.toImage().pixelColor(QPoint(x, y) * frame.devicePixelRatio()).name()

    def test_slide_moves_both_screens_horizontally_in_each_direction(self):
        self.button.move(300, 20)
        marker = QFrame(self.detail)
        marker.setGeometry(60, 20, 140, 62)
        marker.setStyleSheet('background: #00ff00')
        marker.show()
        for forward in (True, False):
            with self.subTest(forward=forward):
                initial = self.color(120, 200)
                self.slide(forward)
                layer, = self.layers(_Slide)
                self.assertEqual(self.color(120, 200), initial)
                layer.animation.setEasingCurve(QEasingCurve.Type.Linear)
                layer.animation.setCurrentTime(layer.animation.duration() // 2)
                # The right half of Home and left half of the document meet in the middle.
                self.assertEqual(self.color(120, 200), '#ffffff')
                self.assertEqual(self.color(360, 200), '#0000ff')
                self.assertEqual(self.color(120, 42), '#ff0000')
                self.assertEqual(self.color(360, 42), '#00ff00')
                layer.animation.setCurrentTime(layer.animation.duration())
                self.assertFalse(self.layers(_Slide))
                self.assertEqual(self.color(120, 200), '#0000ff' if forward else '#ffffff')

    def test_slide_interruption_and_resize_leave_the_live_screen_in_focus(self):
        self.slide()
        old, = self.layers(_Slide)
        self.assertIs(self.panel.childAt(80, 40), self.detail)
        old.animation.setCurrentTime(old.animation.duration() // 3)
        self.slide(False)
        self.assertFalse(old.isVisible())
        self.assertEqual(len(self.layers(_Slide)), 1)
        self.panel.resize(500, 300)
        self.assertFalse(self.layers(_Slide))
        self.assertTrue(self.button.hasFocus())
        self.assertEqual(self.color(60, 42), '#ff0000')

    def test_slide_skips_snapshots_when_motion_disabled(self):
        self.motion.return_value = False
        with patch.object(self.panel, 'grab', side_effect=AssertionError):
            self.slide()
        self.assertFalse(self.layers(_Slide))
        self.assertEqual(self.color(60, 42), '#0000ff')

    def test_expansion_and_contraction_are_anchored_to_the_button(self):
        for expanding in (True, False):
            with self.subTest(expanding=expanding):
                initial = self.color(60, 42)
                self.switch(expanding)
                layer, = self.layers()
                self.assertEqual(self.color(60, 42), initial)
                self.assertTrue(layer.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents))
                layer.animation.setCurrentTime(layer.animation.duration() // 4)
                self.assertEqual(self.color(60, 42), '#0000ff')
                self.assertEqual(self.color(460, 315), '#ffffff')
                layer.animation.setCurrentTime(layer.animation.duration())
                self.assertFalse(self.layers())
                self.assertEqual(self.color(60, 42), '#0000ff' if expanding else '#ff0000')

    def test_interrupt_and_resize_discard_stale_frames_without_changing_focus(self):
        self.switch()
        self.assertIs(self.panel.childAt(80, 40), self.detail)
        self.assertTrue(self.detail.hasFocus())
        layer, = self.layers()
        layer.animation.setCurrentTime(60)
        self.switch(False)
        self.assertEqual(len(self.layers()), 1)
        self.assertFalse(layer.isVisible())
        self.assertTrue(self.button.hasFocus())
        self.panel.resize(500, 300)
        self.assertFalse(self.layers())

    def test_keyboard_input_reaches_target_immediately(self):
        clicks = []
        self.detail.clicked.connect(lambda: clicks.append(True))
        self.switch()
        QTest.keyClick(self.detail, Qt.Key.Key_Space)
        self.assertEqual(clicks, [True])
        self.assertFalse(self.layers())

    def test_skip_snapshots_when_motion_disabled_or_container_hidden(self):
        self.motion.return_value = False
        with patch.object(self.panel, 'grab', side_effect=AssertionError):
            self.switch()
            self.motion.return_value = True
            self.panel.hide()
            self.switch(False)
        self.assertFalse(self.layers())
