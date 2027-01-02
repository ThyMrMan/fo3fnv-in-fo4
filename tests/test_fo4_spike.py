"""Spike 1b dialogue rules confirmed in game: Random piles, [Leave], walking away.

See: docs/fork/fo4_spikes.md#spike-1b
"""

import collections
import itertools
import math
import pickle
import struct
import wave
from collections import Counter
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from fo4_import.base.ba2 import Archives
from fo4_import.base import strings as ST
from fo4_import.base.install import FALLOUT4_DIR
from fo4_import.base.source_ids import SourceIds
from fo4_import.base.writer import FO4PluginWriter
from fo4_import.spike.creature_gear import CreatureGear
from fo4_import.spike.derived_stats import WeightSpeed
from fo4_import.havok import human_clip as HC
from fo4_import.nif import collision as CO
from fo4_import.nif import convert_static as CS
from fo4_import.nif import file as nf
from fo4_import.spike import conditions as CD
from fo4_import.spike import dialogue as D
from fo4_import.spike import globals as GL
from fo4_import.spike import equipment as E
from fo4_import.spike import factions as FA
from fo4_import.spike import gun_choice as GC
from fo4_import.spike import sounds as SO
from fo4_import.spike import quest_scope as QS
from fo4_import.spike import say_once as SO1
from fo4_import.base import vmad as VM
from tools.validate import fo4_audit as AU
from fo4_import.spike import replacements as RP
from fo4_import.spike import weapon_routes as WR
from fo4_import.spike import imods as I
from fo4_import.spike import imagespace as IM
from fo4_import.spike import lighting_template as LT
from fo4_import.spike import emittance as EM
from fo4_import.spike import weathers as WT
from fo4_import.spike import exterior as EX
from fo4_import.pipeline import work_cache as WC
from fo4_import.spike import land_layers as LL
from fo4_import.spike import locations as LO
from fo4_import.spike import holotapes as HT
from fo4_import.spike import interiors as IN
from fo4_import.spike import say_topics as SAY
from fo4_import.spike import navmesh as NM
from fo4_import.spike import actor_data as AD
from fo4_import.spike import idles as ID
from fo4_import.spike import packages as PK
from fo4_import.spike import acquire as AQ
from fo4_import.spike.greet_once import GreetOnce
from fo4_import.spike import readiness as RD
from fo4_import.spike import npcs as N
from fo4_import.spike import placement as PL
from fo4_import.spike import poses as P
from fo4_import.spike import records as R
from fo4_import.spike import script as SC
from fo4_import.spike.script_facts import facts
from fo4_import import helpers_plugin as HP
from fo4_import.spike import skeleton as S
from fo4_import.spike import voice as V
from fo4_import.spike.voice_types import with_voice
from fo4_import.spike import cell as CB
from fo4_import.spike import condition_forms as CF
from fo4_import.spike.cell import CellBuilder
from fo4_import import record_routes as RT
from tools.esm import fo4_record_census as C
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_subrecord
from record_convert.packages import scripts_falloutnv as SF


def _flags(value: int) -> dict:
    """An export INFO record with only DATA.Flags."""
    return {'DATA.Flags': str(value)}


def test_random_pile_gets_an_even_chain():
    """Three Random lines: the first two pass with 1/3 and 1/2, the last always."""
    pile = [(_flags(D.RANDOM), []), (_flags(D.RANDOM), []), (_flags(D.RANDOM | D.RANDOM_END), [])]
    extra = D.random_chain(pile)
    assert [g[0][0]['value'] for g in extra[:2]] == [100.0 / 3, 50.0]
    assert extra[2] == []


def test_random_pile_chains_each_condition_set_alone():
    """Sir/madame lines alternate in one pile; each set keeps a last line with no roll."""
    sir, madame = [[{'func': 'GetIsSex', 'p1': 0}]], [[{'func': 'GetIsSex', 'p1': 1}]]
    pile = [(_flags(D.RANDOM), sir), (_flags(D.RANDOM), madame), (_flags(D.RANDOM), sir),
            (_flags(D.RANDOM | D.RANDOM_END), madame)]
    extra = D.random_chain(pile)
    assert [g[0][0]['value'] for g in extra[:2]] == [50.0, 50.0]
    assert extra[2:] == [[], []]


def test_negate_or_group_becomes_and_of_negations():
    """NOT(a OR b) is NOT a AND NOT b; NOT(a AND b) is NOT a OR NOT b."""
    a = {'op_flags': 0x00, 'value': 1.0, 'func': 'GetIsID', 'p1': 1, 'p2': 0, 'run_on': 0, 'ref': 0}
    b = dict(a, func='GetInFaction', p1=2)
    spike = SimpleNamespace(report=[])
    assert D.Spike.negate(spike, [[a, b]], 'x') == [[dict(a, op_flags=0x20)], [dict(b, op_flags=0x20)]]
    assert D.Spike.negate(spike, [[a], [b]], 'x') == [[dict(a, op_flags=0x20), dict(b, op_flags=0x20)]]
    assert not spike.report


def test_menu_scene_ends_when_the_speaker_is_out_of_dialogue_range():
    """The Menu phase's completion condition is GetDistance(Player) > ACTV, run on the alias."""
    scene = R.pack_scen(0x01000800, 'Test', 0x01000801, 0, b'', 0x01000802)
    ctda = scene[scene.index(b'CTDA') + 6:][:32]
    op, value, func, p1, _, run_on, _, alias = struct.unpack('<B3xfH2xIIIIi', ctda)
    assert (op, value, func, p1, run_on, alias) == (R.OP_GREATER, R.DIALOGUE_DISTANCE, R.FUNC_GET_DISTANCE,
                                                    R.PLAYER, R.RUN_QUEST_ALIAS, 0)


def test_an_npc_chat_scene_runs_however_far_the_player_is():
    """An NPC-only scene (a listener) has no walked-off test.
    See: docs/fork/fo4_pipeline.md#npc-chat-distance
    """
    scene = R.pack_scen(0x01000800, 'Chat', 0x01000801, 0, [], 0, ('Phase0',), listener=1000)
    assert b'CTDA' not in scene


def test_a_chat_listener_is_required_only_where_it_speaks():
    """Butch's turn (the Listener says the line) needs him; Amata's turn, where he only listens, does not.
    See: docs/fork/fo4_pipeline.md#chat-listener-required
    """
    def listener_flags(speaker: int) -> int:
        """The LNAM of the Listener actor in a one-line chat scene said by `speaker`."""
        action = R.pack_dialogue_action(1, speaker, 0x01000802, listener=1000 if speaker == 0 else 0)
        scene = R.pack_scen(0x01000800, 'Chat', 0x01000801, 0, [action], 0, ('Phase0',), listener=1000)
        at = scene.index(struct.pack('<4sHi', b'ALID', 4, 1000))
        return struct.unpack_from('<I', scene, scene.index(b'LNAM', at) + 6)[0]

    assert listener_flags(1000) & R.ACTOR_OPTIONAL == 0
    assert listener_flags(0) & R.ACTOR_OPTIONAL


def test_voice_job_names_the_fuz_by_plugin_voice_type_and_info(tmp_path):
    """An FNV recording of a line goes to Sound/Voice/<plugin>/<voice type>/<INFO id 00xxxxxx>_<n>.fuz."""
    folder = tmp_path / 'maleuniquedocmitchell'
    folder.mkdir()
    (folder / 'vfreeformg_vfreeformgoodsp_00107495_1.ogg').write_bytes(b'')
    rec = {'FormID': '00107495', 'ResponseCount': '1', 'Response[0].ResponseNumber': '1',
           'Response[0].ResponseText': '[SUCCEEDED] Of course.'}
    jobs = V.jobs([(0x02000869, rec)], [(((0, folder),), 'NPCMDocWeathers')], tmp_path / 'Data', 'Spike.esp')
    assert [(j[1].relative_to(tmp_path).as_posix(), j[2]) for j in jobs] == [
        ('Data/Sound/Voice/Spike.esp/NPCMDocWeathers/00000869_1.fuz', ' Of course.')]


def test_a_dlc_line_is_found_under_the_plugin_holding_its_info(tmp_path):
    """fnv_folders(): the game's folder, then the DLC's; a line's master byte picks the folder its file is in."""
    game, dlc = tmp_path / 'FalloutNV.esm', tmp_path / 'HonestHearts.esm'
    game.mkdir()
    dlc.mkdir()
    (dlc / '_HEADER.txt').write_text('Master[0]=FalloutNV.esm\n')
    folders = V.fnv_folders(dlc, 'MaleUniqueJoshua')
    assert [f.relative_to(tmp_path).as_posix() for _, f in folders] == [
        'FalloutNV.esm/sound/voice/falloutnv.esm/maleuniquejoshua',
        'HonestHearts.esm/sound/voice/honesthearts.esm/maleuniquejoshua']
    for (_, folder), name in zip(folders, ('a_b_000101f6_1.ogg', 'a_b_000101f6_2.ogg')):
        folder.mkdir(parents=True)
        (folder / name).write_bytes(b'')
    assert {key: path.parent.parent.name for key, path in V.index_recordings(folders).items()} == {
        (0x000101F6, 1): 'falloutnv.esm', (0x010101F6, 2): 'honesthearts.esm'}


def test_a_stale_silent_line_is_set_aside_like_a_stale_recording(tmp_path):
    """remove_stale(): a .fuz and a silent .xwm no job writes go to the cache; a job's file stays."""
    folder, cache = tmp_path / 'Voice' / 'FNV_RobotUniqueRex', tmp_path / 'cache'
    folder.mkdir(parents=True)
    for name in ('00000800_1.fuz', '00000801_1.xwm', '00000802_1.xwm'):
        (folder / name).write_bytes(b'x')
    assert V.remove_stale([(None, folder / '00000802_1.xwm', None)], [folder], cache) == 2
    assert sorted(p.name for p in folder.iterdir()) == ['00000802_1.xwm']
    assert sorted(p.name for p in (cache / folder.name).iterdir()) == ['00000800_1.fuz', '00000801_1.xwm']


def test_a_dlc_build_voices_only_the_infos_it_holds():
    """own_lines() keeps the plugin's own INFOs (byte 1), not the master's."""
    assert V.own_lines([(0x00001234, 'game'), (0x01000800, 'dlc')], 1) == [(0x01000800, 'dlc')]


def test_a_silent_line_plays_a_short_silent_recording(tmp_path):
    """An NPC's silent line gets the silent .xwm under each voice type; the player's under both player voices."""
    jobs = V.silent_jobs([(0x02000900, False), (0x02000901, True)], ['NPCMDocWeathers'], tmp_path, 'Spike.esp')
    assert [j[1].relative_to(tmp_path).as_posix() for j in jobs] == [
        'Sound/Voice/Spike.esp/NPCMDocWeathers/00000900_1.xwm',
        'Sound/Voice/Spike.esp/PlayerVoiceMale01/00000901_1.xwm',
        'Sound/Voice/Spike.esp/PlayerVoiceFemale01/00000901_1.xwm']
    with wave.open(str(jobs[0][0])) as recording:
        assert recording.getnframes() == round(V.SILENT_SECONDS * V.SILENT_RATE) and jobs[0][2] is None


def test_a_way_on_is_silent_in_the_voices_of_the_lines_it_stands_in_for(tmp_path):
    """way_on_jobs() gives the line a silent .xwm in each voice that records one of its topic's lines, in no other."""
    root = tmp_path / 'Sound' / 'Voice' / 'Spike.esp'
    spoken = [(Path('a.ogg'), root / 'FNV_A' / '00000900_1.fuz', ''), (Path('b.ogg'), root / 'FNV_B' / '00000901_2.fuz', ''),
              (Path('c.ogg'), root / 'FNV_C' / '00000777_1.fuz', '')]
    jobs = V.way_on_jobs([(0x02000902, [0x02000900, 0x02000901]), (0x02000903, [])], spoken)
    assert [job[1] for job in jobs] == [root / 'FNV_A' / '00000902_1.xwm', root / 'FNV_B' / '00000902_1.xwm']
    assert all(job[0] == V.silent_recording() and job[2] is None for job in jobs)


def test_imad_moves_fnv_contrast_to_fo4_and_resets_hdr_slots():
    """FNV contrast (pair 18) is FO4's pair 19 with its key count; FNV's skin dimmer (pair 2) becomes FO4's identity."""
    keys = struct.pack('<6f', 0.0, 1.0, 0.5, 2.0, 1.0, 1.0)
    counts = [2] * 42
    counts[18 * 2] = counts[2 * 2] = 3
    dnam = struct.pack('<If42I', 1, 3.0, *counts) + bytes(244 - 176)
    body = pack_subrecord('EDID', b'T\0') + pack_subrecord('DNAM', dnam)
    body += pack_subrecord('\x12IAD', keys) + pack_subrecord('\x02IAD', keys)
    subs = dict(subrecords(I.convert(body)))
    ints = struct.unpack('<63I', subs[b'DNAM'])
    assert subs[b'\x13IAD'] == keys and ints[2 + 19 * 2] == 3
    assert subs[b'\x02IAD'] == I.MULT_KEYS and ints[2 + 2 * 2] == 2
    assert ints[61:] == (2, 2) and subs[b'NAM5'] == I.ZERO_KEYS


def test_seat_moves_from_the_start_marker_onto_docs_bed():
    """VCG01's start marker stands 13 units outside the twin bed; the seat goes 18 inside its mesh edge, facing out."""
    bed = Path('export/FalloutNV.esm/meshes/furniture/nv_bedtwin01.nif')
    if not bed.exists():
        pytest.skip('needs the FalloutNV.esm export')
    marker = ((2257.0427, 2318.2153, 7360.0), (0.0, 0.0, 3.1415987))
    (x, y, z), rot = P.seat_place(marker, [(((2281.6326, 2377.5889, 7392.0), (0.0, 0.0, 1.685404)), str(bed))])
    assert (round(x), round(y), z, rot) == (2257, 2352, 7360.0, marker[1])


def test_skeleton_box_top_lowered_and_bottom_kept():
    """Vanilla skeleton.nif's BSBound (top 128) goes to a top of 115 with z 0 still its bottom; nothing else moves."""
    if not (FALLOUT4_DIR / 'Data' / 'Fallout4 - Meshes.ba2').exists():
        pytest.skip('needs Fallout 4')
    source = chr(92).join(p.lower() for p in S.FOLDER + ('skeleton.nif',))
    raw = Archives(FALLOUT4_DIR / 'Data', 'Fallout4 - Meshes.ba2').read(source)
    out = S.lowered(raw, S.BOX_TOP)
    block = next(b for kind, b in nf.read(out).blocks if kind == 'BSBound')
    cz, hz = struct.unpack_from('<6f', block, len(block) - S.BOX_SIZE)[2::3]
    assert (round(cz + hz, 3), round(cz - hz, 3)) == (S.BOX_TOP, 0.0)
    assert len(out) == len(raw) and sum(a != b for a, b in zip(out, raw)) <= 8


def test_strings_parse_reads_zero_terminated_and_sized_entries():
    """A .STRINGS entry ends at its zero; a .DLSTRINGS one starts with its length."""
    plain = struct.pack('<II', 2, 8) + struct.pack('<IIII', 7, 0, 9, 4) + b'Bat\0Pin\0'
    sized = struct.pack('<II', 1, 8) + struct.pack('<II', 3, 0) + struct.pack('<I', 4) + b'Old\0'
    assert ST.parse(plain, False) == {7: b'Bat', 9: b'Pin'}
    assert ST.parse(sized, True) == {3: b'Old'}


def test_weapon_copy_takes_fnv_stats_and_resolves_template_strings():
    """FNV's name, weight, value and damage go on the FO4 template; its other FULLs and DESC become their text, and
    its FeaturedItem (FO4's inspect screen on pickup) goes."""
    dnam = bytearray(132)
    dnam[E.DNAM_ANIM] = 1
    template = [(b'EDID', b'BaseballBat\0'), (b'VMAD', b'x'), (b'FULL', struct.pack('<I', 1)),
                (b'KSIZ', struct.pack('<I', 2)), (b'KWDA', struct.pack('<2I', 0x1B3FAC, 5)),
                (b'DESC', struct.pack('<I', 2)), (b'OBTE', b''), (b'FULL', struct.pack('<I', 3)), (b'DNAM', bytes(dnam))]
    written = []
    builder = SimpleNamespace(counts={'WEAP': 0}, keywords={E.FEATURED: 0x1B3FAC}, type_keywords=SimpleNamespace(of=lambda fnv: []), writer=SimpleNamespace(
        derive_formid=lambda site, key: 0x01ABCDEF, add_record=lambda sig, rec: written.append(rec)))
    eq = E.Equipment.__new__(E.Equipment)
    eq.weapon_mods, eq.weight_speed = SimpleNamespace(wire=lambda fnv, subs: subs), WeightSpeed(None, {}, 'falloutnv')
    eq.builder, eq.fnv, eq.vanilla = builder, {}, {'BaseballBat': template}
    eq.by_anim, eq.fired, eq.reach_scale, eq.enchantments, eq.ahead = {}, {}, 1.0, {}, {'WEAP'}
    eq.gear, eq.masters = CreatureGear(None), SimpleNamespace(subs=lambda fnv, rec: None)
    eq.guns = SimpleNamespace(default_only=lambda subs: None)
    eq.ammo_mods = SimpleNamespace(wire=lambda fnv, subs: subs)
    eq.condition = SimpleNamespace(wire=lambda fnv, fid, subs: subs)
    eq.vats = SimpleNamespace(apply=lambda rec, dnam, template: template.get(b"CRDT", b""))
    eq.melee = SimpleNamespace(keywords=lambda rec, template: {})
    eq.table = {'WeapBaseballBat': RP.Replacement('Fallout4.esm', 'BaseballBat', 'stats')}
    eq.routes = WR.WeaponRoutes(eq.table, (), Counter())
    eq.strings = {1: b'Baseball Bat', 2: b'Swing it', 3: b'Default'}
    rec = {'EditorID': 'WeapBaseballBat', 'FormID': '00001234', 'FULL': 'Bat', 'DATA.Weight': '3.0', 'DATA.Value': '250',
           'DATA.Damage': '22'}
    assert eq.weap(0x1234, rec) == 0x01ABCDEF
    subs = list(subrecords(written[0][24:]))
    assert [s for s, _ in subs] == [b'EDID', b'FULL', b'KSIZ', b'KWDA', b'DESC', b'OBTE', b'FULL', b'DNAM']
    assert (dict(subs)[b'KSIZ'], dict(subs)[b'KWDA']) == (struct.pack('<I', 1), struct.pack('<I', 5))
    assert [b for s, b in subs if s in (b'EDID', b'FULL', b'DESC')] == [b'FNV_WeapBaseballBat\0', b'Bat\0',
                                                                         b'Swing it\0', b'Default\0']
    assert struct.unpack_from('<fIH', subs[-1][1], E.DNAM_WEIGHT) == (3.0, 250, 22)


def test_a_gun_on_its_own_mesh_leaves_its_template_s_object_effect():
    """The Flamer's burn does not go with its hold; without `drop` (its own mesh) a copy keeps it."""
    eq = E.Equipment.__new__(E.Equipment)
    eq.builder, eq.strings = None, {}
    template = [(b'EDID', b'Flamer\0'), (b'EITM', bytes(4)), (b'DNAM', bytes(8))]
    rec = {'EditorID': 'WeapNVGrenadeMachinegun'}
    assert [s for s, _ in eq._copy(rec, {}, None, E.OWN_GUN_DROPPED, template)] == [b'EDID', b'DNAM']
    assert [s for s, _ in eq._copy(rec, {}, None, (), template)] == [b'EDID', b'EITM', b'DNAM']


def test_melee_weapon_on_fnv_mesh_drops_template_model_and_mods():
    """A melee copy points MODL and MOD4 at FNV's mesh with its bounds; FO4's model data and OBTE...STOP go."""
    dnam = bytearray(132)
    dnam[E.DNAM_ANIM] = 1
    template = [(b'EDID', b'RollingPin\0'), (b'OBND', bytes(12)), (b'FULL', struct.pack('<I', 1)),
                (b'MODL', b'Weapons/RollingPin/RollingPin01.nif\0'), (b'MODT', b'x'), (b'OBTE', bytes(4)),
                (b'OBTF', b''), (b'FULL', struct.pack('<I', 2)), (b'OBTS', b'y'), (b'STOP', b''),
                (b'MOD4', b'Weapons/RollingPin/RollingPin01_1.nif\0'), (b'MO4T', b'z'), (b'DNAM', bytes(dnam))]
    written, ours = [], ('fnv/weapons/rollingpin.nif', (-2, -5, -2, 2, 39, 2))
    builder = SimpleNamespace(counts={"WEAP": 0}, weapon_mesh=lambda *_: ours, export_dir=Path("."),
                              keywords={E.FEATURED: 0x1B3FAC},
                              type_keywords=SimpleNamespace(of=lambda fnv: []),
                              writer=SimpleNamespace(derive_formid=lambda site, key: 7,
                                                     add_record=lambda sig, rec: written.append(rec)))
    eq = E.Equipment.__new__(E.Equipment)
    eq.weapon_mods, eq.weight_speed = SimpleNamespace(wire=lambda fnv, subs: subs), WeightSpeed(None, {}, 'falloutnv')
    eq.builder, eq.fnv, eq.vanilla, eq.strings = builder, {}, {'RollingPin': template}, {1: b'Rolling Pin'}
    eq.poses = {}
    eq.by_anim, eq.fired, eq.reach_scale, eq.enchantments, eq.ahead = {}, {}, 1.0, {}, {'WEAP'}
    eq.gear, eq.masters = CreatureGear(None), SimpleNamespace(subs=lambda fnv, rec: None)
    eq.ammo_mods = SimpleNamespace(wire=lambda fnv, subs: subs)
    eq.condition = SimpleNamespace(wire=lambda fnv, fid, subs: subs)
    eq.vats = SimpleNamespace(apply=lambda rec, dnam, template: template.get(b"CRDT", b""))
    eq.melee = SimpleNamespace(keywords=lambda rec, template: {})
    eq.table = {'WeapRollingPin': RP.Replacement('Fallout4.esm', 'RollingPin', 'fnv')}
    eq.routes = WR.WeaponRoutes(eq.table, (), Counter())
    eq.weap(1, {'EditorID': 'WeapRollingPin', 'FormID': '00000001', 'FULL': 'Rolling Pin',
                'Model.MODL': 'Weapons/RollingPin.NIF'})
    subs = list(subrecords(written[0][24:]))
    assert [s for s, _ in subs] == [b'EDID', b'OBND', b'FULL', b'MODL', b'MOD4', b'DNAM']
    assert dict(subs)[b'MODL'] == dict(subs)[b'MOD4'] == b'fnv/weapons/rollingpin.nif\0'
    assert struct.unpack('<6h', dict(subs)[b'OBND']) == ours[1]


def test_fnv_gun_wants_stance_mode_and_spread_from_its_record():
    """FNV's 9mm SMG (type 3, Flags1 2): a one-handed automatic; a two-handed rifle; a shotgun by its pellets."""
    assert GC.fnv_wants({'DNAM.FalloutAnimType': '3', 'DNAM.Flags1': '2', 'DNAM.ProjectileCount': '1'}) == (
        'pistol', True, False)
    assert GC.fnv_wants({'DNAM.FalloutAnimType': '5', 'DNAM.Flags1': '0', 'DNAM.ProjectileCount': '7'}) == (
        'rifle', False, True)
    assert GC.fnv_wants({'DNAM.FalloutAnimType': '8'})[0] is None


def test_omod_properties_end_its_data_and_obts_includes_follow_its_keywords():
    """Two 24-byte properties after an include; an OBTS with one keyword, its includes after two level bytes."""
    prop = struct.pack('<B3xB3xH2x4s4sf', 2, 0, GC.PROP_AUTOMATIC, struct.pack('<I', 1), bytes(4), 0.0)
    data = struct.pack('<II', 1, 2) + bytes(12) + struct.pack('<III', 0, 0, 0) + bytes(7) + prop + prop
    assert GC.properties(data) == [(2, 0, GC.PROP_AUTOMATIC, struct.pack('<I', 1))] * 2
    obts = struct.pack('<IIBBBBhBB', 2, 0, 0, 0, 0, 0, -1, 1, 1) + struct.pack('<I', 77) + bytes(2)
    obts += struct.pack('<IBBB', 0x10, 0, 0, 0) + struct.pack('<IBBB', 0x20, 0, 0, 0)
    assert GC.includes(obts) == [0x10, 0x20]


def test_layout_distance_prefers_the_nearer_magazine_and_muzzle():
    """Offsets count from each gun's trigger; the muzzle weighs MUZZLE_WEIGHT; a missing magazine counts 0."""
    ours = {'trigger': np.array([0.0, 2.0, 2.0]), 'mag': np.array([0.0, 15.0, 5.0]), 'muzzle': np.array([0.0, 24.0, 6.0])}
    near = {'trigger': np.array([0.0, 1.0, -2.0]), 'mag': np.array([0.0, 14.0, 1.0]), 'muzzle': np.array([0.0, 25.0, 2.0])}
    far = {'trigger': np.array([0.0, 17.0, 0.0]), 'mag': np.array([0.0, 21.0, 0.0]), 'muzzle': np.array([0.0, 43.0, 3.0])}
    assert GC._distance(ours, near) == pytest.approx(0.0 + GC.MUZZLE_WEIGHT * 4.0)
    assert GC._distance(ours, far) > GC._distance(ours, near)
    assert GC._distance(dict(ours, mag=None), far) == pytest.approx(GC.MUZZLE_WEIGHT * (4.0 ** 2 + 1.0 ** 2))


def test_replacement_table_lays_a_user_file_over_the_defaults(tmp_path):
    """A user entry replaces the default one; another plugin becomes a master and may only be an item."""
    user = tmp_path / 'mine.json'
    (tmp_path / 'BBGunMod.esp').write_bytes(b'TES4' + struct.pack('<I', 0) + bytes(16))
    user.write_text('{"weapon": {"WeapBBGun": {"use": "BBGunMod.esp|BBGun", "as": "item"}}}', encoding='utf-8')
    table = RP.load(user, dirs=(tmp_path,))
    assert table['WeapBBGun'] == RP.Replacement('BBGunMod.esp', 'BBGun', 'item', (), 'weapon', 'user')
    assert table['WeapBaseballBat'].mode == 'fnv' and table['PipBoy'].mode == 'item'
    assert RP.extra_masters(table) == ['BBGunMod.esp']
    user.write_text('{"weapon": {"WeapBBGun": {"use": "BBGunMod.esp|BBGun", "as": "stats"}}}', encoding='utf-8')
    with pytest.raises(ValueError):
        RP.load(user, dirs=(tmp_path,))


