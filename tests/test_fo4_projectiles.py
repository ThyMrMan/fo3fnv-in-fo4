"""Which Fallout 4 projectile a converted FNV gun or round flies (spike.projectiles, data/projectiles.json).

See: docs/fork/fo4_pipeline.md#nv-ammo
"""
import struct
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest

from fo4_import.base.install import FALLOUT4_ESM
from fo4_import.pipeline.export_index import export_records
from fo4_import.spike import guns, projectiles as P
from fo4_import.spike import impacts as I
from fo4_import.spike import projectile_copies as C
from fo4_import.spike.attack_spells import ENIT_EXPLOSION, pack_explosion_ench
from record_convert.base.plugin_reader import first_sub, subrecords, walk
from record_convert.base.writer import pack_subrecord

#: FalloutNV.esm and the DLCs whose projectiles the table names.
SOURCE_PLUGINS = ('FalloutNV', 'GunRunnersArsenal', 'DeadMoney', 'HonestHearts', 'OldWorldBlues', 'LonesomeRoad',
                  'Fallout3')
LASER, PLASMA, SLUG_PROJ, ODD = 0x14B0F, 0x15C2E, 0x157B5A, 0x99
BEAM, BOLT, SHOT = 0x9C663, 0x125C9B, 0x1F674
CELL, SLUG = 0x14B0E, 0x157B59
TABLE = {'BeamLaserProjectile': 'LaserRifleBeamRed', 'PlasmaProjectile': 'PlasmaProjectileLarge',
         '12GaSlugProjectile': 'ProjectileShotgun'}
EXPORT = {
    'PROJ': [{'FormID': f'{f:08X}', 'EditorID': e} for f, e in ((LASER, 'BeamLaserProjectile'), (PLASMA, 'PlasmaProjectile'),
                                                                (SLUG_PROJ, '12GaSlugProjectile'), (ODD, 'OddProjectile'))],
    'AMMO': [{'FormID': f'{CELL:08X}', 'DAT2.Projectile': '00000000'},
             {'FormID': f'{SLUG:08X}', 'DAT2.Projectile': f'{SLUG_PROJ:08X}'}],
    'FLST': [{'FormID': '00000500', 'LNAM[0]': f'{CELL:08X}'}],
    'WEAP': [{'FormID': '00000300', 'NAM0': f'{CELL:08X}', 'DNAM.Projectile': f'{LASER:08X}', 'DNAM.Flags1': '32'},
             {'FormID': '00000400', 'NAM0': '00000500', 'DNAM.Projectile': f'{PLASMA:08X}', 'DNAM.Flags1': '0'},
             {'FormID': '00000600', 'NAM0': f'{CELL:08X}', 'DNAM.Projectile': f'{LASER:08X}', 'DNAM.Flags1': '0'}],
    'EXPL': [],
}


def _projectiles(monkeypatch, table: dict = TABLE, kinds: dict = None, export: dict = None) -> P.Projectiles:
    """Projectiles over `export` (EXPORT) and a Fallout4.esm of the table's three targets; no kinds by default."""
    fo4 = [(SimpleNamespace(sig=b'PROJ', form_id=f, body=pack_subrecord('EDID', f'{e}\0'.encode())), None)
           for f, e in ((BEAM, 'LaserRifleBeamRed'), (BOLT, 'PlasmaProjectileLarge'), (SHOT, 'ProjectileShotgun'))]
    monkeypatch.setattr(P, 'walk', lambda raw, *sigs: fo4)
    monkeypatch.setattr(P, 'export_records', lambda export_dir, sig: (export or EXPORT)[sig])
    return P.Projectiles(SimpleNamespace(fo4=b'', export_dir='x', counts=Counter()), table, kinds or {})


def test_an_unlisted_projectile_takes_its_kinds_stand_in(monkeypatch):
    """A beam the table leaves out flies the kinds table's beam, counted by kind; a hitscan missile is a bullet."""
    odd = {'FormID': f'{ODD:08X}', 'EditorID': 'OddProjectile', 'DATA.Type': '4', 'DATA.Flags': '0'}
    export = {**EXPORT, 'PROJ': EXPORT['PROJ'][:3] + [odd]}
    found = _projectiles(monkeypatch, kinds={'beam': 'LaserRifleBeamRed'}, export=export)
    assert found.of(ODD) == BEAM
    assert found.builder.counts == Counter({'projectile by kind, beam (OddProjectile)': 1})
    assert P.kind_of({'DATA.Type': '1', 'DATA.Flags': '3'}) == 'bullet explosive'
    assert P.kind_of({'DATA.Type': '2', 'DATA.Flags': '0'}) == 'lobber' and P.kind_of({}) == ''


