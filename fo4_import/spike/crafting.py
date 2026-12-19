"""FNV crafting on Fallout 4: FNV's recipe menu, opened where the player stands, as our own menu.

FNV opens its recipe menu from a script, `ShowRecipeMenu <category>`: a
station's (workbench, reloading bench, campfire, a mod's own) or a dialogue
line's. It lists the category's recipes (RCPE) the player's conditions
allow, with the skill each needs, the ingredients held and a quantity.
Fallout 4's crafting needs workbench furniture and shows neither a skill nor
a quantity, so:

- every recipe category becomes a keyword on its FNV FormID: the argument
  the converted ShowRecipeMenu passes to F3NV_RecipeMenu.Show;
- the stations stay activators running their converted scripts;
- each plugin's own recipes become recipe tables, start-game quests running
  F3NV_RecipeTable (names, station, sub-category, skill, ingredients,
  outputs, and the conditions as rows, recipe_rows), no array past
  ARRAY_MAX entries; each adds itself to the menu's list as it starts;
- the game plugin writes the menu quest (F3NV_RecipeMenu, with a player
  alias registering the menu on each load), that list and the movie.

See: docs/fork/fo4_crafting_plan.md#built
"""

from pathlib import Path
from typing import NamedTuple

from fo4_import.base.exe_settings import default_text
from fo4_import.base.support_records import pack_script_quest
from fo4_import.base.vmad import quest_fragments
from fo4_import.crafting import movie
from fo4_import.helpers_plugin import actor_value_form
from fo4_import.pipeline.export_index import export_records, own_records, setting
from fo4_import.spike import records as R
from fo4_import.spike.challenges import counting_quest
from fo4_import.spike.condition_forms import condition_actors, condition_items
from fo4_import.spike.conditions import fnv_av_name
from fo4_import.spike.recipe_rows import rows
from fo4_import.spike.say_topics import blocker, conditions_of

#: derive_formid site of the menu's records: the menu quest ('menu'), its list ('tables'), each table (its key).
SITE = 'FNV recipe menu'
QUEST, SCRIPT, PLAYER_SCRIPT, TABLE_SCRIPT = 'FNV_RecipeMenu', 'F3NV_RecipeMenu', 'F3NV_RecipeMenuPlayer', 'F3NV_RecipeTable'
#: The property converted scripts reach the menu quest through (command_rows_fallout4's showrecipemenu).
PROPERTY = 'TES4RecipeMenu'
#: Entries a Papyrus array holds at most: no table array is longer.
ARRAY_MAX = 128
#: The player reference (the menu quest's alias); FNV's skill actor values' FormIDs: index + AVIF_BASE.
PLAYER, AVIF_BASE = 0x14, 0x490
#: The menu's texts in F3NV_RecipeMenu.as's order: (FNV setting, FalloutNV.exe's default).
TEXTS = (('sRecipes', 'RECIPES'), ('sMadeAt', 'Made at ...'), ('sSkillRequirement', 'Skill Requirement'),
         ('sIngredients', 'Ingredients'), ('sAccept', 'Accept'), ('sExit', 'Exit'), ('sHowMany', 'How many?'),
         ('sCancel', 'Cancel'))
#: F3NV_RecipeTable's per-recipe properties: (property, kind, Recipe field, index into it or None).
RECIPE_COLUMNS = (('Names', 'strings', 'name', None), ('Stations', 'strings', 'station', None),
                  ('Tabs', 'strings', 'tab', None), ('Categories', 'objects', 'category', None),
                  ('Skills', 'objects', 'skill', 0), ('SkillTexts', 'strings', 'skill', 1),
                  ('SkillLevels', 'ints', 'skill', 2))
#: Its per-part properties: (Recipe field, its ends property, [(property, kind, index into a part)]).
PART_COLUMNS = (('inputs', 'InputEnds', (('InputForms', 'objects', 0), ('InputCounts', 'ints', 1),
                                         ('InputNames', 'strings', 2))),
                ('outputs', 'OutputEnds', (('OutputForms', 'objects', 0), ('OutputCounts', 'ints', 1))),
                ('rows', 'RowEnds', (('RowCodes', 'ints', 0), ('RowForms', 'objects', 1), ('RowParams', 'ints', 2),
                                     ('RowSubjects', 'objects', 3), ('RowOps', 'ints', 4),
                                     ('RowValues', 'floats', 5), ('RowScripts', 'strings', 6),
                                     ('RowProperties', 'strings', 7))))


