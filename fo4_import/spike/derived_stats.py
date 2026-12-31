"""The source game's values derived from S.P.E.C.I.A.L. and gear that Fallout 4 derives otherwise.

- Melee damage: both engines add (Strength + fAVDMeleeDamageStrengthOffset) x fAVDMeleeDamageStrengthMult to a melee
  or thrown weapon's damage (FalloutNV.exe 0x644ce0); Fallout 4 multiplies instead, by 1 + fAVDMeleeDamageMult x
  Strength, which combat_feel.SOURCE_RULES sets to 0. The combat rules perk adds FNV's term (Mod Weapon Attack Damage)
  and MeleeDamage, the helper's value of what gear, abilities and scripts add to it (the engine's own, 0x2DE, multiplies).
- Poison and radiation resistance: (Endurance + fAVD<Poison|Rad>ResistEnduranceOffset) x its Mult, Endurance 1 to
  10 (FalloutNV.exe 0x643e40); FO4 derives neither. An ability the combat rules perk lends every holder adds each a
  point of Endurance at a time.
- Speed (New Vegas): FalloutNV.exe (0x647d10) slows the body armor's class and a drawn two-handed gun's, and speeds a
  holstered weapon; FO4 slows by a drawn weapon's weight, which the perk turns off (Mod Drawn Weapon Weight Speed
  Effect, as Fallout4.esm's PowerArmorPerk). The player's ability carries FNV's rule (speed_pairs).
- Speed (Fallout 3): Fallout3.exe (0x6017a0) slows every actor by the weight of everything equipped (WeightSpeed).

See: docs/fork/fo4_combat_feel.md#derived-stats
"""

import struct

from fo4_import.helpers_plugin import actor_value_form
from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike.consumable_effects import effect_pair
from fo4_import.spike.creature_speed import SPEED_MULT, forward_run
from fo4_import.spike.perks import ABILITY, SPELL_TEMPLATE, pack_effect, pack_spell
from fo4_import.spike.setting_edits import changed
from fo4_import.spike.type_tests import ANIM_TYPES, anim_keyword
from fo4_import.spike.weapon_skills import EQUAL, OR_NEXT, av_param
from record_convert.base.plugin_reader import subrecords, walk

#: FO4 entry points Mod Weapon Attack Damage (owner, weapon, target tabs) and Mod Drawn Weapon Weight Speed Effect.
WEAPON_DAMAGE, DAMAGE_TABS, WEAPON_TAB, WEIGHT_SPEED, OWNER_TABS = 35, 3, 1, 97, 1
#: Entry point functions Set Value, Add Value, Add Actor Value Mult; EPFT float.
SET_VALUE, ADD_VALUE, ADD_AV, FLOAT_PARAM = 1, 2, 5, 1
#: FNV weapon types its melee damage adds to (FalloutNV.exe 0x644ce0: 1, 2 and 13).
MELEE_TYPES = ('Melee1Hand', 'Melee2Hand', 'Thrown')
#: Endurance's range in FNV's derivation, and CTDA greater-or-equal.
SPECIAL_RANGE, AT_LEAST = (1, 10), 0x60
#: Resistances both exes derive from Endurance: (actor value, setting prefix); FO4 derives neither.
RESISTS = (('PoisonResist', 'fAVDPoisonResistEndurance'), ('RadResist', 'fAVDRadResistEndurance'))
#: The ability's derive_formid site and key (its EditorID).
SITE, ABILITY_EDID = 'FNV derived stats', 'FNV_DerivedStats'
#: Keywords equipment stamps on body armor (biped slot UpperBody) by FNV BMDT general flag, Heavy before Medium.
ARMOR_CLASSES = ((0x80, 'FNV_BodyArmorHeavy', 'fMoveHeavyArmorPenalty'),
                 (0x08, 'FNV_BodyArmorMedium', 'fMoveMediumArmorPenalty'))
UPPER_BODY = 0x4
#: Drawn two-handed weapon penalties: (FNV weapon types, setting) (FalloutNV.exe 0x647d10, 0x646cb0).
WEAPON_PENALTIES = ((('Handle', 'Launcher'), 'fMove2HBigPenalty'), (('RifleBallistic', 'RifleAutomatic'),
                                                                     'fMove2HRPenalty'))
