"""Quest items a save's quests already released, worked out from the source scripts.

`SetQuestObject <item> 0` lets the player drop a quest item. In a game saved
before F3NV.dll had that command its call did nothing, and the script does not
run again. So for each such call this finds what the save still shows once it
has run (Proof): the stage whose result script it is, or a stage, completed
objective or script variable the same script sets with it and no other script
sets without it. A start-game quest of the plugin (F3NV_QuestItemReleases)
holds the items with their proofs and releases them on each load. A call with
no proof leaves its item a quest item.

See: docs/fork/fo4_pipeline.md#quest-item-releases
"""

import functools
import re
from typing import NamedTuple

from fo4_import.base.source import plugin_stem
from fo4_import.base.support_records import pack_script_quest
from fo4_import.base.vmad import quest_fragments
from fo4_import.pipeline.export_index import SCRIPT_FIELDS, export_records, own_records
from fo4_import.spike.say_topics import parsed
from fo4_import.spike.sayers import SCRIPTED_BASES
from script_convert.constants import safe_property_name
from script_convert.source import nodes as N
from script_convert.source.parser import Mode, parse

#: derive_formid site (key: 'quest'), and the script the quest runs.
SITE, SCRIPT = 'FNV quest item releases', 'F3NV_QuestItemReleases'
#: Proof kinds, by F3NV_QuestItemReleases' Kinds number.
STAGE, OBJECTIVE, VARIABLE, COMPLETED, DEAD = range(5)
COMMAND = 'setquestobject'
#: Commands setting a proof: (kind, the argument holding its number or None for every one).
SETTERS = {'setstage': (STAGE, 1), 'setobjectivecompleted': (OBJECTIVE, 1), 'completeallobjectives': (OBJECTIVE, None)}
QUEST_DONE = frozenset({'getqc', 'getquestcompleted'})
#: `player.GetItemCount <item>` tests that hold when the player has it.
HAS_ITEM = frozenset({('>', 0.0), ('>=', 1.0), ('==', 1.0)})
STAGE_FIELD = re.compile(r'^(Stage\[\d+\])\.Log\[0\]\.ResultScript$')
#: A stage log's flags: the quest completed, failed; a condition's OR flag; a placed reference's Persistent flag.
LOG_ENDS, OR, PERSISTENT = 3, 1, 0x400

# ---------------------------------------------------------------------------
# Reading a script
# ---------------------------------------------------------------------------


class Proof(NamedTuple):
    """What a save shows: its kind, the lowercase EditorID of the quest, a variable's reference (its FormID without
    one) or a dead actor, a stage, objective or value (None: any), and a variable's lowercase name."""
    kind: int
    owner: str
    number: 'float | None' = None
    variable: str = ''

    def about(self) -> 'Proof':
        """This proof for any number."""
        return self._replace(number=None)

    def may_be(self, other: 'Proof') -> bool:
        """Whether a script making this true may make `other` true."""
        return self.about() == other.about() and self.number in (None, other.number)


class Text(NamedTuple):
    """One parsed script text: its record, its field, the Proof owners running it (its bare variables are theirs),
    and its statements in order, each (branch path, statement); `tests` {branch: condition or block}."""
    rec: dict
    field: str
    runners: tuple
    lines: list
    tests: dict


class Release(NamedTuple):
    """A SetQuestObject call: its text, place in it, branch path, item EditorID (lowercase)."""
    text: Text
    at: int
    path: tuple
    item: str


def _number(expr) -> 'float | None':
    """A numeric literal's value; None for anything else."""
    try:
        return float(expr.text) if isinstance(expr, N.Literal) and not expr.is_string else None
    except ValueError:
        return None


def _name(expr) -> str:
    """The lowercase EditorID expression `expr` spells ('' for none)."""
    text = expr.text if isinstance(expr, N.Literal) else getattr(expr, 'name', '')
    return text.strip('"').lower()


def _flat(body: list, path: tuple, lines: list, tests: dict) -> None:
    """Append `body`'s statements to `lines` with the branch each is in, and each branch's condition to `tests`."""
    for st in body:
        lines.append((path, st))
        arms = [(getattr(st, 'cond', None), getattr(st, 'body', None))]
        arms += [(cond, arm) for cond, arm, *_ in getattr(st, 'elifs', ())] + [(None, getattr(st, 'orelse', None))]
        for number, (cond, arm) in enumerate(arms):
            if arm:
                branch = (len(tests), number)
                tests[branch] = cond
                _flat(arm, (*path, branch), lines, tests)


