"""FO3/FNV melee and unarmed clips on Fallout 4's melee behavior graphs, in first and third person.

FO4 picks melee and unarmed clips by keyword through HumanRaceSubGraphData (Anims1hmWeapon, Anims2hmWeapon,
AnimsUnarmed). Each converted class trades its vanilla keyword for an FNV keyword of its own (spike.melee_anims) and
copies every matching subgraph entry into the gun race (GunClips.race), with our folder searched ahead of the vanilla
non-injured folders so crippled-arm clips stay intact.

- Third person writes FNV's standing attacks, directional power attacks, sprinting attack, stomp, idle, sneak idle,
  equip, unequip, block and recoil, plus upper-body strides (FNV's aim or sneak aim on FO4's legs via walk_legs) for
  walks, runs, relaxed holds, turns and jumps.
- First person writes FNV's attacks, standing power, sprinting, counter, idle, equip, fast equip, unequip, block,
  recoil and held run pose.
- Two-handed melee (2hm) pins FO4's left hand onto FNV's Weapon-frame left hand (turned 180 degrees about +Y to match
  converted melee meshes) with two-bone arm IK on every two-handed clip.
- Slashing gauntlets (h2h AttackAnim 38) and power fists (AttackAnim 50) write only their own attack clips into their
  own folder and fall back to the base H2H folder for everything else.

See: docs/fork/fo4_combat_feel.md#attack-clips
"""

import itertools
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from asset_convert.havok.clip_retarget import clip_worlds
from asset_convert.havok.hkx_anim import clip_to_animation_data, slice_clip
from external.pynifly_hkx.anim_fo4 import write_fo4_animation
from fo4_import.havok.gun_clips import (HAND, LEFT_ARM, LEFT_HAND, VIEWS, WEAPON, GunClips, Rig, annotations,
                                        continuous, fill_from, heard, hold, perspective, share_twist)
from fo4_import.havok.gun_third import INJURED, THIRD_FOLDER, full_tracks, stride, walk_legs
from fo4_import.havok.human_clip import rooted
from fo4_import.havok.kf_cache import decoded
from fo4_import.havok.lossless import animation
from fo4_import.pipeline.elric_cache import write_new
from fo4_import.pipeline.work_cache import cached
from fo4_import.rig.assets import patch_motion, travel_as

#: First-person root folder under Data\Meshes for converted melee/unarmed clips.
FIRST_FOLDER = VIEWS[0].folder
#: Legacy constants kept for one-handed callers and tests.
ANIMS = 'Anims1hmWeapon'
FOLDER = f'{THIRD_FOLDER}\\1HM'
#: Vanilla annotation (lower case) -> FNV text key prefix it is timed from.
KEYED = {'hitframe': 'hit', 'attackwinstart': 'a:'}
#: Work cache sites for converted clips and strides.
SITE, STRIDE_SITE = 'melee clip v3', 'melee stride v3'
#: The channels of a decoded clip's track.
CHANNELS = ('translations', 'rotations', 'scales')
#: 180-degree turn about +Y matching nif.weapon.TURN (FNV's right hand grips from -X, FO4's from +X).
TURN_Y = np.diag([-1.0, 1.0, -1.0, 1.0])
#: FNV bone names used for two-handed left-hand placement.
FNV_LEFT, FNV_WEAPON = 'Bip01 L Hand', 'Weapon'
#: Clips where a two-handed weapon is drawn or sheathed (left hand not pinned to the shaft).
UNHELD = frozenset({'equip', 'equipfast', 'unequip'})
#: First-person melee graph suffix for bare-handed fallback entry lookup.
MELEE_GRAPH = 'meleebehavior.hkx'
#: Legacy one-handed swing pairs.
PLAN = (('AttackStandingA', '1hmattackleft_a'), ('AttackStandingB', '1hmattackright_a'),
        ('AttackStandingPower', '1hmattackpower'), ('AttackForwardPower', '1hmattackforwardpower'))


# ---------------------------------------------------------------------------
# Class specifications and clip tables
# ---------------------------------------------------------------------------

def _directions() -> tuple:
    """The eight locomotion directions used by FO4 melee walk and run clip names."""
    return tuple(a + b for a, b in itertools.product(('Forward', 'Backward'), ('', 'Left', 'Right'))) + (
        'Left', 'Right')


