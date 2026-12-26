"""What a story run leaves behind: a folder per run holding each game's logs, and for a failure the screen, the open
message box and the bridge's state, kept before a relaunch rotates the logs away.

See: docs/fork/fo4_story_tests.md#evidence
"""
import json
import shutil
import time
from pathlib import Path

from tools.live import fo4_test_instance as T
from tools.live import hidden_launch, thread_sample
from tools.live.game_bridge import BridgeError

#: The runs' folders, inside the instance's profile, and how many are kept.
FOLDER, KEEP_RUNS = 'evidence', 8
#: Bytes of a log kept (its end).
LOG_BYTES = 32 << 20
#: The logs of the game that just ran, under My Games.
LOGS = ('Logs/Script/Papyrus.0.log', 'F4SE/F3NV.log', 'F4SE/F3NVTest.log', 'F4SE/F3NVTest_telemetry.json',
        'F4SE/f4se.log', 'F4SE/CleanroomUI.log', 'F4SE/CleanroomDialogue.log')
CRASH_LOGS = 'F4SE/crash-*.log'
#: The bridge's codes for a game that may run and not answer: a timeout closes the pipe, which may not open again.
FROZEN = ('E_LOADING', 'E_TIMEOUT', 'E_NO_PIPE', 'E_TRANSPORT')
RESULTS = 'results.json'


def message_box(bridge) -> 'dict | None':
    """The open message box's `body` and `buttons`, None when there is none. Reads the labels from the refusal of an
    empty one, then selects the first (nothing is pressed), which answers the text."""
    try:
        return bridge.request('button', text='')
    except BridgeError as err:
        if err.code != 'E_NOBUTTON':
            return None
        listed = str(err).partition(' in ')[2]
    try:
        labels = json.loads(listed)
        return bridge.request('button', text=labels[0]) if labels else {'buttons': []}
    except (ValueError, BridgeError) as err:
        return {'buttons': listed, 'error': str(err)}


def keep_end(src: Path, dst: Path) -> None:
    """Copies log `src` (its last LOG_BYTES; a dump whole) to `dst`; nothing when it is missing or unreadable."""
    try:
        with open(src, 'rb') as f:
            f.seek(0 if src.suffix == '.dmp' else max(src.stat().st_size - LOG_BYTES, 0))
            dst.write_bytes(f.read())
    except OSError:
        return


def runs(inst: T.Instance) -> list:
    """The kept runs' folders, oldest first."""
    root = inst.path(FOLDER)
    return sorted(p for p in root.iterdir() if p.is_dir()) if root.is_dir() else []


class Evidence:
    """One run's folder: `game_N` per game started, and `results.json`."""

    def __init__(self, inst: T.Instance):
        """Makes the run's folder, dropping the oldest runs past KEEP_RUNS."""
        for old in runs(inst)[:-KEEP_RUNS + 1]:
            shutil.rmtree(old, ignore_errors=True)
        self.inst, self.games, self.began = inst, 0, time.time()
        self.folder = inst.path(FOLDER) / time.strftime('%Y-%m-%d_%H%M%S')
        self.folder.mkdir(parents=True, exist_ok=True)

    @property
    def game(self) -> Path:
        """The current game's folder."""
        path = self.folder / ('game_%d' % max(self.games, 1))
        path.mkdir(parents=True, exist_ok=True)
        return path

    def started(self) -> None:
        """Counts another game; its crash logs are those written from now on."""
        self.games, self.began = self.games + 1, time.time()

    def failure(self, bridge, case: str, why: str) -> None:
        """Keeps a failed `case`: why, the screen (`shot.png`), the open message box and the bridge's state, each
        left out when the game cannot give it (`bridge` None: it never answered)."""
        state = {'case': case, 'why': why}
        try:
            if bridge:
                state['status'] = bridge.status()
                state['box'] = message_box(bridge)
        except BridgeError as err:
            state['bridge'] = str(err)
            if err.code in FROZEN:
                self.frozen()
        if state.get('box'):
            print('    message box: %s' % json.dumps(state['box'], ensure_ascii=True), flush=True)
        (self.game / 'failure.json').write_text(json.dumps(state, indent=1), encoding='utf-8')
        self.picture('shot')

    def picture(self, name: str) -> None:
        """Saves the game window as `<name>.png` in the current game's folder; says so when it cannot."""
        try:
            image = hidden_launch.capture(self.inst.desktop, T.WINDOW_CLASS)
            if image is not None:
                image.save(self.game / ('%s.png' % name))
                print('    picture %s.png' % name, flush=True)
        except OSError as err:
            print('    no screenshot: %s' % err, flush=True)

    def frozen(self) -> None:
        """Writes where every thread of a game that does not answer is (`hang.txt`), and a small dump (`hang.dmp`).
        See: docs/fork/fo4_story_tests.md#hang
        """
        try:
            pid = T.running_pid(self.inst)
            threads = thread_sample.sample(pid)
        except OSError as err:
            print('    no thread sample: %s' % err, flush=True)
            return
        (self.game / 'hang.txt').write_text(thread_sample.report(threads), encoding='utf-8')
        print('    the game does not answer: its threads are in hang.txt', flush=True)
        try:
            thread_sample.dump(pid, self.game / 'hang.dmp')
        except OSError as err:
            print('    no dump: %s' % err, flush=True)

    def ended(self) -> None:
        """Copies the game's logs and its crash logs into its folder."""
        games = self.inst.my_games
        crashes = [p for p in games.glob(CRASH_LOGS) if p.stat().st_mtime >= self.began]
        for src in [*(games / name for name in LOGS), *crashes]:
            keep_end(src, self.game / src.name)

    def results(self, results: list, saved: list, checks: 'dict | None' = None) -> None:
        """Writes the run's results ((case, failure) in order), checkpoints, and optional check totals."""
        body = {'run': self.folder.name,
                'cases': [{'case': name, 'failure': failure} for name, failure in results],
                'saved': saved}
        if checks:
            body['checks'] = checks
        (self.folder / RESULTS).write_text(json.dumps(body, indent=1), encoding='utf-8')
        print('evidence: %s' % self.folder, flush=True)
