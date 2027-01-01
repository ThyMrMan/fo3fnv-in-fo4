"""FalloutHelpers.esl: fixed ids in the light-plugin range, and the names converted scripts resolve through it.

See: docs/fork/fo4_spikes.md#spike-3-helper-plugin
"""

import struct
from pathlib import Path

import pytest

from fo4_import import cleanroom
from fo4_import import helpers_plugin as H
from fo4_import import helpers_races as HR
from fo4_import.spike.factions import ENEMY
from script_convert import target
from script_convert.constants import (CLEANROOM_HOLDER, CLEANROOM_PLUGIN, FALLOUT4_HELPER_AVS, FALLOUT4_HELPER_CHILD_PIPBOY,
                                      FALLOUT4_HELPER_CHILD_RACE, FALLOUT4_HELPER_GLOBALS, FALLOUT4_HELPER_MESSAGES,
                                      FALLOUT4_HELPER_QUESTS, FALLOUT4_HELPER_RALLIED_FACTION, FALLOUT4_HELPER_ROBOT_FRENZY,
                                      FALLOUT4_HELPER_CREATURE_KEYWORD,
                                      FALLOUT4_HELPER_SAY_TARGET_KEYWORD, FALLOUT4_TRACE_PLUGIN)
from script_convert.helpers_fallout4 import av_function
from record_convert.base.plugin_reader import subrecords, walk

#: Fallout4.esm's addons drawing on HumanChildRace, each overridden to draw on the player's child race too.
CHILD_ADDONS = 16


def test_ids_are_unique_and_fit_a_light_plugin():
    """Every object id is distinct and inside an ESL's 0x800-0xFFF."""
    ids = [*FALLOUT4_HELPER_AVS.values(), *FALLOUT4_HELPER_QUESTS.values(), *FALLOUT4_HELPER_GLOBALS.values()]
    assert len(ids) == len(set(ids))
    assert all(0x800 <= i <= 0xFFF for i in ids)


def test_plugin_is_a_light_master_with_every_record(tmp_path):
    """ESM and ESL flags set; one record per table entry at its fixed id."""
    out = tmp_path / 'FalloutHelpers.esl'
    H.build(out)
    raw = out.read_bytes()
    assert struct.unpack_from('<I', raw, 8)[0] & 0x201 == 0x201
    got = {(r.sig, r.form_id & 0xFFFFFF) for r, _ in walk(raw)}
    assert (b'AVIF', FALLOUT4_HELPER_AVS['Variable01']) in got
    assert (b'QUST', FALLOUT4_HELPER_QUESTS['F3NV_PlayerControls']) in got
    assert (b'GLOB', FALLOUT4_HELPER_GLOBALS['TES4ControlsDisabled']) in got
    assert (b'MESG', FALLOUT4_HELPER_MESSAGES['TES4SpecialPointMessage'][0]) in got
    assert (b'KYWD', FALLOUT4_HELPER_SAY_TARGET_KEYWORD) in got
    assert (b'FACT', FALLOUT4_HELPER_RALLIED_FACTION) in got
    assert {(b'RACE', FALLOUT4_HELPER_CHILD_RACE), (b'ARMA', FALLOUT4_HELPER_CHILD_PIPBOY), (b'ARMO', 0x21B3B)} <= got
    own = {(sig, fid) for sig, fid in got if fid >= 0x800 and sig not in (b'SPEL', b'ENCH')}
    assert len(own) == (len(FALLOUT4_HELPER_AVS) + len(FALLOUT4_HELPER_QUESTS) + len(FALLOUT4_HELPER_GLOBALS)
                        + len(FALLOUT4_HELPER_MESSAGES) + 10 + CHILD_ADDONS)
    assert sum(sig == b'SPEL' for sig, _ in got) == len(HR.GATED_ABILITIES)


def test_a_scripted_fights_two_factions_are_each_others_enemy():
    """F3NV_PlayerFoe's sole relation is Enemy of F3NV_PlayerSide, and the reverse.
    See: docs/fork/fo4_pipeline.md#fight-ends
    """
    made = {struct.unpack_from('<I', rec, 12)[0]: rec for sig, rec in H.records() if sig == 'FACT'}
    (foe, _), (side, _) = H.PLAYER_FIGHT
    for one, other in ((foe, side), (side, foe)):
        xnam = [d for t, d in subrecords(made[H.own_id(one)][24:]) if t == b'XNAM']
        assert xnam == [struct.pack('<IiI', H.own_id(other), 0, ENEMY)]


def test_race_abilities_gate_fo4_only_effects_by_keyword():
    """Each gated race ability runs FO4's script effects only without the creature keyword (its first condition);
    a robot's adds the frenzy, on only with it; Mister Handy's water walking keeps no keyword condition.
    See: docs/fork/fo4_creature_audit.md#race-abilities
    """
    made = {struct.unpack_from('<I', rec, 12)[0]: rec for sig, rec in H.records() if sig == 'SPEL'}
    keyword, frenzy = H.own_id(FALLOUT4_HELPER_CREATURE_KEYWORD), H.own_id(FALLOUT4_HELPER_ROBOT_FRENZY)
    assert len(made) == len(HR.GATED_ABILITIES)
    robots = 0
    for rec in made.values():
        effects = []
        for tag, data in subrecords(rec[24:]):
            if tag == b'EFID':
                effects.append([struct.unpack('<I', data)[0], []])
            elif tag == b'CTDA' and effects:
                effects[-1][1].append((struct.unpack_from('<f', data, 4)[0], struct.unpack_from('<HxxI', data, 8)))
        gated = [conds[0][0] for _, conds in effects if conds and conds[0][1] == (HR.HAS_KEYWORD, keyword)]
        robot = effects[-1][0] == frenzy
        robots += robot
        assert gated[-1:] == [1.0] if robot else set(gated) == {0.0}
    assert robots == sum(HR.GATED_ABILITIES.values())


