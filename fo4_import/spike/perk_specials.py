"""FNV perk entry points without a one-to-one FO4 entry point: Mysterious Stranger, Meltdown, knockdowns, weight
perks (Pack Rat, Heavyweight) and Boone's Spotter.

Each converts to Fallout 4's native mechanism:
- Mysterious Stranger (28): ability running F3NV_GrantPerk to add FO4's MysteriousStranger01 (0x4C929).
- Knockdown chance (52: Super Slam, And Stay Back, Elijah's Last Words): Apply Combat Hit Spell (51) casting
  FNV_UnarmedTakedown gated by GetRandomPercent < chance * 100 and FNV's original tabs.
- Meltdown (46): Apply Combat Hit Spell (51) on Energy Weapons casting a 1 s F3NV_Meltdown spell that triggers
  MinePlasmaExplosion (0007078C) when the hit kills the target.
- Pack Rat (55, items <= 2.0 lb x0.5) and Heavyweight (73, weapons >= 10.0 lb x0.5): ability running F3NV_WeightMod
  for F3NV.dll's PlayerCharacter::AdjustItemWeight hook.
- Spotter (70): ability carrying FO4's scriptless DetectLifeCloakHostileEffect (0x22517D) while GetInIronSights == 1.

See: docs/fork/fo4_perks.md#activate
"""

import struct

from fo4_import.base.vmad import object_scripts
from fo4_import.base.writer import pack_fo4_record
from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike.consumable_effects import effect_pair
from fo4_import.spike.say_topics import conditions_of
from fo4_import.spike.type_tests import FORM_KEY, skill_keyword
from fo4_import.spike.unarmed_moves import (
    HIT_SPELL, HIT_TABS, SELECT_SPELL, SPELL_PARAM, STAGGER, WEAPON_TAB, takedown_spell)
from record_convert.base.plugin_reader import subrecords, walk
from record_convert.base.writer import pack_string_subrecord, pack_subrecord

#: FNV entry points implemented here as perk abilities (Mysterious Stranger, Pack Rat, Spotter, Heavyweight).
MYSTERIOUS_STRANGER, PACK_RAT, SPOTTER, HEAVYWEIGHT = 28, 55, 70, 73
ABILITY_ENTRIES = frozenset({MYSTERIOUS_STRANGER, PACK_RAT, SPOTTER, HEAVYWEIGHT})
#: FNV entry points implemented here as Apply Combat Hit Spell (Meltdown, knockdown chance).
MELTDOWN, KNOCKDOWN = 46, 52
HIT_ENTRIES = frozenset({MELTDOWN, KNOCKDOWN})

#: Vanilla Fallout4.esm forms: MysteriousStranger01, DetectLifeCloakHostileEffect, fallback PlasmaGrenadeExplosion.
FO4_MYSTERIOUS_STRANGER, FO4_DETECT_HOSTILE, FO4_PLASMA_EXPL = 0x0004C929, 0x0022517D, 0x00017159
#: FNV DOBJ[0x18] explosion for Meltdown (MinePlasmaExplosion).
FNV_MELTDOWN_EXPL = 0x0007078C
#: Static scripts used by these special perks.
GRANT_SCRIPT, WEIGHT_SCRIPT, MELTDOWN_SCRIPT = 'F3NV_GrantPerk', 'F3NV_WeightMod', 'F3NV_Meltdown'
#: CTDA operators: equal, less-than.
EQUAL, LESS = 0x00, 0x80
#: FO4 MGEF delivery (Self, Contact) and casting type (Fire and Forget, Constant Effect).
SELF, CONTACT, FIRE_AND_FORGET, CONSTANT = 0, 1, 0, 2
#: Pack Rat and Heavyweight thresholds (FalloutNV.exe fPackRatWeight 2.0, Heavyweight 10.0) and Spotter range.
PACK_RAT_MAX, HEAVYWEIGHT_MIN, SPOTTER_RANGE = 2.0, 10.0, 150.0


