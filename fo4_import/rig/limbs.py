"""An own rig's limbs: which FNV body part each template part stands for, the parts FNV has beyond the template's, the
body mesh segment each takes, and FNV's gore numbers (BPND) in FO4's.

See: docs/fork/fo4_own_rig.md#gore
"""

import struct
import zlib
from collections import Counter
from dataclasses import dataclass, replace

from fo4_import.base.install import source_walk
from record_convert.base.plugin_reader import subrecords

#: FNV BPND: flags, type, health %, AV, to-hit, explode %, explosion debris count, debris, explosion, angle, scale.
FNV_HEAD = struct.Struct('<BbBbBBHIIff')
#: FNV BPND from byte 28: severed debris count, debris, explosion, debris scale.
FNV_SEVER = struct.Struct('<iIIf')
FNV_HEAD_AT, FNV_SEVER_AT, FNV_IMPACTS_AT, FNV_DECALS_AT, FNV_SCALE_AT = 4, 28, 68, 76, 80
#: BPND flags: Severable and Explodable (both games), Absolute (FNV: the explode chance is the part's alone).
SEVERABLE, EXPLODABLE, ABSOLUTE = 0x01, 0x08, 0x40
#: FO4 BPND flag Cut - Meat Cap Sever: cut on the part's mesh segment, with no cut plane data (the radroach's limbs).
MEAT_CAP = 0x10
#: FO4 BPND flags kept from the template: its hit reactions.
HIT_REACTIONS = 0x06
#: FO4 BPND: explosion debris, explosion, scale, severed debris, explosion, scale.
FO4_GORE = struct.Struct('<IIfIIf')
FO4_GORE_AT, FO4_IMPACTS_AT, FO4_SCALE_AT, FO4_FLAGS_AT = 4, 52, 60, 64
#: FO4 BPND: flags, type, health %, AV, to-hit, explode %, live sever %, debris counts, decal counts, mesh segment.
FO4_TAIL = struct.Struct('<BBBIBBBBBBBB')
#: FNV part type -> FO4's: torso, heads, arms, legs, brain, weapon.
FO4_TYPE = dict(enumerate((0, 1, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17)))
TORSO, HEAD = 0, 1
#: FNV part types by side (arms, then legs), each with the FO4 types its parts may take; any other's.
LEFT, RIGHT = (3, 4, 7, 8, 9), (5, 6, 10, 11, 12)
LEFT_TYPES, RIGHT_TYPES, MIDDLE_TYPES = (10, 11, 12, 6, 7), (13, 14, 15, 8, 9), (1, 5, 16, 17)
#: FO4 part types of the template legs an added part is copied from: front left, front right.
LEFT_LEG, RIGHT_LEG = 10, 13
#: The mesh segment of an added part of FNV type 0 (the template's parts take 1 to 6).
ADDED_SEGMENT = 7
#: FNV's condition actor values (perception to brain) and FO4's first (the same order).
FNV_CONDITIONS, FO4_CONDITION = range(25, 32), 0x36C


def text(d: bytes) -> str:
    """A zero-terminated field's text."""
    return d.rstrip(b'\0').decode('cp1252', 'replace')


@dataclass(frozen=True)
class Part:
    """One part of an FNV body part data record: its node (lower case), name, part type, BPND and limb replacement
    model."""
    bone: str
    name: str
    kind: int
    data: bytes = bytes(84)
    model: str = ''

    @property
    def flags(self) -> int:
        """Its BPND flags."""
        return self.data[FNV_HEAD_AT]

    @property
    def gory(self) -> bool:
        """Whether FNV cuts it off or blows it up."""
        return bool(self.flags & (SEVERABLE | EXPLODABLE))


def read_parts(subs: list) -> list:
    """The Parts of FNV BPTD fields `subs`, in order."""
    out, held = [], {}
    for tag, data in subs:
        if tag in (b'BPTN', b'BPNN'):
            held[tag] = text(data)
        if tag == b'BPND' and held.get(b'BPNN'):
            out.append(Part(held[b'BPNN'].lower(), held.get(b'BPTN', ''), FNV_HEAD.unpack_from(data, FNV_HEAD_AT)[1],
                            data))
            held = {}
        if tag == b'NAM1' and out:
            out[-1] = replace(out[-1], model=text(data))
    return out


def folder_of(model: bytes) -> str:
    """The folder of model field `model`, lower case."""
    return text(model).lower().replace('/', '\\').rpartition('\\')[0]


def fnv_parts(folder: str) -> list:
    """The Parts of the body part data most creatures on skeleton folder `folder` name (PNAM), else of the records
    whose own model is in it."""
    named, wanted = Counter(), folder.lower()
    for rec, _ in source_walk(b'CREA'):
        found = dict(subrecords(rec.body))
        if b'PNAM' in found and folder_of(found.get(b'MODL', b'')) == wanted:
            named[struct.unpack('<I', found[b'PNAM'])[0]] += 1
    records = {rec.form_id: list(subrecords(rec.body)) for rec, _ in source_walk(b'BPTD')}
    first = next((fid for fid, _ in named.most_common() if fid in records), None)
    if first is not None:
        return read_parts(records[first])
    return [p for subs in records.values() if folder_of(dict(subs).get(b'MODL', b'')) == wanted for p in read_parts(subs)]


