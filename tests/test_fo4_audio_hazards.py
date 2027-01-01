"""The audio and hazard passes: FNV's hazards, water spells, hums, ambience, reverbs, music standing and zones."""

import struct
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

from fo4_import.spike import acoustics as AC
from fo4_import.spike import conditions as C
from fo4_import.spike import exterior_spaces as ES
from fo4_import.spike import music as MU
from fo4_import.spike import placed_sounds as PS
from fo4_import.spike import radiation as RA
from fo4_import.spike import regions as RG
from fo4_import.spike import reverbs as RV
from fo4_import.spike import sounds as SO
from fo4_import.spike import water_spells as WS
from fo4_import.spike.sounds import within
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_subrecord


class Writer:
    """Records kept as (signature, [(tag, data)]); ids counted up, one per (site, key)."""

    def __init__(self):
        """Nothing written."""
        self.records, self.ids = [], {}

    def derive_formid(self, site, key):
        """A stable id for (site, key)."""
        return self.ids.setdefault((site, key), 0x01000800 + len(self.ids))

    def add_record(self, sig, data):
        """Keep the record."""
        self.records.append((sig, list(subrecords(data[24:]))))


def stub(**fields):
    """A builder with a Writer, counts, 1:1 FNV ids and `fields`."""
    return SimpleNamespace(writer=Writer(), counts=Counter(), fnv_id=lambda f: 0x01000000 | f, **fields)


def fit(magnitude, seconds=0):
    """An EFIT."""
    return struct.pack('<fII', magnitude, 0, seconds)


def test_each_rate_and_radius_is_its_own_hazard_at_fnv_rate():
    """Two pairs of one rate share a spell; the radius is in feet, the taper at the template's share of it."""
    hazards = object.__new__(RA.Hazards)
    hazards.builder, hazards.made, hazards.spells = stub(), {}, {}
    dnam = bytearray(52)
    struct.pack_into('<f', dnam, RA.RADIUS_AT, 12.0)
    struct.pack_into('<f', dnam, RA.FULL_AT, 3.0)
    hazards.hazard = [(b'EDID', b'T\0'), (b'DNAM', bytes(dnam))]
    hazards.spell = [(b'EDID', b'S\0'), (b'EFIT', fit(10.0)), (b'EFIT', fit(1.0))]
    hazards.fits = [(10.0, 0), (1.0, 0)]
    first, second = hazards.of(5.0, 512.0), hazards.of(5.0, None)
    assert first != second and first == hazards.of(5.0, 512.0)
    spell, hazard, small = (dict(subs) for _, subs in hazards.builder.writer.records)
    assert [s for s, _ in hazards.builder.writer.records] == ['SPEL', 'HAZD', 'HAZD']
    magnitudes = [struct.unpack_from('<f', d)[0] for t, d in hazards.builder.writer.records[0][1] if t == b'EFIT']
    assert magnitudes == [5.0, 0.5]
    assert struct.unpack_from('<f', hazard[b'DNAM'], RA.RADIUS_AT)[0] == 24.0
    assert struct.unpack_from('<f', hazard[b'DNAM'], RA.FULL_AT)[0] == 6.0
    assert struct.unpack_from('<f', small[b'DNAM'], RA.RADIUS_AT)[0] == 12.0


def test_an_explosions_radiation_is_a_hazard_of_its_mean_rate_for_its_time(monkeypatch):
    """10 rads a second fading over 10 s within 1024 units: 5 for 10 s over 48 feet; an explosion without none."""
    monkeypatch.setattr(RA, 'blasts', lambda: {0x41: (10.0, 10.0, 1024.0)})
    made = []
    hazards = object.__new__(RA.Hazards)
    hazards.builder, hazards.made = stub(), {}
    hazards._write = lambda *key: made.append(key) or 0x900
    assert (hazards.blast(0x41), hazards.blast(0x42), made) == (0x900, 0, [(5.0, 1024.0, 10.0)])
    hazards._spell = lambda rate: 0x901
    dnam = hazards._data(bytearray(struct.pack('<I2f', 0, 12.0, 0.0) + bytes(40)), *made[0])
    assert struct.unpack_from('<2f', dnam, RA.RADIUS_AT) == (48.0, 10.0)


