"""The order FO3/FNV reads a topic's lines and lists its topics in, and the place a plugin's new lines take in a master's.

Both the source games and Fallout 4 load a topic's lines alike: a line names the one before it (PNAM), none (0) puts it
first, and a line without the field goes last (place).
"""

import functools
import struct

from fo4_import.base.install import source_walk
from fo4_import.base.master_overrides import built_bytes
from fo4_import.base.quest_tree import held, record_id
from fo4_import.pipeline.export_index import (export_masters, export_records, master_records, oldest_first,
                                              own_records)
from fo4_import.spike import records as R
from fo4_import.spike.speech_checks import FAILED
from record_convert.base.plugin_reader import first_sub

#: FNV INFO key of the line before it in its topic: a DLC inserting lines rewrites it on the master's.
PREVIOUS = 'PNAM.PrevInfo'
#: Key of a shared info's copy naming the topic that borrows it (conversation.shared_lines).
SHARED = '_shared'
#: The rank of what goes before every line, and after.
FIRST, LAST = (float('-inf'),), (float('inf'),)
#: The priority of a topic that states none.
USUAL = 50.0
#: The GRUP type holding a topic's lines, and what follows PNAM in an INFO.
TOPIC_CHILDREN, AFTER_PREVIOUS = 7, (b'TRDA',)


def place(order: list, item, previous) -> None:
    """Put `item` into a topic's `order` as both engines load it: after `previous`, first for 0 or one not there; for
    None, last unless it is there already."""
    if previous is None:
        order += [] if item in order else [item]
        return
    if item in order:
        order.remove(item)
    order.insert(order.index(previous) + 1 if previous in order else 0, item)


@functools.cache
def topic_priorities() -> dict:
    """{FNV topic FormID: its priority (PNAM)} of the source stack."""
    found = ((rec.form_id, first_sub(rec.body, b'PNAM')) for rec, _ in source_walk(b'DIAL'))
    return {fid: struct.unpack('<f', data)[0] for fid, data in found if data}


def joined(built: list, theirs: dict, made: list) -> list:
    """The INFOs of `made` [(rank, INFO)], each new to a master's topic naming the line it follows there (PNAM): it
    goes before the first of `built` (the topic's INFOs, in order) its rank comes before. `theirs`: {built INFO:
    rank}, beside those in `made`; one without a rank stays with the line after it, or at the end.
    See: docs/fork/fo4_pipeline.md#line-order
    """
    out, order, ranks, later = [], list(built), {}, LAST
    theirs = {**theirs, **{record_id(info): rank for rank, info in made}}
    for fid in reversed(order):
        later = FIRST if fid in theirs else later
        ranks[fid] = theirs.get(fid, later)
    for rank, info in made:
        fid = record_id(info)
        if fid in ranks:
            out.append(info)
            continue
        at = next((i for i, other in enumerate(order) if ranks[other] > rank), len(order))
        before = order[at - 1] if at else 0
        out.append(R.edited(info, R.with_sub(b'PNAM', struct.pack('<I', before), AFTER_PREVIOUS)))
        order.insert(at, fid)
        ranks[fid] = rank
    return out


class LineOrder:
    """The order of the lines and topics of `export_dir`'s view, and of the topics `builder`'s masters built.
    See: docs/fork/fo4_pipeline.md#line-order
    """

    def __init__(self, builder, export_dir):
        """Read on first use."""
        self.builder, self.export_dir = builder, str(export_dir)

    @functools.cached_property
    def _priorities(self) -> dict:
        """{FNV quest: its priority}."""
        return {q['FormID'].upper(): int(q.get('DATA.Priority', 0) or 0) for q in export_records(self.export_dir, 'QUST')}

    @functools.cached_property
    def _places(self) -> dict:
        """{FNV INFO: its place among its quest's lines of its topic}, every plugin's placed in load order."""
        orders, home = {}, {}
        masters = [master_records(self.export_dir, folder, 'INFO') for folder in export_masters(self.export_dir)]
        for rec in (rec for layer in (*masters, own_records(self.export_dir, 'INFO')) for rec in layer):
            fid, before = rec['FormID'].upper(), rec.get(PREVIOUS)
            home[fid] = key = rec['ParentDIAL'].upper(), rec.get('QSTI.Quest', '').upper()
            place(orders.setdefault(key, []), fid, before.upper() if before else None)
        return {fid: i for key, order in orders.items() for i, fid in enumerate(order) if home[fid] == key}

    @functools.cached_property
    def _topics(self) -> dict:
        """{FNV topic: its place in the plugins, the oldest's first}."""
        recs = oldest_first(self.export_dir, 'DIAL', list(export_records(self.export_dir, 'DIAL')))
        return {rec['FormID'].upper(): i for i, rec in enumerate(recs)}

    def rank(self, rec: dict) -> tuple:
        """Where FNV line `rec` stands among its topic's: the highest quest priority first, each quest's own lines in
        its order, then the shared infos it borrows; a challenge's failure copies right after it."""
        if rec.get(FAILED):
            return *self.rank(rec[FAILED]), *self.rank({k: v for k, v in rec.items() if k != FAILED})
        quest = rec.get('QSTI.Quest', '').upper()
        return (-self._priorities.get(quest, 0), quest, bool(rec.get(SHARED)),
                self._places.get(rec['FormID'].upper(), 0))

    def topic_rank(self, dial: str) -> tuple:
        """FNV topic `dial`'s place in the topic list: by priority, then file order."""
        return -topic_priorities().get(int(dial, 16), USUAL), self._topics.get(dial.upper(), 0)

    def joined(self, topic: int, made: list, theirs) -> list:
        """The INFOs of `made` [(rank, INFO or b'')] for `topic` by rank, joined() to a master's, whose INFOs'
        [(key, rank)] are `theirs`."""
        made, built = sorted((m for m in made if m[1]), key=lambda item: item[0]), self.built.get(topic)
        if not built:
            return [info for _, info in made]
        return joined(built, {self.builder.master_id(key): rank for key, rank in theirs}, made)

    @functools.cached_property
    def built(self) -> dict:
        """{topic: [INFO]}: the masters' built topics, as the game loads them."""
        out = {}
        for path in self.builder.built:
            for rec, stack in held(built_bytes(path, self.builder.masters), b'INFO', bodies=True):
                topic, = struct.unpack('<I', stack.of_type(TOPIC_CHILDREN).label)
                before = first_sub(rec.body, b'PNAM')
                place(out.setdefault(topic, []), rec.form_id, struct.unpack('<I', before)[0] if before else None)
        return out
