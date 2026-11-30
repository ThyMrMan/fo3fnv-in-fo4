"""An add-on's startup scripts wait for the opening's end: which scripts, and what their pass does.

See: docs/fork/fo4_pipeline.md#opening-hold
"""
from pathlib import Path

import pytest

from script_convert import opening_hold as H
from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from script_convert.target import FALLOUT4, TARGET_ENV

SOURCE = 'scn Pack\nshort given\nbegin GameMode\n  if given == 0\n    set given to 1\n  endif\nend\n'


def _rec(fid: str, edid: str, **fields) -> dict:
    """One export record."""
    return {'FormID': fid, 'EditorID': edid, **fields}


def _held(monkeypatch, own: list, masters: list = (), scripts: list = ()) -> frozenset:
    """held_scripts of a plugin whose base game has quest 00000001."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    monkeypatch.setattr(H, 'export_dirs_with_masters', lambda d: ['base', d])
    monkeypatch.setattr(H, 'chain_records', lambda d, by_type, sigs: {'QUST': [*masters, *own]})
    monkeypatch.setattr(H, 'load_records', lambda d, sigs: {'QUST': [_rec('00000001', 'Radio')]})
    return H.held_scripts('dlc', {'QUST': own, 'SCPT': list(scripts)})


def test_startup_scripts_of_an_add_ons_own_quests_are_held(monkeypatch):
    """Held: its own start-enabled quest. Not: the base's quest overridden, one not start enabled, an opening's."""
    quests = [_rec('01000010', 'A', SCRI='01000020', **{'DATA.Flags': '17'}),
              _rec('00000001', 'Radio', SCRI='01000021', **{'DATA.Flags': '1'}),
              _rec('01000012', 'C', SCRI='01000022', **{'DATA.Flags': '16'}),
              _rec('01000013', 'D', SCRI='01000023', **{'DATA.Flags': '1'})]
    scripts = [_rec('01000020', 'AScript', SCTX='scn A\\r\\n; VCG01 in a comment\\r\\n'), _rec('01000021', 'RadioScript'),
               _rec('01000022', 'CScript'), _rec('01000023', 'Start', SCTX='scn D\\r\\n\\tSetStage VCG01 5\\r\\n')]
    assert _held(monkeypatch, quests, scripts=scripts) == {'ascript'}


def test_a_mods_copy_of_a_preorder_packs_script_is_held(monkeypatch):
    """The pack's records are in the base's FormID range; another master's range is numbered by that master."""
    masters = [_rec('00172A1E', 'Pack', SCRI='00172A25', **{'DATA.Flags': '17'}),
               _rec('01000010', 'Other', SCRI='01000020', **{'DATA.Flags': '17'})]
    scripts = [_rec('00172A25', 'PackScript'), _rec('01000020', 'Mine')]
    assert _held(monkeypatch, [], masters, scripts) == {'packscript'}


def test_the_base_game_holds_nothing(monkeypatch):
    """A plugin with no masters has no held scripts."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    monkeypatch.setattr(H, 'export_dirs_with_masters', lambda d: [d])
    assert H.held_scripts('base', {}) == frozenset()


@pytest.mark.parametrize('held', [True, False])
def test_a_held_scripts_pass_re_arms_and_returns(monkeypatch, held):
    """The held pass comes before the body and keeps the timer running; other scripts are as before."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    xref = CrossRefGraph()
    xref.opening_held = frozenset({'pack'} if held else ())
    out = ScriptConverter(xref).convert_standalone('Pack', SOURCE, 'Quest', 'Pack')
    assert ('TES4Polyfill.OpeningHeld()' in out) == held
    if held:
        gate = out[out.index('If TES4Polyfill.OpeningHeld()'):]
        gate = gate[:gate.index('EndIf')]
        assert '"held: opening"' in gate and 'StartTimer(TES4_Delay)' in gate and 'Return' in gate
        assert out.index('OpeningHeld') < out.index('given = 1')


def test_the_static_scripts_agree(monkeypatch):
    """The gate, the controls quest and the new game quest name the same functions."""
    folder = Path('script_convert/static_scripts/fallout4')
    polyfill, controls, game = (
        (folder / name).read_text(encoding='utf-8')
        for name in ('overrides/TES4Polyfill.psc', 'F3NV_PlayerControls.psc', 'F3NV_NewGame.psc'))
    assert 'Bool Function OpeningHeld() Global' in polyfill and 'controls.OpeningHeld()' in polyfill
    for function in ('HoldOpening', 'ReleaseOpening'):
        assert f'Function {function}(' in controls and f'controls.{function}(' in game
