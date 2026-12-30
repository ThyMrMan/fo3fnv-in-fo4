"""Where a plugin's built masters play each conversation step.

A mod builds conversations from the lines it holds, so its own scene for a step a master already plays would hold
only the mod's lines and go on nowhere. A step is keyed by what FNV authored (Conversations._key), so its topic is
the master's under the same key, and the master's scene plays it: the mod's lines lead there instead.

See: docs/fork/fo4_plugin_layout.md#mod-edits
"""

import collections
import functools
import struct

from fo4_import.base.master_overrides import built_bytes
from fo4_import.base.quest_tree import held
from fo4_import.spike.npcs import MADE_SITE
from record_convert.base.plugin_reader import subrecords

#: The subrecord naming a scene action's topic: a Dialogue action's, a Player Dialogue action's options.
SAYS = (b'DATA', b'PTOP')


class MasterTalk:
    """The conversation steps the built masters of `builder`'s build play."""

    def __init__(self, builder):
        """Read on first use."""
        self.builder, self.places = builder, {}

    def topic(self, key: str) -> 'int | None':
        """The topic a master made under `key`; None when none did."""
        return self.builder.writer.from_master(MADE_SITE, f'DIAL {key}')

    def place(self, key: str) -> 'tuple | None':
        """(scene, phase name, phase index) where a master plays the step keyed `key`; None when none does."""
        if key not in self.places:
            found = (self.topic(name) for name in (key, f'{key} options'))
            self.places[key] = next((self.scenes[0][fid] for fid in found if fid in self.scenes[0]), None)
        return self.places[key]

    def quest(self, scene: int) -> int:
        """The quest of masters' `scene`."""
        return self.scenes[1][scene]

    @functools.cached_property
    def played(self) -> collections.Counter:
        """{scene: how many topics it plays}: a random chat's phases."""
        return collections.Counter(scene for scene, _, _ in self.scenes[0].values())

    @functools.cached_property
    def scenes(self) -> tuple:
        """({topic: (scene, phase name, phase index)}, {scene: quest}): the oldest master's scene playing each."""
        topics, quests = {}, {}
        for path in self.builder.built:
            for rec, _ in held(built_bytes(path, self.builder.masters), b'SCEN', bodies=True):
                played, quests[rec.form_id] = scene_topics(rec.body)
                for topic, name, index in played:
                    topics.setdefault(topic, (rec.form_id, name, index))
        return topics, quests


def scene_topics(body: bytes) -> tuple:
    """([(topic, phase name, phase index)], quest) of built scene record `body` (records.pack_scen)."""
    subs = subrecords(body)
    first = next((i for i, (tag, _) in enumerate(subs) if tag == b'ALID'), len(subs))
    names = [data.rstrip(b'\0').decode('utf-8') for tag, data in subs[:first] if tag == b'NAM0']
    played = []
    for action in _actions(subs[first:]):
        topic = next((struct.unpack('<I', data)[0] for tag, data in action if tag in SAYS and any(data)), 0)
        index = next((struct.unpack('<I', data)[0] for tag, data in action if tag == b'SNAM'), 0)
        played += [(topic, names[index], index)] if topic and index < len(names) else []
    return played, next((struct.unpack('<I', data)[0] for tag, data in reversed(subs) if tag == b'PNAM'), 0)


def _actions(subs: list) -> list:
    """The subrecords of each action in scene `subs`: from an ANAM with its type to the empty one."""
    out = [[]]
    for tag, data in subs:
        out += [[]] if tag == b'ANAM' else []
        out[-1].append((tag, data))
    return [action for action in out if action and action[0][0] == b'ANAM' and action[0][1]]
