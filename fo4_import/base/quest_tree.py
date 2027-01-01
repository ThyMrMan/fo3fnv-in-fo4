"""Editing a packed quest: its record, then its children group of branches, topics (each before a group of its lines)
and scenes (writer.pack_quest, writer.pack_topic). walk() given a signature skips that children group, which only
FO4 has: held() reads it.

See: docs/fork/fo4_plugin_layout.md#mod-edits
"""

import struct

from fo4_import.base.writer import GRP_QUEST_CHILDREN, GRP_TOPIC_CHILDREN, pack_group, pack_topic
from record_convert.base.plugin_reader import GRP_TOP, walk

#: A record's and a group's header size.
HEADER = 24


def _others(group, _stack) -> bool:
    """Whether `group` is a top-level one other than the quests'."""
    return group.type == GRP_TOP and group.label != b'QUST'


def held(plugin: bytes, sig: bytes, bodies: bool = False):
    """Each (record, group stack) of type `sig` in packed `plugin`'s quests."""
    return ((rec, stack) for rec, stack in walk(plugin, bodies=(sig,) if bodies else (), prune=_others) if rec.sig == sig)


def items(data: bytes) -> list:
    """The records and groups of `data`, one level of them."""
    out, pos = [], 0
    while pos < len(data):
        size = struct.unpack_from('<I', data, pos + 4)[0]
        end = pos + size + (0 if data[pos:pos + 4] == b'GRUP' else HEADER)
        out.append(data[pos:end])
        pos = end
    return out


def record_id(record: bytes) -> int:
    """Packed `record`'s FormID."""
    return struct.unpack_from('<I', record, 12)[0]


def _split(quest: bytes) -> tuple:
    """(record, its children) of packed `quest`."""
    record, *group = items(quest)
    return record, items(group[0][HEADER:]) if group else []


def _joined(record: bytes, children: list) -> bytes:
    """The quest of `record` and `children`; an empty group goes."""
    label = struct.pack('<I', record_id(record))
    return record + (pack_group(GRP_QUEST_CHILDREN, label, b''.join(children)) if children else b'')


def without(quest: bytes, lines: frozenset) -> bytes:
    """Packed `quest` without the INFOs `lines`."""
    record, children = _split(quest)
    out = []
    for item in children:
        if item[:4] == b'GRUP':
            infos = [info for info in items(item[HEADER:]) if record_id(info) not in lines]
            item = pack_group(GRP_TOPIC_CHILDREN, item[8:12], b''.join(infos)) if infos else b''
        out += [item] if item else []
    return _joined(record, out)


def with_infos(quest: bytes, topics: dict, heads: dict) -> bytes:
    """Packed `quest` with `topics` {topic FormID: [INFO]} after the lines it holds; a topic it lacks comes from
    `heads` {FormID: DIAL}, before its scenes."""
    if not topics:
        return quest
    record, children = _split(quest)
    left = dict(topics)
    for i, item in enumerate(children):
        fid = record_id(item) if item[:4] == b'DIAL' else None
        if fid in left:
            held = children[i + 1] if i + 1 < len(children) and children[i + 1][:4] == b'GRUP' else b''
            children[i] = pack_topic(item, fid, items(held[HEADER:]) + left.pop(fid))
            children[i + 1:i + 2] = [] if held else children[i + 1:i + 2]
    at = next((i for i, item in enumerate(children) if item[:4] == b'SCEN'), len(children))
    children[at:at] = [pack_topic(heads[fid], fid, infos) for fid, infos in left.items()]
    return _joined(record, children)
