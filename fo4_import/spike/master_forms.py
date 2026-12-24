"""The forms a dependent build's conditions name that only its built masters hold.

A build maps what it makes, so a mod's line testing a voice type no actor of the mod has, or a quest or talking
object the mod does not hold, would be settled as never true, though the game it is built on has them. These are the
masters' own records of the forms its lines name, and the mirrors of their quests' objectives and variables, as the
masters' builds' lines name them.

See: docs/fork/fo4_plugin_layout.md#master-condition-forms
"""

from fo4_import.pipeline.export_index import export_records
from fo4_import.spike import conditions as C
from fo4_import.spike.npcs import MADE_SITE
from fo4_import.spike.quest import QVAR_SITE, objective_key
from fo4_import.spike.say_topics import QUEST_VARIABLE, raws
from record_convert.base.conditions_falloutnv import OBJECTIVE_FUNCS
from script_convert.quest_var_mirrors import quest_var_global_name


def master_forms(builder, export_dir, lines: list) -> dict:
    """{FNV form or mirror key: FO4 form} of what `lines`' conditions name that a built master holds under the
    form's own id, and the mirrors they test of its quests (objective_globals' and quest_var_globals' keys); {} for
    a build without masters."""
    if builder.in_masters is None:
        return {}
    tests = {(t['func'], t['p1'], t['p2']) for t in (C.parse(raw) for line in lines for raw in raws(line))}
    slots = {func: C.FNV.form_slots.get(C.FNV.index(func), ()) for func in {t[0] for t in tests}}
    named = {t[slot] for t in tests for slot in (1, 2) if slot in slots[t[0]] and t[slot] >= C.ENGINE_FORMS}
    held = {fnv: builder.ids.held(fnv) for fnv in sorted(named) if not builder.ids.is_own(fnv)}
    out = {fnv: fid for fnv, fid in held.items() if fid in builder.in_masters}
    quests = {int(r['FormID'], 16): r for r in export_records(export_dir, 'QUST')}
    for func, quest, index in sorted(t for t in tests if t[1] in out and t[1] in quests):
        found = {key: builder.writer.from_master(*asked) for key, asked in _mirrors(builder, func, quests[quest], index)}
        out.update({key: fid for key, fid in found.items() if fid})
    return out


def _mirrors(builder, func: str, quest: dict, index: int) -> list:
    """[(form map key, its global's (ledger site, key))] of what condition `func` reads of FNV `quest`'s `index`: a
    variable's mirror (the game's quests' only: a DLC's lines read its quests' variables themselves), or an
    objective's per state."""
    fnv = int(quest['FormID'], 16)
    if C.FNV.index(func) in OBJECTIVE_FUNCS:
        return [((fnv, index, state), (MADE_SITE, objective_key(quest['FormID'], index, state)))
                for state in OBJECTIVE_FUNCS.values()]
    name = builder.script_vars.get(fnv, ('', {}))[1].get(index) if func == QUEST_VARIABLE and not fnv >> 24 else None
    return [(('qvar', fnv, index), (QVAR_SITE, quest_var_global_name(quest['EditorID'], name)))] if name else []
