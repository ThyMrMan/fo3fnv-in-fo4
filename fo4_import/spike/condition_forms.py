"""FO4 forms for what lines, packages, effects, perks, message buttons, terminal options and quest markers test,
beyond the build's own references.

A line may count or check worn an item no reference places (GetItemCount,
GetEquipped, GetHasNote, which counts the note: FNV's notes are inventory
items on Fallout 4), or a form list of them, or test a form list's members
(IsInList, of a list a script may fill); those are converted on demand,
as script properties are. A line may also test a voice type, a map region
(PlayerInRegion, its location) or a cell or worldspace the build has. What
none of these covers is settled as never there (conditions.without_absent).
All of them see the same forms (condition_map).

See: docs/fork/fo4_pipeline.md#dialogue-conditions
"""

from fo4_import.helpers_plugin import helper_forms
from fo4_import.pipeline.export_index import export_records
from fo4_import.spike import conditions as C
from fo4_import.spike.alignments import FORM_KEY as ALIGNMENTS
from fo4_import.spike.say_topics import PIPBOY_LIGHT, PIPBOY_LIGHT_KEY, SPELL_TEST, actor_values, with_conditions
from fo4_import.spike.type_tests import FORM_KEY as TYPE_KEYWORDS

#: FNV functions whose first parameter is an item or form list, made on demand (IsInList's may be script-filled).
ITEM_TESTS = frozenset({'GetItemCount', 'GetEquipped', 'GetHasNote', 'IsInList', 'IsWeaponInList'})
#: FNV functions whose first parameter is an actor base, made on demand (FFE NPCs exist only as a script spawns them).
ACTOR_TESTS = frozenset({'GetIsID', 'GetDeadCount'})
#: FNV records whose effects, buttons, options or objective targets carry conditions the build converts.
PART_RECORDS = ('ALCH', 'ENCH', 'SPEL', 'PERK', 'MESG', 'TERM', 'QUST')


def condition_map(builder, base: dict, lines: list, helper_index: int) -> dict:
    """FNV to FO4 forms a line's or package's conditions may name: `base` over the items FO4 shares and the actor
    values (helper plugin `helper_index`), then NPC and creature bases, `lines`' items and the built cells
    (condition_forms), perks, radio stations, region globals, the Pip-Boy light's, type keywords and alignments; then
    the packages `lines` test.
    See: docs/fork/fo4_pipeline.md#package-conditions
    """
    out = {**builder.items.shared, **actor_values(helper_index), **base, **builder.npc_ids,
           **builder.creatures.made, **condition_forms(builder, lines), **builder.perks.form_map(),
           **builder.radio.form_map(), **builder.region_watch.form_map(), TYPE_KEYWORDS: builder.type_keywords,
           ALIGNMENTS: getattr(builder, 'alignments', None),
           PIPBOY_LIGHT_KEY: helper_forms(helper_index)['GlobalVariable']['TES4PipBoyLight']}
    if getattr(builder, 'packages', None):
        builder.packages.tested(lines, out)
    return out


def condition_forms(builder, lines: list) -> dict:
    """{FNV form: FO4 form} for `lines`' conditions: items, item lists and actor bases (made now), voice types, races
    and tested classes (Npcs.trait_forms), map regions' locations, encounter zones, the built cells and worldspace
    and the GetInCell groups (cell_families)."""
    npcs = getattr(builder, 'npcs', None)
    voices = getattr(npcs, 'voices', None)
    out = {**getattr(builder, 'cell_ids', {}), **getattr(builder, 'zones', {}), **getattr(builder, 'families', {}),
           **{k: v for k, v in getattr(voices, 'ids', {}).items() if v}}
    out.update(npcs.trait_forms() if npcs else {})
    out.update(getattr(builder, 'regions', {}))
    out.update(condition_items(builder, lines, out))
    out.update(condition_actors(npcs, lines, out))
    out.update(condition_effects(getattr(builder, 'scripts', None), lines))
    out.update(condition_spells(builder, lines, out))
    builder.counts['condition forms'] = len(out)
    return out


def part_tests(export_dir) -> list:
    """Every PART_RECORDS record of `export_dir` and its masters as a line with all its conditions, its own and
    its parts', for the forms they name (master_forms, condition_map).
    See: docs/fork/fo4_pipeline.md#effect-condition-forms
    """
    found = ([raw for key, raw in rec.items() if 'Condition[' in key and key.endswith('.Raw')]
             for sig in PART_RECORDS for rec in export_records(export_dir, sig))
    return [with_conditions({}, raws) for raws in found if raws]


def _tests(lines: list):
    """Every parsed condition of `lines`."""
    for line in lines:
        yield from (C.parse(line[f'Condition[{i}].Raw']) for i in range(int(line.get('ConditionCount', 0) or 0)))


def condition_actors(npcs, lines: list, known: dict) -> dict:
    """{FNV NPC, creature or leveled list: FO4 form} made now (Npcs.actor_form, as a script naming it does) for
    `lines`' actor tests (ACTOR_TESTS) of forms `known` lacks, so a line of an actor a script spawns converts.
    See: docs/fork/fo4_pipeline.md#line-actors
    """
    out = {}
    for cond in _tests(lines) if npcs else ():
        actor = cond['p1']
        if cond['func'] in ACTOR_TESTS and actor >= C.ENGINE_FORMS and actor not in known and actor not in out:
            out[actor] = npcs.actor_form(f'{actor:08X}')
    return {k: v for k, v in out.items() if v}


def condition_effects(scripts, lines: list) -> dict:
    """{(C.EFFECT, FNV script effect): its family keyword} for `lines`' HasMagicEffect tests (ScriptEffects.family_of).
    See: docs/fork/fo4_pipeline.md#effect-tests
    """
    effects = getattr(scripts, 'effects', None)
    tested = {c['p1'] for c in _tests(lines) if c['func'] == C.HAS_EFFECT} if effects else set()
    return {(C.EFFECT, fnv): kw for fnv in sorted(tested) for kw in [effects.family_of(fnv)] if kw}


def condition_spells(builder, lines: list, known: dict) -> dict:
    """{FNV spell or aid item: the FO4 form in its place} made now (Scripts.spell_form, as a script naming it does;
    Items.item) for `lines`' SPELL_TESTs of ones `known` lacks.
    See: docs/fork/fo4_pipeline.md#spell-tests
    """
    tested = {c['p1'] for c in _tests(lines) if c['func'] == SPELL_TEST} - {*known, PIPBOY_LIGHT}
    if not tested or not getattr(builder, 'scripts', None):
        return {}
    names = {int(r['FormID'], 16): r.get('EditorID', '') for r in export_records(builder.export_dir, 'SPEL')}
    made = {spell: builder.scripts.spell_form(names[spell]) if names.get(spell) else builder.items.item(spell)
            for spell in sorted(tested)}
    return {k: v for k, v in made.items() if v}


def condition_items(builder, lines: list, known: dict) -> dict:
    """{FNV item or item list: FO4 form} made now for `lines`' item tests (ITEM_TESTS) of forms `known` lacks;
    {(C.UNMADE, item): 0} for one the build cannot make, which no one can hold.
    See: docs/fork/fo4_dialogue_gaps.md#unmade-items
    """
    out = {}
    for cond in _tests(lines):
        item = cond['p1']
        if cond['func'] in ITEM_TESTS and item and not any(k in known or k in out for k in (item, (C.UNMADE, item))):
            made = builder.items.item(item)
            out[item if made else (C.UNMADE, item)] = made or 0
    return out
