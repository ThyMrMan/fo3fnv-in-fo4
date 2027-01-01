"""The hidden perk carrying the source game's combat rules: random critical hits (criticals), weapon skills'
damage and spread (weapon_skills), sneak attacks (sneak_attacks), the Sneak skill (sneak_skill), trading prices
(barter), breath (combat_feel.Breath), FNV's armor step (armor_step), healing skills (healing_skills), melee
damage, speed and resistances (derived_stats), radiation sickness (radiation_sickness), NPC gun cones (npc_gunfire).
The player holds it (F3NV_NewGame, on a new game and every load); every NPC and creature record the build writes is given it before the plugin is written (a
templated actor's comes from its template).

See: docs/fork/fo4_pipeline.md#random-criticals
See: docs/fork/fo4_pipeline.md#weapon-skills
See: docs/fork/fo4_pipeline.md#sneak-attacks
"""

import struct

from fo4_import.helpers_plugin import actor_value_form
from fo4_import.spike.armor_step import ArmorStep
from fo4_import.spike.barter import BarterPrices
from fo4_import.spike.combat_feel import Breath, flee_rules
from fo4_import.spike.combat_styles import fnv_settings
from fo4_import.spike.setting_edits import master_settings
from fo4_import.spike.criticals import Criticals
from fo4_import.spike.derived_stats import SourceStats, ability_effect
from fo4_import.spike.healing_skills import HealingSkills
from fo4_import.spike.limb_damage import LimbDamage
from fo4_import.spike.lock_rules import lock_rules
from fo4_import.spike.npc_gunfire import NpcSway
from fo4_import.spike.perks import ENTRY_POINT, PERK_DATA, SEES_CLOAKED, pack_effect, pack_perk
from fo4_import.spike.radiation_sickness import RadiationSickness
from fo4_import.spike.requirement_spread import RequirementSpread
from fo4_import.spike.sneak_attacks import SneakAttacks
from fo4_import.spike.sneak_skill import SneakSkill
from fo4_import.spike.weapon_skills import WeaponSkills
from fo4_import.spike.weapon_stats import bonus_values
from script_convert.constants import FALLOUT4_ACTOR_VALUE_IDS
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_subrecord
from record_convert.character_data_falloutnv import game_of

#: The perk: EditorID and FormID key, DATA (no trait or level, one rank, unplayable, hidden).
EDID, KEY, DATA = 'FNV_CombatRules', 'PERK combat rules', struct.pack(PERK_DATA, 0, 0, 1, 0, 1)
#: FO4 NPC_ subrecords before its perk list (xEdit wbDefinitionsFO4); PRKZ counts the PRKR entries after them.
BEFORE_PERKS = frozenset({b'EDID', b'VMAD', b'OBND', b'PTRN', b'STCP', b'ACBS', b'SNAM', b'INAM', b'VTCK', b'TPLT',
                          b'LTPT', b'LTPC', b'TPTA', b'RNAM', b'SPCT', b'SPLO', b'DEST', b'DAMC', b'DSTD', b'DSTA',
                          b'DMDL', b'DMDT', b'DMDC', b'DMDS', b'DSTF', b'WNAM', b'ANAM', b'ATKR', b'ATKD', b'ATKE',
                          b'ATKW', b'ATKS', b'ATKT', b'SPOR', b'OCOR', b'GWOR', b'ECOR', b'FCPL', b'RCLR'})
HEADER = 24


def with_perk(record: bytes, perk: int) -> bytes:
    """FO4 NPC_ `record` holding `perk` at rank 1 too: PRKR after its perks (PRKZ counting it), else a new list."""
    subs = list(subrecords(record[HEADER:]))
    if any(tag == b'PRKR' and struct.unpack_from('<I', data)[0] == perk for tag, data in subs):
        return record
    tags, entry = [tag for tag, _ in subs], (b'PRKR', struct.pack('<IB', perk, 1))
    if b'PRKZ' in tags:
        subs = [(t, struct.pack('<I', struct.unpack('<I', d)[0] + 1) if t == b'PRKZ' else d) for t, d in subs]
        subs.insert(max(i for i, t in enumerate(tags) if t in (b'PRKZ', b'PRKR')) + 1, entry)
    else:
        at = next((i for i, t in enumerate(tags) if t not in BEFORE_PERKS), len(subs))
        subs[at:at] = [(b'PRKZ', struct.pack('<I', 1)), entry]
    body = b''.join(pack_subrecord(tag.decode(), data) for tag, data in subs)
    return record[:4] + struct.pack('<I', len(body)) + record[8:HEADER] + body


