"""fo4_import.spike.weapon_routes and weapon_checks: the route ladder, the stand-ins, the report, the checks.

See: docs/fork/fo4_weapon_routes_plan.md#order
"""

import struct
from collections import Counter
from types import SimpleNamespace

import numpy as np
import pytest
from pyffi.formats.nif import NifFormat

from fo4_import.havok import gun_view as GV
from fo4_import.nif import gun as G
from fo4_import.spike import gun_choice as GC
from fo4_import.spike import replacements as RP
from fo4_import.pipeline import work_cache
from fo4_import.spike import weapon_checks as WC
from fo4_import.spike.weapon_routes import WeaponRoutes


def _rec(edid: str, fnv: int, model: str = '', anim: int = 3) -> dict:
    """A WEAP export record."""
    return {'EditorID': edid, 'FormID': f'{fnv:08X}', 'Model.MODL': model, 'DNAM.FalloutAnimType': str(anim)}


def _routes(*records) -> WeaponRoutes:
    """Routes over the defaults plus WeapNV10mmPistol, from WEAP `records`."""
    table = RP.Table.of({'WeapNV10mmPistol': RP.Replacement(RP.BASE, '10mm', 'fnv', category='weapon')})
    return WeaponRoutes(table, records, Counter())


def test_a_variant_takes_the_listed_weapon_s_entry_by_model():
    """A weapon sharing a listed weapon's model (any case or slash) takes its entry, named in how."""
    listed = _rec('WeapNV10mmPistol', 1, 'Weapons\\10mmPistol\\10mm.nif')
    routes = _routes(listed)
    variant = _rec('WeapNV10mmPistolUnique', 2, 'weapons/10MMPISTOL/10mm.nif')
    entry, how = routes.listed(variant)
    assert entry.edid == '10mm' and how == 'same model as WeapNV10mmPistol'
    assert routes.listed(listed)[1] == 'hand table' and routes.listed(_rec('Other', 3, 'x.nif')) is None


def test_anything_unlisted_and_not_its_own_gun_takes_its_type_s_stand_in():
    """A modelless gun and a thrown weapon take their animation type's rule; a modelled gun waits for its mesh."""
    routes = _routes()
    assert routes.entry(_rec('NoModel', 1, '', 5)).edid == 'HuntingRifle'
    assert routes.entry(_rec('Spear', 2, 'spear.nif', 13)).edid == 'fragGrenade'
    assert routes.entry(_rec('ModGun', 3, 'modgun.nif', 5)) is None
    turret = {**_rec('TurretLaser', 4, '', 5), 'DNAM.Flags1': '128'}
    assert routes.entry(turret) is None and routes.entry({**turret, 'Model.MODL': 'gun.nif'}) is None


def test_a_decided_entry_wins_and_every_route_is_reported(tmp_path, monkeypatch):
    """demoted() makes the template's mesh the entry from then on; write() lists each route with its checks."""
    monkeypatch.setattr('fo4_import.spike.weapon_routes.moved_in', lambda path: path)
    routes = _routes()
    gun = _rec('ModGun', 3, 'modgun.nif', 5)
    routes.demoted(gun, 'HuntingRifle', 'no ProjectileNode in its mesh', {'muzzle': 'no'})
    routes.note(_rec('Bat', 4, 'bat.nif', 2), 'type rule', 'BaseballBat')
    assert (routes.entry(gun).edid, routes.entry(gun).mode) == ('HuntingRifle', 'stats')
    assert routes.counts == Counter({'weapon route (template mesh)': 1, 'weapon route (type rule)': 1})
    assert routes.write(tmp_path / 'Mod.esp') == 2
    lines = (tmp_path / 'Mod.esp.weapons.tsv').read_text(encoding='utf-8').splitlines()
    assert lines[1] == 'ModGun\t00000003\ttemplate mesh\tHuntingRifle\tno ProjectileNode in its mesh\tmuzzle=no'


def test_a_semi_automatic_gun_fires_at_fnv_s_rate():
    """The anti-materiel rifle's 0.448 shots a second on a Speed 1.25 copy is Attack Delay 2.79; an automatic
    FNV gun and a bolt-action copy keep the template's."""
    dnam = bytearray(140)
    struct.pack_into('<f', dnam, GC.DNAM_SPEED, 1.25)
    rec = {'DNAM.ShotsPerSec': '0.448', 'DNAM.Flags1': '0'}
    assert GC.paced(dnam, rec) and struct.unpack_from('<f', dnam, GC.DNAM_ATTACK_DELAY)[0] == pytest.approx(2.79, 0.01)
    assert not GC.paced(dnam, {**rec, 'DNAM.Flags1': str(GC.FNV_AUTOMATIC)})
    struct.pack_into('<I', dnam, GC.DNAM_FLAGS, GC.FO4_BOLT_ACTION)
    assert not GC.paced(dnam, rec)