def covering(bone: str, table: dict, parents: dict):
    """`table`'s value (keyed by lower-case bone) for the nearest of `bone` and its ancestors (`parents`) in it; None
    when none is."""
    while bone:
        if bone.lower() in table:
            return table[bone.lower()]
        bone = parents.get(bone)
    return None


@dataclass(frozen=True)
class Limbs:
    """A rig's parts: `placed`, (FO4 part type, bone, mesh segment) of the template's, moved to their FNV part's node;
    `taken`, {FO4 part type: the FNV Part a template part stands for}; `added`, [(Part, bone, FO4 part type)] FNV cuts
    off or blows up that no template part stands for."""
    placed: tuple
    taken: dict
    added: tuple

    @property
    def all(self) -> list:
        """`placed`, then the added parts' (FO4 part type, bone, mesh segment)."""
        return [*self.placed, *((t, bone, ADDED_SEGMENT + p.kind) for p, bone, t in self.added)]

    def gory(self) -> dict:
        """{FNV part type: (mesh segment, bone)} of each limb FNV cuts off or blows up."""
        types = {p.kind: t for t, p in self.taken.items() if p.kind != TORSO and p.gory}
        types.update({p.kind: t for p, _, t in self.added})
        at = {t: (segment, bone) for t, bone, segment in self.all if segment}
        return {kind: at[t] for kind, t in types.items() if t in at}


def matched(template: list, parts: list, parents: dict, bones: list) -> Limbs:
    """The Limbs of a rig with template parts `template` ((FO4 part type, bone, mesh segment)) and FNV Parts `parts`,
    on skeleton `bones` (names; `parents` theirs): a template limb stands for the FNV part covering its bone, else the
    first left below it and no other template limb, the head for FNV's; its torso for FNV's.
    See: docs/fork/fo4_own_rig.md#gore
    """
    named, known, taken = {b.lower(): b for b in bones}, {}, {}
    for p in parts:
        if p.bone in named:
            known.setdefault(p.kind, p)
    by_bone = {p.bone: p for p in known.values()}
    left = {kind: p for kind, p in known.items() if kind in FO4_TYPE and kind != TORSO}
    limbs = [(t, bone) for t, bone, segment in template if segment and t != TORSO]
    for t, bone in limbs:
        part = covering(bone, by_bone, parents)
        if part is not None and left.get(part.kind) is part:
            taken[t] = left.pop(part.kind)
    open_at = {bone.lower(): t for t, bone in reversed(limbs) if t not in taken}
    for part in list(left.values()):
        t = covering(named[part.bone], open_at, parents)
        if t is not None and t not in taken:
            taken[t] = left.pop(part.kind)
    if HEAD in left and HEAD in dict(limbs) and HEAD not in taken:
        taken[HEAD] = left.pop(HEAD)
    taken.update({TORSO: known[TORSO]} if TORSO in known else {})
    placed = tuple((t, named[taken[t].bone] if t != TORSO and t in taken else bone, segment)
                   for t, bone, segment in template)
    return Limbs(placed, taken, added_parts([p for p in left.values() if p.gory], {t for t, _, _ in template}, named))


def added_parts(parts: list, used: set, named: dict) -> tuple:
    """((Part, bone, FO4 part type)) of FNV `parts`, each on the first type of its side no other part has (`used`: the
    template's), its own when free; one with none left is dropped. FO4 keeps one part per type."""
    used, out = set(used), []
    for p in sorted(parts, key=lambda p: (FO4_TYPE[p.kind] in used, p.kind)):
        side = LEFT_TYPES if p.kind in LEFT else RIGHT_TYPES if p.kind in RIGHT else MIDDLE_TYPES
        t = next((t for t in (FO4_TYPE[p.kind], *side) if t not in used), None)
        if t is not None:
            used.add(t)
            out.append((p, named[p.bone], t))
    return tuple(out)


def bone_hash(bone: str) -> int:
    """FO4's hash of a bone: CRC-32 of its lower-case name, never inverted."""
    return ~zlib.crc32(bone.lower().encode('cp1252'), 0xFFFFFFFF) & 0xFFFFFFFF


@dataclass(frozen=True)
class Segments:
    """Where a body's triangles go: `of_bones`, the mesh segment of each bone by index; `rest`, the body's own;
    `cut`, {FNV part type: (mesh segment, the hash of its bone, of that bone's parent)} of each gory limb."""
    of_bones: tuple
    rest: int
    cut: dict

    @property
    def count(self) -> int:
        """The body's segments, empty ones too."""
        return 1 + max((*self.of_bones, *(segment for segment, _, _ in self.cut.values())))

    def kept(self, kinds: set) -> list:
        """`of_bones` with the cut limbs `kinds` left to the rest of the body."""
        gone = {self.cut[k][0] for k in kinds if k in self.cut}
        return [self.rest if s in gone else s for s in self.of_bones]


