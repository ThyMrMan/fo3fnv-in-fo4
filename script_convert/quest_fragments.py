"""Quest-stage fragment scripts (`_QF_<quest>`) from a QUST's stage logs.

One `Fragment_Stage_NNNN_Item_N` function per stage log entry that has
journal text, a result script, the Complete Quest flag or a conditioned Fail
Quest; the VMAD the importer writes names exactly
these, so the set here must match `quest_stage_fragments` on the import side.

See: docs/commentary/script_convert.md#quest-fragments
"""

from script_convert.constants import papyrus_script_name, script_prefix
from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from script_convert.quest_fragments_falloutnv import aged_first, flag_commands, guarded, item_guard, stage_calls
from script_convert.target import is_fallout4
from script_convert.objective_completion import (
    objective_lines,
    superseded_stages,
    sweep_targets,
)
from script_convert.scro_refs import (
    scro_text,
    preload_scro_refs,
    preload_stage_scro_refs,
    resolve_scro_aliases,
    scro_list,
)
from script_convert.symbols import form_property, property_declarations
from script_convert.trace_points import items

#: Stage log entry flags: finishing the stage completes the quest, or fails it.
LOG_COMPLETES_QUEST, LOG_FAILS_QUEST = 0x01, 0x02


def log_entry_has_fragment(rec: dict, prefix: str) -> bool:
    """Whether a stage log entry needs a fragment (the module notes)."""
    flags = LOG_COMPLETES_QUEST | (LOG_FAILS_QUEST if int(rec.get(prefix + 'ConditionCount', 0) or 0) else 0)
    return bool(rec.get(prefix + 'Text') or (rec.get(prefix + 'ResultScript') or '').strip()
                or int(rec.get(prefix + 'Flags') or 0) & flags)


#: Script-scope re-entrancy latch for the modal chargen menus.
_CHARGEN_LATCH = 'Bool TES4_ChargenMenuBusy = False'


def stage_fragments(rec: dict) -> list:
    """(stage_idx, log_idx, text, script, completes, stage_i, log_j) per fragment."""
    out = []
    for i in range(int(rec.get('StageCount', '0') or 0)):
        stage_idx = int(rec.get(f'Stage[{i}].Index', '0') or 0)
        for j in range(int(rec.get(f'Stage[{i}].LogCount', '0') or 0)):
            text = rec.get(f'Stage[{i}].Log[{j}].Text', '')
            script = rec.get(f'Stage[{i}].Log[{j}].ResultScript', '')
            flags = int(rec.get(f'Stage[{i}].Log[{j}].Flags', '0') or 0)
            if log_entry_has_fragment(rec, f'Stage[{i}].Log[{j}].'):
                out.append((stage_idx, j, text, script, bool(flags & 0x01),
                            i, j))
    return out


def scripted_count(fragments: list) -> int:
    """How many fragments carry a TES4 result script (the stats unit)."""
    return sum(1 for f in fragments if f[3].strip())


def _fragment_lines(conv, rec: dict, xref, edid: str, frag: tuple,
                    plan: tuple, stage_reveals: dict,
                    show_objective: bool, items_run: tuple = ()) -> list:
    """The Papyrus function for one stage log entry; `items_run` (guard, [later items it calls]) for
    Fallout 4 (quest_fragments_falloutnv).

    See: docs/commentary/script_convert.md#complete-flag-ends-the-quest
    """
    stage_idx, log_idx, _text, script_src, completes, i, j = frag
    guard, later = items_run or ('', [])
    scros = scro_list(rec, f'Stage[{i}].Log[{j}].')
    script_src = scro_text(script_src or '', scros, xref)
    if guard:
        script_src = flag_commands(edid, int(rec.get(f'Stage[{i}].Log[{j}].Flags') or 0)) + script_src
    script_src = aged_first(guarded(script_src, guard))
    preload_stage_scro_refs(conv, rec, xref, i, j)
    conv.set_scro_aliases(resolve_scro_aliases(script_src or '', scros, xref))
    name = f'Fragment_Stage_{stage_idx:04d}_Item_{log_idx}'
    out = _stage_marked(name, xref.get_quest_script_type(edid) if items_run else 'Quest')
    out += [f'Function {name}{"_Run" if out else ""}()']
    if show_objective:
        out.extend(objective_lines(plan[0], plan[1], stage_idx, log_idx))
    if completes and not guard:
        out += ['  CompleteAllObjectives()'] * ('ObjectiveCount' not in rec) + ['  CompleteQuest()']
    for gname in stage_reveals.get((edid.lower(), stage_idx), []):
        out.append(f'  {gname}.SetValue(1)')
    if script_src.strip():
        out.extend(items(conv.convert_fragment(script_src, 'Quest')))
    out += [f'  Fragment_Stage_{stage_idx:04d}_Item_{item}()' for item in later]
    out += ['EndFunction', '']
    return out


