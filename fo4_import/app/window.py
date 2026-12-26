"""The app's main window (Setup, Convert, Texture packs, Replacements, Finished) and its start: the first-run wizard when no
settings are saved yet.

Settings are saved beside the app (portable) or in the OS's config folder, as the user picks; saving to one
place removes the copy in the other, so the app never reads a stale one.

See: docs/fork/fo4_gui.md#app-shape
"""

from pathlib import Path

from PySide6.QtWidgets import (QApplication, QDialog, QHBoxLayout, QMainWindow, QMessageBox, QPushButton,
                               QTabWidget, QVBoxLayout, QWidget)

from fo4_import.app import settings as S
from fo4_import.app import workspace
from fo4_import.app.convert_view import ConvertView
from fo4_import.app.finished_view import FinishedView
from fo4_import.app.preview.viewer import surface_format
from fo4_import.app.replacements_view import ReplacementsView
from fo4_import.app.setup_view import SetupView
from fo4_import.app.texture_packs_view import TexturePacksView
from fo4_import.app.wizard import FirstRunWizard
from fo4_import.base.release import current as current_release

TITLE = 'FO3/FNV to Fallout 4'


def save_settings(settings: dict, portable: bool) -> Path:
    """Save `settings` beside the app or in the config folder; the file written (the other copy removed)."""
    here, there = (S.APP_DIR, S.config_dir()) if portable else (S.config_dir(), S.APP_DIR)
    written = S.save(settings, here / S.FILE_NAME)
    if (there / S.FILE_NAME).is_file():
        (there / S.FILE_NAME).unlink()
    return written


class MainWindow(QMainWindow):
    """The app's screens, over one settings dict."""

    def __init__(self, settings: dict, settings_file: Path):
        """The window over `settings`, saved at `settings_file`."""
        super().__init__()
        self.setWindowTitle(f'{TITLE} {current_release()}')
        self.settings_file = settings_file
        self.setup = SetupView()
        self.finished = FinishedView(self.setup.collect)
        self.setup.load(settings, str(settings_file), settings_file.parent == S.APP_DIR)
        self.convert = ConvertView(self.save)
        self.convert.finished.connect(self._finished)
        self.convert.game_changed.connect(self._game_changed)
        self.convert.lod_changed.connect(self._lod_changed)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._with_save(self.setup), 'Setup')
        self.tabs.addTab(self.convert, 'Convert')
        self.packs = TexturePacksView()
        self.packs.convert.connect(self._convert_packs)
        self.tabs.addTab(self.packs, 'Texture packs')
        self.replacements = ReplacementsView()
        self.tabs.addTab(self.replacements, 'Replacements')
        self.tabs.addTab(self.finished, 'Finished')
        self.tabs.currentChanged.connect(self._tab_changed)
        self.setCentralWidget(self.tabs)
        self.resize(1000, 760)

    def _with_save(self, view: QWidget) -> QWidget:
        """`view` with a Save button under it."""
        holder, buttons, box = QWidget(), QHBoxLayout(), QVBoxLayout()
        save = QPushButton('Save settings')
        save.clicked.connect(self.save)
        buttons.addStretch(1)
        buttons.addWidget(save)
        box.addWidget(view, 1)
        box.addLayout(buttons)
        holder.setLayout(box)
        return holder

    def save(self) -> tuple:
        """Save the Setup screen's settings; (settings, the file written)."""
        settings = self.setup.collect()
        self.settings_file = save_settings(settings, self.setup.portable.isChecked())
        workspace.use(settings)
        self.setup.saved_at.setText(f'Settings file: {self.settings_file}')
        self.setup.show_body()
        return settings, self.settings_file

    def _tab_changed(self, index: int) -> None:
        """Refresh the Convert, Texture packs or Replacements screen when it is shown."""
        if self.tabs.widget(index) is self.convert:
            self.convert.refresh(self.setup.collect())
        elif self.tabs.widget(index) is self.packs:
            self.packs.show_settings(self.setup.collect())
        elif self.tabs.widget(index) is self.replacements:
            self.replacements.activate(self.setup.collect())

    def _game_changed(self, source: str) -> None:
        """The Convert screen's game pick: Setup shows it, Convert relists."""
        self.setup.choose_source(source)
        self.convert.refresh(self.setup.collect())

    def _lod_changed(self, quality: str, objects: bool, shadows: bool) -> None:
        """Sync the Convert screen's LOD choices into Setup."""
        self.setup.set_lod(quality, objects, shadows)

    def _convert_packs(self, source: str) -> None:
        """Convert game `source`'s texture packs alone, shown on the Convert screen."""
        self._game_changed(source)
        self.tabs.setCurrentWidget(self.convert)
        self.convert.run_stage('packs')

    def _finished(self, results: list, warnings: list, made_zip: str, folder: str) -> None:
        """Show the run's outcome, and output `folder`, on the Finished screen."""
        self.finished.show_outcome(results, warnings, Path(folder), made_zip)
        self.tabs.setCurrentWidget(self.finished)


def first_settings() -> 'tuple | None':
    """(settings, file) saved; the first-run wizard's when none are saved yet, None if it is cancelled."""
    path = S.settings_path()
    if path.is_file():
        return S.load(path), path
    wizard = FirstRunWizard()
    if wizard.exec() != QDialog.DialogCode.Accepted:
        return None
    settings, portable = wizard.result_settings()
    return settings, save_settings(settings, portable)


def main() -> int:
    """Start the app; its exit code."""
    surface_format()
    app = QApplication.instance() or QApplication([])
    app.setApplicationName(TITLE)
    started = first_settings()
    if started is None:
        return 0
    workspace.use(started[0])
    moved = workspace.adopt(started[0])
    window = MainWindow(*started)
    window.show()
    if moved:
        QMessageBox.information(window, TITLE, 'The work folder now holds what the last release kept in its app '
                                'folder:\n\n' + '\n'.join(moved))
    return app.exec()
