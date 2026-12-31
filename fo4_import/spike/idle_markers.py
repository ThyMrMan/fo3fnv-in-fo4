"""FNV idle markers placed as the vanilla FO4 marker playing what theirs plays, else as themselves, for the cell
spike.

FNV's idle marker (IDLM) lists FNV idles (the export's IDLA.Idle[i]), which FO4 does not have. As FNV
plays one of them at random, a placed one becomes a reference to the
Fallout4.esm IDLM or FURN playing the like of what most of them play
(PLAYS); one with no idles becomes FO4's empty marker, and MARKERS keeps
two earlier choices. A marker none of whose idles FO4 plays is written as
FO4's own IDLM (the same idle fields, xEdit wbIdleAnimation) listing those of
its idles the build converts (spike.idles), as vanilla's markers list loose
dynamic idles; with none converted, it is the empty one (spike.cell.idle).
A patrol point's pause time stays on the reference (placement.KEPT). A
furniture stand-in its actor stays in through a talk is copied with Must Exit
to Talk, as an FNV idle never holds its actor (released).

See: docs/fork/fo4_pipeline.md#audit-fixes
See: docs/fork/fo4_idles.md#own-markers
See: docs/fork/fo4_pipeline.md#talk-facing
"""

import struct

from fo4_import.base.writer import pack_fo4_record
from fo4_import.pipeline.export_index import export_records
from fo4_import.spike.furniture import BED_RECORD_FLAGS, MUST_EXIT_TO_TALK
from record_convert.base.plugin_reader import first_sub, subrecords, walk, zstr
from record_convert.base.writer import pack_record, pack_string_subrecord, pack_subrecord

#: Fallout4.esm marker -> the FNV idles it plays the like of, by file name start (humans) or skeleton folder.
PLAYS = {
    'PatrolIdleMarker': ('2h', '3rdp_1hp_', '3rdp_2h', 'pointingallert', 'creatures\\ghoul', 'creatures\\deathclaw',
                         'creatures\\smspinebreaker', 'creatures\\smbehemoth', 'creatures\\yaoguai',
                         'creatures\\brahmin', 'creatures\\mirelurk'),
    'NPCStandingExamineIdleMarker': ('specialidle_swatting', 'specialidle_bitingnails', 'specialidle_scratchingself',
                                     'specialidle_pickingnose', 'specialidle_sneezing', 'picknose', 'lookingaround',
                                     'sirelaxed', 'ttpntrlarmscrossed', 'sleepyrubeyes', 'handsonhip', 'handsclasped',
                                     'mq05drliwatchesdad'),
    'NPCSmokeIdleMarker': ('smokingstanding',), 'NPCHandWarmingStanding': ('ms09specialidle_warmingup',),
    'NPCPushBroomSweep': ('sweeping', 'raking'), 'CowerLoopingIdleMarker': ('3rdp_cowering',),
    'DogmeatIdleMarkerSniffScratch': ('creatures\\dog',), 'NPCBartender': ('3rdp_specialidle_barkeeper',),
    'NPCHoldingClipboardIdleMarker': ('readpaperonhand',), 'NPCInspectWounded': ('doctorheal',),
    'NPCInstituteConsoleMediumHeight': ('scientistinspectterminal', 'ppurityterminaluse', 'useconsole', 'useintercom'),
    'NPCKneelWrenchHorizontal': ('3rdp_specialidle_repairingflr',), 'NPCWeldingLow': ('dlcpittweldinglow',),
    'NPCStandHammerVertical': ('3rdp_specialidle_repairwall',),
    'NPCStandHammerHorizontal': ('3rdp_specialidle_workbench',),
    'NPCStandDrinkCoffee': ('3rdp_specialidle_wowmanizing', 'drinkingstanding'),
}
#: The furniture stand-in with FNV's own pose: (the FNV idle group it plays, the keyword picking vanilla's animations).
POSED = {'NPCBartender': ('BarKeeping', 'AnimFurnBartender')}
#: FNV idle marker EditorID -> the Fallout4.esm marker it keeps, though most of its idles name another.
MARKERS = {'DefaultShopkeeperIdleMarker': 'NPCPushBroomSweep', 'MS16CowerIdleMarker': 'CowerLoopingIdleMarker'}
#: The Fallout4.esm idle marker with no idles, for an FNV one with none.
EMPTY = 'EmptyIdleMarker'
#: IDLF flag 3, set on all 30 of Fallout4.esm's markers that list idles (FO76's "Loose Only": ours are loose).
LOOSE_ONLY = 0x08


def plays(model: str) -> str:
    """FNV idle animation `model`'s creature skeleton folder, else its file name."""
    parts = model.lower().replace('/', '\\').split('\\')
    return '\\'.join(parts[:2]) if parts[0] == 'creatures' else parts[-1]


def stand_in(edid: str, idles: list) -> 'str | None':
    """The Fallout4.esm marker for FNV idle marker `edid` whose idles play `idles` (plays()), ties to the first;
    None when FO4 plays none of them."""
    if edid in MARKERS or not idles:
        return MARKERS.get(edid, EMPTY)
    named = [marker for idle in idles for marker, what in PLAYS.items() if idle.startswith(what)]
    return max(named, key=named.count) if named else None


def listed_idles(rec: dict) -> list:
    """The idle FormIDs FNV export record `rec` (a PACK or IDLM) lists (IDLA.Idle[i]), in order."""
    ids, i = [], 0
    while f'IDLA.Idle[{i}]' in rec:
        ids, i = ids + [int(rec[f'IDLA.Idle[{i}]'], 16)], i + 1
    return ids


