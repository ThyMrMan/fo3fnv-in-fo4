"""The source game's values derived from S.P.E.C.I.A.L. and gear that Fallout 4 derives otherwise.

- Melee damage: both engines add (Strength + fAVDMeleeDamageStrengthOffset) x fAVDMeleeDamageStrengthMult to a melee
  or thrown weapon's damage (FalloutNV.exe 0x644ce0); Fallout 4 multiplies instead, by 1 + fAVDMeleeDamageMult x
  Strength, which combat_feel.SOURCE_RULES sets to 0. The combat rules perk adds FNV's term (Mod Weapon Attack Damage).
- Poison resistance: (Endurance + fAVDPoisonResistEnduranceOffset) x fAVDPoisonResistEnduranceMult, Endurance 1 to
  10; FO4 derives none. An ability the combat rules perk lends every holder adds it a point of Endurance at a time.
- Speed (New Vegas): FalloutNV.exe (0x647d10) slows the body armor's class and a drawn two-handed gun's, and speeds a
  holstered weapon; FO4 slows by a drawn weapon's weight, which the perk turns off (Mod Drawn Weapon Weight Speed
  Effect, as Fallout4.esm's PowerArmorPerk). The player's ability carries FNV's rule (speed_pairs).

See: docs/fork/fo4_combat_feel.md#derived-stats
"""

import struct

from fo4_import.helpers_plugin import actor_value_form
from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike.consumable_effects import effect_pair
from fo4_import.spike.perks import ABILITY, SPELL_TEMPLATE, pack_effect, pack_spell
from fo4_import.spike.type_tests import ANIM_TYPES, anim_keyword
from fo4_import.spike.weapon_skills import EQUAL, OR_NEXT, av_param

#: FO4 entry points Mod Weapon Attack Damage (owner, weapon, target tabs) and Mod Drawn Weapon Weight Speed Effect.
WEAPON_DAMAGE, DAMAGE_TABS, WEAPON_TAB, WEIGHT_SPEED, OWNER_TABS = 35, 3, 1, 97, 1
#: Entry point functions Set Value, Add Value, Add Actor Value Mult; EPFT float.
SET_VALUE, ADD_VALUE, ADD_AV, FLOAT_PARAM = 1, 2, 5, 1
#: FNV weapon types its melee damage adds to (FalloutNV.exe 0x644ce0: 1, 2 and 13).
MELEE_TYPES = ('Melee1Hand', 'Melee2Hand', 'Thrown')
#: Endurance's range in FNV's derivation, and CTDA greater-or-equal.
SPECIAL_RANGE, AT_LEAST = (1, 10), 0x60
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


class SourceStats:
    """The combat rules perk's melee and speed entries and its derived stats ability."""

    def __init__(self, builder, settings: dict, game: str, helper_index: int):
        """`settings` (fnv_settings) of `game` ('falloutnv' or 'fallout3')."""
        self.builder, self.settings, self.game, self.helper_index = builder, settings, game, helper_index

    def entries(self) -> list:
        """[(DATA, tabs, parameters)]: melee damage + Strength's term; New Vegas: no weapon weight slowdown."""
        tabs = {WEAPON_TAB: any_keyword(C.FO4.index('HasKeyword'), anim_keywords(self.builder, MELEE_TYPES))}
        mult = self.settings.get('fAVDMeleeDamageStrengthMult', 0.0)
        offset = self.settings.get('fAVDMeleeDamageStrengthOffset', 0.0) * mult
        strength = actor_value_form('Strength', self.helper_index)
        out = [(bytes([WEAPON_DAMAGE, ADD_AV, DAMAGE_TABS]), tabs, av_param(strength, mult))] if mult else []
        out += [(bytes([WEAPON_DAMAGE, ADD_VALUE, DAMAGE_TABS]), tabs, float_param(offset))] if offset else []
        if self.game == 'falloutnv':
            out.append((bytes([WEIGHT_SPEED, SET_VALUE, OWNER_TABS]), {}, float_param(0.0)))
        return out

    def ability(self) -> 'int | None':
        """Write the ability of FNV's poison resistance from Endurance; its FormID, None with no mult."""
        mult = self.settings.get('fAVDPoisonResistEnduranceMult', 0.0)
        if not mult:
            return None
        effect = self.builder.perks.raising('PoisonResist')
        endurance, get = actor_value_form('Endurance', self.helper_index), C.FO4.index('GetValue')
        low, high = SPECIAL_RANGE
        base = (low + self.settings.get('fAVDPoisonResistEnduranceOffset', 0.0)) * mult
        pairs = effect_pair(effect, base, 0, 0) if base else b''
        pairs += b''.join(effect_pair(effect, mult, 0, 0) + R.pack_ctda(AT_LEAST, float(n), get, endurance)
                          for n in range(low + 1, high + 1))
        fid = self.builder.writer.derive_formid(SITE, ABILITY_EDID)
        template = self.builder.perks.vanilla[SPELL_TEMPLATE][1]
        self.builder.writer.add_record('SPEL', pack_spell(fid, ABILITY_EDID, '', template, pairs))
        return fid


def ability_effect(spell: int) -> bytes:
    """A perk effect lending ability `spell`."""
    return pack_effect(ABILITY, struct.pack('<I', spell), {}, [])


def speed_pairs(builder, settings: dict, effect: int, speed: float) -> bytes:
    """New Vegas's speed rule as conditioned SpeedMult `effect` pairs on the player, whose SpeedMult is `speed`:
    holstered x fMoveNoWeaponMult x (1 - armor), drawn x (1 - armor - weapon), each as SpeedMult points."""
    keyword, worn, out_ = builder.type_keywords.keyword, C.FO4.index('WornHasKeyword'), C.FO4.index('IsWeaponOut')
    drawn, holstered = (R.pack_ctda(EQUAL, float(state), out_) for state in (1, 0))
    classes = [(R.pack_ctda(EQUAL, 1.0, worn, keyword(edid)), settings.get(name, 0.0)) for _, edid, name in ARMOR_CLASSES]
    unclassed = b''.join(R.pack_ctda(EQUAL, 0.0, worn, keyword(edid)) for _, edid, _ in ARMOR_CLASSES)
    hol = settings.get(HOLSTERED, 1.0)
    rows = [(holstered + test, speed * (hol * (1.0 - penalty) - 1.0)) for test, penalty in [(unclassed, 0.0), *classes]]
    rows += [(drawn + test, -speed * penalty) for test, penalty in classes]
    rows += [(drawn + any_keyword(worn, anim_keywords(builder, types)), -speed * settings.get(name, 0.0))
             for types, name in WEAPON_PENALTIES]
    return b''.join(effect_pair(effect, value, 0, 0) + tests for tests, value in rows if abs(value) >= 0.01)
