"""The creature window: pick a creature, a body and a clip; see ours beside FNV's, frame by frame, with the clip's keys
and warnings.

A creature with no trial yet, or Reconvert, is converted by a second process (`--convert`), which runs the code on
disk.

See: docs/fork/fo4_creature_viewer.md#run
"""

import sys
from pathlib import Path

from PySide6.QtCore import QProcess, Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit, QListWidget, QPushButton, QSlider,
                               QSplitter, QVBoxLayout, QWidget)

from fo4_import.app.creature import measure
from fo4_import.app.creature.session import SIDES, Session
from fo4_import.app.creature.trial import Trial
from fo4_import.app.hold.window import FRAME_MS, KEY, add, filled, filtered, labeled
from fo4_import.app.preview.materials import Materials
from fo4_import.app.preview.render import Camera
from fo4_import.app.preview.viewer import PreviewWidget
from fo4_import.app.stages import REPO


class CreatureWindow(QWidget):
    """The window over one export's own-rig creatures and one trial folder."""

    def __init__(self, export: Path, out: Path, projects: dict, make_files):
        """`projects`: {project: its rig}; `make_files()` opens the trial folder and the game's files, again after
        each conversion."""
        super().__init__()
        self.export, self.out, self.make_files = export, out, make_files
        self.files, self.session, self.process, self.project = make_files(), None, None, ''
        self.materials, self.found, self.timer = Materials(self.files), {}, QTimer(self)
        self._make()
        self._connect()
        self._place()
        for project, rig in sorted(projects.items()):
            add(self.creatures, f'{project}  ({rig.folder})', project)

    def _make(self) -> None:
        """Make every control."""
        self.creatures, self.clips, self.find, self.body = QListWidget(), QListWidget(), QLineEdit(), QComboBox()
        self.sides, self.view, self.said = QComboBox(), PreviewWidget(), QLabel('Pick a creature.')
        self.sides.addItems(SIDES)
        self.moving, self.flagged = QCheckBox('Move as it walks'), QCheckBox('Check every clip')
        self.slider, self.play = QSlider(Qt.Orientation.Horizontal), QPushButton('Play')
        self.reconvert = QPushButton('Reconvert')
        self.said.setWordWrap(True)
        self.view.camera = Camera(yaw=60.0, pitch=8.0, zoom=1.9)
        self.find.setPlaceholderText('Filter')

    def _connect(self) -> None:
        """Connect every control."""
        self.timer.timeout.connect(self.step)
        self.find.textChanged.connect(lambda text: filtered(self.creatures, text))
        self.creatures.currentItemChanged.connect(lambda item, _: item and self.pick(item.data(KEY)))
        self.clips.currentItemChanged.connect(lambda item, _: item and self.pick_clip())
        self.body.currentIndexChanged.connect(lambda _: self.load_body())
        self.sides.currentIndexChanged.connect(lambda _: self.pick_clip())
        self.moving.toggled.connect(lambda _: self.draw())
        self.flagged.toggled.connect(lambda _: self.list_clips())
        self.slider.valueChanged.connect(lambda _: self.draw())
        self.play.clicked.connect(self.toggle)
        self.reconvert.clicked.connect(self.convert)

    def _place(self) -> None:
        """Creatures on the left, clips beside them, the view and its controls on the right."""
        row, panes = QHBoxLayout(), QSplitter()
        for item in (self.play, self.moving):
            row.addWidget(item)
        panes.addWidget(filled((self.find, self.creatures, self.reconvert)))
        panes.addWidget(filled((labeled('Body', self.body), self.flagged, self.clips)))
        panes.addWidget(filled((self.view, labeled('Show', self.sides), labeled('Frame', self.slider), row, self.said)))
        panes.setStretchFactor(2, 1)
        QVBoxLayout(self).addWidget(panes)
        self.body.setMinimumContentsLength(24)
        self.body.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.setWindowTitle('Creatures')
        self.resize(1500, 900)

    def pick(self, project: str) -> None:
        """Show creature `project`, converting it when it has no trial."""
        self.project = project
        if Trial.load(self.out, project) is None:
            self.convert()
        else:
            self.load()

    def convert(self) -> None:
        """Convert the picked creature in a second process, then load it."""
        if not self.project or self.process is not None:
            return
        self.said.setText(f'Converting {self.project} (up to half a minute)...')
        self.reconvert.setEnabled(False)
        self.process, project = QProcess(self), self.project
        self.process.setWorkingDirectory(str(REPO))
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.finished.connect(lambda code, _: self.converted(project, code))
        self.process.start(sys.executable, ['-m', 'fo4_import.app.creature', project, '--convert', '--export',
                                            str(self.export.resolve()), '--out', str(self.out.resolve())])

    def converted(self, project: str, code: int) -> None:
        """Load `project` after its conversion ended with `code`, or say why not."""
        said = bytes(self.process.readAll()).decode('utf-8', 'replace').strip()
        self.process, self.files = None, self.make_files()
        self.materials = Materials(self.files)
        self.reconvert.setEnabled(True)
        if project != self.project:
            self.pick(self.project)
        elif code:
            self.said.setText(f'{project} did not convert:\n{said[-600:]}')
        else:
            self.load()

    def load(self) -> None:
        """List the picked creature's bodies and show its first."""
        trial = Trial.load(self.out, self.project)
        self.body.blockSignals(True)
        self.body.clear()
        for body, creatures in trial.bodies.items():
            self.body.addItem(f'{", ".join(creatures)}: {body}', body)
        self.body.blockSignals(False)
        self.load_body()

    def load_body(self) -> None:
        """Show the chosen body."""
        body, trial = self.body.currentData(), Trial.load(self.out, self.project)
        self.session = Session(self.files, self.export, trial, body) if body else None
        self.found = {'': measure.rig_warnings(self.session, self.materials)} if body else {}
        self.list_clips()

    def warned(self, role: str) -> list:
        """Clip `role`'s warnings ('' the rig's), worked out once."""
        if role not in self.found:
            self.found[role] = measure.warnings(self.session, role)
        return self.found[role]

    def list_clips(self) -> None:
        """List the session's clips, marking the flagged when asked, keeping the picked one."""
        kept, roles = self.clip(), list(self.session.trial.clips) if self.session else []
        self.clips.blockSignals(True)
        self.clips.clear()
        for role in roles:
            mark = '! ' if self.flagged.isChecked() and self.warned(role) else ''
            add(self.clips, f'{mark}{role}  ({self.session.trial.clips[role]})', role)
        self.clips.setCurrentRow(roles.index(kept) if kept in roles else 0)
        self.clips.blockSignals(False)
        self.pick_clip()

    def clip(self) -> str:
        """The picked clip's role, '' for none."""
        item = self.clips.currentItem()
        return item.data(KEY) if item else ''

    def pick_clip(self) -> None:
        """Show the picked clip."""
        if self.session is None or not self.clip():
            return
        read = self.session.clip(self.clip())
        self.slider.blockSignals(True)
        self.slider.setRange(0, read[0].count - 1 if read else 0)
        self.slider.blockSignals(False)
        parts = self.session.show(self.clip(), self.slider.value(), self.sides.currentText())
        self.view.show_model(parts, self.session.surfaces(parts, self.materials))
        self.draw()

    def describe(self) -> str:
        """The picked clip's time, speed and text keys, and its and the rig's warnings."""
        read = self.session.clip(self.clip())
        if read is None:
            return 'This clip was not written.'
        mine, own = read
        at = self.slider.value() * mine.duration / max(mine.count - 1, 1)
        lines = [f'Ours left, FNV\'s right. {at:.2f} of {mine.duration:.2f} s; root {measure.speed(mine):.0f} units a '
                 f'second, FNV {measure.speed(own):.0f}',
                 'Keys: ' + ', '.join(f'{t:.2f} {" ".join(key.split())}' for t, key in own.keys)]
        return '\n'.join(lines + [f'WARNING: {text}' for _, _, text in [*self.warned(self.clip()), *self.warned('')]])

    def draw(self) -> None:
        """Pose the shown frame and redraw; the words wait while playing."""
        if self.session is None or not self.clip():
            return
        if not self.timer.isActive():
            self.said.setText(self.describe())
        self.session.show(self.clip(), self.slider.value(), self.sides.currentText(), self.moving.isChecked())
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
