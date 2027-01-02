"""Copies of an FNV projectile's Fallout4.esm stand-in carrying FNV's flight and explosion numbers.

Each FNV projectile flies its stand-in (spike.projectiles) as a copy: its range FNV's; its speed and gravity
FNV's when the stand-in flies (Missile or Lobber; FO4's bullets and lasers are hitscan beams, where speed means
nothing); its explosion, when FNV's projectile has one, a copy of the stand-in's (BULLET_BLAST for a beam or bullet
without one) with FNV's damage, force and radius (FNV's one radius as the outer, the inner 0), leaving behind what
FNV's leaves. A copy shows FNV's
model (own_model: a bullet keeps FO4's tracer, a flamer FO4's stream), lights and impact force; an explosion FNV's
model, light, impacts and sounds. Its sounds in flight, while its timer runs and when disarmed are FNV's too; the
muzzle flash model stays the stand-in's. A thrown weapon's copy also takes FNV's fuse (Alt. Trigger proximity and timer; REMOTE_NEAR for one a detonator sets off: C-4)
when the stand-in has one; when FNV's projectile has no explosion (a spear: the thrown object itself), none, and its
pick-up and pinning flags. A copy breaks when shot as FNV's does (its destruction data).
FormIDs are hashed from FNV's (SITES).

See: docs/fork/fo4_pipeline.md#projectile-copies
See: docs/fork/fo4_pipeline.md#projectile-looks
See: docs/fork/fo4_pipeline.md#projectile-sounds
See: docs/fork/fo4_thrown_weapons.md#timers
"""

import functools
import struct

from fo4_import.base.install import source_walk
from fo4_import.base.writer import pack_fo4_record
from fo4_import.nif.outfit import fnv_nif
from fo4_import.nif.scene_nodes import beam_ends
from fo4_import.pipeline.export_index import export_file, export_records
from fo4_import.spike.attack_spells import AttackSpells
from fo4_import.spike.destruction import DEST_TAGS
from fo4_import.spike.explosive_kills import ExplosiveKills
from fo4_import.spike.impacts import Impacts
from fo4_import.spike.radiation import hazards_of
from record_convert.base.plugin_reader import first_sub, subrecords, walk
from record_convert.base.writer import pack_subrecord

#: FO4 PROJ DNAM offsets: Flags (u16), Type (u16), Gravity, Speed, Range (floats), Explosion (FormID).
FLAGS_AT, TYPE_AT, GRAVITY_AT, SPEED_AT, RANGE_AT, EXPLOSION_AT = 0, 2, 4, 8, 12, 32
#: FO4 PROJ DNAM Explosion - Alt. Trigger - Proximity, then its Timer (floats).
FUSE_AT = 24
#: FO4 PROJ DNAM Light, Muzzle Flash - Light (FormIDs) and Impact Force (float).
LIGHT_AT, FLASH_LIGHT_AT, IMPACT_AT = 16, 20, 48
#: FO4 PROJ DNAM Default Weapon Source: the weapon a disarmed or picked-up projectile gives (xEdit's FO4 PROJ).
SOURCE_AT = 60
#: FO4 PROJ DNAM Sound (in flight), and Countdown Sound with Disable Sound after it (FormIDs).
FLIGHT_SOUND_AT, TIMER_SOUNDS_AT = 36, 52
#: The offset of the last two in FNV PROJ DATA, and of its rotation (X, Y, Z: radians per second).
FNV_TIMER_SOUNDS_AT, FNV_TURN_AT = 56, 68
#: FO4 PROJ DNAM Cone Spread (float), and the types that turn: Missile and Arrow.
CONE_AT, TURNING = 64, (1, 0x40)
#: FNV's PROJ flag Rotation; what an axis counts for in a turn written as a cone spread (tumble.cpp).
ROTATION, TURN_AXIS = 0x800, 1000.0
#: The seconds FO4 leaves between two starts of a countdown sound, at most (fMinesBlinkSlow).
TICK = 0.25
#: PROJ flags Explosion and Alt. Trigger (the same bits in FNV and FO4); the types that fly (Missile, Lobber, Arrow).
EXPLODES, ALT_TRIGGER, FLYING = 0x2, 0x4, (1, 2, 0x40)
#: FNV's PROJ flag Detonates: lies still until DetonatePlacedExplosives (C-4); another meaning in FO4.
DETONATES = 0x400
#: The Alt. Trigger proximity of a Detonates copy: an armed mine nobody comes near (mine_xp.cpp knows it by this).
REMOTE_NEAR = 0.01
#: Fallout4.esm's ExplosiveProjectileExplosion (its exploding bullets'), copied where the stand-in sets off none.
BULLET_BLAST = 0x1B5EDC
#: The Beam type, the same in both games.
BEAM = 4
#: PROJ flags an inert thrown copy takes from FNV's (the same bits): Muzzle Flash, Can Be Picked Up, Pins Limbs.
THROWN_FLAGS = 0x8 | 0x40 | 0x100
#: FO4 EXPL DATA offsets: Force, Damage, Inner Radius, Outer Radius (floats); Flags (u32).
FORCE_AT, DAMAGE_AT, INNER_AT, OUTER_AT, EXPL_FLAGS_AT = 24, 28, 32, 36, 48
#: EXPL flags with the same bits in FNV and FO4: orientation, both knockdowns, ignore LOS, push source, IS swap.
FNV_EXPL_FLAGS = 0x7E
#: FO4 EXPL DATA offsets: Light, Sound 1, Sound 2, Impact Data Set; Placed Object, Spawn Projectile (FormIDs, in rows).
EXPL_LOOKS_AT, EXPL_LEFT_AT = 0, 16
#: FO4 EXPL DATA offset of Placed Object AutoFade Delay (float), and the flag Placed Object Persists.
EXPL_FADE_AT, PERSISTS = 56, 0x200
#: A model's own data after its MODL: texture hashes, colour remap, material swap, flags.
MODEL_TAGS = (b'MODT', b'MODC', b'MODS', b'MODF')
#: derive_formid sites (key: FNV FormID).
SITES = {'PROJ': 'FNV PROJ copy', 'EXPL': 'FNV EXPL copy'}