#: Third-person clips holding FNV's standing aim upper body over FO4's vanilla legs.
STANDING_STRIDES = tuple(f'Walk{d}' for d in _directions()) + tuple(
    f'Walk{d}Relaxed' for d in _directions()) + tuple(f'Run{d}' for d in _directions()) + (
    'RunBackwardLeftForwardFacing', 'RunBackwardRightForwardFacing', 'TurnInPlaceLeft90', 'TurnInPlaceRight90',
    'RelaxedTurnInPlaceLeft90', 'RelaxedTurnInPlaceRight90', 'PoseA_Idle1', 'PoseA_IdleFlavor2', 'ReadyToRelaxed',
    'IdleAlt_01', 'IdleAlt_03', 'JumpInPlace', 'JumpInPlaceFall', 'JumpInPlaceLand', 'JumpRun', 'JumpRunFall',
    'JumpRunLand')
#: Third-person sneaking locomotion clips holding FNV's sneak aim upper body over FO4's vanilla legs.
SNEAK_STRIDES = tuple(f'SneakWalk{d}' for d in _directions()) + tuple(f'SneakRun{d}' for d in _directions())


@dataclass(frozen=True)
class MeleeSpec:
    """One melee or unarmed animation class mapped onto Fallout 4's melee behavior graphs."""
    cls: str
    tag: str
    vanilla: str
    key: str
    edid: str
    block: str
    attack_a: str
    attack_b: str
    two_handed: bool = False
    base_tag: 'str | None' = None
    stomp: str = ''
    special_third: tuple = ()
    special_first: tuple = ()
    bare_first: bool = False

    def folder(self, persp: int, tag: 'str | None' = None) -> str:
        """Relative folder under Meshes for `persp` (0 third, 1 first)."""
        return f'{FIRST_FOLDER if persp else THIRD_FOLDER}\\{tag or self.tag}'

    def third_direct(self) -> tuple:
        """(FO4 clip, FNV stem) direct whole-pose clips for third person."""
        if self.base_tag:
            return (('AttackStandingA', self.attack_a), ('AttackStandingB', self.attack_b))
        rows = [('Idle', f'{self.cls}aim'), ('SneakIdle', f'sneak{self.cls}aim'), ('Equip', f'{self.cls}equip'),
                ('UnEquip', f'{self.cls}unequip'), ('Block', self.block), ('RecoilRight', f'{self.cls}recoil'),
                ('AttackStandingA', self.attack_a), ('AttackStandingB', self.attack_b),
                ('AttackStandingPower', f'{self.cls}attackpower'),
                ('AttackForwardPower', f'{self.cls}attackforwardpower'),
                ('AttackBackwardPowerFromRunning', f'{self.cls}attackbackpower'),
                ('AttackLeftPowerFromRunning', f'{self.cls}attackleftpower'),
                ('AttackRightPowerFromRunning', f'{self.cls}attackrightpower'),
                ('AttackSprinting', f'{self.cls}attackforwardpower')]
        if self.stomp:
            rows.append(('KillMoveStomp', self.stomp))
        return tuple(rows)

    def third_strides(self) -> tuple:
        """(FO4 clip, FNV aim stem) third-person moving clips built over vanilla's legs."""
        if self.base_tag:
            return ()
        return tuple((name, f'{self.cls}aim') for name in STANDING_STRIDES) + tuple(
            (name, f'sneak{self.cls}aim') for name in SNEAK_STRIDES)

    def first_direct(self) -> tuple:
        """(FO4 clip, FNV stem, hold_still) clips for first person."""
        if self.base_tag:
            return (('AttackA', self.attack_a, False), ('AttackB', self.attack_b, False))
        rows = [('Idle', f'{self.cls}aim', False), ('Equip', f'{self.cls}equip', False),
                ('EquipFast', f'{self.cls}equip', False), ('UnEquip', f'{self.cls}unequip', False),
                ('Block', self.block, False), ('RecoilRight', f'{self.cls}recoil', False),
                ('AttackA', self.attack_a, False), ('AttackB', self.attack_b, False),
                ('AttackPowerStanding', f'{self.cls}attackpower', False),
                ('AttackSprinting', f'{self.cls}attackforwardpower', False),
                ('RunForward', f'{self.cls}aim', True)]
        return tuple(rows)