def test_a_gun_flies_its_own_fnv_projectile(monkeypatch):
    """The gun's DNAM projectile, through the table."""
    found = _projectiles(monkeypatch)
    assert found.gun({'DNAM.Projectile': f'{PLASMA:08X}'}) == BOLT and found.gun({}) is None


def test_a_round_flies_its_override_else_its_first_unembedded_gun(monkeypatch):
    """Slug: its DAT2 projectile; cell: its lowest-FormID unembedded gun's."""
    found = _projectiles(monkeypatch)
    assert found.override(SLUG) == SHOT and found.ammo(SLUG) == SHOT
    assert found.override(CELL) is None and found.ammo(CELL) == BOLT


def test_an_unmapped_projectile_is_counted_once(monkeypatch):
    """A projectile the table leaves out gives None, counted once."""
    found = _projectiles(monkeypatch)
    assert found.of(ODD) is None and found.of(ODD) is None
    assert found.builder.counts == Counter({'projectile not mapped (OddProjectile)': 1})


def test_a_missing_fo4_target_is_refused(monkeypatch):
    """A table naming a projectile Fallout4.esm lacks fails the build."""
    with pytest.raises(ValueError, match='NoSuchProjectile'):
        _projectiles(monkeypatch, {**TABLE, 'OddProjectile': 'NoSuchProjectile'})


def test_fnam_takes_the_count_and_override(monkeypatch):
    """FNAM keeps its bytes but the projectile count and the Override Projectile FormID."""
    found, fnam = _projectiles(monkeypatch), bytes(range(41))
    out = found.fnam(fnam, {'DNAM.Projectile': f'{LASER:08X}', 'DNAM.ProjectileCount': '7'})
    assert out[P.FNAM_COUNT] == 7 and struct.unpack_from('<I', out, P.FNAM_OVERRIDE)[0] == BEAM
    assert out[:P.FNAM_COUNT] == fnam[:P.FNAM_COUNT] and out[P.FNAM_OVERRIDE + 4:] == fnam[P.FNAM_OVERRIDE + 4:]
    unmapped = found.fnam(fnam, {'DNAM.Projectile': f'{ODD:08X}'})
    assert unmapped[P.FNAM_COUNT] == 1 and unmapped[P.FNAM_OVERRIDE:] == fnam[P.FNAM_OVERRIDE:]


def test_without_override_drops_only_override_projectile():
    """An OMOD DATA loses its property 80 and keeps the rest, the count fixed."""
    prop = struct.Struct('<B3xB3xH2xIIf')
    head = struct.pack('<II', 0, 2) + bytes(8)
    data = head + prop.pack(4, 0, 80, 0x1234, 440, 0.0) + prop.pack(1, 2, 72, 0, 0, 0.0)
    out = guns.without_override(data)
    projectile = frozenset({guns.PROP_OVERRIDE_PROJECTILE})
    assert guns.sets(data, projectile) and not guns.sets(out, projectile)
    assert out == struct.pack('<II', 0, 1) + bytes(8) + prop.pack(1, 2, 72, 0, 0, 0.0)


def test_a_part_setting_a_dropped_property_is_a_copy_without_it():
    """The Alien Blaster's magazine sets Ammo and NPCAmmoList: its copy sets neither; a part setting none stays.
    See: docs/fork/fo4_weapon_routes_plan.md#template-leaks
    """
    prop = struct.Struct('<B3xB3xH2xIIf')
    head = struct.pack('<II', 0, 3) + bytes(8)
    mag = head + prop.pack(4, 0, 75, 0x1, 440, 0.0) + prop.pack(4, 0, 61, 0x2, 440, 0.0) + prop.pack(1, 1, 29, 0, 0, 0.0)
    other = struct.pack('<II', 0, 1) + bytes(8) + prop.pack(1, 1, 29, 0, 0, 0.0)
    made, written = guns.Guns.__new__(guns.Guns), []
    made.mods, made.strings = {0x10: [(b'EDID', b'Mag\0'), (b'DATA', mag)], 0x11: [(b'EDID', b'Grip\0'), (b'DATA', other)]}, {}
    made._add_copy = lambda fnv, fid, subs: written.append(dict(subs)) or 0x01000099
    obts = struct.pack('<I14x', 2) + struct.pack('<I3xI3x', 0x10, 0x11)
    [(_, out)] = made.own_parts(0x5, {'EditorID': 'WeapAlienBlaster'}, [(b'OBTS', obts)], guns.AMMO_PROPERTIES)
    assert guns.includes(out) == [0x01000099, 0x11]
    assert [p for _, _, p, _ in guns.properties(written[0][b'DATA'])] == [29]