@functools.cache
def source_data() -> dict:
    """{PROJ FormID: its DATA}, for the fields the export drops."""
    return {rec.form_id: first_sub(rec.body, b'DATA') or b'' for rec, _ in source_walk(b'PROJ')}


def timer_sounds(fid: int) -> tuple:
    """PROJ `fid`'s countdown and disable SOUNs (0: none)."""
    data = source_data().get(fid, b'')
    return struct.unpack_from('<II', data, FNV_TIMER_SOUNDS_AT) if len(data) >= FNV_TIMER_SOUNDS_AT + 8 else (0, 0)


def turned(dnam: bytearray, fid: int) -> None:
    """Give PROJ DNAM `dnam` the turn of FNV missile `fid`'s model about its first axis with one, for F3NV.dll.
    See: docs/fork/fo4_thrown_weapons.md#tumble
    """
    data = source_data().get(fid, b'')
    flags, kind = struct.unpack_from('<HH', data) if data else (0, 0)
    if kind != 1 or not flags & ROTATION or struct.unpack_from('<H', dnam, TYPE_AT)[0] not in TURNING:
        return
    turns = struct.unpack_from('<3f', data, FNV_TURN_AT) if len(data) >= FNV_TURN_AT + 12 else ()
    axis = next((i for i, speed in enumerate(turns) if speed > 0), None)
    if axis is not None:
        struct.pack_into('<f', dnam, CONE_AT, -(axis * TURN_AXIS + turns[axis]))

def _float(rec: dict, key: str) -> float:
    """An export float field; 0 when blank."""
    return float(rec.get(key) or 0.0)


def flight(dnam: bytes, rec: dict, speed_scale: float = 1.0) -> bytes:
    """Stand-in PROJ DNAM `dnam` with FNV PROJ `rec`'s range, and its speed (x `speed_scale`) and gravity when the
    stand-in flies."""
    out = bytearray(dnam)
    struct.pack_into('<f', out, RANGE_AT, _float(rec, 'DATA.Range'))
    if struct.unpack_from('<H', out, TYPE_AT)[0] in FLYING:
        struct.pack_into('<ff', out, GRAVITY_AT, _float(rec, 'DATA.Gravity'), _float(rec, 'DATA.Speed') * speed_scale)
    return bytes(out)


def near(rec: dict) -> float:
    """FNV PROJ `rec`'s trigger distance (REMOTE_NEAR: Detonates; 0: none)."""
    flags = int(rec.get('DATA.Flags') or 0)
    return REMOTE_NEAR if flags & DETONATES else _float(rec, 'DATA.AltTriggerProximity') if flags & ALT_TRIGGER else 0.0


