"""FNV furniture as FO4 FURN: standing furniture, stools and side-entry chairs.

See: docs/fork/fo4_spikes.md#spike-2-furniture
"""

import collections
import math
import struct
from types import SimpleNamespace

import numpy as np

from asset_convert.havok.kf_decode import BoneTrack, DecodedClip
from fo4_import.spike import furniture as F
from record_convert.base.plugin_reader import subrecords


def _furn(marks: list, idles: tuple = (), motions: dict = None) -> dict:
    """Subrecords of furniture() for `marks` with marker 0 active."""
    record = F.furniture(1, {'EditorID': 'T', 'MNAM.Flags': '1'}, 'm.nif', (-20, -20, 0, 20, 20, 40), marks,
                         collections.defaultdict(int), idles, motions)
    return dict(subrecords(record[24:]))


def test_bar_and_wall_markers_take_vanilla_standing_keywords():
    """Trudy's BarKeep (slot 22, idle BarKeeping) tends bar, Joe's WallMarker (slot 19) leans; a special idle FO4
    lacks (CookingStove) keeps a marker without keywords; a seat is not standing furniture."""
    assert F.standing([(0, 0, 0, 0, F.SPECIAL)], ('BarKeeping',)) == F.IDLE_KEYWORDS['BarKeeping']
    assert F.standing([(0, 0, 0, 0, F.WALL_LEAN)], ()) == F.SLOT_KEYWORDS[F.WALL_LEAN]
    assert F.standing([(0, 0, 0, 0, F.WALL_LEAN)], (), 'FNV_Own') == ('FNV_Own', *F.SLOT_KEYWORDS[F.WALL_LEAN][1:])
    assert F.standing([(0, 0, 0, 0, F.SPECIAL)], ('CookingStove',)) == ()
    assert F.standing([(0, 0, 0, 0, F.SIT_FRONT)], ()) is None


def test_scripted_furniture_keeps_its_script():
    """Nero's couch adds Big Sal's force greet when sat on: its VMAD comes right after the EDID, as vanilla's does."""
    record = F.furniture(1, {'EditorID': 'T', 'MNAM.Flags': '1'}, 'm.nif', (-20, -20, 0, 20, 20, 40),
                         [(0.0, 0.0, 0.0, 0.0, F.SPECIAL)], collections.defaultdict(int), vmad=b'script')
    assert [tag for tag, _ in subrecords(record[24:])][:3] == [b'EDID', b'VMAD', b'OBND']
    assert b'VMAD' not in _furn([(0.0, 0.0, 0.0, 0.0, F.SPECIAL)])


def test_a_chair_allows_eating_as_vanillas_npc_chairs():
    """A chair (slot 11) takes the seat keywords and AnimFurnAllowEating, so an Eat eats in it.
    See: docs/fork/fo4_pipeline.md#seat-packages
    """
    ids = {name: i + 1 for i, name in enumerate(F.CHAIR_KEYWORDS)}
    record = F.furniture(1, {'EditorID': 'T', 'MNAM.Flags': '1'}, 'm.nif', (-20, -20, 0, 20, 20, 40),
                         [(0.0, 0.0, 0.0, 0.0, F.SIT_FRONT)], collections.defaultdict(int, ids))
    kwda = dict(subrecords(record[24:]))[b'KWDA']
    assert struct.unpack(f'<{len(kwda) // 4}I', kwda) == tuple(ids.values())


def test_standing_furniture_keeps_fnv_marker_as_vanilla_lays_it_out():
    """FNV's marker as is, any side, MNAM sit | 1 (as NPCBartender)."""
    subs = _furn([(0.0, 0.0, 0.0, 0.0, F.SPECIAL)], ('BarKeeping',))
    assert struct.unpack('<I', subs[b'MNAM'])[0] == F.SIT | 1
    assert struct.unpack('<4fIB3x', subs[b'SNAM']) == (0.0, 0.0, 0.0, 0.0, 0, F.ANY_ENTRY)


