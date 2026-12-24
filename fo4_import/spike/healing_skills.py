"""The source game's healing skills: a consumable's effects scaled by the consumer's skill and perks.

Both engines multiply every effect of a Medicine-flagged consumable (ALCH ENIT flag 0x4) by fMagicMedicineSkillBase
+ Medicine / 100 x fMagicMedicineSkillMult; FalloutNV.exe also every effect of a food (0x2) but Rads by the
Survival pair. Fallout 4's own Medic perks scale stimpaks on Mod Spell Magnitude (29) by a keyword of the item, so
the combat rules perk does the same: consumables stamps each flag's keyword (FLAGS), and an entry per scaled flag
multiplies by the skill. Hardcore's need amounts are script properties, which hardcore scales itself. FNV's Mod
Recovered Health perks (Better Healing) also scale such an item's Health effects (item_healing), which carry
HEALTH_EFFECT for the test.

See: docs/fork/fo4_combat_feel.md#healing-skills
"""

from fo4_import.base.strings import as_text
from fo4_import.base.writer import pack_fo4_record
from fo4_import.helpers_plugin import actor_value_form
from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike.type_tests import SITE as KEYWORD_SITE, with_keywords
from fo4_import.spike.weapon_skills import EQUAL, scaled
from record_convert.base.plugin_reader import FLAG_COMPRESSED, subrecords, walk
from record_convert.base.writer import pack_subrecord

#: FO4 entry point Mod Spell Magnitude, its tab count (owner, spell, target) and its spell tab.
SPELL_MAGNITUDE, MAGNITUDE_TABS, SPELL_TAB = 29, 3, 1
#: FNV ALCH ENIT flag -> (the keyword consumables stamps, the skill scaling it, its settings' prefix).
FLAGS = {0x4: ('FNV_MedicineItem', 'Medicine', 'fMagicMedicineSkill'),
         0x2: ('FNV_FoodItem', 'Survival', 'fMagicSurvivalSkill')}
MEDICINE, FOOD = 0x4, 0x2
#: The flags each game's engine scales: Fallout3.exe only Medicine (docs/reference/fallout_healing.md).
SCALED = {'falloutnv': (MEDICINE, FOOD), 'fallout3': (MEDICINE,)}
#: FNV entry point Mod Recovered Health, whose item part item_healing carries.
RECOVERED_HEALTH = 12
#: The keyword on the FO4 effects FNV's Health effects become; FO4 MGEF tags its KSIZ/KWDA follow.
HEALTH_EFFECT, EFFECT_KEYWORDS_AFTER = 'FNV_HealthEffect', (b'EDID', b'VMAD', b'FULL', b'MDOB')
#: Fallout4.esm MGEF subrecords holding a string ID.
EFFECT_STRINGS = (b'FULL', b'DNAM')


def flag_keywords(flags: int) -> list:
    """EditorIDs of the FLAGS keywords an ALCH with ENIT `flags` carries."""
    return [edid for flag, (edid, _, _) in FLAGS.items() if flags & flag]


def own_keywords(effects: set, known: dict) -> tuple:
    """(keywords, effects without one): keywords of `effects` that no Fallout4.esm effect on another actor value
    carries; `known` {effect: (actor value, keywords)} (Consumables.effect_keywords).
    See: docs/fork/fo4_combat_feel.md#healing-skills
    """
    avs = {known[fid][0] for fid in effects if fid in known}
    shared = {k for av, keywords in known.values() if av not in avs for k in keywords}
    own = {fid: set(known[fid][1]) - shared if fid in known else set() for fid in effects}
    return sorted(set().union(*own.values())), sorted(fid for fid, keywords in own.items() if not keywords)


def skill_terms(settings: dict, flag: int, helper_index: int) -> tuple:
    """(skill actor value, base, mult): `flag`'s scale, base + skill / 100 x mult."""
    _, skill, prefix = FLAGS[flag]
    return actor_value_form(skill, helper_index), settings.get(f'{prefix}Base', 1.0), settings.get(f'{prefix}Mult', 0.5)