@pytest.mark.skipif(not FALLOUT4_ESM.exists(), reason='needs Fallout4.esm')
def test_the_table_names_real_projectiles():
    """Every target is a Fallout4.esm projectile; every key an FNV, FNV DLC or FO3 one (when the exports are here)."""
    fo4 = {(first_sub(r.body, b'EDID') or b'').rstrip(b'\0').decode('cp1252') for r, _ in walk(FALLOUT4_ESM.read_bytes(),
                                                                                                    b'PROJ')}
    table = P.load_table()
    assert set(table.values()) <= fo4
    exports = [P.TABLE.parents[2] / 'export' / f'{name}.esm' for name in SOURCE_PLUGINS]
    if all((export / 'PROJ.txt').exists() for export in exports):
        assert set(table) <= {r['EditorID'] for export in exports for r in export_records(export, 'PROJ')}


def test_a_copy_flies_fnvs_range_and_speed_only_when_the_stand_in_flies():
    """Range always; gravity and speed for a Missile or Lobber, not a hitscan Beam."""
    rec = {'DATA.Range': '20000', 'DATA.Speed': '1550', 'DATA.Gravity': '1.5'}
    missile, beam = bytearray(64), bytearray(64)
    struct.pack_into('<HHfff', missile, 0, 0xA, 1, 0.0, 2500.0, 15000.0)
    struct.pack_into('<HHfff', beam, 0, 0x1, 4, 0.0, 1000.0, 10000.0)
    assert struct.unpack_from('<fff', C.flight(bytes(missile), rec), 4) == (1.5, 1550.0, 20000.0)
    assert struct.unpack_from('<fff', C.flight(bytes(beam), rec), 4) == (0.0, 1000.0, 20000.0)


def test_an_explosion_copy_takes_fnvs_force_damage_radius_and_flags():
    """FNV's force and damage; its radius as the outer, inner 0; FNV's shared flag bits over the stand-in's.
    See: docs/fork/fo4_pipeline.md#explosion-falloff
    """
    data = bytearray(64)
    struct.pack_into('<ffff', data, C.FORCE_AT, 150.0, 550.0, 135.0, 500.0)
    struct.pack_into('<I', data, C.EXPL_FLAGS_AT, 0x200 | 0x40 | 0x8)
    rec = {'DATA.Force': '450', 'DATA.Damage': '200', 'DATA.Radius': '1000', 'DATA.Flags': str(0x1 | 0x4 | 0x10)}
    out = C.blast(bytes(data), rec)
    assert struct.unpack_from('<ffff', out, C.FORCE_AT) == (450.0, 200.0, 0.0, 1000.0)
    assert struct.unpack_from('<I', out, C.EXPL_FLAGS_AT)[0] == 0x200 | 0x4 | 0x10


def _stand_in(flags: int, explosion: int = 0x55) -> bytes:
    """A 36-byte FO4 PROJ DNAM head: `flags`, Lobber, fuse 50 / 2 s, `explosion`."""
    return struct.pack('<HHfffIIffI', flags, 2, 1.0, 900.0, 500.0, 0, 0, 50.0, 2.0, explosion)


def test_a_thrown_copy_takes_fnvs_fuse_and_drops_a_missing_explosion():
    """FNV's Alt. Trigger fuse on a stand-in with one; C-4 (Detonates) waits for nobody near it; a spear has none."""
    head = _stand_in(C.EXPLODES | C.ALT_TRIGGER)
    mine = {'DATA.Flags': str(C.EXPLODES | C.ALT_TRIGGER), 'DATA.AltTriggerProximity': '100', 'DATA.AltTriggerTimer': '3'}
    assert struct.unpack_from('<ff', C.thrown(head, mine), C.FUSE_AT) == (100.0, 3.0)
    c4 = {**mine, 'DATA.Flags': str(C.EXPLODES | C.DETONATES)}
    assert C.thrown(head, c4)[C.FUSE_AT:C.FUSE_AT + 8] == struct.pack('<ff', C.REMOTE_NEAR, 3.0)
    spear = C.thrown(head, {'DATA.Flags': str(C.ALT_TRIGGER)})
    assert not struct.unpack_from('<H', spear)[0] & C.EXPLODES and struct.unpack_from('<I', spear, C.EXPLOSION_AT)[0] == 0
    assert C.thrown(_stand_in(C.EXPLODES), mine) == _stand_in(C.EXPLODES)


