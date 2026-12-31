"""An FNV quest as an FO4 QUST, for the cell spike.

The quest keeps its name, priority, stages (a log entry each, with FNV's
complete flag), objectives and scripts: its quest script attached plainly
and its converted stage results (`FALLOUTNV_QF_<quest>`) as stage fragments,
both filled by attach.ObjectScripts. An objective's targets become forced
reference aliases, one per target. It is not start-game enabled: the spike
starts it by setting its first stage.

See: docs/fork/fo4_spikes.md#spike-2-vcg01
"""

from fo4_import.base.support_records import pack_global
from fo4_import.base.vmad import quest_fragments
from fo4_import.pipeline.export_index import export_records
from fo4_import.spike import records as R
from fo4_import.spike.conditions import AUTHORED
from fo4_import.spike.readiness import TARGET_NOT_BUILT
from fo4_import.spike.say_topics import conditions_under, shown_when
from fo4_import.spike.script import QUEST, prefix, stage_fragments
from record_convert.base.conditions_falloutnv import OBJECTIVE_FUNCS
from record_convert.base.objectives_falloutnv import objective_global_name
from script_convert.quest_var_mirrors import quest_var_global_name, tested_quest_vars

#: The alias a quest's conversation scenes play on; TES4Polyfill.StartConversation fills it.
SPEAKER_ALIAS = 0
#: The other NPC's alias in an NPC-to-NPC talk (StartConversation's 1000), past the objective aliases.
LISTENER_ALIAS = 1000
#: derive_formid site of a quest variable's mirror global (key: the global's name).
QVAR_SITE = 'FNV qvar GLOB'
#: FNV QUST DATA flag Start Game Enabled.
START_GAME = 0x01
#: A stage log entry's Complete Quest and Fail Quest flags, the same bits in FNV, FO3 and FO4 (QSDT).
LOG_FLAGS, FAIL = 0x03, 0x02
#: Count of conditioned Fail Quest log entries, which the stage's one FO4 entry cannot carry (Papyrus cannot fail).
CONDITIONED_FAIL = 'QUST stage Fail Quest dropped (conditioned)'
#: An objective target's Compass Marker Ignores Locks, the same bit in FNV's target flags and FO4's QSTA.
IGNORES_LOCKS = 0x01


def _numbered(rec: dict, prefix: str) -> list:
    """Indices i of an export record's `prefix`[i] entries."""
    out = []
    while f'{prefix}[{len(out)}].Index' in rec:
        out.append(len(out))
    return out


def objectives(rec: dict, ref_ids: dict, first: int = 0, conditions=lambda prefix: b'') -> tuple:
    """(objectives [(index, text, [(alias id, flags, CTDAs)])], aliases [(id, name, reference)]) of FNV quest `rec`.

    `ref_ids` is {FNV FormID (hex): FO4 reference}; a target not converted is
    dropped. A target's alias id is `first` plus its place among the quest's
    distinct authored targets, built or not, so building more moves none.
    `conditions(prefix)` packs the target's conditions under `prefix`.
    See: docs/fork/fo4_tool_audit.md#formids
    See: docs/fork/fo4_pipeline.md#objective-targets
    """
    keys = [key for i in _numbered(rec, 'Objective') for key in _numbered_keys(rec, f'Objective[{i}].Target', 'FormID')]
    place = {fnv: first + n for n, fnv in enumerate(dict.fromkeys(rec[key].upper() for key in keys))}
    out = []
    for i in _numbered(rec, 'Objective'):
        targets = [(place[rec[key].upper()], target_flags(rec, key[:-len('FormID')]), conditions(key[:-len('FormID')]))
                   for key in _numbered_keys(rec, f'Objective[{i}].Target', 'FormID') if rec[key].upper() in ref_ids]
        out.append((int(rec[f'Objective[{i}].Index']), rec.get(f'Objective[{i}].Text', ''), targets))
    return out, [(alias, f'Target{fnv}', ref_ids[fnv]) for fnv, alias in place.items() if fnv in ref_ids]


def target_flags(rec: dict, prefix: str) -> int:
    """Target `prefix`'s QSTA flags: FNV's Compass Marker Ignores Locks."""
    return int(rec.get(f'{prefix}Flags') or 0) & IGNORES_LOCKS


def _target_conditions(rec: dict, prefix: str, builder) -> bytes:
    """Target `prefix`'s conditions as CTDAs (shown_when), counted when they cannot convert.
    See: docs/fork/fo4_pipeline.md#objective-targets
    """
    tests = conditions_under(rec, prefix)
    show, stopped = shown_when(tests, builder.forms, builder.script_vars) if tests else (b'', '')
    if stopped:
        builder.counts[f'quest marker shown always: {stopped} ({rec["EditorID"]})'] += 1
    return show


def stage_flags(rec: dict, stage: int, counts) -> int:
    """The Complete/Fail flags of FNV stage `stage`'s log entries without conditions (each always applies); a
    conditioned Fail cannot be a flag of the stage's one FO4 entry, and is counted.
    See: docs/fork/fo4_pipeline.md#stage-items
    """
    flags = 0
    for key in _numbered_keys(rec, f'Stage[{stage}].Log', 'Flags'):
        value = int(rec[key]) & LOG_FLAGS
        if conditions_under(rec, key[:-len('Flags')]):
            counts[CONDITIONED_FAIL] += bool(value & FAIL)
        else:
            flags |= value
    return flags


def missing_targets(rec: dict, ref_ids: dict) -> list:
    """'objective <n>: <FormID>' of `rec`'s objective targets not in `ref_ids`."""
    return [f'objective {rec[f"Objective[{i}].Index"]}: {rec[key].upper()}' for i in _numbered(rec, 'Objective')
            for key in _numbered_keys(rec, f'Objective[{i}].Target', 'FormID') if rec[key].upper() not in ref_ids]


