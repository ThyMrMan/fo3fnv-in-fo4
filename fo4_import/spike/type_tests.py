"""FNV's weapon skill, weapon animation, creature type and radiation tests as FO4 keyword tests.

FNV tests three properties FO4's records do not carry: a weapon's skill
(IsWeaponSkillType), its animation type (GetWeaponAnimType) and a
creature's type (GetIsCreatureType). The build stamps a keyword for each on
the weapons and creatures it converts, from FNV's own fields, and a test
becomes HasKeyword on a weapon subject (a perk's weapon tab) or a creature,
and WornHasKeyword on an actor holding the weapon, as vanilla's perks, idles
and lines test WeaponType* and ActorType*. An actor's unarmed weapon, its bare
hands too, is FO4's own GetWeaponAnimType 0. GetRadiationLevel, the radiation
where an actor stands, tests the keywords of the effects radiation gives.

See: docs/fork/fo4_perks.md#type-tests
See: docs/fork/fo4_pipeline.md#radiation-level
"""

import math
import struct

from fo4_import.base.install import source_walk
from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike.gun_spread import FIXED_CONE, FLAGS2, gun_spread
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_subrecord
from record_convert.character_data_falloutnv import game_of

SKILL, ANIM, CREATURE = 'IsWeaponSkillType', 'GetWeaponAnimType', 'GetIsCreatureType'
RADIATION = 'GetRadiationLevel'
TESTS = frozenset({SKILL, ANIM, CREATURE, RADIATION})
#: Fallout4.esm's keywords on every radiation source's effect and on irradiated water's: DamageTypeRadiation, WaterRads.
IRRADIATED = (0x04B25C, 0x0B8586)
#: FNV weapon animation types and creature types, in enum order (xEdit wbWeaponAnimTypeEnum, wbCreatureTypeEnum).
ANIM_TYPES = ('HandToHand', 'Melee1Hand', 'Melee2Hand', 'PistolBallistic', 'PistolEnergy', 'RifleBallistic',
              'RifleAutomatic', 'RifleEnergy', 'Handle', 'Launcher', 'GrenadeThrow', 'LandMine', 'MineDrop', 'Thrown')
#: GetWeaponAnimType's value per animation type: its group (1 hand to hand, 2 and 3 melee, 4 1hp, 5 2hr, 6 2ha, ...).
ANIM_VALUES = (1, 2, 3, 4, 4, 5, 6, 5, 7, 8, 9, 10, 11, 9)
CREATURE_TYPES = ('Animal', 'MutatedAnimal', 'MutatedInsect', 'Abomination', 'SuperMutant', 'FeralGhoul', 'Robot',
                  'Giant')
#: The first ANIM_TYPES are weapons in hand; FO4 keeps a grenade or mine in a slot of its own, never in hand.
IN_HAND = 10
#: Fallout4.esm's WeaponTypeUnarmed, on its bare hands and every unarmed weapon; FNV's Unarmed skill.
UNARMED_KEYWORD, UNARMED = 0x5240E, C.FNV_AV_NAMES.index('Unarmed')
#: EditorID prefix of the creature type keywords (also the converted scripts' property names).
CREATURE_TYPE_PREFIX = 'FNV_CreatureType'
#: EditorID prefix of the keywords marking an armor's FNV biped slots (BMDT flags 0-19), and FO4 ARMO's tag before KSIZ.
BIPED_SLOT_PREFIX, BIPED_SLOTS, ARMO_KEYWORDS_AFTER = 'FNV_BipedSlot', 20, (b'RNAM',)
#: FNV's weapon biped slot (GetEquippedObject 5 is the weapon held).
WEAPON_SLOT = 5
#: FNV WEAP DNAM offsets of the animation type (u32) and skill (s32 actor value); CREA DATA offset of the type (u8).
DNAM_ANIM, DNAM_SKILL, DATA_TYPE = 0, 104, 0
#: FNV WEAP: CRDT's Crit % Mult (float at 4); DNAM's Flags1 (byte 12, 0x2 automatic) and Fire Rate (float at 64).
CRDT_MULT, DNAM_FLAGS1, AUTOMATIC, DNAM_FIRE_RATE = 4, 12, 0x2, 64
#: Keyword every weapon with a critical factor other than 1 carries; prefix of each factor's keyword.
FACTORED, FACTOR_PREFIX = 'FNV_CritFactored', 'FNV_CritFactor_'
#: FNV WEAP DNAM offsets of the Strength and skill requirements (u32), and their keywords' prefixes.
DNAM_STRENGTH_REQ, DNAM_SKILL_REQ, STRENGTH_REQ, SKILL_REQ = 168, 200, 'FNV_StrengthReq_', 'FNV_SkillReq_'
#: FNV WEAP DNAM Flags2 Minor Crime (an assault with it angers only the victim), and the keyword marking it.
FNV_MINOR_CRIME, MINOR_CRIME = 0x10, 'FNV_MinorCrime'
#: New Vegas's WEAP DNAM offset of the kill impulse (float), and its keywords' prefix (F3NV.dll's kill_push.cpp).
DNAM_KILL_IMPULSE, KILL_IMPULSE = 180, 'FNV_KillImpulse_'
#: FNV WEAP DNAM offset of the limb damage multiplier (float), and its keywords' prefix.
DNAM_LIMB_MULT, LIMB_MULT = 116, 'FNV_LimbDamage_'
#: derive_formid site of the keywords (key: EditorID); vanilla WeaponType*/ActorType* keywords' TNAM.
SITE, KIND = 'FNV type keyword', 0
#: form_map key of the build's TypeKeywords (say_topics.conditions_of).
FORM_KEY = 'type keywords'
#: An NPC_'s tags its KSIZ/KWDA follow (the last AIDT or PKID: all 1,913 vanilla NPCs with keywords).
NPC_KEYWORDS_AFTER = (b'AIDT', b'PKID')
#: FO4 condition functions: a keyword on the subject itself, and on what an actor wears or holds.
HAS, WORN = 'HasKeyword', 'WornHasKeyword'
EQUAL, DIFFERS, COMPARE = 0x00, 0x20, 0xE0
#: FO4's GetWeaponAnimType of an unarmed weapon held or of nothing held; fists are no item WornHasKeyword finds.
BARE_HANDS = 0.0