def combat_rules(builder, helper_index: int) -> tuple:
    """(Criticals, CombatPerk) of `builder`'s build, on FNV's settings read once."""
    settings, game = fnv_settings(builder.export_dir), game_of(str(builder.export_dir))
    criticals, armor = Criticals(builder, settings, helper_index), ArmorStep(builder, settings, helper_index)
    stats, sickness = SourceStats(builder, settings, game, helper_index), RadiationSickness(builder, helper_index)
    perk = CombatPerk(builder, (criticals, WeaponSkills(builder, settings, helper_index), SneakAttacks(builder, settings),
                                RequirementSpread(builder, settings, helper_index), SneakSkill(helper_index),
                                BarterPrices(settings, helper_index), Breath(settings, helper_index), armor,
                                HealingSkills(builder, settings, game, helper_index), stats, sickness,
                                NpcSway(builder, settings), LimbDamage(builder)), (stats, sickness))
    forms, values = damage_rules(settings, helper_index)
    armor_forms, armor_values = armor.rules()
    vats_forms, vats_values = vats_rules(settings, helper_index)
    lock_forms, lock_values = lock_rules(settings, game, helper_index)
    perk.damage_rules = ({**forms, **armor_forms, **vats_forms, **lock_forms},
                         {**values, **bonus_values(builder, helper_index), **armor_values, **flee_rules(settings),
                          **vats_values, **lock_values})
    perk.settings, perk.weight_speed = settings, stats.weight
    perk.master_settings = master_settings(builder.export_dir, settings)
    return criticals, perk


def damage_rules(settings: dict, helper_index: int) -> tuple:
    """({property: FormID}, {property: (kind, value)}) F3NV_NewGame hands F3NV_Damage.SetRules: FNV's floor and DR
    cap, the actor values of FNV's DR (the helper's), its DT (FO4's DamageResist) and FO4's EnergyResist.
    See: docs/fork/fo4_pipeline.md#damage-threshold
    """
    forms = {'DamageResist': actor_value_form('DamageResist', helper_index),
             'DamageThreshold': actor_value_form('DamageThreshold', helper_index),
             'EnergyResist': actor_value_form('EnergyResist', helper_index)}
    return forms, {'MinDamage': ('float', settings.get('fMinDamMultiplier', 0.2)),
                   'MaxResist': ('float', settings.get('fMaxArmorRating', 85.0) / 100.0)}


def vats_rules(settings: dict, helper_index: int) -> tuple:
    """({property: FormID}, {property: (kind, value)}) F3NV_NewGame hands F3NV_Combat.SetVatsRules: the source's
    V.A.T.S. cap and cloaked-target multiplier, FO4's Invisibility and the Enhanced Sensors actor value.
    See: docs/reference/fallout_vats.md#vats-ours
    """
    forms = {'Invisibility': FALLOUT4_ACTOR_VALUE_IDS['Invisibility'],
             'VatsSeesCloaked': actor_value_form(SEES_CLOAKED, helper_index)}
    return forms, {'VatsMaxChance': ('float', float(settings.get('fVATSMaxChance', 95.0)) / 100.0),
                   'VatsStealthMult': ('float', float(settings.get('fVATSStealthMult', 0.5)))}


class CombatPerk:
    """The combat rules perk of one build; its entries come from `parts` (each with entries()), the abilities it
    lends from `abilities` (each with ability(): a written spell's FormID or None, and edited(): whether a mod's own
    records change it)."""

    def __init__(self, builder, parts: tuple, abilities: tuple = ()):
        """Its FormID, fixed before anything names it."""
        self.builder, self.parts, self.abilities, self.damage_rules, self.settings = builder, parts, abilities, ({}, {}), {}
        self.weight_speed, self.master_settings = None, {}
        self.fid = builder.writer.derive_formid(KEY, EDID)

    def write(self) -> None:
        """Write the perk and give it to every NPC and creature record the build wrote; the perk and an ability a mod
        changes are its edits.

        See: docs/fork/fo4_plugin_layout.md#mod-settings
        """
        lent = [(spell, ability.edited()) for ability in self.abilities if (spell := ability.ability())]
        edits = [spell for spell, edited in lent if edited]
        self.builder.held.update([*edits, self.fid] if edits else ())
        effects = b''.join(ability_effect(spell) for spell, _ in lent)
        for n, (data, tabs, params) in enumerate(e for part in self.parts for e in part.entries()):
            effects += pack_effect(ENTRY_POINT, data, tabs, params[:1] + [(b'EPFB', struct.pack('<H', n))] + params[1:])
        self.builder.writer.add_record('PERK', pack_perk(self.fid, (EDID, '', ''), b'', DATA, 0, effects))
        self.builder.counts['NPC_ given FNV_CombatRules'] = self.builder.writer.patch_records(
            'NPC_', lambda rec: with_perk(rec, self.fid))
