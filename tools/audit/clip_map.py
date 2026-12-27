"""Which FO4 clips a converted actor plays from FNV, and which still play vanilla's motion: the clip map and its gaps.

    py -3.14 -m tools.audit.clip_map guns WeapNV9mmPistol WeapFlamer --export export/FalloutNV.esm
    py -3.14 -m tools.audit.clip_map guns --all --brief
    py -3.14 -m tools.audit.clip_map entries --race SuperMutantRace
    py -3.14 -m tools.audit.clip_map entries --keyword Anims2hmWeapon --fnv 2hm
    py -3.14 -m tools.audit.clip_map rigs [creatures/nvgecko ...]

A row of the map is an FO4 clip name, the FNV clip filling it, its piece rule and the converter writing it. The rows
are the converters' own: gun_clips.PLAN per view and class (guns), the rig table's `clips` and FNV's hit clips (rigs). An
entry's clips are its AnimTextData file data's, each at the path its folder list resolves it to. `guns` takes the FO4
gun the build picks; a clip no row fills is printed under its kind: whole pose, additive layer, paired, or unread
(not spline-compressed). `entries` lists a vanilla race's keyword-only weapon entries, no row filling them, with the FNV
clips of class prefix `--fnv` waiting for one.
See: docs/fork/fo4_plan_animation.md#clip-map
"""

import argparse
import collections
import struct
from pathlib import Path

from fo4_import.app.hold.trial import builder, gun_records, played
from fo4_import.base.install import FALLOUT4_DIR
from fo4_import.havok.gun_anim_text import Vanilla, load_vanilla
from fo4_import.havok.gun_clips import (ADDITIVE, NORMAL, PAIRED, PLAN, ROLE_WEAPON, VIEWS, GunClips, clip_names, kf_file,
                                        perspective, planned, subgraph_entries)
from fo4_import.havok.melee_clips import SPECS as MELEE_SPECS, planned_names as melee_planned
from fo4_import.pipeline.export_index import asset_root, export_records
from fo4_import.rig.reactions import location_clips
from fo4_import.rig.table import rigs
from fo4_import.spike import replacements
from fo4_import.spike.guns import Guns
from record_convert.base.plugin_reader import first_sub, subrecords, walk
from tools.nif.gun_quick_convert import EXPORT

#: A view's name by its SRAF perspective.
VIEW_NAMES = {0: 'third person', 1: 'first person'}
#: The kinds a clip no row fills is listed under.
POSE, LAYER, PAIR, UNREAD = 'whole pose', 'additive layer', 'paired', 'unread'
SEP = '\\'


# ---------------------------------------------------------------------------
# The FO4 side
# ---------------------------------------------------------------------------

class Census:
    """Fallout4.esm's subgraph entries and the clips each plays."""

    def __init__(self, export: Path):
        """Read Fallout4.esm, its archives and their AnimTextData; FNV clips come from `export`."""
        self.export, self.base = export, builder(export)
        self.base.data_dir, self.base.counts = export, collections.Counter()
        self.clips = GunClips(self.base.fo4, asset_root(export, 'meshes'), export)
        self.names = {fid: name for name, fid in self.base.keywords.items()}

    def race_entries(self, edid: str) -> list:
        """The subgraph entries of Fallout4.esm race `edid`."""
        return next(subgraph_entries(list(subrecords(r.body))) for r, _ in walk(self.base.fo4, b'RACE')
                    if first_sub(r.body, b'EDID').rstrip(b'\0').decode('cp1252') == edid)

    def played(self, entry: dict) -> dict:
        """trial.played of vanilla entry `entry`."""
        return played(self.clips, entry)

    def kind(self, path: str) -> str:
        """What a vanilla clip is: paired, an additive layer, a whole pose, or unread."""
        if path.lower().rsplit(SEP, 2)[-2] == PAIRED:
            return PAIR
        header = self.clips.header(path)
        return {NORMAL: POSE, ADDITIVE: LAYER}.get(header.blend_hint, LAYER) if header else UNREAD

    def label(self, entry: dict) -> str:
        """An entry's target keywords and graph file."""
        targets = ' + '.join(self.names.get(k, f'{k:08X}') for k in entry['target'])
        return f'{targets} on {entry["graph"].rsplit(SEP, 1)[-1]}'


