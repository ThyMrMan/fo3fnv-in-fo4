"""FNV's crucifix, bars and special idles as own FO4 furniture poses: FNV's marker, the subgraph race, the converted clips.

See: docs/fork/fo4_pipeline.md#crucifix
See: docs/fork/fo4_pipeline.md#bar-lean
See: docs/fork/fo4_pipeline.md#special-idles
"""

import collections
import math
import struct
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from external.pynifly_hkx.anim_fo4 import parse_fo4_animation
from fo4_import.app.furniture.session import Session
from fo4_import.app.furniture.spots import HELD as HELD_CLIP
from fo4_import.app.furniture.spots import Shop
from fo4_import.app.hold.figure import Trials
from fo4_import.base.install import FALLOUT4_DIR
from fo4_import.havok.gun_clips import HUMAN_SUBGRAPHS, subgraph_entries
from fo4_import.havok.anim_text import dynamic_idles
from fo4_import.havok.human_clip import COM, ENTER, EXIT, HELD, HumanClips, piece_ends
from fo4_import.pipeline.export_index import export_records
from fo4_import.spike import furniture as F
from fo4_import.spike import furniture_poses as P
from fo4_import.spike.idle_markers import pack_released
from fo4_import.spike.idles import Idles
from record_convert.base.plugin_reader import subrecords, walk

EXPORT = Path(__file__).resolve().parents[1] / 'export' / 'FalloutNV.esm'
FO4_ESM = FALLOUT4_DIR / 'Data' / 'Fallout4.esm'
needs_data = pytest.mark.skipif(not (EXPORT / 'IDLE.txt').exists() or not FO4_ESM.exists(),
                                reason='needs the FalloutNV.esm export and Fallout4.esm')
#: FNV's crucifix clips: (pose clip, FNV length in seconds).
LENGTHS = {'EnterFromStand.hkx': 2.0, 'PoseA_Idle1.hkx': 14.0, 'ExitToStand.hkx': 2.6667}


class _Writer:
    """The writer calls FurniturePoses makes: hashed ids, records kept by signature."""

    def __init__(self):
        """No records yet."""
        self.records = collections.defaultdict(list)

    def derive_formid(self, site: str, key: str) -> int:
        """A stable id per (site, key)."""
        return 0x01000000 | hash((site, key)) & 0xFFFFFF

    def add_record(self, sig: str, record: bytes) -> None:
        """Keep `record`."""
        self.records[sig].append(record)


def _builder(fo4: bytes = b'', motions: dict = None) -> SimpleNamespace:
    """A builder stub with what FurniturePoses reads."""
    sounds = SimpleNamespace(named=lambda edid: f'SoundPlay.FNV_{edid}')
    return SimpleNamespace(writer=_Writer(), keywords={}, built=None, fo4=fo4, counts=collections.Counter(),
                           enter_motions=motions or {}, idles=SimpleNamespace(clips=None),
                           creatures=SimpleNamespace(sounds=sounds))


def test_the_crucifix_takes_its_own_pose_keyword_when_it_has_one():
    """Slot 10 with an own pose: that keyword alone, at FNV's marker; without one, the prisoner floor sit."""
    poses = SimpleNamespace(keyword=lambda slot, fid: 'FNV_AnimFurnNVCrucified' if slot == F.CRUCIFIED else None,
                            eats=lambda edid: False, motion=lambda edid: None)
    still = {F.CRUCIFIED: (0.0, 0.0, 0.0)}
    seats, words, marker = F.slot_seats([(0.0, 0.0, 0.0, 0.0, F.CRUCIFIED)], 1, still, poses)
    assert words == ('FNV_AnimFurnNVCrucified',) and marker == F.SLOT_SEATS[F.CRUCIFIED][1]
    assert [s[:4] for s in seats] == [(0.0, 0.0, 0.0, 0.0)]
    assert F.slot_seats([(0.0, 0.0, 0.0, 0.0, F.CRUCIFIED)], 1, still)[1] == ('AnimFurnPrisonerFloorSit',)


def test_a_pose_without_its_clips_falls_back(tmp_path):
    """No FNV clips (or no enter motion): no keyword, so the vanilla stand-in stays, and nothing is written."""
    poses = P.FurniturePoses(_builder(motions={F.CRUCIFIED: (3.6, 59.4, math.pi)}), tmp_path / 'FalloutNV.esm')
    assert poses.keyword(F.CRUCIFIED) is None and poses.keyword(F.SIT_STOOL) is None
    poses.write(tmp_path)
    assert not poses.builder.writer.records


