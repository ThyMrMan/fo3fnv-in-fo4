"""FNV consumables (ALCH) and ammunition (AMMO) as FO4 records, for the cell spike.

A consumable keeps its name, model, value, weight and kind (food, medicine),
the effects FO4 has (consumable_effects) and its Hardcore needs (hardcore). Its category (food, drink, stimpak,
chem, alcohol, magazine), from FNV's equipment type and consume sound, gives
it a vanilla item's Pip-Boy preview, sounds and keyword (CATEGORIES; alcohol none, as Fallout4.esm's
AddictionManager adds AddictionAlcohol to the addiction chance of an item with ObjectTypeAlcohol).
Ammunition keeps its name, model, value, weight (F3NV.dll weighs it in Hardcore) and short name on FO4's 5.56 round (its casing); ammo a creature's
gun fires takes the projectile of that gun's FO4 template's ammo (the lowest FNV
weapon FormID's when several do), other ammo the one FNV's data gives it (spike.projectiles),
so ammunition is written last (write_ammo). FormIDs are
hashed from FNV's (SITES), so no other record's id moves.

See: docs/fork/fo4_spikes.md#spike-4-exterior
"""

import struct

from fo4_import.base.writer import pack_fo4_record
from fo4_import.base.install import source_walk
from fo4_import.spike.addiction import COUNTERPARTS, SHAPES, Addictions
from fo4_import.spike.consumable_effects import WANTED, Effects, effect_value, value_key
from fo4_import.spike.creatures import FNV_AMMO_NON_PLAYABLE
from fo4_import.spike.gun_choice import NON_PLAYABLE_RECORD
from fo4_import.spike.healing_skills import flag_keywords
from fo4_import.spike.records import pack_keywords, quest_item
from fo4_import.spike.weapon_poisons import WeaponPoisons
from record_convert.base.plugin_reader import first_sub, subrecords, walk
from record_convert.base.writer import pack_subrecord

#: Per category: the Fallout4.esm record its preview, sounds and consume sound come from, and its keyword (addiction).
CATEGORIES = {'food': ('Mutfruit', 'ObjectTypeFood'), 'drink': ('NukaCola', 'ObjectTypeDrink'),
              'stimpak': ('Stimpak', 'ObjectTypeStimpak'), 'chem': ('Mentats', 'ObjectTypeChem'),
              'alcohol': ('BeerGwinnettStout_Cold', None), 'paper': ('PerkMagTotalHack01', None)}
#: FNV ETYP equipment types of consumables.
ETYP_CHEM, ETYP_STIMPAK, ETYP_ALCOHOL = 10, 11, 13
#: Template subrecords a consumable takes, in vanilla's order around its own.
PREVIEW, SOUNDS = (b'PTRN',), (b'YNAM', b'ZNAM', b'CUSD')
AMMO_TEMPLATE = 'Ammo556'
#: FO4 AMMO DNAM: its projectile's FormID comes first, then its flags (Not Playable 0x2).
PROJECTILE_SIZE, FO4_AMMO_NOT_PLAYABLE = 4, 0x2
#: FNV ALCH ENIT flags -> FO4's: no auto-calc and food keep their bit, medicine moves.
FNV_MEDICINE, FO4_MEDICINE = 0x4, 0x10000
#: Fallout4.esm default object -> the FNV item the engine reads in its place.
DEFAULT_OBJECTS = {'StimpackObject_DO': 'Stimpak', 'RadAwayObject_DO': 'RadAway', 'RadXObject_DO': 'RadX'}
#: derive_formid sites (key: FNV FormID).
SITES = {'ALCH': 'FNV ALCH', 'AMMO': 'FNV AMMO'}