def test_water_spells_take_the_fnv_spells_own_numbers(monkeypatch):
    """Rads irradiate and give a contact spell at rads × the wading setting; no rads gives clean water, no contact."""
    monkeypatch.setattr(WS, 'setting', lambda export_dir, name, default: 0.5 if name == WS.WADE_SETTING[0] else None)
    spells = object.__new__(WS.WaterSpells)
    effects = SimpleNamespace(pairs=lambda rec, but: [], tests=lambda rec, pairs: b'', when_ready=lambda write: write())
    spells.builder = stub(consumables=SimpleNamespace(effects=effects), export_dir='x')
    spells.drinks, spells.contacts = {}, {}

    def spell(edid, *rows):
        """An export SPEL of (effect, magnitude, seconds) rows."""
        out = {'EditorID': edid, 'EffectCount': str(len(rows))}
        for i, (effect, magnitude, seconds) in enumerate(rows):
            out.update({f'Effect[{i}].EFID': effect, f'Effect[{i}].Magnitude': str(magnitude),
                        f'Effect[{i}].Duration': str(seconds)})
        return out

    spells.fnv = {1: spell('Bad', (WS.HEALTH, 5, 1), (WS.RADIATION, 20, 0)), 2: spell('Clean', (WS.HEALTH, 2, 5))}
    body = [(b'EDID', b'T\0'), (b'EFIT', fit(9)), (b'EFIT', fit(9)), (b'EFIT', fit(9))]
    spells.templates = {WS.CLEAN: (0x11, body[:2]), WS.IRRADIATED: (0x12, body), WS.CONTACT: (0x13, body[:2])}
    assert spells.drink(1) and spells.contact(1) and spells.drink(2) and not spells.contact(2)
    assert spells.drink(99) == 0x11
    rows = [[struct.unpack('<f4xI', d) for t, d in subs if t == b'EFIT'] for _, subs in spells.builder.writer.records]
    assert rows == [[(5.0, 1), (20.0, 0), (0.0, 0)], [(10.0, 0)], [(2.0, 5)]]


def test_only_the_player_and_swimmers_take_rads_from_water(monkeypatch):
    """The vanilla effect keeps its id, data and conditions, then asks for the player or (flag 1) a swimmer."""
    vanilla = [(b'EDID', b'T\0'), (b'DATA', bytes(152)), (b'CTDA', bytes(32))]
    monkeypatch.setattr(WS, 'named', lambda fo4, sig, edid: (0x23F16, vanilla))
    builder = stub(fo4=b'')
    WS.spare_waders(builder)
    (sig, subs), = builder.writer.records
    added = [struct.unpack_from('<B3xfH', d) for _, d in subs[3:]]
    assert sig == 'MGEF' and subs[:3] == vanilla and not builder.writer.ids
    assert added == [(1, 1.0, C.FO4.index('GetIsID')), (0, 1.0, C.FO4.index('IsSwimming'))]


def test_a_terminal_hum_hangs_on_a_persistent_terminal_only(monkeypatch):
    """A persistent terminal is its marker's enable parent; a temporary one passes on its own parent, if any."""
    own = {0x10: [(b'XESP', struct.pack('<II', 0x99, 1))]}
    monkeypatch.setattr(PS, 'fields', lambda: own)
    builder = stub(ref_ids={'00000099': 0x01000099}, bases={0x5: ('TERM', {'SNAM': '00000007'}), 0x6: ('TERM', {})},
                   sounds=SimpleNamespace(marker=lambda fnv: 0x01000700))
    assert PS.enable_parent(builder, {'FormID': '00000010'}, 0x01000010, True) == \
        pack_subrecord('XESP', struct.pack('<II', 0x01000010, 0))
    assert PS.enable_parent(builder, {'FormID': '00000010'}, 0x01000010, False) == \
        pack_subrecord('XESP', struct.pack('<II', 0x01000099, 1))
    assert PS.enable_parent(builder, {'FormID': '00000011'}, 0x01000011, False) == b''
    monkeypatch.setattr(PS, 'starts_disabled', lambda reference, ids: False)
    hum = PS.sound_ref(builder, {'FormID': '00000011', 'NAME': '00000005'}, 1, (1.0, 2.0, 3.0), True)
    assert dict(subrecords(hum[24:]))[b'NAME'] == struct.pack('<I', 0x01000700)
    assert struct.unpack_from('<I', hum, 8)[0] & 0x400
    assert PS.sound_ref(builder, {'FormID': '00000011', 'NAME': '00000006'}, 1, (0, 0, 0), False) == b''