class Recipe(NamedTuple):
    """A recipe as the menu lists it: its FNV FormID, name, station, sub-category, category keyword, skill (actor
    value or 0, its "Name level" text or '', level), ingredients and outputs [(form, count, name)], condition rows
    (recipe_rows.Row)."""
    source: str
    name: str
    station: str
    tab: str
    category: int
    skill: tuple
    inputs: list
    outputs: list
    rows: list


def chunks(recipes: list, limit: int = ARRAY_MAX) -> list:
    """`recipes` in runs whose recipes, ingredients, outputs and rows each number at most `limit`."""
    out, run, sizes = [], [], (0, 0, 0, 0)
    for recipe in recipes:
        adds = (1, len(recipe.inputs), len(recipe.outputs), len(recipe.rows))
        if run and any(have + add > limit for have, add in zip(sizes, adds)):
            out.append(run)
            run, sizes = [], (0, 0, 0, 0)
        run.append(recipe)
        sizes = tuple(have + add for have, add in zip(sizes, adds))
    return out + [run] if run else out


def table_values(recipes: list) -> dict:
    """F3NV_RecipeTable's value properties for `recipes`: per recipe, then its ingredients, outputs and rows (each
    part's end in its joined list, then their columns)."""
    out = {prop: (kind, [getattr(r, field) if at is None else getattr(r, field)[at] for r in recipes])
           for prop, kind, field, at in RECIPE_COLUMNS}
    for field, ends, columns in PART_COLUMNS:
        parts = [getattr(r, field) for r in recipes]
        out[ends] = ('ints', [sum(len(p) for p in parts[:i + 1]) for i in range(len(parts))])
        joined = [x for part in parts for x in part]
        out.update({prop: (kind, [x[at] for x in joined]) for prop, kind, at in columns})
    return out