class Consumables:
    """FO4 consumables and ammunition, each written once through a cell builder."""

    def __init__(self, builder, helper_index: int):
        """Index Fallout4.esm's records the conversions draw on."""
        self.builder = builder
        wanted = {*WANTED, AMMO_TEMPLATE, *(t for t, _ in CATEGORIES.values()),
                  *(k for _, k in CATEGORIES.values() if k)}
        self.vanilla, self.fnv = {}, _fnv_consumables()
        self.projectiles, self.pending, self.fired_by, chems, names, shapes = {}, {}, {}, {}, {}, {}
        values, self.defaults, self.effect_keywords = {}, {}, {}
        for rec, _ in walk(builder.fo4, b'MGEF', b'ALCH', b'AMMO', b'KYWD', b'BOOK', b'GLOB', b'QUST', b'SPEL', b'AVIF',
                           b'DFOB'):
            subs = dict(subrecords(rec.body))
            edid = subs.get(b'EDID', b'').rstrip(b'\0').decode()
            if rec.sig == b'AMMO':
                self.projectiles[rec.form_id] = subs[b'DNAM'][:PROJECTILE_SIZE]
            if rec.sig == b'MGEF':
                self.effect_keywords[rec.form_id] = (effect_value(subs), _keywords(subs))
            if rec.sig == b'MGEF' and value_key(subs):
                values.setdefault(value_key(subs), rec.form_id)
            if rec.sig == b'DFOB' and edid in DEFAULT_OBJECTS:
                self.defaults[edid] = rec.form_id
            if edid in wanted:
                self.vanilla[edid] = (rec.form_id, subs)
            if rec.sig == b'ALCH' and edid in COUNTERPARTS.values():
                chems[edid] = list(subrecords(rec.body))
            if edid in SHAPES:
                shapes[edid] = list(subrecords(rec.body))
            names[rec.form_id] = edid
        self.effects = Effects(builder, helper_index, self.vanilla, builder.hardcore, values)
        self.poisons = WeaponPoisons(builder, builder.export_dir)
        self.addictions = Addictions(builder, chems, names, shapes)

    def alch(self, fnv: int, rec: dict) -> 'int | None':
        """The FO4 consumable for FNV ALCH `rec` (FormID `fnv`), its script kept, written when its effects' tests can be
        (Effects.when_ready); one only ever put in an inventory has no model, as vanilla's survival effects.
        See: docs/fork/fo4_pipeline.md#consumable-scripts
        """
        model, bounds = self.builder.mesh(rec['Model.MODL']) if 'Model.MODL' in rec else ('', None)
        fnv_flags = int(rec.get('ENIT.Flags', 0))
        flags = (fnv_flags & 0x3) | (FO4_MEDICINE if fnv_flags & FNV_MEDICINE else 0)
        etyp, sound, withdrawal, chance = self.fnv.get(fnv, (None, '', '', 0.0))
        name, keyword = CATEGORIES[_category(etyp, sound)]
        addiction = self.addictions.apply(withdrawal, chance) or bytes(8)
        template = self.vanilla[name][1]
        item = self.builder.writer.derive_formid(SITES['ALCH'], fnv)
        self.builder.items.writing(fnv, item)
        script = self.builder.scripts.vmad(int(rec['SCRI'], 16)) if 'SCRI' in rec else b''
        body = pack_subrecord('EDID', f'FNV_{rec["EditorID"]}\0'.encode())
        body += (pack_subrecord('VMAD', script) if script else b'') + _obnd(bounds, rec)
        body += _copied(template, PREVIEW) + pack_subrecord('FULL', (rec.get('FULL', '') + '\0').encode())
        keywords = [self.vanilla[keyword][0]] if keyword else []
        body += pack_keywords(keywords + [self.builder.type_keywords.keyword(k) for k in flag_keywords(fnv_flags)])
        body += (pack_subrecord('MODL', (model + '\0').encode()) if model else b'') + _copied(template, SOUNDS)
        sound = template[b'ENIT'][16:20] if b'ENIT' in template else bytes(4)
        body += pack_subrecord('DATA', struct.pack('<f', float(rec.get('DATA.Weight', 0.0))))
        body += pack_subrecord('ENIT', struct.pack('<iI', int(rec.get('ENIT.Value', 0)), flags) + addiction + sound)
        poison = self.poisons.effects(rec, item)
        pairs = [] if poison else self.effects.pairs(rec)
        self.effects.when_ready(lambda: self._write('ALCH', fnv, body + (poison or self.effects.subs(rec, pairs)),
                                                    quest_item(rec)))
        return item

    def ammo(self, fnv: int, rec: dict) -> 'int | None':
        """The FormID of the FO4 ammunition for FNV AMMO `rec` (FormID `fnv`) on FO4's 5.56 round, with FNV's
        short name (ONAM, else its name), written by write_ammo; None without a model."""
        if 'Model.MODL' not in rec:
            return None
        model, bounds = self.builder.mesh(rec['Model.MODL'])
        template = self.vanilla[AMMO_TEMPLATE][1]
        name = (rec.get('FULL', '') + '\0').encode()
        body = pack_subrecord('EDID', f'FNV_{rec["EditorID"]}\0'.encode()) + _obnd(bounds, rec)
        body += pack_subrecord('FULL', name) + pack_subrecord('MODL', (model + '\0').encode())
        body += _copied(template, (b'YNAM', b'ZNAM')) + pack_keywords(_keywords(template))
        body += pack_subrecord('DATA', struct.pack('<If', int(rec.get('DATA.Value', 0)),
                                                   float(rec.get('DATA.Weight', 0.0))))
        short = (rec.get('ONAM') or rec.get('FULL', '')) + '\0'
        hidden = bool(int(rec.get('DATA.Flags', 0) or 0) & FNV_AMMO_NON_PLAYABLE)
        self.pending[fnv] = (body, pack_subrecord('ONAM', short.encode()), hidden)
        return self.builder.writer.derive_formid(SITES['AMMO'], fnv)

    def fired_from(self, ammo: int, weapon: int, fo4_ammo: int) -> None:
        """Creature gun `weapon` fires `ammo` on a gun loaded with `fo4_ammo`."""
        self.fired_by.setdefault(ammo, {})[weapon] = fo4_ammo

    def write_ammo(self) -> None:
        """Write every ammunition ammo() made, its DNAM the 5.56 round's firing its creature gun's projectile
        (fired_from), else its own (spike.projectiles), else the 5.56 round's; Non-Playable (record and DNAM flags,
        as Fallout4.esm pairs them) when FNV's is.
        See: docs/fork/fo4_pipeline.md#nv-ammo
        See: docs/fork/fo4_pipeline.md#non-playable-items
        """
        template = self.vanilla[AMMO_TEMPLATE][1][b'DNAM']
        default = template[:PROJECTILE_SIZE]
        for fnv, (head, tail, hidden) in sorted(self.pending.items()):
            guns, own = self.fired_by.get(fnv, {}), self.builder.projectiles.ammo(fnv)
            projectile = (self.projectiles.get(guns[min(guns)], default) if guns
                          else struct.pack('<I', own) if own is not None else default)
            rest = template[PROJECTILE_SIZE:]
            rest = bytes([rest[0] | FO4_AMMO_NOT_PLAYABLE]) + rest[1:] if hidden else rest
            dnam = pack_subrecord('DNAM', projectile + rest)
            self._write('AMMO', fnv, head + dnam + tail, NON_PLAYABLE_RECORD if hidden else 0)

    def write_default_objects(self) -> None:
        """Override each DEFAULT_OBJECTS record whose FNV item was made, to name it.
        See: docs/fork/fo4_replacements.md#engine-items
        """
        items = self.builder.items
        for edid, fid in sorted(self.defaults.items()):
            item = items.made.get(items.names.get(DEFAULT_OBJECTS[edid].lower()))
            if item is None:
                continue
            body = pack_subrecord('EDID', edid.encode() + b'\0') + pack_subrecord('DATA', struct.pack('<I', item))
            self.builder.writer.add_record('DFOB', pack_fo4_record('DFOB', fid, 0, body))
            self.builder.counts['DFOB (aid items)'] += 1

    def _write(self, sig: str, fnv: int, body: bytes, flags: int = 0) -> int:
        """Add a `sig` record with `body` and record `flags` on its hashed FormID; the FormID."""
        fid = self.builder.writer.derive_formid(SITES[sig], fnv)
        self.builder.writer.add_record(sig, pack_fo4_record(sig, fid, flags, body))
        self.builder.counts[sig] += 1
        return fid


