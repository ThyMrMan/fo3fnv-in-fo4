"""FO3/FNV's lockpicking, hacking and pickpocketing on Fallout 4 (fo4_import.spike.lock_rules and F3NV.dll's locks.cpp).

See: docs/reference/fallout_lock_hack_pickpocket.md#ours
"""

import re
import struct
from pathlib import Path
from types import SimpleNamespace

from fo4_import.base.vmad import read_entry
from fo4_import.helpers_plugin import actor_value_form
from fo4_import.spike import conditions as C
from fo4_import.spike import lock_rules as L
from fo4_import.spike.perks import effect_blocks
from record_convert.base.plugin_reader import subrecords

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS, RUNTIME = ROOT / 'script_convert' / 'static_scripts' / 'fallout4', ROOT / 'fo4_runtime' / 'fo4_condition'
HOOKS, PLUGIN, BUILD = ((RUNTIME / name).read_text() for name in ('locks.cpp', 'plugin.cpp', 'build.bat'))
HELPER, ENTRY, QUEST = 1, 6, 0x01000800
XP = {f'{prefix}{level}': float(20 + 10 * i) for prefix in ('iXPRewardPickLock', 'iXPRewardHackComputer')
      for i, level in enumerate(L.LEVELS)}
SETTINGS = {**XP, 'fLockpickBonusHealth': 0.01, 'fLockSkillBase': 10.0}


def _psc(name: str) -> str:
    """Static script `name`'s source."""
    return (SCRIPTS / f'{name}.psc').read_text()


def _forced() -> tuple:
    """(builder, the Force Lock effect's blocks, its VMAD data) of one build."""
    builder = SimpleNamespace(combat=SimpleNamespace(settings=SETTINGS), scripts=SimpleNamespace(used=[]),
                              writer=SimpleNamespace(derive_formid=lambda site, key: QUEST))
    effect, vmad = L.force_lock(builder, ENTRY, HELPER)
    return builder, effect_blocks(subrecords(effect)), dict(subrecords(vmad))[b'VMAD']


def _conditions(packed: bytes) -> list:
    """[(op, value, function index, parameter, run on, reference)] of packed CTDAs."""
    return [(d[0], struct.unpack_from('<f', d, 4)[0], struct.unpack_from('<H', d, 8)[0],
             *struct.unpack_from('<I4xII', d, 12)) for _, d in subrecords(packed)]


def _may_force(skill: float, level: int) -> bool:
    """Whether the choice's level and skill conditions pass, an OR group holding when any of its tests does."""
    tab, groups, group = _forced()[1][0][1][1], [], []
    for op, value, function, *_ in _conditions(tab):
        if function in (C.FO4.index('GetLockLevel'), C.FO4.index('GetValue')):
            held = level if function == C.FO4.index('GetLockLevel') else skill
            group.append(held <= value if op & 0xE0 == L.AT_MOST else held >= value)
            if not op & L.OR:
                groups, group = groups + [any(group)], []
    return all(groups)


def test_a_pin_lasts_longer_with_lockpick_in_fnv_only_and_fo3_charges_a_hack():
    """Fallout 3: no pin bonus, though the settings layer has FNV's, and karma for hacking; both, the XP by level."""
    forms, fnv = L.lock_rules(SETTINGS, 'falloutnv', HELPER)
    _, fo3 = L.lock_rules(SETTINGS, 'fallout3', HELPER)
    assert forms == {f'{s}Skill': actor_value_form(s, HELPER) for s in ('Lockpick', 'Science', 'Sneak')}
    assert (fnv['PinBonus'], fnv['HackKarma']) == (('float', 0.01), ('bool', False))
    assert (fo3['PinBonus'], fo3['HackKarma']) == (('float', 0.0), ('bool', True))
    assert fnv['PickLockXP'] == fo3['HackXP'] == ('floats', [20.0, 30.0, 40.0, 50.0, 60.0])


def test_every_rule_reaches_the_native_through_the_new_game_script():
    """F3NV_NewGame declares each property lock_rules sets and hands them to F3NV_Locks.SetRules."""
    script, (forms, values) = _psc('F3NV_NewGame'), L.lock_rules(SETTINGS, 'falloutnv', HELPER)
    call = re.search(r'F3NV_Locks\.SetRules\(([^)]*)\)', script)[1].split(', ')
    assert set(call) == {*forms, *values} and all(re.search(rf'Property {name}\b', script) for name in call)
    version = re.search(r'F4SEPluginVersionData::kVersion,\s+(\d+),', PLUGIN)[1]
    assert 'GetPluginVersion("F3NV") >= 16' in script and int(version) >= 16


