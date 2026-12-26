"""Clickable calibration controls and brightness readouts."""
import math

from PySide6.QtCore import Qt, Signal, QSignalBlocker, QPointF, QRectF
from PySide6.QtGui import QIntValidator, QColor, QPainter, QLinearGradient, QPen
from PySide6.QtWidgets import QWidget, QHBoxLayout, QSlider, QLineEdit, QStyle, QStyleOptionSlider

from .core import parse_time, timecode


class ClickSlider(QSlider):
    """Jump on click and follow the cursor while dragging."""
    def __init__(self):
        super().__init__(Qt.Horizontal)
        self.setFocusPolicy(Qt.StrongFocus)

    def jump(self, event):
        option = QStyleOptionSlider()
        self.initStyleOption(option)
        handle = self.style().subControlRect(QStyle.CC_Slider, option, QStyle.SC_SliderHandle, self)
        span = max(1, self.width() - handle.width())
        pixel = round(event.position().x() - handle.width() / 2)
        self.setValue(QStyle.sliderValueFromPosition(self.minimum(), self.maximum(), pixel, span, option.upsideDown))

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            super().mousePressEvent(event)
            return
        self.setFocus(Qt.MouseFocusReason)
        self.setSliderDown(True)
        self.jump(event)
        event.accept()

    def mouseMoveEvent(self, event):
        if self.isSliderDown():
            self.jump(event)
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.isSliderDown():
            self.jump(event)
            self.setSliderDown(False)
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    def wheelEvent(self, event):
        # Scrolling the setup panel shouldn't inadvertently change a measurement.
        event.ignore()


class ValueSlider(QWidget):
    valueChanged = Signal(int)

    def __init__(self, minimum, maximum, value, *, odd=False, logarithmic=False):
        super().__init__()
        self.low = minimum
        self.high = maximum
        self.odd = odd
        self.logarithmic = logarithmic
        self._value = None
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.slider = ClickSlider()
        self.editor = QLineEdit()
        self.editor.setFixedWidth(77)
        self.editor.setAlignment(Qt.AlignRight)
        self.editor.setValidator(QIntValidator(minimum, maximum, self.editor))
        self.editor.setToolTip('Type an exact value and press Enter.')
        layout.addWidget(self.slider, 1)
        layout.addWidget(self.editor)
        positions = 2000 if logarithmic else (maximum - minimum) // (2 if odd else 1)
        self.slider.setRange(0, positions)
        self.slider.setPageStep(80 if logarithmic else (2 if odd else 10))
        self.slider.valueChanged.connect(self.from_position)
        self.editor.editingFinished.connect(self.from_text)
        self.setValue(value)

    def value(self):
        return self._value

    def _show_value(self, value):
        changed = value != self._value
        self._value = value
        self.editor.setText(str(value))
        if changed:
            self.valueChanged.emit(value)

    def setValue(self, value):
        value = max(self.low, min(self.high, int(value)))
        if self.odd and value % 2 == 0:
            value = min(self.high, value + 1)
        if self.logarithmic:
            position = round(math.log(value / self.low) / math.log(self.high / self.low) * self.slider.maximum())
        else:
            position = (value - self.low) // (2 if self.odd else 1)
        with QSignalBlocker(self.slider):
            self.slider.setValue(position)
        self._show_value(value)

    def from_position(self, position):
        if self.logarithmic:
            value = round(self.low * (self.high / self.low) ** (position / self.slider.maximum()))
        else:
            value = self.low + position * (2 if self.odd else 1)
        self._show_value(value)

    def from_text(self):
        value, valid = self.editor.validator().locale().toInt(self.editor.text())
        if valid and self.editor.hasAcceptableInput():
            self.setValue(value)
        else:
            self.editor.setText(str(self._value))