def test_another_plugins_formid_is_renumbered_to_our_masters():
    """Its own record takes its place in our masters; its override of a Fallout4.esm record stays index 0."""
    ours = ['Fallout4.esm', 'FalloutHelpers.esl', 'XDI.esm', 'BBGunMod.esp']
    assert RP._ours(0x01000F99, ['Fallout4.esm'], 'BBGunMod.esp', ours) == 0x03000F99
    assert RP._ours(0x00004822, ['Fallout4.esm'], 'BBGunMod.esp', ours) == 0x00004822
    with pytest.raises(ValueError):
        RP._ours(0x01000F99, ['Fallout4.esm', 'Other.esm'], 'BBGunMod.esp', ours)


def test_copy_puts_a_material_swap_right_after_its_model():
    """The template has no MO2S; the copy writes the swap after MOD2, where vanilla armor has it."""
    eq = E.Equipment.__new__(E.Equipment)
    eq.weapon_mods, eq.weight_speed = SimpleNamespace(wire=lambda fnv, subs: subs), WeightSpeed(None, {}, 'falloutnv')
    eq.strings, eq.vanilla = {}, {}
    template = [(b'EDID', b'X\0'), (b'MOD2', b'old.nif\0'), (b'BOD2', b'\0' * 4)]
    out = eq._copy({'EditorID': 'Y'}, {b'MOD2': b'new.nif\0', b'MO2S': b'\1\0\0\3'}, source=template)
    assert [sig for sig, _ in out] == [b'EDID', b'MOD2', b'MO2S', b'BOD2']


def test_an_fnv_sound_becomes_a_descriptor_of_its_kind(tmp_path):
    """A looping FNV SOUN copies the loop template's playback, its folder's files named .wav under FX\\FNV."""
    folder = tmp_path / 'sound' / 'fx' / 'amb' / 'hum'
    folder.mkdir(parents=True)
    for name in ('hum_01.wav', 'hum_02.ogg', 'notes.txt'):
        (folder / name).write_bytes(b'x')
    added = []
    writer = SimpleNamespace(derive_formid=lambda site, key: {'00000123': 0x01000800}.get(key, 0x01000801),
                             add_record=lambda sig, rec: added.append(rec))
    sounds = object.__new__(SO.Sounds)
    sounds.written, sounds.stereo, sounds.stereo_models, sounds.bed_model = set(), set(), {0xE}, 0xE
    sounds.models = {SO.SPOT: {6144.0: 0xA}}
    sounds.builder = SimpleNamespace(writer=writer, data_dir=tmp_path / 'Data', counts={'SNDR': 0})
    sounds.export_dir, sounds.jobs, sounds.made, sounds.markers = tmp_path, [], {}, {}
    sounds.records = {0x123: {'EditorID': 'Hum', 'FNAM.Filename': 'fx\\amb\\hum', 'SNDD.Flags': str(SO.LOOP),
                              'SNDD.StartTime': '64', 'SNDD.StopTime': '128'}}
    sounds.templates = {SO.LOOP_TEMPLATE: {b'CNAM': b'C', b'LNAM': b'LOOP'}, SO.ONE_SHOT_TEMPLATE: {b'LNAM': b'ONCE'}}
    assert sounds.descriptor(0x123) == 0x01000800
    assert b'LOOP' in added[0] and b'ONCE' not in added[0]
    assert b'data\\Sound\\FX\\FNV\\fx\\amb\\hum\\hum_01.wav' in added[0] and b'hum_02.wav' in added[0]
    assert b'notes' not in added[0] and [job[1].suffix for job in sounds.jobs] == ['.xwm', '.xwm']
    assert not sounds.stereo and added[0].index(SO.within(6.0, 12.0)) < added[0].index(b'LOOP')
    for _world in range(2):
        assert sounds.around(0x123, 'MSET 0014E8BF 6', 'FNV_Incidental14E8BF_6', b'', SO.ONE_SHOT_TEMPLATE) == 0x01000801
    assert len(added) == 2 and b'ONCE' in added[1] and sounds.stereo == {job[1] for job in sounds.jobs}


def test_a_sound_named_wav_plays_the_ogg_shipped_in_its_place(tmp_path):
    """FNV's music stingers name a .wav and ship an .ogg; the engine takes the .ogg, and so do we."""
    folder = tmp_path / 'sound' / 'fx' / 'mus'
    folder.mkdir(parents=True)
    (folder / 'mus_death.ogg').write_bytes(b'x')
    sounds = object.__new__(SO.Sounds)
    sounds.export_dir = tmp_path
    assert sounds.files({'FNAM.Filename': 'fx\\mus\\mus_death.wav'}) == ['fx/mus/mus_death.ogg']
    assert sounds.files({'FNAM.Filename': 'fx\\mus\\mus_gone.wav'}) == []


def test_an_fnv_sound_keeps_its_own_volume_and_reach():
    """FNV's static attenuation (cdB) and pitch replace the template's; its reach picks the nearest mono model, and 0
    is 6,000 units."""
    sounds = object.__new__(SO.Sounds)
    sounds.models = {SO.SPOT: {250.0: 0xA, 350.0: 0xB, 6144.0: 0xC}, SO.BOTH_EARS: {500.0: 0xD}}
    template = {b'ONAM': b'tmpl', b'BNAM': bytes((0, 5, 128, 0)) + struct.pack('<H', 1894)}
    sconce = {'SNDD.MaxAttDist': '4', 'SNDD.StaticAttenuation': '5727', 'SNDD.FreqAdj': '-9'}
    out = sounds.playback(sconce, template)
    assert out[b'ONAM'] == struct.pack('<I', 0xB) and out[b'BNAM'] == bytes((0, 0, 128, 0)) + struct.pack('<H', 5727)
    assert sounds.playback({**sconce, 'SNDD.Flags': '1'}, template)[b'BNAM'][:2] == bytes((0, 9))
    assert sounds.playback({}, template) == {b'ONAM': struct.pack('<I', 0xC), b'BNAM': bytes((0, 0, 128, 0, 0, 0))}


def test_an_older_sound_record_is_read_like_the_others(monkeypatch):
    """A SOUN with its data in SNDX keeps its loop, hours and reach."""
    monkeypatch.setattr(SO, 'export_records', lambda folder, sig: [
        {'FormID': '00000123', 'SNDX.Flags': '16', 'SNDX.StartTime': '0', 'SNDX.StopTime': '255'}])
    sounds = SO.Sounds(SimpleNamespace(fo4=b''), None)
    assert sounds.loops(0x123) and not sounds.loops(0x124) and SO.hours(sounds.records[0x123]) == b''


@pytest.mark.parametrize('flags, form, loops, held', [(SO.HELD, 1, 1, True), (0, 1, 1, False), (SO.HELD, 1, 0, False),
                                                      (SO.HELD, 17, 1, False)])
def test_a_drawn_guns_hum_is_held_on_its_own_file(tmp_path, monkeypatch, flags, form, loops, held):
    """Only a held sound of a plain .wav with a loop is; the same sound no gun names as its hum is not."""
    chunk = lambda tag, body: tag + struct.pack('<I', len(body)) + body
    (tmp_path / 'hum.wav').write_bytes(b'RIFF\0\0\0\0WAVE' + chunk(b'fmt ', struct.pack('<H', form) + b'\0' * 14)
                                       + chunk(b'data', b'\0' * 3) + b'\0' + chunk(b'smpl', b'\0' * 28 + struct.pack('<I', loops)))
    monkeypatch.setattr(SO, 'export_file', lambda folder, kind, name: tmp_path / name)
    monkeypatch.setattr(SO, 'export_records', lambda folder, sig: [{'UNAM': '00000123'}])
    sounds = object.__new__(SO.Sounds)
    sounds.export_dir, sounds.records = tmp_path, dict.fromkeys((0x123, 0x124), {'SNDD.Flags': str(flags)})
    assert sounds.held(0x123, ['hum.wav']) is held and not sounds.held(0x124, ['hum.wav'])


def test_a_sound_is_repeated_on_a_looping_copy_of_its_descriptor(monkeypatch):
    """One that loops itself, or has no file, gives its own; lasts() is its longest file's length.
    See: docs/fork/fo4_pipeline.md#projectile-sounds
    """
    sounds, written = object.__new__(SO.Sounds), []
    sounds.records = {1: {'EditorID': 'Fuse'}, 2: {'SNDD.Flags': str(SO.LOOP)}, 3: {}}
    sounds.export_dir, sounds.templates = None, {SO.LOOP_TEMPLATE: 'loop'}
    monkeypatch.setattr(sounds, 'files', lambda rec: ['a', 'bcd'] if rec else [])
    monkeypatch.setattr(sounds, 'descriptor', lambda fnv: 0x10 + fnv)
    monkeypatch.setattr(sounds, 'playback', lambda rec, template: template)
    monkeypatch.setattr(sounds, '_write', lambda *args: written.append(args) or 0x99)
    monkeypatch.setattr(SO, 'export_file', lambda folder, kind, name: name)
    monkeypatch.setattr(SO, 'seconds', len)
    assert [sounds.looped(fnv) for fnv in (1, 2, 3, 4)] == [0x99, 0x12, 0x13, 0x14]
    assert written == [(1, sounds.records[1], ['a', 'bcd'], 'loop', ('loop 00000001', 'FNV_FuseLoop', b''))]
    assert [sounds.lasts(fnv) for fnv in (1, 3, 4)] == [3, 0, 0]


@pytest.mark.parametrize('flags, reach, model', [(SO.FLAT, 4, 0xE), (SO.FLAT, 0, 0xE), (SO.FLAT_RADIUS, 4, 0xD),
                                                 (SO.FLAT | SO.FLAT_RADIUS, 4, 0xD), (SO.LOOP, 4, 0xB)])
def test_a_2d_sound_plays_in_both_ears_and_fades_only_with_a_radius(flags, reach, model):
    """2D takes the bed's model at any reach; 2D Radius, with or without 2D, the nearest fading stereo one."""
    sounds = object.__new__(SO.Sounds)
    sounds.models, sounds.bed_model = {SO.SPOT: {250.0: 0xA, 350.0: 0xB}, SO.BOTH_EARS: {500.0: 0xD}}, 0xE
    made = sounds.playback({'SNDD.MaxAttDist': str(reach), 'SNDD.Flags': str(flags)}, {b'ONAM': b'tmpl'})
    assert made[b'ONAM'] == struct.pack('<I', model)


def _ids():
    """A stand-in CellBuilder carrying only what fnv_id and new_id read."""
    builder = SimpleNamespace(writer=FO4PluginWriter(masters=['Fallout4.esm', 'A.esl', 'B.esm']), owned=Counter(),
                              top=0x800, keyed=set(), counts=Counter(), ids=SourceIds([], [], 3))
    return builder, CellBuilder.fnv_id, CellBuilder.new_id


def test_a_converted_fnv_record_keeps_its_object_id():
    """FNV's id under our plugin's index, and the header's next id clears it."""
    builder, fnv_id, _ = _ids()
    assert fnv_id(builder, '0010C6F2') == 0x0310C6F2 == fnv_id(builder, 0x0010C6F2)
    assert builder.top == 0x10C6F3


def test_a_generated_formid_depends_only_on_its_owner():
    """The same owners give the same ids in any order; one owner's repeats differ."""
    first, _, new_id = _ids()
    a, a2, b = new_id(first, 'DIAL x'), new_id(first, 'DIAL x'), new_id(first, 'DIAL y')
    second = _ids()[0]
    assert (new_id(second, 'DIAL y'), new_id(second, 'DIAL x'), new_id(second, 'DIAL x')) == (b, a, a2)
    assert len({a, a2, b}) == 3


def test_an_edge_link_inside_the_build_gains_the_facing_edge_and_one_outside_is_opened():
    """A's edge 1-2 links to B's triangle (whose edge 2-0 faces back); its edge 2-0 links to C, not built."""
    a = [(0, 0, 0), (10, 0, 0), (0, 10, 0)], [[0, 1, 2, -1, 0, 1, 0x6, 0]], [(0, 'B', 0), (0, 'C', 0)]
    b = [(10, 0, 0), (10, 10, 0), (0, 10, 0)], [[0, 1, 2, -1, -1, -1, 0, 0]], []
    out = NM.linked({'A': a, 'B': b})
    assert out['A'][1:] == ([[0, 1, 2, -1, 0, -1, 0x2, 0]], [(0, 'B', 0, 2)])
    assert out['B'][1:] == ([[0, 1, 2, -1, -1, -1, 0, 0]], [])


def test_the_facing_edge_holds_the_middle_of_a_split_border():
    """A border split unevenly: the edge under the link's midpoint, not a corner."""
    verts, tri = [(0, 0, 0), (0, 20, 0), (-10, 10, 0)], [0, 1, 2]
    assert NM.facing(((0, 4, 0), (0, 8, 0)), verts, tri) == 0


def test_a_floor_over_part_of_a_triangle_caps_its_height():
    """Stockholm's gate: a perch over a corner of a long ground triangle, not over its center, caps that
    triangle's Height; its neighbor beside the perch and a floor meeting it at an edge stay uncapped."""
    ground = ([(0, 0, 0), (800, 0, 0), (0, 300, 0), (800, 300, 0)], [[0, 1, 2], [1, 3, 2]])
    perch = ([(700, 200, 650), (790, 200, 650), (790, 290, 650)], [[0, 1, 2]])
    edge = ([(0, 300, 300), (800, 300, 300), (0, 600, 300)], [[0, 1, 2]])
    low, high, side = NM.heights([ground, perch, edge])
    assert low[1] == 650 - NM.FLOOR_GAP and low[0] == NM.NO_CEILING
    assert high[0] == side[0] == NM.NO_CEILING


def test_an_exterior_pathing_cell_stores_y_then_x():
    """As all 7,113 Fallout4.esm exterior navmeshes do."""
    assert struct.pack('<I', NM.grid_parent(-18, 3)) == struct.pack('<hh', 3, -18)


def test_the_world_maps_bounds_grow_and_its_image_is_reframed_to_match(monkeypatch):
    """FNV's -35,35 to 25,-25 grows MAP_MARGIN cells a side; the image is staged resampled by map_axis, across
    from FNV's west edge to the east edge of its SE cell, down from the north edge of its NW cell."""
    staged = []
    monkeypatch.setattr(EX, 'stage_derived', lambda data, rel, work, sources, *args: staged.append((rel, args)))
    monkeypatch.setattr(EX, 'export_file', lambda root, rel: Path(root) / rel)
    world = {'ICON': 'interface\\worldmap\\map.dds', 'MNAM.NWCellX': '-35', 'MNAM.NWCellY': '35',
             'MNAM.SECellX': '25', 'MNAM.SECellY': '-25'}
    out = EX._world_map(world, Path('export'), Path('data'))
    m = EX.MAP_MARGIN
    assert struct.unpack('<ii4h', out[b'MNAM'])[2:] == (-35 - m, 35 + m, 25 + m, -25 - m)
    across = EX.map_axis((-35 - m, 25 + m), (-35, 26), EX.PIPBOY_GUTTERS[0])
    down = EX.map_axis((35 + m, -25 - m), (36, -25), EX.PIPBOY_GUTTERS[1])
    assert staged == [(EX.fo4_texture('interface\\worldmap\\map.dds'), (across, down, EX.MAP_SIDE))]


def test_a_place_shows_on_the_image_where_fo4_marks_it():
    """Where FO4 marks a cell position (between its corner cells' origins, inside the gutters), the reframed image
    shows FNV's picture of it (FNV_MAP_INSET plus FNV_MAP_SCALE across FNV's bounds, SE cell included)."""
    fo4, fnv, (near, far) = (39, -29), (36, -25), EX.PIPBOY_GUTTERS[1]
    a, b = EX.map_axis(fo4, fnv, (near, far))
    for cell in (36.0, -13.0, -25.0, 0.5):
        p = near + (1 - near - far) * (cell - fo4[0]) / (fo4[1] - fo4[0])
        q = EX.FNV_MAP_INSET + EX.FNV_MAP_SCALE * (cell - fnv[0]) / (fnv[1] - fnv[0])
        assert math.isclose(a * p + b, q, abs_tol=1e-12)


def test_a_reframed_map_samples_its_source_and_fills_outside_it_black():
    """A 64-pixel map white on the left half, shown from a quarter across with half the width: white then black
    across; shown from below its bottom: black."""
    half = Image.new('RGBA', (64, 64), (0, 0, 0, 255))
    half.paste((255, 255, 255, 255), (0, 0, 32, 64))
    raw = BytesIO()
    half.save(raw, 'PNG')
    out = Image.open(BytesIO(WC.reframed_dds(raw.getvalue(), (0.5, 0.25), (1.0, 0.0), 64))).convert('RGB')
    assert out.size == (64, 64) and min(out.getpixel((8, 32))) > 240 and max(out.getpixel((56, 32))) < 16
    below = Image.open(BytesIO(WC.reframed_dds(raw.getvalue(), (1.0, 0.0), (1.0, 1.5), 64))).convert('RGB')
    assert below.getpixel((8, 32)) == (0, 0, 0)


def test_a_child_world_sharing_its_parents_ground_names_its_parent():
    """A Diamond City-like child (LOD, map, climate; FNV's image space bit dropped): WNAM, PNAM, ONAM with Z 0."""
    world = {'WNAM.Parent': '000DA726', 'PNAM.Flags': str(0x36), 'ONAM.Scale': '0.5',
             'ONAM.CellXOffset': '-16000.0', 'ONAM.CellYOffset': '103000.0'}
    out = EX._linked(world, {b'ICON': b'map\0', b'MNAM': bytes(16), b'NAMA': b'x'}, 0xDA726)
    assert struct.unpack('<I', out[b'WNAM'])[0] == 0xDA726 and struct.unpack('<H', out[b'PNAM'])[0] == 0x16
    assert struct.unpack('<4f', out[b'ONAM']) == (0.5, -16000.0, 103000.0, 0.0)
    assert b'ICON' not in out and b'MNAM' not in out and out[b'NAMA'] == b'x'


def _child(flags: int, built: tuple, in_masters, monkeypatch) -> dict:
    """A child of world 0xDA726 with PNAM `flags`, parented from the Commonwealth's map; `built` here, or in a master."""
    monkeypatch.setattr(EX, 'export_records', lambda _dir, _sig: [{'FormID': '000DA726'}])
    monkeypatch.setattr(EX, '_world_map', lambda *_: {b'ICON': b'mojave\0', b'MNAM': struct.pack('<ii4h', 0, 0, -39, 39, 29, -29)})
    world = SimpleNamespace(world={'WNAM.Parent': '000DA726', 'PNAM.Flags': str(flags)}, export_dir=None)
    builder = SimpleNamespace(built_worlds=frozenset(built), in_masters=in_masters, data_dir=None,
                              fnv_id=lambda fid: 0x02000000 | int(fid, 16))
    return EX.Exterior._parented(world, builder, {b'ICON': b'commonwealth\0', b'MNAM': bytes(16)})


def test_a_child_whose_parent_a_master_built_has_the_parents_map(monkeypatch):
    """A mod's Strip shows the Mojave's map as the game's does, and a child sharing land stays linked."""
    held = frozenset({0x020DA726})
    assert _child(4, (), held, monkeypatch) == _child(4, (0xDA726,), None, monkeypatch)
    assert _child(4, (), held, monkeypatch)[b'ICON'] == b'mojave\0'
    assert b'WNAM' in _child(3, (), held, monkeypatch)
    assert _child(4, (), None, monkeypatch)[b'ICON'] == b'commonwealth\0'


def test_a_child_map_moves_the_parents_map_bounds_by_the_map_offset():
    """Offset (-16400, 90000), scale 1: the bounds move 4 cells east, 22 south."""
    world = {'ONAM.Scale': '1.0', 'ONAM.CellXOffset': '-16400.0', 'ONAM.CellYOffset': '90000.0'}
    out = EX.child_map(world, struct.pack('<ii4h', 0, 0, -39, 39, 29, -29))
    assert struct.unpack('<ii4h', out) == (0, 0, -35, 17, 33, -51)


def test_a_child_map_scales_the_parents_map_bounds_about_the_world_centre():
    """Scale 0.5 about the centre of NAM0/NAM9 (0, 0): the parent's -2..1 cells become -4..3."""
    world = {'ONAM.Scale': '0.5', 'NAM0.MinX': '-8192.0', 'NAM0.MinY': '-8192.0', 'NAM9.MaxX': '8192.0',
             'NAM9.MaxY': '8192.0'}
    out = EX.child_map(world, struct.pack('<ii4h', 0, 0, -2, 1, 1, -2))
    assert struct.unpack('<ii4h', out)[2:] == (-4, 3, 3, -4)


def test_interiors_reached_follow_doors_from_the_block_and_through_interiors():
    """Block door -> saloon -> cellar is reached; a door into another worldspace and an unlinked cell are not."""
    cells = {c: {'FormID': c} for c in ('DOC', 'SALOON', 'CELLAR', 'FAR')}
    door = lambda fid, cell, to: {'FormID': fid, 'ParentCELL': cell, 'XTEL.Door': to}
    refs = [door('d1', 'BLOCK', 'd2'), door('d2', 'SALOON', 'd1'), door('d3', 'SALOON', 'd4'),
            door('d4', 'CELLAR', 'd3'), door('d5', 'CELLAR', 'd6'), door('d6', 'OTHERWORLD', 'd5'),
            {'FormID': 'r', 'ParentCELL': 'FAR'}]
    found = IN.reached(cells, refs, cells['DOC'], [refs[0]])
    assert [c['FormID'] for c in found] == ['DOC', 'CELLAR', 'SALOON']


def test_an_interior_a_placed_objects_script_names_is_reached_too():
    """The casino's elevator door names a marker in the control room (its script's SCRO): the control room is
    reached, and a door there is followed in turn; an interior nothing names stays out."""
    cells = {c: {'FormID': c} for c in ('DOC', 'CASINO', 'CONTROL', 'SUITE', 'FAR')}
    door = lambda fid, cell, to: {'FormID': fid, 'ParentCELL': cell, 'XTEL.Door': to}
    refs = [door('d1', 'BLOCK', 'd2'), door('d2', 'CASINO', 'd1'), {'FormID': 'lift', 'ParentCELL': 'CASINO'},
            {'FormID': 'marker', 'ParentCELL': 'CONTROL'}, door('d3', 'CONTROL', 'd4'), door('d4', 'SUITE', 'd3'),
            {'FormID': 'r', 'ParentCELL': 'FAR'}]
    found = IN.reached(cells, refs, cells['DOC'], [refs[0]], {'lift': {'CONTROL'}})
    assert [c['FormID'] for c in found] == ['DOC', 'CASINO', 'CONTROL', 'SUITE']


def test_an_interior_a_quest_moves_the_player_into_is_reached(tmp_path):
    """VEnding's quest script moves the player to a marker in Endgame, which no door reaches; an object's script
    and an unlinked cell are not seeds."""
    rows = [('00000001', '1', 'player.MoveTo SlideMarker'), ('00000002', '0', 'player.MoveTo FarMarker')]
    (tmp_path / 'SCPT.txt').write_text(''.join(
        f'---RECORD_BEGIN---\nSignature=SCPT\nFormID={f}\nSCHR.Type={t}\nSCTX={s}\n---RECORD_END---\n' for f, t, s in rows),
        encoding='utf-8')
    refs = [{'FormID': 'm', 'EditorID': 'SlideMarker', 'ParentCELL': 'END'},
            {'FormID': 'f', 'EditorID': 'FarMarker', 'ParentCELL': 'FAR'}]
    seeds = IN.moved_to(tmp_path, refs)
    cells = {c: {'FormID': c} for c in ('DOC', 'END', 'FAR')}
    assert seeds == {'END'} and [c['FormID'] for c in IN.reached(cells, refs, cells['DOC'], [], {}, seeds)] == [
        'DOC', 'END']


def test_the_cell_of_a_reference_a_carried_items_script_names_is_a_seed(tmp_path):
    """The medic power armor, placed nowhere, speaks through an actor in a cell of its own; an activator's script
    counts only where it is placed."""
    for sig, rows in (('SCPT', ('00000001\nSCRO[0]=0000000A', '00000002\nSCRO[0]=0000000B')), ('ARMO', ('00000003\nSCRI=00000001',)),
                      ('ACTI', ('00000004\nSCRI=00000002',)), ('ACRE', ('0000000A\nParentCELL=VOICE', '0000000B\nParentCELL=FAR'))):
        (tmp_path / f'{sig}.txt').write_text(''.join(
            f'---RECORD_BEGIN---\nSignature={sig}\nFormID={row}\n---RECORD_END---\n' for row in rows), encoding='utf-8')
    assert IN.item_cells(tmp_path) == {'VOICE'}


def test_an_interior_a_stage_moves_an_actor_into_is_a_seed_but_not_a_commented_move(tmp_path):
    """CG04's stage moves a guard to the cut reactor level, which no door reaches: a seed; a commented move is not."""
    script = r'if Guard.getDead == 0\r\n   Guard.moveto ReactorMarker\r\nendif\r\n;Guard.moveto OldMarker'
    (tmp_path / 'QUST.txt').write_text('---RECORD_BEGIN---\nSignature=QUST\nFormID=00000001\n'
                                       f'Stage[0].Log[0].ResultScript={script}\n---RECORD_END---\n', encoding='utf-8')
    refs = [{'FormID': 'm', 'EditorID': 'ReactorMarker', 'ParentCELL': 'REACTOR'},
            {'FormID': 'o', 'EditorID': 'OldMarker', 'ParentCELL': 'OLD'}]
    assert IN.moved_to(tmp_path, refs) == {'REACTOR'}


def test_a_note_on_a_shared_topic_keeps_only_lines_naming_its_speaker():
    """On a note's own topic a line with no speaker test is the note's; on a topic two quests share (GREETING)
    only a line naming the speaker by GetIsID is."""
    is_id = CD.FNV.index('GetIsID')
    raw = lambda who: struct.pack('<B3xfIIIII', 0, 1.0, is_id, who, 0, 0, 0).hex()
    speaker = {'FormID': '0013DBEC', 'VTCK.Voice': '00000000'}
    own = [{'FormID': 'A', 'QSTI.Quest': 'Q1', 'ConditionCount': '0'}]
    shared = [{'FormID': 'B', 'QSTI.Quest': 'Q1', 'ConditionCount': '1', 'Condition[0].Raw': raw(0x13DBEC)},
              {'FormID': 'C', 'QSTI.Quest': 'Q2', 'ConditionCount': '0'}]
    assert [line['FormID'] for line in HT.note_lines(own, speaker)] == ['A']
    assert [line['FormID'] for line in HT.note_lines(shared, speaker)] == ['B']


