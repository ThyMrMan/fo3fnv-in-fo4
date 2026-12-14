"""What a layer 2 route's lines and script branches test beyond the objectives and variables a site sets.

A gate is one lone test as plan data: a quest's stage (`stage`, `done`), an item the player carries (`item`), a
skill (`skill`; a speech challenge counts as Speech 100), a quest variable at least at a number (`variable`), the
cell the player is in (`cell`). quest_plan stores them on each setter (Gates.of). set_up() is the case steps that
make them hold; kept() is the stages of the route's own quest that may be set when it runs, which tells the sweep
when a stage excludes an earlier one and needs the start save again.

See: docs/fork/fo4_test_layers_plan.md#stage-setup
"""
import re
import struct
from pathlib import Path

from fo4_import.helpers_plugin import fallout4_actor_values
from fo4_import.spike.conditions import ENGINE_FORMS, av_names
from tools.dialog.tes4_ctda_dump import xedit_table
from tools.live.fo4_setter_needs import CTDA_OPS, GAMES, OPS, TEST, branch, numbers_set, split_top, unwrap
from tools.validate.fo4_quest_readiness import RECORD_PREFIX
from tools.validate.preflight.quest_source import CARRIED, PLAYER, lone_conditions

#: CTDA type flags: run on the target (old form), the comparison value is a global; run-on values: target, reference.
ON_TARGET, USE_GLOBAL, RUN_TARGET, RUN_REFERENCE = 0x02, 0x04, 1, 2
#: Where SPECIAL and the skills sit in FO3's and FNV's actor value lists: the values a test may raise.
SPECIAL, SKILLS = slice(5, 12), slice(32, 46)
#: What a challenge or a test against a global (FO3's tagged lines) is given: a skill's most, SPECIAL's.
MOST_SKILL, MOST_SPECIAL = 100, 10
#: A record's FormID and EditorID in an export file.
NAMED = re.compile(rb'^FormID=([0-9A-Fa-f]{8})\r?$(?:(?!---RECORD_END).)*?^EditorID=(\w+)', re.M | re.S)
#: An export header's masters, in load order.
MASTERS = re.compile(r'^Master\[\d+\]=(.+?)\s*$', re.M)
#: The console's name of a quest variable's mirror global.
MIRROR = 'TES4QVar_%s_%s'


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

    def __init__(self, source, texts: dict, export_dir):
        """`source` is quest_source.SourceGame, `texts` {script lower: text} of export folder `export_dir`."""
        self.source, self.texts = source, texts
        game = GAMES.get(Path(export_dir).name.split('.')[0].lower(), 'fnv')
        self.funcs, self.values = xedit_table(game), av_names(game)
        self.own = max((fid >> 24 for fid in source.quest_fids), default=0)
        self.items = {edid.decode().lower(): int(fid, 16) for sig in CARRIED
                      for path in [Path(export_dir) / (sig + '.txt')] if path.is_file()
                      for fid, edid in NAMED.findall(path.read_bytes())}
        self.carried = {fid for fid in self.items.values() if fid >> 24 == self.own}
        header = Path(export_dir) / '_HEADER.txt'
        self.masters = MASTERS.findall(header.read_text('utf-8', 'replace')) if header.is_file() else []
        self.cells = {edid.lower(): edid for edid in source.space_ids.values()}

    def of(self, site, path: list) -> list:
        """The gates of setter `site`, each once: of the lines `path` (hex) says on the way, or of the branch its
        script line sits in."""
        if site.kind == 'info':
            said = self.source.infos.get(int(site.owner, 16))
            found = [gate for fid in path for gate in self.line(self.source.infos[int(fid, 16)])]
            found += self.resulted(said.result, site.raw) if said else []
        else:
            text = self.texts.get(site.owner.lower(), '') if site.kind == 'script' else ''
            found = [self.scripted(part) for cond in branch(text, site.raw) for part in split_top(unwrap(cond), '&&')]
        return [gate for i, gate in enumerate(found) if gate and gate not in found[:i]]

    def line(self, info) -> list:
        """The gates of one line: its speech challenge, its conditions no OR joins."""
        lone = [self.tested(cond, raw + bytes(28)) for cond, raw in lone_conditions(info)]
        return [{'test': 'skill', 'name': skill('Speech'), 'least': MOST_SKILL}] * bool(info.challenge) + lone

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
                found.append({'test': 'variable', 'quest': quest, 'name': name, 'least': wanted})
        return found

    def tested(self, cond: tuple, raw: bytes) -> dict:
        """The gate CTDA `cond` (decoded; `raw` its bytes) makes, {} for none this models."""
        name, op, value = self.funcs.name(cond[2]).lower(), CTDA_OPS[min(cond[0] >> 5, 5)], cond[1]
        second, run_on, ref = struct.unpack_from('<III', raw, 16)
        player = cond[0] & ON_TARGET or run_on == RUN_TARGET or run_on == RUN_REFERENCE and ref in PLAYER
        if name == 'getactorvalue' and player and cond[3] < len(self.values):
            most = MOST_SPECIAL if cond[3] < SPECIAL.stop else MOST_SKILL
            return self.skilled(self.values[cond[3]].replace(' ', ''), op, most if cond[0] & USE_GLOBAL else value)
        if cond[0] & USE_GLOBAL:
            return {}
        if name == 'getitemcount' and player:
            return self.item(cond[3], op, value)
        quest = self.source.quest_fids.get(cond[3], '')
        if name == 'getquestvariable' and op in ('>=', '>') and least(op, value):
            variable = self.source.variables.get((quest.lower(), second), '')
            return {'test': 'variable', 'quest': quest, 'name': variable, 'least': least(op, value)} if variable else {}
        return self.staged(name, quest, second, op, value)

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