def special_ability(perks, rec: dict, key: str, off: bytes, owner: str) -> 'int | None':
    """Write the FO4 ability spell for special entry point 28, 55, 70 or 73; None if its conditions fail."""
    ep = int(rec[f'{key}.EntryPoint'])
    raws = _owner_raws(rec, key)
    conds = conditions_of(raws, perks.forms, perks.script_vars) if raws else b''
    if conds is None:
        perks.builder.counts['perk effect left out (special ability: condition)'] += 1
        return None
    if ep == SPOTTER:
        sight = R.pack_ctda(EQUAL, 1.0, C.FO4.index('GetInIronSights'), 0)
        body = effect_pair(FO4_DETECT_HOSTILE, SPOTTER_RANGE, 0, 0) + off + conds + sight
        return _write_ability(perks, owner, body)
    effect = _scripted_ability_effect(perks, ep, rec, key, owner)
    body = effect_pair(effect, 0.0, 0, 0) + off + conds
    return _write_ability(perks, owner, body)


def special_entry(perks, rec: dict, key: str, tabs_fn) -> 'tuple | None':
    """(DATA, tabs, params) for Meltdown (46) or knockdown chance (52) on FO4 Apply Combat Hit Spell (51)."""
    ep = int(rec[f'{key}.EntryPoint'])
    if ep == MELTDOWN:
        return _meltdown_entry(perks)
    chance = _float_value(rec, key)
    if chance <= 0.0:
        perks.builder.counts['perk effect left out (knockdown: zero chance)'] += 1
        return None
    tabs = _convert_tabs(perks, ep, tabs_fn(rec, key))
    if tabs is None:
        return None
    roll = R.pack_ctda(LESS, chance * 100.0, C.FO4.index('GetRandomPercent'), 0)
    tabs[0] = roll + tabs.get(0, b'')
    spell = takedown_spell(perks.builder)
    return (bytes([HIT_SPELL, SELECT_SPELL, HIT_TABS]), tabs,
            [(b'EPFT', bytes([SPELL_PARAM])), (b'EPFD', struct.pack('<I', spell))])


def _owner_raws(rec: dict, key: str) -> dict:
    """Owner-tab (RunOn == 0) raw conditions of FNV perk effect `key`."""
    k = 0
    while f'{key}.Tab[{k}].RunOn' in rec:
        if int(rec[f'{key}.Tab[{k}].RunOn']) == 0:
            out, j = {}, 0
            while f'{key}.Tab[{k}].Condition[{j}].Raw' in rec:
                out[f'Condition[{j}].Raw'] = rec[f'{key}.Tab[{k}].Condition[{j}].Raw']
                j += 1
            return out
        k += 1
    return {}


def _float_value(rec: dict, key: str) -> float:
    """Unpack the float Value of perk effect `key`; 0.0 when absent."""
    raw = rec.get(f'{key}.Value', '')
    return struct.unpack('<f', bytes.fromhex(raw))[0] if len(raw) == 8 else 0.0


def _scripted_ability_effect(perks, ep: int, rec: dict, key: str, owner: str) -> int:
    """Constant MGEF carrying the static script for Mysterious Stranger, Pack Rat or Heavyweight."""
    scripts = perks.builder.scripts
    if ep == MYSTERIOUS_STRANGER:
        vmad = object_scripts([(GRANT_SCRIPT, {'Granted': FO4_MYSTERIOUS_STRANGER}, {})])
        _use_script(scripts, GRANT_SCRIPT)
        return scripts.effects.vmad_effect(f'FNV_Grant_{owner.split()[0]}', vmad, SELF, CONSTANT)
    mult = 0.5 if ep == PACK_RAT else (_float_value(rec, key) or 0.5)
    values = {
        'MinWeight': ('float', 0.0 if ep == PACK_RAT else HEAVYWEIGHT_MIN),
        'MaxWeight': ('float', PACK_RAT_MAX if ep == PACK_RAT else 0.0),
        'Mult': ('float', mult),
        'WeaponsOnly': ('bool', ep == HEAVYWEIGHT),
    }
    vmad = object_scripts([(WEIGHT_SCRIPT, {}, values)])
    _use_script(scripts, WEIGHT_SCRIPT)
    _use_script(scripts, 'F3NV_Combat')
    return scripts.effects.vmad_effect(f'FNV_Weight_{owner.split()[0]}', vmad, SELF, CONSTANT)