def test_talking_through_an_activator_reads_0_in_an_fo4_build():
    """IsActorTalkingThroughActivator == 0 drops out of a line's conditions; == 1 never passes."""
    talking = CD.FNV.index('IsActorTalkingThroughActivator')
    raw = lambda value: struct.pack('<B3xfIIIII', 0, value, talking, 0, 0, 0, 0).hex()
    rec = lambda value: {'ConditionCount': '1', 'Condition[0].Raw': raw(value)}
    assert CD.without_absent([CD.parse(rec(0.0)['Condition[0].Raw'])], {}) == []
    assert CD.without_absent([CD.parse(rec(1.0)['Condition[0].Raw'])], {}) is None


def test_exists_reads_1_and_a_test_of_no_form_reads_0():
    """Exists == 1 drops out; GetQuestVariable on no quest == 0 drops out, == 1 never passes; the player stays."""
    test = lambda func, value, p1=0: CD.parse(struct.pack('<B3xfIIIII', 0, value, CD.FNV.index(func), p1, 1, 0, 0).hex())
    assert CD.without_absent([test('Exists', 1.0)], {}) == []
    assert CD.without_absent([test('GetQuestVariable', 0.0)], {}) == []
    assert CD.without_absent([test('GetQuestVariable', 1.0)], {}) is None
    assert CD.absent(test('GetIsID', 1.0, 0x7), {}) is None


def test_a_line_testing_a_form_list_makes_the_list():
    """IsInList's form list (BoomerKidGiftList, which a script fills) is made on demand, as an item test's is."""
    made = {}
    builder = SimpleNamespace(cell_ids={}, regions={}, counts=Counter(),
                              items=SimpleNamespace(item=lambda fid: made.setdefault(fid, 0x900000 | fid & 0xFFFF)))
    in_list = struct.pack('<B3xfIIIII', 0, 1.0, CD.FNV.index('IsInList'), 0x106182, 0, 0, 0).hex()
    out = CF.condition_forms(builder, [{'ConditionCount': '1', 'Condition[0].Raw': in_list}])
    assert out == {0x106182: 0x906182}


def test_a_line_testing_a_package_names_the_package_written():
    """The dialogue form map holds each written package; one left out (0) is absent, so GetIsCurrentPackage of it
    reads 0."""
    builder = SimpleNamespace(globals={}, factions={}, actor_refs={}, objectives={}, quest_vars={}, master_held=None, master_forms={},
                              reputation_slots={}, hardcore=SimpleNamespace(form_map=dict),
                              casino=SimpleNamespace(form_map=dict),
                              packages=SimpleNamespace(made={'000F631E': 0x0F631E, '000F631D': 0},
                                                       once=SimpleNamespace(parked={'000F631E': 0x9001})))
    form_map = CB._form_map(builder, {}, [], {})
    assert form_map[0x0F631E] == 0x0F631E and 0x0F631D not in form_map
    assert form_map[(CD.PARKED, 0x0F631E)] == 0x9001
    running = CD.FNV.index('GetIsCurrentPackage')
    cond = CD.parse(struct.pack('<B3xfIIIII', 0, 1.0, running, 0x0F631D, 0, 0, 0).hex())
    assert CD.absent(cond, form_map) is False


def test_a_test_of_a_numbered_force_greet_also_passes_in_its_parked_copy():
    """GetIsCurrentPackage(P) == 1 ORs in P's parked copy; == 0 alone ANDs it; == 0 in an OR group stays alone.
    See: docs/fork/fo4_pipeline.md#greet-once
    """
    test = lambda value, flags=0: CD.parse(struct.pack('<B3xfIIIII', flags, value, CD.FNV.index('GetIsCurrentPackage'),
                                                       0x30A1D, 0, 0, 0).hex())
    form_map, twin = {0x30A1D: 0x830A1D, (CD.PARKED, 0x30A1D): 0x9001}, (CD.PARKED, 0x30A1D)
    out = CD.parked_too([test(1.0)], form_map)
    assert [(c['p1'], c['op_flags']) for c in out] == [(0x30A1D, CD.OR_NEXT), (twin, 0)]
    assert [c['p1'] for c in CD.parked_too([test(0.0)], form_map)] == [0x30A1D, twin]
    grouped = [test(0.0, CD.OR_NEXT), test(1.0)]
    assert [c['p1'] for c in CD.parked_too(grouped, form_map)] == [0x30A1D, 0x30A1D, twin]
    assert CD.parked_too([test(1.0)], {0x30A1D: 0x830A1D}) == [test(1.0)]


def test_an_objective_its_built_quest_does_not_author_is_never_displayed():
    """GetObjectiveDisplayed 30 == 1 on a built quest authoring 10 and 20 never passes and == 0 always does; an
    authored objective, or a quest the form map lists no objectives for, stays to convert."""
    shown = CD.FNV.index('GetObjectiveDisplayed')
    test = lambda index, value: CD.parse(struct.pack('<B3xfIIIII', 0, value, shown, 0x1638F0, index, 0, 0).hex())
    form_map = {0x1638F0: 0x801, (CD.AUTHORED, 0x1638F0): frozenset({10, 20})}
    assert CD.without_absent([test(30, 1.0)], form_map) is None
    assert CD.without_absent([test(30, 0.0)], form_map) == []
    assert CD.absent(test(20, 1.0), form_map) is None
    assert CD.absent(test(30, 1.0), {0x1638F0: 0x801}) is None


def test_a_topic_a_script_says_is_built_as_a_scripted_topic():
    """Every topic a script says with SayWhenFree is picked, a top-level or Detection one too; GREETING (the
    greeting scene's) and a topic no script says are not."""
    dials = {'T1': {'DATA.Type': '0', 'EditorID': 'TourStop'}, 'T3': {'DATA.Type': '0', 'EditorID': 'Top', 'DATA.Flags': '2'},
             'T4': {'DATA.Type': '4', 'EditorID': 'StartCombatResponse'}, 'T5': {'DATA.Type': '0', 'EditorID': 'Unsaid'},
             '000000C8': {'DATA.Type': '0', 'EditorID': 'GREETING'}}
    said = {'tourstop', 'top', 'startcombatresponse', 'greeting'}
    assert SAY.script_said(dials, said) == {'T1', 'T3', 'T4'}
    assert facts('TES4Polyfill.SayWhenFree(akSpeakerRef, TourStop, None)').said == ['tourstop']


def test_a_said_topic_borrows_its_shared_lines_into_their_quest():
    """ArcadeThreeCard's only line is a GREETING line it shares: the copy is ArcadeThreeCard's, in that line's
    quest; a shared info that is the topic's own is not copied again."""
    dials = {'00168AD3': {'SharedInfoCount': '2', 'SharedInfo[0].Info': '001676c8', 'SharedInfo[1].Info': '00000001'}}
    lines = {'001676C8': {'FormID': '001676C8', 'ParentDIAL': '000000C8', 'QSTI.Quest': '0016117f'},
             '00000001': {'FormID': '00000001', 'ParentDIAL': '00168ad3', 'QSTI.Quest': '0016117F'}}
    copies = SAY.borrowed_lines(dials, {'00168AD3'}, lines)
    assert copies == {'0016117F': [{'FormID': '001676C8', 'ParentDIAL': '00168AD3', 'QSTI.Quest': '0016117f',
                                    SAY.SHARED: '00168AD3'}]}


def test_a_scripts_topic_property_names_the_topics_quests():
    """A player or Conversation topic names its DIAL quests; GREETING and a Radio topic name none."""
    dials = [{'FormID': '00126763', 'EditorID': 'NCRSnifferChallengePlayer', 'DATA.Type': '0', 'QuestCount': '1',
              'Quest[0]': '00126760'},
             {'FormID': '000000C8', 'EditorID': 'GREETING', 'DATA.Type': '0', 'QuestCount': '1', 'Quest[0]': '1'},
             {'FormID': '00000126', 'EditorID': 'RadioHello', 'DATA.Type': '7', 'QuestCount': '1', 'Quest[0]': '2'}]
    assert QS.topic_quests(dials) == {'ncrsnifferchallengeplayer': {0x126760}}


def test_a_test_of_the_player_names_fallout4s_own_player():
    """Target GetIsID Player == 1 (a HELLO for the player only) converts with no form map entry, as vanilla's 56
    such lines; an unbuilt actor's GetIsID still does not."""
    player = CD.parse('000000000000803f480000000700000000000000010000000000000000000000')
    assert SAY._fo4_condition(player, {}, {}) == (CD.FO4.index('GetIsID'), 0x7, 0, '', '')
    rec = {'Condition[0].Raw': '000000000000803f480000000700000000000000010000000000000000000000'}
    assert SAY.conditions_of(rec, {}, {}) == R.pack_ctda(0, 1.0, CD.FO4.index('GetIsID'), 0x7, 0, R.RUN_TARGET, 0, -1)
    other = CD.parse('000000000000803f4800000099990100000000000000000000000000')
    assert SAY._fo4_condition(other, {}, {}) is None


def test_a_global_property_takes_fallout4s_engine_global_beside_the_helper_globals():
    """GameHour fills from Fallout4.esm (0x38, as in FNV); only engine globals qualify; helper globals stay."""
    forms = SC.base_forms(1)
    assert SC.fill([('GlobalVariable', 'GameHour')], forms, 1) == {'GameHour': 0x38}
    assert all(fid < 0x800 for fid in SC.fo4_forms()['GlobalVariable'].values())
    assert set(HP.helper_forms(1)['GlobalVariable']) <= set(forms['GlobalVariable'])


def test_a_mopp_over_a_list_is_not_a_mesh_but_one_over_strips_is():
    """CookingStove's MOPP wraps a list (hull + MOPP mesh): its shapes convert one by one, not as one mesh."""
    strips = type('bhkPackedNiTriStripsShape', (), {})()
    mopp = type('bhkMoppBvTreeShape', (), {})
    over_strips, over_list = mopp(), mopp()
    over_strips.shape, over_list.shape = strips, type('bhkListShape', (), {})()
    assert CO.is_mesh(strips) and CO.is_mesh(over_strips) and not CO.is_mesh(over_list)


TRUCK = Path(__file__).resolve().parents[1] / 'export' / 'Fallout3.esm' / 'meshes' / 'vehicles' / 'truckarmy01.nif'
FNV_EXPORT = Path(__file__).resolve().parents[1] / 'export' / 'FalloutNV.esm'


@pytest.mark.skipif(not TRUCK.exists(), reason='needs the FO3 export')
def test_a_bare_mesh_in_a_list_converts_as_a_mopp_mesh_does():
    """FO3's truck lists a packed mesh with no MOPP: it converts as one.
    See: docs/fork/fo4_pipeline.md#mixed-collision
    """
    kinds = [kind for kind, _ in CS.convert(str(TRUCK)).nif.blocks]
    assert 'bhkListShape' in kinds and 'bhkNiTriStripsShape' in kinds


def test_moving_props_layer_body_takes_clutter_and_a_fixed_one_keeps_props():
    """A moving props (10) body is FO4 clutter (4); a fixed one stays props."""
    props = SimpleNamespace(layer=10, flags_and_part_number=0, unknown_short=0)
    assert CO.havok_filter(props, moving=True)[0] == 4 and CO.havok_filter(props)[0] == 10


def test_still_collision_gets_both_sides_once_and_moving_collision_keeps_one():
    """FacRmWallONLY01's inward faces: a fixed body adds each reversed face not already there; a dynamic one none."""
    a, b, c = (0, 0, 0), (1, 0, 0), (0, 1, 0)
    soup = ([(a, b, c), (a, c, b), (b, c, (1, 1, 0))], [1, 2, 3])
    tris, mats = CO.both_sides(soup, SimpleNamespace(motion_system=7))
    assert len(tris) == 4 and tris[3] == (b, (1, 1, 0), c) and mats == [1, 2, 3, 3]
    assert CO.both_sides(soup, SimpleNamespace(motion_system=4)) == soup


def test_a_water_phantom_is_left_out_of_the_collision():
    """A bhkSimpleShapePhantom on FNV's water layer (placeable water converts on its own) adds no block."""
    body = type('bhkSimpleShapePhantom', (), {'havok_col_filter': SimpleNamespace(layer=CO.FNV_WATER)})()
    phantom = SimpleNamespace(collision_object=SimpleNamespace(body=body))
    root = SimpleNamespace(collision_object=None, tree=lambda: [root, phantom])
    nif = SimpleNamespace(blocks=[('BSFadeNode', {'children': []})])
    CO.collision_nodes(nif, root, 0, 0)
    assert nif.blocks == [('BSFadeNode', {'children': []})]


def test_a_body_scaled_to_nothing_is_left_out_of_the_collision():
    """The Long 15 hides a gate's chain by its scale, 0: its body goes, and its place still reads (unturned)."""
    root, node = CO.NifFormat.NiNode(), CO.NifFormat.NiNode()
    root.add_child(node)
    node.translation.x, node.scale = 5.0, 0.0
    assert CO.node_transform(node, root) == ((5.0, 0.0, 0.0), CO.IDENTITY, 0.0)
    node.collision_object = CO.NifFormat.bhkCollisionObject()
    node.collision_object.body = CO.NifFormat.bhkRigidBody()
    node.collision_object.body.shape = CO.NifFormat.bhkBoxShape()
    nif = SimpleNamespace(blocks=[('BSFadeNode', {'children': []})])
    CO.collision_nodes(nif, root, 0, 0)
    assert nif.blocks == [('BSFadeNode', {'children': []})]


def test_a_body_whose_shape_is_empty_is_left_out_of_the_collision():
    """No shape, or a MOPP tree over none (Zion Trail's pillar LOD); a tree over a box is not empty."""
    tree = type('bhkMoppBvTreeShape', (), {'shape': None})()
    for shape in (None, tree):
        body = type('bhkRigidBody', (), {'shape': shape})()
        node = SimpleNamespace(collision_object=SimpleNamespace(body=body))
        root = SimpleNamespace(collision_object=None, tree=lambda node=node: [root, node])
        nif = SimpleNamespace(blocks=[('BSFadeNode', {'children': []})])
        CO.collision_nodes(nif, root, 0, 0)
        assert nif.blocks == [('BSFadeNode', {'children': []})]
    tree.shape = SimpleNamespace(radius=1.0)
    assert not CO.is_empty(tree)


def test_an_interiors_height_fog_takes_fnvs_fog_colour_not_the_templates():
    """QASmoke's green height fog showed in Doc's house (7,400 units up); both height-fog colours are FNV's fog."""
    keys = ('Ambient', 'Directional', 'Fog')
    cell = {f'XCLL.{k}{c}': v for k in keys for c, v in zip('RGB', (77, 62, 32))}
    cell.update({f'XCLL.{k}': 1 for k in ('FogNear', 'FogFar', 'DirectionalRotXY', 'DirectionalRotZ',
                                          'DirectionalFade', 'FogClipDist', 'FogPower')})
    out = CB.lighting(cell, bytes(range(136)))
    assert out[100:108] == bytes((77, 62, 32, 0)) * 2 and out[108:] == bytes(range(108, 136))
    assert struct.unpack_from('<f', out, 76)[0] == 1.0 and struct.unpack_from('<f', out, 32)[0] == 0.0
    assert struct.unpack_from('<f', out, 36)[0] == pytest.approx(IM.DISPLAY_GAMMA)


def test_an_interior_takes_the_fields_its_inherit_flags_name_from_its_lighting_template(monkeypatch):
    """Doc's house (LNAM 0x9F) showed its unused own fog (100-1,500) instead of its template's (64-5,000)."""
    data = bytes((31, 31, 45, 0, 32, 30, 21, 0, 73, 68, 48, 0)) + struct.pack('<2f2i3f', 64, 5000, 0, 267, 1, 5000, 0.84)
    monkeypatch.setattr(LT, 'inherit_flags', lambda: {0x103DF9: 0x9F})
    monkeypatch.setattr(LT, '_templates', lambda _: {'0008F58B': data})
    cell = {'FormID': '00103DF9', 'LTMP.LightingTemplate': '0008F58B', 'XCLL.FogNear': '100.0', 'XCLL.FogFar': '1500.0',
            'XCLL.FogPower': '0.6', 'XCLL.AmbientR': '47'}
    out = LT.resolved(Path('.'), cell)
    assert (out['XCLL.FogNear'], out['XCLL.FogFar'], out['XCLL.AmbientR']) == ('64.0', '5000.0', '31')
    assert out['XCLL.FogPower'] == '0.6'


def test_a_weathers_fog_colour_fills_fo4s_near_far_and_high_fogs_and_fog_power_is_gamma_scaled():
    """FNV fog colour lands in FO4 types 1, 12, 17 and 18; fog powers x 2.2, the rest of FNAM kept."""
    fnv = bytearray(240)
    fnv[24:40] = bytes((9, 9, 9, 0)) * 4
    out = WT.colour_table(bytes(608), bytes(fnv))
    assert all(out[t * 32:t * 32 + 32] == bytes((9, 9, 9, 0)) * 8 for t in (1, 12, 17, 18))
    assert out[2 * 32:3 * 32] == bytes(32)
    fog = WT.fog_table(struct.pack('<18f', *range(18)), struct.pack('<6f', 10, 20, 30, 40, 1, 2))
    assert struct.unpack('<18f', fog)[:6] == pytest.approx((10, 20, 30, 40, IM.DISPLAY_GAMMA, 2 * IM.DISPLAY_GAMMA))
    assert struct.unpack('<18f', fog)[6:] == tuple(range(6, 18))


def test_a_weathers_ambient_is_fnvs_at_that_time():
    """FO4 night (time 3) and late sunset (time 7, FNV sunset) take FNV's ambient of that time."""
    fnv = bytearray(240)
    fnv[72:88] = bytes((1, 1, 1, 0, 2, 2, 2, 0, 3, 3, 3, 0, 4, 4, 4, 0))
    assert WT.ambient_color(bytes(fnv), 3) == bytes((4, 4, 4, 0))
    assert WT.ambient_color(bytes(fnv), 7) == bytes((3, 3, 3, 0))


def test_a_region_emittance_weather_takes_fnvs_sunlight_at_each_fo4_time_of_day():
    """FO4's eight times take FNV's four (early/late sunrise and sunset as sunrise and sunset) in two entries."""
    fnv = bytearray(240)
    fnv[4 * 24:4 * 24 + 16] = bytes((1, 1, 1, 0, 2, 2, 2, 0, 3, 3, 3, 0, 4, 4, 4, 0))
    out = WT.colour_table(bytes(range(256)) * 2 + bytes(96), bytes(fnv), EM.SUNLIGHT)
    expected = b''.join(bytes((t, t, t, 0)) for t in (1, 2, 3, 4, 1, 1, 3, 3))
    assert out[4 * 32:5 * 32] == expected == out[9 * 32:10 * 32]
    assert out[:4 * 32] == (bytes(range(256)) * 2)[:4 * 32]


def test_a_fixed_exposure_shows_middle_grey_and_shadows_as_fnv_and_rolls_highlights_off():
    """FO4's curve at the pinned exposure: middle grey at FNV's 0.459, shadows close, white under 1 for bloom."""
    tonemap_e, grey = 0.02, 0.18
    exposure = IM.fixed_exposure(tonemap_e, grey)
    shown = IM.fo4_display(exposure * np.array([0.01, 0.18, 1.0]), tonemap_e)
    assert exposure == pytest.approx(1.46, abs=0.01)
    assert shown == pytest.approx([0.13, 0.459, 0.80], abs=0.01)


def test_the_lut_grades_only_saturation_and_tint(tmp_path):
    """An FNV cinematic with every flag set: contrast and brightness don't reach the LUT; grey takes the tint."""
    dnam = bytearray(152)
    struct.pack_into('<8fI', dnam, IM.CINEMATIC, 0.5, 0.2, 2.0, 3.0, 1.0, 0.5, 0.0, 0.5, 15)
    grading = IM.cinematic(bytes(dnam))
    assert grading == IM.Cinematic(0.5, (1.0, 0.5, 0.0), 0.5)
    grey = IM.grade(np.array([0.4, 0.4, 0.4]), grading)
    assert grey == pytest.approx([0.4, 0.3, 0.2])
    rel = IM.write_lut(grading, 'Test', tmp_path)
    assert (tmp_path / 'Textures' / rel.replace('\\', '/')).stat().st_size == 128 + 16 * 256 * 3


def test_a_portal_names_its_rooms_by_fo4_id_and_a_room_keeps_its_bounds(monkeypatch):
    """XPOD's two rooms are renumbered; a portal drops XMBO; a room marker keeps XMBO before XPRM; XRGD carries."""
    raw = {0x5A: {b'XPOD': struct.pack('<2I', 0x57, 0x58), b'XPRM': b'p' * 32, b'XMBO': b'b' * 12},
           0x57: {b'XPRM': b'p' * 32, b'XMBO': b'b' * 12}, 0x99: {b'XRGD': b'r' * 28}}
    monkeypatch.setattr(PL, 'fields', lambda: {fid: list(found.items()) for fid, found in raw.items()})
    ids = {'00000057': 0x03000057, '00000058': 0x03000058}
    assert PL.placement(0x5A, ids) == (pack_subrecord('XPRM', b'p' * 32)
                                       + pack_subrecord('XPOD', struct.pack('<2I', 0x03000057, 0x03000058)))
    assert PL.placement(0x57, ids) == pack_subrecord('XMBO', b'b' * 12) + pack_subrecord('XPRM', b'p' * 32)
    assert PL.placement(0x99, ids) == pack_subrecord('XRGD', b'r' * 28) and PL.placement(0x1, ids) == b''


def test_a_room_keeps_its_linked_rooms_by_fo4_id_sorted_and_counted(monkeypatch):
    """XRMR then XLRM after XPRM; the links renumbered and sorted, one not built dropped, XRMR's count matching."""
    links = [(b'XLRM', struct.pack('<I', fid)) for fid in (0x1058, 0x1057, 0x1059)]
    raw = {0x105B: [(b'XMBO', b'b' * 12), (b'XPRM', b'p' * 32), (b'XRMR', bytes([3, 0, 1, 0])), *links]}
    monkeypatch.setattr(PL, 'fields', lambda: raw)
    ids = {'00001057': 0x03000090, '00001058': 0x03000010}
    assert PL.placement(0x105B, ids) == (pack_subrecord('XMBO', b'b' * 12) + pack_subrecord('XPRM', b'p' * 32)
                                       + pack_subrecord('XRMR', bytes([2, 0, 1, 0]))
                                       + pack_subrecord('XLRM', struct.pack('<I', 0x03000010))
                                       + pack_subrecord('XLRM', struct.pack('<I', 0x03000090)))


def test_a_trigger_box_keeps_its_primitive_but_no_room_bound(monkeypatch):
    """A trigger's or an acoustic space's box is no room: no XMBO; a room marker's keeps it."""
    monkeypatch.setattr(PL, '_activators', lambda: frozenset({0xACAC}))
    monkeypatch.setattr(PL, '_spaces', lambda: frozenset({0xA5BC}))
    trigger, space, room = ([(b'NAME', struct.pack('<I', base)), (b'XMBO', b'b' * 12), (b'XPRM', b'p' * 32)]
                            for base in (0xACAC, 0xA5BC, 0x1F))
    assert not PL._room_bound(trigger) and not PL._room_bound(space) and PL._room_bound(room)


def test_a_trigger_box_is_on_the_trigger_layer(monkeypatch):
    """An activator's primitive gets XTRI 12 (L_TRIGGER) after its activate parent; a room marker's gets none."""
    monkeypatch.setattr(PL, '_activators', lambda: frozenset({0xACAC}))
    trigger = [(b'NAME', struct.pack('<I', 0xACAC)), (b'XPRM', b'p' * 32), (b'XAPD', b'\1')]
    room = [(b'NAME', struct.pack('<I', 0x1F)), (b'XPRM', b'p' * 32)]
    assert PL._trigger(trigger) and not PL._trigger(room) and not PL._trigger(trigger[:1])
    found = [trigger[1], (b'XTRI', PL.TRIGGER_LAYER), trigger[2]]
    monkeypatch.setattr(PL, 'fields', lambda: {0x1: found})
    assert PL.placement(0x1, {}) == (pack_subrecord('XPRM', b'p' * 32) + pack_subrecord('XAPD', b'\1')
                                     + pack_subrecord('XTRI', struct.pack('<I', 12)))


def test_a_primitive_keeps_the_collision_layer_its_author_wrote(monkeypatch):
    """A collision marker's XTRI goes over by FO4's number and stays off where none was written; a trigger keeps
    only the projectile zone's, any other (22 and 21 are people's in FO3) being L_TRIGGER."""
    monkeypatch.setattr(PL, '_activators', lambda: frozenset({0xACAC}))

    def layer(base, own):
        """The XTRI number a primitive of `base` gets when the source wrote `own`."""
        written = [(b'XTRI', struct.pack('<I', own))] if own is not None else []
        got = PL._layer([(b'NAME', struct.pack('<I', base)), (b'XPRM', b'p' * 32), *written])
        return got and struct.unpack('<I', got)[0]

    assert [layer(0x21, own) for own in (None, 1, 3, 22, 27, 32)] == [None, 1, 3, 22, 27, 35]
    assert [layer(0xACAC, own) for own in (None, 12, 21, 22, 23)] == [12, 12, 12, 12, 23]


def test_a_light_keeps_fnvs_falloff_and_fov_and_a_slow_flicker_moves_at_half_speed():
    """Falloff exponent and FOV are FNV's; flicker slow (0x40) doubles the period; a steady light does not move."""
    rec = {'DATA.Radius': '256', 'DATA.Color.R': '255', 'DATA.Color.G': '200', 'DATA.Color.B': '100',
           'DATA.Flags': str(0x40), 'DATA.FalloffExponent': '2.0', 'DATA.FOV': '60.0'}
    assert CB.light_data(rec) == (256, (255, 200, 100), CB.LIGHT_BASE | 0x8, 2.0, 60.0, (0.66, 0.45, 8.0))
    assert CB.light_data(dict(rec, **{'DATA.Flags': '0'}))[5] == CB.STEADY
    assert CB.light_data(dict(rec, **{'DATA.Flags': str(0x80)}))[5] == (0.33, 0.45, 0.0)


def test_a_locked_reference_keeps_its_level_and_key_and_an_unlocked_one_gets_no_lock():
    """FNV XLOC level 0 (very easy) stays 0, FO4's novice; the key is made through items; no XLOC, no lock."""
    builder = SimpleNamespace(items=SimpleNamespace(item=lambda fid: 0x0300ABCD if fid == 0xABCD else None),
                              counts=Counter())
    ref = {'XLOC.Level': '0', 'XLOC.Key': '0000ABCD', 'XLOC.Flags': '4'}
    assert CB._lock(builder, ref) == pack_subrecord('XLOC', struct.pack('<B3xIB3xI', 0, 0x0300ABCD, 4, 0))
    assert CB._lock(builder, {}) == b'' and builder.counts['locked references'] == 1