def test_furniture_idles_name_the_furniture_their_condition_tests():
    """An IDLE whose IsCurrentFurnitureObj names a FURN is listed under that FURN."""
    raw = struct.pack('<B3xfIIIII', 0, 1.0, 163, 0x000B24DB, 0, 0, 0).hex()
    idles = [{'EditorID': 'BarKeeping', 'ConditionCount': '1', 'Condition[0].Raw': raw}]
    assert F.furniture_idles(idles) == {'000B24DB': ('BarKeeping',)}


def test_stool_seat_is_where_the_enter_animation_leaves_the_actor():
    """A stool seats at its enter motion's end, with bar stool keywords."""
    seats, words, marker = F.slot_seats([(10.0, 0.0, 0.0, 0.0, F.SIT_STOOL)], 1, {F.SIT_STOOL: (0.0, 5.0, math.pi)})
    assert [tuple(round(v, 3) for v in s[:4]) + s[4:] for s in seats] == [(10.0, 5.0, 0.0, 3.142, F.ANY_ENTRY)]
    assert (words, marker) == F.SLOT_SEATS[F.SIT_STOOL]


#: FO3's chair enter motions (right, forward, turn): chair_forwardenter, chair_leftenter, chair_rightenter.
CHAIR = {F.SIT_FRONT: (0.0, 55.4, math.pi), F.SIT_LEFT: (0.0, 50.7, 3 * math.pi / 2),
         F.SIT_RIGHT: (0.0, 50.7, math.pi / 2), F.SIT_BACK: (0.0, 54.7, 0.0)}


def _spots(seats: list) -> list:
    """(x, y, heading in whole degrees, entry byte) of `seats`, rounded."""
    return [(round(x, 1), round(y, 1), round(math.degrees(h)) % 360, e) for x, y, _, h, e in seats]


def test_lone_front_seat_is_also_left_from_both_sides():
    """A lone front seat gets vanilla's usual 0xFD; a couch keeps 0xF1."""
    front = lambda x: (x, 55.4, 0.0, math.pi, F.SIT_FRONT)
    assert _spots(F.seats([front(0.0)], 1, CHAIR)) == [(0.0, 0.0, 0.0, 0xFD)]
    assert [s[4] for s in F.seats([front(-20.0), front(20.0)], 3, CHAIR)] == [0xF1, 0xF1]


def test_school_desk_seats_where_the_side_enter_animation_lands():
    """VaultSchoolDesk01's right marker seats mid-desk, not in its top.
    See: docs/fork/fo4_spikes.md#seat-landing
    """
    marks = [(-51.3, -0.5, -33.9, 1.570, F.SIT_LEFT), (51.8, -0.5, -33.9, 4.712, F.SIT_RIGHT)]
    assert _spots(F.seats(marks, 2, CHAIR)) == [(1.1, -0.5, 0.0, F.UNUSED_ENTRY | F.RIGHT)]


def test_side_markers_join_the_front_seat_they_land_on():
    """Left, right and front markers landing together are one seat."""
    marks = [(-50.7, 0.0, 0.0, math.pi / 2, F.SIT_LEFT), (50.7, 0.0, 0.0, 3 * math.pi / 2, F.SIT_RIGHT),
             (0.0, 55.4, 0.0, math.pi, F.SIT_FRONT)]
    assert _spots(F.seats(marks, 3, CHAIR)) == [(0.0, 0.0, 0.0, F.UNUSED_ENTRY | F.LEFT | F.RIGHT)]


def test_bench_entered_from_both_ends_seats_two():
    """NavalBench01's end markers land 75 apart: two seats."""
    marks = [(-58.0, 89.7, 0.0, math.pi, F.SIT_LEFT), (-57.0, -86.7, 0.0, 0.0, F.SIT_RIGHT)]
    assert _spots(F.seats(marks, 3, CHAIR)) == [(-58.0, 39.0, 90, F.UNUSED_ENTRY | F.LEFT),
                                                (-57.0, -36.0, 90, F.UNUSED_ENTRY | F.RIGHT)]


