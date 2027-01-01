"""FNV weapons (WEAP) and armor (ARMO) as FO4 records, for the cell spike.

Each converted piece the replacement table (spike.replacements) gives a
Fallout4.esm `stats` or `fnv` target is a copy of that record, so it keeps
its models, animations, sounds, keywords and mod templates, with FNV's
name, value and weight over them (`item` targets are the records
themselves, spike.items). A weapon also takes FNV's base damage, and a gun
FNV's magazine size and ammunition (when it converts), and a gun not a creature's
FNV's projectile and projectile count (spike.projectiles); the entry's `mods`
replace its default parts. In `fnv` mode a melee weapon shows FNV's own
mesh (nif.weapon), on the template's animations, without its mods; a gun
is written on the FO4 gun held, fired and laid out most like it
(spike.gun_choice; the target when none matches) and shows its mesh on that
gun's receiver skeleton, through copies of its default mods (spike.guns,
experimental); so does headgear FNV draws in
its head's frame or skins to its head bone (nif.headgear; a worn mesh of its
own per slots), through its own armor addon (ARMA) with FNV's slots and the
template addon's races, and an FNV outfit (a skinned upper-body mesh) moved
onto FO4's body (nif.outfit), through its own addon with the template
addon's slots and races and FNV's sleeves in first person; FNV's alternate
textures, which tell variants apart on one mesh, become material swaps
(MSWP) on its models. A piece FNV gives no world model keeps the template's;
one no FNV-mesh path takes keeps all its models, both counted. Armor's FO4
armor rating is its DT, unscaled (FO3 armor has none: 0), its DR an enchantment
raising FNV_DR, and it drops the template's resistances. Condition and the template's scripts
are dropped; the piece carries FNV's own script instead (a faction outfit's
equip events). An FNV piece the table does not name is skipped and counted.
FormIDs are hashed from FNV's (SITES), so no other record's id moves.

See: docs/fork/fo4_spikes.md#spike-4-equipment
See: docs/fork/fo4_spikes.md#spike-4-melee
See: docs/fork/fo4_spikes.md#spike-4-headgear
See: docs/fork/fo4_spikes.md#spike-4-outfits
"""

import functools
import struct

from fo4_import.spike.type_tests import ARMO_KEYWORDS_AFTER, with_keywords, without_keyword
from fo4_import.spike.ammo_mods import AmmoMods
from fo4_import.spike.condition import FLAGS1_AT, NON_PLAYABLE_ARMOR, NON_PLAYABLE_WEAPON, Condition, ammo_use
from fo4_import.base import strings
from fo4_import.base.armor_addon import CHILD_RACES, addon_races, child_addon, with_addon
from fo4_import.base.install import source_walk
from fo4_import.base.source_fault import SourceFault, count, without_fault
from fo4_import.base.writer import pack_fo4_record
from fo4_import.nif import headgear, outfit, weapon
from fo4_import.pipeline.elric_cache import mesh_bytes, write_new
from fo4_import.pipeline.mesh_cache import files_of
from fo4_import.pipeline.work_cache import cached
from fo4_import.pipeline import player_body
from fo4_import.pipeline.work_pool import fill
from fo4_import.spike.outfit_parts import OutfitParts, addon_subs
from fo4_import.spike.item_meshes import (ARMOR, FIST, SEXES, UPPER_BODY, WEAPON, WHOLE, ItemMeshes, accessory_slots,
                                          biped_flags, model_sexes, runner, worn_models)
from fo4_import.spike.gun_choice import (DNAM_FLAGS, FO4_AUTOMATIC, FO4_NOT_PLAYABLE, NON_PLAYABLE_RECORD, fnv_wants,
                                         paced)
from fo4_import.spike.weapon_checks import WeaponChecks
from fo4_import.spike.weapon_routes import WeaponRoutes, anim_type, attack_gear, own_gun
from fo4_import.spike.creature_gear import ROUTE as GEAR_ROUTE, CreatureGear
from fo4_import.spike.master_weapons import MasterWeapons
from fo4_import.spike.aim_models import AimModels
from fo4_import.spike.armor_foley import ArmorFoley, default_steps, without_slot
from fo4_import.spike.weapon_vats import WeaponVats
from fo4_import.spike.fists import Fists
from fo4_import.spike.guns import AMMO_PROPERTIES, PROP_OVERRIDE_PROJECTILE, Guns
from fo4_import.spike.melee_anims import MeleeAnims
from fo4_import.spike.mutant_subgraphs import write_mutant_subgraphs
from fo4_import.spike.projectiles import FNAM_OVERRIDE
from fo4_import.spike.attack_spells import ENIT_ARMOR, ENIT_WEAPON, AttackSpells, pack_explosion_ench
from fo4_import.spike.consumable_effects import effect_pair
from fo4_import.spike.combat_feel import fo4_setting
from fo4_import.spike.derived_stats import body_armor_keyword
from fo4_import.spike.script_effects import DELIVERY
from script_convert.weapon_hits import EFFECT
from fo4_import.spike.weapon_mods import WeaponMods
from fo4_import.spike.replacements import Replacement, Rules
from fo4_import.spike import records as R
from fo4_import.spike.alternates import look, placed_looks, texture_sets
from fo4_import.spike.statics import stage_files, write_static
from fo4_import.pipeline.export_index import export_records, own_records
from record_convert.base.plugin_reader import first_sub, subrecords, walk
from record_convert.base.writer import pack_string_subrecord, pack_subrecord
from record_convert.record_types.equipment_falloutnv import WEAPON_ANIM_LISTS

#: derive_formid sites (key: FNV FormID).
SITES = {'WEAP': 'FNV WEAP', 'ARMO': 'FNV ARMO', 'ARMA': 'FNV ARMA', 'MSWP': 'FNV MSWP'}
#: The route of a weapon a master's build made (Equipment._taken).
MASTER_ROUTE = 'as its master made it'
#: derive_formid site of a weapon's on-hit enchantment (key: the FNV weapon's EditorID).
HIT_SITE = 'FNV weapon hit'
#: derive_formid site of an armor's DR enchantment (key: the FNV armor's FormID); the actor value carrying FNV's DR.
RESIST_SITE, FNV_DR = 'FNV armor DR', 'FalloutDamageResist'
#: derive_formid site of the object effect of an armor with FNV's own effects but no DR (key: its FNV FormID).
EFFECT_SITE = 'FNV armor effect'
#: FNV ENIT Type of an apparel enchantment.
APPAREL = '3'
#: FO4 ARMO subrecords before its object effect (EITM).
BEFORE_EITM = (b'EDID', b'VMAD', b'OBND', b'PTRN', b'FULL')
#: FO4 WEAP DNAM offsets: ammo, capacity, animation type, weight, value, base damage.
DNAM_AMMO, DNAM_CAPACITY, DNAM_ANIM, DNAM_WEIGHT, DNAM_VALUE, DNAM_DAMAGE = 0, 52, 54, 59, 63, 67
#: FO4 WEAP DNAM Min Range, Max Range (two floats: damage falloff); FNV WEAP DNAM's, which its AI picks a gun by.
DNAM_RANGES, FNV_DNAM_RANGES = 16, 44
#: FO4 WEAP DNAM Damage - OutOfRange Mult, and a gun's: FNV's guns lose no damage with distance.
DNAM_OUT_OF_RANGE, NO_FALLOFF = 32, 1.0
#: FO4 WEAP DNAM animation type of a gun; of a grenade and a mine.
ANIM_GUN, ANIM_THROWN = 9, (10, 11)
#: NPCs Use Ammo: the same bit in FNV's WEAP DNAM Flags2 and FO4's WEAP DNAM flags (xEdit's definitions).
NPCS_USE_AMMO = 0x2
#: FO4 WEAP DNAM Reach (a float times fCombatDistance); the animation types below Bow are melee.
DNAM_REACH, ANIM_BOW = 12, 7
#: FO4 WEAP DNAM Stagger (u32 enum) and its None: FNV's WEAP has no stagger and no hit staggers.
DNAM_STAGGER, NO_STAGGER = 124, 0
#: FNV WEAP DNAM On Hit (u32; records.ON_HIT_AT, its values are the same).
FNV_ON_HIT_AT = 52
#: The game setting both games multiply a melee weapon's reach by.
REACH_SETTING = 'fCombatDistance'
#: Template subrecords a copy leaves out: scripts, armor's resistances, naming rules (they add words to FNV's name).
DROPPED = (b'VMAD', b'DAMA', b'INRD')
#: A piece on FNV's own mesh drops the template's model data (an armor's female world model too) and mod templates.
OWN_MODEL_DROPPED = (b'MODT', b'MO2T', b'MO2S', b'MOD4', b'MO4T', b'MO4S', b'MO4C', b'MO4F')
#: An armor's world model data and swap, kept with the template's world model when FNV has none.
WORLD_MODEL_DATA = (b'MO2T', b'MO2S')
TEMPLATES = (b'OBTE', b'STOP')
#: Fallout 4's keyword opening the inspect screen on pickup, on 30 of its named weapons: never a converted one's.
FEATURED = 'FeaturedItem'
#: What a gun on its own mesh leaves of its template's: the object effect (the Flamer's burn, the Railway Rifle's stagger).
OWN_GUN_DROPPED = (b'EITM',)
#: WEAP NPC Add Ammo List: the ammo a living actor gets with the weapon.
NPC_AMMO = b'LNAM'
#: Armor addon subrecords copied from the template's: race, priorities, additional races.
ADDON_KEPT = (b'RNAM', b'DNAM')
#: _own_models()'s key of an armor's child addon, and that addon's derive_formid key.
CHILD_ADDON, CHILD_KEY = 'child addon', '{:08X} child'
#: _own_models()'s keys of an outfit's addon of movement sounds (armor_foley) and of its pieces' (outfit_parts).
FOLEY_ADDON, PART_ADDONS = 'foley addon', 'part addons'
#: FNV biped bits of the hands (shown in first person too).
HANDS = 0x8 | 0x10
#: FO4 armor addon model subrecords: third person male, female; first person male, female.
THIRD_PERSON, FIRST_PERSON = (b'MOD2', b'MOD3'), (b'MOD4', b'MOD5')
#: FNV ARMO alternate textures: male worn, male world, female worn model.
FNV_WORLD_SWAP, FNV_WORN_SWAP = b'MO2S', dict(zip(SEXES, (b'MODS', b'MO3S')))
#: FNV ARMO worn model (male, female) -> its FaceGen flags, and their Head bit: drawn in the head's frame.
WORN_FLAGS, FITTED_TO_HEAD = {b'MODL': b'MODD', b'MOD3': b'MOSD'}, 0x1
#: FO4 model subrecord -> the material swap subrecord after it.
SWAP_OF = {b'MOD2': b'MO2S', b'MOD3': b'MO3S', b'MOD4': b'MO4S', b'MOD5': b'MO5S'}
#: Localized subrecords: Fallout4.esm stores a string ID, a copy the text.
LOCALIZED = (b'FULL', b'DESC')
#: FNV ARMO DNAM: DR (int16, times DR_SCALE) at 0, DT (float) at DT_AT when it is that long.
DR_SCALE, DT_AT = 100, 4
#: FNV ARMO BMDT offset of its General Flags (after the uint32 biped flags).
BMDT_GENERAL_AT = 4


