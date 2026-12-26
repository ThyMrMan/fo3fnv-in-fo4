"""The face window: pick a person; see FNV's head and ours in each look side by side, turned and lit together.

A person with no trial yet, or Reconvert, is converted by a second process (`--convert`), which runs the code on disk.

See: docs/fork/fo4_face_viewer.md#run
"""

import sys
from pathlib import Path

from PySide6.QtCore import QProcess, Qt
from PySide6.QtWidgets import (QCheckBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QPushButton, QSlider,
                               QSplitter, QVBoxLayout, QWidget)

from fo4_import.app.face.measure import words
from fo4_import.app.face.report import camera
from fo4_import.app.face.session import FNV, HEADS, Session
from fo4_import.app.face.trial import Trial
from fo4_import.app.hold.window import KEY, add, filled, filtered, labeled
from fo4_import.app.preview.viewer import PreviewWidget
from fo4_import.app.stages import REPO

#: The yaw the heads start at (from the front), and how far the light swings to either side, in degrees.
FRONT, SWING = 90, 85
#: The heads shown at first.
FIRST = (FNV, 'Today', 'Reshaped, relit')


class HeadView(PreviewWidget):
    """One head's view, sharing its camera with `views`: turning or zooming one does them all."""

    def __init__(self, views: list):
        """One more of `views`."""
        super().__init__()
        self.setMinimumSize(220, 220)
        self.views = views
        views.append(self)

    def _all(self) -> None:
        """Redraw every view."""
        for view in self.views:
            view.update()

    def mouseMoveEvent(self, event) -> None:
        """Turn every view by the drag."""
        super().mouseMoveEvent(event)
        self._all()

    def wheelEvent(self, event) -> None:
        """Zoom every view by the wheel."""
        super().wheelEvent(event)
        self._all()


class FaceWindow(QWidget):
    """The window over one export's people and one trial folder."""

    def __init__(self, export: Path, out: Path, dirs: tuple, people: dict):
        """`people`: {EditorID: what to call them}; `dirs`: built mods to read other files from."""
        super().__init__()
        self.export, self.out, self.dirs = export, out, dirs
        self.session, self.process, self.edid, self.views = None, None, '', []
        self._make()
        self._connect()
        self._place()
        for edid, name in sorted(people.items(), key=lambda p: p[1].lower()):
            add(self.people, name, edid)

    def _make(self) -> None:
        """Make every control."""
        self.people, self.find, self.said = QListWidget(), QLineEdit(), QLabel('Pick a person.')
        self.heads = {name: HeadView(self.views) for name in HEADS}
        self.picks = {name: QCheckBox(name) for name in HEADS}
        self.hair, self.colors, self.light = QCheckBox('Hair'), QCheckBox('Colors'), QSlider(Qt.Orientation.Horizontal)
        self.front, self.reconvert = QPushButton('Front'), QPushButton('Reconvert')
        self.light.setRange(-SWING, SWING)
        self.said.setWordWrap(True)
        self.find.setPlaceholderText('Filter')
        for box in (self.hair, self.colors, *(self.picks[name] for name in FIRST)):
            box.setChecked(True)

    def _connect(self) -> None:
        """Connect every control."""
        self.find.textChanged.connect(lambda text: filtered(self.people, text))
        self.people.currentItemChanged.connect(lambda item, _: item and self.pick(item.data(KEY)))
        self.light.valueChanged.connect(lambda _: self.look())
        self.front.clicked.connect(self.ahead)
        self.reconvert.clicked.connect(self.convert)
        for box in (self.hair, self.colors, *self.picks.values()):
            box.toggled.connect(lambda _: self.draw())

    def _place(self) -> None:
        """People on the left; on the right the heads, each under its box, and the controls."""
        grid, row, panes, shown = QGridLayout(), QHBoxLayout(), QSplitter(), QWidget()
        for column, name in enumerate(HEADS):
            grid.addWidget(self.picks[name], 0, column)
            grid.addWidget(self.heads[name], 1, column)
        for item in (self.front, self.hair, self.colors):
            row.addWidget(item)
        row.addLayout(labeled('Light from the side', self.light), 1)
        right = QVBoxLayout(shown)
        right.addLayout(grid, 1)
        right.addLayout(row)
        right.addWidget(self.said)
        panes.addWidget(filled((self.find, self.people, self.reconvert)))
        panes.addWidget(shown)
        panes.setStretchFactor(1, 1)
        QVBoxLayout(self).addWidget(panes)
        self.setWindowTitle('Faces')
        self.resize(1600, 850)

    def pick(self, edid: str) -> None:
        """Show person `edid`, converting them when they have no trial."""
        self.edid = edid
        if Trial.load(self.out, edid) is None:
            self.convert()
        else:
            self.load()

    def convert(self) -> None:
        """Convert the picked person in a second process, then load them."""
        if not self.edid or self.process is not None:
            return
        self.said.setText(f'Converting {self.edid} (about ten seconds)...')
        self.reconvert.setEnabled(False)
        self.process, edid = QProcess(self), self.edid
        self.process.setWorkingDirectory(str(REPO))
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.finished.connect(lambda code, _: self.converted(edid, code))
        self.process.start(sys.executable, ['-m', 'fo4_import.app.face', edid, '--convert', '--export',
                                            str(self.export.resolve()), '--out', str(self.out.resolve())])

    def converted(self, edid: str, code: int) -> None:
        """Load `edid` after the conversion ended with `code`, or say why not."""
        said = bytes(self.process.readAll()).decode('utf-8', 'replace').strip()
        self.process = None
        self.reconvert.setEnabled(True)
        if edid != self.edid:
            self.pick(self.edid)
        elif code:
            self.said.setText(f'{edid} did not convert:\n{said[-600:]}')
        else:
            self.load()

    def load(self) -> None:
        """Read the picked person's trial and show it."""
        self.session = Session(self.export, self.out, Trial.load(self.out, self.edid), self.dirs)
        kept = self.views[0].camera
        shared = camera(self.session, kept.yaw if kept.about else FRONT, self.light.value())
        shared.pitch, shared.zoom = (kept.pitch, kept.zoom) if kept.about else (shared.pitch, shared.zoom)
        for view in self.views:
            view.camera = shared
        self.said.setText('\n'.join(words(self.session, name) for name in HEADS if name != FNV))
        self.draw()

    def draw(self) -> None:
        """Show the ticked heads, with hair and colors as ticked."""
        for name, view in self.heads.items():
            view.setVisible(self.picks[name].isChecked())
            if self.session and self.picks[name].isChecked():
                view.show_model(*self.session.show(name, self.hair.isChecked(), self.colors.isChecked()))

    def look(self) -> None:
        """Light every head from where the slider says."""
        for view in self.views:
            view.camera.light = self.light.value()
            view.update()

    def ahead(self) -> None:
        """Turn every head to face the front."""
        for view in self.views:
            view.camera.yaw, view.camera.pitch = FRONT, 0.0
            view.update()
