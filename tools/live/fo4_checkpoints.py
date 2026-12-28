"""The story cases' sandbox saves: written and confirmed on disk, stamped with the plugins they were made with, and
refused when the running instance lacks one.

See: docs/fork/fo4_story_tests.md#checkpoints
"""
import hashlib
import json
import time
from pathlib import Path

from fo4_import.base.install import masters_of
from record_convert.base.plugin_reader import records
from tools.live import fo4_test_instance as T
from tools.live.fo4_story_moves import CaseFailed
from tools.live.game_bridge import BridgeError

#: Seconds a save has to appear whole on disk, how often to look, and how many times it is asked for.
WRITE_SECONDS, POLL_SECONDS, TRIES = 20, 0.5, 2
#: Plugins a refusal names before it says how many more.
NAMED = 5
#: 0-record ESL archive-mounting plugins whose presence or absence never changes save FormIDs.
ARCHIVE_ONLY = frozenset({'f3nv - lod.esp'})


def only_overrides(path: Path) -> bool:
    """Whether light plugin `path` only changes its masters' records: a save holds no FormID of its own."""
    if path.suffix.lower() != '.esl' or not path.is_file():
        return False
    raw = path.read_bytes()
    own = len(masters_of(raw))
    return all(rec.form_id >> 24 < own for rec in records(raw, bodies=()) if rec.sig != b'TES4')


def setup(inst: T.Instance) -> dict:
    """The instance's enabled plugins in load order without those that are only_overrides(), and a hash of the sizes
    and times of all (`build`)."""
    listed = inst.local_appdata / 'Fallout4' / 'Plugins.txt'
    text = listed.read_text(encoding='utf-8', errors='replace') if listed.is_file() else ''
    plugins = [line[1:].strip() for line in text.splitlines() if line.startswith('*')]
    files = [(name, (inst.data / name).stat()) for name in plugins if (inst.data / name).is_file()]
    stamp = ';'.join('%s:%d:%d' % (name.lower(), st.st_size, int(st.st_mtime)) for name, st in files)
    return {'plugins': [name for name in plugins if not only_overrides(inst.data / name)],
            'build': hashlib.sha1(stamp.encode('utf-8')).hexdigest()[:12]}


def difference(made: list, now: list) -> str:
    """What of plugin list `made` is missing from `now` or in another order there, '' when nothing (any case, ignoring
    ARCHIVE_ONLY). Plugins only in `now` do no harm: the game starts them in the save, as for a player.
    See: docs/fork/fo4_story_tests.md#checkpoints
    """
    old = [p.lower() for p in made if p.lower() not in ARCHIVE_ONLY]
    new = [p.lower() for p in now]
    gone = [p for p in old if p not in new]
    if gone:
        return 'without %s%s' % (', '.join(gone[:NAMED]), ' and %d more' % (len(gone) - NAMED) if gone[NAMED:] else '')
    return '' if [p for p in new if p in old] == old else 'in another load order'


class Saves:
    """The sandbox saves of one instance, with the setup each was made in."""

    def __init__(self, inst: T.Instance):
        """Reads the instance's plugins as they are now."""
        self.folder = inst.my_games / 'Saves'
        self.stamps = inst.path('checkpoints')
        self.data, self.setup = inst.data, setup(inst)
        self.warned = set()

    def file(self, name: str) -> Path:
        """The save `name` on disk."""
        return self.folder / (name + '.fos')

    def stamp(self, name: str) -> dict:
        """The setup save `name` was made in, {} when it was never stamped."""
        path = self.stamps / (name + '.json')
        return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}

    def check(self, name: str) -> None:
        """Fails at once when save `name` is missing or was made with plugins this run lacks or orders otherwise;
        prints once when its build is another or unknown."""
        if not self.file(name).is_file():
            raise CaseFailed('no save %s in the sandbox; run the cases before it with --checkpoints' % name)
        made = self.stamp(name)
        plugins = [p for p in made.get('plugins', ()) if not only_overrides(self.data / p)]
        other = difference(plugins, self.setup['plugins']) if made else ''
        if other:
            raise CaseFailed('save %s was made with other plugins (this run is %s)' % (name, other))
        if made.get('build') != self.setup['build'] and name not in self.warned:
            self.warned.add(name)
            print('    note: save %s was made %s' % (name, 'on another build' if made else 'before saves were stamped'),
                  flush=True)

    def state(self, name: str) -> tuple:
        """(size, time) of save `name` on disk, (0, 0) when missing."""
        path = self.file(name)
        st = path.stat() if path.is_file() else None
        return (st.st_size, st.st_mtime_ns) if st else (0, 0)

    def whole(self, name: str, before: tuple) -> bool:
        """Whether save `name` differs from `before` (state()) and has stopped growing, within WRITE_SECONDS."""
        deadline, last = time.time() + WRITE_SECONDS, before
        while time.time() < deadline:
            time.sleep(POLL_SECONDS)
            now = self.state(name)
            if now != before and now == last and now[0]:
                return True
            last = now
        return False

    def write(self, bridge, name: str) -> bool:
        """Saves the game as `name`, up to TRIES times; whether it is whole on disk, and then stamped."""
        for _ in range(TRIES):
            before = self.state(name)
            try:
                T.send(bridge, 'save %s' % name)
            except BridgeError as err:
                print('    no checkpoint %s: %s' % (name, err), flush=True)
                return False
            if self.whole(name, before):
                self.stamps.mkdir(parents=True, exist_ok=True)
                (self.stamps / (name + '.json')).write_text(json.dumps(self.setup), encoding='utf-8')
                return True
        print('    no checkpoint %s: the game did not write it' % name, flush=True)
        return False
