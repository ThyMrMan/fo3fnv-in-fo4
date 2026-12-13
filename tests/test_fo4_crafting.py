"""FNV's recipe menu: the recipe tables, their condition rows, and what each plugin writes.

See: docs/fork/fo4_crafting_plan.md#built
"""

import collections
import struct
from types import SimpleNamespace

from fo4_import.spike import crafting as CR
from fo4_import.spike import recipe_rows as RR
from fo4_import.spike.conditions import FO4
from fo4_import.spike.records import RUN_REFERENCE, RUN_SUBJECT


def _recipe(source: str, inputs: int = 1, outputs: int = 1, rows: int = 0) -> CR.Recipe:
    """A recipe `source` with that many ingredients, outputs and rows."""
    row = RR.Row(2, 0x99, 0, 0, 0, 1.0, '', '')
    return CR.Recipe(source, f'Name {source}', 'Workbench', 'Tab', 0x55, (0, '', 0),
                     [(0x10 + i, i + 1, f'In{i}') for i in range(inputs)],
                     [(0x20 + i, 1, f'Out{i}') for i in range(outputs)], [row] * rows)


def test_chunks_start_a_new_table_when_any_part_would_pass_the_limit():
    """Each part stays within the limit; a lone big recipe gets a table."""
    recipes = [_recipe('a', inputs=2), _recipe('b', inputs=2), _recipe('c', rows=3), _recipe('d', inputs=5)]
    assert [[r.source for r in run] for run in CR.chunks(recipes, limit=4)] == [['a', 'b'], ['c'], ['d']]
    assert CR.chunks([]) == []


def test_table_values_join_each_part_with_its_ends():
    """Per recipe one entry; per part the joined list and each recipe's end in it."""
    values = CR.table_values([_recipe('a', inputs=2, rows=1), _recipe('b', inputs=1)])
    assert values['Names'] == ('strings', ['Name a', 'Name b'])
    assert values['Skills'] == ('objects', [0, 0]) and values['SkillLevels'] == ('ints', [0, 0])
    assert values['InputEnds'] == ('ints', [2, 3]) and values['InputCounts'] == ('ints', [1, 2, 1])
    assert values['OutputEnds'] == ('ints', [1, 2]) and values['OutputForms'] == ('objects', [0x20, 0x20])
    assert values['RowEnds'] == ('ints', [1, 1]) and values['RowCodes'] == ('ints', [2])
    assert values['RowValues'] == ('floats', [1.0])


def _ctda(func: str, op: int = 0, p1: int = 0x99, run_on: int = RUN_SUBJECT, ref: int = 0, value: float = 1.0) -> bytes:
    """One FO4 CTDA subrecord."""
    data = struct.pack('<B3xfH2xIIIIi', op, value, FO4.index(func), p1, 0, run_on, ref, 0)
    return b'CTDA' + struct.pack('<H', len(data)) + data


def _cis2(text: str) -> bytes:
    """A CIS2 subrecord naming a quest variable."""
    data = text.encode() + b'\0'
    return b'CIS2' + struct.pack('<H', len(data)) + data


def test_rows_keep_the_comparison_and_or_and_the_player_is_subject_zero():
    """HasPerk OR (op 0x01), then != on the player reference: OR_NEXT on the first, op 1 and subject 0 on the second."""
    blob = _ctda('HasPerk', 0x01) + _ctda('GetItemCount', 0x20, run_on=RUN_REFERENCE, ref=RR.PLAYER_REF)
    found, why = RR.rows(blob, {})
    assert why == '' and [(r.code, r.op, r.subject) for r in found] == [
        (RR.CODES['HasPerk'], RR.OR_NEXT, 0), (RR.CODES['GetItemCount'], 1, 0)]


def test_a_quest_variable_row_names_its_script_and_property():
    """Script from the quest, property from CIS2 '::Name_var'."""
    found, _ = RR.rows(_ctda('GetVMQuestVariable', p1=0x77) + _cis2('::Done_var'), {0x77: 'MyQuestScript'})
    assert (found[0].script, found[0].prop) == ('MyQuestScript', 'Done')
    assert RR.rows(_ctda('GetVMQuestVariable', p1=0x77), {})[0] is None


def test_a_row_the_menu_cannot_check_skips_with_why():
    """A function without a code, a global value or another run-on returns (None, why)."""
    assert RR.rows(_ctda('GetIsID'), {}) == (None, 'GetIsID')
    assert RR.rows(_ctda('HasPerk', RR.USE_GLOBAL), {}) == (None, 'HasPerk against a global')
    assert RR.rows(_ctda('HasPerk', run_on=1), {})[0] is None


def test_every_code_is_a_fallout_4_condition_function():
    """Each CODES name is in FO4's function table, so a converted CTDA can carry it."""
    assert all(FO4.name(FO4.index(name)) == name for name in RR.CODES)


def _crafting(built: bool = False) -> CR.Crafting:
    """A Crafting over one vanilla category (5) on a stub builder; `built` for a DLC's build."""
    crafting = CR.Crafting.__new__(CR.Crafting)
    writer = SimpleNamespace(records=[], derive_formid=lambda site, key: hash(key) & 0xFFFFFF,
                             from_master=lambda site, key: 0x0100AAAA)
    writer.add_record = lambda sig, rec: writer.records.append(sig)
    crafting.builder = SimpleNamespace(writer=writer, counts=collections.Counter(), built=built,
                                       fnv_id=lambda fid: int(fid, 16), ids=SimpleNamespace(is_own=lambda fid: True))
    crafting.export_dir, crafting.categories = CR.Path('FalloutNV.esm'), {5: {'EditorID': 'CampfireRecipes'}}
    crafting.quest = crafting._form('menu')
    return crafting


def test_named_gives_the_menu_quest_and_each_categorys_keyword():
    """Converted scripts reach the menu by PROPERTY and a category by its EditorID."""
    crafting = _crafting(built=True)
    assert crafting.named() == {CR.PROPERTY: 0x0100AAAA, 'CampfireRecipes': 5}


def test_build_leaves_out_an_unmade_recipe_and_only_the_game_plugin_writes_the_menu():
    """A recipe not made stays out of the tables; a DLC writes keywords and tables, not the menu."""
    crafting = _crafting(built=True)
    crafting.recipes = [{'FormID': '00000100'}, {'FormID': '00000101'}]
    crafting._recipe = lambda rec: _recipe(rec['FormID']) if rec['FormID'].endswith('0') else None
    crafting._menu = lambda listed, tables: crafting.builder.writer.records.append('menu')
    crafting.build()
    assert crafting.builder.writer.records == ['KYWD', 'QUST']
    assert crafting.builder.counts['recipes in the menu'] == 1
    crafting.builder.built = False
    crafting.build()
    assert crafting.builder.writer.records[-1] == 'menu'
