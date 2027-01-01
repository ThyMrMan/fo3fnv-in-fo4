"""Explosive kills: the explosions FNV's weapons set off carry a mark naming those weapons; their lists come last.

See: docs/fork/fo4_pipeline.md#challenges-explosives
"""

import collections
import struct
from types import SimpleNamespace

from fo4_import.spike import explosive_kills as K
from fo4_import.spike.attack_spells import ENIT_EXPLOSION
from fo4_import.spike.consumable_effects import effect_pair
from record_convert.base.plugin_reader import subrecords

GRENADE = {'FormID': '00000030', 'EditorID': 'GrenadePulseExplosion'}


def _kills(written: list) -> K.ExplosiveKills:
    """ExplosiveKills over FNV explosion 0x30 (set off by weapons 0x10 and 0x11), recording (sig, body) written and
    each Equipment.enchant call."""
    kills = K.ExplosiveKills.__new__(K.ExplosiveKills)
    writer = SimpleNamespace(derive_formid=lambda site, key: 0x01000000 + len(str(key)), own_index=1,
                             add_record=lambda sig, body: written.append((sig, body)))
    effects = SimpleNamespace(vmad_effect=lambda edid, vmad, delivery, flags=0: written.append(('MGEF', flags)) or 0x77)
    equipment = SimpleNamespace(enchant=lambda *call: written.append(('enchant', call)))
    kills.builder = SimpleNamespace(writer=writer, counts=collections.Counter(), equipment=equipment,
                                    scripts=SimpleNamespace(used=[], effects=effects, vmad=lambda fid, scripts: b'v'))
    kills.weapons, kills.lists, kills.effects, kills.enchantments = {0x30: [0x10, 0x11]}, {}, {}, {}
    return kills


def test_explosions_map_to_the_weapons_setting_them_off(monkeypatch):
    """A weapon's projectile's explosion lists that weapon; a projectile with no explosion lists none."""
    recs = {'PROJ': [{'FormID': '00000001', 'DATA.Explosion': '00000030'}, {'FormID': '00000002'}],
            'WEAP': [{'FormID': '00000010', 'DNAM.Projectile': '00000001'},
                     {'FormID': '00000011', 'DNAM.Projectile': '00000001'},
                     {'FormID': '00000012', 'DNAM.Projectile': '00000002'}]}
    monkeypatch.setattr(K, 'export_records', lambda path, sig: recs[sig])
    assert K.explosion_weapons('x') == {0x30: [0x10, 0x11]}


def test_a_weapons_explosion_carries_the_mark_and_fnvs_effects_once():
    """The No Death Dispel mark's pair goes with FNV's enchantment to Equipment.enchant; a second copy reuses it. The
    stand-in's own effect only keeps the id its key always had."""
    written, emp = [], {'EditorID': 'EMP'}
    kills = _kills(written)
    fid = kills.marked(GRENADE, emp, struct.pack('<I', 0x246087))
    assert fid == kills.marked(GRENADE, emp, struct.pack('<I', 0x246087)) == 0x01000000 + len('00000030 87602400')
    (_, flags), (_, call) = written
    assert flags == K.NO_DEATH_DISPEL
    assert call == (fid, 'FNV_GrenadePulseExplosionHit', effect_pair(0x77, 0.0, 0, K.SECONDS), emp, ENIT_EXPLOSION)


def test_an_explosion_no_weapon_sets_off_is_left_alone_and_lists_come_last():
    """A car's explosion gets no mark; the weapon list holds the made weapons, and the script is used."""
    written = []
    kills = _kills(written)
    assert kills.marked({'FormID': '00000099', 'EditorID': 'CarExplosion'}, None, b'') is None
    kills.marked(GRENADE, None, b'')
    kills.write({0x10: 0x5010}.get)
    sig, body = written[-1]
    members = [struct.unpack('<I', d)[0] for t, d in subrecords(body[24:]) if t == b'LNAM']
    assert sig == 'FLST' and members == [0x5010] and kills.builder.scripts.used == [K.SCRIPT]
