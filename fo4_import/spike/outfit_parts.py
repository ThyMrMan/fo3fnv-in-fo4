"""The pieces an FNV outfit wears beside its own mesh (its biped model list): gloves, backpacks, decals, a helmet.

See: docs/fork/fo4_pipeline.md#outfit-parts
"""

import struct
from collections import defaultdict
from pathlib import Path
from typing import NamedTuple

from fo4_import.base.install import source_walk
from fo4_import.base.source_fault import without_fault
from fo4_import.nif import headgear, outfit
from fo4_import.nif.convert_static import NifFormat
from fo4_import.pipeline.work_cache import cached
from fo4_import.spike.armor_foley import PRIORITIES, RACES
from fo4_import.spike.item_meshes import OUTFIT, worn_models
from record_convert.base.plugin_reader import first_sub, subrecords, zstr

#: FNV biped flags of the two hands -> FO4's slots of the wearer's own, both drawn by one addon.
HANDS = {0x8: 34, 0x10: 35}
#: FNV biped flag -> the FO4 slot of its piece: under slots, which the outfit's addon leaves, then accessories' own.
PART_SLOTS = {0x8: 37, 0x10: 38, 0x80: 39, 0x20000: 40, 0x40000: 57, 0x80000: 58}
#: What a hand's mesh shows (hand_piece()): bare skin alone, a glove over bare skin, or a whole gloved hand.
BARE, FINGERLESS, WHOLE = 'bare', 'fingerless', 'whole'
#: FNV ARMA's worn models, and the exported names an ARMO's have.
MODELS = {b'MODL': 'Male.BipedModel.MODL', b'MOD3': 'Female.BipedModel.MODL'}


class Part(NamedTuple):
    """One FNV armor addon a list names: FormID, biped flags, and `rec`, its EditorID and models as an ARMO's export."""

    fnv: int
    flags: int
    rec: dict

    @property
    def head_slots(self) -> tuple:
        """The FO4 slots of a piece worn on the head; () for another."""
        return headgear.slots(self.flags) or ()

    def slots(self, whole: bool) -> tuple:
        """The FO4 slots its addon takes; the hands' own for a `whole` glove."""
        slots = {**PART_SLOTS, **HANDS} if whole else PART_SLOTS
        return self.head_slots or tuple(slot for flag, slot in slots.items() if self.flags & flag)

    @property
    def on_hand(self) -> bool:
        """Whether it is a hand's, which its wearer sees in first person too."""
        return any(self.flags & flag for flag in HANDS)


def _part(rec) -> Part:
    """The Part of FNV ARMA source record `rec`."""
    models = {name: zstr(body) for tag, name in MODELS.items() if (body := first_sub(rec.body, tag))}
    flags = struct.unpack_from('<I', first_sub(rec.body, b'BMDT') or bytes(4))[0]
    return Part(rec.form_id, flags, {'EditorID': zstr(first_sub(rec.body, b'EDID') or b'\0'), **models})


def listed_parts() -> dict:
    """{FNV ARMO FormID: its Parts, in its list's order} of the source plugin and its masters."""
    lists, parts, wanted = {}, {}, {}
    for rec, _ in source_walk(b'FLST', b'ARMA', b'ARMO'):
        if rec.sig == b'FLST':
            lists[rec.form_id] = [struct.unpack('<I', body)[0] for tag, body in subrecords(rec.body) if tag == b'LNAM']
        elif rec.sig == b'ARMA':
            parts[rec.form_id] = _part(rec)
        elif named := first_sub(rec.body, b'BIPL'):
            wanted[rec.form_id] = struct.unpack('<I', named)[0]
    return {armor: [parts[fid] for fid in lists.get(flst, ()) if fid in parts] for armor, flst in wanted.items()}


def hand_piece(path: Path) -> str:
    """What FNV hand mesh `path` shows: BARE, FINGERLESS or WHOLE."""
    root = outfit.fnv_nif(path)
    drawn = [g for g in root.tree() if isinstance(g, NifFormat.NiTriBasedGeom) and g.skin_instance and not outfit.is_cap(g)]
    skin = [outfit.is_skin(g) and outfit.on_hands(outfit.fnv_skin(g, root)[2]) for g in drawn]
    return BARE if skin and all(skin) else FINGERLESS if any(skin) else WHOLE


