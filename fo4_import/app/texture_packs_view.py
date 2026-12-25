"""The Texture packs screen: the packs the user downloaded, in order, and the games each is for; a button per game
converts its packs alone (the Convert screen's `packs` stage, which a full conversion runs too).

See: docs/fork/fo4_gui.md#texture-packs
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton,
                               QVBoxLayout, QWidget)

from fo4_import.app import settings as S
from fo4_import.app import stages
from fo4_import.app.widgets import FOLDER, OrderedTable
from fo4_import.pipeline import texture_packs

INTRO = ('Texture packs are optional. Download and unpack a pack made for Fallout 3 or New Vegas yourself, add its '
         'folder here (the one with "textures" or a .bsa in it), and tick the games it is for. The app converts the '
         'textures your built games use into a mod of its own, so turning that mod off brings the old ones back.\n'
         'A pack made for one game can be used for the other: a texture that shows a different picture there is left '
         'out. That check needs both games exported.')
NOTE = ('Lower rows win over higher ones. A pack\'s own plugin is not converted: add such a mod on the Convert screen '
        'instead.')


class PacksTable(OrderedTable):
    """The ordered texture packs: folder, and a tick per game; `on_change()` runs after each change by the user."""

    def __init__(self, on_change, parent=None):
        """An empty table."""
        super().__init__(['Folder', *(stages.GAMES[source]['label'] for source in S.SOURCES)],
                         [('Add a texture pack...', self._add)], NOTE, parent)
        self.changed, self.source = on_change, next(iter(S.SOURCES))

    def _add(self) -> None:
        """Pick a pack's folder and add it for the game chosen on the Convert screen; one that is no pack says why."""
        folder = QFileDialog.getExistingDirectory(self, "Choose the texture pack's unpacked folder")
        why = texture_packs.problem(folder) if folder else ''
        if why:
            QMessageBox.information(self, 'Not a texture pack', f'{folder} cannot be used: {why}. Unpack the download '
                                    'first, then pick the folder holding "textures" or the .bsa.')
        elif folder:
            self.add_row({'folder': folder, 'games': [self.source]})
            self.changed()

    def add_row(self, entry: dict) -> None:
        """Append one settings entry ({folder, games})."""
        row = self.table.rowCount()
        self.table.insertRow(row)
        folder = QLineEdit(entry['folder'])
        folder.setReadOnly(True)
        self.table.setCellWidget(row, FOLDER, folder)
        for column, source in enumerate(S.SOURCES, FOLDER + 1):
            use = QCheckBox()
            use.setChecked(source in entry['games'])
            use.toggled.connect(lambda _checked: self.changed())
            self.table.setCellWidget(row, column, use)

    def entries(self) -> list:
        """The rows as settings entries."""
        return [{'folder': self.table.cellWidget(row, FOLDER).text(),
                 'games': [source for column, source in enumerate(S.SOURCES, FOLDER + 1)
                           if self.table.cellWidget(row, column).isChecked()]} for row in range(self.table.rowCount())]


class TexturePacksView(QWidget):
    """The packs table over each game's state and Convert button; `convert` names the game whose packs to convert."""
    convert = Signal(str)

    def __init__(self, parent=None):
        """An empty screen; show_settings() fills it."""
        super().__init__(parent)
        self.settings, self.packs = S.defaults(), PacksTable(self._changed)
        self.states, self.buttons = {}, {}
        intro, box = QLabel(INTRO), QVBoxLayout(self)
        intro.setWordWrap(True)
        box.addWidget(intro)
        box.addWidget(self.packs, 1)
        for source in S.SOURCES:
            state, button, row = QLabel(), QPushButton(f"Convert for {stages.GAMES[source]['label']}"), QHBoxLayout()
            state.setWordWrap(True)
            state.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            button.clicked.connect(lambda _=False, game=source: self.convert.emit(game))
            row.addWidget(state, 1)
            row.addWidget(button)
            box.addLayout(row)
            self.states[source], self.buttons[source] = state, button

    def show_settings(self, settings: dict) -> None:
        """List `settings`' packs and each game's state."""
        self.settings, self.packs.source = settings, settings['source']
        self.packs.set_entries(settings['texture_packs'])
        self._states()

    def _changed(self) -> None:
        """Write the table into the settings and show each game's state again."""
        self.settings['texture_packs'] = self.packs.entries()
        self._states()

    def _states(self) -> None:
        """Say what each game has, and offer Convert where its packs and its built game are there."""
        for source, state in self.states.items():
            built = stages.build_plan.record(stages.game_plugin(self.settings, source)) is not None
            state.setText(stages.packs_status(self.settings, source))
            self.buttons[source].setEnabled(built and not stages.unavailable(self.settings, source, 'packs'))
            self.buttons[source].setToolTip('' if built else f"Convert {stages.GAMES[source]['master']} first.")