def _chosen(weapon: str, *nodes) -> tuple:
    """choose()'s answer on FO4 gun `weapon` for a mesh with `nodes`."""
    return SimpleNamespace(weapon=weapon, includes=(weapon,)), None, (None, None, None, set(nodes), {})


def _checks(monkeypatch, tmp_path, hidden: dict, fallback=None, scopes=()) -> WC.WeaponChecks:
    """Checks whose arms hide `hidden` {FO4 gun: share} (None: no clips of its own); `scopes`: the guns with one."""
    monkeypatch.setattr(work_cache, 'CACHE', tmp_path)

    def preview(rec, chosen, clip):
        """The gun's name for its sighted clip."""
        weapon = chosen[0].weapon
        return None if hidden[weapon] is None else (SimpleNamespace(lift=0.0), weapon.encode(), b'mesh')
    guns = SimpleNamespace(preview=preview, warm_clips=lambda: None, unlisted=lambda: [], warm_on=lambda pairs: None,
                           fallback=lambda rec, chosen: fallback,
                           choices=SimpleNamespace(magnified_scope=lambda combo: combo[0] in scopes or None))
    checks = WC.WeaponChecks(guns)
    checks.arms = SimpleNamespace(cover=lambda clip, lift, mesh: hidden[clip.decode()])
    return checks


def test_only_a_gun_that_fires_needs_a_muzzle(monkeypatch, tmp_path):
    """No ProjectileNode turns down a fired gun, not a detonator (no projectile); no clips of its own passes."""
    checks, gun = _checks(monkeypatch, tmp_path, {'10mm': None}), _chosen('10mm', 'Gun')
    assert checks.settled({'DNAM.Projectile': '0003BF07'}, gun) == (
        None, 'template mesh', 'no ProjectileNode in its mesh', {'muzzle': 'no', 'clips': 'template'})
    assert checks.settled({'DNAM.Projectile': '00000000'}, gun) == (
        gun, WC.OWN, '', {'muzzle': 'none needed', 'clips': 'template'})


def test_a_rifle_aimed_over_its_arms_keeps_its_mesh_on_the_clear_hold(monkeypatch, tmp_path):
    """31% of the screen behind the arms on the nearest gun, 3% on the clear one: built on that; a pistol or a rifle
    with a scope of its own stays on the nearest."""
    gun, clear = _chosen('PipeGun', WC.MUZZLE), _chosen('AssaultRifle', WC.MUZZLE)
    checks = _checks(monkeypatch, tmp_path, {'PipeGun': 0.31, 'AssaultRifle': 0.03}, clear, ('PipeGun',))
    rifle = {'DNAM.FalloutAnimType': '5'}
    assert checks.settled(rifle, gun) == (
        clear, WC.CLEAR, '31% of the screen behind the arms on PipeGun', {'muzzle': 'yes', 'arms': '3%'})
    assert checks.settled({'DNAM.FalloutAnimType': '3'}, gun) == (gun, WC.OWN, '', {'muzzle': 'yes', 'arms': '31%'})
    assert checks.settled({**rifle, 'DNAM.Flags1': str(GC.FNV_HAS_SCOPE)}, gun)[:2] == (gun, WC.OWN)


def test_a_rifle_no_hold_clears_keeps_its_mesh_on_the_better_one(monkeypatch, tmp_path):
    """Both holds over the limit: the one hiding less, listed as such; never another gun's mesh."""
    gun, clear = _chosen('PipeGun', WC.MUZZLE), _chosen('AssaultRifle', WC.MUZZLE)
    rifle = {'DNAM.FalloutAnimType': '5'}
    settled = _checks(monkeypatch, tmp_path / 'a', {'PipeGun': 0.31, 'AssaultRifle': 0.12}, clear).settled(rifle, gun)
    assert settled[:2] == (clear, WC.IN_VIEW)
    settled = _checks(monkeypatch, tmp_path / 'b', {'PipeGun': 0.31, 'AssaultRifle': 0.40}, clear).settled(rifle, gun)
    assert settled[:2] == (gun, WC.IN_VIEW) and '40% on AssaultRifle' in settled[2]
    assert _checks(monkeypatch, tmp_path / 'c', {'PipeGun': 0.31}).settled(rifle, gun)[:2] == (gun, WC.IN_VIEW)