#: FNV unarmed special move clips -> (FO4 slot clip, FNV stem, vanilla annotation source clip) per view.
H2H_SPECIAL_THIRD = (('Attack180Behind', 'h2hattackcustom1power', 'AttackStandingPower'),
                     ('AttackParalyzingPalm', 'h2hattackcustom2power', 'AttackStandingPower'),
                     ('TeleportationLand', 'h2hattackcustom4power', 'AttackStandingPower'),
                     ('TeleportationLand2', 'h2hattackcustom5power', 'AttackStandingPower'),
                     ('TeleportationLand3', 'h2hcounter', 'AttackStandingA'))
H2H_SPECIAL_FIRST = (('AttackOnRecoil', 'h2hattackcustom1power', 'AttackPowerStanding'),
                     ('AttackRipper', 'h2hattackcustom2power', 'AttackPowerStanding'),
                     ('AttackRipperStart', 'h2hattackcustom4power', 'AttackPowerStanding'),
                     ('AttackRipperStop', 'h2hattackcustom5power', 'AttackPowerStanding'),
                     ('AttackBlockBash', 'h2hcounter', 'AttackBlockBash'))
#: The five melee/unarmed classes: 1HM, 2HM, bare/knuckles H2H, claw gauntlets (Attack3), power fists (Attack5).
SPEC_1HM = MeleeSpec('1hm', '1HM', ANIMS, ANIMS, f'FNV_{ANIMS}', '1hmblockidle',
                     '1hmattackleft_a', '1hmattackright_a')
SPEC_2HM = MeleeSpec('2hm', '2HM', 'Anims2hmWeapon', 'Anims2hmWeapon', 'FNV_Anims2hmWeapon', '2hmblockidle',
                     '2hmattackleft_a', '2hmattackright_a', two_handed=True)
SPEC_H2H = MeleeSpec('h2h', 'H2H', 'AnimsUnarmed', 'AnimsUnarmed', 'FNV_AnimsUnarmed', 'mtblockidle',
                     'h2hattackleft_a', 'h2hattackright_a', stomp='h2hstomp', special_third=H2H_SPECIAL_THIRD,
                     special_first=H2H_SPECIAL_FIRST, bare_first=True)
SPEC_H2H_3 = MeleeSpec('h2h', 'H2H_3', 'AnimsUnarmed', 'AnimsUnarmed_3', 'FNV_AnimsUnarmed_3', 'mtblockidle',
                       'h2hattack3_a', 'h2hattack3_b', base_tag='H2H')
SPEC_H2H_5 = MeleeSpec('h2h', 'H2H_5', 'AnimsUnarmed', 'AnimsUnarmed_5', 'FNV_AnimsUnarmed_5', 'mtblockidle',
                       'h2hattack5_a', 'h2hattack5_a', base_tag='H2H')
SPECS = (SPEC_1HM, SPEC_2HM, SPEC_H2H, SPEC_H2H_3, SPEC_H2H_5)


# ---------------------------------------------------------------------------
# Entry helpers and clip conversion
# ---------------------------------------------------------------------------

def traded(entries: list, old: int, own: int) -> list:
    """Copies of `entries` targeting keyword `old`, with `own` in its place."""
    return [dict(e, target=[own if k == old else k for k in e['target']]) for e in entries if old in e['target']]


def insert_folders(paths: list, ours: list) -> list:
    """`paths` with `ours` placed right after any injured folders so crippled-arm clips stay intact."""
    cut = 0
    while cut < len(paths) and INJURED in paths[cut].lower():
        cut += 1
    seen = {p.lower() for p in paths}
    added = [f for f in ours if f.lower() not in seen]
    return paths[:cut] + added + paths[cut:]


