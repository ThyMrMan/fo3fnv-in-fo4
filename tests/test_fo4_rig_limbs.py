"""Own-rig creatures' severed and exploding limbs (fo4_import.rig.limbs).

See: docs/fork/fo4_own_rig.md#gore
"""

import struct
from types import SimpleNamespace

import numpy as np
import pytest

from fo4_import.base.ba2 import Archives
from fo4_import.base.install import FALLOUT4_DIR
from fo4_import.nif import file as nif_file
from fo4_import.nif.blocks import Reader, read_tri_shape
from fo4_import.nif.outfit import cap_segments, caps_wound, segments
from fo4_import.rig import assets, limbs

#: A vanilla creature whose limbs FO4 cuts by mesh segment alone (the Meat Cap Sever flag).
RADROACH = 'meshes\\actors\\radroach\\characterassets\\radroach.nif'
#: A body's bones, each under the one named after it.
PARENTS = {'Spine': 'Root', 'Head': 'Spine', 'Brain': 'Head', 'LegF': 'Spine', 'LegM': 'Spine', 'FootM': 'LegM',
           'Wing': 'Spine'}
BONES = ['Root', *PARENTS]


def part(bone: str, kind: int, flags: int, percent: int = 50) -> limbs.Part:
    """An FNV body part on `bone` with BPND `flags` and explode `percent`, its debris and explosions 0xAA to 0xDD."""
    data = bytearray(84)
    limbs.FNV_HEAD.pack_into(data, limbs.FNV_HEAD_AT, flags, kind, 20, 25, 40, percent, 3, 0xAA, 0xBB, 0.0, 2.0)
    limbs.FNV_SEVER.pack_into(data, limbs.FNV_SEVER_AT, 4, 0xCC, 0xDD, 3.0)
    return limbs.Part(bone.lower(), bone, kind, bytes(data), 'gore.nif')


def same(fid: int) -> int:
    """`fid`, an FNV form standing for its own copy."""
    return fid


def cut(flags: int, kind: int, percent: int = 50, added: 'int | None' = None) -> tuple:
    """(gore fields, tail fields) of an empty FO4 BPND given FNV's part, FNV's explode setting at 75."""
    made = SimpleNamespace(debris_of=same, explosion=same)
    sets = SimpleNamespace(copies=SimpleNamespace(impacts=SimpleNamespace(data_set=same)))
    gore = limbs.Gore(SimpleNamespace(destruction=made, projectiles=sets), 75.0)
    out = gore.bpnd(bytes(79), part('Head', kind, flags, percent), added)
    return limbs.FO4_GORE.unpack_from(out, limbs.FO4_GORE_AT), limbs.FO4_TAIL.unpack_from(out, limbs.FO4_FLAGS_AT)


def vanilla_trailers(path: str) -> list:
    """The trailer bytes of each shape of a vanilla FO4 model."""
    out = []
    for kind, block in nif_file.read(Archives(FALLOUT4_DIR / 'Data').read(path)).blocks:
        if kind == 'BSSubIndexTriShape':
            reader = Reader(block)
            read_tri_shape(reader)
            out.append(block[reader.pos:])
    return out


def read_trailer(tail: bytes) -> list:
    """Per segment of `tail` its [(user index, bone hash, triangles)] sub-segments."""
    count, total = struct.unpack_from('<2I', tail, 4)
    at, sizes = 12, []
    for _ in range(count):
        held = struct.unpack_from('<I', tail, at + 12)[0]
        sizes.append([struct.unpack_from('<4I', tail, at + 16 * (k + 1))[1] for k in range(held)])
        at += 16 * (held + 1)
    at, out = at + 8 + 4 * count, []
    for held in sizes:
        at += 12
        out.append([(*struct.unpack_from('<2I', tail, at + 12 * k), n) for k, n in enumerate(held)])
        at += 12 * len(held)
    return out


