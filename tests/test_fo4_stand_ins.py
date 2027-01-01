"""FNV's creature idles on the skeletons of the Fallout 4 creatures that stand in for them.

See: docs/fork/fo4_idles.md#creatures
"""

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from asset_convert.havok.clip_retarget import Skeleton, compose
from external.pynifly_hkx.anim_fo4 import parse_fo4_animation
from fo4_import.app.creature.figure import FnvClip, OurClip, Ours, Theirs
from fo4_import.base.ba2 import Archives
from fo4_import.base.install import FALLOUT4_DIR
from fo4_import.havok.human_clip import HOLD_SECONDS, each_time, leaning, loop_section, matching_pose
from fo4_import.havok.kf_cache import RUN, decoded, over
from fo4_import.pipeline.export_index import export_file, export_records
from fo4_import.spike import creature_furniture as CF
from fo4_import.spike import stand_ins as S
from fo4_import.spike.idles import clip_loops
from script_convert.anim_action_falloutnv import looping_idles

EXPORTS = Path(__file__).resolve().parents[1] / 'export'
FO4_ESM = FALLOUT4_DIR / 'Data' / 'Fallout4.esm'
#: One idle per stand-in: (plugin, idle, how far its parts may point from FNV's on average, in degrees).
IDLES = [('DeadMoney.esm', 'Devour', 4.0), ('FalloutNV.esm', 'GLookLeft', 1.0), ('FalloutNV.esm', 'DClawScrape', 2.0),
         ('FalloutNV.esm', 'DogSitLooping', 6.0), ('FalloutNV.esm', 'Halt', 1.0), ('Fallout3.esm', 'CutCake', 1.0),
         ('Fallout3.esm', 'BMTStretch', 2.0)]
MUTANT, CLAW = 'Creatures\\SMSpineBreaker\\IdleAnims\\', 'Creatures\\Deathclaw\\IdleAnims\\'


def _bones(*rows: tuple) -> Skeleton:
    """A skeleton of `rows` (name, parent's number, translation), nothing turned."""
    return Skeleton([r[0] for r in rows], [r[1] for r in rows], [compose(r[2], np.eye(3)) for r in rows])


def _idle(edid: str, model: str, loops: int = 0) -> dict:
    """FNV IDLE `edid` playing `model`, looped `loops` times."""
    return {'EditorID': edid, 'Model.MODL': model, 'DATA.LoopMin': str(loops), 'DATA.LoopMax': str(loops)}


@pytest.mark.parametrize('folder', sorted(S.CREATURES))
def test_a_stand_ins_tables_name_bones_it_maps(folder):
    """Every part's end, leader and roll bone is mapped, no two FNV bones turn one of its bones, its body has one."""
    actor = S.CREATURES[folder]
    parts = actor.joints
    named = {*parts.ends, *parts.ends.values(), *parts.follow, *parts.follow.values(), *parts.sides, *parts.sides.values()}
    assert named <= set(parts.bones) and len(set(parts.bones.values())) == len(parts.bones)
    assert actor.com in parts.bones.values() and {bone for leg in actor.legs for bone in leg} <= set(parts.bones)


def test_a_chains_last_bone_follows_the_one_before_unless_it_goes_on_or_stands_alone():
    """The finger's tip follows its root; the hand, going on, and the foot, alone, don't."""
    parts = S.joints([('Arm/Hand', 'A/H'), ('Hand/Finger/Tip', 'H/F/T'), ('Leg/Foot', 'L/O')], {}, ('Foot',))
    assert parts.ends == {'Arm': 'Hand', 'Hand': 'Finger', 'Finger': 'Tip', 'Leg': 'Foot'}
    assert parts.follow == {'Tip': 'Finger'}
    assert S.fingers('#T1/#T2', '#I1/#I2/#I3')[-1] == ('Bip01 R Finger1/Bip01 R Finger11/Bip01 R Finger12', 'RI1/RI2/RI3')


