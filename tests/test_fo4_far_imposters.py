"""Which far region imposters are kept: views with nothing real behind them, and effects a script plays.

See: docs/fork/fo4_pipeline.md#far-imposters
"""

import numpy as np
import pytest

from fo4_import.spike import far_imposters as F

#: Region list A copies a wall, B copies nothing, C repeats its own base, D has no mesh to measure.
LISTED = {1: frozenset({0xA}), 2: frozenset({0xA}), 3: frozenset({0xB}), 4: frozenset({0xC}), 5: frozenset({0xD})}


def ref(fid: int, base: str, x: float, flags: int = 0, **more) -> dict:
    """An export reference of `base` at (x, 0, 0) of world W."""
    return {'FormID': f'{fid:08X}', 'NAME': base, 'ParentWRLD': 'W', 'RecordFlags': str(flags), 'PosX': str(x),
            'PosY': '0', 'PosZ': '0', 'RotX': '0', 'RotY': '0', 'RotZ': '0', **more}


@pytest.fixture
def world(monkeypatch) -> list:
    """The references of world W, over LISTED, every mesh a box 100 out from its origin."""
    refs = [ref(1, 'copy', 0), ref(2, 'copy', 5000), ref(3, 'casino', 10000, EditorID='CasinoREF'),
            ref(4, 'decal', 20000), ref(5, 'lost', 30000),
            ref(6, 'wall', 50, F.DISTANT), ref(7, 'lamp', 10050), ref(8, 'wall', 10250, F.DISTANT), ref(9, 'decal', 20040)]
    records = {'REFR': refs, 'STAT': [{'FormID': b, 'Model.MODL': b} for b in ('copy', 'casino', 'decal', 'lost')]}
    monkeypatch.setattr(F, 'imposters', lambda: LISTED)
    monkeypatch.setattr(F, 'export_records', lambda _dir, sig: records.get(sig, []))
    monkeypatch.setattr(F, 'mesh_box', lambda _dir, model: None if model == 'lost' else (np.full(3, -100.0), np.full(3, 100.0)))
    monkeypatch.setattr(F, 'script_words', lambda _dir: frozenset({'playgroup', 'casinoref'}))
    for rule in (F.backdrops, F.scripted):
        rule.cache_clear()
    yield refs
    for rule in (F.backdrops, F.scripted):
        rule.cache_clear()


def test_a_list_with_nothing_real_behind_it_is_a_backdrop(world):
    """One copy marks its list; a small object, or one outside the box, does not."""
    assert F.backdrops('x') == {3}


def test_a_larger_or_turned_imposter_holds_what_its_mesh_covers(world):
    """The box follows the reference's scale."""
    world[2]['XSCL.Scale'] = '3.0'
    assert F.backdrops('x') == frozenset()


def test_an_imposter_a_script_names_is_kept(world):
    """By its reference's EditorID, any case."""
    assert F.scripted('x') == {3}