def pack_marker(fid: int, rec: dict, idles: list) -> bytes:
    """FO4 IDLM `fid` of FNV IDLM export record `rec` listing FO4 `idles`: its bounds, flags (and LOOSE_ONLY), timer."""
    bounds = struct.pack('<6h', *(int(rec.get(f'OBND.{k}', 0) or 0) for k in ('X1', 'Y1', 'Z1', 'X2', 'Y2', 'Z2')))
    flags = int(rec.get('IDLF.Flags', 0) or 0) | LOOSE_ONLY
    subs = (pack_string_subrecord('EDID', rec['EditorID']) + pack_subrecord('OBND', bounds)
            + pack_subrecord('IDLF', bytes((flags,))) + pack_subrecord('IDLC', bytes((len(idles),)))
            + pack_subrecord('IDLT', struct.pack('<f', float(rec.get('IDLT.Timer', 0) or 0)))
            + pack_subrecord('IDLA', struct.pack(f'<{len(idles)}I', *idles)))
    return pack_fo4_record('IDLM', fid, 0, subs)


def holds_talker(rec) -> bool:
    """True for a FURN record without MNAM Must Exit to Talk."""
    mnam = int.from_bytes(first_sub(rec.body, b'MNAM') or bytes(4), 'little')
    return rec.sig == b'FURN' and not mnam & MUST_EXIT_TO_TALK


def pack_released(fid: int, edid: str, template, trade: tuple = (0, 0)) -> bytes:
    """Vanilla furniture record `template` as FURN `fid` named `edid` with Must Exit to Talk (MNAM and record
    flag, as all 84 vanilla FURN with one carry both), its localized FULL left out, at the template's form version
    (it sets the SNAM entry size), keyword `trade`[0] traded for `trade`[1].
    See: docs/fork/fo4_pipeline.md#talk-facing
    """
    subs = b''
    for tag, data in subrecords(template.body):
        if tag == b'KWDA':
            data = b''.join(struct.pack('<I', trade[1] if word == trade[0] else word)
                            for word, in struct.iter_unpack('<I', data))
        if tag == b'MNAM':
            data = struct.pack('<I', struct.unpack('<I', data)[0] | MUST_EXIT_TO_TALK)
        subs += b'' if tag == b'FULL' else pack_string_subrecord('EDID', edid) if tag == b'EDID' \
            else pack_subrecord(tag.decode(), data)
    return pack_record('FURN', fid, template.flags | BED_RECORD_FLAGS, subs, template.form_version)


def idle_lists(markers, idles) -> dict:
    """{IDLM FormID: [plays() of each listed idle]} of export IDLM and IDLE records."""
    anims = {int(rec['FormID'], 16): plays(rec.get('Model.MODL', '')) for rec in idles}
    return {int(rec['FormID'], 16): [anims.get(i, '') for i in listed_idles(rec)] for rec in markers}


class IdleMarkers:
    """The vanilla FO4 form standing in for each FNV idle marker."""

    def __init__(self, fo4: bytes, export_dir):
        """Stand-ins found in Fallout4.esm bytes `fo4` for the idle markers of FNV export `export_dir`."""
        wanted = {*PLAYS, *MARKERS.values(), EMPTY}
        self.vanilla, self.holding = {}, {}
        for rec, _ in walk(fo4, b'IDLM', b'FURN'):
            edid = zstr(first_sub(rec.body, b'EDID') or b'')
            if edid in wanted:
                self.vanilla[edid] = rec.form_id
                self.holding.update({edid: rec} if holds_talker(rec) else {})
        self.idles = idle_lists(export_records(export_dir, 'IDLM'), export_records(export_dir, 'IDLE'))
        self.made = {}

    def of(self, rec: dict) -> tuple:
        """(FO4 FormID or None; FO4 marker, else what it plays most) for FNV IDLM `rec`."""
        idles = self.idles.get(int(rec['FormID'], 16), [])
        edid = stand_in(rec.get('EditorID', ''), idles)
        return self.vanilla.get(edid), edid or max(idles, key=idles.count)

    def own(self, rec: dict, builder) -> 'int | None':
        """FNV IDLM `rec` written once as FO4's (pack_marker) on its FNV FormID, listing its idles `builder.idles`
        converts; None when none does."""
        fnv = int(rec['FormID'], 16)
        if fnv not in self.made:
            idles = [fid for fid in map(builder.idles.idle, listed_idles(rec)) if fid]
            self.made[fnv] = builder.fnv_id(fnv) if idles else None
            if idles:
                builder.writer.add_record('IDLM', pack_marker(self.made[fnv], rec, idles))
                builder.counts['IDLM (own idles)'] += 1
        return self.made[fnv]

    def released(self, rec: dict, stand_in: str, builder) -> 'int | None':
        """FNV IDLM `rec`'s copy of its furniture stand-in `stand_in` with Must Exit to Talk (pack_released), on its
        FNV FormID, written once; None when the stand-in lets its actor go (an IDLM, or a FURN with the flag).
        See: docs/fork/fo4_pipeline.md#talk-facing
        """
        fnv = int(rec['FormID'], 16)
        if stand_in in self.holding and fnv not in self.made:
            self.made[fnv] = builder.fnv_id(fnv)
            group, word = POSED.get(stand_in, (None, None))
            own = builder.furniture_poses.marker(group, listed_idles(rec)) if group else None
            trade = (builder.keywords[word], builder.keywords[own]) if own else (0, 0)
            builder.writer.add_record('FURN', pack_released(self.made[fnv], rec['EditorID'], self.holding[stand_in],
                                                            trade))
            builder.counts['FURN (idle marker left to talk)'] += 1
        return self.made.get(fnv)