def test_an_inaccessible_door_takes_fo4s_inaccessible_lock_and_flag():
    """A door flagged Inaccessible (0x100) gets XLOC level 254 over its own lock, and the flag; another type doesn't."""
    builder = SimpleNamespace(fnv_types={0x10: 'DOOR', 0x11: 'STAT'}, counts=Counter(), readables=None)
    door = {'RecordFlags': '256', 'NAME': '00000010', 'XLOC.Level': '100'}
    assert CB._lock(builder, door) == pack_subrecord('XLOC', struct.pack('<B3xIB3xI', 254, 0, 0, 0))
    assert not CB.inaccessible(builder, dict(door, NAME='00000011'))
    flags = struct.unpack_from('<I', R.pack_refr(1, 2, (0, 0, 0), (0, 0, 0), shut=True), 8)[0]
    assert flags == 0x400 | 0x100


def test_the_census_flags_an_unrouted_type_and_a_missing_target():
    """A type with no route and a route to a type Fallout 4 lacks are both problems."""
    fo4 = {target for target, _ in RT.ROUTES.values() if target}
    assert C.problems(set(RT.ROUTES), fo4) == []
    assert C.problems({'ZZZZ'}, fo4 - {'COBJ'}) == ['ZZZZ: no route', 'RCPE: target COBJ is not a Fallout 4 type']


def test_painted_layers_become_shares_that_never_pass_one():
    """A layer's share is its opacity times what the layers above leave showing."""
    shares = LL.layer_weights([{0: 1.0, 1: 0.5}, {0: 0.5}])
    assert shares == [{0: 0.5, 1: 0.5}, {0: 0.5}]


def test_land_is_read_once_when_first_used_and_dropped_after_the_worlds(monkeypatch):
    """Every Exterior of an export shares one land lookup made on first use; after drop_land() the next use makes
    it again."""
    reads = []
    monkeypatch.setattr(EX, 'RecordFinder', lambda export_dir, sig, key: reads.append(sig) or {key: export_dir})
    first, second = EX.Exterior.__new__(EX.Exterior), EX.Exterior.__new__(EX.Exterior)
    first.export_dir = second.export_dir = Path('export')
    assert reads == [] and 'ParentCELL' in first.land and second.land is first.land and reads == ['LAND']
    EX.drop_land()
    assert first.land and reads == ['LAND', 'LAND']
    EX.drop_land()


def test_texture_zero_draws_fnvs_default_land_texture_not_fo4s():
    """FNV draws DirtWasteland01 for texture 0 and a quadrant without a base; FO4's own default is the pale,
    grassless CommonwealthDefault01. Texture 0 becomes the lowest FNV LTEX using FNV's default; a second
    worldspace reuses the first's LTEX instead of writing it again."""
    ext = EX.Exterior.__new__(EX.Exterior)
    ext.textures = {'00015457': {'ICON': 'DirtWasteland01.dds'}, '00000A8A': {'ICON': 'DirtWasteland01.dds'},
                    '00020524': {'ICON': 'DirtPathWasteland01.dds'}}
    builder, written = SimpleNamespace(land_textures={}), []
    ext._write_ltex = lambda builder, rec, data_dir: written.append(rec) or 0x03000A8A
    assert ext._ltex(builder, '00000000', None) == 0x03000A8A and ext._ltex(builder, None, None) == 0x03000A8A
    other = EX.Exterior.__new__(EX.Exterior)
    other.textures, other._write_ltex = ext.textures, ext._write_ltex
    assert other._ltex(builder, '00000A8A', None) == 0x03000A8A
    assert written == [ext.textures['00000A8A']]


def test_a_land_layer_with_no_share_is_left_out_and_the_next_takes_its_number():
    """A kept texture whose shares are all under MIN_SHARE writes no ATXT/VTXT (vanilla's 37,020 LANDs have none;
    Black Landscape Fix strips them as invalid); the layer after it is numbered 0; counted."""
    ext = EX.Exterior.__new__(EX.Exterior)
    ext._ltex = lambda builder, texture, data_dir: int(texture, 16)
    builder = SimpleNamespace(counts=Counter(), fnv_id=lambda fid: 0x01000800)
    full, empty, half = (np.full(LL.QUAD_POINTS, s) for s in (1.0, 0.0, 0.5))
    mix = {q: [('10', full), ('20', empty), ('30', half)] for q in range(4)}
    subs = list(_fo4_subrecords(ext._land(builder, {'FormID': '00000800'}, mix, None)[24:]))
    atxt = [struct.unpack('<IBBH', d) for tag, d in subs if tag == b'ATXT']
    assert atxt == [(0x30, q, 0, 0) for q in range(4)] and sum(tag == b'VTXT' for tag, _ in subs) == 4
    assert builder.counts['land alpha layers left out (no share)'] == 4


def _fo4_subrecords(raw: bytes):
    """(tag, data) of packed subrecords `raw`."""
    at = 0
    while at < len(raw):
        tag, size = raw[at:at + 4], struct.unpack_from('<H', raw, at + 4)[0]
        yield tag, raw[at + 6:at + 6 + size]
        at += 6 + size


def _mixes(left: dict, right: dict) -> dict:
    """A cell: bottom quadrants `left`, `right` ({texture: share}), top ones 'a'."""
    flat = lambda shares: {t: np.full(LL.QUAD_POINTS, s) for t, s in shares.items()}
    return {(0, 0): {0: flat(left), 1: flat(right), 2: flat({'a': 1.0}), 3: flat({'a': 1.0})}}


def test_a_base_change_at_a_quadrant_border_is_averaged_on_the_shared_vertices():
    """FNV switches base at a border; both quadrants' shared vertices take the average mix, so FO4 shows no seam."""
    mixes = LL.blend_borders(_mixes({'a': 1.0}, {'b': 1.0}))
    left, right = mixes[(0, 0)][0], mixes[(0, 0)][1]
    edge = [p for p in range(LL.QUAD_POINTS) if p % LL.SIDE == LL.SIDE - 1 and p // LL.SIDE < LL.SIDE - 1]
    assert all(left[t][p] == right[t][p - LL.SIDE + 1] == 0.5 for p in edge for t in 'ab')
    assert left['a'][0] == 1.0 and right['b'][LL.SIDE - 1] == 1.0


def test_a_quadrant_keeps_its_four_heaviest_textures_and_shared_vertices_still_match():
    """FO4 draws 4 textures a quadrant; the fifth is dropped, shares sum to 1, and both sides of a border agree."""
    mixes = LL.blend_borders(_mixes({'a': 0.4, 'b': 0.3, 'c': 0.15, 'd': 0.1, 'e': 0.05}, {'a': 1.0}))
    limited = LL.limit_textures(mixes)[(0, 0)]
    left, right = dict(limited[0]), dict(limited[1])
    assert [t for t, _ in limited[0]] == ['a', 'b', 'c', 'd'] and np.allclose(sum(left.values()), 1.0)
    border = LL.SIDE - 1
    assert all(abs(left.get(t, np.zeros(1))[border] - right.get(t, np.zeros(1))[0]) < 1e-9 for t in 'abcd')


def _land(base: str, painted: str, opacity: float) -> dict:
    """An FNV LAND record: quadrant 0 on `base` with `painted` at `opacity` on its first 20 vertices."""
    rec = {'LayerCount': '2', 'Layer[0].Type': 'BASE', 'Layer[0].BTXT.Quadrant': '0', 'Layer[0].BTXT.Texture': base,
           'Layer[1].Type': 'ALPHA', 'Layer[1].ATXT.Quadrant': '0', 'Layer[1].ATXT.Layer': '0',
           'Layer[1].ATXT.Texture': painted, 'Layer[1].VTXTCount': '20', 'VHGT.Offset': '0'}
    rec.update({f'Layer[1].VT[{v}].Pos': str(v) for v in range(20)})
    rec.update({f'Layer[1].VT[{v}].Opacity': str(opacity) for v in range(20)})
    return rec


def test_the_land_texture_step_is_kept_in_the_work_cache(tmp_path, monkeypatch):
    """land_textures gives limit_textures(blend_borders()) of the quadrant mixes; a height change reuses the kept
    value, a layer change makes it again."""
    monkeypatch.setattr(WC, 'CACHE', tmp_path)
    lands = {(0, 0): _land('00000A01', '00000A02', 0.5), (1, 0): _land('00000A03', '00000A02', 0.25), (2, 0): None}
    direct = LL.limit_textures(LL.blend_borders({g: LL.quadrant_mix(r) for g, r in lands.items() if r}))
    assert pickle.dumps(LL.land_textures(lands)) == pickle.dumps(direct)
    made = []
    monkeypatch.setattr(LL, 'blend_borders', lambda mixes: made.append(1) or mixes)
    lands[(0, 0)]['VHGT.Offset'] = '8'
    assert pickle.dumps(LL.land_textures(lands)) == pickle.dumps(direct) and not made
    lands[(0, 0)]['Layer[1].VT[3].Opacity'] = '0.75'
    LL.land_textures(lands)
    assert made == [1]


def test_only_references_written_as_themselves_are_linked_to():
    """References on an unconverted base or split into parts are not built, but one scripts can name leaves a marker."""
    parts = CB.Parts(set())
    parts.parts = {0x20: []}
    builder = SimpleNamespace(parts=parts, base=lambda fid: None if fid == 0x30 else fid)
    refs = [{'FormID': f'{i:08X}', 'NAME': f'{base:08X}'} for i, base in ((1, 0x10), (2, 0x20), (3, 0x30))]
    refs.append({'FormID': '00000004', 'NAME': '00000020', 'EditorID': 'CampREF', 'RecordFlags': '1024'})
    assert [r['FormID'] for r in CB._built(builder, refs)] == ['00000001', '00000004']


def test_scripted_items_carry_their_vmad_between_edid_and_bounds():
    """Containers, misc items and keys take a VMAD right after EDID, as vanilla's scripted bases do."""
    vmad = b'\x06\x00\x02\x00\x00\x00'
    records = (R.pack_cont(0x801, 'Box', '', 'm.nif', (0,) * 6, [], 0, 0.0, vmad=vmad),
               R.pack_misc(0x802, 'Cap', '', 'm.nif', (0,) * 6, 1, 0.0, vmad=vmad),
               R.pack_keym(0x803, 'Key', '', 'm.nif', (0,) * 6, 1, 0.0, vmad=vmad))
    for record in records:
        tags = [t for t, _ in subrecords(record[24:])]
        assert tags[:3] == [b'EDID', b'VMAD', b'OBND'] and dict(subrecords(record[24:]))[b'VMAD'] == vmad
    assert b'VMAD' not in dict(subrecords(R.pack_misc(0x804, 'Plain', '', 'm.nif', (0,) * 6, 1, 0.0)[24:]))


def test_a_global_comparison_keeps_its_flag_and_names_the_converted_global():
    """The value field's FNV global becomes the FO4 one; an unconverted global or a plain value is handled apart."""
    raw = struct.pack('<B3xIIIIII', 0x24, 0x00012345, 0, 0, 0, 0, 0).hex()
    cond = CD.parse(raw)
    flag, value = CD.fo4_value(cond, {0x12345: 0x03012345})
    assert flag == CD.USE_GLOBAL and struct.pack('<f', value) == struct.pack('<I', 0x03012345)
    assert CD.fo4_value(cond, {}) is None
    plain = CD.parse(struct.pack('<B3xfIIIII', 0x20, 2.5, 0, 0, 0, 0, 0).hex())
    assert CD.fo4_value(plain, {}) == (0, 2.5)


def test_every_fnv_global_is_written_except_the_engine_globals_fo4_shares(tmp_path, monkeypatch):
    """Own globals keep FNV's id, type and value, dropping FNV's Constant flag; GameHour stays Fallout4.esm's."""
    records = [{'FormID': '00012345', 'EditorID': 'MyGlobal', 'FNAM.Type': 'l', 'FLTV.Value': '3.0', 'RecordFlags': '64'},
               {'FormID': '00000038', 'EditorID': 'GameHour', 'FNAM.Type': 'f', 'FLTV.Value': '8.0', 'RecordFlags': '0'}]
    monkeypatch.setattr(GL, 'export_records', lambda *_: records)
    monkeypatch.setattr(GL, 'fo4_forms', lambda: {'GlobalVariable': {'GameHour': 0x38}})
    written = []
    builder = SimpleNamespace(fnv_id=lambda fid: 0x03000000 | int(fid, 16), counts=Counter(),
                              writer=SimpleNamespace(add_record=lambda sig, raw: written.append(raw)))
    assert GL.write_all(builder, tmp_path) == {0x12345: 0x03012345, 0x38: 0x38}
    (record,) = written
    assert struct.unpack_from('<I', record, 8)[0] == 0 and struct.unpack_from('<I', record, 12)[0] == 0x03012345
    subs = dict(subrecords(record[24:]))
    assert subs[b'EDID'] == b'FNV_MyGlobal\0' and subs[b'FNAM'] == b'l' and struct.unpack('<f', subs[b'FLTV'])[0] == 3.0


def test_a_faction_keeps_relations_to_factions_ranks_and_maps_its_flags():
    """Hidden, special combat and track crime map to FO4 bits; a race relation is dropped; an owner can own."""
    subs = [(b'EDID', b'GSFaction\0'), (b'FULL', b'Goodsprings\0'),
            (b'XNAM', struct.pack('<IiI', 0x10, 20, 2)), (b'XNAM', struct.pack('<IiI', 0x99, -10, 1)),
            (b'DATA', bytes([0x05, 0x01, 0, 0])), (b'RNAM', struct.pack('<I', 0)), (b'MNAM', b'Sheriff\0'),
            (b'INAM', b'icon.dds\0')]
    record = FA.faction_record(0x03000801, subs, {0x10: 0x03000010}, owner=True)
    found = list(subrecords(record[24:]))
    assert [t for t, _ in found] == [b'EDID', b'FULL', b'XNAM', b'DATA', b'CRVA', b'RNAM', b'MNAM', b'VENV']
    data = dict(found)
    assert struct.unpack('<IiI', data[b'XNAM']) == (0x03000010, 20, 2)
    assert struct.unpack('<I', data[b'DATA'])[0] == 0x1 | 0x2 | FA.TRACK_CRIME | FA.CAN_BE_OWNER
    assert data[b'CRVA'] == FA.CRIME_VALUES[True] and data[b'EDID'] == b'FNV_GSFaction\0'


def test_the_crime_faction_is_the_first_reputed_track_crime_faction_else_the_first():
    """NCR before its armor faction (no reputation); else the first listed; never a faction it is not a member of."""
    track, plain = (b'DATA', bytes([0, 0x01, 0, 0])), (b'DATA', bytes(4))
    order = FA.crime_order([(0x10, [track]), (0x11, [track, (b'WMI1', bytes(4))]), (0x12, [plain]), (0x13, [track])])
    assert order == {0x10: 1, 0x11: 0, 0x13: 1}
    factions = {fnv: 0x03000000 | fnv for fnv in (0x10, 0x11, 0x12, 0x13)}

    def npc(*listed):
        """An exported actor in `listed` [(faction, rank)]."""
        rec = {'FactionCount': str(len(listed))}
        for i, (fnv, rank) in enumerate(listed):
            rec.update({f'Faction[{i}].FormID': f'{fnv:08X}', f'Faction[{i}].Rank': str(rank)})
        return rec
    assert FA.crime_faction(npc((0x12, 0), (0x10, 0), (0x11, 0)), factions, order) == 0x03000011
    assert FA.crime_faction(npc((0x13, 0), (0x10, 0)), factions, order) == 0x03000013
    assert FA.crime_faction(npc((0x11, -1), (0x10, 0)), factions, order) == 0x03000010
    assert FA.crime_faction(npc((0x12, 0)), factions, order) == 0 == FA.crime_faction({}, factions, order)


def test_the_factions_edit_writes_the_crime_faction_in_xedits_place_and_drops_the_bodys():
    """SNAMs follow ACBS, CRIF goes before QNAM; with no crime faction the body's own CRIF goes."""
    body = b''.join(pack_subrecord(t, d) for t, d in (('ACBS', b'a'), ('DOFT', b'b'), ('CRIF', b'c' * 4), ('QNAM', b'q')))
    edited = list(subrecords(N.with_factions(pack_subrecord('SNAM', b's' * 5), 0x03000011)(body)))
    assert [t for t, _ in edited] == [b'ACBS', b'SNAM', b'DOFT', b'CRIF', b'QNAM']
    assert dict(edited)[b'CRIF'] == struct.pack('<I', 0x03000011)
    assert [t for t, _ in subrecords(N.with_factions(b'')(body))] == [b'ACBS', b'DOFT', b'QNAM']


def test_an_owner_converts_to_fo4s_twelve_bytes_and_an_unconverted_one_drops_its_rank(monkeypatch):
    """A converted owner keeps its rank; an owner not converted drops both XOWN and XRNK."""
    found = [(b'XOWN', struct.pack('<I', 0x500)), (b'XRNK', struct.pack('<i', 2))]
    monkeypatch.setattr(PL, 'fields', lambda: {0x900: found})
    kept = dict(subrecords(PL.placement(0x900, {}, {0x500: 0x03000500})))
    assert kept[b'XOWN'] == struct.pack('<I', 0x03000500) + bytes(8) and kept[b'XRNK'] == struct.pack('<i', 2)
    assert PL.placement(0x900, {}, {}) == b''


def test_a_map_marker_keeps_its_name_flags_radius_and_fo4_type_but_other_refs_drop_tnam(monkeypatch):
    """FNV's Settlement type (2) is FO4's (13); a TNAM on a reference with no XMRK is not a map marker's."""
    marker = [(b'XRDS', struct.pack('<f', 2000.0)), (b'XMRK', b''), (b'FNAM', b'\x01'), (b'FULL', b'Goodsprings\0'),
              (b'TNAM', b'\x02\x00')]
    monkeypatch.setattr(PL, 'fields', lambda: {0x901: marker, 0x902: [(b'TNAM', b'\x05\x00'), (b'XRDS', bytes(4))]})
    kept = list(subrecords(PL.placement(0x901, {})))
    assert [t for t, _ in kept] == [b'XRDS', b'XMRK', b'FNAM', b'FULL', b'TNAM'] and dict(kept)[b'TNAM'] == b'\x0d\x00'
    assert PL.placement(0x902, {}) == b''


def test_a_point_is_inside_a_region_polygon_by_the_even_odd_rule():
    """A square region holds its centre and not a point past its edge."""
    square = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]
    assert LO.inside(square, 5.0, 5.0) and not LO.inside(square, 15.0, 5.0)


def test_an_interior_takes_the_location_of_the_exterior_door_leading_in_and_passes_it_on():
    """Outside door A (in the region) leads into cell X; X's door leads into Y; both take A's location."""
    locations = LO.Locations.__new__(LO.Locations)
    locations.root, locations.regions = 1, [(2, [[(0.0, 0.0), (100.0, 0.0), (100.0, 100.0), (0.0, 100.0)]])]
    a = {'FormID': '0A', 'ParentCELL': 'W', 'XTEL.Door': '0B', 'PosX': '50', 'PosY': '50'}
    refs = [a, {'FormID': '0B', 'ParentCELL': 'X', 'XTEL.Door': '0A'},
            {'FormID': '0C', 'ParentCELL': 'X', 'XTEL.Door': '0D'}, {'FormID': '0D', 'ParentCELL': 'Y', 'XTEL.Door': '0C'}]
    places = locations.interiors(refs, [a], [{'FormID': 'X'}, {'FormID': 'Y'}, {'FormID': 'Z'}])
    assert places == {'X': 2, 'Y': 2}


def test_a_masters_interior_keeps_its_location_and_gives_it_to_a_new_room(monkeypatch):
    """A mod's build finds no way in from outside: master cell 10 keeps 0x5, and the mod's cell 20 behind it takes it."""
    cell = pack_subrecord('EDID', b'A\0') + pack_subrecord('XLCN', struct.pack('<I', 5))
    monkeypatch.setattr(LO, 'master_records', lambda _paths, wanted, _masters: {fid: (0, cell) for fid in wanted})
    builder = SimpleNamespace(built=['FalloutNV.esm'], masters=[], in_masters=frozenset({0x10}), fnv_id=lambda f: int(f, 16))
    refs = [{'FormID': '0C', 'ParentCELL': '10', 'XTEL.Door': '0D'}, {'FormID': '0D', 'ParentCELL': '20', 'XTEL.Door': '0C'}]
    interiors = [{'FormID': '10'}, {'FormID': '20'}, {'FormID': '30'}]
    assert LO.with_masters(builder, refs, interiors, {}) == {'10': 5, '20': 5}
    assert LO.with_masters(builder, refs, interiors, {'10': 9, '30': 8}) == {'10': 5, '20': 5, '30': 8}
    builder.in_masters = None
    assert LO.with_masters(builder, refs, interiors, {'30': 8}) == {'30': 8}


def test_an_encounter_zone_gains_fo4s_location_and_maximum_level_slots():
    """FNV's owner, rank, minimum level and flags in FO4's DATA order, owner through the converted forms; its id
    is known (zone_ids) before it is written, so conditions testing GetInZone convert."""
    written = []
    builder = SimpleNamespace(fnv_id=lambda fid: 0x03000000 | int(fid, 16), counts=Counter(),
                              writer=SimpleNamespace(add_record=lambda sig, raw: written.append(raw)))
    rec = {'FormID': '000D6FB0', 'EditorID': 'BisonSteve', 'DATA.Owner': '00000500', 'DATA.Rank': '1',
           'DATA.MinLevel': '2', 'DATA.Flags': '1'}
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(LO, 'export_records', lambda *_: [rec])
        builder.zones = LO.zone_ids(builder, None)
        assert builder.zones == {0xD6FB0: 0x030D6FB0}
        LO.encounter_zones(builder, None, {0x500: 0x03000500})
    assert written[0][12:16] == struct.pack('<I', 0x030D6FB0)
    data = dict(subrecords(written[0][24:]))[b'DATA']
    assert struct.unpack('<IIbbBb', data) == (0x03000500, 0, 1, 2, 1, 0)


def test_a_package_schedule_stores_any_month_as_zero_and_its_hours_in_minutes():
    """Months shift by one, 22x8 is 480 minutes, day -1 (dumped 255) is any."""
    rec = {'PSDT.Month': '-1', 'PSDT.DayOfWeek': '-1', 'PSDT.Date': '0', 'PSDT.Time': '22', 'PSDT.Duration': '8'}
    assert struct.unpack('<bbbbb3xi', PK.schedule(rec)) == (0, -1, 0, 22, -1, 480)
    assert PK.schedule({**rec, 'PSDT.Date': '255'}) == PK.schedule(rec)


def test_packages_go_right_after_aidt_in_place_of_the_bodys():
    """All 1,120 vanilla NPCs with packages list them after AIDT; a body's own PKIDs are dropped."""
    subs = pack_subrecord('AIDT', b'\0' * 4) + pack_subrecord('PKID', b'\1\0\0\0') + pack_subrecord('KSIZ', b'\0' * 4)
    tags = [(t, d) for t, d in subrecords(R.packages_edit([7, 8])(subs))]
    assert [t for t, _ in tags] == [b'AIDT', b'PKID', b'PKID', b'KSIZ']
    assert [struct.unpack('<I', d)[0] for t, d in tags if t == b'PKID'] == [7, 8]


def test_a_force_greet_only_a_quest_script_names_is_made_before_the_greeting(tmp_path):
    """VMS40's quest script names Markland's Dialogue package, filled only with the quest record: it is made
    first, so the greeting takes its topic; the script's other properties are left to the fill."""
    (tmp_path / 'FALLOUTNV_VMS40TimerSCRIPT.psc').write_text(
        'Package Property VBSLtMarklandTrainingGreet Auto\nPackage Property VMS40Sandbox Auto\n', encoding='utf-8')
    packages = PK.Packages.__new__(PK.Packages)
    packages.packs = {'00142AB1': {'PKDT.Type': '15'}, '00142AB2': {'PKDT.Type': '12'}}
    packages.by_name = {'vbsltmarklandtraininggreet': '00142AB1', 'vms40sandbox': '00142AB2'}
    made = []
    packages.named = made.append
    scripts = SimpleNamespace(dir=tmp_path, name=lambda scpt: 'FALLOUTNV_VMS40TimerSCRIPT')
    packages.named_by_quests(scripts, [{'EditorID': 'VMS40', 'SCRI': '00139B8E'}])
    assert made == ['VBSLtMarklandTrainingGreet']


def test_an_in_cell_sleep_goes_to_the_npcs_own_bed_else_an_unowned_one():
    """Chet's sleep in his store takes the mattress he owns; another NPC takes the unowned bed."""
    packages = PK.Packages.__new__(PK.Packages)
    packages.beds = {0x1057F1: [(0x100, 0), (0x200, 0x104C78)]}
    rec = {'PLDT.Type': '1', 'PLDT.Location': '001057F1'}
    assert packages._bed(rec, 0x104C78) == 0x200
    assert packages._bed(rec, 0x999) == 0x100


def test_a_sandbox_copy_takes_each_allow_from_fnvs_no_flag():
    """Primm residents (no flags) may sit and use idle markers; Chet's No Sleeping turns only sleeping off."""
    packages = PK.Packages.__new__(PK.Packages)
    packages.slots = {'Sandbox': {'Allow Eating': 1, 'Allow Sleeping': 2, 'Allow Conversation': 3,
                                  'Allow Idle Markers': 4, 'Allow Sitting': 5, 'Allow Special Furniture': 6,
                                  'Allow Wandering': 7}}
    residents = packages._values({'PKDT.Type': '12', 'PKDT.TypeFlags': '0'}, 'Sandbox')
    chet = packages._values({'PKDT.Type': '12', 'PKDT.TypeFlags': '2'}, 'Sandbox')
    assert set(residents.values()) == {b'\1'} and len(residents) == 7
    assert chet[2] == b'\0' and chet[5] == b'\1'
    assert packages._values({'PKDT.Type': '9', 'PKDT.TypeFlags': '1'}, 'Sandbox') == {}
    assert packages._values({'PKDT.Type': '12', 'PKDT.TypeFlags': '0'}, 'Travel') == {}
    guard = packages._values({'PKDT.Type': '14', 'PKDT.TypeFlags': '0'}, 'Sandbox')
    assert [slot for slot, allow in guard.items() if allow == b'\1'] == [7] and len(guard) == 7


