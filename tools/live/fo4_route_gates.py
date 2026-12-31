"""What a layer 2 route's lines and script branches test beyond the objectives and variables a site sets.

A gate is one lone test as plan data: a quest's stage (`stage`, `done`), an item the player carries (`item`), a
skill (`skill`; a speech challenge counts as Speech 1000), a quest variable at least at a number (`variable`; a body
count lists the actors to kill, `kill`) and, in a range, at most at one (`most`), a variable of a placed reference's
script (`reference`), the cell the player is in (`cell`), a crippled limb (`limb`), the quest a line belongs to, when it
does not start by itself or was stopped (`running`). quest_plan stores them on each setter (Gates.of). set_up() is the
case steps that make them hold; kept() is the stages of the route's own quest that may be set when it runs, which tells
the sweep when a stage excludes an earlier one and needs the start save again.

See: docs/fork/fo4_test_layers_plan.md#stage-setup
"""
import math
import re
import struct
from pathlib import Path

from fo4_import.helpers_plugin import fallout4_actor_values
from fo4_import.spike.conditions import ENGINE_FORMS, av_names
from script_convert.constants import papyrus_script_name
from tools.dialog.ctda_dump import xedit_table
from tools.live.fo4_setter_needs import CTDA_OPS, GAMES, OPS, TEST, branch, numbers_set, split_top, unwrap
from tools.validate.fo4_quest_readiness import RECORD_PREFIX
from tools.validate.preflight.quest_source import CARRIED, PLAYER, coded_lines, condition_groups

#: CTDA type flags: run on the target (old form), the comparison value is a global; run-on values: target, reference.
ON_TARGET, USE_GLOBAL, RUN_TARGET, RUN_REFERENCE = 0x02, 0x04, 1, 2
#: Where SPECIAL and the skills sit in FO3's and FNV's actor value lists: the values a test may raise.
SPECIAL, SKILLS = slice(5, 12), slice(32, 46)
#: Where the limbs' conditions sit there; a sound limb's condition.
LIMBS, SOUND = range(25, 31), 100
#: The gates of which one of an OR's is enough to set.
ANY_OF = ('item', 'limb')
#: What a challenge or a test against a global (FO3's tagged lines) is given: a skill's most, SPECIAL's.
MOST_SKILL, MOST_SPECIAL = 100, 10
#: The Speech that wins every challenge, the highest threshold the roll writes (speech_chance_falloutnv).
WINNING_SPEECH = 1000
#: A record's FormID and EditorID in an export file.
NAMED = re.compile(rb'^FormID=([0-9A-Fa-f]{8})\r?$(?:(?!---RECORD_END).)*?^EditorID=(\w+)', re.M | re.S)
#: An export header's masters, in load order.
MASTERS = re.compile(r'^Master\[\d+\]=(.+?)\s*$', re.M)
#: The converted scripts' name prefix, by source game.
PREFIXES = {'fo3': 'FALLOUT3_', 'fnv': 'FALLOUTNV_'}
#: The console's name of a quest variable's mirror global.
MIRROR = 'TES4QVar_%s_%s'
#: The step setting a variable of a placed reference's script: the reference, the script, the variable, the value.
SET_REFERENCE = 'run cgf "TES4Polyfill.SetScriptVariable" %s "%s" "%s" %.1f'
#: A body count's line, `set Q.v to (Q.v + 1)`: (quest, variable).
COUNTED_UP = re.compile(r'^set\s+(\w+)\.(\w+)\s+to\s+\(?\s*\1\.\2\s*\+\s*1\s*\)?$', re.I)
#: Seconds at a speaker or target before acting: one whose cell just loaded, or who greets the player, drops the E.
ARRIVE_SECONDS = 5


# ---------------------------------------------------------------------------
#  Reading
# ---------------------------------------------------------------------------

def least(op: str, value: float) -> int:
    """The least count above 0 meeting `op value`; 0 when 0 meets it."""
    tries = () if OPS[op](0, value) else (1, int(value), int(value) + 1)
    return next((n for n in tries if n > 0 and OPS[op](n, value)), 0)