def _stage_marked(name: str, script: str) -> list:
    """Fragment `name` running `name`_Run inside the quest script's stage mark; [] when the quest has no script.
    See: docs/fork/fo4_pipeline.md#stage-hold
    """
    if script == 'Quest':
        return []
    return [f'Function {name}()', f'  {script} TES4_Owner = (Self as Quest) as {script}',
            '  TES4_Owner.TES4StageBegan()', f'  {name}_Run()', '  TES4_Owner.TES4StageEnded()', 'EndFunction', '']


def _items_run(rec: dict, fragments: list, xref) -> dict:
    """{(stage, item): (guard, [later items])} for a Fallout 4 build, else {}.
    See: docs/fork/fo4_pipeline.md#stage-items
    """
    if not is_fallout4():
        return {}
    calls = stage_calls(fragments)
    return {(f[0], f[1]): (item_guard(rec, f'Stage[{f[5]}].Log[{f[6]}].', xref), calls.get((f[0], f[1]), []))
            for f in fragments}


def _merge_property_types(prop_refs: dict) -> dict:
    """lower name -> (first-seen name, most specific type).

    See: docs/commentary/script_convert.md#property-type-merge
    """
    merged = {}
    for pname, ptype in sorted(prop_refs.items()):
        key = pname.lower()
        if key not in merged:
            merged[key] = (pname, ptype)
            continue
        name, cur = merged[key]
        if (cur == 'Quest' and ptype != 'Quest') or (
                ptype == 'ActorBase' and cur != 'ActorBase'):
            merged[key] = (name, ptype)
    return merged


def _declarations(conv, quest_globals: list, chargen_latch: bool) -> list:
    """Property and latch declarations that follow the ScriptName line.

    See: docs/commentary/script_convert.md#unlock-globals-declared-once
    """
    out = []
    prop_refs = conv.get_property_refs()
    if prop_refs:
        merged = _merge_property_types(prop_refs)
        out += property_declarations({n: t for n, t in merged.values()},
                                     {g.lower() for g in quest_globals})
        out.append('')
    out += [form_property('GlobalVariable', g) for g in quest_globals]
    if chargen_latch:
        out.append(_CHARGEN_LATCH)
    return out


def quest_fragment_psc(rec: dict, edid: str, xref: CrossRefGraph,
                       fragments: list, stage_reveals: dict) -> tuple:
    """(script name, Papyrus source) for one quest's stage fragments.

    A quest with authored objectives displays none of its own: its stage
    indices are not objective indices.
    See: docs/commentary/script_convert.md#one-objective-per-stage
    """
    runs = _items_run(rec, fragments, xref)
    plan = (superseded_stages(rec, fragments),
            sweep_targets(rec, fragments, edid))
    synthesize = 'ObjectiveCount' not in rec and not is_fallout4()
    conv = ScriptConverter(xref)
    preload_scro_refs(conv, rec, xref)
    script_name = papyrus_script_name(edid, script_prefix('_QF_'))
    body, shown, chargen_latch = [], set(), False
    for frag in fragments:
        show = synthesize and bool(frag[2]) and frag[0] not in shown
        if show:
            shown.add(frag[0])
        body += _fragment_lines(conv, rec, xref, edid, frag, plan,
                                stage_reveals, show, runs.get((frag[0], frag[1])))
        chargen_latch = chargen_latch or conv.sc.uses_chargen_menus
    quest_globals = sorted({g for (q, _s), gs in stage_reveals.items()
                            if q == edid.lower() for g in gs})
    lines = ([f'ScriptName {script_name} extends Quest Hidden', '']
             + _declarations(conv, quest_globals, chargen_latch)
             + body + conv.get_fragment_helpers())
    return script_name, '\n'.join(lines)
