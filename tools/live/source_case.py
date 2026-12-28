"""Turn a Fallout 4 story case into the steps the recorder's case driver runs in the original game.

    python -m tools.live.source_case tests/story/fnv_opening --game falloutnv [--set SEX=male] [--out X.srcase]
        [--from CASE] [--to CASE]

Conditions and console lines lose our `FNV_` prefix, with EditorIDs our export knows as `{Plugin.esm:XXXXXX}`;
`hear`/`heard` wait for the INFO's line (the speaker's name is Fallout 4's, so it is dropped); `choose` picks the
topics and INFOs whose text holds its words; `answer` presses the button with that text; a game menu step
(`special`, `tags`...) becomes the game's own clicks (case_menus). Steps only Fallout 4 has become `skip` lines
the timeline notes.

See: docs/fork/fo4_source_recording_plan.md#driving
"""
import argparse
import dataclasses
import re
import sys
from pathlib import Path

from fo4_import.helpers_plugin import EDID_PREFIX
from fo4_import.spike.dialogue import LEAVE
from script_convert.constants import FALLOUT4_FALLOUT_AV_RENAMES
from output_layout import record_dir
from record_convert.base.text_reader import get_str, parse_export_file
from record_convert.record_types.reputation_falloutnv import KARMA_GLOBAL
from tools.live import case_menus
from tools.live import fo4_story_cases as C
from tools.live import fo4_story_talk as T
from tools.live import fo4_sweep_steps as W
from tools.live import source_timeline as S

#: Each original game's own plugin, which a case's bare INFO IDs and `FNV_` names belong to.
PLUGIN = {'falloutnv': 'FalloutNV.esm', 'fallout3': 'Fallout3.esm', 'ttw': 'Fallout3.esm'}
#: Our prefix on a source record's EditorID.
PREFIX = re.compile(r'\bFNV_(\w+)')
#: A source record in a case: `{Fallout3.esm:02EA54}`.
FORM = re.compile(r'\{([^{}:]+):([0-9A-Fa-f]+)\}')
#: Fallout 4's menu names a case waits on, as the original games' menu IDs.
MENUS = {'DialogueMenu': 1009, 'MessageBoxMenu': 1001}
#: Seconds a step waits when the case names none.
TALK_SECONDS, BYE_SECONDS, ANSWER_SECONDS = 60, 30, 30
#: The exports of placed refs, which hold their authored positions.
PLACED = ('REFR', 'ACHR', 'ACRE')
#: Steps that go to a ref and carry its authored position.
TOWARD = ('shoot', 'walk', 'look')
#: Steps passed through with their seconds, and steps that wrap another.
PLAIN, WRAPS = ('wait', 'ready', 'expect', 'save', 'load'), {'check': 'check', 'unmet': 'check'}
#: Console commands that take a cell or worldspace EditorID, never a FormID.
PLACE_COMMANDS = ('coc', 'cow')
#: Our build's mirror global of a source objective (`GetGlobalValue TES4ObjShown_VMQTops_18`).
MIRROR = re.compile(r'\bGetGlobalValue TES4Obj(Shown|Done)_(\w+)_(\d+)\b')
#: Fallout 4's quest property set (`setpqv FNV_DialogueAndale PlayerHasBeenInSmithBasement 1`), the source's `set Q.v`.
SETPQV = re.compile(r'^setpqv FNV_(\w+) (\w+) (\S+)$', re.IGNORECASE)
#: A set of our quest-variable mirror global, which the source has no counterpart for: skipped.
SET_QVAR = re.compile(r'^set TES4QVar_\w+ to ', re.IGNORECASE)
#: The source's own condition each mirror kind stands for.
OBJECTIVE = {'Shown': 'Displayed', 'Done': 'Completed'}
#: FO3/FNV actor values in index order (fnv_decomp ActorValue::Index); FO3 names 41 SmallGuns and 44 Throwing.
SOURCE_AVS = ('Aggression Confidence Energy Responsibility Mood Strength Perception Endurance Charisma Intelligence '
              'Agility Luck ActionPoints CarryWeight CritChance HealRate Health MeleeDamage DamageResist PoisonResist '
              'RadResist SpeedMult Fatigue Karma XP PerceptionCondition EnduranceCondition LeftAttackCondition '
              'RightAttackCondition LeftMobilityCondition RightMobilityCondition BrainCondition Barter BigGuns '
              'EnergyWeapons Explosives Lockpick Medicine MeleeWeapons Repair Science Guns Sneak Speech Survival Unarmed '
              'InventoryWeight Paralysis Invisibility Chameleon NightEye Turbo FireResist WaterBreathing RadiationRads '
              'BloodyMess UnarmedDamage Assistance ElectricResist FrostResist EnergyResist EmpResist Variable01 '
              'Variable02 Variable03 Variable04 Variable05 Variable06 Variable07 Variable08 Variable09 Variable10 '
              'IgnoreCrippledLimbs Dehydration Hunger SleepDeprivation DamageThreshold').split()
