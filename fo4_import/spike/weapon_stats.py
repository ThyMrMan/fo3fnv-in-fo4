"""FNV stat entry points that test a weapon, as abilities on the holder's own actor values.

Two FNV entry points test the weapon of a hit or a swing, which an ability
has no tab for. A Damage Threshold bonus against weapon skills (Stonewall,
Hit the Deck) is one helper actor value per skill, which F3NV.dll adds to
the target's DT when the hit's weapon carries that skill's keyword. An
attack speed bonus is WeaponSpeedMult while its holder's equipped weapon
passes the test.

See: docs/fork/fo4_pipeline.md#dt-bonuses
See: docs/fork/fo4_perks.md#attack-speed
"""

from fo4_import.helpers_plugin import actor_value_form
from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike.type_tests import SKILL, skill_keyword
from script_convert.constants import FALLOUT4_HELPER_AVS

#: FNV entry points: attack speed, a target's Damage Threshold.
ATTACK_SPEED, ADD_DT = 43, 56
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
    if len(others) == 1 and ep == ATTACK_SPEED:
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


def _joined(owner: dict, weapon: dict) -> dict:
    """`owner` conditions and, ANDed, the `weapon` tab's, which its holder is asked."""
    first = list(owner.values())
    if first:
        last = bytearray.fromhex(first[-1])
        last[0] &= ~OR
        first[-1] = last.hex()
    return {f'Condition[{j}].Raw': raw for j, raw in enumerate([*first, *weapon.values()])}


def bonus_values(builder, helper_index: int) -> dict:
    """{property: (kind, value)} F3NV_NewGame hands F3NV_Damage.SetBonuses: the source game's weapon skill keywords
    and, beside each, the helper actor value of the DT bonus against it."""
    skills = [(n, label) for n, label in enumerate(C.FNV_AV_NAMES)
              if DT_PREFIX + label.replace(' ', '') in FALLOUT4_HELPER_AVS]
    return {'BonusWeapons': ('objects', [builder.type_keywords.keyword(skill_keyword(n)) for n, _ in skills]),
            'BonusThresholds': ('objects', [actor_value_form(DT_PREFIX + label.replace(' ', ''), helper_index)
                                            for _, label in skills])}