def test_a_guard_or_ambush_goes_to_its_location_out_of_combat():
    """The CG02 radroach's Guard (radius 180) wanders at its marker as a Sandbox; a Guard or Ambush without a radius
    travels there. None is a HoldPosition, which FO4 runs only in combat."""
    packages = PK.Packages.__new__(PK.Packages)
    roach = {'PKDT.Type': '14', 'PLDT.Type': '0', 'PLDT.Location': '0009DEC9', 'PLDT.Radius': '180'}
    assert packages._plan(roach, {0x9DEC9: 0x55}, 0) == ('Sandbox', struct.pack('<iIi', 0, 0x55, 180))
    assert packages._plan({**roach, 'PLDT.Radius': '0'}, {0x9DEC9: 0x55}, 0)[0] == 'Travel'
    assert packages._plan({**roach, 'PKDT.Type': '9', 'PLDT.Radius': '0'}, {0x9DEC9: 0x55}, 0)[0] == 'Travel'
    assert packages._plan({**roach, 'PKDT.Type': '9'}, {0x9DEC9: 0x55}, 0)[0] == 'Sandbox'
    assert packages._plan(roach, {}, 0) == 'location not built'


def test_a_follow_copy_stops_at_fnvs_follow_distance():
    """FNV's distance (PTDT count) is Min Radius; Max Radius keeps vanilla's 600 unless FNV's is farther; none
    keeps both."""
    packages = PK.Packages.__new__(PK.Packages)
    packages.slots = {'FollowNPC': {'Min Radius': 0, 'Max Radius': 1}}
    packages.vanilla = {'FollowNPC': pack_subrecord('CNAM', struct.pack('<f', 300))
                        + pack_subrecord('CNAM', struct.pack('<f', 600))}
    near = packages._values({'PTDT.Count': '128'}, 'FollowNPC')
    assert near == {0: struct.pack('<f', 128), 1: struct.pack('<f', 600)}
    assert packages._values({'PTDT.Count': '768'}, 'FollowNPC')[1] == struct.pack('<f', 768)
    assert packages._values({'PTDT.Count': '0'}, 'FollowNPC') == {}


def test_fnvs_own_behavior_flags_become_fo4_interrupt_flags():
    """With 0x1000 set FNV's eight shared bits replace FO4's low byte (Avoid Radiation dropped); without it the
    vanilla instance's flags stay. The override byte is the caller's."""
    vanilla = struct.pack('<I4BHH', 0, 18, 0, 0, 0, 0xFEFF, 0)
    own = PK._pkdt({'PKDT.Flags': str(0x1000), 'PKDT.BehaviorFlags': str(0x100 | 0x40 | 0x1)}, vanilla, 4)
    assert struct.unpack_from('<H', own, 8)[0] == 0xFE41 and own[5] == 4
    default = PK._pkdt({'PKDT.Flags': '0', 'PKDT.BehaviorFlags': str(0xCDCD)}, vanilla, 0)
    assert struct.unpack_from('<H', default, 8)[0] == 0xFEFF and default[5] == 0
    assert struct.unpack_from('<I', own)[0] == 0


def test_every_flee_runs():
    """FNV's flee always runs, so a flee without Always Run still gets Preferred Speed Run; a travel keeps walking."""
    vanilla = struct.pack('<I4BHH', 0, 18, 0, 1, 0, 0, 0)
    flee = PK._pkdt({'PKDT.Flags': '2', 'PKDT.Type': PK.FNV_FLEE}, vanilla, 0)
    assert struct.unpack_from('<I', flee)[0] & PK.ALWAYS_RUN and flee[PK.SPEED] == PK.RUN
    travel = PK._pkdt({'PKDT.Flags': '2', 'PKDT.Type': PK.FNV_TRAVEL}, vanilla, 0)
    assert not struct.unpack_from('<I', travel)[0] & PK.ALWAYS_RUN and travel[PK.SPEED] == 1


def test_a_guard_held_through_combat_gets_a_combat_override_list():
    """An FNV Guard flagged Continue During Combat gets a second, HoldPosition copy with the Combat override, listed
    in its NPC's ECOR form list; a Guard without the flag and a cowering flee (a HoldPosition) with it get none."""
    ids = {PK.COMBAT_SITE: 0x900, PK.COMBAT_LIST_SITE: 0x901}
    writer = SimpleNamespace(added=[], add_record=lambda sig, data: writer.added.append((sig, data)),
                             derive_formid=lambda site, key: ids[site])
    packages = PK.Packages.__new__(PK.Packages)
    packages.builder = SimpleNamespace(writer=writer, fnv_id=lambda fnv: int(fnv, 16), counts=Counter())
    packages.vanilla = {name: pack_subrecord('EDID', b'V\0') + pack_subrecord('PKDT', bytes(12))
                        + pack_subrecord('PKCU', name.encode()) for name in ('HoldPosition', 'Travel')}
    packages.combat, packages.combat_lists, packages.greets, packages.topics = {}, {}, [], {}
    packages._fragments = lambda rec, form_map, number=0: b''
    rec = {'EditorID': 'Guard', 'PKDT.Type': '14', 'PKDT.Flags': str(PK.CONTINUE_DURING_COMBAT), 'PSDT.Month': '-1',
           'PSDT.DayOfWeek': '-1', 'PSDT.Date': '0', 'PSDT.Time': '-1', 'PSDT.Duration': '0'}
    packages.packs = {'00000010': rec}
    assert packages._write('00000010', rec, ('Travel', b''), b'', {}) == 0x10
    assert packages._write('00000011', {**rec, 'PKDT.Flags': '0'}, ('Travel', b''), b'', {}) == 0x11
    assert packages._write('00000012', {**rec, 'PKDT.Type': '10'}, ('HoldPosition', b''), b'', {}) == 0x12
    npc = {'FormID': '00000020', 'EditorID': 'Trooper', 'AIPackageCount': '2', 'AIPackage[0]': '00000011',
           'AIPackage[1]': '00000010'}
    assert packages.combat_list(npc) == 0x901 and packages.combat_list({}) == 0
    guard, combat = (dict(subrecords(writer.added[i][1][24:])) for i in (0, 1))
    assert guard[b'PKCU'] == b'Travel' and combat[b'PKCU'] == b'HoldPosition'
    assert combat[b'PKDT'][5] == PK.COMBAT_OVERRIDE and combat[b'EDID'] == b'FNV_GuardCombat\0'
    assert [s for s, _ in writer.added] == ['PACK', 'PACK', 'PACK', 'PACK', 'FLST']
    assert [d for t, d in subrecords(writer.added[4][1][24:]) if t == b'LNAM'] == [
        struct.pack('<I', 0x900), struct.pack('<I', PK.COMBAT_MASTER)]


def test_a_greet_is_numbered_by_its_object_id_whatever_the_order():
    """A force greet's number is its FormID's object id, in any making order, a light plugin's too (its 12 bits);
    a SayTo walk-up's is minus its own; the list still holds the greets as made.
    See: docs/fork/fo4_pipeline.md#greet-once
    """
    once = GreetOnce.__new__(GreetOnce)
    once.greets = []
    assert [once.number(fid) for fid in (0x02BA7AF0, 0x020051E7, 0x01000A42)] == [0xBA7AF0, 0x51E7, 0xA42]
    assert once.greets == [0x02BA7AF0, 0x020051E7, 0x01000A42]
    assert GreetOnce.walk_number(0x02BA7AF0) == -0xBA7AF0
    assert struct.unpack('<f', struct.pack('<f', 0xFFFFFF))[0] == 0xFFFFFF


def test_a_dialogue_package_with_an_npc_travels_to_it_and_plays_the_topics_chat():
    """Captain Parker's arrest of Keith: a Travel near Keith within 128 units whose fragments play the
    TES4Chat_CaptainParkerArrest scene with Keith; an unbuilt target is left out."""
    packages = PK.Packages.__new__(PK.Packages)
    packages.topic_names, packages.hooks = {'0014D99A': 'CaptainParkerArrest'}, {}
    talks = {}
    scripts = SimpleNamespace(talk=lambda prop: talks.setdefault(prop, 0x77))
    packages.builder = SimpleNamespace(scripts=scripts, counts=Counter())
    rec = {'FormID': '0000ABCD', 'PKDT.Type': '15', 'PTDT.Type': '0', 'PTDT.Target': '000F83A5', 'PTDT.Count': '128',
           'PKDD.Topic': '0014D99A'}
    assert packages._plan(rec, {0xF83A5: 0x55}, 0) == ('Travel', struct.pack('<iIi', 0, 0x55, 128))
    assert packages._plan(rec, {}, 0) == 'dialogue target not built'
    vmad = packages._fragments(rec, {0xF83A5: 0x55})
    assert b'F3NV_DialoguePackage' in vmad and talks == {'TES4Chat_CaptainParkerArrest': 0x77}
    assert struct.pack('<I', 0x77) in vmad and struct.pack('<I', 0x55) in vmad
    assert PK.DAY_DONE.encode() not in vmad


def test_a_dialogue_package_with_an_npc_and_no_topic_plays_the_hello_chat():
    """BrockTalkBelle names no topic: FO3/FNV say HELLO, so it travels to Belle and plays TES4Chat_HELLO.
    See: docs/fork/fo4_pipeline.md#npc-chat-wait
    """
    packages = PK.Packages.__new__(PK.Packages)
    packages.topic_names, packages.hooks, talks = {}, {}, {}
    scripts = SimpleNamespace(talk=lambda prop: talks.setdefault(prop, 0x77))
    packages.builder = SimpleNamespace(scripts=scripts, counts=Counter())
    rec = {'FormID': '0007E709', 'PKDT.Type': '15', 'PTDT.Type': '0', 'PTDT.Target': '000F83A5',
           'PKDD.Topic': '00000000'}
    assert packages._plan(rec, {0xF83A5: 0x55}, 0) == ('Travel', struct.pack('<iI', 0, 0x55))
    assert b'F3NV_DialoguePackage' in packages._fragments(rec, {0xF83A5: 0x55}) and talks == {'TES4Chat_HELLO': 0x77}


def test_an_npc_chat_goes_to_its_wait_location_first():
    """CG03AmataTurnInTest: a Travel to the turn-in marker (its Wait Location), not toward Mr. Brotch; its fragments
    wait for Brotch on his chair (Trigger Location, radius 0) and talk within the Activate Distance 500."""
    packages = PK.Packages.__new__(PK.Packages)
    packages.topic_names, packages.hooks, packages.boxes = {'0005F9BC': 'CG03TurnInTestTopic'}, {}, {}
    packages.builder, packages.furniture = SimpleNamespace(scripts=SimpleNamespace(talk=lambda prop: 0x77), counts=Counter()), set()
    rec = {'FormID': '0005F9C8', 'PKDT.Type': '15', 'PTDT.Type': '0', 'PTDT.Target': '0001CFB8', 'PTDT.Count': '500',
           'PKDD.Topic': '0005F9BC', 'PLDT.Type': '0', 'PLDT.Location': '000604CF', 'PLDT.Radius': '0',
           'PLD2.Type': '0', 'PLD2.Location': '00033D51', 'PLD2.Radius': '0'}
    form_map = {0x1CFB8: 0x55, 0x604CF: 0x66, 0x33D51: 0x44}
    assert packages._plan(rec, form_map, 0) == ('Travel', struct.pack('<iIi', 0, 0x66, 0))
    vmad = packages._fragments(rec, form_map)
    assert b'F3NV_DialoguePackage' in vmad and struct.pack('<I', 0x44) in vmad
    assert PK.CHAT_REACH.encode() in vmad and struct.pack('<f', 500.0) in vmad


def test_an_npc_chat_with_its_own_scripts_starts_its_chat_first_on_fallout4(monkeypatch):
    """CG02ButchTalkToWally has only an OnBegin script: its fragment script gets an OnEnd that plays the chat
    (ChatArrived) before anything else unless seated, and returns when it did not play; seated, the OnBegin's
    closing lines play it."""
    from script_convert import package_events as PE
    monkeypatch.setenv('TES4SKYRIM_PAPYRUS_TARGET', 'fallout4')
    rec = {'FormID': '0005AD5A', 'PKDT.Type': '15', 'PTDT.Target': '000300F5', 'OnBegin.Script': 'set x to 1'}
    assert {'OnBegin', 'OnEnd'} <= set(PE.package_hooks([], [rec])['0005AD5A'])
    assert PE.package_hooks([], [{**rec, 'OnBegin.Script': ''}]) == {}
    props, lines = PE.chat_arrival(rec, 'OnEnd', 'CG02ButchWallyTopic')
    assert props['TES4Chat_CG02ButchWallyTopic'] == 'Scene' and props['TES4ChatSeated'] == 'Bool'
    assert lines[0] == '  If !TES4ChatSeated' and lines[2].strip() == 'Return'
    assert lines[1].startswith('    If !TES4Polyfill.ChatArrived(akActor, Self, TES4Chat_CG02ButchWallyTopic, ')
    _props, begin = PE.chat_arrival(rec, 'OnBegin', 'CG02ButchWallyTopic')
    assert begin[0].startswith('  If TES4ChatSeated && TES4Polyfill.ChatArrived(') and begin[-1] == '  EndIf'


def test_a_chat_at_one_seat_sits_in_it_and_an_eat_there_eats_in_it():
    """CG02ButchTalkToWally waits at CG02ButchChairREF: a Sit in it, flagged seated; a chat waiting at a reference
    that is no seat stays a Travel. CG02PartySitStanley eats at CG02DinerStool1: an Eat near it with that stool as
    Chair Object and no wandering; with a radius it keeps any chair.
    See: docs/fork/fo4_pipeline.md#seat-packages
    """
    packages = PK.Packages.__new__(PK.Packages)
    packages.topic_names, packages.hooks, packages.boxes, packages.furniture = {}, {}, {}, {0x960D1, 0x9D00F}
    packages.slots = {'Eat': {'Allow Wandering?': 12}}
    packages.builder = SimpleNamespace(scripts=SimpleNamespace(talk=lambda prop: 0x77), counts=Counter())
    chat = {'FormID': '0005AD5A', 'PKDT.Type': '15', 'PTDT.Type': '0', 'PTDT.Target': '000300F5', 'PTDT.Count': '300',
            'PKDD.Topic': '00000000', 'PLDT.Type': '0', 'PLDT.Location': '000960D1', 'PLDT.Radius': '0'}
    eat = {'FormID': '0009D1C2', 'PKDT.Type': '3', 'PLDT.Type': '0', 'PLDT.Location': '0009D00F', 'PLDT.Radius': '0',
           'PTDT.Type': '1', 'PTDT.Target': '0001519E'}
    form_map = {0x300F5: 0x55, 0x960D1: 0x66, 0x9D00F: 0x67}
    assert packages._plan(chat, form_map, 0) == ('Sit', struct.pack('<iI', 0, 0x66))
    assert packages._plan(eat, form_map, 0) == ('Eat', struct.pack('<iIi', 0, 0x67, PK.SANDBOX_RADIUS))
    assert packages._chair(eat, form_map) == {PK.CHAIR_INPUT: struct.pack('<iIi', 0, 0x67, 0)}
    assert packages._stay_seated(eat) == {12: b'\0'}
    roomy = {**eat, 'PLDT.Radius': '200'}
    assert packages._chair(roomy, form_map) == {} and packages._stay_seated(roomy) == {}
    sleep = {'FormID': '00004004', 'PKDT.Type': '4', 'PLDT.Type': '0', 'PLDT.Location': '0009D00F', 'PLDT.Radius': '0'}
    packages.beds = {}
    assert packages._plan(sleep, form_map, 0) == ('Sleep', struct.pack('<iIi', 0, 0x67, PK.SANDBOX_RADIUS))
    assert packages._bed_target(sleep, form_map) == {PK.BED_INPUT: struct.pack('<iIi', 0, 0x67, 0)}
    assert packages._bed_target({**sleep, 'PLDT.Radius': '200'}, form_map) == {}
    assert PK.CHAT_SEATED.encode() in packages._fragments(chat, form_map)
    other = {**chat, 'PLDT.Location': '000960CF'}
    assert packages._plan(other, {**form_map, 0x960CF: 0x68}, 0)[0] == 'Travel'


def test_a_quest_gated_once_a_day_chat_is_done_once_it_starts():
    """CG03AmataButchConv (Once Per Day, GetStage CG03 >= 15): its chat script gets the day faction, so its OnEnd
    marks Amata done and the Travel never restarts the chat over Butch's reply."""
    packages = PK.Packages.__new__(PK.Packages)
    packages.topic_names, packages.hooks = {'000854F6': 'CG03BullyIntroConv'}, {}
    packages.once = SimpleNamespace(day_faction=lambda rec: 0x66)
    packages.builder = SimpleNamespace(scripts=SimpleNamespace(talk=lambda prop: 0x77), counts=Counter())
    stage = '60000000000070413a000000854e0100000000000000000000000000'
    rec = {'FormID': '000854FD', 'PKDT.Type': '15', 'PKDT.Flags': str(PK.ONCE_PER_DAY), 'PTDT.Type': '0',
           'PTDT.Target': '0001CE27', 'PKDD.Topic': '000854F6', 'ConditionCount': '1', 'Condition[0].Raw': stage}
    vmad = packages._fragments(rec, {0x1CE27: 0x55})
    assert PK.DAY_DONE.encode() in vmad and struct.pack('<I', 0x66) in vmad
    assert packages.builder.counts['dialogue package with an NPC, once a day'] == 1


def test_a_use_weapon_package_shoots_its_target_with_fnvs_weapon_and_firing():
    """The Novac nightkin's brahmin shot: UseWeapon at its start, its target and weapon in inputs 1 and 2,
    PKW3 into the firing values; an unbuilt target is left out, a weapon type converts to FO4's."""
    packages = PK.Packages.__new__(PK.Packages)
    names = ('Always Hit?', 'Volley Fire?', 'Do No Damage?', 'Volley Wait Min', 'Volleys To Fire', 'Volley Shots Max')
    packages.slots = {'UseWeapon': {name: slot for slot, name in enumerate(names)}}
    packages.builder = SimpleNamespace(items=SimpleNamespace(item={0x1234: 0x88}.get))
    rec = {'PKDT.Type': '16', 'PTDT.Type': '1', 'PTDT.Target': '00001234', 'PTD2.Type': '0', 'PTD2.Target': '000B9A00',
           'PKW3.Flags': '257', 'PKW3.FireRate': '1', 'PKW3.FireCount': '0', 'PKW3.Bursts': '3', 'PKW3.ShotsMin': '1',
           'PKW3.ShotsMax': '2', 'PKW3.PauseMin': '1.5', 'PKW3.PauseMax': '2.0'}
    assert packages._plan(rec, {0xB9A00: 0x55}, 0) == ('UseWeapon', struct.pack('<iIi', 2, 0, 0))
    assert packages._plan(rec, {}, 0) == 'weapon target not built'
    assert packages._weapon(rec, {0xB9A00: 0x55}) == {1: struct.pack('<iIi', 1, 0x88, 0), 2: struct.pack('<iIi', 0, 0x55, 0)}
    typed = packages._weapon({**rec, 'PTDT.Type': '2', 'PTDT.Target': '21'}, {0xB9A00: 0x55})
    assert typed[1] == struct.pack('<iIi', 2, 20, 0)
    assert packages._firing(rec) == {0: b'\x01', 1: b'\x01', 2: b'\x01', 3: struct.pack('<f', 1.5),
                                     4: struct.pack('<i', 3), 5: struct.pack('<i', 2)}
    assert packages._firing({**rec, 'PKW3.FireCount': '1'})[4] == struct.pack('<i', 0)


def test_a_use_weapon_with_no_target_fires_at_object_type_none():
    """MS01Mine2 lays a frag mine at its marker with no target (FO3 fires ahead): a UseWeapon aimed at object type
    NONE, as vanilla SalemIntroSceneAttack; an object-type target stays left out.
    See: docs/fork/fo4_pipeline.md#use-weapon
    """
    packages = PK.Packages.__new__(PK.Packages)
    packages.builder = SimpleNamespace(items=SimpleNamespace(item={0x433C: 0x88}.get))
    mine = {'PKDT.Type': '16', 'PTDT.Type': '1', 'PTDT.Target': '0000433C', 'PLDT.Type': '0',
            'PLDT.Location': '0002D93F', 'PLDT.Radius': '0'}
    assert packages._use_weapon(mine, {0x2D93F: 0x66}) == ('UseWeapon', struct.pack('<iIi', 0, 0x66, 0))
    assert packages._weapon(mine, {})[2] == struct.pack('<iIi', 2, 0, 0)
    assert packages._use_weapon({**mine, 'PTD2.Type': '2', 'PTD2.Target': '29'}, {}) == 'weapon target not a reference'


def test_a_force_greet_takes_fnvs_trigger_location_and_activate_distance():
    """The Primm trooper's trigger box (radius 0) reaches its smaller half extent; an unbuilt one keeps vanilla's.
    Without PLD2 (Ringo, Sunny, Oscar Velasco in his cave) the trigger is near the actor within FNV's loaded area, so
    no one crosses the map for the player. The greet distance is FNV's Activate Distance (150 where it is 0), at most
    TALK_REACH: the trooper's 1,024 left him standing out of talking range."""
    packages = PK.Packages.__new__(PK.Packages)
    packages.boxes = {0x172555: 1874.9}
    rec = {'PLD2.Type': '0', 'PLD2.Location': '00172555', 'PLD2.Radius': '0'}
    near_player = lambda reach: struct.pack('<iIi', PK.NEAR_REFERENCE, 0x14, reach)
    trigger = packages._trigger(rec, {0x172555: 0x0B172555})
    assert trigger == {PK.TRIGGER_INPUT: struct.pack('<iIi', 0, 0x0B172555, 1875),
                       PK.GREET_INPUT: near_player(PK.ACTIVATE_DISTANCE)}
    wide = packages._trigger({**rec, 'PLD2.Radius': '300'}, {0x172555: 1})
    assert wide[PK.TRIGGER_INPUT][-4:] == struct.pack('<i', 300)
    assert packages._trigger(rec, {}) == {PK.GREET_INPUT: near_player(PK.ACTIVATE_DISTANCE)}
    oscar = packages._trigger({'PTDT.Count': '1024'}, {})
    assert oscar == {PK.TRIGGER_INPUT: struct.pack('<iIi', PK.NEAR_SELF, 0, PK.FNV_LOADED_REACH),
                     PK.GREET_INPUT: near_player(PK.TALK_REACH)}


def test_a_travel_to_a_linked_seat_sits_in_it():
    """Nipton's crucified: a Travel to the linked crucifix sits there (linked target); a linked non-seat travels."""
    packages = PK.Packages.__new__(PK.Packages)
    packages.furniture, packages.links = {0x1375D8}, {'001384AB': {0x1375D8}, '00000500': {0x1375D8, 0x77}}
    rec = {'FormID': '001384AB', 'PKDT.Type': PK.FNV_TRAVEL, 'PLDT.Type': PK.NEAR_LINKED, 'PLDT.Location': '0',
           'PLDT.Radius': '0'}
    assert packages._plan(rec, {}, 0) == ('Sit', struct.pack('<iIi', PK.TARGET_LINKED, 0, 0))
    assert packages._plan({**rec, 'FormID': '00000500'}, {}, 0) == ('Travel', struct.pack('<iIi', 6, 0, 0))


def test_an_escort_leads_its_built_target_to_its_location(monkeypatch):
    """Orris's VFSOrrisLeadPlayerPackage: EscortPlayer to its marker, the player as Target to Escort, its escort
    distance and not its count as the wait distance, 200 at least; an unbuilt target leaves it out."""
    monkeypatch.setattr(AQ, 'escort_distances', lambda: {0x11BEE1: 600, 0x63BF2: 150})
    packages = PK.Packages.__new__(PK.Packages)
    packages.furniture, packages.slots = set(), {'EscortPlayer': {'Distance to Wait for Followers': 1}}
    rec = {'FormID': '0011BEE1', 'PKDT.Type': PK.FNV_ESCORT, 'PLDT.Type': '0', 'PLDT.Location': '0011BEDE',
           'PLDT.Radius': '0', 'PTDT.Type': '0', 'PTDT.Target': '00000014', 'PTDT.Count': '256'}
    forms = {0x11BEDE: 0x55, 0x14: 0x14}
    assert packages._plan(rec, forms, 0) == ('EscortPlayer', struct.pack('<iIi', 0, 0x55, 0))
    assert packages._plan(rec, {0x11BEDE: 0x55}, 0) == 'escort target not built'
    assert packages._escorted(rec, forms) == {PK.ESCORTED_INPUT: struct.pack('<iIi', 0, 0x14, 0)}
    assert packages._values(rec, 'EscortPlayer') == {1: struct.pack('<f', 600)}
    assert packages._values({**rec, 'FormID': '00063BF2'}, 'EscortPlayer') == {1: struct.pack('<f', 200)}
    cnams = [name for _, tag, _, name in AQ.ESCORT_INPUTS if tag == 'CNAM']
    assert packages._values({**rec, 'FormID': '0002F56A'}, PK.FIND_ESCORT) == {
        cnams.index('EscortWaitDist'): struct.pack('<f', 200)}


def test_a_packages_target_tests_run_on_its_target_reference():
    """CG04AmataSayGoodbye's IsInCombat on its Target (the player): FO4 packages have no Target (vanilla runs none
    of its 4,700 package conditions there), so it runs on the reference; a package without one keeps Target."""
    rec = {'PTDT.Type': '0', 'PTDT.Target': '00000014',
           'Condition[0].Raw': '00000000000000002101000000000000000000000100000000000000'}
    target = PK.target_reference(rec, {})
    assert target == 0x14
    combat = CD.FO4.index('IsInCombat')
    assert SAY.conditions_of(rec, {}, {}, reference=target) == R.pack_ctda(0, 0.0, combat, 0, 0, R.RUN_REFERENCE,
                                                                             0x14, -1)
    assert PK.target_reference({**rec, 'PTDT.Type': '2'}, {}) is None
    assert PK.target_reference({**rec, 'PTDT.Target': '00064912'}, {0x64912: 0x2BF4F0}) == 0x2BF4F0


def _packages_for(packs: dict, made: dict) -> PK.Packages:
    """Packages over FNV `packs` whose builder makes items from `made` and records readiness; _write gives 0x77."""
    packages = PK.Packages.__new__(PK.Packages)
    packages.packs, packages.made, packages.why, packages.furniture = packs, {}, {}, set()
    packages.making, packages.runners, packages.activated, packages.carried = set(), {}, set(), set()
    packages.bases = {}
    packages.builder = SimpleNamespace(counts=Counter(), script_vars={}, readiness=RD.Readiness(),
                                       fnv_id=lambda fnv: int(fnv, 16),
                                       items=SimpleNamespace(item=made.get))
    packages._write = lambda *_: 0x77
    return packages


