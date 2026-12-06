"""FNV's one-handed melee swings on Fallout 4's melee graph, for converted one-handed weapons.

FO4 picks a melee weapon's clips as it picks a gun's (gun_clips): HumanRaceSubGraphData's entries targeting
Anims1hmWeapon run MeleeBehavior.hkx over the 1HM folders. A converted one-handed weapon carries a keyword of its own
in that keyword's place, and the gun race (GunClips.race) gets a copy of every entry targeting it (traded): a
third-person one searches FOLDER first, where FNV's swings (PLAN) are written under vanilla's names; first person keeps
vanilla's folders. Each swing takes the annotations of the vanilla clip it replaces, HitFrame at FNV's `Hit` key and
attackWinStart (the next swing's window) at its `a:` key, the rest scaled to its length: the graph times no attack
itself. FNV's `Sound:` keys are dropped; the weapon plays its swing.

See: docs/fork/fo4_combat_feel.md#attack-clips
"""

from pathlib import Path

from asset_convert.havok.hkx_anim import clip_to_animation_data
from external.pynifly_hkx.anim_fo4 import write_fo4_animation
from fo4_import.havok.gun_clips import (VIEWS, GunClips, Rig, annotations, continuous, fill_from, heard, perspective,
                                        share_twist, with_folder)
from fo4_import.havok.gun_third import THIRD_FOLDER
from fo4_import.havok.kf_cache import decoded
from fo4_import.havok.lossless import animation
from fo4_import.pipeline.elric_cache import write_new
from fo4_import.pipeline.work_cache import cached

#: The vanilla keyword the swings replace.
ANIMS = 'Anims1hmWeapon'
#: (FO4 clip, FNV third-person clip): the standing swings and power attacks; moving ones stay vanilla's (walking legs).
PLAN = (('AttackStandingA', '1hmattackleft_a'), ('AttackStandingB', '1hmattackright_a'),
        ('AttackStandingPower', '1hmattackpower'), ('AttackForwardPower', '1hmattackforwardpower'))
#: Vanilla annotation (lower case) -> the FNV text key (lower-case prefix) it is timed from.
KEYED = {'hitframe': 'hit', 'attackwinstart': 'a:'}
#: The folder the swings go in, under the data folder's Meshes.
FOLDER = f'{THIRD_FOLDER}\\1HM'
#: The work cache site of one swing's bytes.
SITE = 'melee swing clip'


def traded(entries: list, old: int, own: int) -> list:
    """Copies of the `entries` targeting keyword `old`, `own` in its place."""
    return [dict(e, target=[own if k == old else k for k in e['target']]) for e in entries if old in e['target']]


def swing(rig: Rig, kf: Path, vanilla: bytes, out: Path) -> bytes:
    """FNV swing `kf` on FO4's human skeleton with vanilla clip `vanilla`'s annotations (KEYED) and the bones FNV
    lacks, written to `out`; its bytes."""
    clip, anim = decoded(str(kf))[0], animation(vanilla)
    moved = rig.retarget(clip)
    share_twist(rig, moved)
    fill_from(moved, anim, rig)
    continuous(moved)
    keys = [(t, k) for t, k in clip.text_keys if not heard(k)]
    timed = annotations([(a.time, a.text) for a in anim.annotations], anim.duration, keys, float(clip.duration),
                        keyed=KEYED)
    made = clip_to_animation_data(moved, rig.dst.names, rig.pose, timed)
    made.bone_names = [''] * len(rig.dst.names)
    out.parent.mkdir(parents=True, exist_ok=True)
    write_fo4_animation(str(out), made)
    return out.read_bytes()


class MeleeClips:
    """FNV's swings and their entries, added to a GunClips' race."""

    def __init__(self, clips: GunClips):
        """Entries and clips go through `clips`."""
        self.clips = clips

    def add(self, old: int, own: int) -> dict:
        """Write FNV's swings and add to the race a copy of each human entry targeting keyword `old`, targeting `own`
        (traded); {FO4 clip: FNV clip} written. A third-person copy with AnimTextData searches FOLDER first."""
        clips = self.clips
        plain = next(e for e in clips.entries if e['target'] == [old] and not e['actor'] and perspective(e) == 0)
        written = self._write(clips.clip_paths(clips.resolved(plain)))
        moved = {name.lower(): FOLDER for name in written}
        for entry in traded(clips.entries, old, own):
            files = clips.resolved(entry) if perspective(entry) == 0 and written else []
            if files:
                paths = with_folder(entry['paths'], FOLDER)
                clips.file_data(entry, paths, files, moved)
                entry = dict(entry, paths=paths)
            clips.added.append(entry)
        return written

    def _write(self, resolved: dict) -> dict:
        """Each PLAN swing FNV has and vanilla's entry plays (`resolved`: its clip paths) written into FOLDER."""
        clips, view = self.clips, VIEWS[1]
        rig, skeleton, out = clips.rig(view), (clips.export_meshes / view.fnv / 'skeleton.nif').read_bytes(), {}
        for name, stem in PLAN:
            kf, path = clips.export_meshes / view.fnv / f'{stem}.kf', resolved.get(name.lower())
            if path is None or not kf.is_file():
                continue
            raw = clips.archives.read('meshes\\' + path.lower())
            target = clips.data_dir / 'Meshes' / FOLDER / path.rsplit('\\', 1)[-1]
            data = cached(SITE, __name__, (kf.read_bytes(), raw, skeleton), lambda: swing(rig, kf, raw, target))
            write_new(target, data)
            out[name] = stem
        return out