#: A case's actor value name (ours, as FO4's console reads it) -> the source index the driver's conditions take.
AV_CODES = {name.lower(): code for name, code in [*((n, i) for i, n in enumerate(SOURCE_AVS)), ('SmallGuns', 41),
            ('Throwing', 44), *((fo4, SOURCE_AVS.index(av)) for av, fo4 in FALLOUT4_FALLOUT_AV_RENAMES.items())]}
#: A condition's actor value read.
GET_AV = re.compile(r'\bGetAV (\w+)\b', re.IGNORECASE)
#: An actor value our helper plugin adds (TES4Science), read or set: the source's own name follows the prefix.
HELPER_AV = re.compile(r'\b((?:Get|Set|Force|Mod)AV) %s(\w+)' % EDID_PREFIX, re.IGNORECASE)
#: A condition's global read by bare EditorID (`GetGlobalValue TimeScale`, an engine global both games share).
GET_GLOBAL = re.compile(r'\bGetGlobalValue (\w+)\b', re.IGNORECASE)
#: Our build's karma global (reputation_falloutnv.KARMA_GLOBAL) read and set, as the source's Karma actor value.
KARMA = ((re.compile(r'\bGetGlobalValue %s\b' % KARMA_GLOBAL), 'player.GetAV Karma'),
         (re.compile(r'\bset %s to (\S+)' % KARMA_GLOBAL), r'player.SetAV Karma \1'))


@dataclasses.dataclass
class Source:
    """What the converter reads from the original plugin's export: EditorIDs, prompts and message buttons."""

    plugin: str
    ids: dict
    prompts: list
    buttons: dict
    #: Authored positions (x, y, z) of the refs `shoot` and `walk` go to, by object ID (`places`).
    places: dict = dataclasses.field(default_factory=dict)
    #: Whether `answer` clicks the button by its text (New Vegas's engine), not by Down presses.
    clicks: bool = False


def load(plugin: str, export: Path = S.EXPORT) -> Source:
    """The plugin's EditorIDs (lowercase, to object ID), DIAL and INFO texts, and message button texts."""
    folder = record_dir(export, plugin)
    ids = {edid.lower(): oid for oid, edid in S.export_names(plugin, export).items()}
    prompts, buttons = [], {}
    for sig, field in (('DIAL', 'FULL'), ('INFO', 'Prompt')):
        prompts += [(get_str(r, field).lower(), int(get_str(r, 'FormID'), 16) & 0xFFFFFF)
                    for r in parse_export_file(str(folder / ('%s.txt' % sig))) if get_str(r, field)]
    for rec in parse_export_file(str(folder / 'MESG.txt')):
        for key, text in rec.items():
            m = re.fullmatch(r'Button\[(\d+)\]\.Text', key)
            if m:
                buttons.setdefault(button_key(text), (int(m[1]), text.strip()))
    return Source(plugin, ids, prompts, buttons)


def button_key(text: str) -> str:
    """A button's text as `answer` finds it: lowercase, unquoted."""
    return text.strip().strip('"').lower()


def form(src: Source, oid: int) -> str:
    """A source record of the plugin as the driver names it."""
    return '{%s:%06X}' % (src.plugin, oid & 0xFFFFFF)