def test_a_left_out_package_is_in_the_readiness_report_and_a_tested_item_is_made():
    """A Find is left out with a readiness entry of its own (no NPC needed); a Travel testing GetItemCount of an
    item no reference places makes the item and converts."""
    item = struct.pack('<B3xfIIIII', 0x60, 1.0, CD.FNV.index('GetItemCount'), 0x500, 0, 0, 0).hex()
    packs = {'00000101': {'FormID': '00000101', 'EditorID': 'NellisFindJanet', 'PKDT.Type': '0',
                          'PTDT.Type': '2', 'PTDT.Target': '1'},
             '00000102': {'FormID': '00000102', 'EditorID': 'VMS49ChaserPackage', 'PKDT.Type': PK.FNV_TRAVEL,
                          'ConditionCount': '1', 'Condition[0].Raw': item}}
    packages, forms = _packages_for(packs, {0x500: 0x900500}), {}
    assert packages.package('00000101', forms) == 0
    assert packages.builder.readiness.entries == [
        {'kind': RD.PACKAGE_LEFT_OUT, 'owner': '00000101', 'detail': 'NellisFindJanet (find target not furniture, an item, a container, flora or an actor)'}]
    assert packages.package('00000102', forms) == 0x77 and forms == {0x500: 0x900500}


def test_a_package_its_own_plan_makes_is_written_once():
    """FFER73FindDeadBrahmin looks for a brahmin whose own packages lead back to it."""
    packs = {'000A539F': {'FormID': '000A539F', 'EditorID': 'FFER73FindDeadBrahmin', 'PKDT.Type': PK.FNV_TRAVEL}}
    packages, written = _packages_for(packs, {}), []
    packages._write = lambda fnv, *_: written.append(fnv) or 0x77
    plan = packages._plan

    def planned(rec, forms, npc):
        """_plan, making the target's packages on the way."""
        packages._plan = plan
        packages.package('000A539F', forms)
        return plan(rec, forms, npc)

    packages._plan = planned
    assert packages.package('000A539F', {}) == 0x77 and written == ['000A539F']


def test_a_package_testing_a_race_converts_to_the_race_its_actors_get():
    """Zion Trail's vault sandbox runs for the mod's own ghoul race: the test becomes one of FO4's ghoul race."""
    race = struct.pack('<B3xfIIIII', 0, 1.0, CD.FNV.index('GetIsRace'), 0x0500EBF4, 0, 0, 0).hex()
    packs = {'0501E7EE': {'FormID': '0501E7EE', 'EditorID': 'ZkbV616Sandbox256', 'PKDT.Type': PK.FNV_TRAVEL,
                          'ConditionCount': '1', 'Condition[0].Raw': race}}
    packages, forms = _packages_for(packs, {}), {}
    assert packages.package('0501E7EE', forms) == 0
    packages, forms = _packages_for(packs, {}), {}
    packages.builder.npcs = SimpleNamespace(trait_forms=lambda: {0x0500EBF4: 0xEAFB6})
    assert packages.package('0501E7EE', forms) and forms[0x0500EBF4] == 0xEAFB6


def test_a_package_testing_another_package_makes_that_one_first():
    """ArmitageMuddyRudder tests GetIsCurrentPackage ZimmerDrink11x7, which no NPC made yet: it is made first and
    the test converts; two packages testing each other stay left out, as before.
    See: docs/fork/fo4_pipeline.md#package-conditions
    """
    def current(pack: int) -> str:
        """A GetIsCurrentPackage `pack` == 1 condition."""
        return struct.pack('<B3xfIIIII', 0, 1.0, CD.FNV.index('GetIsCurrentPackage'), pack, 0, 0, 0).hex()

    travel = {'PKDT.Type': PK.FNV_TRAVEL, 'ConditionCount': '1'}
    packs = {'0001EB01': {'FormID': '0001EB01', **travel, 'Condition[0].Raw': current(0x1EB02)},
             '0001EB02': {'FormID': '0001EB02', 'PKDT.Type': PK.FNV_TRAVEL}}
    packages, forms = _packages_for(packs, {}), {}
    assert packages.package('0001EB01', forms) == 0x77 and forms == {0x1EB02: 0x77}
    assert packages.made == {'0001EB01': 0x77, '0001EB02': 0x77}
    loop = {'0001EC01': {'FormID': '0001EC01', **travel, 'Condition[0].Raw': current(0x1EC02)},
            '0001EC02': {'FormID': '0001EC02', **travel, 'Condition[0].Raw': current(0x1EC01)}}
    packages = _packages_for(loop, {})
    assert packages.package('0001EC01', {}) == 0 and packages.made == {'0001EC01': 0, '0001EC02': 0}


def test_a_package_a_line_tests_is_made_before_the_line_converts():
    """MS16's lines test GetIsCurrentPackage GomezEscortToAmata, which a result script starts later: the lines' form
    map makes it now; a form that is no package is left to the other tests.
    See: docs/fork/fo4_pipeline.md#package-conditions
    """
    line = {'ConditionCount': '2', 'Condition[0].Raw': struct.pack(
        '<B3xfIIIII', 0, 1.0, CD.FNV.index('GetIsCurrentPackage'), 0x24868, 0, 0, 0).hex(),
            'Condition[1].Raw': struct.pack('<B3xfIIIII', 0, 1.0, CD.FNV.index('GetIsID'), 0x1234, 0, 0, 0).hex()}
    packages, forms = _packages_for({'00024868': {'FormID': '00024868', 'PKDT.Type': PK.FNV_TRAVEL}}, {}), {}
    packages.tested([line], forms)
    assert forms == {0x24868: 0x77} and packages.made == {'00024868': 0x77}


def test_a_find_aimed_at_furniture_sits_in_a_chair_near_its_location():
    """CG03's students find a desk within 350 of the classroom marker: SitFoundRef there.
    See: docs/fork/fo4_pipeline.md#find-furniture
    """
    rec = {'PKDT.Type': PK.FNV_FIND, 'PTDT.Type': '2', 'PTDT.Target': PK.FURNITURE_TYPE, 'PLDT.Type': '0',
           'PLDT.Location': '0001EFFF', 'PLDT.Radius': '350'}
    packages = PK.Packages.__new__(PK.Packages)
    packages.furniture, packages.activated, packages.carried, packages.bases = set(), set(), set(), {}
    assert packages._find(rec, {0x1EFFF: 0x0201EFFF}) == ('SitFoundRef', struct.pack('<iIi', 0, 0x0201EFFF, 350))
    npcs = {**rec, 'PTDT.Target': '14'}
    assert packages._find(npcs, {0x1EFFF: 0x0201EFFF}) == (PK.FIND_FOLLOW, struct.pack('<iIi', 0, 0x0201EFFF, 350))
    assert packages._find({**rec, 'PTDT.Target': '1'}, {}) == 'find target not furniture, an item, a container, flora or an actor'


def test_a_find_opens_its_door_and_one_without_a_target_wanders_at_its_location():
    """SimoneCameronOpenGate finds the Temple gate: an Activate of it; germHQAlarmFind has no target: a Sandbox
    at its location, where FO3 wanders once out of targets.
    See: docs/fork/fo4_pipeline.md#find-furniture
    """
    packages = PK.Packages.__new__(PK.Packages)
    packages.furniture, packages.activated = set(), {0x2EE70}
    gate = {'PKDT.Type': PK.FNV_FIND, 'PTDT.Type': '0', 'PTDT.Target': '0002EE70'}
    assert packages._find(gate, {0x2EE70: 0x0202EE70}) == ('Activate', struct.pack('<iIi', 0, 0x0202EE70, 0))
    alarm = {'PKDT.Type': PK.FNV_FIND, 'PLDT.Type': '0', 'PLDT.Location': '0001EFFF', 'PLDT.Radius': '200'}
    assert packages._find(alarm, {0x1EFFF: 0x0201EFFF}) == ('Sandbox', struct.pack('<iIi', 0, 0x0201EFFF, 200))


def test_a_find_of_the_player_or_a_placed_actor_reads_as_its_dialogue_package():
    """FantasiaFindPC is a SayTo of GREETING; FatherCliffordFindDiego a chat with Diego and no topic (HELLO); its
    count of targets is no distance. A Find of a door and other packages stay as they are.
    See: docs/fork/fo4_pipeline.md#find-talks
    """
    find = {'PKDT.Type': '0', 'PTDT.Type': '0', 'PTDT.Count': '1'}
    pc = SF.find_talks({**find, 'PTDT.Target': '00000014'}, set())
    assert SF.says_to_player(pc) and pc['PKDD.Topic'] == SF.GREETING_TOPIC and pc['PTDT.Count'] == '0'
    diego = SF.find_talks({**find, 'PTDT.Target': '0001E768'}, {'0001E768'})
    assert SF.talks_to_npc(diego) and SF.chat_topic(diego, {}) == 'HELLO'
    door = {**find, 'PTDT.Target': '0002EE70'}
    assert SF.find_talks(door, {'0001E768'}) is door
    travel = {'PKDT.Type': '6', 'PTDT.Type': '0', 'PTDT.Target': '00000014'}
    assert SF.find_talks(travel, set()) is travel


def test_a_find_aimed_at_a_placed_seat_sits_in_it():
    """CG02SusieSit finds CG02SusieChairREF: a Sit in that chair; MS14CrowleyGetHelmet's placed helmet is picked
    up by a copy of vanilla's Acquire; a placed static stays left out.
    See: docs/fork/fo4_pipeline.md#find-furniture
    """
    packages = PK.Packages.__new__(PK.Packages)
    packages.furniture, packages.activated, packages.carried = {0x960C1}, set(), {0xB372A}
    rec = {'PKDT.Type': PK.FNV_FIND, 'PTDT.Type': '0', 'PTDT.Target': '000960C1'}
    forms = {0x960C1: 0x020960C1, 0xB372A: 0x020B372A, 0x1234: 0x02001234}
    assert packages._find(rec, forms) == ('Sit', struct.pack('<iI', 0, 0x020960C1))
    assert packages._find({**rec, 'PTDT.Target': '000B372A'}, forms) == ('Acquire', struct.pack('<iIi', 0, 0x020B372A, 0))
    assert packages._find({**rec, 'PTDT.Target': '00001234'}, forms) == 'find target not furniture, an item, a container, flora or an actor'


def test_a_find_of_an_item_by_form_or_type_finds_it_near_its_place_and_picks_it_up():
    """FFER08FindFoodDog finds DogMeat within 1000, FollowersDogmeatFindCHEMS chems (FO3 17, FO4 Alchemy 14): a
    FindAcquire there, its count at least 1, FO3's Allow Stealing as Acquire's stealing and pickpocketing.
    See: docs/fork/fo4_pipeline.md#find-items
    """
    packages = PK.Packages.__new__(PK.Packages)
    packages.furniture, packages.activated, packages.carried, packages.bases = set(), set(), set(), {}
    packages.builder = SimpleNamespace(items=SimpleNamespace(records={0x5000: ('ALCH', {}), 0x6000: ('NPC_', {})},
                                                             item={0x5000: 0x02005000}.get))
    meat = {'PKDT.Type': PK.FNV_FIND, 'PTDT.Type': '1', 'PTDT.Target': '00005000', 'PTDT.Count': '1',
            'PLDT.Type': '2', 'PLDT.Radius': '1000', 'PKDT.TypeFlags': '1536'}
    assert packages._find(meat, {}) == (PK.FIND_ACQUIRE, struct.pack('<iIi', 2, 0, 1000))
    assert packages._sought(meat, {}) == {1: struct.pack('<iIi', 1, 0x02005000, 0)}
    chems = {**meat, 'PTDT.Type': '2', 'PTDT.Target': '17', 'PTDT.Count': '0', 'PKDT.TypeFlags': '0'}
    assert packages._sought(chems, {}) == {1: struct.pack('<iIi', 2, 14, 0)}
    assert AQ.acquire_values(meat) == {AQ.COUNT_SLOT: struct.pack('<i', 1), AQ.STEAL_SLOT: b'\1',
                                       AQ.PICKPOCKET_SLOT: b'\1', AQ.KILL_SLOT: b'\1'}
    assert AQ.acquire_values(chems)[AQ.COUNT_SLOT] == struct.pack('<i', 1)
    assert packages._find({**meat, 'PTDT.Target': '00006000'}, {}) == 'find target not furniture, an item, a container, flora or an actor'


def test_a_follow_of_an_actor_not_placed_follows_one_found_and_a_seat_by_base_sits_in_one_found():
    """FFER15PetFollow follows base FFER15NPC1, which only a script places: a FindFollow within FNV's loaded
    area, selecting that base (made now); an NPC type selects Actors: Any. MS10's UseItemAt OasisCouch01 (a FURN
    base) is a SitFoundRef selecting the couch's FO4 base; a type-11 one keeps the template's Chairs.
    See: docs/fork/fo4_pipeline.md#follow-found
    """
    packages = PK.Packages.__new__(PK.Packages)
    packages.furniture, packages.bases = set(), {0x7000: ('FURN', {})}
    packages.builder = SimpleNamespace(
        npcs=SimpleNamespace(actor_form=lambda fid: 0x0203A000 if fid == '0003A000' else None),
        items=SimpleNamespace(item=lambda fid: None), base={0x7000: 0x02007000}.get)
    pet = {'PKDT.Type': '1', 'PTDT.Type': '1', 'PTDT.Target': '0003A000', 'PTDT.Count': '400'}
    assert packages._aimed(pet, 'FollowNPC', {}) == (PK.FIND_FOLLOW, struct.pack('<iIi', PK.NEAR_SELF, 0, 8192))
    assert packages._follow_found(pet, {}) == {1: struct.pack('<iIi', 1, 0x0203A000, 0)}
    assert packages._follow_found({**pet, 'PTDT.Type': '2', 'PTDT.Target': '14'}, {}) == {1: struct.pack('<iIi', 2, 25, 0)}
    thug = {'PKDT.Type': '0', 'PTDT.Type': '2', 'PTDT.Target': '28', 'PLDT.Type': '2', 'PLDT.Radius': '2000'}
    assert packages._found_actor(thug, {}) == (PK.FIND_FOLLOW, struct.pack('<iIi', 2, 0, 2000))
    assert AQ.follow_values(pet) == {AQ.MIN_RADIUS_SLOT: struct.pack('<f', 400.0),
                                     AQ.MAX_RADIUS_SLOT: struct.pack('<f', 600.0)}
    assert packages._aimed({**pet, 'PTDT.Target': '00001234'}, 'FollowNPC', {}) == 'target not built'
    couch = {'PKDT.Type': '8', 'PTDT.Type': '1', 'PTDT.Target': '00007000', 'PLDT.Type': '2', 'PLDT.Radius': '500'}
    assert packages._aimed(couch, 'Sit', {}) == ('SitFoundRef', struct.pack('<iIi', 2, 0, 500))
    assert packages._seat_sought(couch, {}) == {PK.SEAT_SELECTOR: struct.pack('<iIi', 1, 0x02007000, 0)}
    chairs = {**couch, 'PTDT.Type': '2', 'PTDT.Target': '11'}
    assert packages._aimed(chairs, 'Sit', {})[0] == 'SitFoundRef' and packages._seat_sought(chairs, {}) == {}


def test_the_authored_find_follow_follows_what_its_find_found():
    """FindFollow's Find fills input 2 (its object list), which Follow takes as its target with the radii.
    See: docs/fork/fo4_pipeline.md#follow-found
    """
    subs = list(subrecords(AQ.find_follow()))
    procs = [(subs[i + 2][1], [d[0] for t, d in itertools.takewhile(lambda s: s[0] == b'PKC2', subs[i + 4:])])
             for i, (t, d) in enumerate(subs) if t == b'ANAM' and d == b'Procedure\0']
    assert procs[0] == (b'Find\0', [0, 1, 2, 6, 6]) and procs[-1] == (b'Follow\0', [2, 3, 4, 6, 6, 6])


def test_a_find_or_escort_of_an_actor_not_placed_goes_to_one_found():
    """MS06AttackTemple finds TempleUnionFaction near the Temple: a FindFollow there, its count not a distance;
    FFER55EscortSlaves leads base FFER55Slave to its marker: a FindEscort, the marker its first input.
    See: docs/fork/fo4_pipeline.md#escort-found
    """
    packages = PK.Packages.__new__(PK.Packages)
    packages.furniture, packages.activated, packages.carried, packages.bases = set(), set(), set(), {}
    packages.builder = SimpleNamespace(npcs=SimpleNamespace(actor_form={'0002F566': 0x0202F566}.get),
                                       items=SimpleNamespace(records={}, item=lambda fid: None))
    forms = {0x27FA5: 0x02027FA5, 0x35E1F: 0x02035E1F, 0x2F569: 0x0202F569}
    attack = {'PKDT.Type': PK.FNV_FIND, 'PTDT.Type': '1', 'PTDT.Target': '00027FA5', 'PTDT.Count': '0',
              'PLDT.Type': '0', 'PLDT.Location': '00035E1F', 'PLDT.Radius': '1200'}
    assert packages._find(attack, forms) == (PK.FIND_FOLLOW, struct.pack('<iIi', 0, 0x02035E1F, 1200))
    assert packages._follow_found(attack, forms) == {1: struct.pack('<iIi', 1, 0x02027FA5, 0)}
    assert AQ.follow_values({**attack, 'PTDT.Count': '1'}) == {}
    escort = {'PKDT.Type': '2', 'PTDT.Type': '1', 'PTDT.Target': '0002F566', 'PTDT.Count': '4',
              'PLDT.Type': '0', 'PLDT.Location': '0002F569', 'PLDT.Radius': '250'}
    assert packages._escort(escort, forms) == (PK.FIND_ESCORT, struct.pack('<iIi', 0, 0x0202F569, 250))
    assert packages._follow_found(escort, forms) == {1: struct.pack('<iIi', 1, 0x0202F566, 0)}
    assert packages._escort({**escort, 'PTDT.Type': '0'}, forms) == 'escort target not built'


def test_the_authored_find_escort_escorts_what_its_find_found_to_its_destination():
    """FindEscort's Find fills input 3 near the escort (input 2); Escort leads that list to input 0 and completes.
    See: docs/fork/fo4_pipeline.md#escort-found
    """
    subs = list(subrecords(AQ.find_escort()))
    procs = [(subs[i + 2][1], subs[i + 3][1], [d[0] for t, d in itertools.takewhile(lambda s: s[0] == b'PKC2', subs[i + 4:])])
             for i, (t, d) in enumerate(subs) if t == b'ANAM' and d == b'Procedure\0']
    assert procs[0] == (b'Find\0', bytes(4), [2, 1, 3, 9, 9])
    assert procs[-1][:2] == (b'Escort\0', struct.pack('<I', 1)) and procs[-1][2][:3] == [3, 4, 0]
    assert len(procs[-1][2]) == 17
    assert [d for t, d in subs if t == b'PKCU'] == [struct.pack('<3I', 11, 0, 0)]


def test_the_authored_find_acquire_binds_find_to_acquire_through_its_object_list():
    """FindAcquire's inputs are Location, TargetSelector, then CNAMs (ObjectList first); Find fills input 2, which
    Acquire takes, and Acquire alone completes the package, as Deacon's vanilla Acquire does.
    See: docs/fork/fo4_pipeline.md#find-items
    """
    subs = list(subrecords(AQ.find_acquire()))
    tags = [t for t, _ in subs]
    assert [d for t, d in subs if t == b'PKCU'] == [struct.pack('<3I', 9, 0, 0)]
    assert tags.index(b'PLDT') < tags.index(b'PTDA') < tags.index(b'CNAM')
    procs = [(subs[i + 2][1], subs[i + 3][1], [d[0] for t, d in subs[i + 4:i + 18] if t == b'PKC2'][:5])
             for i, (t, d) in enumerate(subs) if t == b'ANAM' and d == b'Procedure\0']
    assert procs[0] == (b'Find\0', bytes(4), [0, 1, 2, 8, 8])
    assert procs[-1] == (b'Acquire\0', struct.pack('<I', 1), [2, 3, 4, 5, 6])
    assert [p[1] for p in procs[:-1]] == [bytes(4)] * 3


def test_a_faction_enemy_test_asks_whether_the_actor_is_hostile_to_the_player():
    """GetActorFactionPlayerEnemy is FO4's IsHostileToActor of the player."""
    cond = CD.parse(struct.pack('<B3xfIIIII', 0, 1.0, CD.FNV.index('GetActorFactionPlayerEnemy'), 0, 0, 0, 0).hex())
    assert SAY._fo4_condition(cond, {}, {}) == (CD.FO4.index('IsHostileToActor'), CD.PLAYER_REF, 0, '', '')


def test_a_force_greet_without_a_location_waits_where_its_actor_is():
    """A Dialogue package without a location waits near self; a wander, at its start."""
    packages = PK.Packages.__new__(PK.Packages)
    assert packages._at({}, PK.FNV_DIALOGUE, 'ForceGreet', {}) == ('ForceGreet', struct.pack('<iIi', PK.NEAR_SELF, 0, 0))
    assert packages._at({}, '5', 'Sandbox', {}) == ('Sandbox', struct.pack('<iIi', PK.NEAR_START, 0, PK.SANDBOX_RADIUS))


def test_a_package_copy_replaces_later_location_inputs_by_ordinal():
    """The second PLDT takes `inputs[1]`; the third keeps vanilla's bytes."""
    vanilla = b''.join(pack_subrecord('PLDT', bytes([v]) * 16) for v in (5, 6, 7))
    rec = {'EditorID': 'X', 'PSDT.Month': '-1', 'PSDT.DayOfWeek': '-1', 'PSDT.Date': '0', 'PSDT.Time': '-1',
           'PSDT.Duration': '0'}
    out = PK.pack_package(0x800, rec, vanilla, b'\1' * 12, b'', inputs={1: b'\2' * 12})
    pldts = [d for t, d in subrecords(out[24:]) if t == b'PLDT']
    assert pldts == [b'\1' * 12 + b'\5' * 4, b'\2' * 12 + b'\6' * 4, b'\7' * 16]


def test_an_fnv_script_resetting_health_on_hit_is_hit_proof(tmp_path, monkeypatch):
    """The Well 3 gecko's OnHit block resets health; an OnDeath-only script and a later block's reset do not count."""
    gecko = 'ScriptName G\r\n\r\nBEGIN OnHit VCG02GSSettlerREF\r\n\tif(bVulnerable == 0)\r\n\t\tResetHealth;\r\n\tendif\r\nEND\r\n'
    later = 'BEGIN OnHit\r\n\tset x to 1\r\nEND\r\nBEGIN OnDeath\r\n\tResetHealth\r\nEND'
    records = [{'FormID': '0010A1F4', 'SCTX': gecko}, {'FormID': '00000002', 'SCTX': later}]
    monkeypatch.setattr(AD, 'export_records', lambda _dir, _sig: records)
    AD.hit_proof_scripts.cache_clear()
    assert AD.hit_proof_scripts(tmp_path) == {0x10A1F4}
    assert AD.hit_proof(tmp_path, {'SCRI': '0010A1F4'}) and not AD.hit_proof(tmp_path, {})
    AD.hit_proof_scripts.cache_clear()


def test_a_package_copy_sets_value_inputs_by_slot():
    """CNAM slot 1 is replaced; slots 0 and 2 keep the vanilla values."""
    vanilla = b''.join(pack_subrecord('CNAM', bytes([v])) for v in (5, 6, 7))
    rec = {'EditorID': 'X', 'PSDT.Month': '-1', 'PSDT.DayOfWeek': '-1', 'PSDT.Date': '0', 'PSDT.Time': '-1',
           'PSDT.Duration': '0'}
    body = PK.pack_package(0x800, rec, vanilla, b'', b'', values={1: b'\1'})[24:]
    assert [d for t, d in subrecords(body) if t == b'CNAM'] == [b'\5', b'\1', b'\7']


def test_a_package_idle_list_follows_its_conditions_in_place_of_the_templates():
    """The FNV idle list lands after the conditions, as vanilla's do: FNV's Run In Sequence and Do Once kept, the
    loose flag all 12 vanilla lists set added, a one-byte count; the template's own list goes. Without one, the
    template's stays.

    See: docs/fork/fo4_idle_review.md#plan
    """
    vanilla = (pack_subrecord('PKDT', b'\0' * 12) + pack_subrecord('PSDT', b'\0' * 12)
               + PK.pack_idle_list(0, 0.0, [0x99]) + pack_subrecord('PKCU', b'\0' * 12))
    rec = {'EditorID': 'X', 'PSDT.Month': '-1', 'PSDT.DayOfWeek': '-1', 'PSDT.Date': '0', 'PSDT.Time': '-1',
           'PSDT.Duration': '0', 'PKDT.Flags': '0'}
    cond = pack_subrecord('CTDA', b'\0' * 32)
    listed = PK.pack_idle_list(0x15, 2.5, [0x800, 0x801])
    body = list(subrecords(PK.pack_package(0x900, rec, vanilla, b'', cond, idle_list=listed)[24:]))
    assert [t for t, _ in body] == [b'PKDT', b'PSDT', b'CTDA', b'IDLF', b'IDLC', b'IDLT', b'IDLA', b'PKCU']
    fields = dict(body)
    assert fields[b'IDLF'] == b'\x0d' and fields[b'IDLC'] == b'\2' and fields[b'IDLT'] == struct.pack('<f', 2.5)
    assert fields[b'IDLA'] == struct.pack('<2I', 0x800, 0x801)
    kept = dict(subrecords(PK.pack_package(0x900, rec, vanilla, b'', cond)[24:]))
    assert kept[b'IDLA'] == struct.pack('<I', 0x99)


def test_a_subrecord_goes_before_the_first_listed_tag_in_place_of_its_own():
    """ZNAM lands before NAM5 (all 1,745 vanilla ZNAMs do), replacing an old one; without NAM5 it goes last."""
    subs = pack_subrecord('ZNAM', b'\1\0\0\0') + pack_subrecord('HCLF', b'\0' * 4) + pack_subrecord('NAM5', b'\0\0')
    out = [(t, d) for t, d in subrecords(R.with_sub(b'ZNAM', b'\2\0\0\0', (b'NAM5',))(subs))]
    assert out[1:] == [(b'ZNAM', b'\2\0\0\0'), (b'NAM5', b'\0\0')] and out[0][0] == b'HCLF'
    tail = [t for t, _ in subrecords(R.with_sub(b'ECOR', b'\3\0\0\0', (b'PRKZ',))(pack_subrecord('RNAM', b'\0' * 4)))]
    assert tail == [b'RNAM', b'ECOR'] and R.with_sub(b'ECOR', b'', ()) is None