def _numbered_keys(rec: dict, prefix: str, field: str) -> list:
    """The keys `<prefix>[k].<field>` of `rec`, k from 0 while present."""
    keys, k = [], 0
    while f'{prefix}[{k}].{field}' in rec:
        keys.append(f'{prefix}[{k}].{field}')
        k += 1
    return keys


def objective_key(quest: str, index: int, state: str) -> str:
    """new_id key of quest `quest`'s objective `index` mirror global for `state`."""
    return f'GLOB {quest} {index} {state}'


def objective_globals(builder, recs: list) -> dict:
    """Mirror globals of FNV quests `recs`' objective states, written and named for scripts.

    Returns {(FNV quest FormID, objective index, state): global}, the keys conditions_of looks up, and
    {(AUTHORED, FNV quest FormID): its objective indexes}.
    """
    out = {}
    for rec in recs:
        out[(AUTHORED, int(rec['FormID'], 16))] = frozenset(
            int(rec[f'Objective[{i}].Index']) for i in _numbered(rec, 'Objective'))
        for i in _numbered(rec, 'Objective'):
            for state in OBJECTIVE_FUNCS.values():
                index = int(rec[f'Objective[{i}].Index'])
                fid = builder.new_id(objective_key(rec['FormID'], index, state))
                name = objective_global_name(rec['EditorID'], index, state)
                builder.writer.add_record('GLOB', pack_global(fid, name))
                out[(int(rec['FormID'], 16), index, state)] = builder.scripts.named[name] = fid
    builder.counts['GLOB'] += sum(key[0] != AUTHORED for key in out)
    return out


def quest_var_globals(builder, export_dir, recs: list) -> dict:
    """Mirror globals of the variables of FNV quests `recs` that packages test, and of any quest's that their
    lines (builder.say) test, written and named for scripts (builder.script_vars names them);
    {('qvar', quest FormID, variable index): global}. A quest the build leaves out keeps its global at 0.
    See: docs/fork/fo4_pipeline.md#packages
    """
    built = {int(r['FormID'], 16) for r in recs}
    tested = {var for var in tested_quest_vars(export_records(export_dir, 'PACK')) if var[0] in built}
    tested |= tested_quest_vars(line for r in recs for line in builder.say.infos.get(r['FormID'].upper(), []))
    edids, out = {int(r['FormID'], 16): r['EditorID'] for r in export_records(export_dir, 'QUST')}, {}
    for quest, index in sorted(tested):
        variable = builder.script_vars.get(quest, ('', {}))[1].get(index)
        if quest in edids and variable:
            name = quest_var_global_name(edids[quest], variable)
            fid = builder.writer.derive_formid(QVAR_SITE, name)
            builder.writer.add_record('GLOB', pack_global(fid, name))
            out[('qvar', quest, index)] = builder.scripts.named[name] = fid
    builder.counts['quest variable GLOB'] += len(out)
    return out


def first_items(fragments: list) -> list:
    """Each stage's first fragment of `fragments` [(stage, item, function)], on its one log entry (0).
    See: docs/fork/fo4_pipeline.md#stage-items
    """
    firsts = {}
    for stage, _item, function in fragments:
        firsts.setdefault(stage, (stage, 0, function))
    return list(firsts.values())


def quest_record(fid: int, rec: dict, scripts, ref_ids: dict, speaker: bool = False, start: bool = False,
                 more: tuple = (), attach: tuple = ()) -> bytes:
    """The FO4 QUST of FNV quest `rec`; `scripts` an attach.ObjectScripts, `ref_ids` as for objectives().

    `speaker` adds alias 0, empty, for the actor its conversation scenes play
    on, and LISTENER_ALIAS for the other actor of an NPC one; `start` keeps
    FNV's start game enabled flag; `more` aliases (pack_fnv_quest's) follow;
    `attach` scripts [(script, object props, value props)] join its own.
    """
    counts = scripts.builder.counts
    stages = [(int(rec[f'Stage[{i}].Index']), stage_flags(rec, i, counts)) for i in _numbered(rec, 'Stage')]
    fragments_script = f'{prefix(QUEST)}{rec["EditorID"]}'
    fragments = []
    if scripts.dir and (scripts.dir / f'{fragments_script}.psc').exists():
        fragments = first_items(stage_fragments((scripts.dir / f'{fragments_script}.psc').read_text(encoding='utf-8')))
        scripts.used.append(fragments_script)
    quest_script = scripts.name(int(rec['SCRI'], 16)) if 'SCRI' in rec else None
    attached = ([(quest_script, scripts.properties(quest_script), {})] if quest_script else []) + list(attach)
    scripts.used += [quest_script] if quest_script else []
    props = scripts.properties(fragments_script) if fragments else {}
    vmad = quest_fragments(fragments_script if fragments else '', fragments, props, scripts=attached)
    goals, aliases = objectives(rec, ref_ids, int(speaker), lambda at: _target_conditions(rec, at, scripts.builder))
    for target in missing_targets(rec, ref_ids):
        scripts.builder.readiness.add(TARGET_NOT_BUILT, rec['FormID'], target)
    aliases = [(SPEAKER_ALIAS, 'Speaker', None)] * speaker + aliases + [(LISTENER_ALIAS, 'Listener', None)] * speaker
    aliases += list(more)
    flags = int(rec.get('DATA.Flags', 0))
    return R.pack_fnv_quest(fid, f'FNV_{rec["EditorID"]}', rec.get('FULL', ''), int(rec.get('DATA.Priority', 0)),
                            vmad, stages, goals, aliases, start and flags & START_GAME, bool(flags & R.REPEATED_STAGES))