def thrown(dnam: bytes, rec: dict) -> bytes:
    """Stand-in PROJ DNAM `dnam` as FNV PROJ `rec` thrown: FNV's fuse when both have one (near(), its timer); when
    FNV's has no explosion (inert: a spear), none, and FNV's THROWN_FLAGS.
    See: docs/fork/fo4_thrown_weapons.md#timers
    """
    out, flags = bytearray(dnam), int(rec.get('DATA.Flags') or 0)
    own = struct.unpack_from('<H', out, FLAGS_AT)[0]
    if own & ALT_TRIGGER and flags & (ALT_TRIGGER | DETONATES):
        struct.pack_into('<ff', out, FUSE_AT, near(rec), _float(rec, 'DATA.AltTriggerTimer'))
    if not flags & EXPLODES:
        struct.pack_into('<H', out, FLAGS_AT, own & ~EXPLODES & ~THROWN_FLAGS | flags & THROWN_FLAGS)
        struct.pack_into('<I', out, EXPLOSION_AT, 0)
    return bytes(out)


def with_model(subs: list, path: str, bounds) -> list:
    """`subs` on model `path`: MODL and OBND replaced in place, MODEL_TAGS dropped."""
    new = {b'MODL': f'{path}\0'.encode(), **({b'OBND': struct.pack('<6h', *bounds)} if bounds else {})}
    return [(tag, new.get(tag, data)) for tag, data in subs if tag not in MODEL_TAGS]


def breakable(subs: list, dest: bytes) -> list:
    """PROJ `subs` with destruction subrecords `dest` (b'': none) in place of their own, before DATA and DNAM.
    See: docs/fork/fo4_pipeline.md#shot-projectiles
    """
    kept = [(tag, data) for tag, data in subs if tag not in DEST_TAGS]
    at = next(i for i, (tag, _) in enumerate(kept) if tag in (b'DATA', b'DNAM'))
    return kept[:at] + list(subrecords(dest)) + kept[at:]


def blast(data: bytes, rec: dict) -> bytes:
    """Stand-in EXPL DATA `data` with FNV EXPL `rec`'s force, damage, radius (inner 0: FNV's damage falls off from
    the center) and FNV_EXPL_FLAGS.
    See: docs/fork/fo4_pipeline.md#explosion-falloff
    """
    out = bytearray(data)
    struct.pack_into('<ffff', out, FORCE_AT, _float(rec, 'DATA.Force'), _float(rec, 'DATA.Damage'), 0.0,
                     _float(rec, 'DATA.Radius'))
    own = struct.unpack_from('<I', out, EXPL_FLAGS_AT)[0]
    struct.pack_into('<I', out, EXPL_FLAGS_AT, own & ~FNV_EXPL_FLAGS | int(rec.get('DATA.Flags') or 0) & FNV_EXPL_FLAGS)
    return bytes(out)


def _with(subs: list, rec: dict, tag: bytes, data: bytes) -> bytes:
    """`subs` packed as FNV `rec`'s copy: its EditorID and name (FULL, else none), `tag`'s data set to `data`.
    See: docs/fork/fo4_thrown_weapons.md#names
    """
    name = rec.get('FULL')
    swap = {b'EDID': f'FNV_{rec["EditorID"]}\0'.encode(), b'FULL': f'{name}\0'.encode('cp1252', 'replace'),
            tag: data}
    return b''.join(pack_subrecord(t.decode(), swap.get(t, d)) for t, d in subs if t != b'FULL' or name)