def test_the_dll_knows_a_remote_charge_by_the_distance_the_build_writes():
    """mine_xp.cpp compares a projectile's trigger distance with REMOTE_NEAR."""
    text = (Path(__file__).resolve().parents[1] / 'fo4_runtime/fo4_condition/mine_xp.cpp').read_text(encoding='utf-8')
    assert f'REMOTE_NEAR = {C.REMOTE_NEAR}f;' in text


def test_a_lobber_waiting_for_somebody_or_a_detonator_is_a_mine():
    """An unlisted mine flies the frag mine's stand-in, not a grenade's; a grenade on a plain timer stays one."""
    rec = {'DATA.Type': '2', 'DATA.Flags': str(0x66), 'DATA.AltTriggerProximity': '100'}
    assert P.kind_of(rec) == P.kind_of({**rec, 'DATA.Flags': str(0x402)}) == 'mine'
    assert P.kind_of({**rec, 'DATA.AltTriggerProximity': '0'}) == 'lobber explosive'
    assert P.load_kinds()['mine'] == 'FragMineProjectile'


def test_an_inert_thrown_copy_shows_fnvs_model_and_takes_its_pickup_and_pinning():
    """A spear's copy: FNV's Pins Limbs and Can Be Picked Up, the stand-in's Muzzle Flash gone; its model and
    bounds replaced in place, the stand-in's texture hashes dropped."""
    spear = {'DATA.Flags': str(0x144)}
    flags = struct.unpack_from('<H', C.thrown(_stand_in(0x108), spear))[0]
    assert flags & C.THROWN_FLAGS == 0x140
    subs = [(b'EDID', b'x\0'), (b'OBND', bytes(12)), (b'FULL', b''), (b'MODL', b'old\0'), (b'MODT', b'h'), (b'DNAM', b'')]
    out = C.with_model(subs, 'Weapons\\spear.nif', (1, 2, 3, 4, 5, 6))
    assert [t for t, _ in out] == [b'EDID', b'OBND', b'FULL', b'MODL', b'DNAM']
    assert dict(out)[b'MODL'] == b'Weapons\\spear.nif\0' and dict(out)[b'OBND'] == struct.pack('<6h', 1, 2, 3, 4, 5, 6)


def test_an_explosion_copy_takes_fnvs_enchantment_and_never_the_stand_ins():
    """FNV's converted enchantment goes in as EITM before MNAM, in place of the stand-in's own (the plasma and pulse
    grenades' 150 energy damage); an explosion without one has none."""
    copies = C.ProjectileCopies.__new__(C.ProjectileCopies)
    copies.builder, copies.enchantments = None, {0x14DDDD: {'EditorID': 'EnchStunGrenadeEffect'}}
    copies.spells, copies.kills = SimpleNamespace(explosion=lambda ench: 0xABC), SimpleNamespace(marked=lambda *a: None)
    rec = {'EITM': '0014DDDD'}
    plain = [(b'EDID', b''), (b'MODL', b''), (b'MNAM', b''), (b'DATA', b'')]
    out = copies._effect(plain, rec)
    assert [t for t, _ in out] == [b'EDID', b'MODL', b'EITM', b'MNAM', b'DATA'] and dict(out)[b'EITM'] == struct.pack('<I', 0xABC)
    own = [(b'EDID', b''), (b'EITM', b'\1\0\0\0'), (b'DATA', b'')]
    assert dict(copies._effect(own, rec))[b'EITM'] == struct.pack('<I', 0xABC) and copies._effect(plain, {}) == plain
    assert copies._effect(own, {}) == [(b'EDID', b''), (b'DATA', b'')]


def test_a_copy_takes_fnvs_name_never_the_stand_ins_string_id():
    """FULL becomes FNV's text; a copy of an unnamed FNV record has none.
    See: docs/fork/fo4_thrown_weapons.md#names
    """
    subs = [(b'EDID', b'x\0'), (b'FULL', b'\x25\x8f\x01\x00'), (b'DNAM', b'old')]
    named = dict(subrecords(C._with(subs, {'EditorID': 'MineFragProjectile', 'FULL': 'Frag Mine'}, b'DNAM', b'new')))
    assert named == {b'EDID': b'FNV_MineFragProjectile\0', b'FULL': b'Frag Mine\0', b'DNAM': b'new'}
    assert b'FULL' not in dict(subrecords(C._with(subs, {'EditorID': 'X'}, b'DNAM', b'new')))