class TypeKeywords:
    """The keywords standing for FNV's types, each written once on first use, and the FNV records they mark."""

    def __init__(self, writer, export_dir):
        """Keywords written through `writer`, marking the records of the source plugin `export_dir` is of."""
        self.writer, self.export_dir, self.written, self.fields = writer, export_dir, set(), None

    def keyword(self, edid: str) -> int:
        """The FormID of keyword `edid`, written the first time."""
        fid = self.writer.derive_formid(SITE, edid)
        if fid not in self.written:
            self.written.add(fid)
            self.writer.add_record('KYWD', R.pack_kywd(fid, edid, KIND))
        return fid

    def _fields(self) -> dict:
        """{FNV FormID: keyword EditorIDs} of the source plugin's weapons and creatures, read once."""
        if self.fields is None:
            self.fields, pushes = {}, game_of(str(self.export_dir)) == 'falloutnv'
            for rec, _ in source_walk(b'WEAP', b'CREA'):
                subs = dict(subrecords(rec.body))
                weapon = rec.sig == b'WEAP'
                names = weapon_names(subs) if weapon else creature_names(subs)
                self.fields[rec.form_id] = names + (impulse_names(subs.get(b'DNAM', b'')) if weapon and pushes else ())
        return self.fields

    def slots(self, flags: int) -> list:
        """The keywords marking each FNV biped slot set in BMDT biped `flags`."""
        return [self.keyword(f'{BIPED_SLOT_PREFIX}{n}') for n in range(BIPED_SLOTS) if flags >> n & 1]

    def of(self, fnv: int) -> list:
        """The keywords marking FNV weapon or creature `fnv`."""
        return [self.keyword(edid) for edid in self._fields().get(fnv, ())]


def weapon_names(subs: dict) -> tuple:
    """Keyword EditorIDs of an FNV weapon: its animation type and skill (DNAM), its critical factor (crit_factor),
    its requirements, its limb damage multiplier, FIXED_CONE for a gun of several projectiles, and MINOR_CRIME for a
    Minor Crime weapon."""
    dnam = subs.get(b'DNAM', b'')
    if len(dnam) < DNAM_SKILL + 4:
        return ()
    anim, skill = struct.unpack_from('<I', dnam, DNAM_ANIM)[0], struct.unpack_from('<i', dnam, DNAM_SKILL)[0]
    out = (anim_keyword(anim),) if anim < len(ANIM_TYPES) else ()
    found, spread = crit_factor(subs), gun_spread(dnam)
    fixed = (FIXED_CONE,) if spread and spread.wobble and spread.fixed else ()
    flags2 = struct.unpack_from('<I', dnam, FLAGS2)[0] if len(dnam) >= FLAGS2 + 4 else 0
    minor = (MINOR_CRIME,) if flags2 & FNV_MINOR_CRIME else ()
    limbs = (f'{LIMB_MULT}{limb_mult(dnam):g}',) if limb_mult(dnam) != 1.0 else ()
    return fixed + out + ((skill_keyword(skill),) if 0 <= skill < len(C.FNV_AV_NAMES) else ()) + (
        (FACTORED, found[0]) if found else ()) + requirement_names(dnam) + limbs + minor