def read(rec: dict, field: str, runners: tuple) -> Text:
    """`rec`'s script text `field`, parsed."""
    source = re.sub(r'\\t', ' ', rec[field].replace('\\r', '')).replace('\\n', '\n')
    tree = parse(source, Mode.SCRIPT if field == 'SCTX' else Mode.FRAGMENT, else_takes_condition=False)
    lines, tests = [], {}
    for block in tree.blocks:
        branch = (len(tests), 0)
        tests[branch] = block
        _flat(block.body, (branch,), lines, tests)
    _flat(tree.body, (), lines, tests)
    return Text(rec, field, runners, lines, tests)


def _call(st) -> 'N.Call | None':
    """The command statement `st` runs, or None."""
    return st.expr if isinstance(st, N.ExprStmt) and isinstance(st.expr, N.Call) else None


def _leaves(st) -> bool:
    """Whether statement `st` skips what follows it."""
    return isinstance(st, (N.Return, N.Goto))


def _sets(text: Text, st) -> list:
    """The Proofs statement `st` of `text` may make true (number None: any)."""
    call = _call(st)
    if call and call.called in SETTERS and call.args:
        kind, at = SETTERS[call.called]
        if kind == OBJECTIVE and len(call.args) > 2 and _number(call.args[2]) == 0:
            return []
        return [Proof(kind, _name(call.args[0]), _number(call.args[at]) if at and len(call.args) > at else None)]
    if not isinstance(st, N.Assign):
        return []
    value = None if st.op else _number(st.value)
    if isinstance(st.target, N.Member):
        return [Proof(VARIABLE, _name(st.target.owner), value, st.target.called)]
    return [Proof(VARIABLE, runner, value, _name(st.target)) for runner in text.runners]


def _has_item(cond, item: str) -> bool:
    """Whether `cond` only tests that the player has `item`."""
    count = getattr(cond, 'left', None)
    if not isinstance(count, N.Call) or count.called != 'getitemcount' or (cond.op, _number(cond.right)) not in HAS_ITEM:
        return False
    return _name(count.receiver) == 'player' and [_name(a) for a in count.args] == [item]


def calls(text: Text, held: bool = False) -> list:
    """`text`'s SetQuestObject calls as Releases: those releasing an item, or `held`, those making it a quest item.
    A branch testing only that the player has the item is left off the path's end."""
    out = []
    for at, (path, st) in enumerate(text.lines):
        call = _call(st)
        if not call or call.called != COMMAND or not call.args:
            continue
        item, value = _name(call.args[0]), _number(call.args[1]) if len(call.args) > 1 else 1.0
        while path and path[-1][1] == 0 and _has_item(text.tests[path[-1]], item):
            path = path[:-1]
        if (value != 0) == held:
            out.append(Release(text, at, path, item))
    return out


def _along(release: Release, at: int) -> bool:
    """Whether each pass running statement `at` runs the release too."""
    lines, path = release.text.lines, release.path
    first, last = sorted((at, release.at))
    return lines[at][0][:len(path)] == path and not any(_leaves(st) for _, st in lines[first:last])


def _variables(script: dict) -> dict:
    """{index: lowercase name} of SCPT record `script`'s variables."""
    count = int(script.get('VariableCount', 0) or 0)
    return {int(script[f'Variable[{i}].Index']): script[f'Variable[{i}].Name'].lower() for i in range(count)}


# ---------------------------------------------------------------------------
# Proofs
# ---------------------------------------------------------------------------