def test_a_hand_is_rolled_until_its_thumb_lies_as_the_stand_ins():
    """The same finger direction with the thumb up instead of forward: only `sides` turns the palm."""
    fnv = _bones(('Hand', -1, (0, 0, 50)), ('Finger', 0, (10, 0, 0)), ('Thumb', 0, (2, 3, 0)))
    fo4 = _bones(('H', -1, (0, 0, 60)), ('F', 0, (12, 0, 0)), ('T', 0, (2, 0, 4)))
    bones, ends = {'Hand': 'H', 'Finger': 'F', 'Thumb': 'T'}, {'Hand': 'Finger'}
    plain = matching_pose(fnv, fo4, bones, ends, {})['Hand'][:3, :3]
    rolled = matching_pose(fnv, fo4, bones, ends, {}, {'Hand': 'Thumb'})['Hand'][:3, :3]
    assert np.allclose(plain, np.eye(3))
    assert np.allclose([(1, 0, 0) @ rolled, (0, 1, 0) @ rolled], [(1, 0, 0), (0, 0, 1)], atol=1e-6)


def test_a_part_below_a_rolled_one_starts_from_its_turn():
    """The forearm's finger, straight on in both, needs no turn of its own once the arm above has turned."""
    fnv = _bones(('Arm', -1, (0, 0, 50)), ('Hand', 0, (10, 0, 0)), ('Finger', 1, (5, 0, 0)), ('Side', 0, (0, 5, 0)))
    fo4 = _bones(('A', -1, (0, 0, 50)), ('H', 0, (0, 0, -10)), ('F', 1, (0, 0, -5)), ('S', 0, (0, 5, 0)))
    bones = {'Arm': 'A', 'Hand': 'H', 'Finger': 'F', 'Side': 'S'}
    turns = matching_pose(fnv, fo4, bones, {'Arm': 'Hand', 'Hand': 'Finger'}, {}, {'Arm': 'Side'})
    assert np.allclose(turns['Hand'][:3, :3], turns['Arm'][:3, :3], atol=1e-6)


def test_a_sound_in_a_loop_is_heard_every_time():
    """One in the loop plays each of the three times, one after it at the end."""
    events = [(0.5, 'a'), (1.5, 'b'), (3.5, 'c')]
    assert each_time(events, (1.0, 3.0, 3)) == [(0.5, 'a'), (1.5, 'b'), (3.5, 'b'), (5.5, 'b'), (7.5, 'c')]
    assert each_time(events, None) == events


def test_only_a_stand_ins_forever_idle_on_a_looping_event_needs_a_script_to_end_it(tmp_path):
    """A mutant's, not one played once, the deathclaw's (its graph has no loop out of combat), a person's or an own rig's."""
    records = [_idle('Devour', MUTANT + 'devour.kf', 255), _idle('NeckSnap', MUTANT + 'snap.kf'),
               _idle('DCageIdle', CLAW + 'cage.kf', 255), _idle('Lean', 'Characters\\_Male\\IdleAnims\\lean.kf', 255),
               _idle('GeckoSleep', 'Creatures\\NVGecko\\IdleAnims\\sleep.kf', 255)]
    blocks = ['---RECORD_BEGIN---\nSignature=IDLE\nFormID=%08X\n%s\n---RECORD_END---\n'
              % (n, '\n'.join(f'{k}={v}' for k, v in rec.items()).replace('\\', '\\\\')) for n, rec in enumerate(records, 1)]
    (tmp_path / 'IDLE.txt').write_text('\n'.join(blocks), encoding='utf-8')
    assert looping_idles(str(tmp_path)) == {'devour'}
    assert looping_idles('') == frozenset()