HOLSTERED = 'fMoveNoWeaponMult'
#: Fallout4.esm's player base record, default movement type, and humanoid actor keyword (ActorTypeNPC).
PLAYER, PLAYER_MOVEMENT, ACTOR_TYPE_NPC = 0x7, 'Player_Default_MT', 0x13794
#: A FO3 weapon's weight as keywords, one per binary digit: its weights are halves, capped at fMoveWeightMax 150.
WEIGHT_BITS, WEIGHT_KEYWORD = tuple(0.5 * 2 ** n for n in range(9)), 'FO3_WeaponWeight'
#: Fallout3.exe's encumbrance effect of a drawn and of a holstered weapon.
DRAWN_EFFECT, HOLSTERED_EFFECT = 'fMoveEncumEffect', 'fMoveEncumEffectNoWea'


def body_armor_keyword(biped: int, general: int) -> 'str | None':
    """ARMOR_CLASSES keyword of FNV armor with BMDT `biped` and `general` flags."""
    if not biped & UPPER_BODY:
        return None
    return next((edid for flag, edid, _ in ARMOR_CLASSES if general & flag), None)


def float_param(value: float) -> list:
    """A float parameter (EPFT 1)."""
    return [(b'EPFT', bytes([FLOAT_PARAM])), (b'EPFD', struct.pack('<f', value))]


def any_keyword(function: int, keywords: list) -> bytes:
    """CTDAs true when `function` holds for any of `keywords`."""
    last = len(keywords) - 1
    return b''.join(R.pack_ctda(EQUAL | (OR_NEXT if i < last else 0), 1.0, function, k) for i, k in enumerate(keywords))


def anim_keywords(builder, types) -> list:
    """The keywords of FNV weapon animation `types` (names in ANIM_TYPES)."""
    return [builder.type_keywords.keyword(anim_keyword(ANIM_TYPES.index(t))) for t in types]


#: How the names of the settings SourceStats reads begin.
READS = ('fAVD', 'fMove')


class SourceStats:
    """The combat rules perk's melee and speed entries and its derived stats ability."""

    def __init__(self, builder, settings: dict, game: str, helper_index: int):
        """`settings` (fnv_settings) of `game` ('falloutnv' or 'fallout3')."""
        self.builder, self.settings, self.game, self.helper_index = builder, settings, game, helper_index
        self.weight = WeightSpeed(builder, settings, game)

    def entries(self) -> list:
        """[(DATA, tabs, parameters)]: melee damage + MeleeDamage + Strength's term; New Vegas: no weapon weight
        slowdown."""
        tabs = {WEAPON_TAB: any_keyword(C.FO4.index('HasKeyword'), anim_keywords(self.builder, MELEE_TYPES))}
        mult = self.settings.get('fAVDMeleeDamageStrengthMult', 0.0)
        offset = self.settings.get('fAVDMeleeDamageStrengthOffset', 0.0) * mult
        shares = (('MeleeDamage', 1.0), ('Strength', mult))
        out = [(bytes([WEAPON_DAMAGE, ADD_AV, DAMAGE_TABS]), tabs, av_param(actor_value_form(name, self.helper_index), by))
               for name, by in shares if by]
        out += [(bytes([WEAPON_DAMAGE, ADD_VALUE, DAMAGE_TABS]), tabs, float_param(offset))] if offset else []
        if self.game == 'falloutnv':
            out.append((bytes([WEIGHT_SPEED, SET_VALUE, OWNER_TABS]), {}, float_param(0.0)))
        return out

    def resist_pairs(self, av: str, prefix: str) -> bytes:
        """The source's resistance `av` from Endurance (settings `prefix` Mult and Offset) as pairs raising it, one
        per Endurance step; none with no mult."""
        mult = self.settings.get(f'{prefix}Mult', 0.0)
        if not mult:
            return b''
        effect = self.builder.perks.raising(av)
        endurance, get = actor_value_form('Endurance', self.helper_index), C.FO4.index('GetValue')
        low, high = SPECIAL_RANGE
        base = (low + self.settings.get(f'{prefix}Offset', 0.0)) * mult
        pairs = effect_pair(effect, base, 0, 0) if base else b''
        return pairs + b''.join(effect_pair(effect, mult, 0, 0) + R.pack_ctda(AT_LEAST, float(n), get, endurance)
                                for n in range(low + 1, high + 1))

    def edited(self) -> bool:
        """Whether a mod changes a READS setting from its masters' value."""
        return any(name.startswith(READS) for name in changed(self.builder, dict))

    def ability(self) -> 'int | None':
        """Write the derived stats ability (resist_pairs per RESISTS, WeightSpeed.ability_pairs, and New Vegas
        speed_pairs for the player and humanoid NPCs); its FormID, None when empty."""
        pairs = b''.join(self.resist_pairs(*resist) for resist in RESISTS) + self.weight.ability_pairs()
        speed = speed_effect(self.builder.perks)
        if speed and self.game == 'falloutnv':
            pairs += speed_pairs(self.builder, self.settings, speed, player_speed(self.builder.fo4, self.settings))
        if not pairs:
            return None
        fid = self.builder.writer.derive_formid(SITE, ABILITY_EDID)
        template = self.builder.perks.vanilla[SPELL_TEMPLATE][1]
        self.builder.writer.add_record('SPEL', pack_spell(fid, ABILITY_EDID, '', template, pairs))
        return fid