class TimeField(QWidget):
    """A timecode and slider share the same value. Typing retains fractional precision."""
    def __init__(self, text, *, live_minutes=False):
        super().__init__()
        self.limit = 1200.0
        self.live_minutes = live_minutes
        self.lower_neighbor = None
        self.upper_neighbor = None
        self.slider = ClickSlider()
        self.editor = QLineEdit(text)
        self.editor.setFixedWidth(105)
        self.editor.setAccessibleName('Exact experiment time')
        self.editor.setToolTip('Enter seconds, MM:SS or HH:MM:SS, including fractional seconds.')
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.slider, 1)
        layout.addWidget(self.editor)
        self.slider.valueChanged.connect(self._slider_changed)
        self.editor.textChanged.connect(self._time_changed)
        if live_minutes:
            self.slider.setRange(1, 60)
            self.slider.setPageStep(5)
            self.slider.setToolTip('Drag in whole minutes. Type an exact or longer duration in the time field.')
            self._time_changed(text)
        else:
            self.set_video_duration(self.limit)

    def set_video_duration(self, duration):
        self.limit = max(float(duration), .001)
        with QSignalBlocker(self.slider):
            self.slider.setRange(0, max(1, min(2_000_000_000, round(self.limit * 1000))))
            self.slider.setPageStep(max(1, self.slider.maximum() // 20))
        self._time_changed(self.editor.text())

    def _time_changed(self, text):
        try:
            value = parse_time(text)
        except ValueError:
            return
        with QSignalBlocker(self.slider):
            if self.live_minutes:
                minutes = min(2_000_000_000, max(1, round(value / 60)))
                self.slider.setMaximum(max(self.slider.maximum(), minutes))
                self.slider.setValue(minutes)
            else:
                self.slider.setValue(round(min(value, self.limit) / self.limit * self.slider.maximum()))

    def _slider_changed(self, position):
        if self.live_minutes:
            self.editor.setText(timecode(position * 60))
            return
        value = self.limit * position / self.slider.maximum()
        try:
            if self.lower_neighbor is not None:
                value = max(value, parse_time(self.lower_neighbor.text()) + .001)
            if self.upper_neighbor is not None:
                value = min(value, parse_time(self.upper_neighbor.text()) - .001)
        except ValueError:
            pass  # The other time field may contain partially typed text.
        self.editor.setText(timecode(max(0, min(self.limit, value))))
        self._time_changed(self.editor.text())


class BrightnessScale(QWidget):
    """Sample medians and the detector cutoff on a 0–255 gray ramp."""
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(72)
        self.rat = None
        self.floor = None
        self.threshold = 155
        self.setToolTip('The markers show the median of each patch. The line shows the current cutoff.')

    def set_values(self, rat, floor, threshold):
        self.rat = rat
        self.floor = floor
        self.threshold = threshold
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        left, right = 8, max(9, self.width() - 8)
        width = right - left
        ramp = QRectF(left, 17, width, 14)
        gradient = QLinearGradient(left, 0, right, 0)
        gradient.setColorAt(0, QColor('#000000'))
        gradient.setColorAt(1, QColor('#ffffff'))
        painter.fillRect(ramp, gradient)
        painter.setPen(QColor('#a8afa8'))
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(ramp)
        painter.setPen(QColor('#485149'))
        painter.drawText(left, 12, '0')
        painter.drawText(right - painter.fontMetrics().horizontalAdvance('255'), 12, '255')
        cutoff_ink = QColor('#804306')
        painter.setPen(cutoff_ink)
        cutoff_text = f'Cutoff {self.threshold}'
        painter.drawText(QPointF(left + (width - painter.fontMetrics().horizontalAdvance(cutoff_text)) / 2, 12), cutoff_text)
        cutoff_x = left + width * self.threshold / 255
        for color, weight in [(QColor('#ffffff'), 4), (cutoff_ink, 2)]:
            painter.setPen(QPen(color, weight))
            painter.drawLine(QPointF(cutoff_x, 15), QPointF(cutoff_x, 33))
        for sample, y, label, color in [(self.rat, 49, 'Rat', '#185b3c'), (self.floor, 68, 'Floor', '#654477')]:
            if sample is None:
                continue
            x = left + width * sample.median / 255
            text = f'{label} {sample.median:.0f}'
            text_width = painter.fontMetrics().horizontalAdvance(text)
            text_x = x + 7 if x + 7 + text_width < right else max(left, x - 7 - text_width)
            painter.setPen(QColor(color))
            painter.setBrush(QColor(color))
            painter.drawEllipse(QPointF(x, y - 4), 3, 3)
            painter.drawText(QPointF(text_x, y), text)