def names(text: str, src: Source) -> str:
    """`text` with `FNV_<EditorID>` as the source record (else the bare EditorID) and forms in one spelling."""
    def edid(m: re.Match) -> str:
        oid = src.ids.get(m[1].lower())
        return m[1] if oid is None else form(src, oid)
    text = FORM.sub(lambda m: '{%s:%06X}' % (m[1], int(m[2], 16) & 0xFFFFFF), text)
    text = MIRROR.sub(lambda m: 'GetObjective%s FNV_%s %s' % (OBJECTIVE[m[1]], m[2], m[3]), text)
    for ours, theirs in KARMA:
        text = ours.sub(theirs, text)
    text = HELPER_AV.sub(r'\1 \2', text)
    text = GET_AV.sub(lambda m: 'GetAV %s' % AV_CODES.get(m[1].lower(), m[1]), text)
    text = GET_GLOBAL.sub(lambda m: 'GetGlobalValue %s' % edid(m), text)
    return PREFIX.sub(edid, text)


def ref_of(text: str, src: Source) -> str:
    """The first source record a step names, or ''."""
    m = FORM.search(names(text, src))
    return m[0] if m else ''


def choices(words: str, src: Source) -> list:
    """The DIAL and INFO records whose text holds `words`, as the driver names them."""
    wanted = words.lower().strip()
    return [form(src, oid) for text, oid in src.prompts if wanted in text]


def hear(rest: str, src: Source, phase: str) -> tuple:
    """`hear [s] <speaker> <INFO>[,...]` as a `line` step on its INFOs."""
    seconds, text = C.timed(rest)
    infos = ','.join(form(src, int(i, 16)) for i in text.rpartition(' ')[2].split(','))
    return 'line', '%g %s %s' % (seconds, infos, phase)


def menu(verb: str, rest: str) -> tuple:
    """`menu`/`closed` on a menu the original game has, else a skip."""
    seconds, name = C.timed(rest)
    return (verb, '%g %d' % (seconds, MENUS[name])) if name in MENUS else ('skip', '%s %s' % (verb, rest))


def answer(rest: str, src: Source) -> tuple:
    """`answer [seconds] <label>` as the button's index in the original game's messages."""
    seconds, text = C.timed(rest)
    seconds = seconds if text != rest else ANSWER_SECONDS
    found = src.buttons.get(button_key(text))
    if not found:
        return 'skip', 'answer %s (no such button)' % rest
    if src.clicks:
        return 'click', '%g %d %s' % (seconds, MENUS['MessageBoxMenu'], found[1])
    return 'answer', '%g %d' % (seconds, found[0])


def choose(rest: str, src: Source) -> tuple:
    """`choose [s] <words> [|| <words>...]` as the records any alternative names; `[Leave]` as `bye`."""
    seconds, words = C.timed(rest)
    if words.strip() == LEAVE:
        return 'bye', '%g' % seconds
    alts = [alt.strip() for alt in words.split(' || ')]
    found = [f for alt in alts if alt != T.NOTHING for f in choices(alt, src)]
    if not found:
        return 'skip', 'choose %s (no such text)' % words
    return 'choose', '%g %s' % (seconds, ','.join(found + [T.NOTHING] * (T.NOTHING in alts)))


def steer(rest: str, src: Source) -> tuple:
    """`steer` as `choose` on its wanted prompts: the driver has no guides to follow."""
    seconds, text = C.timed(rest)
    return choose('%g %s' % (seconds, text.partition(' ')[2].partition(T.GUIDES)[0]), src)


def console(text: str, src: Source) -> str:
    """A `run` line in source names; `coc`/`cow` keep the bare EditorID; see SETPQV."""
    if SETPQV.match(text):
        return SETPQV.sub(r'set \1.\2 to \3', text)
    return PREFIX.sub(r'\1', text) if text.split(' ', 1)[0].lower() in PLACE_COMMANDS else names(text, src)


def shoot(rest: str, src: Source) -> tuple:
    """`shoot [hits] <ref> <weapon>` as the driver's shooting with that weapon, then the ref's authored position when
    known (the driver can't look up an exterior's refs); a skip without a weapon."""
    words = names(rest, src).split()
    forms = [w for w in words if FORM.fullmatch(w)]
    if len(forms) != 2:
        return 'skip', 'shoot %s (no weapon)' % rest
    hits = words[0] if words[0].isdigit() else '1'
    return 'shoot', ' '.join([hits] + forms + placed(forms[0], src))