def item_healing(keywords, entry: tuple) -> tuple:
    """FNV Mod Recovered Health `entry` (DATA, tabs, parameters, as converted) on Mod Spell Magnitude: its function,
    owner tests and value on the Health effects (HEALTH_EFFECT) of a Medicine or food item, as FalloutNV.exe
    applies it to an item's Health; `keywords` the build's TypeKeywords.
    See: docs/fork/fo4_combat_feel.md#better-healing
    """
    data, tabs, params = entry
    has, keyword = C.FO4.index('EPMagic_SpellHasKeyword'), keywords.keyword
    tests = R.pack_ctda(EQUAL | C.OR_NEXT, 1.0, has, keyword(FLAGS[MEDICINE][0]))
    tests += R.pack_ctda(EQUAL, 1.0, has, keyword(FLAGS[FOOD][0])) + R.pack_ctda(EQUAL, 1.0, has, keyword(HEALTH_EFFECT))
    return bytes([SPELL_MAGNITUDE, data[1], MAGNITUDE_TABS]), {**tabs, SPELL_TAB: tests}, params


def mark_health_effects(builder) -> None:
    """Override the Fallout4.esm effects the build's FNV Health effects became (Effects.health) to carry
    HEALTH_EFFECT, when a perk tests it (item_healing wrote the keyword); one of ours is counted, unmarked.
    See: docs/fork/fo4_combat_feel.md#better-healing
    """
    keyword, consumables = builder.writer.derive_formid(KEYWORD_SITE, HEALTH_EFFECT), getattr(builder, 'consumables', None)
    if consumables is None or keyword not in builder.type_keywords.written:
        return
    left = set(consumables.effects.health)
    for rec, _ in walk(builder.fo4, b'MGEF'):
        if rec.form_id in left:
            left.discard(rec.form_id)
            subs = with_keywords([(t, as_text(t, d, EFFECT_STRINGS)) for t, d in subrecords(rec.body)], [keyword],
                                 EFFECT_KEYWORDS_AFTER)
            body = b''.join(pack_subrecord(t.decode(), d) for t, d in subs)
            builder.writer.add_record('MGEF', pack_fo4_record('MGEF', rec.form_id, rec.flags & ~FLAG_COMPRESSED, body))
            builder.counts['MGEF (Health effect keyword)'] += 1
    builder.counts['Health effect left unmarked (not Fallout4.esm\'s)'] += len(left)


class HealingSkills:
    """The combat rules perk's Mod Spell Magnitude entries of the source game's healing skills."""

    def __init__(self, builder, settings: dict, game: str, helper_index: int):
        """`settings` (fnv_settings) of `game` ('falloutnv' or 'fallout3')."""
        self.builder, self.settings, self.game, self.helper_index = builder, settings, game, helper_index

    def entries(self) -> list:
        """[(DATA, tabs, parameters)]: per scaled flag, an item with its keyword x the skill; food's Rads unscaled
        by keywords only Rads effects carry (own_keywords), as the spell tab test matches an effect's keywords too.
        Marks the Health effects a perk's item_healing tests (mark_health_effects), all items made by now."""
        has, out = C.FO4.index('EPMagic_SpellHasKeyword'), []
        consumables = getattr(self.builder, 'consumables', None)
        rads, unmarked = own_keywords(consumables.effects.rads, consumables.effect_keywords) if consumables else ([], [])
        self.builder.counts['food Rads effect scaled (no keyword of its own)'] += len(unmarked)
        mark_health_effects(self.builder)
        for flag in SCALED[self.game]:
            av, base, mult = skill_terms(self.settings, flag, self.helper_index)
            tests = R.pack_ctda(EQUAL, 1.0, has, self.builder.type_keywords.keyword(FLAGS[flag][0]))
            tests += b''.join(R.pack_ctda(EQUAL, 0.0, has, k) for k in rads) if flag == FOOD else b''
            out += scaled(SPELL_MAGNITUDE, MAGNITUDE_TABS, {SPELL_TAB: tests}, av, base, mult) if av is not None else []
        return out
