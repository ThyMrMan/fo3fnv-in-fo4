"""The idles of FNV's talking machines (creature mode `speaker`) as sequences of their look.

FNV shows a machine's state by its idles: Mr. House's screen is his face,
Yes Man's or "Connection Lost" by the clip playing, his pod sleeps, wakes or
dies. Two things start one: a script or a line naming it, and the engine,
which plays the first idle of the machine's tree whose conditions pass and
picks again once it is over. The look has each clip as a named sequence
(nif.clip_motion). A named idle becomes Plays (plays), which a script or a
line gives TES4Polyfill.MachineIdle; the tree becomes Rest rows (rests), from
which the look's script picks as FNV's engine does. An ability on the
speaker says which rows pass now (written by talking_machines): the engine
tests its effects' conditions every second.

See: docs/fork/fo4_creature_audit.md#talking-machine-idles
"""

import functools
import struct
from pathlib import Path
from typing import NamedTuple

from fo4_import.havok.human_clip import loop_section
from fo4_import.nif.clip_motion import IDLE, LOOP, read_clip, repeating
from fo4_import.pipeline.export_index import export_file, export_records
from fo4_import.spike import conditions as C
from fo4_import.spike.idles import FOREVER, GROUP_BITS, LINE_IDLE_KEYS, counted_loops, loops_of
from fo4_import.spike.replacements import machine_folder
from fo4_import.spike.say_topics import closed, settled_by, with_conditions
from fo4_import.spike.voice import spoken_seconds

#: A machine's resting clip's file, and the one its death plays, in its folder.
IDLE_FILE, DEATH_FILE = 'mtidle.kf', 'death.kf'
#: The suffix of the sequence repeating a clip FNV holds forever by its loop section.
HELD = '_loop'
#: FNV IDLE AnimGroupSection: the Idle group, whose looping clips play until another idle, and an idle out of the tree.
IDLE_GROUP, LOOSE = 0, 0x40
#: FNV's tests of the idle that played last, of the AI procedure (its dialogue one), and of an actor speaking.
LAST_IDLE, PROCEDURE, DIALOGUE, TALKING = 'IsLastIdlePlayed', 'GetCurrentAIProcedure', 4.0, C.FNV.index('IsTalking')


# ---------------------------------------------------------------------------
#  A machine's clips
# ---------------------------------------------------------------------------

class Play(NamedTuple):
    """A sequence of the look, and the seconds it plays before the tree picks again (0: until its pick changes)."""
    clip: str
    seconds: float


def _clip_file(export_dir, rec: dict) -> 'Path | None':
    """The .kf of FNV idle `rec`; None for a group node's or a missing one."""
    model = rec.get('Model.MODL', '').lower().replace('/', '\\')
    path = export_file(export_dir, 'meshes', model) if model.endswith('.kf') else None
    return path if path is not None and path.is_file() else None


def _named(kf: Path) -> str:
    """The sequence name of clip `kf`."""
    return IDLE if kf.name.lower() == IDLE_FILE else kf.stem.lower()


@functools.cache
def _clip(kf: Path):
    """clip_motion.read_clip() of `kf` under its sequence name, read once."""
    return read_clip(_named(kf), kf)


def plays(rec: dict, kf: Path) -> tuple:
    """What FNV idle `rec` plays of its clip `kf`: one Play, or two for a clip FNV holds forever by its loop section
    (the clip up to the section's end, then the section's own sequence)."""
    clip = _clip(kf)
    (start, stop), forever = clip.span, loops_of(rec) == FOREVER
    if forever and clip.cycle != LOOP:
        section, held = loop_section(clip.keys, stop), Play(clip.name + HELD, 0.0)
        return (held,) if section == (start, stop) else (Play(clip.name, section[1] - start), held)
    if clip.cycle == LOOP and (forever or int(rec.get('DATA.AnimGroupSection', 0) or 0) & GROUP_BITS == IDLE_GROUP):
        return (Play(clip.name, 0.0),)
    return (Play(clip.name, (stop - start) * max(1, counted_loops(rec) if clip.cycle == LOOP else 1)),)


def machine_play(export_dir, rec: dict) -> 'Play | None':
    """What FNV idle `rec`, named, plays first on its machine; None for none."""
    kf = _clip_file(export_dir, rec) if machine_folder(rec.get('Model.MODL', '')) else None
    return plays(rec, kf)[0] if kf else None


@functools.cache
def machine_idles(export_dir) -> dict:
    """{FormID: record} of `export_dir`'s talking machine idles."""
    return {int(rec['FormID'], 16): rec for rec in export_records(export_dir, 'IDLE')
            if machine_folder(rec.get('Model.MODL', ''))}


def idle_named(export_dir, edid: str) -> 'Play | None':
    """machine_play() of the idle with EditorID `edid` (any case); None for no machine's."""
    rec = next((r for r in machine_idles(export_dir).values() if r.get('EditorID', '').lower() == edid.lower()), None)
    return machine_play(export_dir, rec) if rec else None