def _edid(subs: list) -> str:
    """The EditorID in a subrecord list."""
    return dict(subs).get(b'EDID', b'').rstrip(b'\0').decode('cp1252')


def default_entry(rec: dict, rules: Rules) -> 'Replacement | None':
    """An unlisted FNV armor's entry from the table's `rules`, or a weapon's by its animation type unless it is a
    gun with a model (spike.gun_choice builds those first) or creature attack gear (weapon_routes); else None."""
    if rec.get('Signature') == 'WEAP':
        return None if own_gun(rec) or attack_gear(rec) else rules.weapon.get(anim_type(rec))
    covers = biped_flags(rec) if rec.get('Signature') == 'ARMO' else 0
    return next((entry for bits, entry in rules.armor if covers & bits), None)


def _sex_suffix(sex: str) -> str:
    """A worn mesh's file name suffix for `sex`: none for male."""
    return '' if sex == SEXES[0] else f'_{sex}'


def _on_template(rec: dict) -> str:
    """Why no FNV-mesh path takes FNV armor `rec`: no worn model, headgear not drawn on the head, a rigid upper
    body, or slots neither headgear nor upper body."""
    flags = int(rec.get('BMDT.BipedFlags', 0))
    if not worn_models(rec)[SEXES[0]]:
        return 'no FNV worn model'
    if headgear.slots(flags):
        return 'headgear not on the head'
    return 'rigid upper body' if flags & UPPER_BODY else 'other slots'


def _dropped(own: 'dict | None', subs: dict) -> tuple:
    """Template subrecords an armor copy with `subs` leaves out: none on the template's models (`own` None); with
    no addon (_unshown) its addon and world model too; else its model data, its world model's kept when FNV has
    none."""
    if own is None:
        return ()
    if b'MODL' not in own:
        return OWN_MODEL_DROPPED + (b'INDX', b'MODL', b'MOD2')
    return tuple(s for s in OWN_MODEL_DROPPED if b'MOD2' in subs or s not in WORLD_MODEL_DATA)


def _bod2(slots: tuple) -> bytes:
    """BOD2: the FO4 biped slots (30 and up) as flag bits."""
    return struct.pack('<I', sum(1 << (slot - 30) for slot in set(slots)))


def _with_slots(bod2: bytes, slots: tuple) -> bytes:
    """`bod2` covering `slots` as well."""
    return struct.pack('<I', struct.unpack('<I', bod2)[0] | struct.unpack('<I', _bod2(slots))[0])


def _fnv_fields() -> dict:
    """{FNV FormID: fields the export drops}, read from FalloutNV.esm: a weapon's ammo (NAM0), min/max range
    and On Hit; an armor's value, health, weight (DATA), its DNAM's DT (dt; FO3's DNAM has none: 0) and DR (resist), its game's armor rating
    (rating: FNV's DT, FO3's DR), object effect (ench: EITM, 0 without), alternate textures and worn models it does
    not fit to the head (unfitted). An ammo form list (FLST) gives its first entry.
    See: docs/fork/fo4_pipeline.md#fo3-armor-dr
    """
    lists = {rec.form_id: first_sub(rec.body, b'LNAM') for rec, _ in source_walk(b'FLST')}
    out = {}
    for rec, _ in source_walk(b'WEAP', b'ARMO', b'ARMA'):
        ammo, data, dnam = (first_sub(rec.body, t) for t in (b'NAM0', b'DATA', b'DNAM'))
        if rec.sig == b'WEAP':
            fid = struct.unpack('<I', ammo)[0] if ammo else None
            fields = {'ammo': struct.unpack('<I', lists[fid])[0] if lists.get(fid) else fid} if ammo else {}
            fields.update(record_flags(rec))
            if dnam and len(dnam) >= FNV_ON_HIT_AT + 4:
                fields['ranges'] = struct.unpack_from('<2f', dnam, FNV_DNAM_RANGES)
                fields['on hit'] = struct.unpack_from('<I', dnam, FNV_ON_HIT_AT)[0]
            out.update({rec.form_id: fields} if fields else {})
        elif rec.sig == b'ARMO' and data and dnam:
            value, health, weight = struct.unpack_from('<iif', data)
            fnv, dr = len(dnam) >= DT_AT + 4, struct.unpack_from('<h', dnam)[0] / DR_SCALE
            dt = struct.unpack_from('<f', dnam, DT_AT)[0] if fnv else 0.0
            eitm, bmdt = first_sub(rec.body, b'EITM'), first_sub(rec.body, b'BMDT') or bytes(BMDT_GENERAL_AT + 1)
            out[rec.form_id] = {'value': value, 'weight': weight, 'dt': dt, 'rating': dt if fnv else dr,
                                'class': body_armor_keyword(struct.unpack_from('<I', bmdt)[0], bmdt[BMDT_GENERAL_AT]),
                                'health': health, 'resist': dr, 'ench': struct.unpack('<I', eitm)[0] if eitm else 0,
                                **record_flags(rec), 'unfitted': unfitted(rec),
                                'alternates': alternates(rec)}
        elif rec.sig == b'ARMA' and (found := alternates(rec)):
            out[rec.form_id] = {'alternates': found}
    return out


def alternates(rec) -> dict:
    """{subrecord: its look} of FNV ARMO or ARMA source `rec`'s alternate textures."""
    return {sig: look(first_sub(rec.body, sig), texture_sets())
            for sig in (FNV_WORLD_SWAP, *FNV_WORN_SWAP.values()) if first_sub(rec.body, sig)}


def unfitted(rec) -> set:
    """FNV ARMO source `rec`'s worn models not fitted to the head, lower case."""
    worn = {model: first_sub(rec.body, model) for model in WORN_FLAGS}
    return {path.rstrip(b'\0').decode('cp1252').lower() for model, path in worn.items()
            if path and not (first_sub(rec.body, WORN_FLAGS[model]) or b'\0')[0] & FITTED_TO_HEAD}