class Releases:
    """The plugin's SetQuestObject calls and what each leaves in a save."""

    def __init__(self, export_dir):
        """Read every script of the plugin naming the command, and which quests and references run which."""
        self.export_dir, self.read = export_dir, functools.cache(self._read)
        self.setters, self.holds = functools.cache(self._setters), functools.cache(self._holds)
        self.records = {(sig, r['FormID']): r for sig in SCRIPT_FIELDS for r in export_records(export_dir, sig)}
        self.quests = {r['EditorID'].lower(): r for r in export_records(export_dir, 'QUST') if r.get('EditorID')}
        own = [key for key, low in self.scripts(own_records) if COMMAND in low]
        self.owners, self.runners = dict(self.quests), {}
        for edid, rec in self.quests.items():
            self.runners.setdefault(rec.get('SCRI', '').upper(), []).append(edid)
        for ref, script in self._references({fid for sig, fid, _ in own if sig == 'SCPT'}):
            name = (ref.get('EditorID') or ref['FormID']).lower()
            self.owners[name] = ref
            self.runners.setdefault(script, []).append(name)
        self.found = [release for key in own for release in calls(self.read(*key))]

    def _references(self, scripts: set) -> list:
        """[(placed persistent reference, its script)] of those running one of `scripts`."""
        bases = {r['FormID']: r['SCRI'].upper() for sig in SCRIPTED_BASES for r in export_records(self.export_dir, sig)
                 if r.get('SCRI') in scripts}
        return [(r, bases[r['NAME']]) for sig in ('ACHR', 'ACRE', 'REFR') for r in export_records(self.export_dir, sig)
                if r.get('NAME') in bases and int(r['RecordFlags']) & PERSISTENT] if bases else []

    def _read(self, sig: str, fid: str, field: str) -> Text:
        """read() of the record's field."""
        return read(self.records[sig, fid], field, tuple(self.runners.get(fid.upper(), ())) if sig == 'SCPT' else ())

    def scripts(self, records) -> list:
        """[((type, FormID, field), lowercase text)] of `records`' scripts."""
        return [((sig, r['FormID'], field), value.lower()) for sig, ends in SCRIPT_FIELDS.items()
                for r in records(self.export_dir, sig) for field, value in r.items() if field.endswith(ends)]

    @functools.cached_property
    def sources(self) -> list:
        """scripts() of the plugin and its masters."""
        return self.scripts(export_records)

    def _setters(self, owner: str, word: str) -> list:
        """[(text, place, Proof)] of every statement that may make a proof about `owner` true, in the texts
        holding `word`: a variable's name, or 'stage' or 'objective'."""
        own = {fid for fid, names in self.runners.items() if owner in names and fid}
        texts = [self.read(*key) for key, low in self.sources if word in low and (owner in low or key[1].upper() in own)]
        return [(text, at, proof) for text in texts for at, (_, st) in enumerate(text.lines)
                for proof in _sets(text, st) if proof.owner == owner]

    def _setting(self, proof: Proof) -> list:
        """setters() that may make `proof` true."""
        word = {STAGE: 'stage', OBJECTIVE: 'objective'}.get(proof.kind, proof.variable)
        return [found for found in self.setters(proof.owner, word) if found[2].may_be(proof)]

    def _only_with(self, proof: Proof, item: str) -> bool:
        """Whether each statement that may make `proof` true also releases `item`."""
        return all(any(r.item == item and _along(r, at) for r in calls(text)) for text, at, _ in self._setting(proof))

    def proofs(self, release: Release) -> list:
        """The Proofs that `release` ran; [] when the item may be held again since."""
        if not all(self._before(hold, release) for hold in self.holds(release.item)):
            return []
        beside = (p for p in self._beside(release) if self._only_with(p, release.item))
        return self._place(release) or list(dict.fromkeys(beside))

    def _place(self, release: Release) -> list:
        """Proofs from where the call is: its stage, the quest its branch needs completed, its dead actor."""
        text, path = release.text, release.path
        stage = STAGE_FIELD.match(text.field)
        if any(_leaves(st) for before, st in text.lines[:release.at] if not path or before[:1] == path[:1]):
            return []
        if stage and not path:
            alone = text.rec.get(f'{stage[1]}.LogCount') == '1' and f'{stage[1]}.Log[0].Condition[0].Raw' not in text.rec
            return [Proof(STAGE, text.rec['EditorID'].lower(), float(text.rec[f'{stage[1]}.Index']))] if alone else []
        if text.field != 'SCTX':
            return []
        if len(path) == 2 and path[1][1] == 0 and getattr(text.tests[path[1]], 'called', '') in QUEST_DONE:
            return [Proof(COMPLETED, _name(a)) for a in text.tests[path[1]].args[:1]]
        dies = len(path) == 1 and text.tests[path[0]].btype.lower() == 'ondeath'
        return [Proof(DEAD, r['EditorID'].lower()) for r in export_records(self.export_dir, 'NPC_')
                if dies and r.get('SCRI') == text.rec['FormID'] and r.get('EditorID')]

    def _beside(self, release: Release) -> list:
        """What the release's script sets only when it releases."""
        return [p for at, (_, st) in enumerate(release.text.lines) if _along(release, at)
                for p in _sets(release.text, st) if p.number and p.owner in self.owners]

    def _holds(self, item: str) -> list:
        """Every call, the masters' too, that makes `item` a quest item."""
        return [c for key, low in self.sources if COMMAND in low and item in low
                for c in calls(self.read(*key), held=True) if c.item == item]

    def _before(self, hold: Release, release: Release) -> bool:
        """Whether `hold` can not run after `release`: a line's result script whose quest the release's stage ends,
        or whose conditions need a variable at a value the release moves it from for good."""
        quest = next((e for e, r in self.quests.items() if r['FormID'] == hold.text.rec.get('QSTI.Quest')), None)
        stage = STAGE_FIELD.match(release.text.field)
        if quest is None or stage is None or release.path:
            return False
        flags = int(release.text.rec.get(f'{stage[1]}.Log[0].Flags', 0))
        if flags & LOG_ENDS and release.text.rec['EditorID'].lower() == quest:
            return True
        needed = [self._needed(cond) for cond in parsed(hold.text.rec) if cond['func'] == 'GetQuestVariable']
        moved = [p for path, st in release.text.lines if not path for p in _sets(release.text, st) if p.number is not None]
        return any(n and any(m.about() == n.about() and m != n for m in moved) and not self._setting(n) for n in needed)

    def _needed(self, cond: dict) -> 'Proof | None':
        """The variable and value GetQuestVariable condition `cond` needs; None for another comparison."""
        quest = next((e for e, r in self.quests.items() if int(r['FormID'], 16) == cond['p1']), None)
        script = self.records.get(('SCPT', self.quests[quest].get('SCRI'))) if quest else None
        if script is None or cond['op_flags'] >> 5 or cond['op_flags'] & OR:
            return None
        return Proof(VARIABLE, quest, cond['value'], _variables(script).get(cond['p2'], ''))


