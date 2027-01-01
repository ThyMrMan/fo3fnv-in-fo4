"""Broken Steel's Liberty Prime markers and scripted idles: FO4's Prime on FO3's clips.

See: docs/fork/fo4_pipeline.md#creature-furniture
"""

import struct
from collections import Counter, defaultdict
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from asset_convert.havok.clip_retarget import Skeleton
from external.pynifly_hkx.anim_fo4 import parse_fo4_animation
from fo4_import.base.ba2 import Archives
from fo4_import.base.install import FALLOUT4_DIR
from fo4_import.havok import anim_offsets
from fo4_import.havok.gun_clips import subgraph_entries
from fo4_import.havok.human_clip import HOLD_SECONDS, rooted, sounds_of
from fo4_import.havok.kf_cache import decoded
from fo4_import.pipeline.export_index import export_file
from fo4_import.spike import creature_furniture as CF
from fo4_import.spike import furniture as F
from fo4_import.spike.furniture_poses import FurniturePoses
from fo4_import.spike.idles import Idles
from fo4_import.spike.stand_ins import CREATURES
from record_convert.base.plugin_reader import first_sub, subrecords

EXPORT = Path(__file__).resolve().parents[1] / 'export' / 'BrokenSteel.esm'
FO4_ESM = FALLOUT4_DIR / 'Data' / 'Fallout4.esm'
needs_data = pytest.mark.skipif(not (EXPORT / 'IDLE.txt').exists() or not FO4_ESM.exists(),
                                reason='needs the BrokenSteel export and Fallout4.esm')
#: The marker Prime climbs down the cliff on, and the one no idle names.
CLIMB, HOOK_PUNCH = 0x01002E43, 0x01002E4B
#: The idles his script plays (PlayIdle): the hook punch, the scan and the brace (looped forever in FNV).
PUNCH_IDLE, SCAN_IDLE, BRACE_IDLE = 0x01002E4A, 0x01005324, 0x01002292
EDID = 'FNV_AnimFurnDLC03LibertyPrimeClimbDown2of2'
PRIME = CREATURES['creatures\\libertyprime']


@pytest.fixture(scope='module')
def poses():
    """Broken Steel's furniture poses on a builder stub."""
    records = defaultdict(list)
    writer = SimpleNamespace(derive_formid=lambda site, key: 0x01000000 | hash((site, key)) & 0xFFFFFF,
                             add_record=lambda sig, rec: records[sig].append(rec), records=records)
    sounds = SimpleNamespace(named=lambda edid: f'SoundPlay.FNV_{edid}')
    builder = SimpleNamespace(writer=writer, keywords={}, built=None, fo4=FO4_ESM.read_bytes(), counts=Counter(),
                              enter_motions={}, creatures=SimpleNamespace(sounds=sounds))
    builder.idles = Idles(builder, EXPORT)
    return FurniturePoses(builder, EXPORT)


def test_each_line_of_a_sound_key_is_a_sound():
    """Prime's clips name two sounds in one key."""
    keys = [(0.5, 'Sound: A\r\nSound: B'), (1.0, 'Enum: CameraShake 0.5'), (2.0, 'sound: C\r\n'),
            (3.0, 'Enum: StopSounds SoundNode')]
    assert sounds_of(keys) == [(0.5, 'A'), (0.5, 'B'), (2.0, 'C'), (3.0, None)]


@needs_data
def test_a_prime_marker_is_laid_out_as_vanillas_single_play_furniture(poses):
    """Its own keyword between LibertyPrimeStepUp's, at FNV's marker, entered with the weapon drawn; a marker no idle
    names has none."""
    assert poses.special(None, CLIMB) == EDID and poses.special(None, HOOK_PUNCH) is None
    words = {word: i for i, word in enumerate((*F.CREATURE_KEYWORDS, EDID), 1)}
    made = F.furniture(1, {'EditorID': 'M', 'FormID': f'{CLIMB:08X}', 'MNAM.Flags': '1'}, '', (0,) * 6,
                       [(0.0, 0.0, 0.0, 0.0, F.SPECIAL)], words, (), {}, b'', poses)[24:]
    assert struct.unpack('<4I', first_sub(made, b'KWDA')) == (1, 5, 3, 4)
    assert struct.unpack('<I', first_sub(made, b'MNAM'))[0] == 0x40800001
    assert first_sub(made, b'SNAM') == struct.pack('<4fIB3x', 0.0, 0.0, 0.0, 0.0, 0, 0xFF)


@needs_data
def test_the_race_maps_the_keyword_to_the_clip_on_primes_race(poses, tmp_path):
    """One additive race on LibertyPrimeRace, its entry laid out as vanilla's; the clip and its file list written."""
    poses.special(None, CLIMB)
    poses.creatures.write(tmp_path)
    (race,) = poses.builder.writer.records['RACE']
    subs = list(subrecords(race[24:]))
    entry = next(e for e in subgraph_entries(subs) if e['target'] == [poses.builder.keywords[EDID]])
    assert [b for s, b in subs if s == b'SADD'] == [struct.pack('<I', PRIME.race)]
    assert (entry['graph'], entry['flags'], entry['actor']) == (CF.GRAPH, CF.ENTRY, [])
    clip = tmp_path / 'Meshes' / entry['paths'][0] / CF.CLIP
    anim = parse_fo4_animation(clip.read_bytes())
    assert anim.num_frames == 390 and any(a.text == 'SoundPlay.FNV_NPCRobotLibertyPrimeFootFarR' for a in anim.annotations)
    listed = [p.read_text().splitlines() for p in (tmp_path / 'Meshes' / 'AnimTextData' / 'AnimationFileData').iterdir()]
    assert [f'{entry["paths"][0]}\\{CF.CLIP}'] in [lines[4:] for lines in listed]