def _keywords(template: dict) -> list:
    """The template's KWDA keywords."""
    data = template.get(b'KWDA', b'')
    return list(struct.unpack(f'<{len(data) // 4}I', data))


def _copied(template: dict, tags: tuple) -> bytes:
    """The template's subrecords `tags` it has, in that order."""
    return b''.join(pack_subrecord(t.decode(), template[t]) for t in tags if t in template)


def _fnv_consumables() -> dict:
    """{FNV ALCH FormID: (ETYP, consume sound EditorID, withdrawal spell EditorID, addiction chance)}: fields the
    export drops, read from FalloutNV.esm."""
    names = {rec.form_id: (first_sub(rec.body, b'EDID') or b'').rstrip(b'\0').decode()
             for rec, _ in source_walk(b'SOUN', b'SPEL')}
    out = {}
    for rec, _ in source_walk(b'ALCH'):
        subs = dict(subrecords(rec.body))
        etyp = struct.unpack('<i', subs[b'ETYP'])[0] if b'ETYP' in subs else None
        enit = subs.get(b'ENIT', b'')
        withdrawal, chance, sound = struct.unpack_from('<IfI', enit, 8) if len(enit) >= 20 else (0, 0.0, 0)
        out[rec.form_id] = (etyp, names.get(sound, ''), names.get(withdrawal, ''), chance)
    return out


def _category(etyp: 'int | None', sound: str) -> str:
    """A consumable's CATEGORIES key from FNV's equipment type and consume sound (NPCHumanDrinkingSoda...)."""
    if 'Comic' in sound:
        return 'paper'
    if 'Drinking' in sound:
        return 'alcohol' if etyp == ETYP_ALCOHOL else 'drink'
    if 'Stimpak' in sound or etyp == ETYP_STIMPAK:
        return 'stimpak'
    if etyp == ETYP_ALCOHOL:
        return 'alcohol'
    return 'chem' if etyp == ETYP_CHEM or 'Using' in sound or 'Mentats' in sound else 'food'


def _obnd(bounds, rec: dict) -> bytes:
    """OBND from the converted mesh, else the FNV record's."""
    box = bounds or tuple(int(rec.get(f'OBND.{k}', 0)) for k in ('X1', 'Y1', 'Z1', 'X2', 'Y2', 'Z2'))
    return pack_subrecord('OBND', struct.pack('<6h', *box))
