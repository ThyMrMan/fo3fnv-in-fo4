"""FNV classes a line tests (GetIsClass) as Fallout 4 classes, so the test converts as itself.

A converted human otherwise takes Fallout4.esm's Citizen (npcs.HUMAN_CLASS). Each FNV class some
line tests is written once as a copy of Citizen (its properties and data, not its localized name)
under the FNV EditorID, and NPCs of that FNV class take it. A PC Level Mult NPC of another class takes
LEVELED. Every copy drops Citizen's Health weight: FO4's Auto-calc then adds only 5 Health a level, FNV's.

See: docs/fork/fo4_dialogue_gaps.md#classes
See: docs/fork/fo4_pipeline.md#npc-health
"""

import struct

from fo4_import.base.writer import pack_fo4_record
from fo4_import.spike.actor_data import HEALTH
from fo4_import.spike.say_topics import parsed
from record_convert.base.plugin_reader import subrecords, walk
from record_convert.base.writer import pack_subrecord

#: The FNV test of a class.
TEST = 'GetIsClass'
#: Citizen's subrecords a copy keeps.
KEPT = (b'PRPS', b'DATA')
#: The class of a PC Level Mult NPC no line tests by class, and its ledger site (key: 'Citizen').
LEVELED = 'FNV_LevelScaledCitizen'
#: A PRPS entry's size: actor value, value.
PAIR = 8


class Classes:
    """The FO4 classes made for the FNV classes `lines` test, each written once through `builder`."""

    def __init__(self, builder, lines, names: dict, citizen: int, health: dict = None):
        """`names` classes `lines` test; others: `citizen`. Copies join `health`."""
        self.builder, self.citizen, self.names, self.made = builder, citizen, names, {}
        self.health = {} if health is None else health
        self.tested = {c['p1'] for line in lines for c in parsed(line) if c['func'] == TEST} & names.keys()

    def of(self, fnv: int, scaled: bool = False) -> int:
        """The FO4 class of an NPC of FNV class `fnv`: its own copy when a line tests it, else Citizen, or for a
        `scaled` NPC (PC Level Mult) LEVELED, Citizen without Health."""
        if fnv not in self.tested:
            return self._leveled() if scaled else self.citizen
        if fnv not in self.made:
            self.made[fnv] = self._write(self.builder.fnv_id(fnv), f'FNV_{self.names[fnv]}')
        return self.made[fnv]

    def _leveled(self) -> int:
        """The LEVELED class, written once."""
        if LEVELED not in self.made:
            self.made[LEVELED] = self._write(self.builder.writer.derive_formid(LEVELED, 'Citizen'), LEVELED)
        return self.made[LEVELED]

    def form_map(self) -> dict:
        """{FNV class: FO4 class} of every tested class."""
        return {fnv: self.of(fnv) for fnv in sorted(self.tested)}

    def _write(self, fid: int, edid: str) -> int:
        """Write `fid`, a copy of Citizen without its Health weight (an Auto-calc NPC gains none by level, others
        take it in their own Health: health 0); `fid`."""
        body = next(r.body for r, _ in walk(self.builder.fo4, b'CLAS') if r.form_id == self.citizen)
        kept = b''.join(pack_subrecord(tag.decode(), without_health(data) if tag == b'PRPS' else data)
                        for tag, data in subrecords(body) if tag in KEPT)
        name = pack_subrecord('EDID', edid.encode('cp1252') + b'\0')
        self.builder.writer.add_record('CLAS', pack_fo4_record('CLAS', fid, 0, name + kept))
        self.health[fid] = 0.0
        self.builder.counts['CLAS'] += 1
        return fid


def without_health(prps: bytes) -> bytes:
    """PRPS `prps` (actor value, value pairs) without Health."""
    pairs = (prps[i:i + PAIR] for i in range(0, len(prps), PAIR))
    return b''.join(pair for pair in pairs if struct.unpack_from('<I', pair)[0] != HEALTH)