class OutfitParts:
    """The addons of one build's outfit pieces, each written once, when an outfit first wears it."""

    def __init__(self, counts, meshes, write):
        """`meshes`: ItemMeshes; `write`(part, {sex: FNV model}, whether it stands in for the hand): its ARMA's FormID."""
        self.counts, self.meshes, self.write = counts, meshes, write
        self.parts, self.made, self.shown, self.wearers = listed_parts(), {}, {}, defaultdict(list)
        for armor, parts in self.parts.items():
            for part in parts:
                self.wearers[part.fnv].append(armor)

    def _worn(self, part: Part) -> dict:
        """{sex: its FNV model of `part`}, none for a bare hand or one cut off."""
        models = worn_models(part.rec) if MODELS[b'MODL'] in part.rec else {}
        return {sex: model for sex, model in models.items() if not part.on_hand or self._shows(model) != BARE}

    def _shows(self, model: str) -> str:
        """hand_piece() of FNV `model`, cached."""
        if model not in self.shown:
            path = self.meshes.path(model)
            self.shown[model] = cached('hand_piece', __name__, (path.read_bytes(),), lambda: hand_piece(path))
        return self.shown[model]

    def _hides(self, part: Part) -> bool:
        """Whether hand piece `part` leaves no hand: cut off, or WHOLE on both sexes."""
        return MODELS[b'MODL'] not in part.rec or all(self._shows(m) == WHOLE for m in worn_models(part.rec).values())

    def hidden_hands(self, armor: int) -> tuple:
        """Both hands' FO4 slots when `armor`'s pieces hide both, else ()."""
        sides = {flag for part in self.parts.get(armor, ()) for flag in HANDS
                 if part.flags & flag and without_fault(self._hides, part)}
        return tuple(HANDS.values()) if len(sides) == len(HANDS) else ()

    def whole(self, part: Part) -> bool:
        """Whether `part` stands in for the hand on every outfit that wears it."""
        return part.on_hand and all(self.hidden_hands(armor) for armor in self.wearers[part.fnv])

    def jobs(self, armor: int) -> list:
        """ItemMeshes.prepare jobs of `armor`'s pieces on the body."""
        return [(OUTFIT, model, sex, self.whole(part)) for part in self.parts.get(armor, ())
                if part.slots(False) and not part.head_slots
                for sex, model in (without_fault(self._worn, part) or {}).items()]

    def head_slots(self, armor: int) -> tuple:
        """The FO4 head slots `armor`'s pieces cover."""
        return tuple(sorted({slot for part in self.parts.get(armor, ()) for slot in part.head_slots}))

    def addons(self, armor: int) -> list:
        """The ARMAs of `armor`'s pieces."""
        return [fid for part in self.parts.get(armor, ()) if (fid := self._addon(part))]

    def taken(self, armor: int) -> int:
        """The biped bits `armor`'s addons() take."""
        return sum({1 << (slot - 30) for part in self.parts.get(armor, ()) if self._addon(part)
                    for slot in part.slots(self.whole(part))})

    def _addon(self, part: Part) -> int:
        """The ARMA of `part`; 0 for a bare or cut-off hand, or one with no slot of ours, counted."""
        if part.fnv not in self.made:
            worn, slots = without_fault(self._worn, part) or {}, part.slots(False)
            self.counts['outfit piece with no slot'] += bool(worn and not slots)
            self.made[part.fnv] = without_fault(self.write, part, worn, self.whole(part)) or 0 if worn and slots else 0
        return self.made[part.fnv]


def addon_subs(part: Part, models: dict, whole: bool) -> list:
    """The ARMA subrecords of `part` with `models` {sig: body}: on people's and children's races, in its slots()."""
    race, *more = (struct.pack('<I', fid) for fid in RACES)
    slots = sum(1 << (slot - 30) for slot in part.slots(whole))
    return [(b'EDID', f'FNV_AA_Part_{part.rec["EditorID"]}\0'.encode()), (b'BOD2', struct.pack('<I', slots)),
            (b'RNAM', race), (b'DNAM', PRIORITIES), *models.items(), *((b'MODL', other) for other in more)]
