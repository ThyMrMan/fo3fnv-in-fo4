"""The furniture window: pick a furniture, idle marker or idle, where it is placed and a clip; see FO4's body beside FNV's,
frame by frame, among what stands around, with what each touches and warnings.

See: docs/fork/fo4_furniture_viewer.md#run
"""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit, QListWidget, QPushButton, QSlider,
                               QSplitter, QVBoxLayout, QWidget)

from fo4_import.app.creature.session import SIDES
from fo4_import.app.furniture import measure
from fo4_import.app.furniture.report import VIEW, placed
from fo4_import.app.furniture.sequence import Sequence, parse
from fo4_import.app.furniture.session import FNV_BODIES, Session
from fo4_import.app.hold.window import FRAME_MS, KEY, add, filled, filtered, labeled
from fo4_import.app.preview.materials import Materials
from fo4_import.app.preview.viewer import PreviewWidget

#: The place combo's first row, and how many places it lists.
ALONE, MOST = 'The furniture alone', 200


class FurnitureWindow(QWidget):
    """The window over one Session."""

    def __init__(self, session: Session):
        """Show `session`'s spots."""
        super().__init__()
        self.session, self.materials, self.timer = session, Materials(session.files), QTimer(self)
        self._make()
        self._connect()
        self._place()
        for key in sorted(session.shop.spots):
            add(self.spots, key, key)

    def _make(self) -> None:
        """Make every control."""
        self.spots, self.clips, self.find = QListWidget(), QListWidget(), QLineEdit()
        self.places, self.sides, self.sex = QComboBox(), QComboBox(), QComboBox()
        self.sides.addItems(SIDES)
        self.sex.addItems(list(FNV_BODIES))
        self.sex.setCurrentText(self.session.sex)
        self.view, self.said, self.slider = PreviewWidget(), QLabel('Pick a spot.'), QSlider(Qt.Orientation.Horizontal)
        self.play, self.felt = QPushButton('Play'), QCheckBox('Measure this frame')
        self.order, self.run = QLineEdit(), None
        self.felt.setChecked(True)
        self.said.setWordWrap(True)
        self.view.camera = VIEW
        self.find.setPlaceholderText('Filter (BarKeep, stool, idle marker)')
        self.order.setPlaceholderText('Clips or idles in turn, then Enter (PoseA_Idle1*2 LooseCrouchTalkB)')

    def _connect(self) -> None:
        """Connect every control."""
        self.timer.timeout.connect(self.step)
        self.find.textChanged.connect(lambda text: filtered(self.spots, text))
        self.spots.currentItemChanged.connect(lambda item, _: item and self.pick(item.data(KEY)))
        self.clips.currentItemChanged.connect(lambda item, _: item and self.pick_clip())
        self.places.currentIndexChanged.connect(lambda _: self.load())
        self.sides.currentIndexChanged.connect(lambda _: self.upload())
        self.sex.currentTextChanged.connect(self.dress)
        self.slider.valueChanged.connect(lambda _: self.draw())
        self.felt.toggled.connect(lambda _: self.draw())
        self.play.clicked.connect(self.toggle)
        self.order.returnPressed.connect(self.pick_clip)

    def _place(self) -> None:
        """Spots on the left, places and clips beside them, the view and its controls on the right."""
        row, panes = QHBoxLayout(), QSplitter()
        for item in (self.play, self.felt):
            row.addWidget(item)
        panes.addWidget(filled((self.find, self.spots)))
        panes.addWidget(filled((labeled('Body', self.sex), labeled('Place', self.places), self.clips,
                                labeled('Sequence', self.order))))
        panes.addWidget(filled((self.view, labeled('Show', self.sides), labeled('Frame', self.slider), row, self.said)))
        panes.setStretchFactor(2, 1)
        QVBoxLayout(self).addWidget(panes)
        self.places.setMinimumContentsLength(20)
        self.setWindowTitle('Furniture and idles')
        self.resize(1500, 900)

    def pick(self, key: str) -> None:
        """Show spot `key` at its first place."""
        self.spot = self.session.shop.spots[key]
        self.places.blockSignals(True)
        self.places.clear()
        self.places.addItem(ALONE, None)
        for cell, ref in placed(self.session, self.spot)[:MOST]:
            self.places.addItem(f'{ref[8]} in cell {cell}', (cell, ref))
        self.places.setCurrentIndex(min(1, self.places.count() - 1))
        self.places.blockSignals(False)
        self.load()

    def load(self) -> None:
        """Show the picked spot at the picked place."""
        kept = self.clip()
        self.session.pick(self.spot, self.places.currentData())
        self.clips.blockSignals(True)
        self.clips.clear()
        names = list(self.spot.clips)
        for name in names:
            add(self.clips, name, name)
        wanted = kept if kept in names else self.spot.first()
        self.clips.setCurrentRow(names.index(wanted) if names else -1)
        self.clips.blockSignals(False)
        self.warned = {}
        self.pick_clip()

    def dress(self, sex: str) -> None:
        """Use `sex`'s bodies."""
        self.session.dress(sex)
        self.warned = {}
        self.upload()

    def clip(self) -> str:
        """The picked clip, '' for none."""
        item = self.clips.currentItem()
        return item.data(KEY) if item else ''

    def pick_clip(self) -> None:
        """Show the typed sequence, else the picked clip, from its first frame."""
        self.run, failed = None, ''
        if self.order.text().strip() and self.session.spot is not None:
            try:
                self.run = Sequence(self.session, parse(self.order.text()))
            except KeyError as error:
                failed = str(error)
        self.slider.blockSignals(True)
        self.slider.setRange(0, (self.run.count() if self.run else self.session.count(self.clip())) - 1)
        self.slider.setValue(0)
        self.slider.blockSignals(False)
        self.upload()
        if failed:
            self.said.setText(f'Sequence: {failed}')

    def shown(self) -> list:
        """Pose the shown frame of the sequence or clip; the Parts to draw."""
        if self.run:
            return self.run.show(self.slider.value(), self.sides.currentText())
        return self.session.show(self.clip(), self.slider.value(), self.sides.currentText())

    def upload(self) -> None:
        """Draw the shown parts anew."""
        if self.session.spot is None:
            return
        parts = self.shown()
        self.view.show_model(parts, self.session.surfaces(parts, self.materials))
        self.draw()

    def described(self) -> str:
        """The sequence's step and seams, else the picked clip's describe()."""
        if not self.run:
            return self.describe()
        seams = [f'{label}: ours {"-" if a is None else f"{a:.1f}"}, FNV\'s {"-" if b is None else f"{b:.1f}"}'
                 for label, a, b in self.run.jumps()]
        warned = [f'WARNING: {text}' for _, _, text in self.run.warnings()]
        return '\n'.join([self.run.where(self.slider.value()), 'Jumps at seams (units):', *seams, *warned])

    def describe(self) -> str:
        """The picked clip's files, what the bodies touch, and warnings."""
        name, spot = self.clip(), self.spot
        source = spot.fnv_clip(name)
        lines = [f'Keywords: {" ".join(spot.words) or "none"}', f'Ours: {spot.clips.get(name, "none")}',
                 f'FNV: {source.kf + (f" ({source.piece})" if source.piece else "") if source else "none"}']
        if self.felt.isChecked():
            lines.append(measure.words(self.session, name, self.slider.value()))
        if name not in self.warned:
            self.warned[name] = measure.warnings(self.session, name)
        return '\n'.join(lines + [f'WARNING: {text}' for _, _, text in self.warned[name]])

    def draw(self) -> None:
        """Pose the shown frame and redraw; the words wait while playing."""
        if self.session.spot is None:
            return
        if not self.timer.isActive():
            self.said.setText(self.described())
        self.shown()
        self.view.move_model()

    def toggle(self) -> None:
        """Play or pause."""
        if self.timer.isActive():
            self.timer.stop()
        else:
            self.timer.start(FRAME_MS)
        self.play.setText('Pause' if self.timer.isActive() else 'Play')
        self.draw()

    def step(self) -> None:
        """The next frame, round to the first."""
        last = self.slider.maximum()
        self.slider.setValue(0 if self.slider.value() >= last else self.slider.value() + 1)