def _copies(made_mesh: list, written: 'dict | None' = None, dest: bytes = b'') -> C.ProjectileCopies:
    """ProjectileCopies over one frag stand-in (PROJ 0x10 exploding as EXPL 0x20) and a recording mesh() and writer;
    FNV's destruction data is `dest`."""
    copies = C.ProjectileCopies.__new__(C.ProjectileCopies)
    written = {} if written is None else written
    writer = SimpleNamespace(derive_formid=lambda site, key: 0x800,
                             add_record=lambda sig, body: written.update({sig: dict(subrecords(body[24:]))}))
    copies.builder = SimpleNamespace(writer=writer, counts=Counter(), export_dir=P.TABLE.parent,
                                     destruction=SimpleNamespace(of=lambda fnv: dest),
                                     mesh=lambda model: made_mesh.append(model) or (f'FNV\\{model}', None),
                                     named_base=lambda fid: fid and 0x1000 | fid,
                                     hazards=SimpleNamespace(blast=lambda fnv: 0x4000 if fnv == 0x41 else 0),
                                     sounds=SimpleNamespace(descriptor=lambda fid: fid and 0x2000 | fid,
                                                            looped=lambda fid: fid and 0x5000 | fid,
                                                            lasts=lambda fid: {0x85: 3.1}.get(fid, 0.09)))
    copies.made, copies.enchantments, copies.spells = {}, {}, None
    copies.kills = SimpleNamespace(marked=lambda *a: None)
    copies.impacts = SimpleNamespace(data_set=lambda fid: fid and 0x3000 | fid)
    copies.vanilla = {0x10: [(b'EDID', b'\0'), (b'MODL', b'frag.nif\0'),
                             (b'DNAM', _stand_in(C.EXPLODES, 0x20) + bytes(64))],
                      0x20: [(b'EDID', b'\0'), (b'MODL', b'blast.nif\0'), (b'DATA', bytes(64))]}
    copies.explosions = {0x40: {'EditorID': 'GrenadeFragExplosion', 'Model.MODL': 'blast_fnv.nif', 'DATA.Radius': '900',
                                'DATA.Light': '00000071', 'DATA.Sound1': '00000072', 'DATA.Sound2': '00000073',
                                'DATA.ImpactDataSet': '00000074'},
                         0x41: {'EditorID': 'SmallNukeExplosion'},
                         0x42: {'EditorID': 'DLC03TeslaCannonExplosion', 'INAM': '00000075'}}
    return copies


def test_a_flying_copy_shows_fnvs_model_lights_and_impact_force():
    """A stats-mode frag flies FNV's mesh; FNV's light, no muzzle light, its impact force."""
    made, written = [], {}
    frag = {'FormID': '00000002', 'EditorID': 'F', 'Model.MODL': 'GrenadeFrag.nif', 'DATA.Flags': '6',
            'DATA.Light': '00000071', 'DATA.MuzzleFlashLight': '00000000', 'DATA.ImpactForce': '2.0'}
    _copies(made, written).copy(0x10, frag, True)
    proj = written['PROJ']
    assert made[-1] == 'GrenadeFrag.nif' and proj[b'MODL'] == b'FNV\\GrenadeFrag.nif\0'
    assert struct.unpack_from('<II', proj[b'DNAM'], C.LIGHT_AT) == (0x1071, 0)
    assert struct.unpack_from('<f', proj[b'DNAM'], C.IMPACT_AT) == (2.0,)


def _sounds(monkeypatch, flying: str, timer: dict) -> tuple:
    """The flight, countdown and disable sounds of a copy of a stand-in with sounds of its own."""
    written = {}
    copies = _copies([], written)
    monkeypatch.setattr(C, 'timer_sounds', lambda fid: timer.get(fid, (0, 0)))
    dnam = bytearray(copies.vanilla[0x10][2][1])
    struct.pack_into('<I', dnam, C.FLIGHT_SOUND_AT, 0x99)
    struct.pack_into('<II', dnam, C.TIMER_SOUNDS_AT, 0x98, 0x97)
    copies.vanilla[0x10][2] = (b'DNAM', bytes(dnam))
    copies.copy(0x10, {'FormID': '00000002', 'EditorID': 'F', 'DATA.Sound': flying})
    own = written['PROJ'][b'DNAM']
    return struct.unpack_from('<I', own, C.FLIGHT_SOUND_AT) + struct.unpack_from('<II', own, C.TIMER_SOUNDS_AT)


