"""An overlay is attached to a worldspace only if it puts records THERE.

`create_lod` picks a worldspace's overlays from the master chain: every selected
plugin that depends on the worldspace's owner. That gate answers what a plugin is
ALLOWED to touch, not what it DOES touch, and the two diverge badly. On the
12-plugin selection all 9 of Oblivion.esm's dependents were stacked onto all 18 of
its worldspaces — 162 overlay attachments, each one a full re-parse of the file in
both the object and terrain generators, measured at 114 s of which 4 s was useful.

`touched_worldspace_fids` closes that gap by reporting the worldspaces a plugin
actually has WRLD/CELL/LAND/REFR records under.

The subtle half is what it must NOT do. A raw FormID means nothing across
plugins: the index byte is an offset into each file's OWN master list, so
Morrowind_ob.esm's 02xxxxxx and Tamriel.esp's 02xxxxxx are both "self" and name
completely unrelated records. The two really do collide on 4 CELL FormIDs, and
resolving one plugin's cells against another's table turns that coincidence into
183 phantom overrides — Morrowind interior clutter dragged into Cyrodiil's
distant terrain. Scope is therefore judged per file, from its own records only.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


# ---------------------------------------------------------------------------
# The normalization itself
# ---------------------------------------------------------------------------


def test_lodgen_input_drops_only_the_banned_model(tmp_path):
    """The retry strips a faulting model by EditorID and keeps everything else.

    A NullReferenceException kills the whole LODGen run, so the bake is retried
    without the model that threw. The EditorID sits at field 9 of a reference
    row; header lines carry no tab and must survive untouched.
    See: docs/commentary/asset_convert_terrain.md#lodgen-nullreference-retry
    """
    from asset_convert.lod.lod_gen import _drop_lodgen_refs

    def _row(edid):
        """One reference row whose base EditorID is `edid`."""
        return '\t'.join(['02011A01', '00000C00'] + ['0.0'] * 7
                         + [edid, '00008000', '', 'm.nif', '', '', ''])

    src = tmp_path / 'in.txt'
    src.write_text('\n'.join([
        'GameMode=TES5', 'Worldspace=W1',
        _row('GoodOne'), _row('Waterfall_01'), _row('GoodTwo'),
        _row('Waterfall_01'),
    ]) + '\n', encoding='utf-8')

    assert _drop_lodgen_refs(src, {'Waterfall_01'}) is True
    out = src.read_text(encoding='utf-8').splitlines()
    assert out[:2] == ['GameMode=TES5', 'Worldspace=W1'], 'headers survive'
    assert len(out) == 4, 'both Waterfall rows dropped, both Good rows kept'
    assert not any('Waterfall_01' in ln for ln in out)
    assert sum(1 for ln in out if 'GoodOne' in ln) == 1

    assert _drop_lodgen_refs(src, {'Absent'}) is False, 'no match: no rewrite'
