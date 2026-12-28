"""fo4_import.spike.creature_gear: creatures' built-in weapons as records for scripts and form lists only.

See: docs/fork/fo4_weapon_routes_plan.md#creature-gear
"""

import struct
from collections import Counter
from types import SimpleNamespace

from fo4_import.spike import creature_gear as CG
from fo4_import.spike import creatures as CR
from fo4_import.spike import equipment as E
from fo4_import.spike import items as I
from fo4_import.spike import replacements as RP
from fo4_import.spike.weapon_routes import WeaponRoutes
from record_convert.base.writer import pack_subrecord

ZAP, PROJECTILE = 0x166B94, 0x14B0F


def _gear(edid: str = 'EDEZapGun', fnv: int = ZAP, anim: int = 3, projectile: int = PROJECTILE) -> dict:
    """A built-in weapon's WEAP export record: no model, Non-Playable and Embedded."""
    return {'Signature': 'WEAP', 'EditorID': edid, 'FormID': f'{fnv:08X}', 'DNAM.Flags1': '168',
            'DNAM.FalloutAnimType': str(anim), 'DNAM.Projectile': f'{projectile:08X}', 'DATA.Damage': '25',
            'DNAM.ProjectileCount': '1'}


def _equipment(rec: dict, worn=()) -> tuple:
    """(Equipment whose _write lists [(FormID, {sig: body})], its Items) knowing WEAP `rec` alone."""
    eq, written = E.Equipment.__new__(E.Equipment), []
    dnam = bytearray(136)
    struct.pack_into('<I', dnam, E.DNAM_AMMO, 0x0A7DA5)
    struct.pack_into('<I', dnam, E.DNAM_FLAGS, E.FO4_NOT_PLAYABLE)
    dnam[E.DNAM_ANIM] = E.ANIM_GUN
    gun = [(b'EDID', b'WeapEyebot\0'), (b'FNAM', bytes(41)), (b'OBTE', bytes(4)), (b'OBTS', bytes(20)),
           (b'STOP', b''), (b'DNAM', bytes(dnam)), (b'CRDT', bytes(12))]
    writer = SimpleNamespace(derive_formid=lambda site, key: 0x01000000 | key)
    eq.builder = SimpleNamespace(writer=writer, counts=Counter(), projectiles=SimpleNamespace(
        gun=lambda r: 0x0100F0F0, fnam=lambda fnam, r: b'ours' + fnam[4:]), type_keywords=SimpleNamespace(of=lambda f: []),
                                 keywords={E.FEATURED: 0})
    eq.builder.items = I.Items(eq.builder, {int(rec['FormID'], 16): ('WEAP', rec)}, {}, {'WEAP': eq.weap})
    eq.fnv, eq.by_anim, eq.ahead, eq.reach_scale = {}, {3: set()}, {'WEAP'}, 1.0
    eq.vanilla = {name: gun for name in (CG.EYEBOT, CG.UNARMED, *CG.GUNS.values())}
    eq.creature_guns, eq.weapon_ammo = {}, {}
    eq.gear, eq.routes = CG.CreatureGear(eq._write_gear), WeaponRoutes(RP.Table.of({}), (), Counter(), worn)
    eq.weight_speed = SimpleNamespace(keywords=lambda weight: [])
    eq.vats = SimpleNamespace(apply=lambda r, d, template: template[b'CRDT'])
    eq.melee = SimpleNamespace(keywords=lambda r, template: {b'DNAM': b'traded'})
    eq.weapon_mods = SimpleNamespace(wire=lambda fnv, subs: subs)
    eq._hit_effect = lambda r, subs: subs
    eq._write = lambda sig, fnv, subs: written.append((fnv, dict(subs)))
    return eq, eq.builder.items, written


def test_scripts_and_lists_get_a_creatures_gun_that_no_inventory_does():
    """item() answers None and form() the copy, written once by write(): the source's projectile and damage, the
    template's ammunition and none of its parts, not a creature_guns entry, no FNV melee keyword."""
    eq, items, written = _equipment(_gear())
    assert items.item(ZAP) is None and items.by_name('edezapgun') == items._entry(ZAP) == 0x01000000 | ZAP
    assert not written and eq.gear.write(eq.builder) == 1
    [(fnv, subs)] = written
    assert fnv == ZAP and subs[b'EDID'] == b'FNV_EDEZapGun\0' and subs[b'FNAM'][:4] == b'ours' and b'OBTS' not in subs
    assert struct.unpack_from('<H', subs[b'DNAM'], E.DNAM_DAMAGE)[0] == 25
    assert struct.unpack_from('<I', subs[b'DNAM'], E.DNAM_AMMO)[0] == 0x0A7DA5
    assert not eq.creature_guns and not eq.by_anim[3]
    assert eq.routes.rows[ZAP].route == CG.ROUTE and eq.routes.rows[ZAP].target == CG.EYEBOT


