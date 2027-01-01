"""Placed FNV mines (PGRE) fly the projectile of the FO4 weapon their weapon becomes, Fallout4.esm's or the build's copy.

See: docs/fork/fo4_pipeline.md#placed-mines
"""

from collections import Counter
from types import SimpleNamespace

from fo4_import.spike.mines import Mines

#: FNV MineFragProjectile, WeapMineFrag, its stats copy in the build, and the copy's FNAM projectile (FragMineProjectile).
FNV_PROJECTILE, FNV_WEAPON, COPY, FO4_PROJECTILE = 0x43FA, 0x43F9, 0x0377D20A, 0x0010A33F
#: Hoover Dam's charge (VHDLegionOliverRangerC4Projectile): a weapon is its Default Weapon, none throws it.
CHARGE = 0x14C65C


def _mines(fired_by_copy: dict, stand_in: 'int | None' = None) -> Mines:
    """A Mines over one FNV frag mine whose weapon converts to COPY, the build's copy firing `fired_by_copy`; its
    projectile's own copy is `stand_in`."""
    counts = Counter()
    builder = SimpleNamespace(counts=counts, items=SimpleNamespace(item=lambda fid: COPY if fid == FNV_WEAPON else None),
                              equipment=SimpleNamespace(fired=fired_by_copy),
                              projectiles=SimpleNamespace(of=lambda *asked: sources.append(asked) or stand_in))
    mines, sources = Mines.__new__(Mines), []
    mines.builder, mines.weapons, mines.fired, mines.sources = builder, {FNV_PROJECTILE: FNV_WEAPON}, {}, sources
    mines.defaults = {CHARGE: FNV_WEAPON}
    return mines


def test_a_mine_on_a_stats_copy_flies_the_copys_projectile():
    """A mine on the build's copy of fragMine flies the copy's FNAM projectile."""
    mines = _mines({COPY: FO4_PROJECTILE})
    assert mines.projectile(FNV_PROJECTILE) == FO4_PROJECTILE
    assert not mines.builder.counts


def test_a_projectile_no_weapon_throws_flies_its_own_copy():
    """Hoover Dam's charges keep their own fuse and give their Default Weapon."""
    mines = _mines({COPY: FO4_PROJECTILE}, stand_in=0x900)
    assert mines.projectile(CHARGE) == 0x900 and mines.sources == [(CHARGE, True, COPY)]


def test_throwers_and_default_weapons_are_indexed_apart(monkeypatch):
    """WEAP DNAM names a projectile's thrower, PROJ DATA its default weapon."""
    exported = {'PROJ': [{'FormID': '0014C65C', 'DATA.DefaultWeapon': '001221C1'},
                         {'FormID': '000043FA', 'DATA.DefaultWeapon': '00000001'}, {'FormID': '00000002'}],
                'WEAP': [{'FormID': '000043F9', 'DNAM.Projectile': '000043FA'}]}
    monkeypatch.setattr('fo4_import.spike.mines.export_records', lambda _, sig: exported[sig])
    monkeypatch.setattr('fo4_import.spike.mines.walk', lambda *_: [])
    mines = Mines(SimpleNamespace(fo4=b''), None)
    assert mines.weapons == {FNV_PROJECTILE: FNV_WEAPON} and mines.defaults == {CHARGE: 0x1221C1, FNV_PROJECTILE: 1}


def test_a_projectile_without_a_converted_weapon_flies_its_stand_ins_copy():
    """A grenade no weapon throws, and one whose launcher is not converted."""
    mines = _mines({}, stand_in=0x900)
    assert mines.projectile(FNV_PROJECTILE) == mines.projectile(0xFC965) == 0x900
    assert not mines.builder.counts


def test_a_mine_whose_weapon_does_not_convert_is_left_out_and_counted():
    """No converted weapon: the mine is left out, counted with the reason."""
    mines = _mines({})
    assert mines.projectile(FNV_PROJECTILE) is None
    assert mines.builder.counts['placed mine left out: its weapon is not converted'] == 1
