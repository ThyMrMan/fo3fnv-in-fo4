"""The Fallout 4 helper set: the source rules, block overrides, and the stale-override guard.

See: docs/fork/fo4_spikes.md#spike-3-helpers
"""

import os

import pytest

from script_convert import helpers_fallout4 as H

SHARED = '\n'.join([
    'ScriptName T extends Quest',
    'Function Keep()',
    '  Float v = GetActorValue("Variable09")',
    'EndFunction',
    'Event OnUpdate()',
    '  RegisterForSingleUpdate(0.5)',
    'EndEvent',
    'Function Long()',
    '  Return',
    'EndFunction',
    'Function Tail()',
    'EndFunction',
])


def _override(tmp_path, monkeypatch, text: str) -> None:
    """Point the module at a temporary overrides folder holding T.psc."""
    (tmp_path / 'T.psc').write_text(text, encoding='utf-8')
    monkeypatch.setattr(H, 'OVERRIDES_DIR', str(tmp_path))


def test_rules_rewrite_actor_values_and_the_update_loop_line_for_line():
    """Actor values go through TES4Polyfill.AV, the poll is a timer, and line counts hold."""
    out = H.apply_rules(SHARED)
    assert 'GetValue(TES4Polyfill.AV("Variable09"))' in out
    assert 'Event OnTimer(int aiTimerID)' in out and 'StartTimer(0.5)' in out
    assert len(out.splitlines()) == len(SHARED.splitlines())


def test_override_replaces_a_longer_block_without_shifting_later_ones(tmp_path, monkeypatch):
    """A block that grows must not move the blocks after it; a new block is appended."""
    lines = SHARED.splitlines()
    sha = H.block_hash(lines, H.blocks(lines)['long'])
    _override(tmp_path, monkeypatch, '\n'.join([
        f'; fallout4: replaces Long {sha}', 'Function Long()', '  A()', '  B()', 'EndFunction', '',
        '; fallout4: new', 'Function Added()', 'EndFunction']))
    out = H.fallout4_helper('T', SHARED).splitlines()
    assert out[7:12] == ['Function Long()', '  A()', '  B()', 'EndFunction', 'Function Tail()']
    assert out[-2:] == ['Function Added()', 'EndFunction']


def test_an_edited_shared_block_stops_the_run(tmp_path, monkeypatch):
    """The override was made for another version of the block: StaleOverride names it."""
    _override(tmp_path, monkeypatch, '\n'.join([
        '; fallout4: replaces Long ' + '0' * 40, 'Function Long()', 'EndFunction']))
    with pytest.raises(H.StaleOverride, match=r'T\.Long'):
        H.fallout4_helper('T', SHARED)


def test_an_unused_function_is_dropped_with_its_comment(tmp_path, monkeypatch):
    """A `Script.Function` in FALLOUT4_UNUSED_HELPERS leaves the script with the comment above it."""
    _override(tmp_path, monkeypatch, '')
    monkeypatch.setattr(H, 'FALLOUT4_UNUSED_HELPERS', frozenset({'T.Long', 'Other.Tail'}))
    shared = SHARED.replace('Function Long()', '; about Long\nFunction Long()')
    out = H.fallout4_helper('T', shared).splitlines()
    assert 'Function Long()' not in out and '; about Long' not in out
    assert out[7:9] == ['Function Tail()', 'EndFunction']


def test_an_unused_entry_naming_no_block_stops_the_run(tmp_path, monkeypatch):
    """A listed function the shared script no longer has: StaleOverride names it."""
    _override(tmp_path, monkeypatch, '')
    monkeypatch.setattr(H, 'FALLOUT4_UNUSED_HELPERS', frozenset({'T.Gone'}))
    with pytest.raises(H.StaleOverride, match=r'T\.Gone'):
        H.fallout4_helper('T', SHARED)


def test_every_shipped_override_matches_its_shared_block():
    """The real overrides apply to the real shared scripts (none is stale)."""
    for script in sorted(name[:-4] for name in os.listdir(H.OVERRIDES_DIR) if name.endswith('.psc')):
        with open(f'script_convert/static_scripts/{script}.psc', encoding='utf-8') as src:
            assert H.fallout4_helper(script, src.read())


def test_a_scripted_push_uses_fnvs_force_from_the_targets_agility():
    """FNV's `PushActorAway ref n` pushes with (1 - 0.08 x Agility) x (50 + 10n), uncapped; the polyfill computes a
    tenth of it from the pushed actor's Agility, as Fallout 4's physics unit is ten of FNV's.
    See: docs/reference/fallout_hit_reactions.md#push-units
    """
    with open('script_convert/static_scripts/TES4Polyfill.psc', encoding='utf-8') as src:
        out = H.fallout4_helper('TES4Polyfill', src.read())
    force = out.split('Float Function PushForce(', 1)[1].split('EndFunction', 1)[0]
    assert 'akTarget.GetValue(AV("Agility"))' in force
    assert 'Return (1.0 - 0.08 * agility) * (5.0 + (afForce as Int))' in force
    push = out.split('Function PushActorAway(', 1)[1].split('EndFunction', 1)[0]
    assert 'akSource.PushActorAway(akTarget, force)' in push and 'PushForce(akTarget, afForce)' in push


def test_on_furniture_counts_from_the_sit_down():
    """IsCurrentFurnitureRef holds from the sit-down (state 2): FNV names the
    furniture before the sit, and Doc's 2.5 s chair timer covers it; waiting
    for state 3 added the whole sit-down to the psych test's pause. Walking
    there (state 1) never counts.

    See: docs/fork/fo4_pipeline.md#furniture-seated
    """
    with open('script_convert/static_scripts/TES4Polyfill.psc', encoding='utf-8') as src:
        out = H.fallout4_helper('TES4Polyfill', src.read())
    body = out.split('Bool Function IsCurrentFurnitureRef(', 1)[1].split('EndFunction', 1)[0]
    assert 'a.GetSitState() >= 2' in body
    assert 'a.GetFurnitureReference() == akFurniture' in body
