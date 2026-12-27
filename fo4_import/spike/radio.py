"""FNV radio stations as Fallout 4 transmitters and receivers, for the cell spike.

An FNV station is a talking activator (TACT) flagged Radio Station, placed
once; the Pip-Boy lists those not flagged Non-Pipboy, which only placed
radios play (the casino and Tops lounges). Its reference's XRDO (dropped by
the export, read from FalloutNV.esm) gives its reach: Everywhere, or a
radius around the reference or its position reference, static over the
last part of it. Fallout 4's Pip-Boy lists the transmitters in reach:
references of an activator like Fallout4.esm's RadioTransmitter, with XRDO
(frequency, weak-signal distances, Ignores Distance Checks).

Each station becomes a copy of RadioTransmitter named for it, on FNV's
FormID. A Pip-Boy station's references are placed persistent in the built
worldspace's persistent cell (one in an interior or past the build too, the
first world built taking interior ones), at the position reference when
there is one, on a free Pip-Boy frequency (FREQUENCIES, in station FormID
order, none another plugin of the game holds: allocate); a Non-Pipboy
station's stay where FNV places them, on a frequency outside the Pip-Boy's
band (LOUNGE_FREQUENCIES). F3NV_RadioStation names
the frequency on the base. Everywhere is Ignores Distance Checks, a radius
a weak signal from where FNV's static begins out to the radius, and a local
station (Linked Interiors, Current Cell Only) stays in its cell, reaching
LOCAL_REACH; a Worldspace one reaches WORLD_REACH in its own worldspace. An FNV
activator naming a station (RNAM) is a receiver on its frequency. Programs
are radio_program's.

See: docs/fork/fo4_radio.md#transmitters
"""

import functools
import re
import struct
from pathlib import Path

from fo4_import.base.install import source_walk
from fo4_import.base.source import GAME_PLUGINS, export_root, plugin_name
from fo4_import.base.support_records import pack_gmst
from fo4_import.base.vmad import quest_fragments
from fo4_import.base.writer import pack_fo4_record, pack_quest
from fo4_import.pipeline.export_index import (export_masters, export_records, index_names, master_names,
                                              oldest_first, own_records, source_game)
from fo4_import.spike import records as R
from fo4_import.spike.activators import fnv_links
from fo4_import.spike.quest import START_GAME
from fo4_import.spike.radio_program import Program, ends_run, older_lines, radio_lines
from record_convert.base.plugin_reader import first_sub, subrecords, walk
from record_convert.base.writer import pack_string_subrecord, pack_subrecord

#: FNV TACT record flags: Radio Station, and Non-Pipboy (a station only its placed radios play); FNV persistent.
RADIO_STATION, NON_PIPBOY, PERSISTENT = 0x20000, 0x10000000, 0x400
#: FNV XRDO broadcast range types Radius and Worldspace; FO4 XRDO flag Ignores Distance Checks.
RADIUS, WORLDSPACE, IGNORES_DISTANCE = 0, 2, 0x1
#: FNV XRDO range types heard only where the station stands: Linked Interiors and Current Cell Only.
LOCAL = (3, 4)
#: A local station's reach: the widest radius of Fallout4.esm's interior transmitters that heed distance.
LOCAL_REACH = 17800.0
#: A Worldspace station's reach, past the far corner of any worldspace; outside its own, only a way through doors counts.
WORLD_REACH = 1000000.0
#: The static % of a Radius station that gives none: both exes' fRadioStaticAtOuterRadiusPct:Audio (0.1).
OUTER_STATIC = 10.0
#: How far inside its reach a station without static starts to weaken, as vanilla's 4999 to 5000.
EDGE = 1.0
#: Fallout4.esm's transmitter activator each station copies.
TRANSMITTER = 'RadioTransmitter'
#: The Pip-Boy band's exe default top, its setting, and the top a past-it station opens (1.0 below vanilla's 117).
PIPBOY_TOP, TOP_SETTING, OPENED_TOP = 110.0, 'fPipboyRadioMaxFrequency', 116.0
#: Pip-Boy frequencies 1.0 or more from every vanilla transmitter: the exe's band (80 to 110), then up to OPENED_TOP.
FREQUENCIES = (80.0, 80.5, 81.0, 84.0, 84.5, 85.0, 90.0, 93.0, 96.0, 101.0, 108.5, 109.0, 109.5, 110.0,
               *(PIPBOY_TOP + 0.5 * n for n in range(1, int((OPENED_TOP - PIPBOY_TOP) * 2) + 1)))