def test_a_copy_sounds_as_fnvs_projectile_does(monkeypatch):
    """Its flight, countdown and disable sounds; none where FNV has none; a fuse longer than a tick burns in flight.
    See: docs/fork/fo4_pipeline.md#projectile-sounds
    """
    assert _sounds(monkeypatch, '00000083', {}) == (0x2083, 0, 0)
    assert _sounds(monkeypatch, '', {2: (0x84, 0x86)}) == (0, 0x2084, 0x2086)
    assert _sounds(monkeypatch, '', {2: (0x85, 0)}) == (0x5085, 0, 0)
    assert _sounds(monkeypatch, '00000083', {2: (0x85, 0)}) == (0x2083, 0x2085, 0)


def test_the_timer_sounds_are_read_from_the_source(monkeypatch):
    """PROJ DATA's two last FormIDs of sounds; a record of the short form has none."""
    data = struct.pack('<14I', *range(14)) + struct.pack('<II', 0x84, 0x86)
    found = [(SimpleNamespace(form_id=fid, body=pack_subrecord('DATA', body)), None)
             for fid, body in ((1, data), (2, data[:56]))]
    monkeypatch.setattr(C, 'source_data', lambda: {rec.form_id: first_sub(rec.body, b'DATA') for rec, _ in found})
    assert C.timer_sounds(1) == (0x84, 0x86) and C.timer_sounds(2) == C.timer_sounds(3) == (0, 0)


def _turn(monkeypatch, flags: int, kind: int, turn: tuple, own_type: int = 0x40) -> float:
    """The cone spread of a copy, on a stand-in of `own_type`, of an FNV projectile with this turn."""
    data = struct.pack('<HH', flags, kind) + bytes(64) + struct.pack('<4f', *turn, 1.0)
    monkeypatch.setattr(C, 'source_data', lambda: {1: data})
    dnam = bytearray(93)
    struct.pack_into('<H', dnam, C.TYPE_AT, own_type)
    C.turned(dnam, 1)
    return struct.unpack_from('<f', dnam, C.CONE_AT)[0]


def test_a_tumbling_missiles_turn_goes_to_the_dll(monkeypatch):
    """The first axis with a turn, as a negative cone spread; none without the flag, for a lobber or on a beam.
    See: docs/fork/fo4_thrown_weapons.md#tumble
    """
    assert _turn(monkeypatch, 0xB44, 1, (15.0, 0.0, 0.0)) == -15.0
    assert _turn(monkeypatch, 0xA88, 1, (0.0, 2.0, 0.0), 1) == -1002.0
    assert _turn(monkeypatch, 0x800, 1, (0.0, 0.0, 3.0)) == -2003.0
    assert _turn(monkeypatch, 0x28B, 1, (0.0, 1500.0, 0.0)) == 0
    assert _turn(monkeypatch, 0x806, 2, (3.0, 0.0, 1.0), 2) == _turn(monkeypatch, 0x800, 1, (9.0, 0.0, 0.0), 4) == 0


def test_the_dll_reads_the_turn_the_build_writes():
    """tumble.cpp is built, hooked, and splits axis and speed by TURN_AXIS."""
    folder = Path(__file__).resolve().parents[1] / 'fo4_runtime/fo4_condition'
    hook, plugin, build = ((folder / name).read_text(encoding='utf-8') for name in ('tumble.cpp', 'plugin.cpp', 'build.bat'))
    assert f'TURN_AXIS = {C.TURN_AXIS}f;' in hook and 'HookTumble()' in plugin and ' tumble.cpp ' in build


def test_a_beam_that_explodes_in_fnv_explodes_on_a_stand_in_without_a_blast():
    """Liberty Prime's laser: the flag and a copy of BULLET_BLAST with FNV's radius; without FNV's flag, or on a
    stand-in naming a blast it does not set off, nothing changes.
    See: docs/fork/fo4_pipeline.md#exploding-beams
    """
    laser = {'FormID': '00000002', 'EditorID': 'L', 'DATA.Flags': '10', 'DATA.Explosion': '00000040'}
    for named, flags, blast in ((0, '10', 0x800), (0, '8', 0), (0x21, '10', 0x21)):
        written = {}
        copies = _copies([], written)
        copies.vanilla[0x10][2] = (b'DNAM', _stand_in(0x8, named) + bytes(64))
        copies.vanilla[C.BULLET_BLAST] = copies.vanilla.pop(0x20)
        copies.copy(0x10, {**laser, 'DATA.Flags': flags})
        dnam = written['PROJ'][b'DNAM']
        assert struct.unpack_from('<I', dnam, C.EXPLOSION_AT) == (blast,)
        assert bool(struct.unpack_from('<H', dnam)[0] & C.EXPLODES) == ('EXPL' in written) == (blast == 0x800)


