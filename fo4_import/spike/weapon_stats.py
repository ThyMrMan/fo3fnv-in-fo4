"""FNV perk entry points that test a weapon where FO4 asks only the holder.

Two FNV entry points test the weapon of a hit or a swing, which an ability
has no tab for. A Damage Threshold bonus against weapon skills (Stonewall,
Hit the Deck) is one helper actor value per skill, which F3NV.dll adds to
the target's DT when the hit's weapon carries that skill's keyword. A bonus
to attack, reload or equip speed is its actor value while its holder's
equipped weapon passes the test. Three more have an FO4 entry point that tests its owner alone
(owner_tabs): V.A.T.S. hit chance, a throw's speed and an explosion's damage.

See: docs/fork/fo4_pipeline.md#dt-bonuses
See: docs/fork/fo4_perks.md#attack-speed
See: docs/fork/fo4_perks.md#owner-only
"""

import struct

from fo4_import.base.install import source_walk
from fo4_import.helpers_plugin import actor_value_form
from fo4_import.pipeline.export_index import export_records
from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike.say_topics import settled_by
from fo4_import.spike.type_tests import ANIM, ANIM_VALUES, DNAM_ANIM, DNAM_SKILL, SKILL, skill_mark
from fo4_import.spike.weapon_speeds import SPEED_VALUES
from record_convert.base.plugin_reader import first_sub
from script_convert.constants import FALLOUT4_HELPER_AVS

#: FNV entry points: attack speed, a target's Damage Threshold.
ATTACK_SPEED, ADD_DT = 43, 56
#: FNV entry points whose FO4 counterpart asks its owner alone: V.A.T.S. hit chance, a throw's speed, explosion damage.
VATS_HIT, THROW_SPEED, EXPLOSION = 8, 59, 72
#: FNV entry points on the speed of the weapon its holder has equipped.
HELD_SPEEDS = frozenset({ATTACK_SPEED, *SPEED_VALUES})
#: Where a raw FNV condition has its function, and the one asking a holder what GetIsID asks a weapon.
FUNCTION_AT, IS_WEAPON, HAS_EQUIPPED = 8, 'GetIsID', C.FNV.index('GetEquipped')
#: FNV's condition tabs of an entry point: its owner's, its weapon's.
OWNER_TAB, WEAPON_TAB = 0, 1
#: GetWeaponAnimType of a thrown weapon, and the skill of the weapons that explode.
THROWN, EXPLOSIVES = 9, C.FNV_AV_NAMES.index('Explosives')
#: Prefix of the helper actor values holding a DT bonus against one skill's weapons.
DT_PREFIX = 'DT'
#: CTDA's OR-with-next bit; FNV's test of a weapon's form list, FO4's of the list holding an actor's weapon.
OR, IS_IN_LIST, IS_WEAPON_IN_LIST = 0x01, 'IsInList', 'IsWeaponInList'


def split(ep: int, tabs: dict, name: str) -> tuple:
    """(owner conditions {'Condition[j].Raw': raw}, actor values raised, FNV weapon list the holder's weapon must be
    in or 0) of stat entry `ep` (its value `name`) with condition `tabs`; no actor values when a tab cannot be an
    ability's test."""
    owner, others = tabs.get(0, {}), [raws for tab, raws in tabs.items() if tab and raws]
    if not others:
        return owner, [name], 0
    if len(others) == 1 and ep == ADD_DT:
        return owner, [DT_PREFIX + skill for skill in _skills(others[0])], 0
    if len(others) == 1 and ep in HELD_SPEEDS:
        conds = [C.parse(raw) for raw in others[0].values()]
        listed = [c['p1'] for c in conds if c['func'] == IS_IN_LIST and _holds(c)]
        if listed and len(conds) == 1:
            return owner, [name], listed[0]
        return _joined(owner, others[0]), [name] if not any(c['func'] == IS_IN_LIST for c in conds) else [], 0
    return owner, [], 0


def _holds(cond: dict) -> bool:
    """Whether parsed `cond` asks its test to be true."""
    return C.compare(cond, 1.0) and not C.compare(cond, 0.0)


def in_list(fo4_list: int) -> bytes:
    """The condition that the subject's weapon is in FO4 form list `fo4_list`."""
    return R.pack_ctda(0, 1.0, C.FO4.index(IS_WEAPON_IN_LIST), fo4_list)


def _skills(raws: dict) -> list:
    """The skills whose weapons pass `raws` (IsWeaponSkillType == 1, all ORed); [] for any other test."""
    conds = [C.parse(raw) for raw in raws.values()]
    plain = all(c['func'] == SKILL and _holds(c) for c in conds)
    if not plain or not all(c['op_flags'] & OR for c in conds[:-1]):
        return []
    names = [C.FNV_AV_NAMES[c['p1']].replace(' ', '') for c in conds if c['p1'] < len(C.FNV_AV_NAMES)]
    return names if len(names) == len(conds) and all(DT_PREFIX + n in FALLOUT4_HELPER_AVS for n in names) else []