def pin_left(rig: Rig, clip, moved) -> None:
    """Bend FO4's left arm in `moved` so it holds FNV's Weapon-frame left hand (turned 180 about +Y), in place."""
    if FNV_LEFT not in rig.src.index or FNV_WEAPON not in rig.src.index:
        return
    idx, src_l, src_w = rig.dst.index, rig.src.index[FNV_LEFT], rig.src.index[FNV_WEAPON]
    theirs, ours = clip_worlds(clip, rig.src), clip_worlds(moved, rig.dst)
    local = (theirs[src_l] @ np.linalg.inv(theirs[src_w]) @ TURN_Y)[:, 3, :3]
    target = ours[idx[LEFT_HAND]].copy()
    target[:, 3, :3] = (np.insert(local, 3, 1.0, axis=1)[:, None] @ ours[idx[WEAPON]])[:, 0, :3]
    hold(rig, moved, target, LEFT_ARM)


def over_aim(clip, aim):
    """FNV `clip` with every bone only `aim` keys held at the aim's first pose, as the old engine leaves it: the
    first-person two-handed swings key no fingers.
    See: docs/fork/fo4_combat_feel.md#attack-clips
    """
    have, n = {t.bone for t in clip.tracks}, len(clip.times)
    held = [replace(t, **{c: np.repeat(getattr(t, c)[:1], n, axis=0) for c in CHANNELS if getattr(t, c) is not None})
            for t in aim.tracks if t.bone not in have]
    return replace(clip, tracks=clip.tracks + held)


def swing(rig: Rig, kf: Path, aim: Path, vanilla: bytes, out: Path, two_handed: bool = False,
          still: bool = False) -> bytes:
    """Retarget FNV clip `kf`, over its class's `aim`, onto FO4's skeleton with `vanilla`'s annotations and missing
    bones, written to `out`; in third person a clip that moves its actor does so by root motion.
    See: docs/fork/fo4_combat_feel.md#travel
    """
    clip, anim = over_aim(decoded(str(kf))[0], decoded(str(aim))[0]), animation(vanilla)
    clip, travel = rooted(clip, turns=False) if rig.view.camera is None else (clip, None)
    if still:
        clip = slice_clip(clip, 0.0, float(anim.duration), hold=True)
    moved = rig.retarget(clip)
    share_twist(rig, moved)
    fill_from(moved, anim, rig)
    if two_handed and out.stem.lower() not in UNHELD and HAND in rig.dst.index:
        pin_left(rig, clip, moved)
    continuous(moved)
    keys = [] if still else [(t, k) for t, k in clip.text_keys if not heard(k)]
    timed = annotations([(a.time, a.text) for a in anim.annotations], anim.duration, keys, float(clip.duration),
                        keyed=KEYED)
    made = clip_to_animation_data(moved, rig.dst.names, rig.pose, timed)
    made.bone_names = [''] * len(rig.dst.names)
    out.parent.mkdir(parents=True, exist_ok=True)
    write_fo4_animation(str(out), made)
    if travel is not None:
        patch_motion(out, travel)
    return out.read_bytes()


def melee_stride(rig: Rig, kf: Path, vanilla: bytes, idle: bytes, out: Path, two_handed: bool = False) -> bytes:
    """Build a third-person stride: FNV `kf`'s upper body (grip from `idle`) over `vanilla`'s legs and
    travel."""
    anim, grip = animation(vanilla), animation(idle)
    if anim is None or grip is None or not full_tracks(anim, rig.dst.names):
        return b''
    clip = slice_clip(decoded(str(kf))[0], 0.0, 1.0 / 30.0, hold=True)
    posed = rig.retarget(clip)
    share_twist(rig, posed)
    fill_from(posed, grip, rig)
    if two_handed and HAND in rig.dst.index:
        pin_left(rig, clip, posed)
    moved = stride(posed, float(anim.duration))
    walk_legs(moved, anim, rig.dst)
    continuous(moved)
    made = clip_to_animation_data(moved, rig.dst.names, rig.pose, [(a.time, a.text) for a in anim.annotations])
    made.bone_names = [''] * len(rig.dst.names)
    out.parent.mkdir(parents=True, exist_ok=True)
    write_fo4_animation(str(out), made)
    travel_as(out, vanilla)
    return out.read_bytes()


