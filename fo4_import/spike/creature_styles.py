"""Which Fallout 4 style body a converted creature's combat style starts from.

A `stats` or `fnv` creature fights on its stand-in's body, so its FNV style
starts from the stand-in's vanilla style (a deathclaw keeps Charging); `rig`
and `speaker` creatures copy a stand-in only as a vehicle, and keep the default
body. An FNV style no one needs on the default body any more hands its FormID
to one of its creature styles, the one most of its creatures have.

See: docs/fork/fo4_pipeline.md#creature-styles
"""

import struct
from collections import Counter

from fo4_import.pipeline.export_index import export_records
from record_convert.base.plugin_reader import first_sub

#: The creature modes fighting on their stand-in's own body.
BODY_MODES = ('stats', 'fnv')
#: FNV template flag Use Traits.
USE_TRAITS = 0x1


class CreatureStyles:
    """The combat styles of one plugin's creatures."""

    def __init__(self, creatures, export_dir):
        """For `creatures` (creatures.Creatures) of FNV export `export_dir`."""
        self.creatures, self.export_dir, self._heirs = creatures, export_dir, None
        self.styles = creatures.builder.combat_styles

    def edit(self, traits: dict, entry):
        """The ZNAM edit of a creature whose traits creature is `traits`, standing in by `entry` (None: none).
        See: docs/fork/fo4_pipeline.md#creature-styles
        """
        stand = self._stand(entry)
        if not stand:
            return self.styles.edit(traits)
        return self.styles.edit(traits, stand, self.heirs().get(self.styles.fnv(traits)) == stand)

    def _stand(self, entry) -> int:
        """The FO4 style of `entry`'s stand-in; 0 when it has none, the default, or is only a vehicle."""
        npc = self.creatures.npcs.get(entry.edid.lower()) if entry is not None and entry.mode in BODY_MODES else None
        found = first_sub(npc.body, b'ZNAM') if npc is not None else None
        stand = struct.unpack('<I', found)[0] if found else 0
        return stand if stand in self.styles.bodies and stand != self.styles.default else 0

    def heirs(self) -> dict:
        """{FNV style no NPC, package or other creature needs on the default body: the FO4 style of the pair taking
        over its FormID}, from the export alone, so it does not depend on the order actors are made in."""
        if self._heirs is None:
            kept, pairs = self._others(), {}
            for rec in self.creatures.records.values():
                if not ('TPLT.Template' in rec and int(rec.get('ACBS.TemplateFlags', 0) or 0) & USE_TRAITS):
                    stand = self._stand(self.creatures.table_entry(rec)[0])
                    pairs.setdefault(self.styles.fnv(rec), Counter())[stand] += 1
            self._heirs = {fnv: min(stands, key=lambda s: (-stands[s], s)) for fnv, stands in pairs.items()
                           if fnv not in kept and 0 not in stands}
        return self._heirs

    def _others(self) -> set:
        """The FNV styles the export's NPCs and packages name."""
        npcs = {self.styles.fnv(r) for r in export_records(self.export_dir, 'NPC_')}
        packs = export_records(self.export_dir, 'PACK')
        return npcs | {int(r.get('CNAM.CombatStyle', '0') or '0', 16) for r in packs}