def test_only_a_sound_fo4s_record_cannot_hold_gets_a_marker(monkeypatch):
    """One made at random does, whatever makes it; a loop only on a container, and silence nowhere."""
    loop, now_and_then, silence = 1, 2, 3
    monkeypatch.setattr(PS, 'chances', lambda: {now_and_then: 8, silence: 0})
    monkeypatch.setattr(PS, 'base_sounds', lambda: {0x11: loop, 0x12: now_and_then, 0x13: silence})
    for sig in ('STAT', 'MSTT', 'CONT'):
        assert [PS._sound(sig, base, {}) for base in (0x11, 0x12, 0x13, 0x14)] == [
            loop if sig == 'CONT' else 0, now_and_then, 0, 0]
    assert [PS._sound('ACTI', 0, {'SNAM': f'{sound:08X}'}) for sound in (1, 2, 3)] == [0, now_and_then, 0]
    assert PS._sound('DOOR', 0x12, {}) == 0 == PS._sound(None, 0x12, {})


def test_a_marker_repeats_as_often_as_fnv_rolls_its_sound(monkeypatch):
    """A chance of 8% a second is a mean of 12.5 seconds; a plain sound's marker has no REPT."""
    monkeypatch.setattr(SO, 'chances', lambda: {1: 8})
    sounds = object.__new__(SO.Sounds)
    sounds.builder, sounds.markers = stub(), {}
    sounds.records = dict.fromkeys((1, 2), {'EditorID': 'Tree'})
    sounds.descriptor = lambda fnv: 0x700
    assert sounds.marker(1) and sounds.marker(2)
    first, second = (dict(subs) for _, subs in sounds.builder.writer.records)
    assert struct.unpack('<ff?', first[b'REPT']) == (1.0, 24.0, True) and b'REPT' not in second


def test_loops_become_spans_of_the_day():
    """Neighboring periods alike join across midnight; a period without a loop plays the default."""
    assert AC.spans([]) == [] and AC.spans([0, 0, 0, 0]) == []
    assert AC.spans([7]) == [(7, 0.0, 0.0)] and AC.spans([7, 7, 0, 7]) == [(7, 0.0, 0.0)]
    assert AC.spans([1, 2, 1, 3]) == [(1, 6.0, 8.0), (2, 8.0, 18.0), (1, 18.0, 20.0), (3, 20.0, 6.0)]
    assert AC.spans([1, 2, 2, 1]) == [(2, 8.0, 20.0), (1, 20.0, 8.0)]


def test_hours_across_midnight_are_either_or():
    """A span within a day tests both ends; one across midnight either, and what follows too; all day nothing."""
    def ops(first, last):
        return [(d[0], struct.unpack_from('<f', d, 4)[0]) for _, d in subrecords(within(first, last))]
    assert ops(8.0, 18.0) == [(0x60, 8.0), (0x80, 18.0)]
    assert ops(20.0, 6.0) == [(0x61, 20.0), (0x80, 6.0)]
    assert within(0.0, 0.0) == b''