def toward(verb: str, rest: str, src: Source) -> tuple:
    """`walk`/`look <ref>`: the ref, then its authored position."""
    ref = ref_of(rest, src)
    return verb, ' '.join([ref] + placed(ref, src))


def placed(ref: str, src: Source) -> list:
    """The authored x, y, z of the source record `ref` as words, or [] when unknown."""
    m = FORM.fullmatch(ref)
    return ['%.1f' % v for v in src.places.get(int(m[2], 16), ())] if m else []


def unwrapped(verb: str, rest: str) -> tuple:
    """(verb, rest) of the step inside `check`, `unmet` and `unless` wrappers, however deep."""
    while verb == 'unless' or verb in WRAPS:
        rest = rest.partition(' | ')[2] if verb == 'unless' else rest
        verb, _, rest = rest.partition(' ')
    return verb, rest


def targets(cases: list) -> set:
    """The object IDs `shoot`, `walk` and `look` steps go to, wrapped or not."""
    return {int(m[2], 16) & 0xFFFFFF for case in cases for step in case.steps
            for verb, rest in [unwrapped(*step[1:])] if verb in TOWARD for m in [FORM.search(rest)] if m}


def positions(path: Path, oids: set, found: dict) -> None:
    """Adds each of `oids`'s PosX/PosY/PosZ in the export file at `path` to `found`, read line by line."""
    oid, pos = None, {}
    with open(path, encoding='utf-8', errors='replace') as lines:
        for line in lines:
            key, _, value = line.rstrip('\n').partition('=')
            if key == 'FormID':
                oid, pos = int(value, 16) & 0xFFFFFF, {}
            elif oid in oids and key in ('PosX', 'PosY', 'PosZ'):
                pos[key] = float(value)
                found[oid] = (pos.get('PosX'), pos.get('PosY'), pos.get('PosZ'))


def places(folder: Path, oids: set) -> dict:
    """Each of `oids`'s authored position (x, y, z) from the placed-ref exports in `folder`."""
    found = {}
    for sig in PLACED:
        positions(folder / ('%s.txt' % sig), oids, found)
    return {oid: at for oid, at in found.items() if None not in at}


def wrapped(verb: str, rest: str, src: Source) -> tuple:
    """`unless <condition> | <step>`, `check <step>`: the inner step converted, the whole a skip if it is one."""
    cond, bar, inner = rest.partition(' | ') if verb == 'unless' else ('', '', rest.partition(W.NOTE)[0])
    inner_verb, _, inner_rest = inner.partition(' ')
    sub = step(inner_verb, inner_rest, src)
    if sub[0] == 'skip':
        return 'skip', '%s %s' % (verb, rest)
    text = ' '.join(sub)
    return (verb, '%s | %s' % (names(cond, src), text)) if bar else (WRAPS[verb], text)


def step(verb: str, rest: str, src: Source) -> tuple:
    """One Fallout 4 case step as the driver's (verb, rest)."""
    seconds, text = C.timed(rest)
    simple = {
        'until': lambda: ('until', '%g %s' % (seconds, names(text, src))),
        'alone': lambda: ('until', '%g %s' % (seconds, names(text, src))),
        'hear': lambda: hear(rest, src, 'begin'), 'heard': lambda: hear(rest, src, 'end'),
        'menu': lambda: menu('menu', rest), 'closed': lambda: menu('closed', rest),
        'walk': lambda: toward('walk', rest, src), 'look': lambda: toward('look', rest, src), 'activate': lambda: ('activate', ref_of(rest, src)),
        'talk': lambda: ('talk', '%g %s' % (seconds if text != rest else TALK_SECONDS, ref_of(rest, src))),
        'choose': lambda: choose(rest, src), 'steer': lambda: steer(rest, src),
        'answer': lambda: answer(rest, src), 'shoot': lambda: shoot(rest, src),
        'bye': lambda: ('bye', '%g' % (float(rest) if rest else BYE_SECONDS)), 'settle': lambda: ('wait', rest),
        'gunfire': lambda: ('wait', rest.split()[0]), 'talking': lambda: ('wait', rest.split()[0]),
    }
    if verb == 'run':
        return ('skip', 'run ' + rest) if SET_QVAR.match(rest) else (verb, console(rest, src))
    if verb in PLAIN:
        return verb, names(rest, src)
    if verb in simple:
        return simple[verb]()
    if verb == 'unless' or verb in WRAPS:
        return wrapped(verb, rest, src)
    return 'skip', '%s %s' % (verb, rest)