class ProjectileCopies:
    """The stand-in copies of one build, each written once through its writer."""

    def __init__(self, builder, stand_ins: set):
        """Index the `stand_ins` (Fallout4.esm PROJ FormIDs) and their explosions, and FNV's explosions."""
        self.builder, self.made, self.vanilla = builder, {}, {}
        for rec, _ in walk(builder.fo4, b'PROJ', b'EXPL'):
            if rec.sig == b'EXPL' or rec.form_id in stand_ins:
                self.vanilla[rec.form_id] = list(subrecords(rec.body))
        self.explosions = {int(r['FormID'], 16): r for r in export_records(builder.export_dir, 'EXPL')}
        self.enchantments = {int(r['FormID'], 16): r for r in export_records(builder.export_dir, 'ENCH')}
        self.spells, self.kills, self.impacts = None, ExplosiveKills(builder), Impacts(builder)

    def _effect(self, subs: list, rec: dict) -> list:
        """Stand-in EXPL `subs` with FNV EXPL `rec`'s object effect (EITM, before MNAM and DATA) in place of its own:
        the explosive-kill mark's when a weapon sets `rec` off (ExplosiveKills.marked), else FNV's enchantment,
        converted (AttackSpells.explosion); none without either.
        See: docs/fork/fo4_thrown_weapons.md#effects
        """
        ench = self.enchantments.get(int(rec.get('EITM') or '0', 16))
        self.spells = self.spells or AttackSpells(self.builder)
        fid = self.kills.marked(rec, ench, dict(subs).get(b'EITM', b''))
        if fid is None:
            fid = self.spells.explosion(ench) if ench else 0
        subs = [(tag, data) for tag, data in subs if tag != b'EITM']
        if not fid:
            return subs
        at = next(i for i, (tag, _) in enumerate(subs) if tag in (b'MNAM', b'DATA'))
        return subs[:at] + [(b'EITM', struct.pack('<I', fid))] + subs[at:]

    def own_model(self, kind: int, rec: dict) -> bool:
        """Whether a copy of a stand-in of type `kind` shows FNV PROJ `rec`'s model: it flies, or both are beams and
        FNV's mesh names its end.
        See: docs/fork/fo4_pipeline.md#projectile-looks
        """
        model = rec.get('Model.MODL')
        if not model or kind in FLYING:
            return bool(model)
        if kind != BEAM or int(rec.get('DATA.Type') or 0) != BEAM:
            return False
        path = export_file(self.builder.export_dir, 'meshes', model.replace('/', '\\').lower())
        return path.is_file() and beam_ends(fnv_nif(path))

    def _modelled(self, subs: list, rec: dict) -> list:
        """`subs` on FNV `rec`'s model; unchanged when it has none or it does not convert."""
        path, bounds = self.builder.mesh(rec['Model.MODL']) if rec.get('Model.MODL') else ('', None)
        return with_model(subs, path, bounds) if path else subs

    def _light(self, rec: dict, key: str) -> int:
        """The FO4 light of FNV `rec`'s LIGH field `key`; 0 for none."""
        return self.builder.named_base(int(rec.get(key) or '0', 16)) or 0

    def _flash(self, dnam: bytearray, rec: dict) -> None:
        """Give PROJ DNAM `dnam` FNV PROJ `rec`'s lights and impact force."""
        struct.pack_into('<II', dnam, LIGHT_AT, self._light(rec, 'DATA.Light'), self._light(rec, 'DATA.MuzzleFlashLight'))
        struct.pack_into('<f', dnam, IMPACT_AT, _float(rec, 'DATA.ImpactForce'))

    def _sound(self, dnam: bytearray, rec: dict) -> None:
        """Give PROJ DNAM `dnam` FNV PROJ `rec`'s sounds, none where it has none. FO4 starts the countdown sound anew
        at each tick, so one that outlasts a TICK (a burning fuse) plays on in flight instead.
        See: docs/fork/fo4_pipeline.md#projectile-sounds
        """
        sounds, flying = self.builder.sounds, int(rec.get('DATA.Sound') or '0', 16)
        countdown, disable = timer_sounds(int(rec['FormID'], 16))
        burns = not flying and sounds.lasts(countdown) > TICK
        struct.pack_into('<I', dnam, FLIGHT_SOUND_AT, sounds.looped(countdown) if burns else sounds.descriptor(flying))
        struct.pack_into('<II', dnam, TIMER_SOUNDS_AT, 0 if burns else sounds.descriptor(countdown),
                         sounds.descriptor(disable))

    def copy(self, stand_in: int, rec: dict, is_thrown: bool = False, source: int = 0,
             speed_scale: float = 1.0) -> int:
        """The copy of `stand_in` flying FNV PROJ `rec` (a thrown weapon's when `is_thrown`: thrown(); weapon
        `source` its default source; speed x `speed_scale` when flying), written once; the stand-in without DNAM."""
        fnv = int(rec['FormID'], 16)
        subs = self.vanilla.get(stand_in, [])
        found = dict(subs)
        if b'DNAM' not in found:
            return stand_in
        scaled = speed_scale != 1.0 and struct.unpack_from('<H', found[b'DNAM'], TYPE_AT)[0] in FLYING
        cache_key = (fnv, speed_scale) if scaled else fnv
        if cache_key not in self.made:
            dnam = bytearray(flight(found[b'DNAM'], rec, speed_scale if scaled else 1.0))
            dnam = bytearray(thrown(dnam, rec)) if is_thrown else dnam
            self._explode(dnam, rec)
            if source and len(dnam) >= SOURCE_AT + 4:
                struct.pack_into('<I', dnam, SOURCE_AT, source)
            form_key = f'{fnv:08X} x{speed_scale:g}' if scaled else fnv
            fid = self.made[cache_key] = self.builder.writer.derive_formid(SITES['PROJ'], form_key)
            self._flash(dnam, rec)
            self._sound(dnam, rec)
            turned(dnam, fnv)
            own = self.own_model(struct.unpack_from('<H', dnam, TYPE_AT)[0], rec)
            subs = breakable(self._modelled(subs, rec) if own else subs, self.builder.destruction.of(fnv))
            self.builder.counts['PROJ copies on ' + ("FNV's model" if own else "FO4's model")] += 1
            named = {**rec, 'EditorID': f'{rec["EditorID"]}_Speed{speed_scale:g}'} if scaled else rec
            body = _with(subs, named, b'DNAM', bytes(dnam))
            self.builder.writer.add_record('PROJ', pack_fo4_record('PROJ', fid, 0, body))
            self.builder.counts['PROJ (stand-in copy)'] += 1
        return self.made[cache_key]

    def _explode(self, dnam: bytearray, rec: dict) -> None:
        """Give PROJ DNAM `dnam` FNV PROJ `rec`'s explosion(): on the stand-in's when it explodes, on BULLET_BLAST
        (and the flag) when it names none and FNV's explodes; none where FNV's names none; else unchanged.
        See: docs/fork/fo4_pipeline.md#exploding-beams
        """
        fnv, own = int(rec.get('DATA.Explosion') or '0', 16), struct.unpack_from('<I', dnam, EXPLOSION_AT)[0]
        flags = struct.unpack_from('<H', dnam, FLAGS_AT)[0]
        if not own and fnv in self.explosions and int(rec.get('DATA.Flags') or 0) & EXPLODES:
            own, flags = BULLET_BLAST, flags | EXPLODES
            self.builder.counts['PROJ copies given an explosion'] += 1
        if flags & EXPLODES:
            struct.pack_into('<H', dnam, FLAGS_AT, flags if fnv else flags & ~EXPLODES)
            struct.pack_into('<I', dnam, EXPLOSION_AT, self.explosion(own, fnv) if fnv else 0)

    def explosion(self, stand_in: int, fnv: int) -> int:
        """The copy of Fallout4.esm explosion `stand_in` with FNV explosion `fnv`'s numbers, enchantment, model,
        light, impacts, sounds and remains, written once; `stand_in` itself when either is unknown."""
        if not (fnv in self.explosions and stand_in in self.vanilla):
            return stand_in
        key = (SITES['EXPL'], fnv, stand_in)
        if key not in self.made:
            own = self.explosions[fnv]
            fid = self.made[key] = self.builder.writer.derive_formid(SITES['EXPL'], f'{fnv:08X} {stand_in:08X}')
            subs = self._modelled(self._effect(self.vanilla[stand_in], own), own)
            data = self._left(self._looks(blast(dict(subs)[b'DATA'], own), own), fnv)
            body = _with(subs, own, b'DATA', data)
            self.builder.writer.add_record('EXPL', pack_fo4_record('EXPL', fid, 0, body))
            self.builder.counts['EXPL (stand-in copy)'] += 1
        return self.made[key]

    def _left(self, data: bytes, fnv: int) -> bytes:
        """EXPL DATA `data` leaving what FNV explosion `fnv` leaves: its placed object, for good, else its radiation,
        else nothing; no object or projectile of the stand-in's.
        See: docs/fork/fo4_pipeline.md#explosion-remains
        """
        placed = self.builder.named_base(int(self.explosions[fnv].get('INAM') or '0', 16))
        out = bytearray(data)
        struct.pack_into('<2I', out, EXPL_LEFT_AT, placed or hazards_of(self.builder).blast(fnv), 0)
        flags = struct.unpack_from('<I', out, EXPL_FLAGS_AT)[0] & ~PERSISTS
        struct.pack_into('<I', out, EXPL_FLAGS_AT, flags | (PERSISTS if placed else 0))
        if len(out) > EXPL_FADE_AT:
            struct.pack_into('<f', out, EXPL_FADE_AT, 0.0)
        self.builder.counts['EXPL placing an object of its own'] += bool(placed)
        return bytes(out)

    def _looks(self, data: bytes, rec: dict) -> bytes:
        """EXPL DATA `data` with FNV EXPL `rec`'s light, two sounds and impact set."""
        sounds = [self.builder.sounds.descriptor(int(rec.get(f'DATA.Sound{n}') or '0', 16)) for n in (1, 2)]
        impacts = self.impacts.data_set(int(rec.get('DATA.ImpactDataSet') or '0', 16))
        out = bytearray(data)
        struct.pack_into('<4I', out, EXPL_LOOKS_AT, self._light(rec, 'DATA.Light'), *sounds, impacts)
        return bytes(out)