def impulse_names(dnam: bytes) -> tuple:
    """Keyword EditorID of a New Vegas weapon's kill impulse: 0, no push, where `dnam` ends before it.
    See: docs/reference/fallout_hit_reactions.md#kill-push
    """
    impulse = struct.unpack_from('<f', dnam, DNAM_KILL_IMPULSE)[0] if len(dnam) >= DNAM_KILL_IMPULSE + 4 else 0.0
    return (f'{KILL_IMPULSE}{impulse:g}',)


def limb_mult(dnam: bytes) -> float:
    """What FNV WEAP `dnam` multiplies limb damage by; 1 when short."""
    return struct.unpack_from('<f', dnam, DNAM_LIMB_MULT)[0] if len(dnam) >= DNAM_LIMB_MULT + 4 else 1.0


def requirements(dnam: bytes) -> tuple:
    """(Strength, skill) requirements of an FNV WEAP DNAM; 0s when short."""
    if len(dnam) < DNAM_SKILL_REQ + 4:
        return 0, 0
    return struct.unpack_from('<I', dnam, DNAM_STRENGTH_REQ)[0], struct.unpack_from('<I', dnam, DNAM_SKILL_REQ)[0]


def requirement_names(dnam: bytes) -> tuple:
    """Keyword EditorIDs of a weapon's requirements: Strength above 1, skill above 0."""
    strength, skill = requirements(dnam)
    return ((f'{STRENGTH_REQ}{strength}',) if strength > 1 else ()) + ((f'{SKILL_REQ}{skill}',) if skill else ())


def crit_factor(subs: dict) -> 'tuple | None':
    """(keyword EditorID, factor) of FNV WEAP subrecords `subs`: Crit % Mult over Fire Rate when automatic, as
    FNV's critical chance divides it; None without critical data or at a factor of 1.
    See: docs/fork/fo4_pipeline.md#random-criticals
    """
    crdt, dnam = subs.get(b'CRDT', b''), subs.get(b'DNAM', b'')
    if len(crdt) < CRDT_MULT + 4:
        return None
    mult = struct.unpack_from('<f', crdt, CRDT_MULT)[0]
    rate = struct.unpack_from('<f', dnam, DNAM_FIRE_RATE)[0] if len(dnam) >= DNAM_FIRE_RATE + 4 else 0.0
    rate = rate if len(dnam) > DNAM_FLAGS1 and dnam[DNAM_FLAGS1] & AUTOMATIC and rate > 0 else 1.0
    factor = mult / rate
    return None if factor == 1.0 else (f'{FACTOR_PREFIX}{mult:g}_{rate:g}'.replace('.', 'p'), factor)


def creature_names(subs: dict) -> tuple:
    """Keyword EditorID of an FNV creature's type."""
    data = subs.get(b'DATA', b'')
    return (creature_keyword(data[DATA_TYPE]),) if data and data[DATA_TYPE] < len(CREATURE_TYPES) else ()


def anim_keyword(anim: int) -> str:
    """EditorID of the keyword of FNV weapon animation type `anim`."""
    return f'FNV_WeaponAnim{ANIM_TYPES[anim]}'


def skill_keyword(skill: int) -> str:
    """EditorID of the keyword of FNV skill actor value `skill`."""
    return 'FNV_WeaponSkill' + C.FNV_AV_NAMES[skill].replace(' ', '')


def skill_mark(keywords: TypeKeywords, skill: int) -> int:
    """The keyword a test of FNV `skill` asks for: FO4's own for Unarmed.
    See: docs/fork/fo4_perks.md#bare-hands
    """
    return UNARMED_KEYWORD if skill == UNARMED else keywords.keyword(skill_keyword(skill))


def anim_mark(keywords: TypeKeywords, anim: int) -> int:
    """The keyword a test of type `anim` asks for: FO4's own for hand to hand."""
    return keywords.keyword(anim_keyword(anim)) if anim else UNARMED_KEYWORD


def equipped_slot(arg: str) -> 'int | None':
    """The FNV biped slot `arg` names; None for a variable or out of range."""
    text = arg.strip()
    return int(text) if text.isdigit() and int(text) < BIPED_SLOTS else None


def creature_keyword(kind: int) -> str:
    """EditorID of the keyword of FNV creature type `kind`."""
    return f'{CREATURE_TYPE_PREFIX}{CREATURE_TYPES[kind]}'