def steps(verb: str, rest: str, src: Source, game: str) -> list:
    """One case step as the driver's [(verb, rest)]; a game menu step as `game`'s."""
    return case_menus.source(game, verb, rest) if verb in case_menus.VERBS else [step(verb, rest, src)]


def saved(case, values: dict) -> list:
    """A case's last step: its checkpoint's save, reached only when it passes."""
    last = case.steps[-1][0] if case.steps else 0
    return ['%d check save %s' % (last, C.checkpoint(case.name, values))]


def loaded(name: str) -> list:
    """The first case of a run from a checkpoint: load it, then wait for the cell."""
    return ['case load_%s' % name, '0 load %s' % name, '0 wait 5', '0 ready 120', 'end'] if name else []


def toggled(numbered: list) -> list:
    """A case's (line number, verb, rest) steps with each `detection off|on` as the console's toggle, only where it
    changes the state; a case that ends with detection off turns it back on."""
    out, state = [], 'on'
    for number, verb, rest in [*numbered, (numbered[-1][0] if numbered else 0, 'detection', 'on')]:
        if verb != 'detection':
            out.append((number, verb, rest))
        elif rest != state:
            state = rest
            out.append((number, 'run', 'tdetect'))
    return out


def convert(cases: list, src: Source, game: str, values: dict = None, start: str = '') -> str:
    """The driver's step file for the parsed cases; with `values` each case saves its checkpoint; `start` is
    the save loaded first."""
    out = loaded(start)
    for case in cases:
        out.append('case %s' % case.name)
        out += ['%d %s %s' % (number, v, r) for number, verb, rest in toggled(case.steps)
                for v, r in steps(verb, rest, src, game)]
        out += saved(case, values) if values is not None else []
        out.append('end')
    return '\n'.join(out) + '\n'


def write(paths: list, game: str, values: dict, out: Path, export: Path = S.EXPORT,
          first: str = '', last: str = '') -> Path:
    """Converts the case files at `paths` (values filling `${...}`) for `game` into `out`, from case `first`
    (loading the save before it) through `last`; each case saves its checkpoint."""
    every = C.parse(C.case_text(paths), values)
    cases = C.chosen(every, first, last)
    src = load(PLUGIN[game], export)
    src.clicks = game in case_menus.NV_MENUS
    aimed = targets(cases)
    src.places = places(export / src.plugin, aimed) if aimed else {}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(convert(cases, src, game, values, C.start_save(every, first, values)), encoding='utf-8')
    return out


def main(argv=None) -> int:
    """The command line."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('cases', type=Path, nargs='+')
    ap.add_argument('--game', choices=sorted(PLUGIN), required=True)
    ap.add_argument('--set', action='append', default=[], help='NAME=value for ${NAME} in the cases')
    ap.add_argument('--out', type=Path, default=S.REPO / 'temp' / 'source_cases' / 'cases.srcase')
    ap.add_argument('--export', type=Path, default=S.EXPORT)
    ap.add_argument('--from', dest='first', default='', help='start at this case, loading the save before it')
    ap.add_argument('--to', dest='last', default='', help='stop after this case')
    args = ap.parse_args(argv)
    out = write(args.cases, args.game, dict(v.split('=', 1) for v in args.set), args.out, args.export,
                args.first, args.last)
    lines = out.read_text(encoding='utf-8').splitlines()
    print('\n'.join(lines))
    steps = [line.split(' ', 2)[1] for line in lines if line[:1].isdigit()]
    print('%s: %d steps, %d skipped' % (out, len(steps), steps.count('skip')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
