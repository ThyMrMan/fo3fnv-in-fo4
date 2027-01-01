"""The `shot` step and the evidence picture it saves, without a game."""
import subprocess
import sys
from types import SimpleNamespace

import pytest

from tools.live import fo4_evidence as E
from tools.live import fo4_story_cases as C


class Image:
    """A captured window that records where it was saved."""

    def __init__(self):
        """No save yet."""
        self.saved = []

    def save(self, path):
        """Records `path`."""
        self.saved.append(path)


def test_shot_saves_the_window_under_its_name():
    """`shot night_sky` hands the name to the run's picture keeper."""
    taken = []
    game = C.Game(None, None, None, SimpleNamespace(fill=lambda text: text), picture=taken.append)
    C.run_step(game, 'shot', 'night_sky')
    assert taken == ['night_sky']


def test_shot_loading_waits_for_the_loading_screen(monkeypatch):
    """`shot door loading` takes its picture once the LoadingMenu is open."""
    menus, taken = iter([[], ['LoadingMenu']]), []
    monkeypatch.setattr(C.time, 'sleep', lambda seconds: None)
    bridge = SimpleNamespace(status=lambda: {'menus': next(menus), 'cell': 'x'})
    C.shot(C.Game(bridge, None, None, None, picture=taken.append), 'door loading')
    assert taken == ['door'] and next(menus, None) is None


def test_shot_needs_a_plain_name():
    """A name that is no plain file stem fails the step."""
    game = C.Game(None, None, None, SimpleNamespace(fill=lambda text: text), picture=print)
    with pytest.raises(C.CaseFailed):
        C.shot(game, '../night sky')


def test_a_picture_lands_in_the_games_folder(monkeypatch, tmp_path):
    """Evidence.picture saves `<name>.png` beside the game's logs; a failure keeps its `shot.png` the same way."""
    image = Image()
    monkeypatch.setattr(E.hidden_launch, 'capture', lambda desktop, cls: image)
    evidence = SimpleNamespace(inst=SimpleNamespace(desktop='d'), game=tmp_path)
    E.Evidence.picture(evidence, 'moon_north')
    assert image.saved == [tmp_path / 'moon_north.png']


#: A process with a hidden window that never handles a message, like a frozen game.
FROZEN_WINDOW = ('import ctypes, time; u = ctypes.windll.user32; u.CreateWindowExW.restype = ctypes.c_ssize_t; '
                 'print(u.CreateWindowExW(0, "Static", "frozen", 0, 0, 0, 9, 9, None, None, None, None), flush=True); '
                 'time.sleep(60)')


def test_a_frozen_window_gives_up_instead_of_waiting(monkeypatch):
    """PrintWindow would wait for ever on such a window; the picture is given up with an error the caller reports."""
    monkeypatch.setattr(E.hidden_launch, 'ANSWER_MS', 300)
    child = subprocess.Popen([sys.executable, '-c', FROZEN_WINDOW], stdout=subprocess.PIPE, text=True)
    try:
        with pytest.raises(TimeoutError):
            E.hidden_launch._capture_window(int(child.stdout.readline()))
    finally:
        child.kill()