#: Non-Pipboy frequencies: off the 80-110 band, 1.0 or more from vanilla's (0-4, 11, 22, 31-32, 42-44, 60-77, 303).
LOUNGE_FREQUENCIES = (5.0, 5.5, 6.0, 6.5, 7.0, 7.5, 8.0, 8.5, 9.0, 9.5, 10.0, 13.0, 13.5, 14.0, 14.5,
                      *(15.0 + 0.5 * n for n in range(13)))
#: The script a transmitter base carries, naming its frequency for F3NV_Radio.Heard.
STATION_SCRIPT = 'F3NV_RadioStation'
#: A receiver's volume (RADR), as RadioDiamondCityReceiverOff's.
RECEIVER_VOLUME = 1.0
#: A receiver's sound model: SOMMonoWorldRadio_02500_Jukebox (full to 350, silent at 2500), not the default 150 to 1600.
RECEIVER_OUTPUT = 0x23E390
#: Exported reference position keys.
POSITION = ('PosX', 'PosY', 'PosZ')
#: FNV condition GetIsID (a station quest's own condition names its talking activator).
GET_IS_ID = 72
#: `<ref>.StartRadioConversation` in a script line's code (before any `;` comment).
START_CALL = re.compile(r'^[^;\n]*?\b(\w+)\.startradioconversation\b', re.I | re.M)
#: `SetNPCRadio <flag> <station ref>` in a script line's code: an NPC plays the station.
NPC_RADIO_CALL = re.compile(r'^[^;\n]*?\bsetnpcradio\s+\S+\s+(\w+)', re.I | re.M)
#: The receiver SetNPCRadio places at an actor: DN070_JamaicaPlainDummyRadio's invisible marker model and bounds.
NPC_RECEIVER_MODEL, NPC_RECEIVER_BOUNDS = 'markers\\MarkerDummy01.nif', (-66, -66, -66, 66, 66, 66)
#: derive_formid site of a receiver's switched-on copy (key: the FNV ACTI FormID); RADR Starts Active's offset.
ON_SITE, STARTS_ACTIVE_AT = 'FNV radio on', 12
#: Size of a record header before its subrecords.
HEADER = 24


def switched_on(record: bytes, fid: int) -> bytes:
    """Packed receiver `record` on `fid`: EditorID suffixed On, RADR Starts Active, as vanilla's HamRadio beside
    HamRadioOFF.
    See: docs/fork/fo4_radio.md#placed-on
    """
    subs = b''
    for tag, data in subrecords(record[HEADER:]):
        if tag == b'EDID':
            data = data.rstrip(b'\0') + b'On\0'
        elif tag == b'RADR':
            data = data[:STARTS_ACTIVE_AT] + b'\x01' + data[STARTS_ACTIVE_AT + 1:]
        subs += pack_subrecord(tag.decode('latin1'), data)
    return pack_fo4_record('ACTI', fid, 0, subs)


def radio_stations(export_dir: Path) -> dict:
    """{FNV FormID: TACT record} of FNV's radio stations, Pip-Boy and Non-Pipboy."""
    return {int(r['FormID'], 16): r for r in export_records(export_dir, 'TACT')
            if int(r.get('RecordFlags', 0)) & RADIO_STATION}


def pipboy(rec: dict) -> bool:
    """Whether FNV station `rec` is one the Pip-Boy lists (not Non-Pipboy)."""
    return not int(rec.get('RecordFlags', 0)) & NON_PIPBOY


def pipboy_stations(export_dir: Path) -> dict:
    """{FNV FormID: TACT record} of FNV's Pip-Boy radio stations."""
    return {fid: r for fid, r in radio_stations(export_dir).items() if pipboy(r)}


@functools.cache
def radio_data() -> dict:
    """{FNV reference: (radius, range type, static %, position ref)}: FNV XRDO."""
    return {rec.form_id: struct.unpack_from('<fIfI', data)
            for rec, _ in source_walk(b'REFR') for data in [first_sub(rec.body, b'XRDO')] if data}


