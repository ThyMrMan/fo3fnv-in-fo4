"""The gun hold window: pick a gun, an actor and a clip; see the body hold it, ours or FO4's own, frame by frame, with
the hold's measurements and warnings.

A gun with no trial yet, or Reconvert, is converted by a second process (`--convert`), which runs the code on disk.

See: docs/fork/fo4_gun_hold_viewer.md#run
"""

import sys
from pathlib import Path

from PySide6.QtCore import QProcess, Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QPushButton, QSlider, QSplitter, QVBoxLayout, QWidget)

from fo4_import.app.hold.figure import BODIES, Rig
from fo4_import.app.hold.session import Session, frame_count
from fo4_import.app.hold.trial import ACTORS, Trial, converted
from fo4_import.app.preview.materials import Materials
from fo4_import.app.preview.render import Camera
from fo4_import.app.preview.viewer import PreviewWidget
from fo4_import.app.stages import REPO

#: Milliseconds per frame while playing (30 a second, the clips' rate).
FRAME_MS = 33
#: How far the view stands from the gun and from the whole figure (Camera.zoom).
NEAR, FAR = 1.1, 2.8
#: Where a list row keeps its gun or clip.
KEY = Qt.ItemDataRole.UserRole


# ---------------------------------------------------------------------------
# Widgets
# ---------------------------------------------------------------------------

def labeled(text: str, widget: QWidget) -> QHBoxLayout:
    """`widget` with `text` before it."""
    row = QHBoxLayout()
    row.addWidget(QLabel(text))
    row.addWidget(widget, 1)
    return row


def filled(items: tuple) -> QWidget:
    """A column of widgets and layouts."""
    pane, column = QWidget(), QVBoxLayout()
    for item in items:
        if isinstance(item, QHBoxLayout):
            column.addLayout(item)
        else:
            column.addWidget(item, int(isinstance(item, (PreviewWidget, QListWidget))))
    pane.setLayout(column)
    return pane


def add(rows: QListWidget, text: str, kept: str) -> None:
    """Add a row saying `text` that keeps `kept`."""
    item = QListWidgetItem(text)
    item.setData(KEY, kept)
    rows.addItem(item)


def filtered(rows: QListWidget, text: str) -> None:
    """Hide the rows of a list that lack a word of `text`."""
    for i in range(rows.count()):
        shown = rows.item(i).text().lower()
        rows.item(i).setHidden(not all(word in shown for word in text.lower().split()))


# ---------------------------------------------------------------------------
# The window
# ---------------------------------------------------------------------------

