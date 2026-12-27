"""A mod's game settings on the rule records the game build made from them (spike.setting_edits and its callers).

See: docs/fork/fo4_plugin_layout.md#mod-settings
"""

from collections import Counter
from types import SimpleNamespace

import pytest

from fo4_import.pipeline import export_index
from fo4_import.spike import combat_feel, combat_perk, derived_stats, hardcore, new_game, radiation_sickness, standings
from fo4_import.spike import setting_edits as S
from fo4_import.spike.combat_styles import fnv_settings


def _export(folder, masters: tuple, **gmsts) -> None:
    """An export at `folder` with a header naming `masters` and game settings `gmsts`."""
    folder.mkdir()
    lines = ['---RECORD_BEGIN---', 'Signature=TES4', *(f'Master[{i}]={m}' for i, m in enumerate(masters)),
             f'MasterCount={len(masters)}', '---RECORD_END---']
    (folder / '_HEADER.txt').write_text('\n'.join(lines), encoding='utf-8')
    text = ''.join(f'---RECORD_BEGIN---\nSignature=GMST\nFormID={n:08X}\nEditorID={name}\nRecordFlags=0\n'
                   f'DATA.Value={value}\n---RECORD_END---\n\n' for n, (name, value) in enumerate(gmsts.items(), 0x800))
    (folder / 'GMST.txt').write_text(text, encoding='utf-8')


@pytest.fixture
def chain(tmp_path, monkeypatch):
    """FalloutNV.esm, a DLC on it and a mod on both, each with its settings; the mod's export folder."""
    folders = {name: tmp_path / name for name in ('FalloutNV.esm', 'Dlc.esm', 'Mod.esp')}
    _export(folders['FalloutNV.esm'], (), fHCDehydrationRate=10, iXPBumpBase=150, fMinDamMultiplier=0.2)
    _export(folders['Dlc.esm'], ('FalloutNV.esm',), iXPBumpBase=175)
    _export(folders['Mod.esp'], ('FalloutNV.esm', 'Dlc.esm'), fHCDehydrationRate=5, iXPBumpBase=200, fMinDamMultiplier=0.2)
    masters = {str(folders['Dlc.esm']): (str(folders['FalloutNV.esm']),),
               str(folders['Mod.esp']): (str(folders['FalloutNV.esm']), str(folders['Dlc.esm']))}
    monkeypatch.setattr(S, 'export_masters', lambda folder: masters.get(folder, ()))
    monkeypatch.setattr(S, 'game_of', lambda folder: 'falloutnv')
    return folders['Mod.esp']


def _builder(settings: dict, masters: dict, built=('FalloutNV.esm',)) -> SimpleNamespace:
    """A builder whose plugin has `settings` over its masters' `masters`."""
    return SimpleNamespace(built=built, held=set(), counts=Counter(),
                           combat=SimpleNamespace(settings=settings, master_settings=masters))


def test_the_masters_settings_are_the_last_masters_else_the_exes(chain):
    """The DLC's bonus over the game's; a setting no master has is the exe's; the rest stay as they are."""
    _export(chain.parent / 'Other', (), fHCDehydrationRate=1)
    ours = {'fHCDehydrationRate': 5.0, 'iXPBumpBase': 200.0, 'fMinDamMultiplier': 0.2, 'fOther': 3.0}
    assert S.master_settings(chain, ours) == {'fHCDehydrationRate': 10.0, 'iXPBumpBase': 175.0,
                                              'fMinDamMultiplier': 0.2, 'fOther': 3.0}


def test_only_values_the_mod_changes_count_and_none_in_the_game_build():
    """A setting the mod repeats changes nothing; without masters nothing is an edit."""
    made = lambda settings: {'rate': 100 / settings['a'], 'same': settings['b']}
    assert S.changed(_builder({'a': 5, 'b': 1}, {'a': 10, 'b': 1}), made) == {'rate'}
    assert S.changed(_builder({'a': 5, 'b': 1}, {}, built=()), made) == set()


def test_the_game_settings_a_mod_changes_are_its_edits(monkeypatch):
    """Of the Fallout 4 settings written, those from the mod's changed one are held; the others are not."""
    base = fnv_settings(export_index.Path('missing_export'))
    builder = _builder({**base, 'iXPBumpBase': 200.0}, base)
    builder.fo4, made = b'', {}
    builder.writer = SimpleNamespace(derive_formid=lambda site, edid: made.setdefault(edid, 0x800 + len(made)),
                                     add_record=lambda *_: None)
    monkeypatch.setattr(combat_feel, 'plugin_walk', lambda *_: ())
    monkeypatch.setattr(combat_feel, 'semi_auto_wait', lambda _: {})
    combat_feel.write_settings(builder, builder.combat.settings)
    assert len(made) > 50 and builder.held == {made['iXPBumpBase']}