def placements(export_dir: Path, all_refs: list, world, interiors: bool) -> list:
    """Copies of FNV's Pip-Boy station references for `world`'s (an Exterior) persistent cell: those in its
    worldspace not yet in it and, when `interiors`, those in an interior; persistent, at their position reference
    when they have one. A local station's (LOCAL) stay in their own cell.
    See: docs/fork/fo4_radio.md#transmitters
    """
    stations = pipboy_stations(export_dir)
    cells = {r['FormID']: r for r in export_records(export_dir, 'CELL')}
    placed = {r['FormID'] for r in world.refs}
    out = []
    for ref in all_refs:
        cell = cells.get(ref.get('ParentCELL'), {})
        own = cell.get('ParentWRLD') == world.world['FormID']
        radio = radio_data().get(int(ref['FormID'], 16), (0, 0, 0, 0))
        if int(ref.get('NAME', '0'), 16) not in stations or ref['FormID'] in placed or radio[1] in LOCAL or not (
                own or interiors and 'ParentWRLD' not in cell):
            continue
        at = _position_ref(export_dir, all_refs, radio[3])
        out.append({**ref, **(at or {}), 'ParentCELL': world.persistent_cell,
                    'RecordFlags': str(int(ref['RecordFlags']) | PERSISTENT)})
    return out


def _position_ref(export_dir: Path, all_refs: list, fid: int) -> 'dict | None':
    """{PosX, PosY, PosZ} of FNV reference `fid`; None for none or one not exported."""
    if not fid:
        return None
    key = f'{fid:08X}'
    found = next((r for r in all_refs if r['FormID'] == key), None) or next(
        (r for sig in ('ACHR', 'ACRE') for r in export_records(export_dir, sig) if r['FormID'] == key), None)
    return {k: found[k] for k in POSITION} if found else None


def allocate(placed: dict, held: dict, taken: frozenset = frozenset()) -> dict:
    """{station: frequency} of `placed` ({FormID: whether Pip-Boy}): `held`'s own, else its slot by FormID order
    among its kind (FREQUENCIES or LOUNGE_FREQUENCIES) when free of `taken` and the others, else the first free one;
    none past them.
    See: docs/fork/fo4_radio.md#frequencies
    """
    out, used, later = {}, set(taken) | set(held.values()), []
    for kind, slots in ((True, FREQUENCIES), (False, LOUNGE_FREQUENCIES)):
        for i, fid in enumerate(sorted(f for f, pip in placed.items() if pip == kind)):
            want = held.get(fid, slots[i] if i < len(slots) else None)
            if fid in held or want is not None and want not in used:
                out[fid] = want
                used.add(want)
            else:
                later.append((fid, slots))
    for fid, slots in later:
        free = next((f for f in slots if f not in used), None)
        if free is not None:
            out[fid] = free
            used.add(free)
    return out


def station_view(export_dir) -> dict:
    """{placed station: whether Pip-Boy} in `export_dir`, masters too."""
    stations = radio_stations(export_dir)
    return {base: pipboy(stations[base]) for ref in export_records(export_dir, 'REFR')
            for base in [int(ref.get('NAME', '0'), 16)] if base in stations}


def owner_key(export_dir, fid: int) -> tuple:
    """(owner plugin, lowercase; object id) of `fid` in `export_dir`."""
    names, own = index_names(str(export_dir)), len(master_names(str(export_dir)))
    return names[fid >> 24 if fid >> 24 < len(names) else own].lower(), fid & 0xFFFFFF


def _ahead(export_dir) -> list:
    """The exports whose stations take their frequencies before `export_dir`'s: its game's own plugins
    (GAME_PLUGINS) before it, every one of them for a mod, then its masters; only those holding a station.
    See: docs/fork/fo4_radio.md#frequencies
    """
    game, name = GAME_PLUGINS[source_game(export_dir)], plugin_name(export_dir).lower()
    names = [n.lower() for n in game]
    own = names[:names.index(name)] if name in names else names
    found = [export_root(export_dir) / n for n in game if n.lower() in own]
    folders = dict.fromkeys(str(f) for f in (*found, *export_masters(str(export_dir))) if Path(f).is_dir())
    return [f for f in folders if any(int(r.get('RecordFlags', 0)) & RADIO_STATION for r in own_records(f, 'TACT'))]


@functools.cache
def game_frequencies(export_dir: str) -> dict:
    """{owner_key: frequency} of the stations of `export_dir` and of every export _ahead of it, each allocated
    from its own plugin's records alone, so every build gives a station the same one."""
    prior = {}
    for folder in _ahead(export_dir):
        prior.update(game_frequencies(folder))
    view = station_view(export_dir)
    held = {fid: prior[key] for fid in view for key in [owner_key(export_dir, fid)] if key in prior}
    own = allocate(view, held, frozenset(prior.values()))
    return {**prior, **{owner_key(export_dir, fid): f for fid, f in own.items()}}


