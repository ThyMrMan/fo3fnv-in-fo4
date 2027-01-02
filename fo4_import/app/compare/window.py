"""The model compare window: pick an object, see two of its versions on either side of a divider, keep one.

See: docs/fork/fo4_model_compare.md#run
"""

import json
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit, QListWidget, QPushButton, QSlider,
                               QSplitter, QVBoxLayout, QWidget)

from fo4_import.app.compare.bench import Bench
from fo4_import.app.compare.library import ORIGINAL, Library
from fo4_import.app.compare.split import SplitView
from fo4_import.app.hold.window import KEY, add, filled, filtered

#: Milliseconds between looks at the work asked for, and the slider's steps.
POLL_MS, STEPS = 100, 1000


# ---------------------------------------------------------------------------
# Picks
# ---------------------------------------------------------------------------

def read_picks(out: Path) -> dict:
    """{model: the picked version's name} kept in `out`."""
    path = Path(out) / 'picks.json'
    return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}


def write_picks(out: Path, picks: dict) -> None:
    """Keep `picks` in `out`."""
    (Path(out) / 'picks.json').write_text(json.dumps(picks, indent=1, sort_keys=True), encoding='utf-8')


# ---------------------------------------------------------------------------
# The window
# ---------------------------------------------------------------------------

class CompareWindow(QWidget):
    """The window over one Library."""

    def __init__(self, library: Library, bench: Bench):
        """List the objects that have a mod's version."""
        super().__init__()
        self.library, self.bench, self.picks = library, bench, read_picks(bench.out)
        self.model, self.versions, self.drawn, self.timer = '', [], None, QTimer(self)
        self._make()
        self._place()
        self._connect()
        for model in library.changed():
            add(self.rows, self.row_text(model), model)
        self.timer.start(POLL_MS)

    def _make(self) -> None:
        """Make every control."""
        self.find, self.rows, self.left, self.right = QLineEdit(), QListWidget(), QComboBox(), QComboBox()
        self.undecided, self.view = QCheckBox('Only undecided'), SplitView()
        self.slider, self.said = QSlider(Qt.Orientation.Horizontal), QLabel('Pick an object.')
        self.find.setPlaceholderText('Filter')
        self.slider.setRange(0, STEPS)
        self.slider.setValue(STEPS // 2)
        self.said.setWordWrap(True)
        self.buttons = [(QPushButton(text), key, act) for text, key, act in (
            ('Keep left (1)', '1', lambda: self.keep(self.left)), ('Flip (Space)', 'Space', self.flip),
            ('Keep right (2)', '2', lambda: self.keep(self.right)), ('Previous', 'PgUp', lambda: self.step(-1)),
            ('Next', 'PgDown', lambda: self.step(1)))]

    def _place(self) -> None:
        """Objects on the left; the versions, the view and its controls on the right."""
        names, row, panes = QHBoxLayout(), QHBoxLayout(), QSplitter()
        names.addWidget(self.left, 1)
        names.addWidget(self.right, 1)
        for button, _, _ in self.buttons:
            row.addWidget(button)
        panes.addWidget(filled((self.find, self.undecided, self.rows)))
        panes.addWidget(filled((names, self.view, self.slider, row, self.said)))
        panes.setStretchFactor(1, 1)
        panes.setSizes([420, 1080])
        QVBoxLayout(self).addWidget(panes)
        self.setWindowTitle('Compare models')
        self.resize(1500, 950)

    def _connect(self) -> None:
        """Connect every control and its key."""
        self.find.textChanged.connect(lambda _: self.sift())
        self.undecided.toggled.connect(lambda _: self.sift())
        self.rows.currentItemChanged.connect(lambda item, _: item and self.pick(item.data(KEY)))
        for box in (self.left, self.right):
            box.activated.connect(lambda _: self.ask())
        self.slider.valueChanged.connect(lambda value: self.view.divide(value / STEPS))
        self.view.moved.connect(self.follow)
        self.timer.timeout.connect(self.look)
        for button, key, act in self.buttons:
            button.clicked.connect(act)
            QShortcut(QKeySequence(key), self, activated=act)

    def row_text(self, model: str) -> str:
        """An object's row: its model, how often it is placed, and what was picked."""
        picked = f'   ✓ {self.picks[model]}' if model in self.picks else ''
        return f'{model}   ({self.library.objects[model]["placed"]} placed){picked}'

    def sift(self) -> None:
        """Hide the rows the filter or the undecided box leaves out."""
        filtered(self.rows, self.find.text())
        if self.undecided.isChecked():
            for i in range(self.rows.count()):
                if self.rows.item(i).data(KEY) in self.picks:
                    self.rows.item(i).setHidden(True)

    def pick(self, model: str) -> None:
        """Show `model`: the game's on the left; on the right the picked version, else the first mod's."""
        self.model, self.versions = model, self.library.versions(model)
        for box, at in ((self.left, 0), (self.right, self.opening(model, self.versions))):
            box.clear()
            box.addItems([v.name for v in self.versions])
            box.setCurrentIndex(at)
        self.ask()

    def opening(self, model: str, versions: list) -> int:
        """Which of `versions` `model` opens with on the right: the picked one, else the first mod's."""
        names = [v.name for v in versions]
        if self.picks.get(model) in names[1:]:
            return names.index(self.picks[model])
        return next((i for i, v in enumerate(versions) if v.folder not in (ORIGINAL, 'Base')), len(names) - 1)

    def prepare(self) -> None:
        """Ask for the next object's pair, ahead of its turn."""
        at = self.following(1)
        if at is not None:
            model = self.rows.item(at).data(KEY)
            versions = self.library.versions(model)
            self.bench.difference(versions[0], versions[self.opening(model, versions)])

    def pair(self) -> tuple:
        """The Versions chosen for the left and the right."""
        return self.versions[self.left.currentIndex()], self.versions[self.right.currentIndex()]

    def ask(self) -> None:
        """Draw the chosen pair as soon as it is ready."""
        self.drawn = None
        self.look()

    def look(self) -> None:
        """Draw and describe what has become ready since the last look."""
        if not self.versions:
            return
        sides = [self.bench.shown(v) for v in self.pair()]
        ready = [f.done() and not f.exception() for f in sides]
        state = (*ready, *(f.done() for f in sides), self.bench.difference(*self.pair()).done())
        if state == self.drawn:
            return
        if self.drawn is None or self.drawn[:2] != state[:2]:
            self.view.show_pair(*(f.result() if ok else None for f, ok in zip(sides, ready)))
        self.drawn = state
        self.said.setText('\n'.join([*(self.describe(*side) for side in zip(('Left', 'Right'), self.pair(), sides)),
                                     self.compared()]))
        if all(state[2:]):
            self.prepare()

    def describe(self, side: str, version, future) -> str:
        """One side's version, its triangles and texture detail, or why there is none."""
        if not future.done():
            return f'{side}: {version.name}: converting...'
        if future.exception():
            return f'{side}: {version.name}: did not convert: {future.exception()}'
        found = future.result()
        return f'{side}: {version.name}: {found.triangles:,} triangles, {found.detail:.0f} texels a unit'

    def compared(self) -> str:
        """How far apart the pair look, and what was picked."""
        future = self.bench.difference(*self.pair())
        picked = f'Picked: {self.picks.get(self.model, "nothing yet")}'
        if not future.done() or future.exception():
            return picked
        found = future.result()
        return (f'{found.words().capitalize()}: outlines {found.outline:.0%} shared, '
                f'colors {found.color:.1f} apart.   {picked}')

    def follow(self, at: float) -> None:
        """Put the slider where the divider was dragged."""
        self.slider.blockSignals(True)
        self.slider.setValue(round(at * STEPS))
        self.slider.blockSignals(False)

    def flip(self) -> None:
        """Show one version whole, then the other."""
        self.view.divide(0.0 if self.view.at >= 0.5 else 1.0)

    def keep(self, box: QComboBox) -> None:
        """Pick the version in `box` and go on to the next object."""
        if not self.model:
            return
        self.picks[self.model] = box.currentText()
        write_picks(self.bench.out, self.picks)
        self.rows.currentItem().setText(self.row_text(self.model))
        self.step(1)

    def step(self, by: int) -> None:
        """Go `by` shown rows on."""
        at = self.following(by)
        if at is not None:
            self.rows.setCurrentRow(at)

    def following(self, by: int) -> 'int | None':
        """The row `by` shown rows on from the current one, None past an end."""
        at = self.rows.currentRow() + by
        while 0 <= at < self.rows.count() and self.rows.item(at).isHidden():
            at += by
        return at if 0 <= at < self.rows.count() else None

    def closeEvent(self, event) -> None:
        """End the work with the window."""
        self.timer.stop()
        self.bench.close()
        super().closeEvent(event)