def planned_names(spec: MeleeSpec, persp: int) -> dict:
    """{FO4 clip name, lower case: FNV stem} that `spec` maps for `persp` (0 third, 1 first), including base_tag."""
    base = next((s for s in SPECS if s.tag == spec.base_tag), None) if spec.base_tag else None
    out = planned_names(base, persp) if base else {}
    if persp == 0:
        out.update({name.lower(): stem for name, stem in spec.third_direct()})
        out.update({name.lower(): stem for name, stem, _ in spec.special_third})
        out.update({name.lower(): f'{stem} (stride)' for name, stem in spec.third_strides()})
    else:
        out.update({name.lower(): stem + (' (still)' if still else '') for name, stem, still in spec.first_direct()})
        out.update({name.lower(): stem for name, stem, _ in spec.special_first})
    return out


def spec_files(spec: MeleeSpec) -> list:
    """The FNV files `spec`'s clips are made from, as paths under an export's meshes."""
    stems = {view: {f'{spec.cls}aim', *(name.split(' (')[0] for name in planned_names(spec, view.perspective).values())}
             for view in VIEWS}
    return [f'{view.fnv}\\{name}' for view in VIEWS
            for name in ('skeleton.nif', *(f'{stem}.kf' for stem in sorted(stems[view])))]


# ---------------------------------------------------------------------------
# Writer
# ---------------------------------------------------------------------------

