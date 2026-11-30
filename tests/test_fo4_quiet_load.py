"""A load that holds the game's main thread: the wait for a state asks again, up to its own deadline.

See: docs/fork/fo4_story_tests.md#quiet-load
"""
import pytest

from tools.live import fo4_test_instance as T
from tools.live.game_bridge import BridgeError


class FakeBridge:
    """Answers `status` with each of `replies` in turn (an error code is raised), the last one for good."""

    def __init__(self, *replies):
        """`replies`: dicts and BridgeError codes."""
        self.replies = list(replies)

    def status(self) -> dict:
        """The next reply."""
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, str):
            raise BridgeError(reply, reply)
        return reply


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    """Polls at once."""
    monkeypatch.setattr(T.time, 'sleep', lambda s: None)


def test_a_silent_load_is_waited_out():
    """No reply, then a busy pipe, then the cell."""
    there = {'menus': [], 'cell': '1F7A9'}
    assert T.wait_status(FakeBridge('E_TIMEOUT', 'E_NO_PIPE', 'E_LOADING', there), lambda s: s['cell'], 5) is there


@pytest.mark.parametrize('replies, seconds, code', [(('E_TIMEOUT',), 0.05, 'E_TIMEOUT'), (('E_NO_PIPE',), 60, 'E_NO_PIPE')])
def test_a_dead_game_still_fails(replies, seconds, code):
    """Silent to the deadline, or a game gone with no silence before."""
    with pytest.raises(BridgeError) as err:
        T.wait_status(FakeBridge(*replies), lambda s: s['cell'], seconds)
    assert err.value.code == code
