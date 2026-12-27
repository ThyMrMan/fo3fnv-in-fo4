"""The source game's radiation sickness on Fallout 4: its RADS stages' losses, and no max Health cut below death.

FalloutNV.exe (0x8c5350) casts on the player alone the spell of the highest RADS stage its rads reach and removes
the last; the top stage (1000) kills. Fallout4.exe (0x6c9fd0) instead cuts max Health by rads / fLethalRads, which
reaches 0 at fLethalRads, for every actor. The combat rules perk carries Mod Rads for Rad Health Max (entry 106) Set 0
while rads are under the top stage or the owner is not the player, as Fallout4.esm's ImmuneToRadiation does always, so
FO4's cut kills the player there and nowhere before, and nobody else, and an ability with each lower stage's spell
effects (perks.constant_effect) held to its range of rads, the player's alone.

See: docs/reference/fallout_chems_radiation.md#sickness-ours
"""

import struct

from fo4_import.base.install import source_walk
from fo4_import.helpers_plugin import actor_value_form
from fo4_import.pipeline.export_index import export_records, own_records
from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike.derived_stats import PLAYER, float_param
from fo4_import.spike.hardcore import range_tests
from fo4_import.spike.perks import SPELL_TEMPLATE, pack_spell
from fo4_import.spike.weapon_skills import EQUAL
from record_convert.base.plugin_reader import first_sub

#: FO4 entry point Mod Rads for Rad Health Max, function Set Value, its one (owner) tab; CTDA less-than.
RAD_HEALTH, SET_VALUE, OWNER_TABS, OWNER_TAB, BELOW = 106, 1, 1, 0, 0x80
#: The ability's derive_formid site and key (its EditorID).
SITE, ABILITY_EDID = 'FNV radiation sickness', 'FNV_RadiationSickness'


def stages() -> list:
    """[(threshold, stage spell)] of the source's RADS records, lowest first."""
    return sorted(struct.unpack('<II', first_sub(rec.body, b'DATA')) for rec, _ in source_walk(b'RADS'))


class RadiationSickness:
    """The combat rules perk's radiation entry and sickness ability; nothing without RADS records."""

    def __init__(self, builder, helper_index: int):
        """Read the source's stages once."""
        self.builder, self.stages, self.rads = builder, stages(), actor_value_form('Rads', helper_index)

    def entries(self) -> list:
        """[(DATA, tabs, parameters)]: rads count 0 against max Health under the top stage, and for all but the
        player."""
        if not self.stages:
            return []
        spared = (R.pack_ctda(BELOW | C.OR_NEXT, float(self.stages[-1][0]), C.FO4.index('GetValue'), self.rads)
                  + R.pack_ctda(EQUAL, 0.0, C.FO4.index('GetIsID'), PLAYER))
        return [(bytes([RAD_HEALTH, SET_VALUE, OWNER_TABS]), {OWNER_TAB: spared}, float_param(0.0))]

    def edited(self) -> bool:
        """Whether a mod holds a stage record or a stage's spell."""
        spells, folder = {spell for _, spell in self.stages}, self.builder.export_dir
        return bool(self.builder.built) and (bool(own_records(folder, 'RADS')) or any(
            int(r['FormID'], 16) in spells for r in own_records(folder, 'SPEL')))

    def ability(self) -> 'int | None':
        """Write the sickness ability: each stage below the top one, its spell's effects held to its range and the
        player, tested before the source's conditions; its FormID, None with no effect. An effect FO4 cannot carry is
        counted.

        See: docs/reference/fallout_chems_radiation.md#perk-list-race
        """
        spells = {int(r['FormID'], 16): r for r in export_records(self.builder.export_dir, 'SPEL')}
        player = R.pack_ctda(EQUAL, 1.0, C.FO4.index('GetIsID'), PLAYER)
        pairs = b''
        for (low, spell), (high, _) in zip(self.stages, self.stages[1:]):
            rec, tests = spells.get(spell, {}), range_tests(self.rads, low, high) + player
            for key in (f'Effect[{i}]' for i in range(int(rec.get('EffectCount', 0) or 0))):
                made = self.builder.perks.constant_effect(rec, key)
                self.builder.counts['radiation sickness effect' if made else
                                    f'radiation sickness effect left out ({rec[f"{key}.EFID"]})'] += 1
                pairs += made[0] + tests + made[1] if made else b''
        if not pairs:
            return None
        fid = self.builder.writer.derive_formid(SITE, ABILITY_EDID)
        template = self.builder.perks.vanilla[SPELL_TEMPLATE][1]
        self.builder.writer.add_record('SPEL', pack_spell(fid, ABILITY_EDID, '', template, pairs))
        return fid