def test_a_region_rolls_its_one_shots_as_often_and_keeps_its_loops_on():
    """FNV's chance is out of 20,000,000 a second; a looping sound plays whatever its chance."""
    regions = object.__new__(RG.Regions)
    regions.builder = SimpleNamespace(sounds=SimpleNamespace(descriptor=lambda s: {5: 0x50, 6: 0x60}.get(s, 0),
                                                             loops=lambda s: s == 6))
    rdsd = struct.pack('<9I', 5, 0xF, 200_000, 6, 1, 50, 7, 0xF, 50)
    assert regions.entries(rdsd) == [RG.sound_entry(0x50, 0.01), RG.sound_entry(0x60, 1.0, 1)]


def test_the_bathroom_preset_is_vanillas_nautical_reverb():
    """IntNauticalRoomsSmallReverb's DATA is the EAX bathroom in FO4's units."""
    values = struct.unpack(RV.DATA, RV.data(RV.PRESETS[5]))
    assert values == (1490, 5000, -10, -12, -3, 10, 54, 5, 11, 100, 60, 0)


def music(fnv, factions=None):
    """A Music over FNV records `fnv` {FormID: [(tag, data)]}, its file tracks named rather than written; no place has
    battle music of its own."""
    out = object.__new__(MU.Music)
    out.builder = stub(factions=factions or {})
    out.made, out.tracks, out.lists, out.scored, out.fnv, out.markers = {}, {}, {}, set(), fnv, {}
    out.battles = SimpleNamespace(places={}, owner=lambda controller, cell: 0, region=lambda cell: 0)
    out.file_track = lambda name, when=MU.ANY, tests=(), faction=0: out.tracks.setdefault((name, when, tests), len(out.tracks) + 1)
    return out


def location(edid, *layers):
    """A location MSET whose day stems are `layers` (file, boundary)."""
    subs = [(b'EDID', edid + b'\0'), (b'NAM1', struct.pack('<i', MU.LOCATION)), (b'PNAM', bytes([2 ** len(layers) - 1]))]
    for (file_tag, bound_tag, _), (name, boundary) in zip(MU.LAYERS[0], layers):
        subs += [(file_tag, name + b'\0'), (bound_tag, struct.pack('<f', boundary))]
    return subs


def ref(value):
    """A FormID subrecord's data."""
    return struct.pack('<I', value)


def test_a_layered_set_is_a_zone_per_stem():
    """Each boundary is a circle of R * sqrt(share) playing the stem of the least boundary reaching it."""
    made = music({1: location(b'Set', (b'low', 100.0), (b'mid', 50.0), (b'high', 20.0)),
                  2: [(b'NAM1', bytes([4, 0, 0, 0])), (b'LNAM', ref(1))]})
    rings = made._rings({(0, 0): 0xCE}, 0xAB, 1.0, 1.0, 1000.0, 2)
    assert [round(r[1][2], 1) for r in rings] == [1000.0, 707.1, 447.2]
    assert [k for k, _, _ in rings] == ['000000AB', '000000AB 50', '000000AB 20']
    assert [r[2] for r in rings] == [(2, 100.0, 0xCE), (2, 50.0, 0xCE), (2, 20.0, 0xCE)]
    assert [name for name, _, _ in made.tracks] == ['low', 'mid', 'high']


def test_each_controller_and_depth_has_a_type_of_its_own():
    """Two controllers of one set differ, as their battle music may; a deeper zone's copy has a lower priority number;
    one without a set plays silence."""
    made = music({1: location(b'Set', (b'a', 100.0)), 2: [(b'LNAM', ref(1))], 3: [(b'LNAM', ref(1))], 4: []})
    types = [made.controller(2), made.controller(3), made.controller(2, rank=2), made.controller(4)]
    assert len(set(types)) == 4 and made.controller(2) == types[0] and set(made.battles.places) == set(types)
    records = [dict(subs) for sig, subs in made.builder.writer.records if sig == 'MUSC']
    assert [struct.unpack('<HH', r[b'PNAM']) for r in records] == [(80, 0), (80, 0), (78, 0), (80, 0)]
    assert [made.lists[t] for t in types] == [[1], [1], [1], [made.quiet()]]