def frequencies(export_dir) -> dict:
    """{placed station: game_frequencies one} in `export_dir`'s numbering."""
    every = game_frequencies(str(export_dir))
    return {fid: every[key] for fid in station_view(export_dir)
            for key in [owner_key(export_dir, fid)] if key in every}


def xrdo_data(frequency: float, radio: tuple) -> bytes:
    """FO4 XRDO of a station reference on `frequency` with FNV `radio` data (radio_data). The two distances never meet:
    FO4 gives every listener in reach its weakest signal when they do.
    See: docs/reference/fallout_radio.md#fo4-signal
    """
    radius, kind, static, _ = radio
    if kind == RADIUS:
        return struct.pack('<3fI', frequency, radius * (1.0 - (static or OUTER_STATIC) / 100.0), radius, 0)
    reach = LOCAL_REACH if kind in LOCAL else WORLD_REACH if kind == WORLDSPACE else 0.0
    return struct.pack('<3fI', frequency, reach - EDGE, reach, 0) if reach else struct.pack(
        '<3fI', frequency, 0.0, 0.0, IGNORES_DISTANCE)


def _named_stations(rec: dict, stations: dict) -> list:
    """The stations FNV record `rec`'s GetIsID conditions name, in order."""
    out, i = [], 0
    while f'Condition[{i}].Raw' in rec:
        raw = bytes.fromhex(rec[f'Condition[{i}].Raw'])
        i += 1
        func, form = struct.unpack_from('<II', raw, 8) if len(raw) >= 16 else (0, 0)
        out += [form] if func == GET_IS_ID and form in stations else []
    return out


def lines_by_station(lines: list, stations: dict) -> dict:
    """{station: its lines} of radio `lines` whose GetIsID conditions name exactly one of `stations`."""
    out = {}
    for line in lines:
        named = set(_named_stations(line, stations))
        if len(named) == 1:
            out.setdefault(named.pop(), []).append(line)
    return out


def station_of(quest: dict, stations: dict, lines: list = ()) -> 'int | None':
    """The station whose lines FNV quest `quest` holds: its quest condition GetIsID's talking activator, else the
    one station its radio `lines` name (Hanlon's recording, Lily's grandkids').
    See: docs/fork/fo4_radio.md#line-stations
    """
    own = _named_stations(quest, stations)
    named = {form for line in lines for form in _named_stations(line, stations)}
    return own[0] if own else (named.pop() if len(named) == 1 else None)