def ability_effect(spell: int) -> bytes:
    """A perk effect lending ability `spell`."""
    return pack_effect(ABILITY, struct.pack('<I', spell), {}, [])


def speed_pairs(builder, settings: dict, effect: int, speed: float) -> bytes:
    """New Vegas's speed rule as conditioned SpeedMult `effect` pairs on the player (`speed`) and humanoid NPCs
    (100.0): holstered x fMoveNoWeaponMult x (1 - armor), drawn x (1 - armor - weapon), as SpeedMult points."""
    keyword, worn, out_ = builder.type_keywords.keyword, C.FO4.index('WornHasKeyword'), C.FO4.index('IsWeaponOut')
    drawn, holstered = (R.pack_ctda(EQUAL, float(state), out_) for state in (1, 0))
    classes = [(R.pack_ctda(EQUAL, 1.0, worn, keyword(edid)), settings.get(name, 0.0)) for _, edid, name in ARMOR_CLASSES]
    unclassed = b''.join(R.pack_ctda(EQUAL, 0.0, worn, keyword(edid)) for _, edid, _ in ARMOR_CLASSES)
    hol, get, has_kw = settings.get(HOLSTERED, 1.0), C.FO4.index('GetIsID'), C.FO4.index('HasKeyword')
    tiers = ((R.pack_ctda(EQUAL, 1.0, get, PLAYER), speed),
             (R.pack_ctda(EQUAL, 0.0, get, PLAYER) + R.pack_ctda(EQUAL, 1.0, has_kw, ACTOR_TYPE_NPC), 100.0))
    rows = []
    for who, base in tiers:
        rows += [(who + holstered + test, base * (hol * (1.0 - penalty) - 1.0))
                 for test, penalty in [(unclassed, 0.0), *classes]]
        rows += [(who + drawn + test, -base * penalty) for test, penalty in classes]
        rows += [(who + drawn + any_keyword(worn, anim_keywords(builder, types)), -base * settings.get(name, 0.0))
                 for types, name in WEAPON_PENALTIES]
    return b''.join(effect_pair(effect, value, 0, 0) + tests for tests, value in rows if abs(value) >= 0.01)


def speed_effect(perks) -> 'int | None':
    """Fallout4.esm's constant SpeedMult effect, one that recovers first."""
    return perks.vanilla_raise(SPEED_MULT) if hasattr(perks, 'vanilla_raise') else None


def player_speed(fo4: bytes, settings: dict) -> float:
    """The player's SpeedMult that brings Player_Default_MT's forward run to the source's fMoveBaseSpeed x
    fMoveRunMult; 100 without either."""
    run = settings.get('fMoveBaseSpeed', 0.0) * settings.get('fMoveRunMult', 0.0)
    for rec, _ in walk(fo4, b'MOVT'):
        subs = dict(subrecords(rec.body))
        if subs.get(b'EDID', b'').rstrip(b'\0').decode() == PLAYER_MOVEMENT:
            fo4_run = forward_run(subs[b'SPED'])
            return 100.0 * run / fo4_run if fo4_run and run else 100.0
    return 100.0