@needs_data
def test_the_crucifix_race_entry_is_laid_out_as_vanillas_prisoner_sit(tmp_path):
    """The keyword (TNAM 0, as AnimFurnPrisonerFloorSit), and one additive race on HumanRaceSubGraphData whose
    entry names vanilla's prisoner-sit graph and flags, the pose's folder and keyword; the clips are written."""
    fo4 = FO4_ESM.read_bytes()
    builder = _builder(fo4, {F.CRUCIFIED: F.enter_motion(str(EXPORT / 'meshes' / F.ENTER_ANIMS[F.CRUCIFIED]))})
    poses = P.FurniturePoses(builder, EXPORT)
    edid = poses.keyword(F.CRUCIFIED)
    assert edid == 'FNV_AnimFurnNVCrucified' and builder.keywords[edid]
    poses.write(tmp_path)
    keyword = builder.keywords[edid]
    (kywd,), (race,) = builder.writer.records['KYWD'], builder.writer.records['RACE']
    assert dict(subrecords(kywd[24:]))[b'TNAM'] == bytes(4)
    subs = list(subrecords(race[24:]))
    assert [struct.unpack('<I', b)[0] for s, b in subs if s == b'SADD'] == [HUMAN_SUBGRAPHS]
    human = next(list(subrecords(r.body)) for r, _ in walk(fo4, b'RACE') if r.form_id == HUMAN_SUBGRAPHS)
    prisoner = next(e for e in subgraph_entries(human) if e['paths'][0].endswith('PrisonerSitOnFloor'))
    (entry,) = subgraph_entries(subs)
    folder = 'Actors' + chr(92) + 'Character' + chr(92) + 'Animations' + chr(92) + 'FalloutNV' + chr(92) + \
        'Furniture' + chr(92) + 'NVCrucified'
    assert (entry['graph'], entry['flags'], entry['actor']) == (prisoner['graph'], prisoner['flags'], [])
    assert (entry['paths'], entry['target']) == ([folder], [keyword])
    assert all((tmp_path / 'Meshes' / folder / clip).is_file() for clip in LENGTHS)
    (listed,) = (tmp_path / P.ANIM_TEXT / 'AnimationFileData').iterdir()
    lines = listed.read_text().splitlines()
    assert lines[:2] == ['3', '1'] and lines[2:4] == [listed.stem, '4'] and lines[4] == P.DIALOGUE_GRAPH
    assert set(lines[5:]) == {folder + chr(92) + clip for clip in LENGTHS}


@needs_data
def test_the_crucified_hang_on_the_cross_ahead_of_fnvs_marker(tmp_path):
    """Read back, each clip keeps FNV's length on FO4's 95 bones. The held pose hangs COM about 180 up on the
    cross, 59.4 ahead of the marker where FNV stands the actor, turned half round from FO4's rest COM within FNV's
    2 degree twist (back to the cross), and plays FNV's moan; the exit ends standing."""
    clips = HumanClips(EXPORT / 'meshes')
    com, (w, x, y, z) = clips.fo4.names.index(COM), clips.pose[COM][1]
    back = np.array((-z, -y, x, w))
    read = {}
    for clip, source in P.POSES[F.CRUCIFIED][1].items():
        clips.write_pose(source, tmp_path / clip, lambda edid: f'SoundPlay.FNV_{edid}')
        read[clip] = parse_fo4_animation((tmp_path / clip).read_bytes())
        assert read[clip].num_tracks == 95 and math.isclose(read[clip].duration, LENGTHS[clip], abs_tol=1e-3)
    for clip in ('EnterFromStand.hkx', 'PoseA_Idle1.hkx'):
        track = read[clip].tracks[com]
        for t, r in zip(track.translations, track.rotations):
            assert math.hypot(t[0] - 3.6, t[1] - 59.4) < 1.5 and 175 < t[2] < 185
            q = np.array((r[3], *r[:3]))
            assert abs(np.dot(q, back)) > math.cos(math.radians(6) / 2)
    assert [(round(a.time, 2), a.text) for a in read['PoseA_Idle1.hkx'].annotations] == \
        [(0.33, 'SoundPlay.FNV_NPCIdleCrucifiedVox')]
    assert 60 < read['ExitToStand.hkx'].tracks[com].translations[-1][2] < 72


#: FNV's bar furniture, and how close our hand bones come to FNV's at the lean, in units.
BAR_KEEP, COUNTER_LEAN, CLOSE = 0x000B24DB, 0x00064E85, 1.0


def _bar() -> tuple:
    """(the builder stub with FNV's idles, its poses)."""
    builder = _builder(FO4_ESM.read_bytes())
    builder.idles = Idles(builder, EXPORT)
    return builder, P.FurniturePoses(builder, EXPORT)