def _write_ability(perks, owner: str, body: bytes) -> int:
    """Write a perk special ability SPEL using Perks' template; its FormID."""
    fid = perks.builder.new_id(f'SPEL {owner} special')
    template = perks.vanilla['AbPerkQuickHands'][1]
    edid = f'FNV_{owner.split()[0]}Special{owner.split()[-1]}'
    subs = pack_string_subrecord('EDID', edid) + pack_subrecord('OBND', bytes(12)) + pack_string_subrecord('FULL', '')
    subs += pack_subrecord('ETYP', template[b'ETYP']) + pack_string_subrecord('DESC', '')
    subs += pack_subrecord('SPIT', template[b'SPIT']) + body
    perks.builder.writer.add_record('SPEL', pack_fo4_record('SPEL', fid, 0, subs))
    perks.builder.counts['SPEL (perk special ability)'] += 1
    return fid


def _convert_tabs(perks, ep: int, raw_tabs: dict) -> 'dict | None':
    """Convert FNV perk condition tabs for FO4 Apply Combat Hit Spell (3 tabs); None if any fails."""
    out = {}
    for tab, raws in raw_tabs.items():
        if tab >= HIT_TABS:
            perks.builder.counts['perk effect left out (tab FO4 lacks)'] += 1
            return None
        conds = conditions_of(raws, perks.forms, perks.script_vars, item=tab == WEAPON_TAB)
        if conds is None:
            perks.builder.counts['perk effect left out (condition)'] += 1
            return None
        out[tab] = conds
    return out


def _meltdown_entry(perks) -> tuple:
    """Meltdown (46): Apply Combat Hit Spell on Energy Weapons casting FNV_MeltdownSpell."""
    skill = perks.forms[FORM_KEY].keyword(skill_keyword(C.FNV_AV_NAMES.index('Energy Weapons')))
    weapon = R.pack_ctda(EQUAL, 1.0, C.FO4.index('HasKeyword'), skill)
    spell = _meltdown_spell(perks.builder)
    return (bytes([HIT_SPELL, SELECT_SPELL, HIT_TABS]), {WEAPON_TAB: weapon},
            [(b'EPFT', bytes([SPELL_PARAM])), (b'EPFD', struct.pack('<I', spell))])


def _meltdown_spell(builder) -> int:
    """Write FNV_MeltdownSpell (1 s contact spell running F3NV_Meltdown with MinePlasmaExplosion) once per build."""
    made = getattr(builder, '_meltdown_spell', None)
    if made is not None:
        return made
    destruction = getattr(builder, 'destruction', None)
    blast = (destruction.explosion(FNV_MELTDOWN_EXPL) if destruction else None) or FO4_PLASMA_EXPL
    vmad = object_scripts([(MELTDOWN_SCRIPT, {'Blast': blast}, {})])
    _use_script(builder.scripts, MELTDOWN_SCRIPT)
    effect = builder.scripts.effects.vmad_effect('FNV_MeltdownEffect', vmad, CONTACT, FIRE_AND_FORGET)
    fid = builder.new_id('SPEL FNV meltdown', key='SPEL FNV meltdown')
    shape = next(dict(subrecords(r.body)) for r, _ in walk(builder.fo4, b'SPEL') if r.form_id == STAGGER)
    body = pack_string_subrecord('EDID', 'FNV_MeltdownSpell') + pack_subrecord('OBND', bytes(12))
    body += pack_subrecord('ETYP', shape[b'ETYP']) + pack_string_subrecord('DESC', '')
    body += pack_subrecord('SPIT', shape[b'SPIT']) + effect_pair(effect, 0.0, 0, 1)
    builder.writer.add_record('SPEL', pack_fo4_record('SPEL', fid, 0, body))
    builder._meltdown_spell = fid
    return fid


def _use_script(scripts, name: str) -> None:
    """Add static script `name` to `scripts.used` once."""
    if name not in scripts.used:
        scripts.used.append(name)