class Crafting:
    """FNV crafting written through a cell builder: `named` for converted scripts, `build` for the tables and menu."""

    def __init__(self, builder, export_dir: Path, helper_index: int):
        """The export's recipe categories and skill names, the plugin's own recipes, the menu quest's FormID."""
        self.builder, self.export_dir, self.helper_index, self.forms = builder, Path(export_dir), helper_index, None
        self.categories = {int(r['FormID'], 16): r for r in export_records(export_dir, 'RCCT')}
        self.recipes = list(own_records(export_dir, 'RCPE'))
        self.skills = {int(r['FormID'], 16): r.get('FULL', '') for r in export_records(export_dir, 'AVIF')}
        self.quest = self._form('menu') if self.categories else None

    def _form(self, key: str) -> 'int | None':
        """`key`'s FormID: the game plugin's own, else its master's (None: none)."""
        writer = self.builder.writer
        return writer.from_master(SITE, key) if self.builder.built else writer.derive_formid(SITE, key)

    def keyword(self, category: int) -> int:
        """The keyword of FNV recipe category `category`: its FNV FormID."""
        return self.builder.fnv_id(f'{category:08X}')

    def named(self) -> dict:
        """{property: form}: PROPERTY the menu quest, each category's EditorID its keyword."""
        if self.quest is None:
            return {}
        return {PROPERTY: self.quest, **{r['EditorID']: self.keyword(fid) for fid, r in self.categories.items()}}

    def build(self) -> None:
        """Write the plugin's own category keywords and recipe tables, and for the game plugin the menu.
        See: docs/fork/fo4_crafting_plan.md#built
        """
        if self.quest is None:
            self.builder.counts['recipes left out (no recipe menu: its master has none)'] += len(self.recipes)
            return
        for fid, rec in self.categories.items():
            if self.builder.ids.is_own(fid):
                self.builder.writer.add_record('KYWD', R.pack_kywd(self.keyword(fid), f'FNV_{rec["EditorID"]}', 0, ''))
        made = [r for r in (self._recipe(rec) for rec in self.recipes) if r is not None]
        listed = self._form('tables')
        tables = [self._table(run, listed) for run in chunks(made)]
        if not self.builder.built:
            self._menu(listed, tables)

    def _table(self, recipes: list, listed: int) -> int:
        """The start-game quest holding table `recipes` (keyed by its first recipe), which joins list `listed`."""
        stem, first = Path(self.export_dir.name).stem, recipes[0].source
        fid = self.builder.writer.derive_formid(SITE, f'table {first}')
        vmad = quest_fragments('', [], scripts=[(TABLE_SCRIPT, {'Tables': listed}, table_values(recipes))])
        self.builder.writer.add_record('QUST', pack_script_quest(fid, f'FNV_RecipeTable_{stem}_{first}', vmad))
        self.builder.counts['recipe tables'] += 1
        self.builder.counts['recipes in the menu'] += len(recipes)
        return fid

    def _menu(self, listed: int, tables: list) -> None:
        """The menu quest (SCRIPT: the tables' list and the texts; its player alias PLAYER_SCRIPT), the list of the
        game's `tables` and the movie."""
        writer = self.builder.writer
        writer.add_record('FLST', R.pack_flst(listed, 'FNV_RecipeTables', tables))
        texts = [setting(self.export_dir, name, '') or default_text(name) or text for name, text in TEXTS]
        links = {'Tables': listed}
        if getattr(self.builder, 'challenges', None) is not None:
            links['Challenges'] = counting_quest(writer)
        vmad = quest_fragments('', [], aliases=[(0, self.quest, [(PLAYER_SCRIPT, {}, {})])],
                               scripts=[(SCRIPT, links, {'Texts': ('strings', texts)})])
        writer.add_record('QUST', R.pack_qust(self.quest, QUEST, '', 0, [], 'Player', PLAYER, vmad))
        used = self.builder.scripts.used
        used += [s for s in (SCRIPT, PLAYER_SCRIPT, TABLE_SCRIPT) if s not in used]
        installed = movie.install(self.builder.data_dir)
        self.builder.counts['recipe menu movie installed'] = installed
        self.builder.counts['recipe menu movie missing (no Flex SDK)'] = 1 - installed

    def _recipe(self, rec: dict) -> 'Recipe | None':
        """Recipe `rec` as the menu lists it; None (counted, with why) without a category, an item or a condition."""
        category = int(rec.get('DATA.Category', '0'), 16)
        inputs, outputs = self._items(rec, 'Ingredient'), self._items(rec, 'Output')
        missing = next((f'{kind.lower()} {rec[f"{kind}[{i}].FormID"]}' for kind, items in
                        (('Ingredient', inputs), ('Output', outputs)) for i, item in enumerate(items) if item[0] is None), '')
        found, why = self._rows(rec)
        skill = self._skill(rec)
        why = ('no category' if category not in self.categories else missing or ('no output' if not outputs else '')
               or ('skill' if skill is None else why))
        if why:
            self.builder.counts[f'recipe skipped ({why})'] += 1
            return None
        sub = self.categories.get(int(rec.get('DATA.SubCategory', '0'), 16), {})
        return Recipe(rec['FormID'], rec.get('FULL', ''), self.categories[category].get('FULL', ''), sub.get('FULL', ''),
                      self.keyword(category), skill, inputs, outputs, found)

    def _items(self, rec: dict, kind: str) -> list:
        """[(FO4 item or None, count, FNV name)] of a recipe's Ingredient or Output parts."""
        items, out = self.builder.items, []
        for i in range(int(rec.get(f'{kind}Count', 0))):
            fnv = int(rec[f'{kind}[{i}].FormID'], 16)
            name = items.records.get(fnv, (None, {}))[1].get('FULL', '')
            out.append((items.item(fnv), int(rec[f'{kind}[{i}].Count']), name))
        return out

    def _skill(self, rec: dict) -> 'tuple | None':
        """(skill actor value, "Name level", level) of recipe `rec`; (0, '', 0) for none, None for one not built."""
        skill = int(rec.get('DATA.Skill', -1))
        if skill < 0:
            return 0, '', 0
        av, level = actor_value_form(fnv_av_name(skill), self.helper_index), int(float(rec.get('DATA.Level', 0)))
        name = self.skills.get(AVIF_BASE + skill) or fnv_av_name(skill)
        return None if av is None else (av, f'{name} {level}', level)

    def _rows(self, rec: dict) -> tuple:
        """(the recipe's condition rows, '') as dialogue's convert; (None, why) when one does not.
        See: docs/fork/fo4_pipeline.md#recipe-conditions
        """
        forms, script_vars = self._forms(), self.builder.script_vars
        blob = conditions_of(rec, forms, script_vars)
        if blob is None:
            return None, blocker(rec, forms, script_vars) or 'condition'
        quest_scripts = {forms[q]: script for q, (script, _) in script_vars.items() if q in forms}
        return rows(blob, quest_scripts)

    def _forms(self) -> dict:
        """The build's condition forms (builder.forms) and the items and actors the recipes test, made once."""
        if self.forms is None:
            known = dict(self.builder.forms)
            known.update(condition_items(self.builder, self.recipes, known))
            known.update(condition_actors(getattr(self.builder, 'npcs', None), self.recipes, known))
            self.forms = known
        return self.forms