def test_an_npc_takes_its_fnv_voice_type_in_place_of_its_bodys():
    """VTCK becomes the converted voice type; the other subrecords are untouched."""
    subs = pack_subrecord('VTCK', b'\1\0\0\0') + pack_subrecord('RNAM', b'\2\0\0\0')
    out = dict(subrecords(with_voice(0x0310512F)(subs)))
    assert struct.unpack('<I', out[b'VTCK'])[0] == 0x0310512F and out[b'RNAM'] == b'\2\0\0\0'
    assert with_voice(None) is None


def test_quest_scope_counts_writes_to_a_quests_variables():
    """Starting, advancing or writing a quest pulls it in; a read or test doesn't."""
    text = ('VCG01Test.TES4Add_nBarter((2))\nVMS01.LookingForStealthBoys = 1\nTES4SetStage(VCG02, 10)\n'
            'VDoctors.Start()\nIf Generic.Cost == 3\nx = VFreeformNellis.State\nTES4Polyfill.SetStage(CG03Test, 9)\n')
    assert facts(text).starts == ['CG03Test', 'VCG01Test', 'VCG02', 'VDoctors', 'VMS01']


def test_quest_scope_builds_an_empty_quest_a_built_quests_script_reads():
    """A built quest's script reading an authored-empty quest (VCGTutorial's CG02 stub) brings it in, so the
    property fills; a read quest with stages, a script or lines stays out."""
    scope = QS.QuestScope.__new__(QS.QuestScope)
    scope.quests = {0x10: {'EditorID': 'VCGTutorial', 'FormID': '00000010'}, 0x20: {'EditorID': 'CG02'},
                    0x30: {'EditorID': 'VMQ02', 'Stage[0].Index': '10'}, 0x40: {'EditorID': 'VRadio', 'SCRI': '0099'}}
    scope.lines = collections.defaultdict(list)
    scope._script = lambda scri: (set(), set())
    scope._file = lambda script: ({0x20, 0x30, 0x40}, set()) if script.endswith('VCGTutorial') else (set(), set())
    assert scope._empty_reads({0x10}) == {0x20}


def test_a_quest_the_game_starts_itself_needs_no_naming_when_its_script_runs(tmp_path):
    """PerkWildWasteland is named by nothing and runs from the start; a quest something must start, one without a
    script and one whose script only declares variables stay to be named."""
    scripts = (r'scn A\r\n\r\nbegin GameMode\r\nend', r'scn B\r\nshort beginning\r\n')
    quests = ((0x10, 17, '\nSCRI=00000001'), (0x11, 16, '\nSCRI=00000001'), (0x12, 17, ''), (0x13, 17, '\nSCRI=00000002'))
    rows = {'SCPT': [f'{i:08X}\nSCTX={text}' for i, text in enumerate(scripts, 1)],
            'QUST': [f'{fid:08X}\nDATA.Flags={flags}{script}' for fid, flags, script in quests]}
    for sig, bodies in rows.items():
        (tmp_path / f'{sig}.txt').write_text(''.join(
            f'---RECORD_BEGIN---\nSignature={sig}\nFormID={body}\n---RECORD_END---\n' for body in bodies), encoding='utf-8')
    assert QS.self_starting(tmp_path) == {0x10}


def test_quest_scope_follows_speaker_tests_to_placed_actors():
    """A generic quest comes in when a placed actor passes its line's faction or voice type test by having the form,
    through templates, leveled lists and form lists (vDialogueNCRCivilian, vDialogueSuperMutant); a negated test,
    tests no one passes together, or a faction no placed actor has, keep it out."""
    def cond(func: str, form: int, value: float = 1.0) -> str:
        """An FNV Subject condition `func(form) == value`, raw hex."""
        return struct.pack('<B3xfIIIII', 0, value, CD.FNV.index(func), form, 0, 0, 0).hex()

    def line(*conds: str) -> dict:
        """An FNV INFO with conditions `conds`."""
        return {f'Condition[{i}].Raw': c for i, c in enumerate(conds)}

    scope = QS.QuestScope.__new__(QS.QuestScope)
    scope.quests = {q: {'EditorID': f'Q{q:X}', **({'Condition[0].Raw': cond('GetIsVoiceType', 0x70)} if q == 0x101 else {})}
                    for q in range(0x100, 0x105)}
    scope.lines = {0x100: [line(cond('GetInFaction', 0x50))], 0x101: [line()],
                   0x102: [line(cond('GetInFaction', 0x51, 0.0))],
                   0x103: [line(cond('GetIsVoiceType', 0x80), cond('GetInFaction', 0x50))],
                   0x104: [line(cond('GetInFaction', 0x52))]}
    scope.actors = {0x1: {'FormID': '00000001', 'ACBS.TemplateFlags': str(QS.USE_FACTIONS), 'TPLT.Template': '00000060',
                          'VTCK.Voice': '00000081'},
                    0x2: {'FormID': '00000002', 'FactionCount': '1', 'Faction[0].FormID': '00000050',
                          'Faction[0].Rank': '0', 'VTCK.Voice': '00000081'},
                    0x3: {'FormID': '00000003', 'VTCK.Voice': '00000080'}}
    scope.leveled = {0x60: [0x2], 0x61: [0x3]}
    scope.form_lists = {0x70: frozenset({0x80})}
    assert scope._spoken({0x1, 0x61}, set()) == {0x100, 0x101}
    assert scope._spoken({0x1, 0x61}, {0x100}) == {0x101}
    assert scope._spoken({0x2}, set()) == {0x100}


def test_say_once_markers_live_in_their_own_quest_and_ride_on_the_line():
    """A Say Once line's marker is a stage of the marker quest (FO4's GetStage reads a quest's highest done stage,
    so a marker in the line's own quest hid its story stage); the line carries F3NV_SayOnce beside its fragments."""
    once = SO1.SayOnce()
    once.quest = 0x0300ABCD
    stage = once.stage('00104BEE')
    assert SO1.FIRST <= stage < SO1.FIRST + SO1.COUNT and once.stage('00104bee') == stage
    ctda = once.unsaid(['00104BEE'])
    assert struct.pack('<II', 0x0300ABCD, stage) in ctda
    vmad = VM.info_fragments('FALLOUTNV_TIF__00104BEE', {}, begin='Fragment_1', end='Fragment_0',
                             scripts=[once.script('00104BEE')])
    assert AU.vmad_scripts(b'INFO', vmad) == [('F3NV_SayOnce', {'Marks': 0x0300ABCD}, {'Stage': ('int', stage)}),
                                              ('FALLOUTNV_TIF__00104BEE', {}, {})]


def test_placeable_water_tiles_cover_a_strip_with_squares_of_its_width():
    """A 512 x 2048 strip is four 512 tiles (scale 0.5) in a row along its length; a round mesh is one tile."""
    from fo4_import.spike import placeable_water as PW
    strip = PW.tiles((0.0, 0.0), (512.0, 2048.0), False)
    assert [t[1] for t in strip] == [-768.0, -256.0, 256.0, 768.0] and {t[6] for t in strip} == {0.5}
    assert PW.tiles((10.0, 20.0), (512.0, 512.0), True) == [(10.0, 20.0, 0.0, 0.0, 0.0, 0.0, 0.5)]


def test_an_older_water_type_keeps_its_visual_data_in_data():
    """A WATR with DNAM reads it; an older one (no DNAM) its DATA."""
    from fo4_import.spike import placeable_water as PW
    assert PW.visual_data({b'DATA': b'\1\0', b'DNAM': b'new'}) == b'new'
    assert PW.visual_data({b'DATA': b'old'}) == b'old'


def test_two_fnv_items_may_share_one_item_replacement():
    """Every FNV entry naming the same Fallout4.esm record gets it (frag mines and powder charges: fragMine)."""
    from fo4_import.base.writer import pack_fo4_record
    from record_convert.base.writer import pack_string_subrecord
    weap = pack_fo4_record('WEAP', 0xE56C2, 0, pack_string_subrecord('EDID', 'fragMine'))
    plugin = pack_fo4_record('TES4', 0, 0, b'') + b'GRUP' + struct.pack('<I4sIII', 24 + len(weap), b'WEAP', 0, 0, 0) + weap
    table = {fnv: RP.Replacement(RP.BASE, 'fragMine', 'item') for fnv in ('WeapMineFrag', 'WeapNVMinePowderCharge')}
    assert RP.items(table, plugin, ['Fallout4.esm']) == {'WeapMineFrag': 0xE56C2, 'WeapNVMinePowderCharge': 0xE56C2}


def test_a_weather_region_keeps_its_areas_in_order_and_only_its_weather_entries(monkeypatch):
    """FNV's areas stay RPLI/RPLD pairs in order; a map entry is dropped; the weather and worldspace convert."""
    from fo4_import.spike import regions as RG
    from record_convert.base.plugin_reader import subrecords
    monkeypatch.setattr(RG, 'fnv_weather', lambda builder, fnv: 0x03000000 | fnv & 0xFFFFFF)
    builder = SimpleNamespace(globals={}, counts=Counter(), fnv_id=lambda f: 0x03000000 | f & 0xFFFFFF,
                              writer=SimpleNamespace(derive_formid=lambda site, key: 0x03ABCDEF, records=[]))
    builder.writer.add_record = lambda sig, rec: builder.writer.records.append(rec)
    made = RG.Regions.__new__(RG.Regions)
    made.builder, made.made = builder, {}
    made.fnv = {0x123CE3: [(b'EDID', b'GSWeatherRegion\0'), (b'RCLR', b'\xff\x80\x80\0'), (b'WNAM', struct.pack('<I', 0xDA726)),
                           (b'RPLI', b'\0\4\0\0'), (b'RPLD', b'A' * 16), (b'RPLI', b'\0\0\0\0'), (b'RPLD', b'B' * 16),
                           (b'RDAT', struct.pack('<I4x', 4)), (b'RDMP', b'Goodsprings\0'),
                           (b'RDAT', struct.pack('<IBB2x', 3, 0, 100)), (b'RDWT', struct.pack('<IiI', 0x1237D7, 100, 0))]}
    assert made.region(0x123CE3) == 0x03ABCDEF
    subs = list(subrecords(builder.writer.records[0][24:]))
    assert [t for t, _ in subs] == [b'EDID', b'RCLR', b'WNAM', b'RPLI', b'RPLD', b'RPLI', b'RPLD', b'RDAT', b'RDWT']
    assert dict(subs)[b'WNAM'] == struct.pack('<I', 0x030DA726)
    assert dict(subs)[b'RDWT'] == struct.pack('<IiI', 0x031237D7, 100, 0)


def test_a_music_zone_reaches_the_cells_its_radius_touches():
    """A marker's zone is a 16-gon of its radius; a cell counts when any of it lies within the radius."""
    from fo4_import.spike import music as MU
    points = list(struct.iter_unpack('<2f', MU.polygon(100.0, 200.0, 50.0)))
    assert len(points) == MU.SIDES and points[0] == (150.0, 200.0)
    assert MU.reaches((0, 0), 4196.0, 100.0, 200.0) and not MU.reaches((0, 0), 4400.0, 100.0, 200.0)
    assert MU.reaches((-1, -1), 10.0, 10.0, 20.0)


def test_a_decal_keeps_fnv_data_but_fo4_shininess_and_shared_flags():
    """Sizes, depth, parallax and colour stay; shininess is FO4's 1.0; flags keep 0x0E; FNV's junk bytes are 0."""
    from fo4_import.spike import decals as DE
    fnv = struct.pack('<7fBB2s4s', 25, 45, 25, 45, 32, 300, 1.0, 4, 0xCA, b'\xcd\xcd', b'\xb4\x18\x07\x00')
    out = struct.unpack('<7fBB2s4s', DE.decal_data(fnv))
    assert out[:5] == (25, 45, 25, 45, 32) and out[5] == 1.0 and out[7:] == (4, 0x0A, bytes(2), b'\xb4\x18\x07\x00')


def test_seated_idles_are_built_as_the_chair_graphs_flavor(monkeypatch):
    """Seated and standing idles are both built; a seated one plays on the furniture graph's flavor events, a
    clipless one is left out."""
    idles = ID.Idles.__new__(ID.Idles)
    idles.builder = SimpleNamespace(fnv_id=lambda fnv: 0x0B000000 | fnv, counts=Counter(),
                                    creatures=SimpleNamespace(routes=None))
    idles.records = {0x1: {'EditorID': 'SeatedShrug'}, 0x2: {'EditorID': 'StandingWave'}, 0x3: {'EditorID': 'Gone'}}
    idles.used, idles.counted, idles.checked = {}, set(), {0x1: ID.SEATED, 0x2: '', 0x3: 'no human clip'}
    assert idles.idle(0x1) == 0x0B000001 and idles.idle(0x2) == 0x0B000002 and idles.idle(0x3) is None
    monkeypatch.setattr(ID, 'rig_of', lambda model, routes: None)
    monkeypatch.setattr(idles, '_clip', lambda rec, data_dir: Path('c.hkx'))
    assert idles._played(0x1, {}, False, Path('.')) == (ID.FURNITURE_GRAPH, 'c.hkx', ID.FLAVOR_EVENTS)
    assert idles._played(0x2, {}, False, Path('.')) == (ID.ROOT_GRAPH, 'c.hkx', ID.HUMAN_EVENTS)


def test_probe_idle_plays_vanillas_own_clip_when_not_re_encoded():
    """A PROBE entry not re-encoded names vanilla's clip path as is."""
    idles = ID.Idles.__new__(ID.Idles)
    assert idles._probe(r'Actors\X.hkx', False, None, Path('.')) == Path(r'Actors\X.hkx')


def test_converted_clip_leaves_its_track_names_blank(monkeypatch, tmp_path):
    """A converted FNV clip's annotation tracks are unnamed, as vanilla's are (named ones crashed Havok)."""
    written = []
    clips = HC.HumanClips.__new__(HC.HumanClips)
    clips.meshes, clips.fnv, clips.fo4, clips.deltas, clips.pose = tmp_path, None, SimpleNamespace(names=['Root']), {}, {}
    monkeypatch.setattr(HC, 'decoded', lambda path: [SimpleNamespace(duration=1.0)])
    monkeypatch.setattr(HC, 'leaning', lambda clip: clip)
    monkeypatch.setattr(HC, 'retarget_clip', lambda *a, **k: None)
    monkeypatch.setattr(HC, 'clip_to_animation_data',
                        lambda *a: SimpleNamespace(num_tracks=2, bone_names=['Root', 'COM']))
    monkeypatch.setattr(HC, 'write_fo4_animation', lambda path, anim: written.append(anim.bone_names))
    (tmp_path / 'out').mkdir()
    (tmp_path / 'out' / 'x.hkx').write_bytes(b'')
    clips._converted('x.kf', tmp_path / 'out' / 'x.hkx', (), 0, False, ())
    assert written == [['', '']]


def test_trimmed_clip_keeps_its_first_seconds_and_their_events():
    """A 10.7 s clip cut to 3 s keeps 91 frames per track and only the events inside the cut."""
    track = SimpleNamespace(translations=list(range(322)), rotations=list(range(322)), scales=list(range(322)))
    anim = SimpleNamespace(num_frames=322, frame_duration=1 / 30, duration=10.7, num_blocks=2,
                           max_frames_per_block=256, tracks=[track],
                           annotations=[SimpleNamespace(time=0.0), SimpleNamespace(time=5.0)])
    ID.trimmed(anim, 3.0)
    assert (anim.num_frames, len(track.rotations), len(anim.annotations)) == (91, 91, 1)
    assert abs(anim.duration - 3.0) < 1e-6


def test_radio_station_xrdo_reaches_everywhere_or_weakens_over_fnvs_static_share():
    """Everywhere ignores distance; a 5000 radius at 50% static weakens from 2500 out; frequencies in the Pip-Boy's
    80-110 band first, then past it up to the opened top (FO3's 18 stations), one slot per station in FormID order."""
    from fo4_import.spike import radio as RA
    assert struct.unpack('<3fI', RA.xrdo_data(96.0, (0.0, 1, 0.0, 0))) == (96.0, 0.0, 0.0, RA.IGNORES_DISTANCE)
    assert struct.unpack('<3fI', RA.xrdo_data(96.0, (5000.0, RA.RADIUS, 50.0, 0)))[1:] == (2500.0, 5000.0, 0)
    assert [struct.unpack('<3fI', RA.xrdo_data(96.0, (0.0, kind, 0.0, 0)))[3] for kind in RA.LOCAL] == [0, 0]
    assert RA.allocate({9: True, 2: True, 5: True}, {}) == dict(zip((2, 5, 9), RA.FREQUENCIES[:3]))
    band = [f for f in RA.FREQUENCIES if f <= RA.PIPBOY_TOP]
    assert RA.FREQUENCIES[:len(band)] == tuple(band) and all(80.0 <= f for f in band) and len(band) == 14
    assert RA.FREQUENCIES[len(band):] == tuple(110.5 + 0.5 * n for n in range(12)) and RA.FREQUENCIES[-1] == 116.0


def test_a_station_in_reach_has_a_clear_signal_and_only_everywhere_ignores_distance():
    """FO4's signal, (d - max) / (min - max), is full near every station that heeds distance, the fade starting at 90%
    of a radius without static; a Worldspace station heeds distance.
    See: docs/reference/fallout_radio.md#fo4-signal
    """
    from fo4_import.spike import radio as RA
    for radio in ((7000.0, RA.RADIUS, 0.0, 0), (0.0, RA.WORLDSPACE, 0.0, 0), *((0.0, kind, 0.0, 0) for kind in RA.LOCAL)):
        _, low, high, flags = struct.unpack('<3fI', RA.xrdo_data(96.0, radio))
        assert flags == 0 and 0 < low < high and (100.0 - high) / (low - high) >= 1.0
    assert [round(x) for x in struct.unpack('<3f', RA.xrdo_data(96.0, (7000.0, RA.RADIUS, 0.0, 0))[:12])[1:]] == [6300, 7000]


def test_only_radio_stations_the_pipboy_lists_become_transmitters(monkeypatch):
    """A Radio Station talking activator is a Pip-Boy station unless flagged Non-Pipboy; others are not."""
    from fo4_import.spike import radio as RA
    monkeypatch.setattr(RA, 'export_records', lambda d, sig: [
        {'FormID': '00000001', 'RecordFlags': str(0x40020000)}, {'FormID': '00000002', 'RecordFlags': str(0x10020000)},
        {'FormID': '00000003', 'RecordFlags': '0'}])
    assert list(RA.pipboy_stations(Path('x'))) == [1]


def test_a_station_keeps_its_own_script_beside_the_frequency_script():
    """Recon Craft Theta's beacon (a station with its own script, which a quest names as a typed property) gets
    that script's conversion on its transmitter, beside F3NV_RadioStation."""
    from fo4_import.base.vmad import object_scripts
    from fo4_import.spike import radio as RA
    written = []
    radio = RA.Radio.__new__(RA.Radio)
    radio.builder = SimpleNamespace(counts=Counter(), fnv_id=lambda fnv: 0x02000000 | fnv,
                                    scripts=SimpleNamespace(vmad=lambda scpt, extra: object_scripts(
                                        [(f'FALLOUT3_{scpt:X}', {}, {})] * bool(scpt) + list(extra))),
                                    writer=SimpleNamespace(add_record=lambda sig, data: written.append((sig, data))))
    radio.refs, radio.made, radio.template = {0x7C707: ['R']}, set(), []
    radio.frequency = lambda fnv: 90.0
    assert radio.base(0x7C707, {'EditorID': 'AlienRadioBeacon', 'SCRI': '0007C706'}) == 0x0207C707
    assert b'FALLOUT3_7C706' in written[0][1] and RA.STATION_SCRIPT.encode() in written[0][1]


def test_a_quest_naming_no_station_takes_the_one_its_radio_lines_name():
    """Hanlon's recording quest has no conditions; its lines GetIsID one station. Lines naming two give none."""
    from fo4_import.spike import radio as RA

    def named(form):
        return {'Condition[0].Raw': (bytes(8) + struct.pack('<II', RA.GET_IS_ID, form) + bytes(12)).hex()}
    stations = {7: {}, 8: {}}
    assert RA.station_of(named(8), stations, [named(7)]) == 8
    assert RA.station_of({}, stations, [named(7), named(7)]) == 7
    assert RA.station_of({}, stations, [named(7), named(8)]) is None


def test_a_quest_with_several_stage_acts_gives_each_its_own_quest():
    """The Tops acts: a quest whose radio lines name three stations writes a start-enabled quest per station,
    keyed by the quest's FormID and the station's, holding that station's lines and the playlist script; a line
    typed Conversation in a Radio topic is a radio line."""
    from fo4_import.spike import radio as RA
    from fo4_import.spike import radio_program as RP

    def line(fid, dial, form, kind='7'):
        raw = (bytes(8) + struct.pack('<II', RA.GET_IS_ID, form) + bytes(12)).hex()
        return {'FormID': fid, 'ParentDIAL': dial, 'DATA.DialogType': kind, 'Condition[0].Raw': raw}
    lines = [line('A1', RP.RADIO_HELLO, 7, '1'), line('A2', '0000D001', 7), line('B1', RP.RADIO_HELLO, 8),
             line('C1', '0000D002', 9)]
    say = SimpleNamespace(with_masters={'00000100': lines}.get, dials={RP.RADIO_HELLO: {'DATA.Type': '7'},
                                                                       '0000D001': {'DATA.Type': '7'}})
    rec = {'FormID': '00000100', 'EditorID': 'Shows', 'DATA.Flags': '21'}
    assert [r['FormID'] for r in RP.radio_lines(say, rec)] == ['A1', 'A2', 'B1']
    radio = RA.Radio.__new__(RA.Radio)
    written, keys, built = [], [], []
    radio.builder = SimpleNamespace(say=say, counts=Counter(), new_id=lambda key: keys.append(key) or len(keys),
                                    writer=SimpleNamespace(add_record=lambda sig, data: written.append((sig, data))))
    radio.stations = {7: {'EditorID': 'Drifter'}, 8: {'EditorID': 'Bruce'}, 9: {'EditorID': 'RadPack'}}
    radio._built = lambda act, quest, station, own, *_: built.append((act['EditorID'], quest, own)) or (
        [], [], [], [(RP.PLAYLIST_SCRIPT, {}, {})])
    assert radio.program(rec, 0x900, {}, {}) is None
    assert keys == ['QUST radio 00000100 00000007', 'QUST radio 00000100 00000008']
    assert [(name, quest, [r['FormID'] for r in own]) for name, quest, own in built] == [
        ('Shows_Drifter', 1, ['A1', 'A2']), ('Shows_Bruce', 2, ['B1'])]
    assert [sig for sig, _ in written] == ['QUST', 'QUST'] and radio.builder.counts['radio act quests'] == 2
    assert all(b'F3NV_RadioPlaylist' in data and b'FNV_Shows_' in data for _, data in written)


def test_a_station_a_script_starts_whose_line_ends_the_run_plays_on_demand(monkeypatch):
    """A script's live `<ref>.StartRadioConversation` (not a commented one) marks the station; its program is on
    demand only off the Pip-Boy (FO3's Galaxy News is started too) and with a Goodbye line. Every program gets its
    built receivers, the ones it is heard through; each built one's quest joins `programs`."""
    from fo4_import.spike import radio as RA
    text = 'begin gamemode\n  ;QuietREF.StartRadioConversation RadioHello\n  ShowREF.StartRadioConversation RadioHello\n'
    assert RA.START_CALL.findall(text) == ['ShowREF']
    made = []

    class Fake:
        """Records what the program is given."""

        def __init__(self, *args):
            made.append(args[5])

        def build(self, *args):
            """'built', recording the receivers and the station's references given."""
            made.append(args[-1])
            hosts.append(args[1])
            return 'built'
    hosts = []
    monkeypatch.setattr(RA, 'Program', Fake)
    radio = RA.Radio.__new__(RA.Radio)
    radio.builder = SimpleNamespace(counts=Counter())
    lounge = {'RecordFlags': str(RA.RADIO_STATION | RA.NON_PIPBOY)}
    radio.stations, radio.started = {7: lounge, 8: lounge, 9: {'RecordFlags': str(RA.RADIO_STATION)}}, {7, 8, 9}
    radio.refs = {7: ['R7'], 8: ['R8'], 9: ['R9', 'unbuilt', 'R9b']}
    radio.receivers = {7: ['S7', 'unbuilt'], 8: ['S8'], 9: ['S9']}
    radio.npc_radios, radio.programs = set(), []
    ref_ids = {'R7': 0x70, 'R8': 0x80, 'R9': 0x90, 'R9b': 0x92, 'S7': 0x71, 'S8': 0x81, 'S9': 0x91}
    assert radio._built({}, 1, 7, [{'DATA.Flags': '1'}], {}, ref_ids) == 'built'
    assert radio._built({}, 2, 8, [{'DATA.Flags': '2'}], {}, ref_ids) == 'built'
    assert radio._built({}, 3, 9, [{'DATA.Flags': '1'}], {}, ref_ids) == 'built'
    assert radio._built({}, 4, 6, [{'DATA.Flags': '1'}], {}, ref_ids) is None and radio.programs == [1, 2, 3]
    assert made == [True, ([0x71], 0), False, ([0x81], 0), False, ([0x91], 0)]
    assert hosts == [[0x70], [0x80], [0x90, 0x92]]
    assert radio.builder.counts['radio programs on demand'] == 1


def test_every_receiver_a_program_names_is_kept_persistent():
    """Receivers lists every placed radio of a placed station, started by a script or not (Enclave Radio); each is
    kept persistent, as a temporary one binds as `<nullptr form>`. A station never placed names none.
    See: docs/fork/fo4_radio.md#start-radio-conversation
    """
    from fo4_import.spike import radio as RA
    radio = RA.Radio.__new__(RA.Radio)
    radio.refs, radio.started = {7: ['R7'], 8: ['R8']}, {8}
    radio.receivers = {7: ['S7'], 8: ['S8'], 9: ['S9']}
    assert [radio.keeps({'FormID': r}) for r in ('S7', 'S8', 'S9', 'R7')] == [True, True, False, False]


def test_a_station_placed_more_than_once_holds_every_reference_in_its_own_alias():
    """Galaxy News (two references): an alias after Host on each, named in the Pip-Boy as Host is, so Fallout 4
    lists every one as a transmitter; a station placed once keeps Host alone.
    See: docs/fork/fo4_radio.md#transmitter-aliases
    """
    from fo4_import.spike import radio_program as RP
    assert RP.transmitter_aliases([0x99360, 0x22488], 0x500) == [
        (RP.HOST_ALIAS + 1, 'Transmitter1', 0x99360, None, 0x500),
        (RP.HOST_ALIAS + 2, 'Transmitter2', 0x22488, None, 0x500)]
    assert RP.transmitter_aliases([0x22488], 0x500) == []