def test_music_regions_leave_the_other_sounds_of_a_cell_alone():
    """A zone's region does not override: one that does silences the ambience of every cell it reaches."""
    made = music({1: location(b'Set', (b'a', 100.0)), 2: [(b'LNAM', ref(1))]})
    made.switches, made.markers = SimpleNamespace(refs={}), {0xCE: [(0xAB, 100.0, 100.0, 500.0, 2)]}
    assert made.zones(7, 0, {(0, 0): 0xCE}) == {0xCE: [1 + max(made.lists)]} and made.scored == {0xCE}
    subs = next(dict(subs) for sig, subs in made.builder.writer.records if sig == 'REGN')
    assert subs[b'RDAT'] == struct.pack('<IBB2x', MU.SOUND, 0, MU.ZONE_PRIORITY) and subs[b'RDMO'] == ref(made.controller(2))


def test_a_reaction_list_plays_only_under_its_reaction():
    """The enemy list differs: its tracks test it, the base list's test its absence; an equal list adds nothing."""
    made = music({1: location(b'A', (b'a', 100.0)), 3: location(b'B', (b'b', 100.0)),
                  2: [(b'NAM1', bytes(4)), (b'RNAM', ref(0x50)), (b'HNAM', ref(1)), (b'YNAM', ref(3)), (b'ZNAM', ref(1))]},
                 {0x50: 0x01000050})
    assert made.standing(2) == [((1,), ((MU.NOT_EQUAL, 1),), 0x01000050), ((3,), ((MU.EQUAL, 1),), 0x01000050)]
    made.controller(2)
    assert [(name, tests) for name, _, tests in made.tracks] == [('a', ((MU.NOT_EQUAL, 1),)), ('b', ((MU.EQUAL, 1),))]
    plain = music({1: location(b'A', (b'a', 100.0)), 2: [(b'NAM1', bytes([5, 0, 0, 0])), (b'HNAM', ref(1))]})
    assert plain.standing(2) == [((1,), (), 0)] and plain.lists[plain.controller(2)] == [1]


def test_a_reaction_test_names_the_player_faction():
    """A track's condition is GetFactionCombatReaction(faction, FO4's PlayerFaction), before its hours."""
    made = object.__new__(MU.Music)
    made.builder = stub(export_dir=Path('x'), data_dir=Path('d'), sounds=SimpleNamespace(jobs=[]))
    made.tracks, made.jobs = {}, []
    made.file_track('a.mp3', MU.NIGHT, ((MU.EQUAL, 1),), 0x01000050)
    assert ('FNV music track', "a|((129, 6.0), (65, 20.0))|((0, 1),)|000050") in made.builder.writer.ids
    subs = made.builder.writer.records[0][1]
    ctdas = [d for t, d in subs if t == b'CTDA']
    assert dict(subs)[b'CITC'] == struct.pack('<I', 3) and len(ctdas) == 3
    assert struct.unpack_from('<BxxxfHxxII', ctdas[0]) == (0, 1.0, C.FO4.index(MU.REACTION_TEST), 0x01000050, 0x1C21C)
    assert [struct.unpack_from('<B3xf', d) for d in ctdas[1:]] == [(0x81, 7.0), (0x41, 19.0)]


def test_folder_music_plays_its_files_and_a_world_falls_back_to_the_default():
    """FO3's `dungeon\\` plays each file; a world without ZNAM plays DOBJ's default; nothing shipped is silence."""
    made = music({})
    made.musc = {7: {'EditorID': 'DefaultDungeon', 'FNAM.FileName': 'dungeon\\'},
                 8: {'EditorID': 'DefaultExplore', 'FNAM.FileName': 'explore\\'}}
    shipped = {'dungeon\\': ['dungeon\\a.mp3', 'dungeon\\b.mp3'], 'explore\\': ['explore\\c.mp3']}
    made.files = lambda name: shipped.get(name, [])
    made.write_type = lambda fid, edid, tracks, priority: (edid, tuple(tracks), priority)
    made.worlds, made.defaults = {1: 7, 2: 0}, struct.pack('<10I', *[0] * 9, 8)
    assert made.music_type(7) == ('FNV_DefaultDungeon', (1, 2), 80)
    assert made.world(2) == ('FNV_DefaultExplore', (3,), 80) and made.world(1) == made.music_type(7)
    assert made.music_type(99) == ('FNV_MusicSilence', (made.quiet(),), 80) and made.music_type(0) == made.music_type(99)
    assert made.world(2, 0x70) == ('FNV_DefaultExplore_00000070', (3,), MU.UNDER_ZONES)
    assert ('FNV music', '00000008 in 00000070') in made.builder.writer.ids


