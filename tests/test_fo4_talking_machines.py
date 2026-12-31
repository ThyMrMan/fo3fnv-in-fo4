"""FNV's talking machines as an unseen speaker beside their look (fo4_import.spike.talking_machines).

See: docs/fork/fo4_creature_audit.md#talking-machines
"""

import struct
from collections import Counter
from types import SimpleNamespace

from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike import talking_machines as TM
from fo4_import.spike.machine_idles import Play, Rest
from fo4_import.spike.npcs import Npcs
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_subrecord


#: A placed machine's creature, and FNV's IsTalking == 1.
MACHINE = {'Model.MODL': 'creatures\\nvfestus\\skeleton.nif'}
TALKS = struct.pack('<B3xfIIIII', 0, 1.0, C.FNV.index('IsTalking'), 0, 0, 0, 0).hex()


def _look(rig, rows=(), monkeypatch=None) -> tuple:
    """(link, [(FormID, flags, subrecords)], machines) of MACHINE's two-part look with `rig` and tree `rows`."""
    machines = TM.TalkingMachines.__new__(TM.TalkingMachines)
    ids = iter(range(0x0A00, 0x0A10))
    effects = SimpleNamespace(ability_id=lambda edid: 0x0E01)
    scripts = SimpleNamespace(used=[], vmad=lambda scpt, extra: repr(extra).encode(), effects=effects, helper_index=2)
    machines.builder = SimpleNamespace(new_id=lambda owner, key=None: next(ids), counts=Counter(), scripts=scripts)
    machines.statics = lambda rec: [0x0B01, 0x0B02]
    machines.export_dir, machines.rigs, machines.trees = None, {'creatures\\nvfestus': rig}, {}
    if monkeypatch:
        monkeypatch.setattr(TM, 'rests', lambda export_dir, folder: list(rows))
    link, out = machines.look(0x0C01, MACHINE, '00171B46', ((1.0, 2.0, 3.0), (0.0, 0.0, 1.5), 1.0, True, False))
    refs, at = [], 0
    while at < len(out):
        size, flags, fid = struct.unpack_from('<III', out, at + 4)
        refs.append((fid, flags, dict(subrecords(out[at + 24:at + 24 + size]))))
        at += 24 + size
    return link, refs, machines


def test_the_look_is_each_part_placed_with_the_speaker_and_enable_parented_to_it():
    """Each part is placed with the speaker, enable-parented to it, its script naming it; with no clips no lead."""
    link, refs, _ = _look(None)
    assert [struct.unpack('<I', d[b'NAME'])[0] for _, _, d in refs] == [0x0B01, 0x0B02]
    assert all(d[b'XESP'] == struct.pack('<IB3x', 0x0C01, 0) and flags & 0x400 for _, flags, d in refs)
    assert struct.unpack_from('<3f', refs[0][2][b'DATA']) == (1.0, 2.0, 3.0)
    assert all(TM.LOOK_SCRIPT.encode() in d[b'VMAD'] and str(0x0C01).encode() in d[b'VMAD'] for _, _, d in refs)
    assert link == b'' and not any(b'Lead' in d[b'VMAD'] for _, _, d in refs)


def test_a_look_with_clips_has_a_lead_part_that_plays_the_machines_tree(monkeypatch):
    """The speaker links to the first part, every part names it, and it alone holds the parts and the tree's rows."""
    rows = [Rest(Play('turnon', 0.5), 2, [TALKS], True), Rest(Play('off', 0.0), 0, [], False)]
    link, refs, machines = _look('a rig', rows, monkeypatch)
    assert dict(subrecords(link)) == {b'XLKR': struct.pack('<II', TM.LEAD_LINK, 0x0A00)}
    lead, other = (d[b'VMAD'] for _, _, d in refs)
    assert b"'Lead': 2560" in lead and b"'Lead': 2560" in other and b'RestClips' not in other
    for held in (b"'Parts': ('objects', [2560, 2561])", b"'Rest': 3585", b"['turnon', 'off']", b'[0.5, 0.0]',
                 b"'RestAfter': ('ints', [2, 0])", b"'RestTalking': ('ints', [1, 0])"):
        assert held in lead
    assert machines.trees == {'creatures\\nvfestus': rows}


def test_a_talking_machine_is_persistent_and_another_actor_keeps_its_flags():
    """Scripts name a machine's look, so a temporary speaker becomes persistent; nothing else changes."""
    npcs = Npcs.__new__(Npcs)
    npcs.creatures = SimpleNamespace(speaks=lambda fnv: fnv == 1)
    flags = [npcs._flags({'RecordFlags': '2048', 'NAME': base}) for base in ('00000001', '00000002')]
    assert flags == [0x800 | 0x400, 0x800]