# ---------------------------------------------------------------------------
# The quest
# ---------------------------------------------------------------------------


def _row(builder, releases: Releases, item: int, proof: Proof) -> 'tuple | None':
    """(item, kind, owner, number, script, property) in FO4 for FNV `item`; None when the build lacks one."""
    owner = releases.owners.get(proof.owner) if proof.kind != DEAD else next(
        r for r in export_records(builder.export_dir, 'NPC_') if r.get('EditorID', '').lower() == proof.owner)
    fid = int(owner['FormID'], 16) if owner else None
    form = builder.forms.get(fid)
    held = builder.items.item(item) if form else None
    script, names = builder.script_vars.get(fid, ('', {})) if proof.variable else ('', {})
    wanted = safe_property_name(proof.variable, fallout4=True).lower() if proof.variable else ''
    name = next((n for n in names.values() if n.lower() == wanted), '')
    if held is None or name.lower() != wanted:
        return None
    return held, proof.kind, form, proof.number or 0.0, script, name


def write(builder) -> None:
    """Write the plugin's start-game quest releasing items whose release a save shows ran; none without one.
    See: docs/fork/fo4_pipeline.md#quest-item-releases
    """
    releases = Releases(builder.export_dir)
    items = {rec['EditorID'].lower(): fid for fid, (_, rec) in builder.items.records.items() if rec.get('EditorID')}
    rows = {}
    for release in (r for r in releases.found if r.item in items):
        made = [_row(builder, releases, items[release.item], proof) for proof in releases.proofs(release)]
        rows.update(dict.fromkeys(row for row in made if row))
        builder.counts[f'quest item releases an older save {"shows" if any(made) else "does not show"}'] += 1
    if not rows:
        return
    kinds = (('Items', 'objects'), ('Kinds', 'ints'), ('Owners', 'objects'), ('Numbers', 'floats'),
             ('Scripts', 'strings'), ('Variables', 'strings'))
    values = {name: (kind, list(column)) for (name, kind), column in zip(kinds, zip(*rows))}
    vmad = quest_fragments('', [], scripts=[(SCRIPT, {}, values)])
    edid = f'FNV_QuestItemReleases_{plugin_stem(builder.export_dir)}'
    builder.writer.add_record('QUST', pack_script_quest(builder.writer.own_formid(SITE, 'quest'), edid, vmad))
    builder.scripts.used += [SCRIPT]