def weapon_only(entries: list) -> list:
    """The weapon entries keyed on targets alone (no actor keyword)."""
    return [e for e in entries if not e['actor'] and e['target']
            and struct.unpack_from('<H', e['flags'])[0] == ROLE_WEAPON]


# ---------------------------------------------------------------------------
# The map and the FNV side
# ---------------------------------------------------------------------------

def gun_rows(kf_dir: Path, cls: str, names: dict, view: int, resolved: dict) -> dict:
    """{FO4 clip, lower case: (FNV stem, piece)} filling `resolved`'s clips."""
    return {clip.lower(): (stem, piece) for clip, stem, piece in planned(kf_dir, cls, names, view)
            if clip.lower() in resolved and kf_file(kf_dir, stem).is_file() and (piece != 'loop' or names['auto'])}


def fnv_stems(kf_dir: Path, cls: str) -> set:
    """The stems of the .kf files in `kf_dir` of class prefix `cls`."""
    return {p.stem.lower() for p in kf_dir.glob('*.kf') if p.stem.lower().startswith(cls)}


def gaps(census: Census, resolved: dict, filled) -> dict:
    """{kind: [clip names]} of `resolved`'s clips not in `filled`."""
    out = collections.defaultdict(list)
    for name, path in sorted(resolved.items()):
        if name not in filled:
            out[census.kind(path)].append(name)
    return out


def gap_lines(found: dict, brief: bool) -> list:
    """`found` (gaps) printed: a count per kind, with names unless `brief`."""
    if brief:
        return ['    ' + ', '.join(f'{kind} {len(names)}' for kind, names in sorted(found.items()))]
    return [f'    {kind} ({len(names)}): {" ".join(names)}' for kind, names in sorted(found.items())]


# ---------------------------------------------------------------------------
# The reports
# ---------------------------------------------------------------------------

def gun_report(census: Census, guns: Guns, rec: dict, only: tuple, brief: bool) -> list:
    """FNV gun `rec`'s lines: per view its entry, the clips FNV's fill and those still vanilla's."""
    chosen, named = guns.choose(rec, *only), clip_names(rec)
    if chosen is None or named is None:
        return [f'{rec["EditorID"]}: no FO4 gun or no clip class']
    choice, subs, _ = chosen
    cls, names = named
    entries = census.clips.template_entries(*guns.choices.clip_keywords(subs, choice.includes))
    out = [f'{rec["EditorID"]} ({cls}) on {choice.weapon}']
    for view in VIEWS:
        if view.perspective not in entries:
            out.append(f'  {VIEW_NAMES[view.perspective]}: no entry')
            continue
        entry, kf_dir = entries[view.perspective][0], asset_root(census.export, 'meshes', view.fnv)
        resolved = census.played(entry)
        rows = gun_rows(kf_dir, cls, names, view.perspective, resolved)
        out.append(f'  {VIEW_NAMES[view.perspective]}: {census.label(entry)}: {len(resolved)} clips, '
                   f'{len(rows)} of {len(PLAN[view.perspective])} rows fill one')
        out += gap_lines(gaps(census, resolved, rows), brief)
    return out


def guns_command(census: Census, args) -> None:
    """Print every named (or --all) gun's report; guns the chart keeps on an FO4 gun are left out."""
    table, guns = replacements.load(), Guns(census.base, {})
    for rec in gun_records(args.export, args.names):
        entry = table.get(rec['EditorID'])
        if entry is None or entry.mode == 'fnv':
            only = (entry.edid, entry.mods) if entry and entry.base else (None, ())
            print('\n'.join(gun_report(census, guns, rec, only, args.brief)), flush=True)


def melee_rows(census: Census, entry: dict, resolved: dict) -> set:
    """Clip names (lower case) in `resolved` filled by a base melee/unarmed MeleeSpec for human `entry`."""
    specs = {census.base.keywords[s.vanilla]: s for s in MELEE_SPECS
             if not s.base_tag and s.vanilla in census.base.keywords}
    spec = next((specs[k] for k in entry['target'] if k in specs), None)
    if spec is None:
        return set()
    persp = perspective(entry)
    view = VIEWS[1] if persp == 0 else VIEWS[0]
    kf_dir = asset_root(census.export, 'meshes', view.fnv)
    return {name for name, stem in melee_planned(spec, persp).items()
            if name in resolved and kf_file(kf_dir, stem.split(' ')[0]).is_file()}