@needs_data
def test_primes_feet_stay_where_fnvs_are_and_its_pistons_meet():
    """On the cliff, each ankle is FNV's, lowered by the ankles' rest difference, and each rod points at its partner."""
    fo4, _ = CF.fo4_skeleton(Archives(FALLOUT4_DIR / 'Data', CF.ANIMATIONS).read(PRIME.skeleton))
    fnv = Skeleton.from_nif(str(export_file(EXPORT, 'meshes', 'creatures\\libertyprime', 'skeleton.nif')))
    clip = decoded(str(EXPORT / 'meshes/creatures/libertyprime/idleanims/dlc03libertyprimeclimbdown2of2.kf'))[0]
    moved = CF.moved_clip(clip, PRIME, fo4, fnv, None)
    world = fo4.fk(CF.posed(moved, fo4, 195))
    theirs = fnv.fk(_fnv_pose(clip, fnv, 195))
    drop = fnv.world[fnv.index['Bip01 L Foot']][3, 2] - fo4.world[fo4.index['LLeg_Ankle']][3, 2]
    for side in 'LR':
        off = world[fo4.index[f'{side}Leg_Ankle']][3, :3] - theirs[fnv.index[f'Bip01 {side} Foot']][3, :3]
        assert np.allclose(off, (0.0, 0.0, -drop), atol=0.1)
    for a, b in PRIME.joints.rods:
        i, k = fo4.index[a], fo4.index[b]
        rest = (fo4.world[k][3, :3] - fo4.world[i][3, :3]) @ np.linalg.inv(fo4.world[i][:3, :3])
        now = (world[k][3, :3] - world[i][3, :3]) @ np.linalg.inv(world[i][:3, :3])
        assert rest @ now / np.linalg.norm(rest) / np.linalg.norm(now) > 0.9999


@needs_data
def test_a_scripted_idle_plays_on_primes_graph_moving_the_actor(poses, tmp_path):
    """FO4's event and clip path; FNV's Bip01 travel is the actor's, so the planted feet stay where FNV's are."""
    record, clip = _built(poses, PUNCH_IDLE, tmp_path)
    assert (first_sub(record, b'DNAM'), first_sub(record, b'ENAM')) == (PRIME.graph.encode() + b'\0', b'dyn_Activation\0')
    samples = anim_offsets.motion(clip.read_bytes()).samples
    assert len(samples) == 81 and np.allclose(samples[-1][:2], (-46.5, 624.0), atol=0.1)
    fo4, _ = CF.fo4_skeleton(Archives(FALLOUT4_DIR / 'Data', CF.ANIMATIONS).read(PRIME.skeleton))
    fnv = Skeleton.from_nif(str(export_file(EXPORT, 'meshes', 'creatures\\libertyprime', 'skeleton.nif')))
    punch, _ = rooted(decoded(str(EXPORT / 'meshes/creatures/libertyprime/idleanims/dlc03libertyprimehookpunch.kf'))[0])
    moved, ankle = CF.moved_clip(punch, PRIME, fo4, fnv, None), fo4.index['RLeg_Ankle']
    at = [fo4.fk(CF.posed(moved, fo4, f))[ankle][3, :2] + samples[f][:2] for f in (36, 60)]
    assert np.allclose(*at, atol=0.5)


@needs_data
def test_the_scan_shows_fo4s_own_scan_grid(poses, tmp_path):
    """Vanilla's object, hung from the head as FNV's scan fan is."""
    _, clip = _built(poses, SCAN_IDLE, tmp_path)
    events = [a.text for a in parse_fo4_animation(clip.read_bytes()).annotations if 'AnimObj' in a.text]
    assert events == ['AnimObjLoad.LibertyPrimeAnimObject', 'AnimObjDraw.LibertyPrimeAnimObject', 'AnimObjUnequip']


@needs_data
def test_an_idle_looped_forever_on_a_graph_without_a_loop_is_held_in_its_clip(poses, tmp_path):
    """The brace writes no loop counts; its clip holds it a minute."""
    record, clip = _built(poses, BRACE_IDLE, tmp_path)
    assert first_sub(record, b'ENAM') == b'dyn_Activation\0' and first_sub(record, b'DATA')[:3] == b'\x00\x00\x01'
    assert parse_fo4_animation(clip.read_bytes()).duration >= HOLD_SECONDS


def _built(poses, fnv: int, out: Path) -> tuple:
    """(IDLE subrecords, clip written under `out`) of FNV idle `fnv` of `poses`' build."""
    idles, writer = poses.builder.idles, poses.builder.writer
    poses.builder.fnv_id = lambda fid: fid
    poses.builder.ids, poses.builder.script_vars = SimpleNamespace(is_own=lambda fid: False), {}
    assert idles.idle(fnv) == fnv
    idles.used = {fnv: fnv}
    idles.write(out)
    record = writer.records['IDLE'][-1][24:]
    return record, out / 'Meshes' / first_sub(record, b'GNAM').rstrip(b'\0').decode()


def _fnv_pose(clip, fnv: Skeleton, frame: int) -> np.ndarray:
    """`fnv`'s local matrices at `frame` of `clip`, its root unmoved."""
    tracks = [t for t in clip.tracks if t.bone in fnv.index and t.rotations is not None]
    local = CF.posed(SimpleNamespace(tracks=tracks), fnv, frame)
    local[[i for i, p in enumerate(fnv.parents) if p < 0]] = np.eye(4)
    return local