@pytest.mark.skipif(not (FALLOUT4_DIR / 'Data').is_dir(), reason='needs Fallout 4')
def test_a_cap_trailer_is_laid_out_as_vanillas():
    """cap_segments writes the radroach's cap trailers from what they hold, all but the name of the
    editor's .ssf file; caps_wound knows a cap from a body."""
    caps = [tail for tail in vanilla_trailers(RADROACH) if caps_wound(tail)]
    assert caps
    for tail in caps:
        ours = cap_segments(read_trailer(tail))
        assert ours[:-2] == tail[:len(ours) - 2] and ours[-2:] == bytes(2)
    assert not caps_wound(segments([0, 4]))


def test_a_bones_hash_is_the_crc_of_its_lower_case_name():
    """Vanilla's head caps name bone 0x86B72980."""
    assert limbs.bone_hash('HEAD') == limbs.bone_hash('head') == 0x86B72980


def test_each_part_fnv_cuts_is_one_part_of_its_own():
    """A template limb stands for the FNV part on or below its bone and moves there; a gory part no template limb
    stands for is added on a type nothing else has; one FNV never cuts is not."""
    template = [(limbs.TORSO, 'Spine', 2), (limbs.HEAD, 'Head', 1), (10, 'LegF', 3)]
    parts = [part('Spine', 0, 0), part('Head', 1, 3), part('LegF', 7, 1), part('FootM', 8, 1), part('LegM', 10, 0),
             part('Wing', 3, 8)]
    found = limbs.matched(template, parts, PARENTS, BONES)
    assert {t: p.bone for t, p in found.taken.items()} == {0: 'spine', 1: 'head', 10: 'legf'}
    assert {p.bone for p, _, _ in found.added} == {'footm', 'wing'}
    types = [t for t, _, _ in found.all]
    assert len(types) == len(set(types))
    where = limbs.mesh_segments(found, 'Spine', PARENTS, BONES)
    assert where.cut[8] == (limbs.ADDED_SEGMENT + 8, limbs.bone_hash('FootM'), limbs.bone_hash('LegM'))


def test_a_part_explodes_and_is_cut_as_fnvs():
    """The explode chance is FNV's setting x the part's, the part's alone when Absolute; a part always blown up is
    never cut off instead; debris, explosions and their scales are FNV's; the torso only explodes."""
    held, tail = cut(0x09, 7)
    assert held == (0xAA, 0xBB, 2.0, 0xCC, 0xDD, 3.0)
    assert tail[0] == 0x19 and tail[5:9] == (38, 0, 4, 3)
    always = cut(0x49, 13, 100, 16)[1]
    assert always[0] == limbs.EXPLODABLE | limbs.MEAT_CAP
    assert always[1:6] == (16, 20, limbs.FO4_CONDITION, 40, 100) and always[11] == limbs.ADDED_SEGMENT + 13
    assert cut(0x0F, 0)[1][0] == limbs.EXPLODABLE


def test_a_triangle_goes_by_fnvs_section_and_caps_to_their_limb(monkeypatch):
    """A triangle of a gory limb's section takes that limb's segment whatever its weights; one outside it never
    does; caps become their limb's sub-segments, a cap of no cut limb is left out."""
    where = limbs.Segments((2, 3), 2, {7: (3, 0x11, 0x22)})
    tris, near = np.arange(12).reshape(4, 3), np.arange(12)
    skin = np.ones((12, 1)), np.array([[0]] * 3 + [[1]] * 9)
    monkeypatch.setattr(assets, 'dismembered', lambda geom: True)
    monkeypatch.setattr(assets, 'is_cap', lambda geom: geom == 'caps')
    sections = {'body': np.array([7, 0, 0, 7]), 'caps': np.array([207, 107, 107, 108])}
    monkeypatch.setattr(assets, 'partitions_of', lambda geom, fnv_tris: sections[geom])
    out, tail = assets.in_segments(tris, skin, ('body', near), (where, {7}))
    assert out.tolist() == [[3, 4, 5], [6, 7, 8], [0, 1, 2], [9, 10, 11]] and tail == segments([0, 0, 2, 2])
    out, tail = assets.in_segments(tris, skin, ('caps', near), (where, {7}))
    assert out.tolist() == [[3, 4, 5], [6, 7, 8], [0, 1, 2]]
    assert read_trailer(tail) == [[], [], [], [(100, 0x11, 2), (101, 0x22, 1)]]