def _made(plugin: str, name: str, out: Path) -> tuple:
    """(FNV IDLE `name` of `plugin`, its converted clip's bytes) converted into `out`; skipped without the data."""
    folder = EXPORTS / plugin
    if not (folder / 'IDLE.txt').exists() or not FO4_ESM.exists():
        pytest.skip(f'needs the {plugin} export and Fallout 4')
    rec = next(r for r in export_records(folder, 'IDLE') if r.get('EditorID') == name)
    actor, sounds = S.stand_in(rec), SimpleNamespace(named=lambda edid: f'SoundPlay.FNV_{edid}')
    CF.convert(SimpleNamespace(creatures=SimpleNamespace(sounds=sounds)), folder, rec, out / 'clip.hkx',
               actor.driven and not S.loops_on(rec, actor.events), clip_loops(rec))
    return rec, (out / 'clip.hkx').read_bytes()


class _Authored(FnvClip):
    """FNV's clip over the standing idle, as FNV shows it."""

    def __init__(self, path: Path, base: Path):
        """The clip at `path` over the one at `base`."""
        clip = decoded(str(path))[0]
        over(clip, decoded(str(base))[0], RUN)
        clip, self.motion = leaning(clip), np.zeros((1, 4))
        self.count, self.duration, self.tracks = len(clip.times), clip.duration, {t.bone: t for t in clip.tracks}


@pytest.mark.parametrize('plugin, name, limit', IDLES)
def test_a_stand_in_holds_fnvs_pose_with_its_feet_on_the_floor(plugin, name, limit, tmp_path):
    """Its parts point where FNV's do at the clip's start and a third in, and it starts with its toes as high as at rest."""
    rec, raw = _made(plugin, name, tmp_path)
    folder, actor = EXPORTS / plugin, S.stand_in(rec)
    parts, home = actor.joints, S.folder_of(rec)
    theirs = Theirs(str(export_file(folder, 'meshes', home, 'skeleton.nif')), [])
    fnv = _Authored(export_file(folder, 'meshes', rec['Model.MODL'].lower()), export_file(folder, 'meshes', home, 'mtidle.kf'))
    skeleton = Archives(FALLOUT4_DIR / 'Data', CF.ANIMATIONS).read(actor.skeleton)
    ours, clip, off = Ours(skeleton, []), OurClip(raw), []
    for frame in (0, fnv.count // 3):
        a, b = theirs.frames(fnv, frame), ours.frames(clip, frame)
        spans = [(a[end][3, :3] - a[bone][3, :3], b[parts.bones[end]][3, :3] - b[parts.bones[bone]][3, :3])
                 for bone, end in parts.ends.items()]
        off += [np.degrees(np.arccos(np.clip(u @ v / np.linalg.norm(u) / np.linalg.norm(v), -1, 1))) for u, v in spans]
    assert np.mean(off) < limit
    rest, first = CF.fo4_skeleton(skeleton)[0], ours.frames(clip, 0)
    toes = [parts.bones[toe] for toe in S.TOES if toe in parts.bones]
    assert all(abs(first[toe][3, 2] - CF.joint(rest, toe)[2]) < 2.0 for toe in toes)


def test_a_deathclaws_forever_idle_is_held_in_its_clip(tmp_path):
    """Its graph loops no idle out of combat: the clip itself lasts a minute."""
    rec, raw = _made('FalloutNV.esm', 'DCageIdle', tmp_path)
    assert S.stand_in(rec).events == ('dyn_Activation',) * 2
    assert parse_fo4_animation(raw).duration >= HOLD_SECONDS


def test_a_clip_keeps_fnvs_length_and_its_actors_travel(tmp_path):
    """The deathclaw's way out of its cage lasts as long as FNV's and moves it by root motion."""
    rec, raw = _made('FalloutNV.esm', 'DCageExit', tmp_path)
    source = decoded(str(export_file(EXPORTS / 'FalloutNV.esm', 'meshes', rec['Model.MODL'].lower())))[0]
    assert loop_section(source.text_keys, float(source.duration)) == (0.0, float(source.duration))
    clip = OurClip(raw)
    assert abs(clip.duration - float(source.duration)) < 0.05 and np.linalg.norm(clip.motion[-1][:2]) > 100