class HoldWindow(QWidget):
    """The window over one export's guns and one trial folder."""

    def __init__(self, export: Path, out: Path, make_files):
        """`make_files()` opens the trial folder and the game's files, again after each conversion."""
        super().__init__()
        self.export, self.out, self.make_files = export, out, make_files
        self.files, self.session, self.idles, self.process = make_files(), None, (None, None), None
        self.rig, self.materials, self.gun = Rig(self.files), Materials(self.files), ''
        self.timer = QTimer(self)
        self._make()
        self._connect()
        self._place()
        for rec, _ in converted(export, []):
            add(self.guns, f'{rec.get("FULL") or rec["EditorID"]}  ({rec["EditorID"]})', rec['EditorID'])
        self.guns.sortItems()

    def _make(self) -> None:
        """Make every control."""
        self.guns, self.clips, self.find_gun, self.find_clip = QListWidget(), QListWidget(), QLineEdit(), QLineEdit()
        self.actor, self.sex, self.view = QComboBox(), QComboBox(), PreviewWidget()
        self.actor.addItems(list(ACTORS))
        self.sex.addItems(list(BODIES))
        self.vanilla = QCheckBox("FO4's own weapon and clip")
        self.ik = QCheckBox('Left-hand IK')
        self.ik.setChecked(True)
        self.close_up = QCheckBox('Center on the weapon')
        self.eyes = QCheckBox("From the player's eyes")
        self.eyes.setChecked(True)
        self.flagged = QCheckBox('Only flagged clips (checks them all)')
        self.slider, self.play, self.reconvert = QSlider(Qt.Orientation.Horizontal), QPushButton('Play'), QPushButton('Reconvert')
        self.said = QLabel('Pick a weapon.')
        self.said.setWordWrap(True)
        self.view.camera = Camera(yaw=70.0, pitch=5.0, zoom=FAR)
        for box in (self.find_gun, self.find_clip):
            box.setPlaceholderText('Filter')

    def _connect(self) -> None:
        """Connect every control."""
        self.timer.timeout.connect(self.step)
        self.find_gun.textChanged.connect(lambda text: filtered(self.guns, text))
        self.find_clip.textChanged.connect(lambda text: filtered(self.clips, text))
        self.guns.currentItemChanged.connect(lambda item, _: item and self.pick(item.data(KEY)))
        self.clips.currentItemChanged.connect(lambda item, _: item and self.pick_clip())
        for box in (self.actor, self.sex):
            box.currentIndexChanged.connect(lambda _: self.load())
        self.vanilla.toggled.connect(lambda _: self.pick_clip())
        self.ik.toggled.connect(lambda _: self.draw())
        self.close_up.toggled.connect(self.zoom)
        self.eyes.toggled.connect(lambda _: self.draw())
        self.flagged.toggled.connect(lambda _: self.list_clips())
        self.slider.valueChanged.connect(lambda _: self.draw())
        self.play.clicked.connect(self.toggle)
        self.reconvert.clicked.connect(self.convert)

    def _place(self) -> None:
        """Guns on the left, clips beside them, the view and its controls on the right."""
        row, panes = QHBoxLayout(), QSplitter()
        for item in (self.play, self.vanilla, self.ik, self.close_up, self.eyes):
            row.addWidget(item)
        panes.addWidget(filled((self.find_gun, self.guns, self.reconvert)))
        panes.addWidget(filled((labeled('Actor', self.actor), labeled('Body', self.sex), self.flagged, self.find_clip,
                                self.clips)))
        panes.addWidget(filled((self.view, labeled('Frame', self.slider), row, self.said)))
        panes.setStretchFactor(2, 1)
        QVBoxLayout(self).addWidget(panes)
        self.setWindowTitle('Weapon holds')
        self.resize(1500, 900)

    def pick(self, edid: str) -> None:
        """Show gun `edid`, converting it when it has no trial."""
        self.gun = edid
        if Trial.load(self.out, edid) is None:
            self.convert()
        else:
            self.load()

    def convert(self) -> None:
        """Convert the picked gun in a second process, then load it."""
        if not self.gun or self.process is not None:
            return
        self.said.setText(f'Converting {self.gun} (about 20 seconds)...')
        self.reconvert.setEnabled(False)
        self.process, edid = QProcess(self), self.gun
        self.process.setWorkingDirectory(str(REPO))
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.finished.connect(lambda code, _: self.converted(edid, code))
        self.process.start(sys.executable, ['-m', 'fo4_import.app.hold', edid, '--convert', '--export',
                                            str(self.export.resolve()), '--out', str(self.out.resolve())])

    def converted(self, edid: str, code: int) -> None:
        """Load gun `edid` after its conversion ended with `code`, or say why not."""
        said = bytes(self.process.readAll()).decode('utf-8', 'replace').strip()
        self.process, self.files = None, self.make_files()
        self.reconvert.setEnabled(True)
        if edid != self.gun:
            self.pick(self.gun)
        elif code:
            self.said.setText(f'{edid} did not convert:\n{said[-600:]}')
        else:
            self.load()

    def load(self) -> None:
        """Load the picked gun's trial for the chosen actor and body."""
        trial = Trial.load(self.out, self.gun) if self.gun else None
        if trial is None:
            return
        self.session = Session(self.files, self.rig, trial, self.actor.currentText(), self.sex.currentText())
        self.idles = self.session.idles()
        self.list_clips()

    def list_clips(self) -> None:
        """List the session's clips (only the flagged ones when asked), keeping the picked one."""
        if self.session is None:
            return
        kept, ready = self.clip() or self.session.ready, self.session.ready
        names = [c for c, _ in self.session.worst_first()] if self.flagged.isChecked() else sorted(self.session.clips)
        self.clips.blockSignals(True)
        self.clips.clear()
        for name in names:
            add(self.clips, f'{name}  [{self.session.clips[name][1]}]', name)
        self.clips.setCurrentRow(next((names.index(n) for n in (kept, ready) if n in names), 0))
        self.clips.blockSignals(False)
        filtered(self.clips, self.find_clip.text())
        self.pick_clip()

    def clip(self) -> str:
        """The picked clip's name, '' for none."""
        item = self.clips.currentItem()
        return item.data(KEY) if item else ''

    def pick_clip(self) -> None:
        """Show the picked clip, ours or FO4's, the view about the whole figure."""
        if self.session is None or not self.clip():
            return
        anim = self.session.anim(self.clip(), self.vanilla.isChecked())
        self.slider.blockSignals(True)
        self.slider.setRange(0, frame_count(anim) - 1 if anim else 0)
        self.slider.blockSignals(False)
        self.session.show(self.clip(), self.slider.value(), self.ik.isChecked(), self.vanilla.isChecked())
        parts = self.session.figure.parts()
        self.view.show_model(parts, [self.materials.surface(p) for p in parts])
        self.draw()

    def describe(self) -> str:
        """The picked clip's file, hold (ours, FO4's) and warnings, at the shown frame."""
        at, source, own = self.session.clips[self.clip()]
        path = own if self.vanilla.isChecked() else at
        ours, theirs = self.session.both(self.clip(), self.slider.value())
        if ours is None or theirs is None:
            return f'{path}\nThis clip cannot be read.'
        found = self.session.warned(self.clip(), ours, theirs, self.idles)
        lines = [f'{self.session.trial.gun} on {self.session.trial.template}; {source}: {path}']
        lines += [f'{a}   |   FO4: {b}' for a, b in zip(ours.lines(), theirs.lines())]
        return '\n'.join(lines + [f'WARNING: {text}' for _, _, text in found])

    def draw(self) -> None:
        """Pose the shown frame and redraw; the words wait while playing."""
        if self.session is None or not self.clip():
            return
        if not self.timer.isActive():
            self.said.setText(self.describe())
        if self.session.show(self.clip(), self.slider.value(), self.ik.isChecked(), self.vanilla.isChecked()):
            eye = self.session.eye(self.clip(), self.vanilla.isChecked()) if self.eyes.isChecked() else None
            self.view.camera.eye, self.view.camera.upward = (eye.eye, eye.upward) if eye else (None, 1.0)
            self.view.move_model(self.session.gun_at() if self.close_up.isChecked() else None)

    def zoom(self, near: bool) -> None:
        """Look at the gun (`near`) or the whole figure."""
        self.view.camera.zoom = NEAR if near else FAR
        self.pick_clip()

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
