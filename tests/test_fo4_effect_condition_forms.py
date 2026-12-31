"""The forms an effect's, perk's, message button's or terminal option's conditions name join the build's form map.

See: docs/fork/fo4_pipeline.md#effect-condition-forms
"""

import struct
from types import SimpleNamespace

from fo4_import.spike import conditions as C
from fo4_import.spike.condition_forms import condition_items, part_tests

LIST, WEAPON, KEYCARD, NOTE, DOOR_KEY = 0x0008945E, 0x00014E13, 0x001645E3, 0x000E8B21, 0x00022643


def _raw(func: str, param: int) -> str:
    """FNV condition `func param == 0`, run on the subject."""
    return struct.pack('<B3xfIIIII', 0, 0.0, C.FNV.index(func), param, 0, 0, 0).hex()


def _export(folder, sig: str, lines: str) -> None:
    """One record of type `sig` in `folder`'s export."""
    folder.joinpath(f'{sig}.txt').write_text(
        f'---RECORD_BEGIN---\nSignature={sig}\nFormID=00001000\nEditorID=T{sig}\n{lines}---RECORD_END---\n', encoding='utf-8')


def test_items_only_effects_and_perks_test_are_made(tmp_path):
    """An enchantment effect's item list and a perk tab's weapon are both asked of the item converter."""
    _export(tmp_path, 'ENCH', f'EffectCount=1\nEffect[0].ConditionCount=1\n'
                              f'Effect[0].Condition[0].Raw={_raw("GetItemCount", LIST)}\n')
    _export(tmp_path, 'PERK', f'ConditionCount=0\nEffect[0].Tab[0].Condition[0].Raw={_raw("GetEquipped", WEAPON)}\n')
    builder = SimpleNamespace(items=SimpleNamespace(item=lambda fnv: fnv | 0x02000000))
    assert condition_items(builder, part_tests(tmp_path), {}) == {LIST: 0x0208945E, WEAPON: 0x02014E13}


def test_items_only_buttons_and_terminal_options_test_are_made(tmp_path):
    """A terminal option's keycard and a message button's note are asked of the item converter too."""
    _export(tmp_path, 'TERM', f'ItemCount=1\nItem[0].Condition[0].Raw={_raw("GetItemCount", KEYCARD)}\n')
    _export(tmp_path, 'MESG', f'Button[1].Condition[0].Raw={_raw("GetHasNote", NOTE)}\n')
    builder = SimpleNamespace(items=SimpleNamespace(item=lambda fnv: fnv | 0x02000000))
    assert condition_items(builder, part_tests(tmp_path), {}) == {KEYCARD: 0x021645E3, NOTE: 0x020E8B21}


def test_items_only_quest_markers_test_are_made(tmp_path):
    """The key an objective's marker waits for is asked of the item converter (#905)."""
    _export(tmp_path, 'QUST', 'Objective[0].Index=11\nObjective[0].Target[0].FormID=00020680\n'
                              f'Objective[0].Target[0].Condition[0].Raw={_raw("GetItemCount", DOOR_KEY)}\n')
    builder = SimpleNamespace(items=SimpleNamespace(item=lambda fnv: fnv | 0x02000000))
    assert condition_items(builder, part_tests(tmp_path), {}) == {DOOR_KEY: 0x02022643}


def test_a_record_without_conditions_names_nothing(tmp_path):
    """No line is made of it."""
    _export(tmp_path, 'SPEL', 'EffectCount=1\nEffect[0].ConditionCount=0\n')
    assert part_tests(tmp_path) == []