class Radio:
    """FO4 transmitters, receivers and programs for FNV's radio stations, written through a cell builder.

    See: docs/fork/fo4_radio.md#programming
    """

    def __init__(self, builder, export_dir: Path):
        """Stations of `export_dir` and Fallout4.esm's transmitter template, for `builder`; their references and
        receivers as the oldest plugin holding each lists them (oldest_first), so a DLC's program on its game's
        station names them in the game build's order."""
        self.builder, self.stations, self.made, self.programs = builder, radio_stations(export_dir), set(), []
        self.template = next(subrecords(r.body) for r, _ in walk(builder.fo4, b'ACTI')
                             if (first_sub(r.body, b'EDID') or b'').rstrip(b'\0').decode() == TRANSMITTER)
        self.refs, self.receivers, named, self.placed_on, self.on = {}, {}, {}, {}, {}
        self.export_dir, self.stations_of = export_dir, fnv_links(None, b'ACTI', b'RNAM')
        bases = self.stations.keys() | self.stations_of.keys()
        radios = [r for r in export_records(export_dir, 'REFR') if int(r.get('NAME', '0'), 16) in bases]
        for ref in oldest_first(export_dir, 'REFR', radios):
            base = int(ref.get('NAME', '0'), 16)
            if base in self.stations:
                self.refs.setdefault(base, []).append(ref['FormID'])
                named[(ref.get('EditorID') or '').lower()] = base
            elif base in self.stations_of:
                self.receivers.setdefault(self.stations_of[base], []).append(ref['FormID'])
                if ref.get('ONAM.OpenByDefault') == '1':
                    self.placed_on[ref['FormID']] = base
        texts = [r.get('SCTX', '') for r in export_records(export_dir, 'SCPT')]
        self.started, self.npc_radios = ({named[m.lower()] for text in texts for m in call.findall(text)
                                          if m.lower() in named} for call in (START_CALL, NPC_RADIO_CALL))
        self.sounds = {int(r['FormID'], 16): r.get('FNAM.Filename', '') for r in export_records(export_dir, 'SOUN')}
        self.frequencies = frequencies(export_dir)

    def keeps(self, ref: dict) -> bool:
        """Whether FNV `ref` receives a placed station (kept persistent).
        See: docs/fork/fo4_radio.md#start-radio-conversation
        """
        return ref['FormID'] in self._kept

    @functools.cached_property
    def _kept(self) -> frozenset:
        """FNV references receiving a placed station."""
        return frozenset(r for station, refs in self.receivers.items() if station in self.refs for r in refs)

    def frequency(self, station: int) -> 'float | None':
        """A placed station's frequency (frequencies); None for none."""
        return self.frequencies.get(station)

    def receiver(self, fnv: int) -> bytes:
        """The RADR data of FNV activator `fnv` when it names a placed station (RNAM): a receiver on that station's
        frequency, off until activated, on vanilla's jukebox sound model; b'' otherwise, or when the station got
        no free frequency (base)."""
        station = self.stations_of.get(fnv)
        if station not in self.refs or self.frequency(station) is None:
            return b''
        self.builder.counts['radio receivers'] += 1
        return self._radr(station)

    def _radr(self, station: int) -> bytes:
        """RADR on `station`'s frequency (one it has), off until on, jukebox sound."""
        return struct.pack('<IffBB', RECEIVER_OUTPUT, self.frequency(station), RECEIVER_VOLUME, 0, 0)

    def add_on(self, fnv: int, record: bytes) -> None:
        """Writes receiver `record` (FNV activator `fnv`)'s switched_on copy, once, when a reference places it open
        by default (FNV's radio on); nothing for a plain activator."""
        if fnv in self.on or fnv not in self.placed_on.values() or not first_sub(record[HEADER:], b'RADR'):
            return
        self.on[fnv] = self.builder.writer.derive_formid(ON_SITE, f'{fnv:08X}')
        self.builder.writer.add_record('ACTI', switched_on(record, self.on[fnv]))

    def base_of(self, ref: dict, base: int) -> int:
        """`ref`'s base: its receiver's switched_on copy when placed on, else `base`."""
        copy = self.on.get(self.placed_on.get(ref['FormID']))
        self.builder.counts['radios placed on'] += copy is not None
        return copy or base

    def npc_receiver(self, station: int) -> int:
        """The receiver activator a script's SetNPCRadio places at an actor to play placed `station` (an invisible
        marker, as vanilla's dummy radios); 0 when no script names the station so, or it got no free frequency.
        See: docs/fork/fo4_radio.md#npc-radio
        """
        if station not in self.npc_radios or station not in self.refs or self.frequency(station) is None:
            return 0
        rec = self.stations[station]
        fid = self.builder.new_id(f'ACTI radio npc receiver {station:08X}')
        if fid in self.made:
            return fid
        self.made.add(fid)
        self.builder.writer.add_record('ACTI', R.pack_acti(
            fid, f'FNV_{rec["EditorID"]}NPCReceiver', '', NPC_RECEIVER_MODEL, NPC_RECEIVER_BOUNDS, b'', '', 0,
            self._radr(station)))
        self.builder.counts['radio NPC receivers'] += 1
        return fid

    def form_map(self) -> dict:
        """{FNV station: its FO4 transmitter, this build's or a built master's}.
        See: docs/fork/fo4_plugin_layout.md#dlc-station-quests
        """
        theirs = self.builder.in_masters or frozenset()
        return {fnv: fid for fnv in self.stations for fid in [self.builder.fnv_id(fnv)]
                if fid in self.made or fid in theirs}

    def program(self, rec: dict, quest: int, form_map: dict, ref_ids: dict) -> 'tuple | None':
        """(aliases, topic blobs, scenes, quest scripts) adding FNV quest `rec`'s radio program (radio_program) to its
        FO4 quest `quest` when it is a built station's; None otherwise. A quest whose lines name several stations
        writes each its own quest instead (_acts)."""
        lines = radio_lines(self.builder.say, rec)
        station = station_of(rec, self.stations, lines)
        if station is None:
            self._acts(rec, lines, form_map, ref_ids)
            return None
        return self._built(rec, quest, station, lines, form_map, ref_ids, older_lines(self.builder.say, rec))

    def _built(self, rec: dict, quest: int, station: int, lines: list, form_map: dict, ref_ids: dict,
               older: list = ()):
        """Program.build of `station`'s `lines` (`older`: older_lines) on FO4 `quest`, on all its built references
        (the first hosts it), with its built receivers; None without one. It is on demand when a script starts the
        station, the Pip-Boy does not list it and a line ends its run; it has an NPC receiver when a script's
        SetNPCRadio names it. A built program's quest joins `programs`.
        See: docs/fork/fo4_radio.md#start-radio-conversation
        """
        hosts = [ref_ids[r] for r in self.refs.get(station, ()) if r in ref_ids]
        if not hosts:
            return None
        on_demand = (station in self.started and not pipboy(self.stations[station])
                     and any(ends_run(line) for line in lines))
        receivers = [ref_ids[r] for r in self.receivers.get(station, ()) if r in ref_ids]
        self.builder.counts['radio programs on demand'] += on_demand
        built = Program(self, rec, quest, self.stations[station], lines, on_demand, older).build(
            form_map, hosts, self.stations[station], (receivers, self.npc_receiver(station)))
        self.programs += [quest] if built else []
        return built

    def _acts(self, rec: dict, lines: list, form_map: dict, ref_ids: dict) -> None:
        """A start-enabled quest per station FNV quest `rec`'s radio `lines` name (the Tops stage acts), its forms
        keyed by the quest's FormID and the station's.
        See: docs/fork/fo4_radio.md#stage-acts
        """
        for station, own in sorted(lines_by_station(lines, self.stations).items()):
            act = {**rec, 'FormID': f'{rec["FormID"]} {station:08X}',
                   'EditorID': f'{rec["EditorID"]}_{self.stations[station]["EditorID"]}'}
            quest = self.builder.new_id(f'QUST radio {act["FormID"]}')
            built = self._built(act, quest, station, own, form_map, ref_ids)
            if built:
                aliases, topics, scenes, runners = built
                vmad = quest_fragments('', [], scripts=list(runners))
                record = R.pack_fnv_quest(quest, f'FNV_{act["EditorID"]}', '', 0, vmad, [], [], aliases,
                                          start=bool(int(rec.get('DATA.Flags', 0)) & START_GAME))
                self.builder.writer.add_record('QUST', pack_quest(record, quest, [], topics, scenes))
                self.builder.counts['radio act quests'] += 1

    def base(self, fnv: int, rec: dict) -> 'int | None':
        """The FO4 transmitter of FNV station `rec` (FormID `fnv`), written once; None, counted, for another
        talking activator."""
        frequency = self.frequency(fnv) if fnv in self.refs else None
        if frequency is None:
            self.builder.counts['talking activator left out (not a radio station, or no frequency free)'] += 1
            return None
        fid = self.builder.fnv_id(fnv)
        if fid not in self.made:
            self.made.add(fid)
            self._open_band(frequency)
            own = {b'EDID': f'FNV_{rec["EditorID"]}', b'FULL': rec.get('FULL', '')}
            station = ((STATION_SCRIPT, {}, {'Frequency': ('float', frequency)}),)
            script = pack_subrecord('VMAD', self.builder.scripts.vmad(int(rec.get('SCRI', '0'), 16), station))
            body = pack_string_subrecord('EDID', own[b'EDID']) + script + b''.join(
                pack_string_subrecord(t.decode(), own[t]) if t in own else pack_subrecord(t.decode(), d)
                for t, d in self.template if t != b'EDID')
            self.builder.writer.add_record('ACTI', pack_fo4_record('ACTI', fid, 0, body))
            self.builder.counts['radio transmitters'] += 1
        return fid

    def _open_band(self, frequency: float) -> None:
        """Opens the Pip-Boy's band to OPENED_TOP (a game setting, once) for a Pip-Boy `frequency` past its top.
        See: docs/fork/fo4_radio.md#band
        """
        if PIPBOY_TOP < frequency <= OPENED_TOP and TOP_SETTING not in self.made:
            self.made.add(TOP_SETTING)
            self.builder.writer.add_record('GMST', pack_gmst(self.builder.new_id(f'GMST {TOP_SETTING}'), TOP_SETTING,
                                                             OPENED_TOP))
            self.builder.counts['radio band opened'] += 1

    def xrdo(self, ref: dict) -> bytes:
        """The XRDO subrecord of a placed FNV station reference; b'' for any other reference."""
        station = int(ref['NAME'], 16)
        radio = radio_data().get(int(ref['FormID'], 16))
        if station not in self.stations or radio is None or self.builder.fnv_id(station) not in self.made:
            return b''
        return pack_subrecord('XRDO', xrdo_data(self.frequency(station), radio))
