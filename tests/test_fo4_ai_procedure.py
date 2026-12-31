"""FNV GetCurrentAIProcedure on Fallout 4: the polyfill's reading, the helper quest it reads, the converted guard.

See: docs/fork/fo4_pipeline.md#ai-procedure
"""

import re
from pathlib import Path

from script_convert.constants import FALLOUT4_HELPER_PLUGIN, FALLOUT4_HELPER_QUESTS
from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from script_convert.target import FALLOUT4, TARGET_ENV

POLYFILL = Path(__file__).resolve().parents[1] / 'script_convert/static_scripts/fallout4/overrides/TES4Polyfill.psc'


def test_the_polyfill_reads_the_helper_quest_the_helper_plugin_holds():
    """PackageState() names the helper quest's id and plugin."""
    found = re.search(r'GetFormFromFile\((0x[0-9A-Fa-f]+), "([^"]+)"\) as F3NV_PackageState', POLYFILL.read_text())
    assert int(found[1], 16) == FALLOUT4_HELPER_QUESTS['F3NV_PackageState'] and found[2] == FALLOUT4_HELPER_PLUGIN


def test_the_mantis_reads_its_legs(monkeypatch):
    """`IsLimbGone 3` stays in the guard as the polyfill's dismemberment read, no TODO marker."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    src = 'scn T\nshort Gone\nbegin GameMode\n  if Gone == 0 && IsLimbGone 3\n    set Gone to 1\n  endif\nend\n'
    out = ScriptConverter(CrossRefGraph()).convert_standalone('T', src, 'Actor', 'T')
    assert 'TES4Polyfill.LimbGone(Self, 3)' in out and 'TODO' not in out


def _actor_lines(body: str) -> str:
    """`body` in an actor script's GameMode, converted."""
    src = f'scn T\nref rWho\nshort x\nshort iUp\nbegin GameMode\n{body}\nend\n'
    return ScriptConverter(CrossRefGraph()).convert_standalone('T', src, 'Actor', 'T')


def test_a_limb_range_asks_for_any_of_its_limbs(monkeypatch):
    """`IsLimbGone 0 12` reads the whole range, compared with 1 or alone."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    out = _actor_lines('if IsLimbGone 0 12 == 1\n set x to 1\nendif\nif rWho.IsLimbGone 0 10 != 1\n set x to 2\nendif')
    assert 'If TES4Polyfill.LimbsGone(Self, 0, 12)' in out and '!(TES4Polyfill.LimbsGone(rWho, 0, 10))' in out


def test_a_kill_naming_a_limb_takes_it_off(monkeypatch):
    """KillActor and Kill with a limb kill through KillLimb, a third argument dropped; without one the kill stays."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    out = _actor_lines('KillActor player 1\nrWho.kill rWho 7 1\nrWho.killactor player\nkill')
    assert 'TES4Polyfill.KillLimb(Self, Game.GetPlayer(), 1)' in out and 'TES4Polyfill.KillLimb(rWho, rWho, 7)' in out
    assert 'rWho.Kill(Game.GetPlayer())' in out and re.search(r'^\s*Kill\(\)$', out, re.M)


def test_a_ghost_person_reads_and_sets_its_own_state(monkeypatch):
    """IsAnimPlaying without a group is an actor on its feet; SetActorRefEssential sets the reference's own flag."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    out = _actor_lines('if IsAnimPlaying == 0 && iUp != 2\n SetActorRefEssential 0\nendif\nrWho.SetActorRefEssential 1\n'
                       'if IsAnimPlaying forward == 0\n set x to 1\nendif')
    assert 'If TES4Polyfill.ActorUp(Self) == 0 && iUp != 2' in out and 'TES4_AnimPlaying(Self, "forward")' in out
    assert 'TES4Polyfill.SetRefEssential(Self, false)' in out and 'TES4Polyfill.SetRefEssential(rWho, true)' in out


def test_camp_golfs_guard_reads_each_misfits_procedure(monkeypatch):
    """`Ref.GetCurrentAIProcedure == 17` stays in the guard as the polyfill's reading, not a dropped term."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    src = ('scn T\nshort x\nbegin GameMode\n  if (PoindexterREF.GetCurrentAIProcedure == 17) && '
           '(RazzREF.GetCurrentAIProcedure == 17)\n    set x to 2\n  endif\nend\n')
    out = ScriptConverter(CrossRefGraph()).convert_standalone('T', src, 'Quest', 'T')
    assert out.count('TES4Polyfill.AIProcedure(') == 2 and ';NE:' not in out