def test_a_projectile_naming_no_explosion_does_not_keep_its_stand_ins():
    """A pitching machine's baseball on Fallout 4's baseball grenade: no flag, no explosion."""
    written = {}
    _copies([], written).copy(0x10, {'FormID': '00000002', 'EditorID': 'B', 'DATA.Flags': '68'})
    dnam = written['PROJ'][b'DNAM']
    assert not struct.unpack_from('<H', dnam)[0] & C.EXPLODES
    assert struct.unpack_from('<I', dnam, C.EXPLOSION_AT) == (0,) and 'EXPL' not in written


def test_a_copy_breaks_as_fnvs_projectile_does_when_shot():
    """FNV's destruction data replaces the stand-in's, before DATA; without any the copy has none.
    See: docs/fork/fo4_pipeline.md#shot-projectiles
    """
    subs = [(b'EDID', b''), (b'DEST', b'fo4'), (b'DSTD', b'fo4'), (b'DSTF', b''), (b'DATA', b''), (b'DNAM', b'')]
    own = pack_subrecord('DEST', b'fnv') + pack_subrecord('DSTF', b'')
    assert C.breakable(subs, own) == [subs[0], (b'DEST', b'fnv'), (b'DSTF', b''), *subs[4:]]
    assert C.breakable(subs, b'') == [subs[0], *subs[4:]]
    written = {}
    _copies([], written, own).copy(0x10, {'FormID': '00000002', 'EditorID': 'M', 'DATA.Explosion': '00000040'})
    assert written['PROJ'][b'DEST'] == b'fnv'


def test_a_bullet_and_a_flamer_keep_fo4s_model(monkeypatch):
    """A beam stand-in shows FNV's mesh only for FNV's own beam, its end named; a flame stand-in never."""
    copies = _copies([])
    monkeypatch.setattr(C, 'export_file', lambda *a: SimpleNamespace(is_file=lambda: True))
    monkeypatch.setattr(C, 'fnv_nif', lambda path: None)
    ends = {}
    monkeypatch.setattr(C, 'beam_ends', lambda root: ends['named'])
    laser, bullet = ({'Model.MODL': 'a.nif', 'DATA.Type': kind} for kind in ('4', '1'))
    for named in (True, False):
        ends['named'] = named
        assert copies.own_model(C.BEAM, laser) == named
        assert not copies.own_model(C.BEAM, bullet) and not copies.own_model(8, bullet)
    assert copies.own_model(1, bullet) and not copies.own_model(1, {})


def test_an_explosion_copy_shows_fnvs_model_light_sounds_and_impacts():
    """FNV's model and the four FormIDs at DATA's head; a model that does not convert keeps the stand-in's.
    See: docs/fork/fo4_pipeline.md#projectile-looks
    """
    made, written = [], {}
    _copies(made, written).explosion(0x20, 0x40)
    expl = written['EXPL']
    assert made == ['blast_fnv.nif'] and expl[b'MODL'] == b'FNV\\blast_fnv.nif\0'
    assert struct.unpack_from('<4I', expl[b'DATA']) == (0x1071, 0x2072, 0x2073, 0x3074)
    copies = _copies([], written)
    copies.builder.mesh = lambda model: ('', None)
    copies.explosion(0x20, 0x40)
    assert written['EXPL'][b'MODL'] == b'blast.nif\0'


def test_an_explosion_copy_leaves_what_fnvs_leaves():
    """Its placed object for good, its radiation, or nothing; never the stand-in's object, projectile and fade.
    See: docs/fork/fo4_pipeline.md#explosion-remains
    """
    for fnv, left in ((0x40, (0, 0x1)), (0x41, (0x4000, 0x1)), (0x42, (0x1075, 0x1 | C.PERSISTS))):
        written = {}
        copies = _copies([], written)
        data = bytearray(84)
        struct.pack_into('<2I', data, C.EXPL_LEFT_AT, 0x88, 0x89)
        struct.pack_into('<I', data, C.EXPL_FLAGS_AT, 0x1 | C.PERSISTS)
        struct.pack_into('<f', data, C.EXPL_FADE_AT, 500.0)
        copies.vanilla[0x20][2] = (b'DATA', bytes(data))
        copies.explosion(0x20, fnv)
        out = written['EXPL'][b'DATA']
        assert struct.unpack_from('<2I', out, C.EXPL_LEFT_AT) == (left[0], 0)
        assert struct.unpack_from('<I', out, C.EXPL_FLAGS_AT)[0] == left[1]
        assert struct.unpack_from('<f', out, C.EXPL_FADE_AT) == (0.0,)