def without_keyword(subs: list, keyword: int) -> list:
    """`subs` with `keyword` out of KSIZ/KWDA, both gone with their last one."""
    ids = [k for t, d in subs if t == b'KWDA' for k in struct.unpack(f'<{len(d) // 4}I', d) if k != keyword]
    new = {b'KSIZ': struct.pack('<I', len(ids)), b'KWDA': struct.pack(f'<{len(ids)}I', *ids)}
    return [(t, new.get(t, d)) for t, d in subs if ids or t not in new]


def with_keywords(subs: list, keywords: list, after: tuple = ()) -> list:
    """Subrecords [(tag, data)] with `keywords` added to KSIZ/KWDA, which follow the last of `after` when there
    are none; unchanged without keywords, or without a KWDA and any of `after`."""
    have = next((d for t, d in subs if t == b'KWDA'), None)
    at = max((i for i, (tag, _) in enumerate(subs) if tag in after), default=None)
    if not keywords or have is None and at is None:
        return subs
    if have is None:
        subs, have = subs[:at + 1] + [(b'KSIZ', struct.pack('<I', 0)), (b'KWDA', b'')] + subs[at + 1:], b''
    ids = list(struct.unpack(f'<{len(have) // 4}I', have)) + [k for k in keywords if struct.pack('<I', k) not in have]
    return [(t, struct.pack('<I', len(ids)) if t == b'KSIZ' else struct.pack(f'<{len(ids)}I', *ids) if t == b'KWDA'
             else d) for t, d in subs]


def keywords_edit(keywords: list):
    """An NPC_ clone edit (records.clone_npc) adding `keywords`, KSIZ/KWDA after the last of NPC_KEYWORDS_AFTER
    when it has none; None without any."""
    if not keywords:
        return None

    def edit(subs: bytes) -> bytes:
        """The subrecords with the keywords added."""
        found = with_keywords(list(subrecords(subs)), keywords, NPC_KEYWORDS_AFTER)
        return b''.join(pack_subrecord(t.decode(), d) for t, d in found)
    return edit


def translated(conds: list, keywords: 'TypeKeywords | None', item: bool) -> 'list | None':
    """Parsed FNV conditions with each type test as keyword tests (HasKeyword on a weapon subject when `item` or a
    creature, WornHasKeyword on an actor or BARE_HANDS, an effect's for radiation); None when one cannot be (no
    keywords, a global, a type FNV lacks, or several negated keywords inside an OR group). conditions.absent has
    settled the tests that always or never hold."""
    out = []
    for i, cond in enumerate(conds):
        if cond['func'] not in TESTS:
            out.append(cond)
            continue
        radiation = cond['func'] == RADIATION
        lacks = keywords is None and not radiation or cond['op_flags'] & C.USE_GLOBAL
        asked = None if lacks else _keywords_held(cond, keywords)
        if asked is None:
            return None
        found, held = asked
        grouped = cond['op_flags'] & C.OR_NEXT or (i and conds[i - 1]['op_flags'] & C.OR_NEXT)
        if not held and len(found) > 1 and grouped:
            return None
        func = C.EFFECT_KEYWORD if radiation else HAS if item or cond['func'] == CREATURE else WORN
        for j, keyword in enumerate(found):
            last = j == len(found) - 1
            joined = cond['op_flags'] & C.OR_NEXT if last else (C.OR_NEXT if held else 0)
            flags = cond['op_flags'] & ~(COMPARE | C.OR_NEXT | C.USE_GLOBAL) | joined
            bare = func == WORN and keyword == UNARMED_KEYWORD
            test = (ANIM, 0, DIFFERS * (not held), BARE_HANDS) if bare else (func, keyword, EQUAL, float(held))
            out.append({**cond, 'func': test[0], 'p1': test[1], 'p2': 0, 'op_flags': flags | test[2], 'value': test[3]})
    return out


def _keywords_held(cond: dict, keywords: 'TypeKeywords | None') -> 'tuple | None':
    """(keywords, whether the test holds when one is present) of one FNV type test; None for a type FNV lacks."""
    if cond['func'] == RADIATION:
        return IRRADIATED, C.compare(cond, math.inf)
    if cond['func'] == ANIM:
        holds = [t for t in range(IN_HAND) if C.compare(cond, float(ANIM_VALUES[t]))]
        held = len(holds) <= IN_HAND // 2
        return [anim_mark(keywords, t) for t in range(IN_HAND) if (t in holds) == held], held
    if not 0 <= cond['p1'] < len(C.FNV_AV_NAMES if cond['func'] == SKILL else CREATURE_TYPES):
        return None
    mark = skill_mark(keywords, cond['p1']) if cond['func'] == SKILL else keywords.keyword(creature_keyword(cond['p1']))
    return [mark], C.compare(cond, 1.0)