def test_a_converted_creatures_hit_adds_nothing_of_fallout_4s():
    """Every effect of the eleven races' stings (a ghoul's radiation) first asks that the attacker, the condition's
    Target, lacks the creature keyword.
    See: docs/fork/fo4_creature_audit.md#stings
    """
    keyword = H.own_id(FALLOUT4_HELPER_CREATURE_KEYWORD)
    made = {struct.unpack_from('<I', rec, 12)[0]: rec for sig, rec in H.records() if sig == 'ENCH'}
    assert len(made) == 11 and {0x550AA, 0xDB3B2, 0x550A3} <= set(made)
    for rec in made.values():
        rows = list(subrecords(rec[24:]))
        effects = [i for i, (tag, _) in enumerate(rows) if tag == b'EFID']
        for i in effects:
            tag, data = rows[i + 2]
            assert tag == b'CTDA' and struct.unpack_from('<f', data, 4)[0] == 0.0
            assert struct.unpack_from('<HxxI4xI', data, 8) == (HR.HAS_KEYWORD, keyword, 1)


def test_the_trace_switch_is_an_empty_light_plugin_tracing_names(tmp_path):
    """F3NV_Trace.esl holds no record and no master, so enabling it costs no load-order slot; Tracing() checks
    for that file by name."""
    out = tmp_path / FALLOUT4_TRACE_PLUGIN
    H.build_trace_switch(out)
    raw = out.read_bytes()
    assert struct.unpack_from('<I', raw, 8)[0] & 0x201 == 0x201
    assert not list(walk(raw)) and b'MAST' not in raw
    polyfill = (Path(H.__file__).parents[1] / 'script_convert' / 'static_scripts' / 'fallout4' / 'overrides'
                / 'TES4Polyfill.psc').read_text(encoding='utf-8')
    assert f'Game.IsPluginInstalled("{FALLOUT4_TRACE_PLUGIN}")' in polyfill


@pytest.mark.skipif(cleanroom.checkout() is None, reason='no Cleanroom UI checkout')
def test_cleanroom_uis_holder_is_where_our_constants_say():
    """CRUI_LevelUpHolder.Shared() reads the quest at CLEANROOM_HOLDER in CLEANROOM_PLUGIN, the file the app ticks.
    See: docs/fork/fo4_level_up_plan.md#plugin
    """
    holder = cleanroom.scripts()['CRUI_LevelUpHolder.psc'].read_text(encoding='utf-8')
    assert f'Game.GetFormFromFile(0x{CLEANROOM_HOLDER:X}, "{CLEANROOM_PLUGIN}")' in holder
    assert cleanroom.PLUGIN_FILES == (CLEANROOM_PLUGIN,)


def test_the_helpers_command_copies_cleanroom_beside_the_helpers(tmp_path, monkeypatch):
    """`helpers_plugin --out <dir>/FalloutHelpers.esl` also copies Cleanroom UI's built CleanroomUI.esl to <dir>."""
    built = tmp_path / 'crui'
    built.mkdir()
    (built / CLEANROOM_PLUGIN).write_bytes(b'TES4')
    monkeypatch.setattr(cleanroom, 'build', lambda: built)
    monkeypatch.setattr(H, 'build', lambda out: 0)
    out = tmp_path / 'out'
    monkeypatch.setattr('sys.argv', ['helpers_plugin', '--out', str(out / H.FALLOUT4_HELPER_PLUGIN)])
    H.main()
    assert (out / CLEANROOM_PLUGIN).read_bytes() == b'TES4'


def test_actor_values_resolve_in_any_case_and_by_skyrim_alias():
    """variable01 and Smithing find the helper records; Health stays Fallout4.esm's."""
    assert H.actor_value_form('variable01', 2) == 0x02000800
    assert H.actor_value_form('Smithing', 2) == 2 << 24 | FALLOUT4_HELPER_AVS['Repair']
    assert H.actor_value_form('Health', 2) == 0x2D4
    assert H.actor_value_form('NoSuchValue', 2) is None


def test_fallout4_target_keeps_fallout_skill_names(monkeypatch):
    """Only on Fallout 4, an FO3/FNV skill resolves to the helper plugin's own name."""
    monkeypatch.setenv(target.TARGET_ENV, target.FALLOUT4)
    assert target.fallout4_av_name('energyweapons') == 'EnergyWeapons'
    assert target.fallout4_av_name('Health') is None
    monkeypatch.setenv(target.TARGET_ENV, target.SKYRIM)
    assert target.fallout4_av_name('energyweapons') is None


def test_av_function_reads_helper_values_from_the_helper_plugin():
    """Generated AV(): helper plugin by default, Fallout4.esm for vanilla."""
    text = '\n'.join(av_function())
    assert f'String file = "{H.FALLOUT4_HELPER_PLUGIN}"' in text
    assert 'asName == "variable01"' in text and 'file = "Fallout4.esm"' in text
