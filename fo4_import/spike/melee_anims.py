"""Converted one-handed melee weapons on FNV's swings (havok.melee_clips): a keyword of their own in place of
Anims1hmWeapon, the human entries copied for it into the gun race, and power armor's into a race of their own.

Only a weapon on its class's default swings takes it: FNV's Rippers spin (AttackAnim 80) and keep FO4's Ripper clips.

See: docs/fork/fo4_combat_feel.md#attack-clips
"""

import struct

from fo4_import.base.source import plugin_stem
from fo4_import.base.writer import pack_fo4_record
from fo4_import.havok.gun_clips import HUMAN_SUBGRAPHS, subgraph_entries
from fo4_import.havok.melee_clips import ANIMS, MeleeClips, traded
from fo4_import.spike.mutant_subgraphs import additive_race
from fo4_import.spike.records import pack_kywd
from fo4_import.spike.weapon_routes import anim_type
from record_convert.base.plugin_reader import first_sub, subrecords, walk
from record_convert.base.writer import pack_subrecord

#: FNV's one-handed melee animation type, and the AttackAnim values playing its default swings (default, AttackLeft).
ONE_HANDED, DEFAULT_SWINGS = 1, (255, 26)
#: Fallout4.esm's PowerArmorRace, whose own Anims1hmWeapon entries are copied (SADD).
POWER_ARMOR = 0x1D31E
#: derive_formid sites and EditorIDs of the keyword and the power armor race.
KEYWORD_SITE, KEYWORD_EDID = 'FNV melee anims KYWD', f'FNV_{ANIMS}'
RACE_SITE, RACE_EDID = 'FNV power armor melee RACE', 'FNV_PowerArmorRaceSubGraphDataAdditive'


def swings(rec: dict) -> bool:
    """Whether FNV WEAP `rec` is one-handed melee on its class's default swings."""
    return anim_type(rec) == ONE_HANDED and int(rec.get('DNAM.AttackAnim', 255)) in DEFAULT_SWINGS


class MeleeAnims:
    """The one-handed swing keyword, made on first use."""

    def __init__(self, builder, guns):
        """`guns`: spike.guns.Guns, whose GunClips race takes the human entries."""
        self.builder, self.guns, self.own = builder, guns, None
        self.old = builder.keywords[ANIMS]

    def keywords(self, rec: dict, template: dict) -> dict:
        """{b'KWDA': `template`'s keywords with Anims1hmWeapon traded for ours} for FNV one-handed melee `rec` on its
        default swings, else {}."""
        kwda = template.get(b'KWDA', b'')
        ids = struct.unpack(f'<{len(kwda) // 4}I', kwda)
        if not swings(rec) or self.old not in ids:
            return {}
        own = self._own()
        return {b'KWDA': struct.pack(f'<{len(ids)}I', *(own if k == self.old else k for k in ids))}

    def _own(self) -> int:
        """Our keyword, written with the swings and their entries the first time."""
        if self.own is None:
            writer, fo4 = self.builder.writer, self.builder.fo4
            self.own = writer.derive_formid(KEYWORD_SITE, ANIMS)
            kind = next(struct.unpack('<I', first_sub(r.body, b'TNAM'))[0] for r, _ in walk(fo4, b'KYWD')
                        if r.form_id == self.old)
            writer.add_record('KYWD', pack_kywd(self.own, KEYWORD_EDID, kind))
            written = MeleeClips(self.guns.gun_clips()).add(self.old, self.own)
            self.builder.counts['melee swings on FNV clips'] += len(written)
        return self.own

    def write(self) -> None:
        """Power armor's Anims1hmWeapon entries copied for our keyword (none when no weapon took it)."""
        if self.own is None:
            return
        builder = self.builder
        races = {r.form_id: list(subrecords(r.body)) for r, _ in walk(builder.fo4, b'RACE')
                 if r.form_id in (POWER_ARMOR, HUMAN_SUBGRAPHS)}
        edid = f'{RACE_EDID}_{plugin_stem(builder.export_dir)}' if builder.built else RACE_EDID
        entries = traded(subgraph_entries(races[POWER_ARMOR]), self.old, self.own)
        subs = additive_race(edid, races[HUMAN_SUBGRAPHS], entries, POWER_ARMOR)
        builder.writer.add_record('RACE', pack_fo4_record('RACE', builder.writer.derive_formid(RACE_SITE, edid), 0,
                                                          b''.join(pack_subrecord(s.decode(), b) for s, b in subs)))