def non_playable(rec) -> dict:
    """{'non_playable': True} when FNV WEAP or ARMO source record `rec` is flagged Non-Playable; else {}."""
    tag, at, bit = ((b'DNAM', FLAGS1_AT, NON_PLAYABLE_WEAPON) if rec.sig == b'WEAP'
                    else (b'BMDT', BMDT_GENERAL_AT, NON_PLAYABLE_ARMOR))
    body = first_sub(rec.body, tag) or b''
    return {'non_playable': True} if len(body) > at and body[at] & bit else {}


def record_flags(rec) -> dict:
    """The _fnv_fields of source `rec` that become record flags.
    See: docs/fork/fo4_pipeline.md#quest-items
    """
    return {**non_playable(rec), **({'quest_item': R.QUEST_ITEM} if rec.flags & R.QUEST_ITEM else {})}


def playability(sig: str, subs: list, fields: dict) -> tuple:
    """(record flags, `subs`) of a `sig` copy of an FNV item with `fields` (_fnv_fields): a WEAP or ARMO is Non-Playable
    when the FNV item is (hidden from loot and barter), a weapon in its DNAM too, as Fallout4.esm pairs them; and a
    quest item when the FNV item is.
    See: docs/fork/fo4_pipeline.md#non-playable-items
    """
    quest = fields.get('quest_item', 0) if sig in ('WEAP', 'ARMO') else 0
    if sig not in ('WEAP', 'ARMO') or not fields.get('non_playable'):
        return quest, subs
    return NON_PLAYABLE_RECORD | quest, [(s, _not_playable(b) if sig == 'WEAP' and s == b'DNAM' else b) for s, b in subs]


def melee_reach(dnam: bytearray, rec: dict, scale: float) -> None:
    """Sets melee `dnam`'s Reach to FNV `rec`'s times `scale`; 0 keeps the template's."""
    reach = float(rec.get('DATA.Reach', 0) or 0)
    if dnam[DNAM_ANIM] < ANIM_BOW and reach > 0:
        struct.pack_into('<f', dnam, DNAM_REACH, reach * scale)


def magazine_shots(rec: dict) -> int:
    """FO4's magazine of FNV WEAP `rec`: its clip's rounds over rounds per shot.
    See: docs/fork/fo4_condition.md#ammo-use
    """
    return int(rec.get('DATA.ClipSize', 0) or 0) // ammo_use(rec)


def npc_ammo(dnam: bytearray, rec: dict) -> None:
    """Sets `dnam`'s NPCs Use Ammo flag to FNV WEAP `rec`'s."""
    flags = struct.unpack_from('<I', dnam, DNAM_FLAGS)[0] & ~NPCS_USE_AMMO
    own = int(rec.get('DNAM.Flags2', 0) or 0) & NPCS_USE_AMMO
    struct.pack_into('<I', dnam, DNAM_FLAGS, flags | own)


def left_behind(template: dict, dnam: bytearray, own: 'int | None') -> tuple:
    """(part properties, subrecords) weapon copy `dnam` leaves of its `template`: the parts' projectile when it has its
    `own`; their ammo, and the NPC Add Ammo List, when it loads another ammo.
    See: docs/fork/fo4_weapon_routes_plan.md#template-leaks
    """
    projectile = frozenset({PROP_OVERRIDE_PROJECTILE} if own is not None else ())
    if dnam[DNAM_AMMO:DNAM_AMMO + 4] == template[b'DNAM'][DNAM_AMMO:DNAM_AMMO + 4]:
        return projectile, ()
    return projectile | AMMO_PROPERTIES, (NPC_AMMO,)


def _not_playable(dnam: bytes) -> bytes:
    """FO4 WEAP `dnam` with its Not Playable flag set."""
    flags = struct.unpack_from('<I', dnam, DNAM_FLAGS)[0] | FO4_NOT_PLAYABLE
    return dnam[:DNAM_FLAGS] + struct.pack('<I', flags) + dnam[DNAM_FLAGS + 4:]