def mesh_segments(limbs: Limbs, default: str, parents: dict, bones: list) -> Segments:
    """The Segments of a body on `bones` (names; `parents` theirs): a bone takes the segment of the part covering it,
    else of the one covering `default`; a part on segment 0 (empty, as vanilla's) covers nothing, and the torso's comes
    first on a bone two parts share.
    See: docs/fork/fo4_own_rig.md#segments
    """
    table = {}
    for _, bone, segment in sorted(limbs.all, key=lambda part: part[0] != TORSO):
        if segment:
            table.setdefault(bone.lower(), segment)
    rest = covering(default, table, parents) or 0
    cut = {kind: (segment, bone_hash(bone), bone_hash(parents.get(bone) or bone))
           for kind, (segment, bone) in limbs.gory().items()}
    return Segments(tuple(covering(b, table, parents) or rest for b in bones), rest, cut)


class Gore:
    """FNV's gore in FO4's BPND and limb replacement models, its debris, explosions, impact sets and models made
    through one build's builder."""

    def __init__(self, builder, explode: float):
        """`explode`: the source's iCombatExplodePartChance, a scale on every part's."""
        self.builder, self.explode = builder, explode

    def explode_percent(self, part: Part) -> int:
        """The chance a kill on crippled `part` blows it up."""
        own = FNV_HEAD.unpack_from(part.data, FNV_HEAD_AT)[5]
        return min(100, own if part.flags & ABSOLUTE else round(self.explode * own / 100.0))

    def model(self, part: Part) -> str:
        """Explodable `part`'s limb replacement model, converted; '' for none."""
        return self.builder.destruction.static_model(part.model) if part.model and part.flags & EXPLODABLE else ''

    def bpnd(self, data: bytes, part: Part, added: 'int | None') -> bytes:
        """FO4 BPND `data` (a template part's) with FNV `part`'s severing and exploding; a part only FNV has (its FO4
        type `added`) also takes its type, mesh segment, health, condition and to-hit chance.
        See: docs/fork/fo4_own_rig.md#gore
        """
        _, kind, health, condition, hit, _, ex_count, ex_debris, ex_explosion, _, ex_scale = \
            FNV_HEAD.unpack_from(part.data, FNV_HEAD_AT)
        sev_count, sev_debris, sev_explosion, sev_scale = FNV_SEVER.unpack_from(part.data, FNV_SEVER_AT)
        impacts, scale = struct.unpack_from('<2I', part.data, FNV_IMPACTS_AT), part.data[FNV_SCALE_AT:FNV_SCALE_AT + 4]
        made, out = self.builder.destruction, bytearray(data)
        FO4_GORE.pack_into(out, FO4_GORE_AT, made.debris_of(ex_debris), made.explosion(ex_explosion), ex_scale or 1.0,
                           made.debris_of(sev_debris), made.explosion(sev_explosion), sev_scale or 1.0)
        sets = self.builder.projectiles.copies.impacts
        struct.pack_into('<2I', out, FO4_IMPACTS_AT, *(sets.data_set(i) for i in impacts))
        out[FO4_SCALE_AT:FO4_SCALE_AT + 4] = scale if len(scale) == 4 else struct.pack('<f', 1.0)
        tail = list(FO4_TAIL.unpack_from(out, FO4_FLAGS_AT))
        tail[0] = gore_flags(tail[0], part, self.explode_percent(part) >= 100)
        if added is not None:
            tail[1:5] = [added, health, condition_value(condition), hit]
            tail[11] = ADDED_SEGMENT + kind
        tail[5:11] = [self.explode_percent(part), 0, min(255, max(0, sev_count)), min(255, ex_count),
                      *part.data[FNV_DECALS_AT:FNV_DECALS_AT + 2]]
        FO4_TAIL.pack_into(out, FO4_FLAGS_AT, *tail)
        return bytes(out)


def gore_flags(flags: int, part: 'Part | None', explodes: bool = False) -> int:
    """Template BPND `flags` cut to hit reactions, with FNV `part`'s severing (on its mesh segment) and exploding; one
    that always `explodes` is never severed.
    See: docs/fork/fo4_own_rig.md#gore
    """
    out = flags & HIT_REACTIONS
    if part is None:
        return out
    if part.kind == TORSO:
        return out | part.flags & EXPLODABLE
    kept = EXPLODABLE if explodes and part.flags & EXPLODABLE else SEVERABLE | EXPLODABLE
    return out | part.flags & kept | (MEAT_CAP if part.gory else 0)


def condition_value(fnv: int) -> int:
    """The FO4 condition actor value of FNV's `fnv`; 0 for none."""
    return FO4_CONDITION + fnv - FNV_CONDITIONS[0] if fnv in FNV_CONDITIONS else 0
