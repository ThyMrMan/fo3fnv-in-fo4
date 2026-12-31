"""An object's own animation plays our descriptors of FNV's sounds.

See: docs/fork/fo4_pipeline.md#mesh-sounds
"""

from types import SimpleNamespace

import pytest

from fo4_import.nif import animation as A
from fo4_import.nif import file as F
from fo4_import.nif.convert_static import NifFormat
from fo4_import.pipeline import mesh_cache
from fo4_import.spike.cell import CellBuilder
from fo4_import.spike.sounds import Sounds
from record_convert.base.plugin_reader import REC_HDR, subrecords


def manager(*keys, moves=b'Lid') -> SimpleNamespace:
    """An FNV sequence manager moving node `moves` in one sequence with text `keys`."""
    texts = SimpleNamespace(text_keys=[SimpleNamespace(value=key) for key in keys])
    return SimpleNamespace(controller_sequences=[
        SimpleNamespace(controlled_blocks=[SimpleNamespace(node_name=moves)], text_keys=texts)])


@pytest.mark.parametrize('key, ours', [
    (b'Sound: DRSFootlockerOpen', b'Sound: FNV_DRSFootlockerOpen'),
    (b'sound: DRSRefrigeratorOpen\r\n', b'Sound: FNV_DRSRefrigeratorOpen\r\n'),
    (b'Sound: OBJVertibirdLand SoundNodeGear', b'Sound: FNV_OBJVertibirdLand SoundNodeGear'),
    (b'Enum: Left', b'Enum: Left'), (b'start', b'start')])
def test_a_sound_key_names_our_descriptor(key, ours):
    """The key's other words and every other key stay FNV's."""
    assert A.key_text(key) == ours


def test_a_written_mesh_tells_the_sounds_it_plays():
    """The names alone, without FNV_, the node or the line end."""
    texts = ['Open', 'Sound: FNV_Gate Node\r\n', 'Sound: FNV_Latch', 'SoundNode', 'Sound: FNV_']
    assert A.sounds_played(F.write(F.NifFile(strings=texts, blocks=[('NiNode', b'')]))) == ('Gate', 'Latch')
    assert A.sounds_played(F.write(F.NifFile(strings=['Open'], blocks=[('NiNode', b'')]))) == ()


def test_the_node_a_sound_plays_at_is_kept():
    """With what it hangs under; a node nothing names is not."""
    root, hull, gear, spare = (NifFormat.NiNode() for _ in range(4))
    for node, name in ((root, b'Root'), (hull, b'Hull'), (gear, b'SoundNodeGear'), (spare, b'Spare')):
        node.name = name
    root.add_child(hull)
    root.add_child(spare)
    hull.add_child(gear)
    kept = A.kept_nodes(root, manager(b'start', b'Sound: Land SoundNodeGear', moves=b'Lid'))
    assert [node.name for node in kept] == [b'Hull', b'SoundNodeGear']


def test_each_sound_the_meshes_play_is_made_once():
    """In any case; one with no file is not counted."""
    sounds, asked = Sounds.__new__(Sounds), []
    sounds.named = lambda edid: asked.append(edid) or (0 if edid == 'lost' else 5)
    assert sounds.named_by_meshes({'a.nif': ('Gate', 'Lost'), 'b.nif': ('GATE', 'Latch')}) == 2
    assert asked == ['gate', 'latch', 'lost']


@pytest.mark.parametrize('played, sounds', [({}, {b'SNAM', b'ANAM', b'BNAM'}), ({'gate.nif': ('Gate',)}, {b'BNAM'})])
def test_a_door_whose_mesh_plays_its_own_sounds_leaves_the_records_out(monkeypatch, played, sounds):
    """Fallout 4 plays both; the loop sound stays."""
    monkeypatch.setattr(mesh_cache, 'SOUNDS', played)
    builder = SimpleNamespace(scripts=SimpleNamespace(vmad=lambda *_: b''),
                              sounds=SimpleNamespace(field=lambda rec, key: int(rec[key], 16)))
    rec = {'SNAM.Open': '01', 'ANAM.Close': '02', 'BNAM.Loop': '03'}
    door = CellBuilder._door(builder, 0x800, 'FNV_Gate', rec, ('gate.nif', (0,) * 6))
    assert {tag for tag, _ in subrecords(door[REC_HDR:])} & {b'SNAM', b'ANAM', b'BNAM'} == sounds