@pytest.mark.parametrize('rate, stage, edited', [(5.0, False, True), (10.0, True, True), (10.0, False, False)])
def test_a_mod_edits_the_hardcore_quest_by_a_rate_or_a_stage(monkeypatch, rate, stage, edited):
    """JSawyer's halved thirst or a stage record of its own; neither leaves the master's quest alone."""
    mode = hardcore.Hardcore.__new__(hardcore.Hardcore)
    mode.builder, mode.export_dir = _builder({'fHCDehydrationRate': rate}, {'fHCDehydrationRate': 10.0}), 'mod'
    monkeypatch.setattr(hardcore, 'own_records', lambda folder, sig: ({'FormID': '1'},) if stage and sig == 'DEHY' else ())
    assert mode._edited() is edited


@pytest.mark.parametrize('mult, held', [(10.0, {0x01000900, 0x01000901}), (20.0, set())])
def test_the_players_ability_and_health_gap_follow_the_mods_settings(monkeypatch, mult, held):
    """The offset term is on the ability, the Endurance term a game setting: both move or a new character's Health is
    wrong."""
    base = {'fAVDHealthEnduranceOffset': -5.0, 'fAVDHealthEnduranceMult': 20.0}

    class Rules:
        """PlayerRules' health from the settings alone."""

        def __init__(self, builder, export_dir, settings):
            """Keep the offset term."""
            self.gap = settings['fAVDHealthEnduranceOffset'] * settings['fAVDHealthEnduranceMult']

        def values(self) -> dict:
            """The one value."""
            return {0x2D4: self.gap}

        def health(self) -> float:
            """The same."""
            return self.gap

        def write(self) -> int:
            """The ability."""
            return 0x01000900
    monkeypatch.setattr(new_game, 'PlayerRules', Rules)
    monkeypatch.setattr(new_game, 'own_records', lambda *_: ())
    builder = _builder({**base, 'fAVDHealthEnduranceMult': mult}, base)
    builder.writer = SimpleNamespace(from_master=lambda site, key: 0x01000901)
    builder.scripts = SimpleNamespace(global_=lambda name, kind, value: 0x01000901)
    new_game.player_edits(builder, 'mod')
    assert builder.held == held


@pytest.mark.parametrize('stats, sickness, held', [(True, False, {0x900, 0x902}), (False, True, {0x901, 0x902}), (False, False, set())])
def test_the_rules_perk_and_the_ability_a_mod_changes_are_its_edits(stats, sickness, held):
    """JSawyer's armor speed penalties and radiation stages: the changed ability and the perk lending it are held."""
    abilities = [SimpleNamespace(ability=lambda n=n: n, edited=lambda on=on: on) for n, on in ((0x900, stats), (0x901, sickness))]
    builder = _builder({}, {})
    builder.writer = SimpleNamespace(derive_formid=lambda *_: 0x902, add_record=lambda *_: None, patch_records=lambda *_: 0)
    combat_perk.CombatPerk(builder, (), tuple(abilities)).write()
    assert builder.held == held


@pytest.mark.parametrize('own, edited', [({'RADS': [{'FormID': '1'}]}, True), ({'SPEL': [{'FormID': '00000A01'}]}, True),
                                         ({'SPEL': [{'FormID': '00000B01'}]}, False)])
def test_a_stage_record_or_its_spell_edits_radiation_sickness(monkeypatch, own, edited):
    """Another spell does not."""
    monkeypatch.setattr(radiation_sickness, 'own_records', lambda folder, sig: own.get(sig, ()))
    sickness = radiation_sickness.RadiationSickness.__new__(radiation_sickness.RadiationSickness)
    sickness.builder, sickness.stages = SimpleNamespace(built=['FalloutNV.esm'], export_dir='mod'), [(200, 0xA01), (400, 0xA02)]
    assert sickness.edited() is edited


@pytest.mark.parametrize('name, value, edited', [('fKarmaModKillingEvilActor', 5.0, True), ('iCoolDownTimerSetting', 9, True),
                                                 ('fDOFDistanceMult', 2.0, False)])
def test_a_changed_karma_amount_or_crime_time_edits_the_standings_quest(name, value, edited):
    """YUP's 5 karma for killing an evil actor; a camera setting does not."""
    base = fnv_settings(export_index.Path('missing_export'))
    rules = standings.Standings.__new__(standings.Standings)
    rules.game = 'falloutnv'
    assert bool(S.changed(_builder({**base, name: value}, base), rules._numbers)) is edited


def test_the_first_levels_xp_is_carried_only_when_changed():
    """200 is Fallout 4's own; JSawyer has 275."""
    base = fnv_settings(export_index.Path('missing_export'))
    assert 'iXPBase' not in combat_feel.fo4_settings(base)
    assert combat_feel.fo4_settings({**base, 'iXPBase': 275.0})['iXPBase'] == 275


@pytest.mark.parametrize('name, edited', [('fMoveHeavyArmorPenalty', True), ('fDOFDistanceMult', False)])
def test_only_a_setting_derived_stats_read_edits_them(name, edited):
    """An armor speed penalty does, a camera setting does not."""
    stats = derived_stats.SourceStats.__new__(derived_stats.SourceStats)
    stats.builder = _builder({name: 1.0}, {name: 2.0})
    assert stats.edited() is edited