def test_a_seat_entered_from_behind_faces_on():
    """Joshua's bench: the actor steps ahead over it and sits without turning.
    See: docs/fork/fo4_spikes.md#seat-landing
    """
    assert _spots(F.seats([(0.0, 0.0, 0.0, 0.0, F.SIT_BACK)], 1, CHAIR)) == [(0.0, 54.7, 0.0, F.UNUSED_ENTRY | F.REAR)]


def test_a_wall_lean_marker_moves_to_where_fnvs_enter_animation_ends():
    """The enter motion moves the marker 31.2 forward and turns it."""
    placed = F.entered([(0.0, 0.0, 0.0, 0.0, F.WALL_LEAN)], 1, (0.0, 31.2, math.pi))
    assert [tuple(round(v, 3) for v in p[:4]) for p in placed] == [(0.0, 31.2, 0.0, round(math.pi, 3))]


def test_floor_beds_take_vanilla_sides_from_where_the_marker_lies():
    """Left of the middle: Right; right of it: Left; middle: both (vanilla's ground beds). FNV's bare floor sleep,
    at heading 270, keeps its Left; other bits stay."""
    turn = math.pi / 2
    bed = [(-20.0, 0.0, -6.0, turn, F.UNUSED_ENTRY | F.LEFT), (20.0, -4.0, -6.0, turn, F.UNUSED_ENTRY | F.RIGHT),
           (1.0, 0.0, 0.0, turn + 3 * math.pi / 2, F.UNUSED_ENTRY | F.LEFT),
           (0.0, 36.0, 0.0, turn + 3 * math.pi / 2, F.UNUSED_ENTRY | F.LEFT)]
    out = F.floor_beds(bed)
    assert [e & (F.RIGHT | F.LEFT) for *_, e in out] == [F.RIGHT, F.LEFT, F.RIGHT | F.LEFT, F.LEFT]
    assert all(e & F.UNUSED_ENTRY == F.UNUSED_ENTRY for *_, e in out) and abs(out[0][3]) < 1e-9


def test_a_held_pose_without_bip01_leaves_the_actor_at_its_marker():
    """The crucifix pose moves only the body; the actor stays at its marker."""
    pose = BoneTrack('Bip01 NonAccum', np.array([(3.6, 59.4, 179.4)] * 2), np.array([(0.0, 0.0, 0.0, 1.0)] * 2))
    assert F.motion(DecodedClip('c', 1.0, 0, 1.0, np.arange(2), [pose])) == (0.0, 0.0, 0.0)


def test_an_enter_clips_travel_and_turn_move_its_marker():
    """Bip01's travel, and NonAccum's turn to the nearest quarter, clockwise."""
    yaw = np.array([0.0, math.pi / 4, math.pi / 2 + 0.1]) / 2
    turn = np.stack([np.cos(yaw), 0 * yaw, 0 * yaw, np.sin(yaw)], axis=1)
    tracks = [BoneTrack('Bip01', np.array([(1.0, 2.0, 0.0), (1.0, 5.0, 0.0), (4.0, 12.0, 0.0)])),
              BoneTrack('Bip01 NonAccum', np.zeros((3, 3)), turn)]
    assert F.motion(DecodedClip('c', 1.0, 0, 1.0, np.arange(3), tracks)) == (3.0, 10.0, 1.5 * math.pi)


def test_the_crucifix_is_a_restrained_sit_at_fnvs_marker():
    """Slot 10: a prisoner floor sit at FNV's marker, entered from every side."""
    seats, words, marker = F.slot_seats([(0.0, 0.0, 0.0, 0.0, F.CRUCIFIED)], 1, {F.CRUCIFIED: (0.0, 0.0, 0.0)})
    assert seats == [(0.0, 0.0, 0.0, 0.0, F.ANY_ENTRY)]
    assert (words, marker) == (('AnimFurnPrisonerFloorSit',), 'Markers' + chr(92) + 'MarkerPrisonerFloorSit.nif')