def test_force_lock_is_a_choice_on_a_lock_the_player_could_pick():
    """Vanilla's activate choice shape; a bobby pin held; locked, not broken, no terminal, the level's skill."""
    builder, ((data, tabs, params),), _ = _forced()
    assert data == bytes([14, 9, 2]) and dict(params)[b'EPF2'] == b'Force Lock\0'
    assert struct.unpack('<H', dict(params)[b'EPFB'])[0] == ENTRY and builder.scripts.used == [L.FORCE_SCRIPT]
    (owner,) = _conditions(tabs[0])
    assert owner[1:4] == (1.0, C.FO4.index('GetItemCount'), L.BOBBY_PIN)
    plain = {(c[2], c[3]): c[1] for c in _conditions(tabs[1])[:3]}
    assert plain == {(C.FO4.index('GetLocked'), 0): 1.0, (C.FO4.index('GetIsLockBroken'), 0): 0.0,
                     (C.FO4.index('HasKeyword'), L.TERMINAL_KEYWORD): 0.0}
    skills = [c for c in _conditions(tabs[1]) if c[2] == C.FO4.index('GetValue')]
    assert len(skills) == 4 and all(c[3:] == (actor_value_form('Lockpick', HELPER), 2, 0x14) for c in skills)


def test_force_lock_shows_at_the_levels_skill_and_never_on_a_key_lock():
    """An odd level (40) counts as the next tier; 255 never passes."""
    assert [_may_force(skill, level) for skill, level in ((0, 0), (24, 25), (25, 25), (49, 40), (50, 40), (74, 75),
                                                          (75, 75), (99, 100), (100, 100), (100, 255))] == [
        True, False, True, False, True, False, True, False, True, False]


def test_the_force_lock_fragment_is_bound_with_its_rules():
    """The VMAD: no plain script, F3NV_ForceLock with the skill, the standings quest, the base, XP and text."""
    _, _, vmad = _forced()
    assert struct.unpack_from('<HHH', vmad)[2] == 0
    (name, objects, _), end = read_entry(vmad, 7)
    assert name == L.FORCE_SCRIPT and objects == {'Lockpick': actor_value_form('Lockpick', HELPER), 'Standings': QUEST}
    count, entry = struct.unpack_from('<HI', vmad, end)
    assert (count, entry) == (1, ENTRY) and vmad.endswith(L.FORCE_FRAGMENT.encode())
    assert f'Function {L.FORCE_FRAGMENT}(ObjectReference akTargetRef, Actor akActor)' in _psc(L.FORCE_SCRIPT)


def test_the_plugins_natives_are_the_scripts():
    """locks.cpp is built, installed and registers each native F3NV_Locks and F3NV_Theft.Wronged declare."""
    assert ' locks.cpp ' in BUILD and 'HookLocks()' in PLUGIN and 'RegisterLocks(vm)' in PLUGIN
    declared = re.findall(r'^(?:\w+ )?Function (\w+)\(.*Global Native', _psc('F3NV_Locks'), re.M)
    registered = re.findall(r'"(\w+)", LOCKS_SCRIPT', HOOKS)
    assert sorted(declared) == sorted(registered) == ['Break', 'Caught', 'SetRules']
    assert '"Wronged", THEFT_SCRIPT' in HOOKS and 'Form Function Wronged() Global Native' in _psc('F3NV_Theft')


def test_the_sweet_spot_is_the_source_menus_share_of_half_a_turn():
    """400, 200, 100, 50 and 25 of a 16:9 menu's 1646.67 units: 43.7 down to 2.7 degrees; skill is not in it."""
    units = [float(n.rstrip('f')) for n in re.search(r'SWEET_UNITS\[LEVELS\] = \{([^}]*)\}', HOOKS)[1].split(', ')]
    scale = re.search(r'DEGREES_PER_UNIT = ([^;]*);', HOOKS)[1]
    assert scale == '180.0f / (1280.0f * 4.0f / 3.0f - 60.0f)'
    assert [round(u * 180 / (1280 * 4 / 3 - 60), 1) for u in units] == [43.7, 21.9, 10.9, 5.5, 2.7]
    assert 'lockpick' not in re.search(r'float SweetSpotOf\(.*?^\}', HOOKS, re.M | re.S)[0]


def test_each_wronged_one_costs_the_theft_karma_unless_evil():
    """The standings charge KarmaTheft per wronged owner or person, as a lock, terminal or container menu closes."""
    rules, player = _psc('F3NV_FalloutStandings'), _psc('F3NV_FalloutStandingsPlayer')
    body = re.search(r'^Function ChargeWronged\(\).*?^EndFunction', rules, re.M | re.S)[0]
    assert body.count('ModKarma(KarmaTheft)') == 1 and 'Theft(wronged)' in body and 'VERY_EVIL' in body
    assert all(f'RegisterForMenuOpenCloseEvent("{m}")' in player for m in ('LockpickingMenu', 'TerminalMenu'))
    assert 'ChargeWronged()' in player