class MeleeClips:
    """FO3/FNV melee and unarmed clips and their subgraph entries, added to a GunClips' race."""

    def __init__(self, clips: GunClips):
        """Entries and clips go through `clips`."""
        self.clips = clips
        self._written = {}

    def add(self, old: int, own: int, spec: MeleeSpec = SPEC_1HM) -> dict:
        """Write `spec`'s clips in both views and add copies of every human entry targeting `old` (plus bare-handed
        first person when `spec.bare_first`), targeting `own`; {FO4 clip: FNV clip} written."""
        base_map = self.view_clips(spec, old)
        entries = traded(self.clips.entries, old, own)
        if spec.bare_first:
            bare = self._bare_first_entry()
            if bare is not None:
                entries.append(dict(bare, target=[own]))
        for entry in entries:
            self._add_entry(entry, spec, base_map)
        return {**base_map[0], **base_map[1]}

    def _bare_first_entry(self) -> 'dict | None':
        """Target-less first-person MeleeBehavior entry (bare-handed)."""
        return next((e for e in self.clips.entries if not e['target'] and not e['actor'] and perspective(e) == 1
                     and e['graph'].lower().endswith(MELEE_GRAPH)), None)

    def _reference_resolved(self, old: int, persp: int, spec: MeleeSpec) -> dict:
        """Resolved {clip_lower: vanilla_path} from the simplest non-actor entry for `old` and `persp`."""
        candidates = [e for e in self.clips.entries if old in e['target'] and not e['actor']
                      and perspective(e) == persp]
        if not candidates and persp == 1 and spec.bare_first:
            bare = self._bare_first_entry()
            candidates = [bare] if bare else []
        if not candidates:
            return {}
        plain = min(candidates, key=lambda e: len(e['target']))
        return self.clips.clip_paths(self.clips.resolved(plain))

    def view_clips(self, spec: MeleeSpec, old: int) -> dict:
        """Ensure clips for `spec` (and its base_tag if any) are written; {persp: {clip_lower: folder}}."""
        if spec.base_tag:
            base = next(s for s in SPECS if s.tag == spec.base_tag)
            inherited = self.view_clips(base, old)
        else:
            inherited = {0: {}, 1: {}}
        if spec.tag not in self._written:
            self._written[spec.tag] = {p: self._write_view(spec, old, p) for p in (0, 1)}
        own = self._written[spec.tag]
        return {p: {**inherited[p], **own[p]} for p in (0, 1)}

    def _write_view(self, spec: MeleeSpec, old: int, persp: int) -> dict:
        """Write `spec`'s clips for `persp` (0 third, 1 first); {clip_lower: folder} written."""
        resolved = self._reference_resolved(old, persp, spec)
        if not resolved:
            return {}
        view = VIEWS[1] if persp == 0 else VIEWS[0]
        rig = self.clips.rig(view)
        skeleton = (self.clips.export_meshes / view.fnv / 'skeleton.nif').read_bytes()
        folder, out = spec.folder(persp), {}
        rows = [(n, s, False) for n, s in spec.third_direct()] if persp == 0 else list(spec.first_direct())
        specials = spec.special_third if persp == 0 else spec.special_first
        for name, stem, still, source in [(*row, '') for row in rows] + [(n, s, False, v) for n, s, v in specials]:
            if self._write_one(rig, view, skeleton, folder, resolved, spec, name, stem, still, source):
                out[name.lower()] = folder
        if persp == 0:
            idle_path = resolved.get('idle')
            idle_raw = self.clips.archives.read('meshes\\' + idle_path.lower()) if idle_path else b''
            for name, stem in spec.third_strides():
                if idle_raw and self._write_stride(rig, view, skeleton, folder, resolved, idle_raw,
                                                   name, stem, spec.two_handed):
                    out[name.lower()] = folder
        return out

    def _write_one(self, rig: Rig, view, skeleton: bytes, folder: str, resolved: dict, spec: MeleeSpec,
                   name: str, stem: str, still: bool, source: str) -> bool:
        """Write one whole-pose clip into `folder` via work cache; True if written. A special move names `source`, the
        vanilla clip its annotations come from."""
        sources = self.clips.export_meshes / view.fnv
        kf, aim, path = sources / f'{stem}.kf', sources / f'{spec.cls}aim.kf', resolved.get((source or name).lower())
        if path is None or not kf.is_file():
            return False
        raw = self.clips.archives.read('meshes\\' + path.lower())
        if not raw:
            return False
        target = self.clips.data_dir / 'Meshes' / folder / (f'{name}.hkx' if source else path.rsplit('\\', 1)[-1])
        key = (kf.read_bytes(), aim.read_bytes(), raw, skeleton, spec.two_handed, still, view.perspective)
        data = cached(SITE, __name__, key, lambda: swing(rig, kf, aim, raw, target, spec.two_handed, still))
        write_new(target, data)
        return True

    def _write_stride(self, rig: Rig, view, skeleton: bytes, folder: str, resolved: dict, idle_raw: bytes,
                      name: str, stem: str, two_handed: bool) -> bool:
        """Write one third-person stride clip into `folder` via work cache; True if written."""
        kf, path = self.clips.export_meshes / view.fnv / f'{stem}.kf', resolved.get(name.lower())
        if path is None or not kf.is_file():
            return False
        raw = self.clips.archives.read('meshes\\' + path.lower())
        if not raw:
            return False
        target = self.clips.data_dir / 'Meshes' / folder / path.rsplit('\\', 1)[-1]
        key = (kf.read_bytes(), raw, idle_raw, skeleton, two_handed)
        data = cached(STRIDE_SITE, __name__, key, lambda: melee_stride(rig, kf, raw, idle_raw, target, two_handed))
        if not data:
            return False
        write_new(target, data)
        return True

    def _extra_afd(self, spec: MeleeSpec, persp: int, clips_map: dict, resolved: dict) -> dict:
        """{clip filename: folder} for special clips absent from vanilla's AnimationFileData (first-person H2H)."""
        base = next((s for s in SPECS if s.tag == spec.base_tag), spec) if spec.base_tag else spec
        specials = base.special_third if persp == 0 else base.special_first
        return {f'{name}.hkx': clips_map[name.lower()] for name, _, _ in specials
                if name.lower() in clips_map and name.lower() not in resolved}

    def _add_entry(self, entry: dict, spec: MeleeSpec, folder_map: dict) -> None:
        """Add `entry` to GunClips with our folders inserted and AnimTextData rewritten for replaced clips."""
        persp = perspective(entry)
        clips_map = folder_map.get(persp, {})
        files = self.clips.resolved(entry) if clips_map else []
        if files:
            resolved = self.clips.clip_paths(files)
            moved = {name: folder for name, folder in clips_map.items()
                     if name in resolved and INJURED not in resolved[name].lower()}
            extra = self._extra_afd(spec, persp, clips_map, resolved)
            if moved or extra:
                ours = [spec.folder(persp)] + ([spec.folder(persp, spec.base_tag)] if spec.base_tag else [])
                paths = insert_folders(entry['paths'], ours)
                self.clips.put(self.clips.file_data(paths, files, moved, extra or None))
                entry = dict(entry, paths=paths)
        self.clips.added.append(entry)
