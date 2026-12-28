"""The masters' ledgers as a plugin built on them asks them: each in its own FormID numbering.

A ledger key holds source FormIDs in the numbering of the plugin that made it: whole numbers, or 8 hex digits in
text. Honest Hearts calls its own records 01xxxxxx, a mod listing Dead Money before it 02xxxxxx, so a mod's key is
put in each master's numbering before that master is asked. A key naming a plugin the master does not list, or the
asking plugin itself, can not be that master's.

See: docs/fork/fo4_plugin_layout.md#master-ledger-keys
"""

import re
from ast import literal_eval

#: A source FormID in a key's text: 8 upper-case hex digits, or an own head's lower-case ones before its `_`.
TOKEN = re.compile(r'(?<![0-9A-Za-z_])(?:[0-9A-F]{8}(?![0-9A-Za-z])|[0-9a-f]{8}(?=_))')
#: The ledger kind of a FormID's object id (ledger.ID).
ID = 'id'


class Unknown(Exception):
    """A key names a plugin its reader does not list."""


def mapped(key, move):
    """Ledger key `key` with each source FormID `move`(FormID) in place of it, tuples included."""
    if isinstance(key, tuple):
        return tuple(mapped(part, move) for part in key)
    if isinstance(key, int) and not isinstance(key, bool):
        return move(key)
    return TOKEN.sub(lambda m: _digits(m[0], move(int(m[0], 16))), key) if isinstance(key, str) else key


def _digits(old: str, fid: int) -> str:
    """`fid` as 8 hex digits, in the case of `old`."""
    return f'{fid:08X}' if old == old.upper() else f'{fid:08x}'


def source_ids(key) -> set:
    """The source FormIDs ledger key `key` holds."""
    found = set()

    def note(fid: int) -> int:
        """Keep `fid`."""
        found.add(fid)
        return fid
    mapped(key, note)
    return found


class MasterLedgers:
    """A build's masters' ledgers, `ledgers` {master index: Ledger}. `maps` {master index: its FormID index -> the
    asking plugin's (master_space.byte_map)}; a master without one is asked as is. `own`: the asking plugin's own
    source index; a number past it is no source FormID. `hold`: the FormIDs the built masters hold (None: all)."""

    def __init__(self, ledgers: 'dict | None' = None, maps: 'dict | None' = None, own: int = 0, hold=None):
        """None: no masters."""
        self.ledgers, self.maps, self.own, self.hold = ledgers or {}, maps or {}, own, hold

    def asked(self, index: int, key):
        """The build's `key` in master `index`'s numbering; Unknown when it is not one that master can hold."""
        mapping = self.maps.get(index)
        if mapping is None:
            return key

        def move(fid: int) -> int:
            """`fid` as the master numbers it."""
            byte = fid >> 24
            if not byte or byte > self.own:
                return fid
            if byte not in mapping:
                raise Unknown(key)
            return mapping.index(byte) << 24 | fid & 0xFFFFFF
        return mapped(key, move)

    def given(self, index: int, key):
        """Master `index`'s own `key` in the build's numbering."""
        mapping = self.maps.get(index)
        return key if mapping is None else mapped(
            key, lambda fid: mapping[fid >> 24] << 24 | fid & 0xFFFFFF if fid >> 24 < len(mapping) else fid)

    def find(self, site: str, key) -> 'int | None':
        """The FormID the first master holding it keeps for the build's `key` at `site`; None when none does."""
        for index, ledger in sorted(self.ledgers.items()):
            try:
                oid = ledger.get(ID, site, self.asked(index, key))
            except Unknown:
                continue
            if oid is not None and (self.hold is None or index << 24 | oid in self.hold):
                return index << 24 | oid
        return None

    def spelled(self, site: str, key: str) -> str:
        """`key` (text naming a source EditorID, whose case FO3/FNV ignore) as the masters' record at `site` spells
        it: as it is when a master holds that, else a master's key alike but for case, else as it is.
        See: docs/fork/fo4_plugin_layout.md#master-ledger-case
        """
        if not self.ledgers or self.find(site, key) is not None:
            return key
        alike = (literal_eval(kept) for _, ledger in sorted(self.ledgers.items())
                 for kept in ledger.sites.get((ID, site), {}) if kept.lower() == repr(key).lower())
        return next((kept for kept in alike if self.find(site, kept) is not None), key)

    def numbering(self) -> dict:
        """`maps` and `own` as JSON-ready data (read_numbering)."""
        return {'own': self.own, 'maps': {str(index): list(m) for index, m in sorted(self.maps.items())}}


def read_numbering(data: dict) -> tuple:
    """(`maps`, `own`) of numbering()'s `data`; none for {} (an older record)."""
    return {int(index): tuple(m) for index, m in data.get('maps', {}).items()}, data.get('own', 0)