def test_a_gun_on_converted_ammo_leaves_the_templates_ammo_list_and_its_parts_ammo():
    """Another ammo in its DNAM: LNAM and both part properties go; the template's own ammo: they stay (a robot's).
    See: docs/fork/fo4_weapon_routes_plan.md#template-leaks
    """
    template = {b'DNAM': struct.pack('<I', 0x0A7DA5) + bytes(132)}
    ours, theirs = bytearray(struct.pack('<I', 0x010AF0A0) + bytes(132)), bytearray(template[b'DNAM'])
    assert E.left_behind(template, ours, 0x0100F0F0) == (frozenset({61, 75, 80}), (b'LNAM',))
    assert E.left_behind(template, ours, None) == (frozenset({61, 75}), (b'LNAM',))
    assert E.left_behind(template, theirs, 0x0100F0F0) == (frozenset({80}), ())


def test_one_reached_after_the_others_were_written_is_written_at_once():
    """After write(), a weapon a later stage names does not wait."""
    eq, items, written = _equipment(_gear())
    assert eq.gear.write(eq.builder) == 0 and items.form(ZAP) and [fnv for fnv, _ in written] == [ZAP]


def test_the_gun_is_the_carriers_stand_ins_else_its_types():
    """Liberty Prime's laser copies the stand-in's own (its race's slot); a marker's by type; no projectile: fists."""
    gear = CG.CreatureGear(None)
    gear.names = {0x110414: 'LibertyPrimeLaser'}
    prime = SimpleNamespace(creatures=SimpleNamespace(stand_in_gun={0x33FE2: 0x110414}.get))
    assert gear.entry(0x33FE2, _gear('LibertyPrimeLaser', 0x33FE2), prime).edid == 'LibertyPrimeLaser'
    assert gear.entry(1, _gear(anim=5), prime).edid == 'TurretMountedLaserGun01'
    assert gear.entry(1, _gear(), SimpleNamespace()).edid == CG.EYEBOT
    assert gear.entry(1, _gear(anim=0, projectile=0), prime).edid == CG.UNARMED


def test_a_gauntlet_worn_on_the_hand_is_an_ordinary_weapon():
    """The poisoned gauntlet has no model but one worn: it takes the hand-to-hand rule; a listed gun its entry."""
    routes = WeaponRoutes(RP.load(), (), Counter(), {0x10E5E})
    glove = _gear('NVDLC02WeapBladedGauntletPoison', 0x10E5E, 0, 0)
    assert not routes.gear(glove) and routes.entry(glove).edid == 'Knuckles'
    assert routes.gear(_gear()) and routes.entry(_gear()) is None
    assert not routes.gear(_gear('WeapNVSecuritronLaser', 5, 7))


def test_a_stand_ins_gun_is_its_first_ranged_item():
    """ED-E's stand-in carries WeapEyebot after a melee weapon; a creature on its own rig has no stand-in's gun."""
    made = CR.Creatures.__new__(CR.Creatures)
    made.records = {n: {'FormID': f'{n:08X}', 'ItemCount': '1', 'Item[0].FormID': f'{gun:08X}'}
                    for n, gun in ((1, 9), (2, ZAP))}
    body = b''.join(pack_subrecord('CNTO', struct.pack('<Ii', f, 1)) for f in (0x500, 0x0A7DA4))
    made.npcs, made.ranged = {'enceyebot': SimpleNamespace(body=body)}, {0x0A7DA4: 0}
    made.table_entry = lambda rec: (SimpleNamespace(edid='EncEyeBot', mode='stats' if rec['FormID'][-1] == '2' else 'rig'), '')
    assert made.stand_in_gun(ZAP) == 0x0A7DA4 and made.stand_in_gun(9) is None and made.stand_in_gun(77) is None