def skill(name: str) -> str:
    """The console's name of source actor value `name`; '' for none."""
    edid, plugin, _ = fallout4_actor_values().get(name.lower(), ('', '', 0))
    return edid if plugin in ('', 'Fallout4.esm') else 'TES4' + edid


class Gates:
    """One source game, read for the gates of its setters."""

    def __init__(self, source, texts: dict, export_dir, routes=None):
        """`source` is quest_source.SourceGame, `texts` {script lower: text} of export folder `export_dir`, `routes`
        its fo4_quest_routes.Routes (None: no body counts)."""
        self.source, self.texts = source, texts
        self.counts = self.body_counts(routes) if routes else {}
        header = Path(export_dir) / '_HEADER.txt'
        self.masters = MASTERS.findall(header.read_text('utf-8', 'replace')) if header.is_file() else []
        plugins = [name.split('.')[0].lower() for name in (Path(export_dir).name, *self.masters)]
        game = next((GAMES[name] for name in plugins if name in GAMES), 'fnv')
        self.funcs, self.values, self.prefix = xedit_table(game), av_names(game), PREFIXES[game]
        self.own = max((fid >> 24 for fid in source.quest_fids), default=0)
        self.ref_scripts = {ref: script for script, bases in (routes.bases if routes else {}).items()
                            for base in bases for ref in source.placed.get(base, ()) if ref >> 24 == self.own}
        self.items = {edid.decode().lower(): int(fid, 16) for sig in CARRIED
                      for path in [Path(export_dir) / (sig + '.txt')] if path.is_file()
                      for fid, edid in NAMED.findall(path.read_bytes())}
        self.carried = {fid for fid in self.items.values() if fid >> 24 == self.own}
        self.cells = {edid.lower(): edid for edid in source.space_ids.values()}

    def body_counts(self, routes) -> dict:
        """{(quest lower, variable lower): [hex]}: the placed persistent carriers, on at the start, of the object
        scripts whose OnDeath raises that quest variable by 1 when the player kills one (a body count).
        See: docs/fork/fo4_test_layers_plan.md#body-counts
        """
        found = {}
        for script, text in self.texts.items():
            if script in self.source.quest_script_of:
                continue
            for code, _line, block in coded_lines(text):
                up = COUNTED_UP.match(code.strip())
                route = routes.script(script, block) if up else {}
                if route.get('step') == 'kill':
                    kept = found.setdefault((up.group(1).lower(), up.group(2).lower()), [])
                    kept += [ref for ref in route['refs'] if ref not in kept and self.killable(int(ref, 16))]
        return {key: refs for key, refs in found.items() if refs}

    def killable(self, ref: int) -> bool:
        """Whether placed `ref` is persistent and on at the start."""
        return self.source.places.get(ref, ())[4:] == (True,) and not self.source.switch(ref)

    def variable(self, quest: str, name: str, least_value: int) -> dict:
        """A variable gate; a body count's lists its carriers (`kill`)."""
        kill = self.counts.get((quest.lower(), name.lower()), [])
        return {'test': 'variable', 'quest': quest, 'name': name, 'least': least_value} | ({'kill': kill} if kill else {})

    def of(self, site, path: list) -> list:
        """The gates of setter `site`, each once: of the lines `path` (hex) says on the way, or of the branch its
        script line sits in."""
        if site.kind == 'info':
            said = self.source.infos.get(int(site.owner, 16))
            found = [gate for fid in path for gate in self.line(self.source.infos[int(fid, 16)])]
            found = self.started(said.quest, site.quest) + found + self.resulted(said.result, site.raw) if said else found
        else:
            text = self.texts.get(site.owner.lower(), '') if site.kind == 'script' else ''
            found = [self.scripted(part) for cond in branch(text, site.raw) for part in split_top(unwrap(cond), '&&')]
        return [gate for i, gate in enumerate(found) if gate and gate not in found[:i]]

    def started(self, fid: int, own: str) -> list:
        """The gate that a line's quest `fid` runs: none when it is `own`, or starts by itself and no stage stops it.
        See: docs/fork/fo4_test_layers_plan.md#line-quest
        """
        quest = self.source.quest_fids.get(fid, '')
        stopped = quest.lower() in {name for name, _stage in self.source.stops}
        by_itself = not quest or quest == own or quest.lower() in self.source.start_enabled and not stopped
        return [] if by_itself else [{'test': 'running', 'quest': quest}]

    def line(self, info) -> list:
        """The gates of one line: its speech challenge, its conditions no OR joins (a `most` only beside the variable's
        own least: a range), and the first of an OR of items or of limbs, any of which will do.
        See: docs/fork/fo4_test_layers_plan.md#any-of
        """
        groups = [[self.tested(cond, raw + bytes(28)) for cond, raw in group] for group in condition_groups(info)]
        found = [group[0] for group in groups if len(group) == 1 or all(g.get('test') in ANY_OF for g in group)]
        ranged = {(gate['quest'], gate['name']) for gate in found if gate.get('test') == 'variable'}
        found = [gate for gate in found if gate.get('test') != 'most' or (gate['quest'], gate['name']) in ranged]
        return [{'test': 'skill', 'name': skill('Speech'), 'least': WINNING_SPEECH}] * bool(info.challenge) + found

    def resulted(self, text: str, raw: str) -> list:
        """The variable gates of the `if`s around line `raw` of a line's result `text`, without those on a variable
        the result sets itself (Marguerite's fruit wants the yeast and batteries handed in too)."""
        own, found = {}, []
        numbers_set(text, '', own)
        for part in (p for cond in branch(text, raw) for p in split_top(unwrap(cond), '&&')):
            test = TEST.match(unwrap(part))
            owner, name, words, op, number = test.groups() if test and '||' not in part else ('', '', '', '', '')
            quest = self.source.quests.get((owner or '').lower(), '')
            wanted = least(op or '!=', float(number or 0)) if quest and not words.strip() else 0
            if wanted and (quest.lower(), name.lower()) not in own:
                found.append(self.variable(quest, name, wanted))
        return found

    def tested(self, cond: tuple, raw: bytes) -> dict:
        """The gate CTDA `cond` (decoded; `raw` its bytes) makes, {} for none this models."""
        name, op, value = self.funcs.name(cond[2]).lower(), CTDA_OPS[min(cond[0] >> 5, 5)], cond[1]
        second, run_on, ref = struct.unpack_from('<III', raw, 16)
        player = cond[0] & ON_TARGET or run_on == RUN_TARGET or run_on == RUN_REFERENCE and ref in PLAYER
        if name == 'getactorvalue' and player and cond[3] in LIMBS:
            crippled = OPS[op](0, value) and not OPS[op](SOUND, value)
            return {'test': 'limb', 'name': skill(self.values[cond[3]].replace(' ', ''))} if crippled else {}
        if name == 'getactorvalue' and player and cond[3] < len(self.values):
            most = MOST_SPECIAL if cond[3] < SPECIAL.stop else MOST_SKILL
            return self.skilled(self.values[cond[3]].replace(' ', ''), op, most if cond[0] & USE_GLOBAL else value)
        if cond[0] & USE_GLOBAL:
            return {}
        if name == 'getitemcount' and player:
            return self.item(cond[3], op, value)
        if name == 'getscriptvariable':
            return self.reference(cond[3], second, least(op, value))
        quest = self.source.quest_fids.get(cond[3], '')
        variable = self.source.variables.get((quest.lower(), second), '') if name == 'getquestvariable' else ''
        if variable and op in ('<=', '<'):
            most = math.floor(value) if op == '<=' else math.ceil(value) - 1
            return {'test': 'most', 'quest': quest, 'name': variable, 'most': most}
        if variable and op in ('>=', '>') and least(op, value):
            return self.variable(quest, variable, least(op, value))
        return self.staged(name, quest, second, op, value)

    def reference(self, ref: int, index: int, wanted: int) -> dict:
        """The gate that variable `index` of placed `ref`'s script is `wanted`; {} when 0 will do, or for none here.
        See: docs/fork/fo4_test_layers_plan.md#reference-variables
        """
        script, names = self.source.script_vars.get(self.ref_scripts.get(ref), ('', {}))
        if not wanted or index not in names:
            return {}
        return {'test': 'reference', 'ref': '%08X' % ref, 'script': papyrus_script_name(script, self.prefix),
                'name': names[index], 'least': wanted}

    def scripted(self, part: str) -> dict:
        """The gate one script test (`getStage CG04 >= 200`, `Player.GetInCell X`) makes, {} for none this models."""
        test = TEST.match(unwrap(part))
        if not test or len(split_top(unwrap(part), '||')) > 1:
            return {}
        owner, name, arguments, op, number = test.groups()
        name, words, op, value = name.lower(), re.findall(r'\w+', arguments), op or '!=', float(number or 0)
        if not words:
            return {}
        if (owner or '').lower() == 'player':
            if name == 'getincell' and least(op, value) and words[0].lower() in self.cells:
                return {'test': 'cell', 'cell': self.cells[words[0].lower()]}
            if name == 'getitemcount':
                return self.item(self.items.get(words[0].lower(), 0), op, value)
            return self.skilled(words[0], op, value) if name in ('getav', 'getactorvalue') else {}
        stage = int(words[1]) if len(words) > 1 and words[1].isdigit() else 0
        return self.staged(name, self.source.quests.get(words[0].lower(), ''), stage, op, value)

    def staged(self, name: str, quest: str, stage: int, op: str, value: float) -> dict:
        """The gate of a GetStage or GetStageDone of `quest`; `set` is the stage that makes it hold (0: none)."""
        if not quest or name not in ('getstage', 'getstagedone'):
            return {}
        if name == 'getstagedone':
            return {'test': 'done', 'quest': quest, 'stage': stage, 'set': stage if least(op, value) == 1 else 0}
        meets = (s for s in sorted(self.source.stages.get(quest.lower(), ())) if s and OPS[op](s, value))
        return {'test': 'stage', 'quest': quest, 'op': op, 'value': value,
                'set': next(meets, 0) if least(op, value) else 0}

    def item(self, fid: int, op: str, value: float) -> dict:
        """The gate of a count of item `fid`: one this export makes, or a master's (`plugin` names it)."""
        master = self.masters[fid >> 24] if fid >> 24 < len(self.masters) else ''
        count = least(op, value) if fid and (master or fid in self.carried) else 0
        plugin = {'plugin': master} if master else {}
        return {'test': 'item', 'base': '%08X' % fid, 'least': count} | plugin if count else {}

    def skilled(self, name: str, op: str, value: float) -> dict:
        """The gate of a test of the player's SPECIAL or skill `name`."""
        raised = {v.replace(' ', '').lower() for v in self.values[SPECIAL] + self.values[SKILLS]}
        most = least(op, value) if name.lower() in raised and skill(name) else 0
        return {'test': 'skill', 'name': skill(name), 'least': most} if most else {}


