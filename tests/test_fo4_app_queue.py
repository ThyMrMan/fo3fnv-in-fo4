"""The Convert screen's queue off screen: targets convert one after another, a failure stops the queue, and the
Finished screen gets every target's stages.

See: docs/fork/fo4_gui.md#queue
"""

import os
from dataclasses import replace
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QListWidgetItem

from fo4_import.app import convert_view as CV
from fo4_import.app import settings as S
from fo4_import.app import stages as ST
from fo4_import.app.queue_box import Queued, named, settings_for
from fo4_import.app.runner import Result
from fo4_import.app.target_box import TargetBox

GAME, DLC = Queued('fallout3', '', ('build',), ST.Scope('world')), Queued('fallout3', 'Anchorage.esm', ('build',),
                                                                          ST.Scope('world'))


@pytest.fixture(scope='module')
def app():
    """One QApplication for the module, drawing off screen when none exists yet."""
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    return QApplication.instance() or QApplication([])


class Hook:
    """A stand-in Qt signal: connect, then emit calls the slots."""

    def __init__(self):
        """No slots yet."""
        self.slots = []

    def connect(self, slot) -> None:
        """Add `slot`."""
        self.slots.append(slot)

    def emit(self, *args) -> None:
        """Call every slot with `args`."""
        for slot in self.slots:
            slot(*args)


class FakeThread:
    """A StageThread that ends at once with the next queued outcome, noting which target it ran."""
    outcomes, ran = [], []

    def __init__(self, plan: list, settings: dict, source: str):
        """Note the target `settings` converts."""
        self.line, self.done, self.target = Hook(), Hook(), settings['per_source'][source]['target']

    def start(self) -> None:
        """Finish with the next outcome."""
        FakeThread.ran.append(self.target)
        self.done.emit(*FakeThread.outcomes.pop(0))


def _view(monkeypatch, outcomes: list) -> tuple:
    """A ConvertView over default settings whose stages finish with `outcomes`; (view, what it reported)."""
    FakeThread.outcomes, FakeThread.ran = list(outcomes), []
    monkeypatch.setattr(CV, 'StageThread', FakeThread)
    monkeypatch.setattr(ST, 'plan', lambda settings, source, chosen, scope, file: [('build', 'Build', ['x'])])
    monkeypatch.setattr(ST, 'target', lambda settings, source: type('T', (), {'output': Path('out') / source})())
    view, reported = CV.ConvertView(lambda: (S.defaults(), Path('settings.json'))), []
    view.finished.connect(lambda *args: reported.append(args))
    return view, reported


def test_queued_targets_convert_in_order_and_report_together(app, monkeypatch):
    """The game, then its DLC: both run, and Finished gets both builds named by target."""
    view, reported = _view(monkeypatch, [([Result('build', 'Build', 0, 1.0)], ['a'], ''),
                                         ([Result('build', 'Build', 0, 2.0)], ['b'], 'x.zip')])
    view.queue.add(GAME)
    view.queue.add(DLC)
    view._run_queue()
    assert FakeThread.ran == ['', 'Anchorage.esm'] and not view.queue.items
    results, warnings, zips, _folder = reported[0]
    assert [r.label for r in results] == ['Fallout3.esm: Build', 'Anchorage.esm: Build']
    assert warnings == ['a', 'b'] and zips == 'x.zip' and len(reported) == 1
    assert view.start.isEnabled() and not view.stop.isEnabled()


def test_a_failed_target_stops_the_queue_and_keeps_the_rest_waiting(app, monkeypatch):
    """The game fails: its DLC stays queued, and Finished gets the game's build alone, unnamed."""
    view, reported = _view(monkeypatch, [([Result('build', 'Build', 1, 1.0)], [], '')])
    view.queue.add(GAME)
    view.queue.add(DLC)
    view._run_queue()
    assert FakeThread.ran == [''] and view.queue.items == [DLC]
    assert [r.label for r in reported[0][0]] == ['Build'] and view.queue.run.isEnabled()


def test_several_selected_targets_queue_in_list_order_with_their_own_stages(app, monkeypatch):
    """The game (chosen, its ticked stages) and Anchorage selected: both queue; Anchorage gets the stages its
    own earlier runs leave undone, and the whole build in place of the test block."""
    view, _reported = _view(monkeypatch, [])
    exported = lambda settings, source, stage: ST.Found('x', True) if (
        stage == 'export' and settings['per_source'][source]['target'] == 'Anchorage.esm') else None
    monkeypatch.setattr(ST, 'found', exported)
    game = Queued('fallout3', '', ('build',), ST.Scope('test'))
    monkeypatch.setattr(view, '_current', lambda: (game, S.defaults()))
    monkeypatch.setattr(view.target, 'selected', lambda: ['', 'Anchorage.esm'])
    view._add_to_queue()
    first, second = view.queue.items
    assert first == game and second.plugin == 'Anchorage.esm' and second.scope.kind == 'world'
    assert 'export' not in second.chosen and 'build' in second.chosen
    assert not set(second.chosen) & ST.OPTIONAL
    view._enqueue_text()
    assert view.enqueue.text() == 'Add 2 selected to queue'


def test_the_target_list_takes_several_rows_and_gives_them_in_list_order(app):
    """Rows picked last-first come back game first; a relisted box (cleared, one row chosen) has one."""
    box = TargetBox(lambda: None)

    def fill() -> None:
        """The game and two DLC rows, as show_settings lists them."""
        box.choice.clear()
        for plugin in ('', 'Anchorage.esm', 'ThePitt.esm'):
            item = QListWidgetItem(plugin or 'game')
            item.setData(Qt.ItemDataRole.UserRole, plugin)
            box.choice.addItem(item)
    fill()
    box.choice.item(2).setSelected(True)
    box.choice.item(0).setSelected(True)
    assert box.selected() == ['', 'ThePitt.esm']
    fill()
    box.choice.setCurrentRow(1)
    assert box.selected() == ['Anchorage.esm']


def test_a_queued_run_converts_its_own_target_and_labels_name_it():
    """settings_for picks the item's game and target on a copy; named leads each label with the plugin."""
    settings = S.defaults()
    got = settings_for(settings, DLC)
    assert got['source'] == 'fallout3' and got['per_source']['fallout3']['target'] == 'Anchorage.esm'
    assert settings['per_source']['fallout3'].get('target', '') == ''
    assert named([Result('build', 'Build', 0, 1.0)], 'X.esp')[0].label == 'X.esp: Build'


def test_texture_packs_convert_once_with_the_last_queued_target_of_the_game(app, monkeypatch):
    """The game and its DLC both have the stage: only the DLC, last, runs it."""
    view, _reported = _view(monkeypatch, [([Result("build", "Build", 0, 1.0)], [], "")] * 2)
    asked = []
    monkeypatch.setattr(ST, "plan", lambda settings, source, chosen, scope, file: asked.append(chosen) or [("x", "X", [])])
    for item in (GAME, DLC):
        view.queue.add(replace(item, chosen=("build", "packs")))
    view._run_queue()
    assert asked == [["build"], ["build", "packs"]]
