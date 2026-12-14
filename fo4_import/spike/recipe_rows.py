"""A recipe's conditions as rows F3NV_RecipeTable checks in Papyrus.

Fallout 4 has no condition record Papyrus can ask about (CNDF is Fallout
76's), so the recipe menu tests each condition itself. The conditions first
convert as dialogue's (say_topics.conditions_of, as FO4 CTDAs); each CTDA
then becomes one row: a function code (CODES, the Papyrus call
F3NV_RecipeTable.Test makes for it), its form, an int parameter, the
reference it runs on (0: the player), the comparison with the OR flag, the
value, and a quest variable's script and property.

See: docs/fork/fo4_crafting_plan.md#rows
"""

import struct
from typing import NamedTuple

from fo4_import.spike.conditions import FO4
from fo4_import.spike.records import RUN_REFERENCE, RUN_SUBJECT
from record_convert.base.plugin_reader import subrecords

#: FO4 condition function -> the row code F3NV_RecipeTable.Test checks it by (its Papyrus call in the comment there).
CODES = {'GetValue': 1, 'HasPerk': 2, 'HasMagicEffect': 3, 'GetItemCount': 4, 'GetEquipped': 5, 'GetInCell': 6,
         'LocationHasKeyword': 7, 'GetStage': 8, 'GetStageDone': 9, 'GetDeadCount': 10, 'GetVMQuestVariable': 11,
         'GetGlobalValue': 12, 'GetMapMarkerVisible': 13, 'GetQuestCompleted': 14, 'GetQuestRunning': 15}
#: CTDA op flags: the comparison bits, OR with the next, the value is a global.
COMPARE, OR, USE_GLOBAL = 0xE0, 0x01, 0x04
#: A row's op: the comparison (0 ==, 1 !=, 2 >, 3 >=, 4 <, 5 <=), plus OR_NEXT when it ORs with the next row.
OR_NEXT = 8
#: The player reference: a row on it runs on the player (subject 0).
PLAYER_REF = 0x14
QUEST_VARIABLE = 'GetVMQuestVariable'
_CTDA = struct.Struct('<B3xfH2xIIIIi')


class Row(NamedTuple):
    """One condition row: code, form, int parameter, subject reference (0: the player), op, value, a quest
    variable's script and property ('' for any other)."""
    code: int
    form: int
    param: int
    subject: int
    op: int
    value: float
    script: str
    prop: str


def rows(blob: bytes, quest_scripts: dict) -> tuple:
    """(rows, '') of CTDA `blob`; (None, why) when one cannot be checked: its function, its run-on or a global value.
    `quest_scripts` {FO4 quest: converted script} names a quest variable's script."""
    out = []
    for tag, data in subrecords(blob):
        if tag == b'CIS1':
            return None, 'a script variable on a reference'
        if tag == b'CIS2' and out:
            out[-1] = out[-1]._replace(prop=data.rstrip(b'\0').decode('utf-8').removeprefix('::').removesuffix('_var'))
        if tag == b'CTDA':
            row, why = _row(*_CTDA.unpack(data[:_CTDA.size]), quest_scripts)
            if row is None:
                return None, why
            out.append(row)
    return out, ''


def _row(op: int, value: float, func: int, p1: int, p2: int, run_on: int, ref: int, _param3: int,
         quest_scripts: dict) -> tuple:
    """(Row, '') of one CTDA's fields; (None, why) when the menu cannot check it."""
    name = FO4.name(func)
    if name not in CODES:
        return None, name
    if op & USE_GLOBAL:
        return None, f'{name} against a global'
    if run_on not in (RUN_SUBJECT, RUN_REFERENCE):
        return None, f'{name} run on {run_on}'
    script = quest_scripts.get(p1, '') if name == QUEST_VARIABLE else ''
    if name == QUEST_VARIABLE and not script:
        return None, f'{name} of a quest with no converted script'
    subject = 0 if run_on == RUN_SUBJECT or ref == PLAYER_REF else ref
    return Row(CODES[name], p1, p2, subject, (op & COMPARE) >> 5 | (OR_NEXT if op & OR else 0), value, script, ''), ''