def test_standing_furniture_trades_only_its_animation_keyword():
    """An own pose takes the AnimFurn keyword's place; without one the vanilla words stay."""
    marks = [(0.0, 0.0, 0.0, 0.0, F.SPECIAL)]
    words = F.standing(marks, ('BarKeeping',), 'FNV_AnimFurnBarKeeping')
    assert words == tuple('FNV_AnimFurnBarKeeping' if w == 'AnimFurnBartender' else w
                          for w in F.IDLE_KEYWORDS['BarKeeping'])
    assert F.standing(marks, ('BarKeeping',)) == F.IDLE_KEYWORDS['BarKeeping']
    assert F.standing(marks, ('Unknown',), None) == ()
    assert F.standing(marks, (), 'FNV_Own') == ('FurnitureScaleActorToOne', 'FNV_Own', 'FurnitureSpecial')


def test_a_released_marker_trades_its_keyword():
    """pack_released swaps one KWDA keyword and keeps the rest."""
    body = b'KWDA' + struct.pack('<H3I', 12, 1, 2, 3) + b'MNAM' + struct.pack('<HI', 4, 0)
    template = SimpleNamespace(body=body, form_version=131, flags=0)
    subs = dict(subrecords(pack_released(0x900, 'Bar', template, (2, 9))[24:]))
    assert subs[b'KWDA'] == struct.pack('<3I', 1, 9, 3)


def test_only_clips_idle_records_name_are_dynamic():
    """Flavors and talking are dynamic idles; enter, hold and exit are not."""
    names = {n: 'Furniture' + chr(92) + n for n in ('EnterFromStand', 'PoseA_Idle1', 'PoseA_IdleFlavor1', 'PoseA_Talk_L1')}
    assert dynamic_idles(names).decode().splitlines()[1:] == [names['PoseA_IdleFlavor1'], names['PoseA_Talk_L1']]


def test_a_clips_pieces_split_at_its_loop():
    """Enter to StartLoop, held to EndLoop, exit to the end."""
    keys = [(0.0, 'start'), (2.0, 'StartLoop'), (5.0, 'EndLoop'), (6.0, 'end')]
    assert [piece_ends(keys, 6.0, p) for p in (ENTER, HELD, EXIT)] == [(0.0, 2.0), (2.0, 5.0), (5.0, 6.0)]


@needs_data
def test_bars_play_fnvs_lean_with_the_flavors_fnv_allows():
    """The bar's enter, hold and exit are pieces of one FNV idle; the counter takes fewer flavors than the bar."""
    _, poses = _bar()
    bar, counter = (poses.used[poses.special('BarKeeping', fid)].clips for fid in (BAR_KEEP, COUNTER_LEAN))
    assert {bar[c].piece for c in P.PIECES} == {ENTER, HELD, EXIT} and len({bar[c].kf for c in P.PIECES}) == 1
    flavors = [{c.kf for name, c in clips.items() if 'Flavor' in name} for clips in (bar, counter)]
    assert len(flavors[0]) == 3 and len(flavors[1]) == 1 and flavors[1] < flavors[0]
    assert poses.special('PushUps', BAR_KEEP) is None


def _special(edid: str) -> dict:
    """The clips of New Vegas furniture `edid`'s pose; {} without one."""
    _, poses = _bar()
    fid = next(int(r['FormID'], 16) for r in export_records(EXPORT, 'FURN') if r['EditorID'] == edid)
    word = poses.special(None, fid)
    return poses.used[word].clips if word else {}


ANCHORAGE = EXPORT.with_name('Anchorage.esm')
#: Anchorage's picture marker and the soldiers posing on it: (FNV NPC, the idle FNV gives it alone).
PICTURE, SOLDIERS = 0x0100C355, ((0x0100C187, '1HPistol'), (0x0100C1C6, '2HH'), (0x0100C1C7, '2HL'))


@pytest.mark.skipif(not (ANCHORAGE / 'IDLE.txt').exists() or not FO4_ESM.exists(), reason='needs the Anchorage export')
def test_a_pose_of_one_actors_asks_for_its_keyword_and_the_furnitures(tmp_path):
    """Each soldier carries the keyword of its own pose, whose race entry wants it and the marker's keyword; asked
    before the marker is written. Another actor carries none.
    See: docs/fork/fo4_pipeline.md#actor-poses
    """
    builder = _builder(FO4_ESM.read_bytes())
    builder.idles = Idles(builder, ANCHORAGE)
    poses = P.FurniturePoses(builder, ANCHORAGE)
    held = {fnv: poses.actor_words(fnv) for fnv, _ in SOLDIERS}
    marker = poses.special(None, PICTURE)
    assert [len(words) for words in held.values()] == [1, 1, 1] and poses.actor_words(0x0100C166) == []
    poses.write_clip = lambda source, out: None
    poses.write(tmp_path)
    (race,) = builder.writer.records['RACE']
    entries = {tuple(e['actor']): e for e in subgraph_entries(list(subrecords(race[24:]))) if e['actor']}
    for fnv, idle in SOLDIERS:
        entry = entries[tuple(held[fnv])]
        assert entry['target'] == [builder.keywords[marker]] and entry['paths'][0].endswith(f'_DLCAnch{idle}Pose')
    assert len(entries) == 3 and len(builder.writer.records['KYWD']) == len(poses.used)