def _of_holder(raw: str) -> str:
    """Weapon condition `raw` as the weapon's holder is asked it: GetIsID is GetEquipped."""
    data = bytearray.fromhex(raw)
    if C.parse(raw)['func'] == IS_WEAPON:
        struct.pack_into('<H', data, FUNCTION_AT, HAS_EQUIPPED)
    return data.hex()


def _joined(owner: dict, weapon: dict) -> dict:
    """`owner` conditions and, ANDed, the `weapon` tab's, which its holder is asked."""
    first = list(owner.values())
    if first:
        last = bytearray.fromhex(first[-1])
        last[0] &= ~OR
        first[-1] = last.hex()
    return {f'Condition[{j}].Raw': raw for j, raw in enumerate([*first, *map(_of_holder, weapon.values())])}


def owner_tabs(ep: int, tabs: dict, builder) -> dict:
    """FNV `tabs` of entry `ep` with its weapon's tests where FO4 can make them: V.A.T.S. hit chance asks them of the
    weapon its owner holds; a throw or explosion, whose weapon nothing tells, drops them when at least half the
    weapons it covers pass. Unchanged otherwise.
    See: docs/fork/fo4_perks.md#owner-only
    """
    weapon = tabs.get(WEAPON_TAB)
    if ep == VATS_HIT and weapon and all(C.parse(raw)['func'] == SKILL for raw in weapon.values()):
        return {**{tab: raws for tab, raws in tabs.items() if tab != WEAPON_TAB},
                OWNER_TAB: _joined(tabs.get(OWNER_TAB, {}), weapon)}
    if ep not in (THROW_SPEED, EXPLOSION) or not any(tabs.values()):
        return tabs
    covered, lists = _covered(ep), _weapon_lists(builder.export_dir)
    passing = [left for left in (_left(tabs, found, lists) for found in covered) if left is not None]
    return passing[0] if passing and 2 * len(passing) >= len(covered) else tabs


def _covered(ep: int) -> list:
    """(FormID, animation type value, skill) of the source weapons FO4's counterpart of `ep` covers: every thrown one,
    or every one of the Explosives skill."""
    out = []
    for rec, _ in source_walk(b'WEAP'):
        dnam = first_sub(rec.body, b'DNAM') or b''
        if len(dnam) < DNAM_SKILL + 4:
            continue
        anim, skill = struct.unpack_from('<I', dnam, DNAM_ANIM)[0], struct.unpack_from('<i', dnam, DNAM_SKILL)[0]
        value = ANIM_VALUES[anim] if anim < len(ANIM_VALUES) else 0
        if (value == THROWN if ep == THROW_SPEED else skill == EXPLOSIVES):
            out.append((rec.form_id, value, skill))
    return out


def _weapon_lists(export_dir) -> dict:
    """{FNV form list FormID: its members' FormIDs}."""
    return {int(r['FormID'], 16): {int(v, 16) for k, v in r.items() if k.startswith('LNAM[')}
            for r in export_records(export_dir, 'FLST')}


def _left(tabs: dict, weapon: tuple, lists: dict) -> 'dict | None':
    """The owner's tests of `tabs` still open once source `weapon` (_covered's) is in use; None when it fails one, or
    another tab's test is not of the weapon."""
    fid, anim, skill = weapon

    def settle(cond: dict, tab: int) -> 'bool | None':
        """FNV's outcome of a weapon test; None for another."""
        known = {ANIM: anim} if tab == OWNER_TAB else {
            SKILL: cond['p1'] == skill, 'GetIsID': cond['p1'] == fid, IS_IN_LIST: fid in lists.get(cond['p1'], ())}
        result = None if cond['op_flags'] & C.USE_GLOBAL else known.get(cond['func'])
        return None if result is None else C.compare(cond, float(result))

    left = {tab: settled_by(tests, lambda cond, at=tab: settle(cond, at)) for tab, tests in tabs.items()}
    failed = any(tests is None or tab != OWNER_TAB and C.raws(tests) for tab, tests in left.items())
    return None if failed else {OWNER_TAB: left.get(OWNER_TAB, {})}


def bonus_values(builder, helper_index: int) -> dict:
    """{property: (kind, value)} F3NV_NewGame hands F3NV_Damage.SetBonuses: the source game's weapon skill keywords
    and, beside each, the helper actor value of the DT bonus against it."""
    skills = [(n, label) for n, label in enumerate(C.FNV_AV_NAMES)
              if DT_PREFIX + label.replace(' ', '') in FALLOUT4_HELPER_AVS]
    return {'BonusWeapons': ('objects', [skill_mark(builder.type_keywords, n) for n, _ in skills]),
            'BonusThresholds': ('objects', [actor_value_form(DT_PREFIX + label.replace(' ', ''), helper_index)
                                            for _, label in skills])}
