"""FO3/FNV's lockpicking, hacking and pickpocketing on Fallout 4, beside the locks a script holds (spike.locks).

- lock_rules: what F3NV_NewGame hands the F3NV plugin, which runs Fallout 4's minigames by the source's rules.
- force_lock: the skill gates perk's Force Lock choice on a lock the player may pick, run by F3NV_ForceLock.

See: docs/reference/fallout_lock_hack_pickpocket.md#ours
"""

import struct

from fo4_import.base.vmad import terminal_fragments
from fo4_import.helpers_plugin import actor_value_form
from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike.perks import AT_LEAST, CHOICE_PARAM, ENTRY_POINT, FO4_ACTIVATE, GATE_SKILLS, pack_effect
from fo4_import.spike.standings import quest_id
from record_convert.base.writer import pack_subrecord

#: The lock and terminal levels, as the XP settings name them, lowest first (25 levels apart).
LEVELS = ('VeryEasy', 'Easy', 'Average', 'Hard', 'VeryHard')
#: The Force Lock script, its one fragment, its label and the source games' sLockBroken (no GMST holds it).
FORCE_SCRIPT, FORCE_FRAGMENT = 'F3NV_ForceLock', 'Fragment_Entry_00'
FORCE_LABEL, BROKEN_TEXT = 'Force Lock', 'The lock has been broken.'
#: Entry point function Add Activate Choice and the Activate entry's tabs (owner, target), as vanilla's Cannibal.
ADD_CHOICE, ACTIVATE_TABS = 9, 2
#: Fallout4.esm's BobbyPin, which the lock menu needs too, and the keyword every terminal has (no door or container).
BOBBY_PIN, TERMINAL_KEYWORD = 0xA, 0xA56D7
#: CTDA: equal, less or equal, "or the next"; run on a reference, the player.
EQUAL, AT_MOST, OR, ON_REFERENCE, PLAYER_REF = 0x00, 0xA0, 0x01, 2, 0x14


def level_xp(settings: dict, prefix: str) -> list:
    """The source's XP setting `prefix` of each of LEVELS."""
    return [float(settings.get(f'{prefix}{level}', 0.0)) for level in LEVELS]


def lock_rules(settings: dict, game: str, helper_index: int) -> tuple:
    """({property: FormID}, {property: (kind, value)}) F3NV_NewGame hands F3NV_Locks.SetRules: the skills, the XP by
    level, FNV's pin seconds per point of Lockpick (Fallout 3 has none) and FO3's karma for hacking an owned terminal."""
    vegas = game == 'falloutnv'
    forms = {f'{skill}Skill': actor_value_form(skill, helper_index) for skill in ('Lockpick', 'Science', 'Sneak')}
    return forms, {'PinBonus': ('float', float(settings.get('fLockpickBonusHealth', 0.0)) if vegas else 0.0),
                   'HackKarma': ('bool', not vegas),
                   'PickLockXP': ('floats', level_xp(settings, 'iXPRewardPickLock')),
                   'HackXP': ('floats', level_xp(settings, 'iXPRewardHackComputer'))}


def choice_tabs(helper_index: int) -> dict:
    """{tab: conditions} of the Force Lock choice: the owner holds a bobby pin; the target is locked and not broken, is
    no terminal, opens to a pick, and its level's skill the player has."""
    skill, player = actor_value_form('Lockpick', helper_index), {'run_on': ON_REFERENCE, 'ref': PLAYER_REF}
    target = _test(EQUAL, 1.0, 'GetLocked') + _test(EQUAL, 0.0, 'GetIsLockBroken')
    target += _test(EQUAL, 0.0, 'HasKeyword', TERMINAL_KEYWORD) + _test(AT_MOST, 100.0, 'GetLockLevel')
    for below, needed in zip((0.0, 25.0, *GATE_SKILLS[:2]), (25.0, *GATE_SKILLS)):
        target += _test(AT_MOST | OR, below, 'GetLockLevel') + _test(AT_LEAST, needed, 'GetValue', skill, **player)
    return {0: _test(AT_LEAST, 1.0, 'GetItemCount', BOBBY_PIN), 1: target}


def _test(op: int, value: float, function: str, *params, **where) -> bytes:
    """One FO4 condition: `function`(`params`) compared with `value`."""
    return R.pack_ctda(op, value, C.FO4.index(function), *params, **where)


def force_values(settings: dict) -> dict:
    """{property: (kind, value)} of FORCE_SCRIPT that `settings` give."""
    return {'SkillBase': ('float', float(settings.get('fLockSkillBase', 10.0))),
            'XP': ('floats', level_xp(settings, 'iXPRewardPickLock'))}


def force_lock(builder, entry: int, helper_index: int) -> tuple:
    """(the perk effect, its perk's VMAD) of the Force Lock choice, entry id `entry`; its script joins the build.
    See: docs/reference/fallout_lock_hack_pickpocket.md#force-lock
    """
    params = [(b'EPFT', bytes([CHOICE_PARAM])), (b'EPFB', struct.pack('<H', entry)),
              (b'EPF2', FORCE_LABEL.encode() + b'\0'), (b'EPF3', struct.pack('<H', 0))]
    effect = pack_effect(ENTRY_POINT, bytes([FO4_ACTIVATE, ADD_CHOICE, ACTIVATE_TABS]), choice_tabs(helper_index), params)
    forms = {'Lockpick': actor_value_form('Lockpick', helper_index), 'Standings': quest_id(builder)}
    values = {**force_values(builder.combat.settings), 'BrokenText': ('string', BROKEN_TEXT)}
    builder.scripts.used.append(FORCE_SCRIPT)
    return effect, pack_subrecord('VMAD', terminal_fragments(FORCE_SCRIPT, [(entry, FORCE_FRAGMENT)], forms, (), values))
