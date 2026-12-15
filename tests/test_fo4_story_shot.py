"""The `shot` step and the evidence picture it saves, without a game."""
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