class WeightSpeed:
    """Fallout 3's slowdown by equipped weight (Fallout3.exe 0x6017a0), every actor's: a drawn weapon's by FO4's
    own weapon weight rule (combat_feel settings), each worn item's as SpeedMult pairs on its enchantment
    (armor_pairs), a holstered weapon's by its WEIGHT_BITS keywords on the derived stats ability (ability_pairs).
    Points are of the player's SpeedMult (player_speed) or an NPC's 100. New Vegas: nothing.
    See: docs/reference/fallout_player_stats.md#speed-ours
    """

    def __init__(self, builder, settings: dict, game: str):
        """`settings` (fnv_settings) of `game`; off unless Fallout 3 with a weight span."""
        self.builder, self.settings, self.speed = builder, settings, None
        self.cap = settings.get('fMoveWeightMax', 0.0)
        span = self.cap - settings.get('fMoveWeightMin', 0.0)
        self.on, self.per = game == 'fallout3' and span > 0, 1.0 / span if span > 0 else 0.0

    def _who(self) -> list:
        """[(condition, SpeedMult, holstered mult)]: player at player_speed, human NPCs at 100 with holstered mult,
        creatures at 100 without holstered bonus (Fallout3.exe 0x6017a0 IsCharacter)."""
        if self.speed is None:
            self.speed = player_speed(self.builder.fo4, self.settings)
        get, has_kw, hol = C.FO4.index('GetIsID'), C.FO4.index('HasKeyword'), self.settings.get(HOLSTERED, 1.0)
        not_pc = R.pack_ctda(EQUAL, 0.0, get, PLAYER)
        return [(R.pack_ctda(EQUAL, 1.0, get, PLAYER), self.speed, hol),
                (not_pc + R.pack_ctda(EQUAL, 1.0, has_kw, ACTOR_TYPE_NPC), 100.0, hol),
                (not_pc + R.pack_ctda(EQUAL, 0.0, has_kw, ACTOR_TYPE_NPC), 100.0, 1.0)]

    def _slow(self, weight: float, tests: bytes, drawn: bool) -> bytes:
        """Pairs taking `weight`'s share of each actor's speed while its weapon is `drawn` or not, under `tests`."""
        effect = speed_effect(self.builder.perks)
        state = R.pack_ctda(EQUAL, float(drawn), C.FO4.index('IsWeaponOut'))
        share = min(weight, self.cap) * self.per * self.settings.get(DRAWN_EFFECT if drawn else HOLSTERED_EFFECT, 0.0)
        rows = [(who, speed * share * (1.0 if drawn else hol)) for who, speed, hol in self._who()]
        return b''.join(effect_pair(effect, -points, 0, 0) + state + tests + who
                        for who, points in rows if effect and points >= 0.005)

    def armor_pairs(self, weight: float) -> bytes:
        """An armor enchantment's pairs for a worn item of `weight`, drawn and holstered."""
        return self._slow(weight, b'', True) + self._slow(weight, b'', False) if self.on and weight > 0 else b''

    def keywords(self, weight: float) -> list:
        """The WEIGHT_BITS keywords (FormIDs) of a weapon of `weight`, capped and to the half."""
        if not self.on:
            return []
        halves = round(min(weight, self.cap) * 2)
        return [self._keyword(bit) for n, bit in enumerate(WEIGHT_BITS) if halves >> n & 1]

    def _keyword(self, bit: float) -> int:
        """The keyword of weight digit `bit`."""
        return self.builder.type_keywords.keyword(f'{WEIGHT_KEYWORD}{bit:g}'.replace('.', '_'))

    def ability_pairs(self) -> bytes:
        """The holstered weapon's weight, a digit at a time, and holstered fMoveNoWeaponMult for player and human NPCs."""
        if not self.on:
            return b''
        worn, effect = C.FO4.index('WornHasKeyword'), speed_effect(self.builder.perks)
        out = b''.join(self._slow(bit, R.pack_ctda(EQUAL, 1.0, worn, self._keyword(bit)), False) for bit in WEIGHT_BITS)
        holstered = R.pack_ctda(EQUAL, 0.0, C.FO4.index('IsWeaponOut'))
        bonuses = b''.join(effect_pair(effect, speed * (hol - 1.0), 0, 0) + holstered + who
                           for who, speed, hol in self._who() if effect and abs(speed * (hol - 1.0)) >= 0.005)
        return out + bonuses