#: FNV's SmokerFaction, and its wall-lean flavor that only its members play.
SMOKERS, SMOKING_CLIP = 0x711A4, 'smokingstanding.kf'


@needs_data
def test_a_smoker_leans_on_a_wall_with_the_smoke_the_others_lack(tmp_path):
    """A member of SmokerFaction carries one keyword, asked before any wall lean is written; its pose's entry wants
    it and the wall lean's keyword, and adds WallLeanSmoking to the wall lean's flavors. Others carry none.
    See: docs/fork/fo4_pipeline.md#smokers
    """
    builder = _builder(FO4_ESM.read_bytes(), F.enter_motions(EXPORT / 'meshes'))
    builder.idles = Idles(builder, EXPORT)
    poses = P.FurniturePoses(builder, EXPORT)
    words = poses.actor_words(1, frozenset({SMOKERS}))
    assert len(words) == 1 and poses.actor_words(2, frozenset({0x1234})) == []
    smoker = next(edid for edid, fid in builder.keywords.items() if fid == words[0])
    (lean,) = poses.targets[smoker]
    flavors = lambda edid: [c.kf.split(chr(92))[-1] for n, c in poses.used[edid].clips.items() if 'Flavor' in n]
    assert SMOKING_CLIP in flavors(smoker) and SMOKING_CLIP not in flavors(lean)
    assert set(flavors(lean)) < set(flavors(smoker))
    poses.write_clip = lambda source, out: None
    poses.write(tmp_path)
    (race,) = builder.writer.records['RACE']
    (entry,) = [e for e in subgraph_entries(list(subrecords(race[24:]))) if e['actor'] == words]
    assert entry['target'] == [builder.keywords[lean]]


@needs_data
def test_special_idle_furniture_plays_what_fnv_plays_there():
    """The fire: one idle in pieces, two more as flavors. The workbench: the first group naming it. A dealer, named
    through a form list. The ledge has no idle."""
    fire = _special('WarmUpNearFire')
    assert {fire[c].kf.split(chr(92))[-1] for c in P.PIECES} == {'ms09specialidle_warmingup01.kf'}
    assert sum('Flavor' in name for name in fire) == 2 and not any(c.moves for c in fire.values())
    assert 'leanonrail' in _special('WorkBenchMarker')[P.HOLD_CLIP].kf
    assert 'blackjack' in _special('TopsDealerMarker01')[P.HOLD_CLIP].kf
    assert _special('DLCPittSitOnLedgeMarker') == {}


@needs_data
def test_a_held_idles_props_stay_when_it_loops_and_come_each_time_when_not():
    """The microscope's beaker stays from enter to exit and its flavors give it back; the floor work's one idle has
    no loop section, so it shows its wrench itself."""
    looping, whole = _special('Microscope01'), _special('FloorWorkMarker')
    held = looping[P.HOLD_CLIP].idle
    assert looping[P.ENTER_CLIP].idle == held and looping[P.FLAVOR.format(1)].beside == held
    assert whole[P.HOLD_CLIP].piece is None and whole[P.HOLD_CLIP].idle and not whole[P.ENTER_CLIP].idle
    assert not whole[P.FLAVOR.format(1)].beside


@needs_data
def test_bar_keeping_hands_are_where_fnvs_are(tmp_path):
    """Every frame of the held lean has both hand bones within CLOSE of FNV's (they rested 3 to 5 units higher)."""
    session = Session(Shop(EXPORT, tmp_path), Trials(tmp_path, ()))
    spot = next(s for k, s in session.shop.spots.items() if 'BarKeep#' in k)
    session.pick(spot)
    for frame in range(0, session.count(HELD_CLIP), 15):
        mine, own = session.frames(HELD_CLIP, frame)
        for ours, theirs in (('LArm_Hand', 'Bip01 L Hand'), ('RArm_Hand', 'Bip01 R Hand')):
            assert np.linalg.norm(mine[ours][3, :3] - own[theirs][3, :3]) < CLOSE