def test_the_arms_hide_only_what_is_in_front_of_the_gun():
    """A square 10 ahead filling the view's middle; one behind it hides nothing, one before it is seen."""
    def square(half: float, ahead: float) -> np.ndarray:
        """A square's corners in the camera's frame."""
        return np.array([[-half, -half, -ahead], [half, -half, -ahead], [half, half, -ahead], [-half, half, -ahead]], float)
    faces = np.array([[0, 1, 2], [0, 2, 3]])
    seen = GV.nearest(np.vstack([square(2, 10), square(1, 20), square(0.5, 5)]), np.vstack([faces, faces + 4, faces + 8]))
    assert seen.shape == GV.SCREEN[::-1] and not np.isin(seen, (2, 3)).any()
    assert seen[27, 48] in (4, 5) and seen[0, 0] == -1 and np.isin(seen, (0, 1)).any()
    assert (GV.nearest(square(2, -10), faces) == -1).all()


def test_a_muzzle_is_found_however_the_mesh_spells_it(monkeypatch):
    """The gatling lasers' ##ProjectileNode and the Zeta droid's ProjectileNode_RHandLaser; a plain one wins."""
    def nodes(*names) -> dict:
        """gun.fnv_nodes of a mesh with nodes `names`, each at its own height."""
        made = []
        for i, name in enumerate(names):
            node = NifFormat.NiNode()
            node.name, node.translation.z = name.encode(), i
            made.append(node)
        root = NifFormat.NiNode()
        root.num_children = len(made)
        root.children.update_size()
        for i, node in enumerate(made):
            root.children[i] = node
        monkeypatch.setattr(G, 'fnv_file', SimpleNamespace(read=lambda path: SimpleNamespace(roots=[root])))
        return {name: at[2] for name, at in G.fnv_nodes(None).items()}
    assert nodes('Gun', '##ProjectileNode')[G.MUZZLE] == 1
    assert nodes('Gun', 'ProjectileNode_RHandLaser')[G.MUZZLE] == 1
    assert nodes('ProjectileNode_RHandLaser', 'ProjectileNode')[G.MUZZLE] == 1
    assert G.MUZZLE not in nodes('Gun', '##SightingNode')


def test_a_gun_nothing_spreads_like_is_built_on_one_held_and_fired_like_it():
    """An automatic shotgun (no FO4 one) goes on the automatic rifle; its fallback is the clear hold's gun."""
    choices = GC.GunChoices.__new__(GC.GunChoices)
    combo = bytes(GC.OBTS_DEFAULT) + b'\1' + b'\0' + bytes(2)
    choices.weapons = {name: (i, [(b'OBTS', combo), (b'EDID', name.encode())]) for i, name in enumerate(
        ('Pump', 'Smg', GC.CLEAR_HOLD))}
    choices.candidates = ['Pump', 'Smg']
    fires = {b'Pump': ('rifle', False, True), b'Smg': ('rifle', True, False), GC.CLEAR_HOLD.encode(): ('rifle', True, False)}
    choices._variants, choices._of = lambda subs: [()], lambda kind, combo: [1]
    choices.model, choices.layouts = lambda fid: 'r.nif', lambda model: dict.fromkeys(('trigger', 'mag', 'muzzle'))
    choices._fits = lambda subs, combo, wants: all(
        w is None or w == f for w, f in zip(wants, fires[dict(subs)[b'EDID']]))
    layout = dict.fromkeys(('trigger', 'mag', 'muzzle'))
    automatic = {'DNAM.FalloutAnimType': '6', 'DNAM.Flags1': str(GC.FNV_AUTOMATIC), 'DNAM.ProjectileCount': '7'}
    assert choices.choose(automatic, layout).weapon == 'Smg'
    assert choices.choose({**automatic, 'DNAM.Flags1': '0'}, layout).weapon == 'Pump'
    assert choices.fallback(automatic, layout).weapon == GC.CLEAR_HOLD
    assert choices.fallback({**automatic, 'DNAM.Flags1': '0'}, layout) is None


@pytest.mark.parametrize('anim, automatic, expected', [
    (8, False, 'Flamer'), (8, True, 'Flamer'), (9, False, 'MissileLauncher'), (9, True, 'Flamer'),
    (6, True, None), (3, False, None)])
def test_a_heavy_gun_goes_on_the_fo4_gun_held_like_it(anim, automatic, expected):
    """Handle: the Flamer; shoulder: the Missile Launcher unless automatic."""
    rec = {'DNAM.FalloutAnimType': str(anim), 'DNAM.Flags1': str(GC.FNV_AUTOMATIC if automatic else 0)}
    assert GC.heavy_gun(rec) == expected