def test_a_station_an_npc_plays_gets_one_invisible_receiver_on_its_frequency():
    """A live `SetNPCRadio <flag> <station>` (Lily's recording; not a commented one) gives the station one receiver
    activator, written once on vanilla's dummy-radio marker model and the station's frequency; others get none."""
    from fo4_import.spike import radio as RA
    from record_convert.base.plugin_reader import subrecords
    text = '  ;EDE.SetNPCRadio 1 QuietREF\n  LilyREF.SetNPCRadio 1 VLilyGrandkidsRecordingREF\n'
    assert RA.NPC_RADIO_CALL.findall(text) == ['VLilyGrandkidsRecordingREF']
    radio, written = RA.Radio.__new__(RA.Radio), []
    radio.builder = SimpleNamespace(counts=Counter(), new_id=lambda key: 0x500 + len(key),
                                    writer=SimpleNamespace(add_record=lambda sig, data: written.append(data)))
    lounge = {'RecordFlags': str(RA.RADIO_STATION | RA.NON_PIPBOY), 'EditorID': 'Lily'}
    radio.stations, radio.refs, radio.npc_radios, radio.made = {7: lounge, 8: lounge}, {7: ['a'], 8: ['b']}, {7}, set()
    radio.frequencies = RA.allocate({7: False, 8: False}, {})
    assert radio.npc_receiver(8) == 0 and radio.npc_receiver(7) == radio.npc_receiver(7) != 0
    subs = dict(subrecords(written[0][24:]))
    assert len(written) == 1 and subs[b'MODL'] == RA.NPC_RECEIVER_MODEL.encode() + b'\0'
    assert struct.unpack('<IffBB', subs[b'RADR'])[1] == RA.LOUNGE_FREQUENCIES[0]


def test_a_radio_placed_open_by_default_places_a_copy_that_starts_on():
    """A receiver some reference places Open by Default (Moriarty's radio) gets one copy, EditorID suffixed On,
    RADR Starts Active; that reference places it, its other references and plain activators keep their base."""
    from fo4_import.spike import radio as RA
    from fo4_import.spike import records as R
    from record_convert.base.plugin_reader import subrecords
    radio, written = RA.Radio.__new__(RA.Radio), []
    radio.builder = SimpleNamespace(counts=Counter(), writer=SimpleNamespace(
        derive_formid=lambda site, key: 0x900, add_record=lambda sig, data: written.append((sig, data))))
    radio.placed_on, radio.on = {'0002056C': 0x54E8B}, {}
    radr = struct.pack('<IffBB', RA.RECEIVER_OUTPUT, 98.0, 1.0, 0, 0)
    record = R.pack_acti(0x100, 'FNV_VintageRadioGNR01', 'Radio', 'm.nif', (0,) * 6, b'', '', 0, radr)
    radio.add_on(0x54E8B, record)
    radio.add_on(0x54E8B, record)
    radio.add_on(0x12345, R.pack_acti(0x101, 'FNV_Lever', '', 'm.nif', (0,) * 6, b'', ''))
    subs = dict(subrecords(written[0][1][24:]))
    assert len(written) == 1 and subs[b'EDID'] == b'FNV_VintageRadioGNR01On\0'
    assert struct.unpack('<IffBB', subs[b'RADR'])[1:] == (98.0, 1.0, 1, 0)
    assert radio.base_of({'FormID': '0002056C'}, 0x100) == 0x900 and radio.base_of({'FormID': '000C5689'}, 0x100) == 0x100
    assert radio.builder.counts['radios placed on'] == 1


def test_an_on_demand_programs_goodbye_line_ends_the_run():
    """The act's closing line (Goodbye) leads to no step on demand; on an always-on station it returns to
    RadioHello as before."""
    from fo4_import.spike import radio_program as RP
    program = RP.Program.__new__(RP.Program)
    program.topics = {RP.RADIO_HELLO: [{}]}
    program.steps = RP.steps(program.topics)
    bye, song = {'DATA.Flags': '1'}, {'DATA.Flags': '2'}
    program.on_demand = True
    assert (program.next_step(bye), program.next_step(song)) == (0, 1)
    program.on_demand = False
    assert program.next_step(bye) == 1


def test_a_silent_radio_line_is_kept_for_its_result_script_or_the_topic_it_leads_to(tmp_path, monkeypatch):
    """A radio line with no recording or song is built when it has a result script (FO3's RadioGoodbye stage
    setters) or a Choice past RadioHello (Galaxy News's relay lines); else it is left out."""
    from fo4_import.spike import radio_program as RP
    from fo4_import.spike.script import prefix
    monkeypatch.setattr(RP, 'recorded_voices', lambda export_dir: {})
    (tmp_path / f'{prefix("TIF__")}00087288.psc').write_text('ScriptName X')
    program = RP.Program.__new__(RP.Program)
    program.radio, program.quest, program.on_demand = SimpleNamespace(export_dir=None, sounds={}), 0x0100, True
    program.speakers = SimpleNamespace(station_voice=7, of=lambda voice: 0x0500)
    program.builder = SimpleNamespace(scripts=SimpleNamespace(dir=tmp_path), counts=collections.Counter(),
                                      say=SimpleNamespace(info=lambda *a, **k: b'INFO'))
    monkeypatch.setattr(RP, 'response_sounds', lambda skip=0: {})
    program.topics = {RP.RADIO_HELLO: [], '00058CC3': []}
    bye = {'FormID': '00087288', 'ParentDIAL': '00058CC3', 'DATA.Flags': '1'}
    assert program._line(bye, {}) == b'INFO'
    silent = {'FormID': '00087289', 'ParentDIAL': '00058CC3', 'ChoiceCount': '1'}
    assert program._line({**silent, 'Choice[0]': RP.RADIO_HELLO}, {}) == b''
    assert program.builder.counts['radio line left out (no recording or song)'] == 1
    program.next_step = lambda line: 2
    assert program._line({**silent, 'Choice[0]': '00058CC3'}, {}) == b'INFO'


def test_a_station_with_no_voice_and_only_sounds_speaks_on_the_default_voice(monkeypatch):
    """Oscar Zulu (FFRadioSignal02) has no VNAM and no recording, only sounds; Black Mountain takes its lines' voice."""
    from fo4_import.spike import radio_program as RP
    line = {'FormID': '00093BA8', 'ParentDIAL': RP.RADIO_HELLO}
    radio = SimpleNamespace(builder=SimpleNamespace(counts=collections.Counter()), export_dir=None)
    voices = {}
    monkeypatch.setattr(RP, 'recorded_voices', lambda export_dir: voices)
    program = RP.Program(radio, {'FormID': '00093BAD', 'EditorID': 'Q'}, 1, {}, [line])
    assert program.speakers.station_voice == RP.DEFAULT_VOICE
    voices[0x93BA8] = 0x148135
    assert RP.Program(radio, program.rec, 1, {}, [line]).speakers.station_voice == 0x148135


def test_a_step_scene_plays_each_song_on_its_own_gated_phase():
    """A step scene: its first topic's phase, later topics only while Said is 0, then each song phase only on its
    CurrentSong, playing its SNDR through a Radio action's sound (HTID), as DiamondCityRadioMusicScene's songs; its
    end fragment is F3NV_RadioScene's."""
    from fo4_import.spike import radio_program as RP
    from fo4_import.base.vmad import scene_fragments
    from fo4_import.spike.holotapes import pack_scene
    from record_convert.base.plugin_reader import subrecords
    gates = [b'', RP.quest_var(0x0100, RP.SAID, 0), RP.quest_var(0x0100, RP.CURRENT_SONG, 1)]
    record = pack_scene(0x0200, 'Step', 0x0100, [0x0300, 0x0301, 0], RP.PLAYLIST_FLAGS, RP.HOST_ALIAS, 0,
                        sounds=[0, 0, 0x0401], conditions=gates, vmad=scene_fragments(RP.SCENE_SCRIPT, RP.SCENE_END))
    subs = subrecords(record[24:])
    tags = [t for t, _ in subs]
    assert tags[1] == b'VMAD' and b'F3NV_RadioScene' in subs[1][1] and subs[1][1].endswith(b'Fragment_End\0\0')
    assert [d for t, d in subs if t == b'CIS2'] == [b'::Said_var\0', b'::CurrentSong_var\0']
    ctda = subs[tags.index(b'CTDA')][1]
    assert struct.unpack_from('<fH', ctda, 4) == (0.0, CD.FO4.index('GetVMQuestVariable'))
    assert struct.unpack_from('<I', ctda, 12)[0] == 0x0100
    sounds = [struct.unpack('<I', d)[0] for t, d in subs if t == b'HTID']
    topics = [struct.unpack('<I', d)[0] for t, d in subs if t == b'DATA']
    assert sounds == [0, 0, 0x0401] and topics == [0x0300, 0x0301, 0]


def test_a_stations_steps_follow_its_lines_choices_from_radiohello():
    """Steps are the topic sets lines choose from, RadioHello first; a line without Choices (or naming a topic the
    station has no lines in) returns to RadioHello. Black Mountain's shape: a song, then one of its segments, each
    segment line leading to the segment again or back to RadioHello. A topic no line chooses (one a script starts)
    starts steps of its own after those; a station without RadioHello lines has none."""
    from fo4_import.spike import radio_program as RP
    hello, seg_a, seg_b, other = RP.RADIO_HELLO, '0000A001', '0000A002', '0000FFFF'

    def line(*choices):
        return {'ChoiceCount': str(len(choices)), **{f'Choice[{i}]': c for i, c in enumerate(choices)}}
    topics = {hello: [line(seg_a, seg_b)], seg_a: [line(seg_a), line(hello)], seg_b: [line(other)]}
    assert RP.steps(topics) == [(hello,), (seg_a, seg_b), (seg_a,)]
    assert RP.choices(line(other), topics) == (hello,) and RP.choices(line(), topics) == (hello,)
    raul, intro, music = '0000B001', '0000B002', '0000B003'
    scripted = {**topics, raul: [line()], intro: [line(music)], music: [line()]}
    assert RP.steps(scripted) == [(hello,), (seg_a, seg_b), (seg_a,), (raul,), (intro,), (music,)]
    assert RP.steps({raul: [line()]}) == []


def test_a_radio_activator_becomes_a_receiver_on_its_stations_frequency():
    """An FNV activator naming a placed Pip-Boy station gets RADR on that station's frequency, off until activated,
    and FNAM Is a Radio; a Non-Pipboy (lounge) station's frequency is outside the Pip-Boy's band; one naming no
    placed station stays a plain activator."""
    from fo4_import.spike import radio as RA
    from record_convert.base.plugin_reader import subrecords
    radio = RA.Radio.__new__(RA.Radio)
    lounge = {'RecordFlags': str(RA.RADIO_STATION | RA.NON_PIPBOY)}
    radio.builder, radio.refs, radio.stations_of = SimpleNamespace(counts=Counter()), {5: ['a'], 9: ['b'], 3: ['c']}, \
        {1: 9, 2: 7, 4: 3}
    radio.stations = {5: {'RecordFlags': str(RA.RADIO_STATION)}, 9: {'RecordFlags': str(RA.RADIO_STATION)}, 3: lounge}
    radio.frequencies = RA.allocate({5: True, 9: True, 3: False}, {})
    data = radio.receiver(1)
    assert struct.unpack('<IffBB', data) == (RA.RECEIVER_OUTPUT, RA.FREQUENCIES[1], RA.RECEIVER_VOLUME, 0, 0) and radio.receiver(2) == b''
    assert struct.unpack('<IffBB', radio.receiver(4))[1] == RA.LOUNGE_FREQUENCIES[0]
    subs = dict(subrecords(R.pack_acti(0x10, 'Radio', 'Radio', 'r.nif', (0,) * 6, b'', '', 0, data)[24:]))
    assert subs[b'FNAM'] == struct.pack('<H', R.IS_A_RADIO) and subs[b'RADR'] == data


def test_standings_quests_hang_off_vanillas_event_nodes_after_their_last_child():
    """A Story Manager quest node goes under Fallout4.esm's event node after its last child (the one no sibling
    names as previous), sharing the event; an int array property packs as VMAD type 13."""
    from fo4_import.base.support_records import SHARES_EVENT, pack_story_node
    from fo4_import.spike import standings as ST
    from script_convert.pipeline import script_entry
    from record_convert.base.plugin_reader import subrecords

    def node(fid, parent, previous):
        return pack_story_node(fid, f'N{fid}', parent, previous, (0x99,))
    raw = b''.join(node(fid, 0x50, prev) for fid, prev in ((0x51, 0), (0x52, 0x51), (0x53, 0x52)))
    raw += node(0x60, 0x70, 0)
    assert ST.last_child(raw, 0x50) == 0x53 and ST.last_child(raw, 0x80) == 0
    subs = dict(subrecords(node(0x54, 0x50, 0x53)[24:]))
    assert struct.unpack('<I', subs[b'DNAM'])[0] == SHARES_EVENT and struct.unpack('<I', subs[b'NNAM'])[0] == 0x99
    entry = script_entry('S', {}, {'KillMurders': ('ints', [1, 0, 2])})
    assert entry.endswith(struct.pack('<BBI3i', 13, 1, 3, 1, 0, 2))


def test_each_crime_tracking_faction_gets_its_crime_count_globals_in_list_order():
    """Two crime-tracking factions and an evil one: MajorCounts and MinorCounts list one long global per crime
    faction, keyed on the faction, in CrimeFactions' order; the assault event has its quest under AssualtActorEvent.
    See: docs/fork/fo4_pipeline.md#crime-counts
    """
    from fo4_import.spike import standings as ST

    written = []
    writer = SimpleNamespace(derive_formid=lambda site, key: hash((site, key)) & 0xFFFFFF,
                             add_record=lambda sig, rec: written.append((sig, rec)))
    st = ST.Standings.__new__(ST.Standings)
    st.builder = SimpleNamespace(writer=writer, fnv_id=lambda fnv: 0x02000000 | fnv, built=[])
    st.doc = {'factions': [{'form': ['F', 0x1A], 'crime': True, 'evil': False, 'reputation': None},
                           {'form': ['F', 0x1B], 'crime': False, 'evil': True, 'reputation': None},
                           {'form': ['F', 0x1C], 'crime': True, 'evil': False, 'reputation': None}]}
    lists = st._lists()
    globs = {struct.unpack('<I', rec[12:16])[0]: rec for sig, rec in written if sig == 'GLOB'}
    flst = {struct.unpack('<I', rec[12:16])[0]: [struct.unpack('<I', d)[0] for t, d in subrecords(rec[24:])
                                                 if t == b'LNAM'] for sig, rec in written if sig == 'FLST'}
    assert flst[lists['CrimeFactions']] == [0x0200001A, 0x0200001C]
    assert ST.crime_list_id(st.builder) == lists['CrimeFactions']
    for kind in ST.COUNTS:
        keys = [writer.derive_formid(ST.SITE, f'{kind} crimes {f:06X}') for f in (0x1A, 0x1C)]
        assert flst[lists[f'{kind}Counts']] == keys and all(k in globs for k in keys)
    assert dict(subrecords(globs[keys[0]][24:]))[b'FNAM'] == b'l'
    assert ST.EVENTS[b'ASSU'] == ('F3NV_FalloutAssaultEvent', 0x245FCF)


def test_a_mods_own_factions_actors_and_reputation_stay_its_own_in_the_standings():
    """Index 5's faction, actor and reputation go in whole, keyed on the object id as ever; the game's stay."""
    from fo4_import.spike import standings as ST
    from record_convert.character_data_falloutnv import character_data

    flst, keys = {}, []
    writer = SimpleNamespace(derive_formid=lambda site, key: keys.append(key) or len(keys),
                             add_record=lambda sig, rec: flst.update({dict(subrecords(rec[24:]))[b'EDID'].decode(): [
                                 struct.unpack('<I', d)[0] for t, d in subrecords(rec[24:]) if t == b'LNAM']}))
    facts = [{'FormID': '0000001A', 'DATA.Flags2': '1', 'WMI1.Reputation': '00000F43'},
             {'FormID': '0500001B', 'DATA.Flags2': '1', 'DATA.Flags': '2', 'WMI1.Reputation': '05021F3A'}]
    settings = [{'EditorID': name, 'DATA.Value': value} for name, value in (
        ('fAlignVeryEvilMaxKarma', '-750'), ('fAlignEvilMaxKarma', '-250'), ('fAlignGoodMinKarma', '250'),
        ('fAlignVeryGoodMinKarma', '750'))]
    st = ST.Standings.__new__(ST.Standings)
    st.doc = character_data({'FACT': facts, 'NPC_': [_actor_row(0x05000100)], 'GMST': settings}, [], 'Mod.esm', 'falloutnv')
    st.builder = SimpleNamespace(writer=writer, fnv_id=lambda fnv: fnv + 0x02000000, built=['FalloutNV.esm'],
                                 npc_ids={0x05000100: 0x07000100}, ids=SimpleNamespace(is_own=lambda fid: fid >> 24 == 5))
    st._lists()
    lists = {name.rstrip('\0').removeprefix('FNV_Standings'): forms for name, forms in flst.items()}
    assert lists['CrimeFactions'] == [0x0200001A, 0x0700001B] and lists['EvilFactions'] == [0x0700001B]
    assert lists['VeryEvilActors'] == [0x07000100]
    assert st.reputations[0] == [0x02000F43, 0x07021F3A] and st.adds_reputation
    assert lists['ReputationFactions00021F3A'] == [0x0700001B]
    assert 'Major crimes 00001B' in keys and 'ReputationFactions00021F3A' in keys


def _actor_row(formid: int) -> dict:
    """An exported NPC_ of very evil karma."""
    return {'FormID': f'{formid:08X}', 'ACBS.Karma': '-900', 'ACBS.TemplateFlags': '0'}


def test_the_standings_quest_holds_the_games_disposition_settings_and_npcs_their_charisma(monkeypatch):
    """F3NV_FalloutStandings' disposition properties hold the export's fDisp* settings (one the game lacks stays
    unset), CrimeDays the exe's iCoolDownTimerSetting 3, and a converted NPC's PRPS carries its authored DATA
    Charisma as FO4's.
    See: docs/fork/fo4_pipeline.md#disposition
    """
    from fo4_import.spike import npc_skills as NS
    from fo4_import.spike import standings as ST

    st = ST.Standings.__new__(ST.Standings)
    st.doc, st.game, st.reputations, st.export_dir = {}, 'fo3', ([], []), Path('missing_export')
    st.settings = {'fDispActorCharBase': '-30.0', 'fDispActorCharMult': '10.0'}
    st.gmsts = [{'EditorID': 'fSpeechChallengeFailureBase', 'DATA.Value': '5.0'}]
    monkeypatch.setattr(ST, 'amount_table', lambda settings, game: {})
    amounts = st._amounts()
    assert (amounts['DispositionBase'], amounts['DispositionActorMult']) == (('float', -30.0), ('float', 10.0))
    assert 'DispositionPlayerMult' not in amounts
    assert (amounts['SpeechFailureBase'], amounts['SpeechFailureMult']) == (('float', 5.0), ('float', 50.0))
    assert amounts['CrimeDays'] == ('int', 3)
    monkeypatch.setattr(NS, 'actor_value_form', lambda name, index: {'Charisma': 0x2C3}.get(name))
    prps = dict(subrecords(NS.with_charisma({'DATA.Charisma': '7'}, 1)(b'')))[b'PRPS']
    assert struct.unpack('<If', prps) == (0x2C3, 7.0)
    assert NS.with_charisma({}, 1) is None


@pytest.mark.skipif(not (FNV_EXPORT / 'GMST.txt').exists(), reason='needs the FalloutNV.esm export')
def test_the_standings_quest_holds_the_games_karma_texts_and_major_change():
    """A karma change shows FNV's sKarma* texts, major past iKarmaChangeThreshold (the engine's 250).
    See: docs/fork/fo4_pipeline.md#karma-messages
    """
    from fo4_import.spike import standings as ST

    st = ST.Standings.__new__(ST.Standings)
    st.export_dir = FNV_EXPORT
    texts = st._karma_texts()
    assert texts['KarmaMinorGained'] == ('string', "You've gained Karma!")
    assert texts['KarmaMajorLost'] == ('string', "You've lost Karma!")
    assert texts['KarmaMajorChange'] == ('float', 250.0)


def test_reward_karma_goes_through_the_standings_quest_on_fallout4(monkeypatch):
    """RewardKarma calls the standings quest's ModKarma, which clamps and announces."""
    from script_convert.converter import ScriptConverter
    from script_convert.cross_ref import CrossRefGraph

    monkeypatch.setenv('TES4SKYRIM_PAPYRUS_TARGET', 'fallout4')
    src = 'scn T\nbegin ScriptEffectStart\n  RewardKarma -50\nend\n'
    out = ScriptConverter(CrossRefGraph()).convert_standalone('T', src, 'ActiveMagicEffect', 'T')
    assert 'TES4Standings.ModKarma(-50' in out and 'F3NV_FalloutStandings Property TES4Standings' in out


def test_an_outfit_wears_one_item_per_slot_the_best_rated_as_fnv_equips():
    """Red Lucy's duster (DT 6) and sleepwear (DT 0) share the upper body: the duster is worn; a hat and a
    leveled list are worn too."""
    duster, sleepwear, hat, listed = 0x10D8DB, 0x340E6, 0x1, 0x2
    npcs = N.Npcs.__new__(N.Npcs)
    records = {duster: ('ARMO', {'BMDT.BipedFlags': '4'}), sleepwear: ('ARMO', {'BMDT.BipedFlags': '4'}),
               hat: ('ARMO', {'BMDT.BipedFlags': '1'}), listed: ('LVLI', {})}
    fields = {duster: {'rating': 6.0, 'value': 70}, sleepwear: {'rating': 0.0, 'value': 6}, hat: {'rating': 1.0}}
    npcs.builder = SimpleNamespace(items=SimpleNamespace(records=records), equipment=SimpleNamespace(fnv=fields))
    assert npcs._dressed([sleepwear, duster, hat, listed]) == {duster, hat, listed}


def test_a_reference_whose_enable_parent_is_not_built_starts_as_the_parent_leaves_it(monkeypatch):
    """Parent 0x2000 starts disabled: child 0x1000 (unbuilt parent) starts disabled, child 0x1001 (opposite bit)
    enabled; with the parent built, the child keeps its own flag."""
    def xesp(parent, opposite):
        """One XESP field."""
        return [(b'XESP', struct.pack('<IB3x', parent, opposite))]
    monkeypatch.setattr(PL, '_scan', lambda: ({0x1000: xesp(0x2000, 0), 0x1001: xesp(0x2000, 1)}, {0x2000: 0x800}))
    assert PL.starts_disabled({'FormID': '00001000', 'RecordFlags': '0'}, {})
    assert not PL.starts_disabled({'FormID': '00001001', 'RecordFlags': '0'}, {})
    assert not PL.starts_disabled({'FormID': '00001000', 'RecordFlags': '0'}, {'00002000': 0x123})


def test_a_receiver_of_a_station_past_the_free_frequencies_stays_a_plain_activator():
    """With more placed Pip-Boy stations than FREQUENCIES, a receiver naming the last one gets no RADR."""
    from fo4_import.spike import radio as RA
    radio = RA.Radio.__new__(RA.Radio)
    count = len(RA.FREQUENCIES) + 1
    radio.builder, radio.refs = SimpleNamespace(counts=Counter()), {i: ['r'] for i in range(count)}
    radio.stations = {i: {'RecordFlags': str(RA.RADIO_STATION)} for i in range(count)}
    radio.stations_of = {100: count - 1, 101: 0}
    radio.frequencies = RA.allocate({i: True for i in range(count)}, {})
    assert radio.receiver(100) == b'' and radio.receiver(101) != b''


def test_a_station_whose_slot_another_plugin_holds_takes_the_first_free_one():
    """The Pitt beside Anchorage: a station keeps its slot by FormID order when no plugin ahead holds it, else
    takes the first free one; its master's stations keep theirs; the lounge band the same.
    See: docs/fork/fo4_radio.md#frequencies
    """
    from fo4_import.spike import radio as RA
    held = {1: RA.FREQUENCIES[0], 2: RA.FREQUENCIES[1]}
    placed = {1: True, 2: True, 0x01000879: True, 0x0100B12E: True, 0x01000900: False}
    taken = frozenset({RA.FREQUENCIES[2], RA.LOUNGE_FREQUENCIES[0]})
    assert RA.allocate(placed, held, taken) == {1: RA.FREQUENCIES[0], 2: RA.FREQUENCIES[1],
                                                0x0100B12E: RA.FREQUENCIES[3], 0x01000879: RA.FREQUENCIES[4],
                                                0x01000900: RA.LOUNGE_FREQUENCIES[1]}


def test_every_build_of_a_game_gives_each_station_one_frequency_none_within_the_fuzzy_range():
    """Over the exported FO3 and FNV plugins (DLC, packs, mods): a station has the same frequency in every build
    that places it, and no two of a game's stations are closer than fRadioStationFuzzyRange (0.5).
    See: docs/fork/fo4_radio.md#frequencies
    """
    from fo4_import.base.source import GAME_PLUGINS
    from fo4_import.spike import radio as RA
    root = Path('export')
    for game in GAME_PLUGINS.values():
        folders = [root / n for n in game if (root / n / '_HEADER.txt').is_file()]
        if len(folders) < 2:
            pytest.skip('needs the exports')
        owned = {}
        for folder in folders:
            for fid, frequency in RA.frequencies(folder).items():
                assert owned.setdefault(RA.owner_key(folder, fid), frequency) == frequency
        used = sorted(owned.values())
        assert all(b - a >= 0.5 for a, b in zip(used, used[1:]))


def test_an_owner_npc_a_master_made_keeps_its_master_form():
    """owners_from_masters: an NPC named as an owner (XOWN) maps to the NPC its master's ledger made; others drop.
    See: docs/fork/fo4_gui.md#addon-refs
    """
    folder = Path('export/NVBI Version 1 dot 55')
    if not (folder / '_HEADER.txt').is_file():
        pytest.skip('NVBI is not exported here')
    npcs = {int(r['FormID'], 16) for r in CB.export_records(folder, 'NPC_')}
    owners = sorted(CB.named_owners(folder) & npcs)
    made = {CB.NPC_KEY.format(fnv): 0x02000800 + n for n, fnv in enumerate(owners[::2])}
    writer = SimpleNamespace(from_master=lambda site, key: made.get(key) if site == CB.MADE_SITE else None)
    found = CB.owners_from_masters(SimpleNamespace(writer=writer), folder)
    assert owners and found == {fnv: made[CB.NPC_KEY.format(fnv)] for fnv in owners[::2]}