class Equipment:
    """FO4 weapons and armor, each written once through a cell builder (its items convert the ammunition)."""

    def __init__(self, builder):
        """Index the Fallout4.esm templates the table names, their strings and FNV's dropped fields."""
        self.builder, self.fnv, self.strings, self.table = builder, _fnv_fields(), strings.fallout4(), builder.table
        hung = frozenset().union(*(fields.get('unfitted', ()) for fields in self.fnv.values()))
        self.meshes = ItemMeshes(builder.export_dir, player_body.files(), hung)
        self.pieces = OutfitParts(builder.counts, self.meshes, self._write_piece)
        self.statics, self.poses, self.worn_paths = {}, {}, {}
        self.ahead, self.gear, self.theirs = set(), CreatureGear(self._write_gear), {}
        self.guns = Guns(builder, self.strings)
        self.melee = MeleeAnims(builder, self.guns)
        self.fists = Fists(builder.export_dir, builder.data_dir, lambda *made: self.meshes.worn_body(*made, SEXES[0], False))
        self.weapon_mods, self.masters = WeaponMods(builder, self.guns.mods), MasterWeapons(
            builder, SITES['WEAP'], self.fists.models)
        self.by_anim = {kind: set() for kind in WEAPON_ANIM_LISTS}
        self.weapon_ammo, self.creature_guns, self.fired, self.swaps = {}, {}, {}, set()
        rules = self.table.rules
        wanted = {r.edid for r in [*self.table.values(), *(e for _, e in rules.armor), *rules.weapon.values()]
                  if r.base and r.mode != 'item'}
        self.routes = WeaponRoutes(self.table, export_records(builder.export_dir, 'WEAP'), builder.counts,
                                   self.fists.models)
        self.checks = WeaponChecks(self.guns, self.routes.listed)
        self.vanilla, self.addons = {}, {}
        for rec, _ in walk(builder.fo4, b'WEAP', b'ARMO', b'ARMA'):
            subs = list(subrecords(rec.body))
            if rec.sig == b'ARMA':
                self.addons[rec.form_id] = subs
            elif _edid(subs) in wanted:
                self.vanilla[_edid(subs)] = subs
            if rec.sig == b'WEAP' and rec.flags & NON_PLAYABLE_RECORD:
                self.vanilla[_edid(subs)], self.gear.names[rec.form_id] = subs, _edid(subs)
        self.ammo_mods = AmmoMods(builder)
        self.condition = Condition(builder, self.weapon_mods.condition_marks, self.weapon_mods.regen_marks)
        self.vats, self.aims, self.foley = WeaponVats(builder), AimModels(builder), ArmorFoley(builder)
        self.reach_scale = self.vats.settings[REACH_SETTING] / fo4_setting(builder.fo4, REACH_SETTING)
        self.enchantments = {int(r['FormID'], 16): r for r in export_records(builder.export_dir, 'ENCH')}
        self.unwritten, self.hits, self.spells, self.perks_written, self.scripted = [], [], None, False, {}
        self.weight_speed = builder.combat.weight_speed

    def _entry(self, rec: dict):
        """FNV `rec`'s Fallout4.esm-copy entry (a weapon's route's), or None."""
        entry = self.routes.entry(rec) if rec.get('Signature') == 'WEAP' else (
            self.table.get(rec.get('EditorID')) or default_entry(rec, self.table.rules))
        return entry if entry and entry.base and entry.mode != 'item' and entry.edid in self.vanilla else None

    def draws_on(self, rec: dict, race: int) -> bool:
        """Whether FNV armor `rec`'s FO4 copy has an addon for FO4 `race`: its template's addon races, which every
        copy keeps, or a child's own on FNV's meshes; False for no copy (none, or an `item` stand-in).
        See: docs/fork/fo4_pipeline.md#child-bodies
        """
        entry = self._entry(rec)
        addons = [struct.unpack('<I', b)[0] for s, b in self.vanilla[entry.edid] if s == b'MODL'] if entry else []
        if entry and entry.mode == 'fnv' and race in CHILD_RACES:
            return bool(without_fault(self.meshes.for_child, rec))
        return any(race in addon_races(self.addons.get(addon, ())) for addon in addons)

    def _template(self, rec: dict) -> 'dict | None':
        """{sig: body} of the Fallout4.esm record FNV `rec` is written on, or None."""
        entry = self._entry(rec)
        return dict(self.vanilla[entry.edid]) if entry else None

    def _copy(self, rec: dict, data: dict, templates: 'list | None' = None, drop: tuple = (),
              source: 'list | None' = None) -> list:
        """The template's subrecords (`source`, else its entry's) for FNV `rec`: EDID, the first FULL and
        `data` {sig: bytes} replaced (each once), the other localized strings as their text, `drop` left out;
        `templates` (subrecords) replaces its mod templates (OBTE ... STOP) when given."""
        named, skipping, used, out = False, False, set(), []
        for sig, body in source or self.vanilla[self._entry(rec).edid]:
            if templates is not None and sig in TEMPLATES:
                out += templates if sig == TEMPLATES[0] else []
                skipping = sig == TEMPLATES[0]
                continue
            if skipping or sig in DROPPED or sig in used or (sig in drop and sig not in data):
                continue
            if sig in data:
                used.add(sig)
                out.append((sig, data[sig]))
                swap = SWAP_OF.get(sig)
                if swap in data and swap not in used:
                    used.add(swap)
                    out.append((swap, data[swap]))
                continue
            if sig == b'EDID':
                out += [(sig, f'FNV_{rec["EditorID"]}\0'.encode())] + self._script(rec)
                continue
            if sig == b'FULL' and not named:
                body, named = (rec.get('FULL', '') + '\0').encode(), True
            elif sig in LOCALIZED:
                body = self.strings.get(struct.unpack('<I', body)[0], b'') + b'\0'
            out.append((sig, body))
        return out

    def _script(self, rec: dict) -> list:
        """[(VMAD, FNV `rec`'s converted script attached and filled)]; [] without one, or for a weapon's on-hit
        script, which its enchantment runs (_hit_effect). From here on `rec` reads as its FormID, which its script
        or its enchantment's may name; not a creature's built-in weapon, never an item.
        See: docs/fork/fo4_pipeline.md#item-own-script
        """
        if not (rec.get('SCRI') or rec.get('EITM')):
            return []
        fnv = int(rec['FormID'], 16)
        if fnv not in self.gear.made:
            self.builder.items.writing(fnv, self.builder.writer.derive_formid(SITES[rec['Signature']], fnv))
        if not rec.get('SCRI') or self._on_hit(rec):
            return []
        vmad = self.builder.scripts.vmad(int(rec['SCRI'], 16))
        return [(b'VMAD', vmad)] if vmad else []

    def _on_hit(self, rec: dict) -> 'str | None':
        """The converted script FNV weapon `rec` runs on what it hits (an effect script: weapon_hits); None."""
        if not rec.get('SCRI') or rec.get('Signature') != 'WEAP':
            return None
        scripts = self.builder.scripts
        name = scripts.name(int(rec['SCRI'], 16))
        head = (scripts.dir / f'{name}.psc').read_text(encoding='utf-8').split('\n', 1)[0] if name else ''
        return name if f' extends {EFFECT}' in head else None

    def _hit_effect(self, rec: dict, subs: list) -> list:
        """Weapon copy `subs` with an object effect (EITM, before ETYP, as Fallout4.esm's Cryolator) of what FNV
        weapon `rec` does to what it hits: its on-hit script as one script effect, then its own enchantment's
        effects that convert (AttackSpells, with their conditions), written by write_enchantments; else unchanged.
        See: docs/fork/fo4_pipeline.md#weapon-hits
        """
        name, spell = self._on_hit(rec), self.enchantments.get(int(rec.get('EITM') or '0', 16))
        if name is None and not (spell and self._attack_spells().converts(spell)):
            return subs
        key, pair = f'FNV_{rec["EditorID"]}Hit', b''
        if name is not None:
            scripts = self.builder.scripts
            pair = effect_pair(scripts.effects.vmad_effect(key, scripts.vmad(int(rec['SCRI'], 16)), DELIVERY['Touch']),
                               0.0, 0, 0)
        ench = self.builder.writer.derive_formid(HIT_SITE, rec['EditorID'])
        self.enchant(ench, key, pair, spell, ENIT_WEAPON)
        self.builder.counts['weapon on-hit enchantment'] += 1
        subs = [(sig, body) for sig, body in subs if sig != b'EITM']
        at = next((i for i, (sig, _) in enumerate(subs) if sig in (b'ETYP', b'DNAM')), len(subs))
        return subs[:at] + [(b'EITM', struct.pack('<I', ench))] + subs[at:]

    def enchant(self, ench: int, edid: str, pairs: bytes, spell: 'dict | None', enit: bytes) -> None:
        """Have write_enchantments write `ench`: `pairs`, then FNV `spell`'s."""
        self.hits.append((ench, edid, pairs, spell, enit))
        if self.perks_written:
            self.write_enchantments()

    def _attack_spells(self) -> AttackSpells:
        """The AttackSpells weapon enchantments convert through, made on first use."""
        self.spells = self.spells or AttackSpells(self.builder)
        return self.spells

    def _make_ahead(self, sig: str, jobs) -> None:
        """Once a build, before its first `sig` item: have the meshes of `jobs`() that no cache keeps made in worker
        processes (pipeline.work_pool).
        See: docs/fork/fo4_build_speed.md#items-pool
        """
        if sig not in self.ahead:
            self.ahead.add(sig)
            sent = fill(jobs(), self.meshes.prepare, (runner, (self.builder.export_dir, self.meshes.files, self.meshes.hung)),
                        sig)
            self.builder.counts[f'{sig} whose meshes were made in the pool'] += sent

    def _armor_jobs(self) -> list:
        """The plugin's own armors written on their FNV meshes, as ItemMeshes.prepare jobs."""
        entries = ((rec, self._entry(rec)) for rec in own_records(self.builder.export_dir, 'ARMO'))
        own = [rec for rec, entry in entries if entry is not None and entry.mode == 'fnv']
        pieces = {job: None for rec in own for job in self.pieces.jobs(int(rec['FormID'], 16))}
        return [*((ARMOR, rec) for rec in own), *pieces]

    def _weapon_jobs(self) -> list:
        """The plugin's own weapons written on their FNV meshes, as ItemMeshes.prepare jobs, one per mesh and pose: the
        guns Guns.predicted() names, and what _own_mesh() converts."""
        jobs = [(WEAPON, rec['Model.MODL'], None) for _, rec, *_ in self.guns.predicted()]
        for rec in own_records(self.builder.export_dir, 'WEAP'):
            entry = None if own_gun(rec) else self._entry(rec)
            if entry is None or entry.mode != 'fnv':
                continue
            if anim_type(rec) != weapon.FIST:
                jobs += [(WEAPON, rec['Model.MODL'], self._pose(rec))] if 'Model.MODL' in rec else []
                continue
            try:
                parts = self.fists.parts(int(rec['FormID'], 16), rec)
            except SourceFault:
                continue
            jobs += [(FIST, *parts, self.fists.pose)] if parts else []
        return list({repr(job): job for job in jobs}.values())

    def weap(self, fnv: int, rec: dict) -> 'int | None':
        """The FO4 weapon for FNV WEAP `rec` (_taken, else _weapon), listed under its FNV animation type (anim_lists);
        None for a creature's built-in one, which `gear` keeps for scripts and lists (Items.form)."""
        if self.routes.gear(rec):
            fid = self.builder.items.gear[fnv] = self.builder.writer.derive_formid(SITES['WEAP'], fnv)
            self.gear.keep(fnv, rec, fid, self.builder)
            return None
        fid = self._taken(fnv, rec)
        if fid is None:
            self._make_ahead('WEAP', self._weapon_jobs)
            fid = self._weapon(fnv, rec)
        if fid is not None and int(rec.get('DNAM.FalloutAnimType', -1)) in self.by_anim:
            self.by_anim[int(rec['DNAM.FalloutAnimType'])].add(fid)
        return fid

    def _taken(self, fnv: int, rec: dict) -> 'int | None':
        """The masters' weapon of FNV WEAP `rec` used as it is (MasterWeapons), its projectile, ammo and mod items made
        and what a build keeps of each weapon noted, as _weapon() does; None for one this build makes, a creature's
        gun (on a Not Playable FO4 one) among them, whose equip slot and ammo _gun() keeps aside."""
        subs, template = self.masters.subs(fnv, rec), self._template(rec)
        if subs is None or template and struct.unpack_from('<I', template[b'DNAM'], DNAM_FLAGS)[0] & FO4_NOT_PLAYABLE:
            return None
        fid, dnam, mods = self.builder.writer.derive_formid(SITES['WEAP'], fnv), dict(subs)[b'DNAM'], self.weapon_mods.guns
        is_gun, thrown = dnam[DNAM_ANIM] == ANIM_GUN, dnam[DNAM_ANIM] in ANIM_THROWN
        if is_gun or thrown:
            self.builder.projectiles.of(int(rec.get('DNAM.Projectile', '0'), 16), thrown, fid if thrown else 0)
        ammo = self.fnv.get(fnv, {}).get('ammo') if is_gun else None
        for item in [ammo] * bool(ammo) + [slot[1] for slot in (mods[fnv].slots if fnv in mods else ())]:
            self.builder.items.item(item)
        if is_gun:
            self.weapon_ammo[fnv], self.theirs[fnv] = struct.unpack_from('<I', dnam, DNAM_AMMO)[0], rec
        self.routes.note(rec, MASTER_ROUTE, '')
        self._wired(fnv, fid, subs)
        return fid

    def turn(self, fnv: int):
        """Guns.turn() of weapon `fnv`, a _taken() one made here first."""
        if fnv in self.theirs:
            self._weapon(fnv, self.theirs.pop(fnv))
        return self.guns.turn(fnv)

    def _write_gear(self, fnv: int, rec: dict, entry: Replacement) -> None:
        """Write creature gear `rec` (FormID `fnv`) on `entry`."""
        self.routes.decided[fnv] = entry
        self._weapon(fnv, rec)

    def anim_list(self, name: str) -> 'int | None':
        """Weapon list `name`'s FormID (WEAPON_ANIM_LISTS); None for another name."""
        return self.builder.writer.derive_formid('FLST', name) if name in WEAPON_ANIM_LISTS.values() else None

    def write_anim_lists(self) -> None:
        """Write every animation type's list of the converted weapons, empty or not, so a property always binds;
        the subgraph race of the guns on FNV's clips (spike.guns.write_subgraphs), and super mutants' for FNV
        weapons (spike.mutant_subgraphs).
        See: docs/commentary/script_convert.md#fallout-weapon-anim-type
        """
        for kind, name in WEAPON_ANIM_LISTS.items():
            body = pack_string_subrecord('EDID', name) + b''.join(
                pack_subrecord('LNAM', struct.pack('<I', fid)) for fid in sorted(self.by_anim[kind]))
            self.builder.writer.add_record('FLST', pack_fo4_record('FLST', self.anim_list(name), 0, body))
        self.melee.write()
        self.guns.write_subgraphs()
        write_mutant_subgraphs(self.builder, self.guns, self.melee.replaced)

    def _weapon_route(self, rec: dict) -> tuple:
        """(entry, choose()'s answer or None) of FNV WEAP `rec` by its route (weapon_routes), recorded there with
        what the checks measured: a gun on its own mesh with no entry is held as they settle (weapon_checks), or
        goes on its FO4 gun's own mesh when it cannot be fired; one no FO4 gun takes goes on its type's stand-in.
        See: docs/fork/fo4_weapon_routes_plan.md#order
        """
        entry, found = self._entry(rec), self.routes.listed(rec)
        how = found[1] if found else GEAR_ROUTE if int(rec['FormID'], 16) in self.gear.made else 'type rule'
        if not own_gun(rec) or (entry is not None and entry.mode != 'fnv'):
            self.routes.note(rec, how if entry else 'no rule', entry.edid if entry else '')
            return entry, None
        chosen = self.guns.choose(rec, entry.edid if entry else None, entry.mods if entry else ())
        if chosen is None:
            stand_in = entry or self.routes.stand_in(rec)
            route = how if entry else 'stand-in by type'
            return self.routes.decide(rec, stand_in, route, 'no FO4 gun takes its mesh'), None
        if entry is not None:
            self.routes.note(rec, f'{how} on its own mesh', entry.edid, checks=self.checks.measured(rec, chosen)[0])
            return entry, chosen
        settled, route, why, checks = self.checks.settled(rec, chosen)
        if settled is None:
            self.vanilla.setdefault(chosen[0].weapon, chosen[1])
            return self.routes.demoted(rec, chosen[0].weapon, why, checks), None
        self.routes.note(rec, route, settled[0].weapon, why, checks)
        return None, settled

    def _stats(self, rec: dict, dnam: bytes) -> bytearray:
        """Template DNAM `dnam` with FNV WEAP `rec`'s weight, value, damage (FO4's has no sign: below 0 is 0), reach,
        NPC ammo use and On Hit, and no stagger (FNV hits never stagger).
        See: docs/fork/fo4_pipeline.md#on-hit
        """
        out = bytearray(dnam)
        struct.pack_into('<I', out, R.ON_HIT_AT, self.fnv.get(int(rec['FormID'], 16), {}).get('on hit', 0))
        struct.pack_into('<I', out, DNAM_STAGGER, NO_STAGGER)
        struct.pack_into('<f', out, DNAM_WEIGHT, float(rec.get('DATA.Weight', 0.0)))
        struct.pack_into('<I', out, DNAM_VALUE, int(rec.get('DATA.Value', 0)))
        struct.pack_into('<H', out, DNAM_DAMAGE, max(0, int(rec.get('DATA.Damage', 0))))
        melee_reach(out, rec, self.reach_scale)
        npc_ammo(out, rec)
        return out

    def _weapon(self, fnv: int, rec: dict) -> 'int | None':
        """The FO4 weapon for FNV WEAP `rec` (FormID `fnv`) on its route's entry, or as an `fnv` gun (its own mesh
        and clips) on the FO4 gun spike.gun_choice picks (_weapon_route); None without either.
        See: docs/fork/fo4_spikes.md#spike-4-gun-clips
        """
        entry, chosen = self._weapon_route(rec)
        if entry is None and chosen is None:
            return None
        source = chosen[1] if chosen else self.vanilla[entry.edid]
        template = dict(source)
        dnam = self._stats(rec, template[b'DNAM'])
        crdt = self.vats.apply(rec, dnam, template)
        if chosen:
            flags = struct.unpack_from('<I', dnam, DNAM_FLAGS)[0] & ~FO4_AUTOMATIC
            struct.pack_into('<I', dnam, DNAM_FLAGS, flags | (FO4_AUTOMATIC if fnv_wants(rec)[1] else 0))
            self.guns.sounded(fnv, rec, dnam, self.weapon_mods.silenced(fnv))
        is_gun = dnam[DNAM_ANIM] == ANIM_GUN
        if is_gun and paced(dnam, rec):
            self.builder.counts['guns paced to FNV fire rate'] += 1
        data, own = self._gun(fnv, rec, template, dnam) if is_gun else (self._thrown(rec, template, dnam), None)
        marks = self.builder.type_keywords.of(fnv) + self.weight_speed.keywords(float(rec.get('DATA.Weight', 0) or 0))
        data[b'DNAM'], data[b'CRDT'] = bytes(dnam), crdt
        data.update({} if fnv in self.gear.made else self.melee.keywords(rec, template))
        if dnam[DNAM_ANIM] == ANIM_GUN and len(template.get(b'WAMD', b'')) == 4:
            aim = self.aims.of(fnv, rec['EditorID'], struct.unpack('<I', template[b'WAMD'])[0])
            data[b'WAMD'] = struct.pack('<I', aim)
        models = self._own_model(fnv, rec) if entry and entry.mode == 'fnv' and not is_gun else None
        if models is not None:
            data.update(models)
            return self._write_weapon(fnv, rec, self._copy(rec, data, [], OWN_MODEL_DROPPED), marks)
        templates = (self.guns.templates(fnv, rec, chosen[0], source, chosen[2], own is not None) if chosen
                     else [] if fnv in self.gear.made else self.guns.with_mods(source, entry.mods) if entry.mods
                     else self.guns.default_only(source))
        parts, subs = left_behind(template, dnam, own)
        templates = self.guns.own_parts(fnv, rec, templates, parts) if parts and templates else templates
        data.update({**self.guns.anim_keywords(fnv, source), **self.guns.body(fnv)} if chosen else {})
        copy = self._copy(rec, data, templates, subs + (OWN_GUN_DROPPED if chosen else ()), source)
        return self._write_weapon(fnv, rec, self.weapon_mods.wire(fnv, copy), marks)

    def _write_weapon(self, fnv: int, rec: dict, copy: list, marks: list) -> int:
        """Write `rec`'s `copy` with its hit effect and keywords `marks`, not FEATURED.
        See: docs/fork/fo4_weapon_routes_plan.md#template-leaks
        """
        copy = without_keyword(self._hit_effect(rec, copy), self.builder.keywords[FEATURED])
        return self._write('WEAP', fnv, with_keywords(copy, marks))

    def _gun(self, fnv: int, rec: dict, template: dict, dnam: bytearray) -> tuple:
        """({sig: body}, FO4 projectile or None) of gun copy `dnam` (filled in): FNV's magazine, ammo, projectile.
        A creature gun (its template not playable) keeps its magazine, 0 in every vanilla one (it never reloads), and
        takes FNV's min/max range; its equip slot is kept in `creature_guns`, but not `gear`'s, which takes FNV's
        projectile and the template's ammo. No gun loses damage out of range.
        See: docs/fork/fo4_pipeline.md#no-falloff"""
        data, own, gear = {}, None, fnv in self.gear.made
        struct.pack_into('<f', dnam, DNAM_OUT_OF_RANGE, NO_FALLOFF)
        creature = struct.unpack_from('<I', dnam, DNAM_FLAGS)[0] & FO4_NOT_PLAYABLE
        if not creature:
            struct.pack_into('<H', dnam, DNAM_CAPACITY, magazine_shots(rec))
        elif 'ranges' in self.fnv.get(fnv, {}):
            struct.pack_into('<2f', dnam, DNAM_RANGES, *self.fnv[fnv]['ranges'])
        if b'FNAM' in template and (gear or not creature):
            own, data[b'FNAM'] = self.builder.projectiles.gun(rec), self.builder.projectiles.fnam(template[b'FNAM'], rec)
        if gear:
            return data, own
        if creature:
            self.creature_guns[fnv] = struct.unpack('<I', template.get(b'ETYP', bytes(4)))[0]
        ammo = self.fnv.get(fnv, {}).get('ammo')
        made = self.builder.items.item(ammo) if ammo else None
        if made is not None and fnv in self.creature_guns:
            self.builder.consumables.fired_from(ammo, fnv, struct.unpack_from('<I', dnam, DNAM_AMMO)[0])
        if made is not None:
            struct.pack_into('<I', dnam, DNAM_AMMO, made)
        self.weapon_ammo[fnv] = struct.unpack_from('<I', dnam, DNAM_AMMO)[0]
        return data, own

    def _thrown(self, rec: dict, template: dict, dnam: bytearray) -> dict:
        """{FNAM: FNV weapon `rec`'s projectile thrown (projectiles.thrown), naming this copy its weapon source} for
        a grenade or mine copy `dnam`; {} for another weapon.
        See: docs/fork/fo4_thrown_weapons.md#projectiles
        """
        if dnam[DNAM_ANIM] not in ANIM_THROWN or b'FNAM' not in template:
            return {}
        source = self.builder.writer.derive_formid(SITES['WEAP'], int(rec['FormID'], 16))
        return {b'FNAM': self.builder.projectiles.thrown(template[b'FNAM'], rec, source)}

    def _own_mesh(self, fnv: int, rec: dict) -> 'tuple | None':
        """(FO4 path, bounds) of FNV melee or thrown WEAP `rec`'s own mesh: a fist's (spike.fists), else its model as
        FNV holds it (weapon.mesh_pose); None for one with neither, ('', None) for a source fault."""
        kind = anim_type(rec)
        if kind == weapon.FIST:
            parts = without_fault(self.fists.parts, fnv, rec)
            return self.builder.fist_mesh(self.fists.make, *parts) if parts else None
        return self.builder.weapon_mesh(rec['Model.MODL'], self._pose(rec), placed_looks().get(fnv, ())) \
            if 'Model.MODL' in rec else None

    def _pose(self, rec: dict) -> dict:
        """The pose FNV melee or thrown WEAP `rec`'s mesh is converted in (weapon.mesh_pose)."""
        kind = anim_type(rec)
        if kind not in self.poses:
            self.poses[kind] = weapon.held_pose(self.builder.export_dir, kind)
        return weapon.mesh_pose(self.poses[kind], rec)

    def _own_model(self, fnv: int, rec: dict) -> 'dict | None':
        """{sig: body} pointing a weapon's world and first-person models (FNV uses one mesh) at its _own_mesh(); {} (the
        template's) for a source fault, None without one."""
        made = self._own_mesh(fnv, rec)
        if made is None or not made[0]:
            return made and {}
        path, bounds = made
        out = {b'MODL': (path + '\0').encode(), b'MOD4': (path + '\0').encode()}
        if bounds:
            out[b'OBND'] = struct.pack('<6h', *bounds)
        return out

    def armo(self, fnv: int, rec: dict) -> 'int | None':
        """The FO4 armor for FNV ARMO `rec` (FormID `fnv`); None without a substitute. One no FNV-mesh path takes
        keeps the template's models, counted by why (_on_template)."""
        template, fields = self._template(rec), self.fnv.get(fnv)
        if template is None or fields is None:
            return None
        self._make_ahead('ARMO', self._armor_jobs)
        data = struct.pack('<ifI', fields['value'], fields['weight'], max(fields.get('health', 0), 0))
        fnam = bytearray(template[b'FNAM'])
        struct.pack_into('<H', fnam, 0, round(fields['dt']))
        subs = {b'DATA': data, b'FNAM': bytes(fnam)}
        own = self._own_models(fnv, rec, template) if self._entry(rec).mode == 'fnv' else None
        subs.update(own or {})
        copy = self._enchant(fnv, rec, self._copy(rec, subs, None if own is None else [], _dropped(own, subs)))
        for more in [own[key] for key in (CHILD_ADDON, FOLEY_ADDON) if own.get(key)] + own.get(PART_ADDONS, []) if own else ():
            copy = with_addon(copy, more)
        slots = self.builder.type_keywords.slots(int(rec.get('BMDT.BipedFlags', 0)))
        slots += [self.builder.type_keywords.keyword(fields['class'])] if fields.get('class') else []
        return self._write('ARMO', fnv, with_keywords(copy, slots, ARMO_KEYWORDS_AFTER))

    def _own_models(self, fnv: int, rec: dict, template: dict) -> 'dict | None':
        """_headgear() or _outfit() of FNV ARMO `rec`; else an accessory's _unshown(); None, counted by why
        (_on_template, or a source fault, which is counted too), when it keeps the template's models."""
        why = None
        try:
            own = self._headgear(fnv, rec, template) or self._outfit(fnv, rec, template)
        except SourceFault as fault:
            count(fault)
            own, why = None, 'a source fault'
        slots = accessory_slots(biped_flags(rec))
        if own is None and slots:
            self.builder.counts[f'ARMO with no worn model ({why or "accessory not on the body or head"})'] += 1
            return self._unshown(fnv, rec, slots)
        if own is None:
            self.builder.counts[f"ARMO on the template's models ({why or _on_template(rec)})"] += 1
        return own

    def _unshown(self, fnv: int, rec: dict, slots: tuple) -> dict:
        """FNV accessory `rec` in `slots` with no addon and FNV's world model.
        See: docs/fork/fo4_replacements.md#armor-rules
        """
        return {b'BOD2': _bod2(slots), **self._world_model(fnv, rec)}

    def _enchant(self, fnv: int, rec: dict, subs: list) -> list:
        """Armor copy `subs` with FNV ARMO `rec`'s own object effect (EITM) in place of the template's, which is
        always dropped: an enchantment raising FNV_DR by its DR plus its FNV enchantment's effects FO4 has
        (perks.constant_effect) and FO3's slowdown by its weight (WeightSpeed), written by write_enchantments; no
        EITM with none of them.
        See: docs/fork/fo4_pipeline.md#damage-threshold
        """
        if any(sig == b'EITM' for sig, _ in subs):
            self.builder.counts['ARMO template enchantment dropped'] += 1
        subs = [(sig, body) for sig, body in subs if sig != b'EITM']
        fields = self.fnv.get(fnv, {})
        spell = self.enchantments.get(fields.get('ench', 0))
        resist, weight = fields.get('resist', 0.0), fields.get('weight', 0.0) if self.weight_speed.on else 0.0
        if not resist and weight <= 0 and not self._ench_converts(spell):
            return subs
        ench = self._armor_ench(RESIST_SITE if resist else EFFECT_SITE, fnv, f'{rec["EditorID"]}Ench', resist, spell,
                                weight)
        at = next((i for i, (sig, _) in enumerate(subs) if sig not in BEFORE_EITM), len(subs))
        return subs[:at] + [(b'EITM', struct.pack('<I', ench))] + subs[at:]

    def _ench_converts(self, spell: 'dict | None') -> bool:
        """Whether FO4 has an effect of FNV apparel enchantment `spell`."""
        keys = [f'Effect[{i}]' for i in range(int(spell.get('EffectCount', 0) or 0))] if spell else []
        return any(self.builder.scripts.effects.runs(spell[f'{k}.EFID'])
                   or self.builder.perks.constant_target(spell, k) for k in keys)

    def _armor_ench(self, site: str, fnv: int, name: str, resist: float, spell: 'dict | None', weight: float) -> int:
        """FormID of the armor enchantment `name` of FNV record `fnv`, for write_enchantments to write."""
        ench = self.builder.writer.derive_formid(site, fnv)
        self.unwritten.append((ench, f'FNV_{name}', resist, spell, weight))
        if self.perks_written:
            self.write_enchantments()
        return ench

    def object_effect(self, edid: str) -> 'int | None':
        """The enchantment of the FNV apparel enchantment named `edid` (any case), which a script puts on an item,
        written once; None for a weapon's, or one of no effect FO4 has.
        See: docs/fork/fo4_pipeline.md#effect-properties
        """
        if edid.lower() not in self.scripted:
            fnv, spell = next(((f, e) for f, e in self.enchantments.items()
                               if e.get('EditorID', '').lower() == edid.lower()), (0, {}))
            worn = spell.get('ENIT.Type') == APPAREL and self._ench_converts(spell)
            self.scripted[edid.lower()] = self._armor_ench(EFFECT_SITE, fnv, spell['EditorID'], 0.0, spell,
                                                           0.0) if worn else None
        return self.scripted[edid.lower()]

    def write_enchantments(self) -> None:
        """Write the armor, weapon and explosion enchantments _armor_ench and enchant named, and from now on each as it
        is named; after perks.write, whose form map the effects' conditions read (perks.effect_conditions)."""
        perks, self.perks_written = self.builder.perks, True
        hits, self.hits = self.hits, []
        for ench, edid, pairs, spell, enit in hits:
            made = self._attack_spells().effect_pairs(spell, False, True, perks.effect_conditions) if spell else b''
            self.builder.writer.add_record('ENCH', pack_explosion_ench(ench, edid, pairs + made, enit))
        for ench, edid, resist, spell, weight in self.unwritten:
            pairs = effect_pair(perks.raising(FNV_DR), resist, 0, 0) if resist else b''
            pairs += self.weight_speed.armor_pairs(weight)
            for i in range(int(spell.get('EffectCount', 0) or 0) if spell else 0):
                made = perks.constant_effect(spell, f'Effect[{i}]')
                left_out = f'armor effect left out ({spell[f"Effect[{i}].EFID"]})'
                self.builder.counts['armor effect' if made else left_out] += 1
                pairs += made[0] + made[1] if made else b''
            self.builder.writer.add_record('ENCH', pack_explosion_ench(ench, edid, pairs, ENIT_ARMOR))
            self.builder.counts['ENCH (armor)'] += 1
        self.unwritten.clear()

    def _headgear(self, fnv: int, rec: dict, template: dict) -> 'dict | None':
        """{sig: body} putting FNV headgear `rec` (or face jewelry alone) on its own meshes (with its alternate
        textures) and armor addons (a child's fitted to its head); None when it is not headgear drawn on the head
        (ItemMeshes.headgear)."""
        found = self.meshes.headgear(rec)
        if found is None:
            return None
        slots, above, models = found
        self.builder.counts.update(['hat above the hair (hair top kept)'] if above else [])
        paths = {sig: self._worn(models[sex], sex, slots) for sig, sex in zip(THIRD_PERSON, SEXES)}
        swaps = {SWAP_OF[sig]: swap for sig, swap in zip(THIRD_PERSON, self._worn_swaps(fnv, rec, models)) if swap}
        vanilla, bod2 = struct.unpack('<I', template[b'MODL'])[0], _bod2(slots)
        addon = self._addon(fnv, rec, vanilla, bod2, paths, swaps)
        child = self._child_addon(fnv, rec, vanilla, bod2, self._worn(models[SEXES[0]], headgear.CHILD, slots), swaps)
        return {b'BOD2': bod2, CHILD_ADDON: child, **self._world(fnv, rec, addon)}

    def _worn_swaps(self, fnv: int, rec: dict, models: dict) -> list:
        """Per sex, _swap() of the alternates of `rec` on its model in `models`."""
        return [self._swap(fnv, rec, FNV_WORN_SWAP[whose], self._static(models[sex])[1], models[sex])
                for sex, whose in model_sexes(rec).items()]

    def _world(self, fnv: int, rec: dict, addon: int) -> dict:
        """Addon `addon` and _world_model() (none: the template's stays, counted)."""
        world = self._world_model(fnv, rec)
        if b'MOD2' not in world:
            self.builder.counts["ARMO on the template's world model (FNV has none)"] += 1
        return {b'INDX': bytes(2), b'MODL': struct.pack('<I', addon), **world}

    def _world_model(self, fnv: int, rec: dict) -> dict:
        """{sig: body} of FNV ARMO `rec`'s world model, else the one made from its worn mesh (builder.ground_mesh),
        with its bounds and alternate textures; {} without either.
        See: docs/fork/fo4_replacements.md#ground-models
        """
        world, sig, out = rec.get('Male.WorldModel.MODL'), FNV_WORLD_SWAP, {}
        path, bounds = self.builder.mesh(world) if world else ('', None)
        worn = worn_models(rec)[SEXES[0]]
        if not world and worn:
            world, sig = worn, FNV_WORN_SWAP[model_sexes(rec)[SEXES[0]]]
            path, bounds = self.builder.ground_mesh(worn)
            self.builder.counts["ARMO on a ground model from FNV's worn mesh"] += bool(path)
        if not path:
            return out
        out[b'MOD2'] = (path + '\0').encode()
        if bounds:
            out[b'OBND'] = struct.pack('<6h', *bounds)
        swap = self._swap(fnv, rec, sig, mesh_bytes(self.builder.data_dir / 'Meshes' / path), world)
        return {**out, SWAP_OF[b'MOD2']: struct.pack('<I', swap)} if swap else out

    def _static(self, model: str) -> tuple:
        """(FO4 path under Meshes, NIF bytes) of FNV `model` converted as a static, once."""
        if model not in self.statics:
            files = self.meshes.static(model)
            self.statics[model] = write_static(self.builder.export_dir, model, files, self.builder.data_dir), files.nif
        return self.statics[model]

    def _worn(self, model: str, sex: str, slots: tuple) -> str:
        """The FO4 worn mesh of FNV headgear `model` in `slots` fitted to `sex`'s head (ItemMeshes.worn_head), written
        once as `<static>_worn_<slots>[_female].nif`, apart from the static; its path under Meshes.
        See: docs/fork/fo4_tool_audit.md#meshes
        """
        if (model, sex, slots) not in self.worn_paths:
            path, _ = self._static(model)
            out = f'{path[:-len(".nif")]}_worn{"".join(f"_{s}" for s in slots)}{_sex_suffix(sex)}.nif'
            write_new(self.builder.data_dir / 'Meshes' / out, self.meshes.worn_head(model, sex, slots))
            self.worn_paths[model, sex, slots] = out
        return self.worn_paths[model, sex, slots]

    def head_worn(self, model: str, sex: str, slots: tuple) -> 'tuple | None':
        """(static path, unwritten worn_head()) of FNV `model`; None off the head."""
        if not self.meshes.on_head(model, sex)[0]:
            return None
        return self._static(model)[0], self.meshes.worn_head(model, sex, slots)

    def _outfit(self, fnv: int, rec: dict, template: dict) -> 'dict | None':
        """{sig: body} putting FNV outfit `rec` (upper body, or accessories only; skinned) on its own meshes moved
        onto FO4's body and its own armor addons, with the template's slots and headgear.outfit_slots() (an
        accessory: neck_slots(), third person only unless on the hands); None when it is not one (nif.outfit).
        See: docs/fork/fo4_pipeline.md#neck-items
        """
        found = self.meshes.outfit(rec)
        if found is None:
            return None
        (neck, sexes), flags, models = found, biped_flags(rec), {}
        for sex, third, first in zip(SEXES, THIRD_PERSON, FIRST_PERSON):
            models[third], models[first] = self._body_worn(sexes[sex], sex, headgear.whole_person(flags))
        kept = THIRD_PERSON if neck and not flags & HANDS else THIRD_PERSON + FIRST_PERSON
        models = {sig: path for sig, path in models.items() if sig in kept}
        swaps = {SWAP_OF[sig]: swap for third, first, swap in zip(THIRD_PERSON, FIRST_PERSON,
                                                                   self._worn_swaps(fnv, rec, sexes))
                 for sig in (third, first) if swap and sig in kept}
        vanilla, foley = struct.unpack('<I', template[b'MODL'])[0], 0 if neck else self.foley.addon(fnv)
        pieces = {} if neck else {PART_ADDONS: self.pieces.addons(fnv)}
        more = headgear.outfit_slots(flags) + (() if neck else self.pieces.hidden_hands(fnv))
        bod2 = _bod2(neck) if neck else _with_slots(dict(self.addons[vanilla])[b'BOD2'], more)
        bod2 = without_slot(without_slot(bod2) if foley else bod2, 0 if neck else self.pieces.taken(fnv))
        child = self.meshes.for_child(rec) and self._child_addon(fnv, rec, vanilla, bod2, models[THIRD_PERSON[0]], swaps)
        world = {CHILD_ADDON: child, FOLEY_ADDON: foley, **pieces,
                 **self._world(fnv, rec, self._addon(fnv, rec, vanilla, bod2, models, swaps))}
        if neck:
            return {b'BOD2': bod2, **world}
        more += self.pieces.head_slots(fnv)
        return {b'BOD2': _with_slots(template[b'BOD2'], more), **world} if more else world

    def _swap(self, fnv: int, rec: dict, sig: bytes, static: bytes, model: str) -> 'int | None':
        """The MSWP (written once) putting FNV ARMO `rec`'s alternate textures `sig` on converted `model` (its
        static NIF `static`): each listed shape's material to the one it has converted in that look; None without."""
        alternates = self.fnv.get(fnv, {}).get('alternates', {}).get(sig)
        if not alternates:
            return None
        fnv_path = self.meshes.path(model)
        files = files_of(fnv_path, self.builder.export_dir, None, False, alternates)
        own, shown = (cached('shape_materials', 'fo4_import.nif.outfit', (nif, fnv_path.read_bytes()),
                             functools.partial(outfit.shape_materials, nif, fnv_path)) for nif in (static, files.nif))
        pairs = sorted({(own[i], shown[i]) for i, _ in alternates if i in own and i in shown and own[i] != shown[i]})
        pairs = [(a[len('materials\\'):], b[len('materials\\'):]) for a, b in pairs]
        if not pairs:
            return None
        stage_files(self.builder.export_dir, files, self.builder.data_dir)
        fid = self.builder.writer.derive_formid(SITES['MSWP'], f'{fnv:08X} {sig.decode()}')
        if fid not in self.swaps:
            self.swaps.add(fid)
            self.builder.writer.add_record('MSWP', R.pack_mswp(fid, f'FNV_MS_{rec["EditorID"]}_{sig.decode()}', pairs))
            self.builder.counts['MSWP'] += 1
        return fid

    def _body_worn(self, model: str, sex: str, own_hands: bool = False) -> tuple:
        """(third-, first-person path under Meshes) of FNV outfit `model` moved onto `sex`'s FO4 body; one with
        `own_hands` apart from it (WHOLE)."""
        if (model, sex, own_hands) in self.worn_paths:
            return self.worn_paths[model, sex, own_hands]
        path, static = self._static(model)
        stem = path[:-len('.nif')] + (WHOLE if own_hands else '') + _sex_suffix(sex)
        fnv_path = self.meshes.path(model)
        out = []
        for name, first in ((f'{stem}.nif', False), (f'{stem}_1stperson.nif', True)):
            write_new(self.builder.data_dir / 'Meshes' / name, self.meshes.worn_body(static, fnv_path, sex, first, own_hands))
            out.append(name)
        self.worn_paths[model, sex, own_hands] = tuple(out)
        return self.worn_paths[model, sex, own_hands]

    def _write_piece(self, part, worn: dict, whole: bool) -> int:
        """The ARMA of outfit piece `part` on its `worn` {sex: FNV model}, moved onto FO4's body or its head; `whole`:
        in place of the hand."""
        models, slots = {}, part.head_slots
        swaps = dict(zip(SEXES, self._worn_swaps(part.fnv, part.rec, worn_models(part.rec))))
        for sex, third, first in zip(SEXES, THIRD_PERSON, FIRST_PERSON):
            if sex not in worn:
                continue
            head = slots and self.meshes.on_head(worn[sex], sex)[0]
            paths = (self._worn(worn[sex], sex, slots),) if head else self._body_worn(worn[sex], sex, whole)
            for sig, path in zip((third, first) if part.on_hand else (third,), paths):
                models[sig] = (path + '\0').encode()
                models.update({SWAP_OF[sig]: struct.pack('<I', swaps[sex])} if swaps[sex] else {})
        return self._write('ARMA', part.fnv, addon_subs(part, models, whole))

    def _child_addon(self, fnv: int, rec: dict, template: int, bod2: bytes, model: str, swaps: dict) -> int:
        """The addon showing FNV `rec` on a child of either sex: male mesh `model` with the male one of `swaps`.
        See: docs/fork/fo4_pipeline.md#child-bodies
        """
        male = swaps.get(SWAP_OF[THIRD_PERSON[0]])
        return self._addon(fnv, rec, template, bod2, dict.fromkeys(THIRD_PERSON, model),
                           {SWAP_OF[sig]: male for sig in THIRD_PERSON if male}, child=True)

    def _addon(self, fnv: int, rec: dict, template: int, bod2: bytes, models: dict, swaps: dict = None,
               child: bool = False) -> int:
        """An armor addon for FNV `rec` on `models` {MOD2..MOD5: path} and their material `swaps`
        {MO2S..MO5S: MSWP}, with `bod2` and the template addon's races (`child`: a second one, on CHILD_RACES)."""
        vanilla = child_addon(self.addons[template]) if child else self.addons[template]
        subs = [(b'EDID', f'FNV_AA_{"Child_" * child}{rec["EditorID"]}\0'.encode()), (b'BOD2', bod2)]
        subs += [(sig, body) for sig, body in vanilla if sig in ADDON_KEPT]
        for sig in (s for s in THIRD_PERSON + FIRST_PERSON if s in models):
            subs.append((sig, (models[sig] + '\0').encode()))
            if SWAP_OF[sig] in (swaps or {}):
                subs.append((SWAP_OF[sig], struct.pack('<I', swaps[SWAP_OF[sig]])))
        subs += [(sig, body) for sig, body in vanilla if sig == b'MODL'] + default_steps(bod2)
        return self._write('ARMA', fnv, subs, CHILD_KEY.format(fnv) if child else None)

    def test_items(self, rounds: int) -> list:
        """[(FO4 FormID, count)]: every weapon and armor the table names, made now, and `rounds` of each gun's ammo."""
        out, items = [], self.builder.items
        for edid in self.table:
            fnv = items.names.get(edid.lower())
            kind = items.records.get(fnv, ('',))[0] if fnv is not None else ''
            made = items.item(fnv) if kind in ('WEAP', 'ARMO') else None
            if made is None:
                continue
            ammo = self.fnv.get(fnv, {}).get('ammo')
            out += [(made, 1)] + ([(items.item(ammo), rounds)] if ammo and items.item(ammo) else [])
        return out + self.weapon_mods.test_items()

    def _wired(self, fnv: int, fid: int, subs: list) -> list:
        """Weapon copy `subs` taking its ammo's and condition's mods (not `gear`'s), what it fires noted in `fired`."""
        subs = subs if fnv in self.gear.made else self.condition.wire(fnv, fid, self.ammo_mods.wire(fnv, subs))
        fnam = dict(subs).get(b'FNAM', b'')
        self.fired.update({fid: struct.unpack_from('<I', fnam, FNAM_OVERRIDE)[0]}
                          if len(fnam) >= FNAM_OVERRIDE + 4 else {})
        return subs

    def _write(self, sig: str, fnv: int, subs: list, key: 'str | None' = None) -> int:
        """Add a `sig` record of `subs` on its FormID hashed from `key` (else `fnv`), Non-Playable as its FNV item
        (playability); the FormID."""
        fid, fields = self.builder.writer.derive_formid(SITES[sig], key or fnv), self.fnv.get(fnv, {})
        if sig == 'WEAP':
            subs = self._wired(fnv, fid, subs)
        elif sig == 'ARMO':
            subs = self.condition.wire_armor(fnv, fid, subs, fields)
        flags, subs = playability(sig, subs, fields)
        body = b''.join(pack_subrecord(s.decode(), b) for s, b in subs)
        self.builder.writer.add_record(sig, pack_fo4_record(sig, fid, flags, body))
        self.builder.counts[sig] += 1
        return fid