def entries_command(census: Census, args) -> None:
    """Print race --race's weapon entries (those targeting --keyword when given) and class --fnv's FNV clips."""
    wanted, seen = census.base.keywords.get(args.keyword), {}
    if args.keyword and wanted is None:
        raise SystemExit(f'no keyword {args.keyword} in Fallout4.esm')
    for entry in weapon_only(census.race_entries(args.race)):
        if wanted is not None and wanted not in entry['target']:
            continue
        resolved = census.played(entry)
        seen.update(resolved)
        filled = melee_rows(census, entry, resolved) if args.race == 'HumanRaceSubGraphData' else set()
        note = f'{len(filled)} filled' if filled else 'none filled'
        print(f'{VIEW_NAMES[perspective(entry)]}: {census.label(entry)}: {len(resolved)} clips, {note}')
        print('\n'.join(gap_lines(gaps(census, resolved, filled), args.brief)), flush=True)
    print(f'{len(seen)} clip names in all')
    for view in VIEWS if args.fnv else ():
        stems = sorted(fnv_stems(asset_root(census.export, 'meshes', view.fnv), args.fnv.lower()))
        print(f'FNV {args.fnv} {VIEW_NAMES[view.perspective]}: {len(stems)} clips: {" ".join(stems)}')


def rig_names(census: Census, vanilla: Vanilla, race: str) -> set:
    """The clip names (lower case) race `race`'s weapon entries play, by file data else by graph."""
    out = set()
    for entry in census.race_entries(race):
        if struct.unpack_from('<H', entry['flags'])[0] == ROLE_WEAPON:
            out |= set(census.played(entry)) or vanilla.clips.get(entry['graph'].lower(), set())
    return out


def rigs_command(census: Census, args) -> None:
    """Print per own rig: its roles, its template's clips no role fills and FNV's clips no role plays."""
    vanilla, idles = load_vanilla(FALLOUT4_DIR / 'Data'), export_records(args.export, 'IDLE')
    for folder, rig in rigs().items():
        if args.names and folder not in {n.lower().replace('/', SEP) for n in args.names}:
            continue
        kf_dir = Path(str(asset_root(census.export, 'meshes', folder)))
        theirs = rig_names(census, vanilla, rig.template['race'])
        ours = {p.relative_to(kf_dir).as_posix().lower() for p in kf_dir.rglob('*.kf')}
        clips = (*rig.clips.values(), *location_clips(rig, idles, kf_dir).values())
        played = {clip.lower().replace(SEP, '/') for clip in clips}
        open_ = sorted(theirs - {role.lower() for role in rig.clips})
        print(f'{folder} ({rig.project}, {rig.template["race"]}): {len(rig.clips)} roles, {len(open_)} of '
              f'{len(theirs)} template clips no role fills, {len(ours - played)} of {len(ours)} FNV clips no role plays')
        if not args.brief:
            print('    template: ' + ' '.join(open_) + '\n    FNV: ' + ' '.join(sorted(ours - played)))


def main() -> None:
    """Parse the command line and print the report."""
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('command', choices=('guns', 'entries', 'rigs'))
    parser.add_argument('names', nargs='*', help='FNV WEAP EditorIDs (guns) or skeleton folders (rigs)')
    parser.add_argument('--all', action='store_true', help='guns: every playable gun of a clip class')
    parser.add_argument('--race', default='HumanRaceSubGraphData', help='entries: the Fallout4.esm race')
    parser.add_argument('--keyword', help='entries: only those targeting this keyword')
    parser.add_argument('--fnv', help="entries: list FNV's clips of this class prefix (2hm, h2h, 1hm)")
    parser.add_argument('--brief', action='store_true', help='counts, not clip names')
    parser.add_argument('--export', type=Path, default=EXPORT, help='the FNV or FO3 export folder')
    args = parser.parse_args()
    if args.command == 'guns' and not args.names and not args.all:
        parser.error('name guns or pass --all')
    commands = {'guns': guns_command, 'entries': entries_command, 'rigs': rigs_command}
    commands[args.command](Census(args.export), args)


if __name__ == '__main__':
    main()
