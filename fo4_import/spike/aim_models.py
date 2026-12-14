"""FNV's accuracy on a converted gun: a copy of its stand-in's aim model with FNV's cone and sway sizes.

FalloutNV.exe fires a shot within (Min Spread + Spread x the actor's spread, which stays 0 for the player) degrees
of the aim (0x523A0C; 0x9AB715 picks a uniform radius and angle), whatever the stance: aiming, crouching, moving and
skill change the player's sway, which carries the bullet. FO4's cone of fire stands for both (gun_spread): its angle
is a full one (0x140836F09 halves it), narrowed crouched and in the sights, opening to its max with speed, and never
per shot. A gun of several projectiles keeps Min Spread alone. The copy's recoil and stability stay the stand-in's;
its FormID is hashed from the FNV gun's (SITE).

See: docs/fork/fo4_combat_feel.md#base-accuracy
"""

import struct

from fo4_import.base.install import plugin_walk
from fo4_import.base.writer import pack_fo4_record
from fo4_import.spike.gun_spread import GunSpread, gun_spread
from record_convert.base.plugin_reader import first_sub, subrecords, walk
from record_convert.base.writer import pack_subrecord

#: FO4 AMDL DNAM offsets: cone min and max angle, increase per shot, sneak mult, iron sights mult (floats).
CONE_MIN, CONE_MAX, CONE_INCREASE, CONE_SNEAK, CONE_IRON = 0, 4, 8, 20, 56
SITE = 'FNV AMDL copy'


def fnv_spreads(plugin: bytes) -> dict:
    """{FNV WEAP FormID: GunSpread} of `plugin`'s weapons with a DNAM long enough."""
    found = {rec.form_id: gun_spread(first_sub(rec.body, b'DNAM') or b'') for rec, _ in plugin_walk(plugin, b'WEAP')}
    return {fid: spread for fid, spread in found.items() if spread is not None}


def fnv_cone(dnam: bytes, gun: GunSpread) -> bytes:
    """AMDL DNAM `dnam` with `gun`'s cone (GunSpread.cone) and no bloom per shot."""
    out = bytearray(dnam)
    low, high, sneak, sights = gun.cone()
    struct.pack_into('<fff', out, CONE_MIN, low, high, 0.0)
    struct.pack_into('<f', out, CONE_SNEAK, sneak)
    if len(out) >= CONE_IRON + 4:
        struct.pack_into('<f', out, CONE_IRON, sights)
    return bytes(out)


class AimModels:
    """The aim model copies of one build, each written once."""

    def __init__(self, builder):
        """Index Fallout4.esm's aim models and FNV's gun spreads."""
        self.builder, self.made = builder, {}
        self.vanilla = {rec.form_id: list(subrecords(rec.body)) for rec, _ in walk(builder.fo4, b'AMDL')}
        self.spreads = fnv_spreads(None)

    def of(self, fnv: int, edid: str, stand_in: int) -> int:
        """The aim model gun `fnv` (EditorID `edid`) uses: a copy of `stand_in` with FNV's cone, else it."""
        subs, gun = self.vanilla.get(stand_in), self.spreads.get(fnv & 0xFFFFFF)
        if not subs or gun is None or b'DNAM' not in dict(subs):
            return stand_in
        if fnv not in self.made:
            fid = self.made[fnv] = self.builder.writer.derive_formid(SITE, fnv)
            swap = {b'EDID': f'FNV_{edid}_AM\0'.encode(), b'DNAM': fnv_cone(dict(subs)[b'DNAM'], gun)}
            body = b''.join(pack_subrecord(t.decode(), swap.get(t, d)) for t, d in subs)
            self.builder.writer.add_record('AMDL', pack_fo4_record('AMDL', fid, 0, body))
            self.builder.counts['AMDL (FNV cone)'] += 1
        return self.made[fnv]