def test_a_zone_ranks_over_the_wider_zones_of_other_music_it_overlaps():
    """A zone is over each wider one of other music it overlaps, not its own."""
    assert MU.ranks([((0, 0, 100), 1), ((500, 0, 50), 2), ((10, 0, 40), 3), ((10, 0, 20), 4), ((5, 0, 10), 4)]) == [0, 0, 1, 2, 2]
    assert MU.ranks([((0, 0, 100), 1), ((10, 0, 40), 1)]) == [0, 0]


def test_squares_merge_a_row_of_cells():
    """Two neighbors in a row share a rectangle; a cell apart has its own."""
    points = [list(struct.iter_unpack('<2f', d)) for t, d in subrecords(ES.squares([(1, 0), (0, 0), (5, 2)])) if t == b'RPLD']
    assert points == [[(0.0, 0.0), (8192.0, 0.0), (8192.0, 4096.0), (0.0, 4096.0)],
                      [(20480.0, 8192.0), (24576.0, 8192.0), (24576.0, 12288.0), (20480.0, 12288.0)]]


def test_incidental_music_plays_by_day_and_night_where_no_zone_does():
    """The quiet cell lists a region of the set's two sounds, one-shots heard all around, at one over their mean
    interval; the scored one none."""
    spaces = object.__new__(ES.ExteriorSpaces)
    sounds = SimpleNamespace(
        around=lambda fnv, key, edid, conditions, kind: 0x01000000 | fnv if kind == ES.ONE_SHOT_TEMPLATE else 0)
    spaces.builder, spaces.world, spaces.cells = stub(sounds=sounds), 0x010DA726, {(0, 0): 0xA, (1, 0): 0xB}
    spaces.spaces = SimpleNamespace(outside={}, fnv={}, regions_at=lambda cell: (0x70, 0))
    spaces.incidental = {0x70: 0x80}
    spaces.sets = {0x80: {b'HNAM': ref(1), b'INAM': ref(2), b'DNAM': struct.pack('<f', 10), b'FNAM': struct.pack('<f', 30),
                          b'ENAM': struct.pack('<f', 40), b'GNAM': struct.pack('<f', 40)}}
    battles = SimpleNamespace(region=lambda cell: 0)
    out = spaces.by_cell(SimpleNamespace(scored={0xB}, battles=battles), 1)
    assert list(out) == [0xA] and len(out[0xA]) == 1
    entries = dict(spaces.builder.writer.records[0][1])[b'RDSA']
    assert entries == RG.sound_entry(0x01000001, 1 / 20) + RG.sound_entry(0x01000002, 1 / 40)


def test_the_cells_of_a_battle_region_play_the_worlds_music_as_their_own():
    """The cell whose region has battle music lists a region with the world's music type for it, and no sounds."""
    spaces = object.__new__(ES.ExteriorSpaces)
    spaces.builder, spaces.world, spaces.cells = stub(), 0x010DA726, {(0, 0): 0xA, (1, 0): 0xB}
    spaces.spaces, spaces.incidental = SimpleNamespace(outside={}, fnv={}, regions_at=lambda cell: (0,)), {}
    battles = SimpleNamespace(region={0xA: 0x70, 0xB: 0}.get)
    out = spaces.by_cell(SimpleNamespace(scored=set(), battles=battles, world=lambda fnv, region: fnv << 16 | region), 1)
    assert list(out) == [0xA]
    subs = dict(spaces.builder.writer.records[0][1])
    assert subs[b'RDMO'] == ref(0x10070) and b'RDSA' not in subs