# ---------------------------------------------------------------------------
#  Writing
# ---------------------------------------------------------------------------

def set_variable(quest: str, name: str, value) -> list:
    """Console lines setting a quest variable: its script's property, then its global.
    See: docs/fork/fo4_test_layers_plan.md#quest-variable-fallback
    """
    return ['setpqv %s%s %s %s' % (RECORD_PREFIX, quest, name, value), 'set %s to %s' % (MIRROR % (quest, name), value)]


def source_ref(game: str, fid: str) -> str:
    """Source record `fid` (hex) of plugin `game` as a story case names it."""
    return '{%s:%s}' % (game, fid)


def kill_steps(game: str, refs: list) -> list:
    """Steps killing placed `refs` (hex) in turn, the player beside each; a ghost, which `kill` leaves alone, no more one.
    See: docs/fork/fo4_test_layers_plan.md#kill-near
    """
    return [step for target in (source_ref(game, fid) for fid in refs)
            for step in ('run player.moveto %s' % target, 'settle %d' % ARRIVE_SECONDS,
                         'run %s.setghost 0' % target, 'run %s.kill' % target)]


def raising(game: str, gate: dict) -> tuple:
    """(the condition that `gate` holds, the steps making it) for a stage, running, item, variable or most gate: a body count's
    kills first, each skipped once its target is dead, then the console's set.
    See: docs/fork/fo4_test_layers_plan.md#body-counts
    """
    quest = RECORD_PREFIX + gate.get('quest', '')
    if gate['test'] == 'item':
        own = int(gate['base'], 16) >= ENGINE_FORMS
        ref = source_ref(gate.get('plugin', game), gate['base']) if own else gate['base']
        return 'player.GetItemCount %s >= %d' % (ref, gate['least']), ['run player.additem %s %d' % (ref, gate['least'])]
    if gate['test'] == 'variable':
        kills = ['unless %s.GetDead == 1 | check %s' % (source_ref(game, fid), step)
                 for fid in gate.get('kill', ()) for step in kill_steps(game, [fid])]
        return ('GetGlobalValue %s >= %d' % (MIRROR % (gate['quest'], gate['name']), gate['least']),
                kills + ['run ' + line for line in set_variable(gate['quest'], gate['name'], gate['least'])])
    if gate['test'] == 'most':
        return ('GetGlobalValue %s <= %d' % (MIRROR % (gate['quest'], gate['name']), gate['most']),
                ['run ' + line for line in set_variable(gate['quest'], gate['name'], gate['most'])])
    if gate['test'] == 'running':
        return 'GetQuestRunning %s == 1' % quest, ['run startquest %s' % quest]
    held = 'GetStage %s >= %d' if gate['test'] == 'stage' else 'GetStageDone %s %d == 1'
    return held % (quest, gate['set']), ['run setstage %s %d' % (quest, gate['set'])]