def line_plays(export_dir, rec: dict) -> list:
    """[(seconds into the line, Play)] of the machine idles FNV line `rec`'s speaker plays, each as its response
    begins (the ones before it last as long as their recordings)."""
    out, idles = [], machine_idles(export_dir)
    for i in range(int(rec.get('ResponseCount', 0) or 0)):
        idle = idles.get(int(rec.get(f'Response[{i}].{LINE_IDLE_KEYS[0]}') or '0', 16))
        if play := machine_play(export_dir, idle) if idle else None:
            before = [int(rec.get(f'Response[{j}].ResponseNumber') or j + 1) for j in range(i)]
            out.append((spoken_seconds(export_dir, int(rec['FormID'], 16), before), play))
    return out


def folder_idles(export_dir, folder: str) -> dict:
    """{FormID: record} of the idles of talking machine `folder`."""
    return {fnv: rec for fnv, rec in machine_idles(export_dir).items() if machine_folder(rec['Model.MODL']) == folder}


def machine_clips(export_dir, folder: str) -> list:
    """The clips (clip_motion.Clip) of talking machine `folder`'s look, IDLE first: its idles' and its death; [] with
    no IDLE_FILE."""
    own = [export_file(export_dir, 'meshes', folder, name) for name in (IDLE_FILE, DEATH_FILE)]
    if not own[0].is_file():
        return []
    made = {}
    for rec in folder_idles(export_dir, folder).values():
        kf = _clip_file(export_dir, rec)
        for play in plays(rec, kf) if kf else ():
            made[play.clip] = _clip(kf) if play.clip == _named(kf) else repeating(_clip(kf), play.clip)
    if own[1].is_file():
        made[_named(own[1])] = _clip(own[1])
    made.pop(IDLE, None)
    return [_clip(own[0]), *(made[name] for name in sorted(made))]


# ---------------------------------------------------------------------------
#  Its tree
# ---------------------------------------------------------------------------

class Rest(NamedTuple):
    """A row of a machine's tree, in the engine's order: its Play, the bits of the rows one of which must have played
    last (0: any), its FNV conditions (raw hex), and whether they need its speaker talking."""
    play: Play
    after: int
    tests: list
    talking: bool


def rests(export_dir, folder: str) -> list:
    """The Rest rows of talking machine `folder`'s idle tree. A row after a leaf with no conditions of its own is
    never reached, nor is one that needs an idle outside the tree to have played last."""
    idles, leaves = folder_idles(export_dir, folder), []

    def visit(parent: int, tests: list) -> None:
        """Gather the leaves under `parent`, whose own and parents' conditions are `tests`."""
        for fnv in _siblings(idles, parent):
            own, kf = C.raws(idles[fnv]), _clip_file(export_dir, idles[fnv])
            visit(fnv, tests + closed(own))
            if kf:
                leaves.append((fnv, plays(idles[fnv], kf), *_split_tests(tests + closed(own))))
                if not own:
                    return

    visit(0, [])
    reached = {fnv for fnv, *_ in leaves}
    rows = [(fnv, play, last if play == played[0] else {fnv}, tests) for fnv, played, last, tests in leaves
            if not last or last & reached for play in reversed(played)]
    return [Rest(play, sum(1 << i for i, row in enumerate(rows) if row[0] in last), tests, _while_talking(tests))
            for _, play, last, tests in rows]


def _siblings(idles: dict, parent: int) -> list:
    """The tree idles of `idles` right under `parent`, in the engine's order (each after its ANAM.Previous)."""
    def place(fnv: int) -> int:
        """How many idles come before `fnv`."""
        steps, seen = 0, set()
        while (fnv := int(idles[fnv].get('ANAM.Previous', '0'), 16)) in idles and fnv not in seen:
            seen.add(fnv)
            steps += 1
        return steps
    return sorted((fnv for fnv, rec in idles.items() if int(rec.get('ANAM.Parent', '0'), 16) == parent
                   and not int(rec.get('DATA.AnimGroupSection', 0) or 0) & LOOSE), key=place)


def _split_tests(tests: list) -> tuple:
    """(FNV idles one of which must have played last, the other conditions) of raw conditions `tests`; the dialogue
    procedure is an actor speaking (Fallout 4's speaker keeps its package's own procedure)."""
    last = {cond['p1'] for cond in map(C.parse, tests)
            if cond['func'] == LAST_IDLE and C.compare(cond, 1.0) and not C.compare(cond, 0.0)}
    kept = settled_by(with_conditions({}, tests), lambda cond: True if cond['func'] == LAST_IDLE else None)
    return last, [_as_speaking(raw) for raw in C.raws(kept)]


def _while_talking(tests: list) -> bool:
    """Whether raw conditions `tests` never pass for an actor that is not speaking."""
    return settled_by(with_conditions({}, tests), lambda cond: C.compare(cond, 0.0) if cond['func'] == C.FNV.name(TALKING)
                      else None) is None


def _as_speaking(raw: str) -> str:
    """Raw condition `raw`, a test of the dialogue procedure as one of IsTalking."""
    cond = C.parse(raw)
    if cond['func'] != PROCEDURE or cond['value'] != DIALOGUE:
        return raw
    return raw[:8] + struct.pack('<fI', 1.0, TALKING).hex() + raw[24:]