def _impacts(written: dict) -> I.Impacts:
    """Impacts over one FNV set (dirt and metal) with a recording writer."""
    made = I.Impacts.__new__(I.Impacts)
    made.made, made.materials = {}, {name: i + 1 for i, name in enumerate(n for v in I.MATERIALS.values() for n in v)}
    ipct = {'EditorID': 'Dirt', 'DATA': '8FC2753D' + '01000000' + '00007041' + '00008041' + '02000000' + '01000000',
            'DODT': bytes(36).hex(), 'DNAM': '00000071', 'SNAM': '00000072', 'Model.MODL': 'dirt.nif'}
    made.records = {'IPDS': {1: {'EditorID': 'Set', 'DATA.Dirt': '00000002', 'DATA.Metal': '00000003'}},
                    'IPCT': {2: ipct, 3: {**ipct, 'EditorID': 'Metal', 'DNAM': '00000000', 'Model.MODL': ''}},
                    'TXST': {0x71: {}}}
    writer = SimpleNamespace(derive_formid=lambda site, key: int(key, 16) + (0x900 if 'IPCT' in site else 0x800),
                             add_record=lambda sig, body: written.setdefault(sig, []).append(
                                 list(subrecords(body[24:]))))
    made.builder = SimpleNamespace(writer=writer, counts=Counter(), mesh=lambda model: ('FNV' + model, None),
                                   unplaced_base=lambda fid, sig, rec: 0x1000 | fid,
                                   sounds=SimpleNamespace(descriptor=lambda fid: fid and 0x2000 | fid))
    return made


def test_an_impact_set_lists_its_surfaces_by_material_and_each_impact_once():
    """Dirt and Metal, Metal's actors too; an impact with no decal set says so and keeps its sound."""
    written = {}
    impacts = _impacts(written)
    assert impacts.data_set(1) == impacts.data_set(1) == 0x801 and impacts.data_set(9) == 0
    pairs = [struct.unpack('<II', b) for t, b in written['IPDS'][0] if t == b'PNAM']
    metal = [impacts.materials[n] for n in ('Material_Metal', 'MaterialActorMetal')]
    assert pairs == sorted([(impacts.materials['Material_Dirt'], 0x902)] + [(m, 0x903) for m in metal])
    dirt, bare = (dict(subs) for subs in written['IPCT'])
    assert [t for t, _ in written['IPCT'][0]] == [b'EDID', b'MODL', b'DATA', b'DODT', b'DNAM', b'SNAM']
    assert dirt[b'DATA'][20:] == bytes(4) and dirt[b'DNAM'] == struct.pack('<I', 0x1071)
    assert bare[b'DATA'][20:] == b'\1\0\0\0' and b'DODT' not in bare and b'MODL' not in bare and b'SNAM' in bare


def test_an_explosion_enchantment_is_laid_out_as_vanillas():
    """EDID, OBND, the plasma grenade's ENIT, then the effect pairs."""
    subs = subrecords(pack_explosion_ench(0x800, 'FNV_X', b'')[24:])
    assert [t for t, _ in subs] == [b'EDID', b'OBND', b'ENIT'] and dict(subs)[b'ENIT'] == ENIT_EXPLOSION
    assert ENIT_EXPLOSION.hex() == '000000000000000001000000000000000100000006000000' + '00' * 12


def test_a_script_named_explosion_takes_the_stand_in_for_its_art():
    """An explosion with no namesake or STAND_INS entry copies its art's stand-in; a script property finds it."""
    from fo4_import.spike import attach as A
    from fo4_import.spike.destruction import Destruction
    made = []
    nuke = {'EditorID': 'MegatonNuke', 'Model.MODL': 'Effects' + chr(92) + 'FXMegatonNuke01.NIF'}
    copies = SimpleNamespace(explosions={0x51: nuke}, explosion=lambda stand_in, fnv: made.append((stand_in, fnv)) or 0x900)
    builder = SimpleNamespace(projectiles=SimpleNamespace(copies=copies), counts=Counter())
    dest = Destruction.__new__(Destruction)
    dest.builder, dest.explosions, dest.routes, dest.stand_ins = builder, {'CGPrewarNuke': 0x70}, None, {}
    builder.destruction = dest
    scripts = A.ObjectScripts.__new__(A.ObjectScripts)
    scripts.builder, scripts.explosion_names = builder, None
    assert scripts._explosion('megatonnuke') == 0x900 and made == [(0x70, 0x51)]
    assert scripts._explosion('NoSuchExplosion') is None