def set_up(game: str, gates: list, own: str, stage: float, later: frozenset = frozenset()) -> list:
    """The steps making `gates` hold before a route of quest `own` runs for its `stage`: each skipped when it holds,
    one GetStage per quest and one value per reference's variable (the first), an own stage only when earlier than
    `stage`, nothing of the quests `later` (lower; a chain plays them after this one), each skill at its most, each
    `limb` crippled (healed() after)."""
    steps, staged, skills, held_by = {}, set(later), {}, {}
    for gate in (g for g in gates if g['test'] != 'running' or g['quest'].lower() not in later):
        if gate['test'] == 'skill':
            skills[gate['name']] = max(gate['least'], skills.get(gate['name'], 0))
        elif gate['test'] in ('stage', 'done'):
            quest, wanted = gate['quest'].lower(), gate['set']
            if (not wanted or quest in later or quest == own.lower() and wanted >= stage
                    or gate['test'] == 'stage' and quest in staged):
                continue
            staged |= {quest} if gate['test'] == 'stage' else set()
        if gate['test'] == 'limb':
            steps.update(dict.fromkeys(healed([gate]) + ['run player.damageav %s %d' % (gate['name'], SOUND)]))
        elif gate['test'] == 'reference':
            first = held_by.setdefault((gate['ref'], gate['name']), gate)
            steps[SET_REFERENCE % (source_ref(game, first['ref']), first['script'], first['name'], first['least'])] = None
        elif gate['test'] not in ('skill', 'cell'):
            held, lines = raising(game, gate)
            steps.update(dict.fromkeys('unless %s | %s' % (held, line if line.startswith('unless ') else 'check ' + line)
                                       for line in lines))
    return list(steps) + ['run player.setav %s %d' % pair for pair in skills.items()]


def healed(gates: list) -> list:
    """The steps healing the limbs set_up() crippled for `gates`."""
    return ['run player.restoreav %s %d' % (gate['name'], SOUND) for gate in gates if gate['test'] == 'limb']


def allowed(gate: dict, done: set) -> bool:
    """Whether own-quest `gate` holds with stages `done` set, or would with a later one."""
    if gate['test'] == 'done':
        return bool(gate['set']) or gate['stage'] not in done
    now = max(done, default=0)
    return OPS[gate['op']](now, gate['value']) or now < gate['set']


def kept(gates: list, own: str, done: set) -> set:
    """The most of quest `own`'s stages `done` under which every gate on that quest is allowed(): all of them when
    they are; else without those a gate wants not done, up to the latest that fits; all again when none fit."""
    mine = [g for g in gates if g['test'] in ('stage', 'done') and g['quest'].lower() == own.lower()]
    barred = {g['stage'] for g in mine if g['test'] == 'done' and not allowed(g, done)}
    for last in sorted(done - barred, reverse=True) + [0]:
        some = {stage for stage in done - barred if stage <= last}
        if all(allowed(gate, some) for gate in mine):
            return some
    return done