def raising(game: str, gate: dict) -> tuple:
    """(the condition that `gate` holds, the console lines making it) for a stage, item or variable gate."""
    quest = RECORD_PREFIX + gate.get('quest', '')
    if gate['test'] == 'item':
        own = int(gate['base'], 16) >= ENGINE_FORMS
        ref = '{%s:%s}' % (gate.get('plugin', game), gate['base']) if own else gate['base']
        return 'player.GetItemCount %s >= %d' % (ref, gate['least']), ['player.additem %s %d' % (ref, gate['least'])]
    if gate['test'] == 'variable':
        return ('GetGlobalValue %s >= %d' % (MIRROR % (gate['quest'], gate['name']), gate['least']),
                set_variable(gate['quest'], gate['name'], gate['least']))
    held = 'GetStage %s >= %d' if gate['test'] == 'stage' else 'GetStageDone %s %d == 1'
    return held % (quest, gate['set']), ['setstage %s %d' % (quest, gate['set'])]


def set_up(game: str, gates: list, own: str, stage: float, later: frozenset = frozenset()) -> list:
    """The steps making `gates` hold before a route of quest `own` runs for its `stage`: each skipped when it holds,
    one GetStage per quest (the first), an own stage only when earlier than `stage`, no stage of the quests `later`
    (lower; a chain plays them after this one), each skill at its most."""
    steps, staged, skills = {}, set(later), {}
    for gate in gates:
        if gate['test'] == 'skill':
            skills[gate['name']] = max(gate['least'], skills.get(gate['name'], 0))
        elif gate['test'] in ('stage', 'done'):
            quest, wanted = gate['quest'].lower(), gate['set']
            if (not wanted or quest in later or quest == own.lower() and wanted >= stage
                    or gate['test'] == 'stage' and quest in staged):
                continue
            staged |= {quest} if gate['test'] == 'stage' else set()
        if gate['test'] not in ('skill', 'cell'):
            held, lines = raising(game, gate)
            steps.update(dict.fromkeys('unless %s | check run %s' % (held, line) for line in lines))
    return list(steps) + ['run player.setav %s %d' % pair for pair in skills.items()]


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