def test_a_machines_ability_adds_each_rows_bit_while_its_conditions_pass():
    """Row i's effect adds 1 << i to PASSING under the row's conditions; one that cannot convert is left out, counted."""
    machines, spells = TM.TalkingMachines.__new__(TM.TalkingMachines), []
    unknown = struct.pack('<B3xfIIIII', 0, 1.0, C.FNV.index('GetStage'), 0x99, 0, 0, 0).hex()
    machines.trees = {'creatures\\nvfestus': [Rest(Play('a', 0.0), 0, [TALKS], True), Rest(Play('b', 0.0), 0, [unknown], False),
                                              Rest(Play('c', 0.0), 0, [], False)]}
    effects = SimpleNamespace(ability=lambda edid, pairs: spells.append((edid, list(subrecords(pairs)))))
    machines.builder = SimpleNamespace(forms={}, script_vars={}, counts=Counter(), scripts=SimpleNamespace(effects=effects),
                                       perks=SimpleNamespace(effects=SimpleNamespace(copy=lambda *a: 0x0F01)))
    machines.write()
    (edid, subs), = spells
    assert edid == 'FNV_nvfestusRest' and [t for t, _ in subs] == [b'EFID', b'EFIT', b'CTDA', b'EFID', b'EFIT']
    assert [struct.unpack_from('<f', d)[0] for t, d in subs if t == b'EFIT'] == [1.0, 4.0]
    assert [n for text, n in machines.builder.counts.items() if text.startswith('talking machine idle left out')] == [1]


def test_a_line_with_machine_idles_gets_the_script_that_plays_them(monkeypatch):
    """The script holds each idle's clip, its length and when its response begins; a line without one gets none."""
    machines = TM.TalkingMachines.__new__(TM.TalkingMachines)
    machines.builder, machines.export_dir = SimpleNamespace(counts=Counter()), None
    monkeypatch.setattr(TM, 'line_plays', lambda export_dir, rec: rec['plays'])
    (script, objects, values), = machines.line({'plays': [(0.0, Play('sad', 3.5)), (6.5, Play('happy', 4.0))]})
    assert (script, objects) == (TM.MACHINE_SCRIPT, {})
    assert values == {'Clips': ('strings', ['sad', 'happy']), 'Seconds': ('floats', [3.5, 4.0]), 'Starts': ('floats', [0.0, 6.5])}
    assert machines.line({'plays': []}) == []


def test_a_part_with_no_triangles_is_still_an_activator_bounded_by_zeros(monkeypatch):
    """A particle spray part (OWB's brain tank) has no triangles, so no bounds: its activator's OBND is zeros. Its
    mesh is on the build's list, or one with collision would never be written."""
    machines = TM.TalkingMachines.__new__(TM.TalkingMachines)
    added = []
    writer = SimpleNamespace(derive_formid=lambda site, key: 0x0D01, add_record=lambda sig, raw: added.append(raw))
    machines.builder, machines.parts = SimpleNamespace(writer=writer, counts=Counter(), meshes={}), {}
    machines.export_dir = machines.data_dir = None
    monkeypatch.setattr(TM, 'part_pose', lambda part, worlds: {})
    monkeypatch.setattr(TM, 'export_file', lambda *parts: None)
    monkeypatch.setattr(TM, 'speaker_assets', lambda *args, **kw: ('fnv\\spray_speaker.nif', None))
    assert machines._part('nvdlc03\\creatures\\braintank', 'spray01.nif', ({}, None), 'Brain') == 0x0D01
    assert dict(subrecords(added[0][24:]))[b'OBND'] == bytes(12)
    assert [model for model, _ in machines.builder.meshes.values()] == ['fnv\\spray_speaker.nif']


def test_without_object_templates_drops_the_whole_block():
    """A robot's object template block (OBTE ... STOP, its FULLs too) goes; the NPC's own FULL stays."""
    rows = [('EDID', b'X\0'), ('OBTE', bytes(4)), ('OBTF', b''), ('FULL', b'Arms\0'), ('OBTS', b'\0'), ('STOP', b''),
            ('FULL', b'Mr. House\0')]
    kept = subrecords(R.without_object_templates(b''.join(pack_subrecord(t, d) for t, d in rows)))
    assert list(kept) == [(b'EDID', b'X\0'), (b'FULL', b'Mr. House\0')]
