"""FNV's NPCs as Fallout 4 NPCs, placed where FNV places them.

Each FNV NPC base becomes a copy of a vanilla body for its race and sex
(the replacement table's body rules), with FNV's name, factions, AI packages, script, outfit (its worn
items) and inventory (the rest); a human whose sex has its face bases (measured
on first use by face.calibration) also takes FNV's face fitted to FO4's
sculpt regions, tints and head parts; a child (its race's child flag) takes the child body and its face,
and wears only what draws on the child race. A template (TPLT) is followed for
each part its flags take from it; an NPC whose traits come from a leveled
list becomes an FO4 template actor on the converted list. Every actor
placed in a built cell is written in that cell, with FNV's persistent and
initially disabled flags. Before any is written, the faces the build will
fit and the work cache lacks are taken from the installed published fits
(face_fits) or fitted in worker processes (warm_faces).

See: docs/fork/fo4_pipeline.md#npcs
See: docs/fork/fo4_tool_audit.md#first-build
"""

import contextlib
import mmap
import os
import struct
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

from core.build_resources import pool_workers
from core.process_job import join_pool_job
from fo4_import.base.install import FALLOUT4_ESM, game_archives, source_walk
from fo4_import.base.writer import pack_fo4_record
from fo4_import.face import calibration, hair, presets, sculpt, tint
from fo4_import.face.sculpt import FACE_FIELDS
from fo4_import.pipeline.export_index import export_records
from fo4_import.pipeline.stage_timer import counted
from fo4_import.spike.expressions import resting_face
from fo4_import.spike.face_fits import FIT_SITES, basis_hash, fit_key, fitted, keep, kept, take
from fo4_import.spike import records as R
from fo4_import.spike.classes import Classes
from fo4_import.spike.level_skills import level_skills
from fo4_import.spike.packages import listed
from fo4_import.spike.entry_condition import condition_of
from fo4_import.spike.factions import crime_faction
from fo4_import.spike.face_fit import sculpt_fit, tint_fit
from fo4_import.spike.head_parts import choose, head_parts_edit
from fo4_import.spike.npc_skills import fnv_skill, merged_prps, with_charisma, with_skills
from fo4_import.spike.own_heads import OwnHeads
from fo4_import.spike.people_height import race_heights, with_own_height
from fo4_import.spike.placement import place, placement, starts_disabled
from fo4_import.spike.prompts import actor_prompt
from fo4_import.spike.race_skins import RaceSkins
from fo4_import.spike.stand_in_fields import checked
from fo4_import.spike.attack_races import AttackRaces
from fo4_import.spike.type_tests import keywords_edit
from fo4_import.spike.voice_types import with_voice
from fo4_import.spike.void_actors import VOID_FOLDER, VoidActors
from fo4_import.spike.actor_data import (ACBS_TEMPLATE, AUTO_CALC, BASE_DATA_FLAGS, HEALTH, NPC_FLAGS,
                                         PC_LEVEL_MULT, STARTS_DEAD, UNARMED_DAMAGE, UNIQUE, StatTables, added_health,
                                         fist_damage, hit_proof, push_words, race_unarmed, starts_dead,
                                         with_actor_data, with_spells)
from fo4_import.spike.ragdoll_pose import Poses, ragdolls
from record_convert.base.plugin_reader import first_sub, subrecords, walk
from record_convert.base.writer import pack_subrecord
from record_convert.record_types.actors_falloutnv import npc_health

#: Body subrecords a converted NPC leaves out: factions, crime faction, short name (subtitles), scripts (Jones').
BODY_TIES = frozenset({b'SNAM', b'CRIF', b'SHRT', b'VMAD', b'LTPT', b'LTPC'})
#: FNV ACBS template flag Use Actor Effect List.
USE_SPELLS = 0x8
#: FNV ACBS template flags: traits (race, face, sex, voice), factions, AI packages, inventory, script.
USE_TRAITS, USE_FACTIONS, USE_PACKAGES, USE_INVENTORY, USE_SCRIPT = 0x1, 0x4, 0x20, 0x100, 0x200
#: Fallout4.esm's DefaultStayAtEditorLocation: an NPC FNV gives no package stands where it is placed.
STAY_AT_EDITOR = 0x3641
#: FNV and FO4 template flag Model/Animation.
USE_MODEL = 0x40
#: FNV ACBS template flags: stats (level band), AI data, base data (essential, respawn).
USE_STATS, USE_AI_DATA, USE_BASE_DATA = 0x2, 0x10, 0x80
#: FNV's ten template parts (traits ... script), the same bits in FO4's ACBS; TPTA slots; ACBS byte (xEdit).
TEMPLATE_PARTS, TEMPLATE_SLOTS = 0x3FF, 13
#: FO4's template parts FNV lacks (Def Pack List, Attack Data, Keywords), and all thirteen.
USE_DEF_PACKS, USE_ATTACKS, USE_KEYWORDS, ALL_PARTS = 0x400, 0x800, 0x1000, 0x1FFF
#: Fallout4.esm's Citizen, the commonest class of its human NPCs that set one (323); DocWeathers' is a turret's.
HUMAN_CLASS = 0x1326B
#: The tags vanilla's PRKZ and PRKR come right before (xEdit's NPC_ order; AIDT is in every NPC).
PERKS_BEFORE = (b'PRPS', b'FTYP', b'NTRM', b'COCT', b'CNTO', b'AIDT')
#: The tag an NPC_'s VMAD comes right before (it follows EDID).
VMAD_BEFORE = (b'OBND',)
#: derive_formid site of an NPC's outfit (key: the FNV NPC's FormID).
OUTFIT_SITE = 'FNV OTFT'
#: FNV ACBS flag Female; reference record flags Persistent and No AI Acquire (the same bits in FO4's ACHR).
FEMALE, PERSISTENT, NO_AI_ACQUIRE = 0x1, 0x400, 0x2000000
#: FNV RACE DATA flag Child.
CHILD_RACE = 0x4
#: Fallout4.esm's old face texture set per sex (female?): SkinHeadFemaleOld, SkinHeadOldMale.
OLD_FACE_SETS = {True: 0x03C655, False: 0x128C59}
#: The tags vanilla's WNAM (all 1,162) comes right before.
SKIN_BEFORE = (b'ATKR', b'ANAM', b'ECOR', b'PRPS', b'PRKZ', b'PRKR', b'FTYP', b'NTRM', b'COCT', b'CNTO', b'AIDT')
#: The tags an NPC_'s crime faction (CRIF) comes right before (xEdit's order; QNAM is in every vanilla NPC).
CRIF_BEFORE = (b'FTST', b'QNAM', b'MSDK', b'MSDV', b'TETI', b'MRSV', b'FMRI')
#: The tags an NPC_'s death item (INAM) comes right before (xEdit's NPC_ order; RNAM is in every NPC).
DEATH_ITEM_BEFORE = (b'VTCK', b'TPLT', b'LTPT', b'LTPC', b'TPTA', b'RNAM')
#: FNV ARMO biped flag Upper Body: a worn piece that clothes the body.
UPPER_BODY = 0x4
#: new_id keys of a converted NPC and its placed actor (the spike's, kept so no FormID moves).
NPC_KEY, ACHR_KEY = 'NPC_ {:08X} STH', 'ACHR {} STH'
#: derive_formid site of a generated record (CellBuilder.new_id; key: its owner and count there).
MADE_SITE = 'FNV made'
#: Bytes one face-fit worker process holds at most (0.84 GB measured).
FACE_WORKER_BYTES = 1 << 30
#: Faces a face worker needs to be worth starting: its head-part candidates for both sexes cost about as many fits.
FACES_PER_WORKER = 25
#: OpenBLAS threads of a face worker: one, as a fit's heavy algebra is done once per worker and sex (BrowFits).
WORKER_BLAS_THREADS = '1'
#: A face worker process's head part assets (_start_face_worker).
_worker = {}


def face_work(export_dir: Path, edid: str, female: bool, assets) -> tuple:
    """The makers of FIT_SITES' values for FNV NPC `edid` (head parts among `assets`)."""
    return (lambda: sculpt_fit(export_dir, edid, female), lambda: tint_fit(export_dir, edid, female),
            lambda: choose(export_dir, edid, assets, sculpt.load_basis(female)[2]))


def fit_face(export_dir: Path, npc: dict, female: bool, assets) -> 'tuple | None':
    """(sculpt fit, tint fit, head part choice) of FNV NPC `npc` through the work cache; None uncalibrated."""
    key = fit_key(export_dir, npc, female)
    if key is None:
        return None
    return tuple(fitted(i, key, make) for i, make in enumerate(face_work(export_dir, npc['EditorID'], female, assets)))


def face_workers(jobs: int) -> int:
    """Workers for `jobs` faces (FACES_PER_WORKER each, at most half the cores).
    See: docs/fork/fo4_build_speed.md#face-pool
    """
    return pool_workers(FACE_WORKER_BYTES, max(1, jobs // FACES_PER_WORKER), max(1, (os.cpu_count() or 2) // 2))


def head_assets(esm) -> hair.Fo4Assets:
    """Head parts of Fallout4.esm `esm` (bytes or a map) and the game's archives."""
    return hair.Fo4Assets(esm, game_archives())


@contextlib.contextmanager
def _blas_threads(count: str):
    """OPENBLAS_NUM_THREADS set to `count` for the processes spawned inside, as it was after."""
    old = os.environ.get('OPENBLAS_NUM_THREADS')
    os.environ['OPENBLAS_NUM_THREADS'] = count
    try:
        yield
    finally:
        if old is None:
            os.environ.pop('OPENBLAS_NUM_THREADS', None)
        else:
            os.environ['OPENBLAS_NUM_THREADS'] = old


def _start_face_worker() -> None:
    """A face worker's start: join the pool job; index head parts (mapped esm)."""
    join_pool_job()
    with open(FALLOUT4_ESM, 'rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as esm:
        _worker['assets'] = head_assets(esm)


def _fit_in_worker(job: tuple) -> 'dict | None':
    """{FIT_SITES index: value} of the fits `job` = (export dir, NPC record, female, indices) asks for; None when
    one fails, left to fail where the build uses it."""
    export_dir, npc, female, wanted = job
    makers = face_work(export_dir, npc['EditorID'], female, _worker['assets'])
    try:
        return {i: makers[i]() for i in wanted}
    except Exception:
        return None


def faction_snams(rec: dict, factions: dict) -> bytes:
    """FO4 SNAMs of the factions FNV NPC or creature `rec` lists, through `factions` {FNV: FO4}."""
    out = b''
    for i in range(int(rec.get('FactionCount', 0))):
        faction = factions.get(int(rec[f'Faction[{i}].FormID'], 16))
        if faction:
            out += pack_subrecord('SNAM', struct.pack('<Ib', faction, int(rec[f'Faction[{i}].Rank'])))
    return out


def vendor_snam(builder, fnv: int) -> bytes:
    """The rank-0 SNAM of FNV actor base `fnv`'s vendor faction; b'' without."""
    vendor = getattr(builder, 'vendors', {}).get(fnv)
    return pack_subrecord('SNAM', struct.pack('<Ib', vendor, 0)) if vendor else b''


def with_class(cls: int = HUMAN_CLASS):
    """A record edit giving a converted human CNAM (class) `cls`."""
    def edit(subs: bytes) -> bytes:
        """The subrecords with the class set."""
        return b''.join(pack_subrecord(tag.decode(), struct.pack('<I', cls) if tag == b'CNAM' else data)
                        for tag, data in subrecords(subs))
    return edit


def with_factions(snams: bytes, crime: int = 0):
    """A record edit putting faction subrecords `snams` right after ACBS, as FO4 orders them, and crime faction
    `crime` (CRIF) before CRIF_BEFORE in place of the body's (0: none)."""
    crif = R.with_sub(b'CRIF', struct.pack('<I', crime), CRIF_BEFORE) if crime else None

    def edit(subs: bytes) -> bytes:
        """The subrecords with the factions after ACBS and the crime faction."""
        out = b''.join(pack_subrecord(tag.decode(), data) + (snams if tag == b'ACBS' else b'')
                       for tag, data in subrecords(subs) if tag != b'CRIF')
        return crif(out) if crif else out
    return edit


def factions_edit(builder, rec: dict, fnv: int):
    """with_factions of FNV actor `rec` (crime_faction) and base `fnv`'s vendor."""
    snams = faction_snams(rec, builder.factions) + vendor_snam(builder, fnv)
    return with_factions(snams, crime_faction(rec, builder.factions, getattr(builder, 'crime_order', {})))


def with_death_item(items, rec: dict):
    """A record edit giving an actor FNV actor `rec`'s death item (INAM, through `items`), dropping a copied
    body's own when FNV's has none or it does not convert.
    See: docs/fork/fo4_pipeline.md#death-items
    """
    fnv = rec.get('INAM.DeathItem')
    item = items.item(int(fnv, 16)) if fnv else None
    if item:
        return R.with_sub(b'INAM', struct.pack('<I', item), DEATH_ITEM_BEFORE)
    return lambda subs: b''.join(pack_subrecord(tag.decode(), data) for tag, data in subrecords(subs) if tag != b'INAM')


def with_inventory(outfit: int, carried: list, keep: bool = False):
    """A record edit replacing the body's default outfit with `outfit` (0: none, or the body's when `keep`) and
    its inventory with `carried` [(item, count, condition or None)], a COED after an item with a condition; a body
    without items gets them before AIDT, as vanilla orders them."""
    block = (pack_subrecord('COCT', struct.pack('<I', len(carried))) + b''.join(
        pack_subrecord('CNTO', struct.pack('<Ii', item, count)) + R.pack_coed(condition)
        for item, count, condition in carried)) if carried else b''

    def edit(subs: bytes) -> bytes:
        """The subrecords with the outfit and inventory replaced."""
        found = list(subrecords(subs))
        at = b'COCT' if any(tag == b'COCT' for tag, _ in found) else b'AIDT'
        out = b''
        for tag, data in found:
            out += block if tag == at else b''
            if tag == b'DOFT' and (outfit or keep):
                out += pack_subrecord('DOFT', struct.pack('<I', outfit) if outfit else data)
            elif tag not in (b'COCT', b'CNTO', b'COED', b'DOFT'):
                out += pack_subrecord(tag.decode(), data)
        return out
    return edit


def def_packs(flags: int) -> int:
    """The Def Pack List slot for template `flags` with AI Packages, else 0."""
    return USE_DEF_PACKS if flags & USE_PACKAGES else 0


def with_template(template: int, flags: int, traits: int = 0):
    """A record edit making an NPC a template actor: FO4 ACBS template `flags` (ALL_PARTS), TPLT `template` and
    TPTA naming it for each flagged part, before RNAM as vanilla orders them. The clone's attack race (ATKR) goes,
    so attacks follow the race its template gives, and its Unique flag (FNV has none). `traits`, when given, is
    the Traits slot's own template, as 653 vanilla template actors name one."""
    flags &= ALL_PARTS
    slots = [template if flags >> bit & 1 else 0 for bit in range(TEMPLATE_SLOTS)]
    slots[0] = traits if traits and flags & USE_TRAITS else slots[0]
    tpta = struct.pack(f'<{TEMPLATE_SLOTS}I', *slots)

    def edit(subs: bytes) -> bytes:
        """The subrecords with the template set."""
        out = b''
        for tag, data in subrecords(subs):
            if tag == b'ACBS':
                data = struct.pack('<I', struct.unpack_from('<I', data)[0] & ~UNIQUE) + data[4:]
                data = data[:ACBS_TEMPLATE] + struct.pack('<H', flags) + data[ACBS_TEMPLATE + 2:]
            elif tag == b'RNAM':
                out += pack_subrecord('TPLT', struct.pack('<I', template)) + pack_subrecord('TPTA', tpta)
            if tag not in (b'TPLT', b'TPTA', b'ATKR'):
                out += pack_subrecord(tag.decode(), data)
        return out
    return edit


def with_perks(perks: list):
    """A record edit giving an NPC `perks` at rank 1 (PRKZ, a PRKR each) where vanilla orders them; None for none.
    See: docs/fork/fo4_perks.md#teammate-perks
    """
    if not perks:
        return None
    block = pack_subrecord('PRKZ', struct.pack('<I', len(perks)))
    block += b''.join(pack_subrecord('PRKR', struct.pack('<IB', perk, 1)) for perk in perks)

    def edit(subs: bytes) -> bytes:
        """The subrecords with the perks before the first of PERKS_BEFORE."""
        out, placed = b'', False
        for tag, data in subrecords(subs):
            if tag in PERKS_BEFORE and not placed:
                out, placed = out + block, True
            out += pack_subrecord(tag.decode(), data)
        return out if placed else out + block
    return edit


def with_health(stats: dict, settings: dict, tables: StatTables):
    """NPC edit: own Health = `stats`' npc_health less added_health.
    See: docs/fork/fo4_pipeline.md#npc-health
    """
    health = npc_health(stats, settings.__getitem__)
    return lambda subs: merged_prps(subs, {HEALTH: health - added_health(subs, tables)})


def with_fists(unarmed: float, settings: dict, tables: StatTables):
    """NPC edit: own UnarmedDamage = fist_damage less race_unarmed.
    See: docs/fork/fo4_pipeline.md#npc-fists
    """
    hit = fist_damage(unarmed, settings)
    return lambda subs: merged_prps(subs, {UNARMED_DAMAGE: hit - race_unarmed(subs, tables)})


def old_races(races) -> set:
    """FNV `races` (FormIDs) with a younger race and no older: Old, OldAged."""
    return {int(r['FormID'], 16) for r in races if 'YNAM.Younger' in r and 'ONAM.Older' not in r}


def composed(*edits):
    """One record edit applying `edits` (None skipped) in order; None when there are none."""
    present = [e for e in edits if e is not None]

    def edit(subs: bytes) -> bytes:
        """The subrecords after every edit."""
        for step in present:
            subs = step(subs)
        return subs
    return edit if present else None


def template_source(records: dict, rec: dict, flag: int) -> tuple:
    """(the record of `records` {FormID: record} actor record `rec` takes template part `flag` from, following
    TPLT while its template flags take `flag`; whether the chain left `records` (a leveled list or another
    type), the record then being the last one in them)."""
    while int(rec.get('ACBS.TemplateFlags', 0)) & flag and 'TPLT.Template' in rec:
        nxt = records.get(int(rec['TPLT.Template'], 16))
        if nxt is None:
            return rec, True
        rec = nxt
    return rec, False


def _entries(rec: dict) -> list:
    """[(level, FormID hex, count)] of FNV leveled list `rec`'s entries."""
    return [(int(rec[f'Entry[{i}].Level']), rec[f'Entry[{i}].FormID'], int(rec[f'Entry[{i}].Count']))
            for i in range(int(rec.get('EntryCount', 0) or 0))]


def body_kind(ghoul: bool, female: bool, child: bool = False) -> str:
    """The body rule key (replacements.BODY_KINDS) of a child, ghoul or human."""
    return f"{'child' if child else 'ghoul' if ghoul else 'human'}_{'female' if female else 'male'}"


def bodies(fo4: bytes, rules: dict) -> dict:
    """{body kind: the Fallout4.esm NPC_ record, without its keywords (the donor's own stance and face)} of the
    table's body `rules` {kind: Replacement}, by EditorID.
    See: docs/fork/fo4_pipeline.md#faces-shown
    """
    wanted = {}
    for kind, entry in rules.items():
        wanted.setdefault(entry.edid.lower(), []).append(kind)
    found = {}
    for rec, _ in walk(fo4, b'NPC_'):
        edid = (dict(subrecords(rec.body)).get(b'EDID') or b'').rstrip(b'\0').decode('cp1252').lower()
        found.update({kind: replace(rec, body=without_keywords(rec.body)) for kind in wanted.get(edid, ())})
    missing = sorted(set(rules) - set(found))
    if missing:
        raise ValueError(f'replacement bodies not in Fallout4.esm: {[rules[k].edid for k in missing]}')
    return found


def with_script(scripts, scpt: int, extra: tuple = ()):
    """VMAD edit: FNV script `scpt` (0: none) and `extra`; None for neither."""
    return R.with_sub(b'VMAD', scripts.vmad(scpt, extra), VMAD_BEFORE)


def without_keywords(subs: bytes) -> bytes:
    """NPC_ subrecords `subs` without their keyword list (KSIZ, KWDA)."""
    return b''.join(pack_subrecord(t.decode(), d) for t, d in subrecords(subs) if t not in (b'KSIZ', b'KWDA'))


def script_of(rec: 'dict | None') -> int:
    """FNV record `rec`'s script FormID; 0 without one."""
    return int((rec or {}).get('SCRI', '0'), 16)


def _traits_templated(rec: dict) -> bool:
    """Whether FNV actor record `rec` takes its traits from its template."""
    return 'TPLT.Template' in rec and bool(int(rec.get('ACBS.TemplateFlags', 0)) & USE_TRAITS)


def _model_templated(rec: dict) -> bool:
    """Whether FNV actor record `rec` takes its model and animations from its template."""
    return 'TPLT.Template' in rec and bool(int(rec.get('ACBS.TemplateFlags', 0)) & USE_MODEL)


def reserved_actor(builder, fnv: int) -> int:
    """The FormID Npcs.actor_form gives FNV NPC or creature `fnv`, before the people stage makes its Npcs: a creature
    _creature() makes through Creatures.base takes that base's, any other the NPC's or template actor's.
    See: docs/fork/fo4_plugin_layout.md#dlc-script-bases
    """
    creatures = builder.creatures
    own = fnv in creatures.records and creatures.converts(fnv) and not _traits_templated(creatures.records[fnv])
    return creatures.reserved(fnv) if own else builder.first_id(NPC_KEY.format(fnv))


class Npcs:
    """FO4 NPCs for FNV NPC bases, each written once, and their placed actors."""

    def __init__(self, builder, export_dir: Path, form_map: dict, creatures):
        """Index FNV's NPCs and races; `form_map` maps the FNV forms packages name, `creatures` (creatures.py)
        makes the placed creatures' bases; the face bases measured first where missing (calibration.ensure)."""
        if calibration.ensure():
            basis_hash.cache_clear()
        self.builder, self.export_dir, self.form_map, self.creatures = builder, export_dir, form_map, creatures
        self.records = {int(r['FormID'], 16): r for r in export_records(export_dir, 'NPC_')}
        races = export_records(export_dir, 'RACE')
        self.races = {int(r['FormID'], 16): r.get('EditorID', '') for r in races}
        self.child_races = {int(r['FormID'], 16) for r in races if int(r.get('DATA.Flags', 0)) & CHILD_RACE}
        self.bodies = bodies(builder.fo4, builder.table.rules.body)
        self.old_races, self.race_skins = old_races(races), RaceSkins(builder, export_dir, races, self.bodies)
        self.race_heights = race_heights(races)
        self.assets, self.made, self.voices = None, {}, creatures.voices
        self.lists = {int(r['FormID'], 16): r for sig in ('LVLN', 'LVLC') for r in export_records(export_dir, sig)}
        self.made_lists, self.tone_layers = {}, tint.skin_tone_layers(builder.fo4)
        self.voids, self.poses, self.own_heads = VoidActors(builder), None, OwnHeads(builder, export_dir)
        self.attack_races = AttackRaces(builder)
        lines = [line for quest in getattr(getattr(builder, 'say', None), 'infos', {}).values() for line in quest]
        self.fnv_classes = {int(r['FormID'], 16): r for r in export_records(export_dir, 'CLAS') if r.get('EditorID')}
        names = {fnv: r['EditorID'] for fnv, r in self.fnv_classes.items()}
        self.classes = Classes(builder, lines, names, HUMAN_CLASS, creatures.stat_tables.health)

    def source(self, fnv: int, flag: int) -> 'dict | None':
        """The NPC or creature `fnv` takes part `flag` from (template_source); None if a list."""
        records = self.records if fnv in self.records else self.creatures.records
        rec = records.get(fnv)
        found, left = template_source(records, rec, flag) if rec is not None else (None, True)
        return None if left else found

    def base(self, fnv: int) -> 'int | None':
        """The FO4 NPC for FNV NPC `fnv`, written once (_make); None if not made."""
        if fnv not in self.made:
            self.made[fnv] = self._make(fnv)
        return self.made[fnv]

    def _make(self, fnv: int) -> 'int | None':
        """Write the FO4 NPC of FNV NPC `fnv` (class notes); its FormID."""
        npc, traits = self.records[fnv], self.source(fnv, USE_TRAITS)
        if traits is None:
            return self._templated(fnv)
        kind, female, face = self._kind(traits)
        body = self.bodies[kind]
        child = first_sub(body.body, b'RNAM') if kind.startswith('child') else b''
        morphs, edit = (self._face(traits, female) if face else (b'', None))
        fid = self.made[fnv] = self.builder.new_id(NPC_KEY.format(fnv))
        self.builder.writer.add_record('NPC_', R.clone_npc(
            fid, body.body, body.flags, f'FNV_{npc["EditorID"]}', npc.get('FULL', ''),
            (FACE_FIELDS if face else frozenset()) | BODY_TIES, morphs,
            composed(edit, self._skin(traits, kind), with_class(self.classes.of(int(traits.get('CNAM.Class', '0'), 16), self._scaled(fnv))),
                     self._factions(fnv), with_death_item(self.builder.items, traits), self._packages(fnv),
                     self._inventory(fnv, struct.unpack('<I', child)[0] if child else 0),
                     with_voice(self.voices.of(int(traits.get('VTCK.Voice', '0'), 16))), self._actor_data(fnv),
                     self.builder.combat_styles.edit(traits), with_perks(self.builder.perks.teammates.held_by(fnv)),
                     self._skills(fnv), self._spells(fnv), with_script(self.builder.scripts, script_of(self.source(fnv, USE_SCRIPT))),
                     keywords_edit(self._own_words(fnv)), actor_prompt(fnv),
                     self._listed_template(fnv), self.attack_races.edit,
                     with_own_height(traits, self.race_heights))))
        self.builder.counts['NPC_'] += 1
        self.builder.npc_ids[fnv] = fid
        return fid

    def _listed_template(self, fnv: int):
        """with_template for the parts FNV NPC `fnv`, its traits its own, takes from a leveled list (source() None),
        its template being the list's FO4 copy; None when no part is listed or the template is not built.
        See: docs/fork/fo4_pipeline.md#npcs
        """
        npc = self.records[fnv]
        flags = int(npc.get('ACBS.TemplateFlags', 0)) & TEMPLATE_PARTS
        listed = sum(bit for bit in (1 << i for i in range(TEMPLATE_SLOTS)) if flags & bit and self.source(fnv, bit) is None)
        template = self.actor_form(npc['TPLT.Template']) if listed else None
        self.builder.counts['NPC_ with a listed template'] += bool(template)
        return with_template(template, listed | def_packs(listed)) if template else None

    def _kind(self, traits: dict) -> tuple:
        """(body kind, female, fitted: a human whose sex has face bases) of `traits`."""
        female = bool(int(traits.get('ACBS.Flags', 0)) & FEMALE)
        kind = self._body(int(traits.get('RNAM.Race', '0'), 16), female)
        return kind, female, kind.startswith('human') and basis_hash(female) is not None

    def _skin(self, traits: dict, kind: str):
        """WNAM edit giving an NPC of an FNV look race (race_skins) that race's skin; else None.
        See: docs/fork/fo4_look_races_plan.md#body
        """
        skin = self.race_skins.skin(int(traits.get('RNAM.Race', '0'), 16), kind)
        self.builder.counts['NPC on its race\'s look skin'] += bool(skin)
        return R.with_sub(b'WNAM', struct.pack('<I', skin), SKIN_BEFORE) if skin else None

    def _body(self, race: int, female: bool) -> str:
        """The body kind of an NPC of FNV race `race`: a child, ghoul or human of that sex."""
        return body_kind('ghoul' in self.races.get(race, '').lower(), female, race in self.child_races)

    def trait_forms(self) -> dict:
        """{FNV race: the FO4 race its NPCs' body has, FNV class a line tests: its FO4 class}, for conditions.
        See: docs/fork/fo4_dialogue_gaps.md#races
        """
        races = {fnv: struct.unpack('<I', first_sub(self.bodies[self._body(fnv, False)].body, b'RNAM'))[0]
                 for fnv in self.races}
        return {**races, **self.classes.form_map()}

    def _templated(self, fnv: int) -> 'int | None':
        """Write FNV NPC or creature `fnv`, whose traits come from a leveled list or a template, as an FO4 template
        actor: the male body with FNV's template flags and template (with_template), an NPC's own parts where FNV
        keeps them. Its FormID is in `made` before its parts are, so its script naming its own base gets it.
        See: docs/fork/fo4_plugin_layout.md#dlc-script-bases
        """
        npc = self.records.get(fnv) or self.creatures.records[fnv]
        template = self.actor_form(npc.get('TPLT.Template', '0'))
        if template is None:
            self.builder.counts['NPC_ skipped (template not built)'] += 1
            return None
        reserved = self.made[fnv] = self.builder.new_id(NPC_KEY.format(fnv))
        body = None if fnv in self.records else self.creatures.stand_in(fnv)
        armed, guns = (False, None) if fnv in self.records else self.creatures.own_guns(npc)
        parts = (self._factions(fnv), self._packages(fnv), self._inventory(fnv),
                 self._actor_data(fnv), self._skills(fnv), self._spells(fnv)) if fnv in self.records else (
                     self.creatures.actor_data(npc, npc, npc), self._packages(fnv),
                     *self.creatures.own_parts(npc, templated=True), guns,
                     self.creatures.inventory(npc, body or self.bodies[body_kind(False, False)],
                                              bool(body) and self.creatures.keeps_look(fnv), armed))
        parts += (self._template_style(npc), self._template_script(npc), keywords_edit(self._own_words(fnv)))
        traits = 0 if fnv in self.records else self.creatures.traits_variant(npc) or 0
        fid = self._template_actor(fnv, npc, template, self._template_flags(npc), parts, body, traits, reserved)
        self.builder.npc_ids[fnv] = fid
        return fid

    def _template_style(self, rec: dict):
        """ZNAM edit of template actor `rec`: its traits' style; None from a list.
        See: docs/fork/fo4_pipeline.md#combat-styles
        """
        traits, left = self._traits(rec)
        if left:
            return None
        creature = int(rec['FormID'], 16) in self.creatures.records
        return self.creatures.combat_style(traits) if creature else self.builder.combat_styles.edit(traits)

    def _traits(self, rec: dict) -> tuple:
        """(record, left) `rec`'s traits chain reaches (template_source)."""
        records = self.records if int(rec['FormID'], 16) in self.records else self.creatures.records
        return template_source(records, rec, USE_TRAITS)

    def _template_flags(self, rec: dict) -> int:
        """FO4 template flags of template actor `rec`: FNV's ten, less Spells for a person whose own skills follow
        the level (_spells); Traits for a creature with its template's model; with AI Packages, the Def Pack List
        (Fallbacks); with Traits, Attack Data and Keywords, but not for a creature whose traits come from a creature
        (Creatures.own_parts) or an actor with a pose of its own (FurniturePoses.actor_words).
        See: docs/fork/fo4_creature_audit.md#template-slots
        See: docs/fork/fo4_pipeline.md#actor-poses
        """
        flags = int(rec.get('ACBS.TemplateFlags', 0)) & TEMPLATE_PARTS
        fnv = int(rec['FormID'], 16)
        creature = fnv in self.creatures.records
        flags |= (USE_TRAITS if creature and flags & USE_MODEL else 0) | def_packs(flags)
        leveled = None if creature or flags & (USE_SPELLS | USE_STATS) != USE_SPELLS else self._leveled(fnv)
        flags &= ~(USE_SPELLS if leveled and leveled.ability else 0)
        if not flags & USE_TRAITS:
            return flags
        own = creature and not self._traits(rec)[1] or self._pose_words(fnv) or self._push_words(fnv)
        return flags | USE_ATTACKS | (0 if own else USE_KEYWORDS)

    def _push_words(self, fnv: int) -> list:
        """actor_data.push_words of FNV actor `fnv`."""
        return push_words(self.source(fnv, USE_BASE_DATA) or {}, self.builder)

    def _own_words(self, fnv: int) -> list:
        """FNV actor `fnv`'s own keywords, a person's resting_face with them."""
        face = resting_face(self.source(fnv, USE_AI_DATA) or {}) if fnv in self.records else []
        return self._pose_words(fnv) + self._push_words(fnv) + self.builder.alignments.of(fnv) + face

    def _pose_words(self, fnv: int) -> list:
        """FurniturePoses.actor_words of FNV actor `fnv` with its factions."""
        rec = self.source(fnv, USE_FACTIONS) or {}
        factions = frozenset(int(rec[f'Faction[{i}].FormID'], 16) for i in range(int(rec.get('FactionCount', 0))))
        return self.builder.furniture_poses.actor_words(fnv, factions)

    def _template_script(self, rec: dict):
        """The VMAD edit of template actor `rec`: its own FNV script and, when its list can draw the void, the
        void check. When FNV takes its script from the template (FO4's Script slot gives it), only its own script,
        and only if every actor the chain resolves to runs that one, so a property typed by it binds.
        See: docs/fork/fo4_creature_audit.md#void
        See: docs/fork/fo4_found_differences.md#d67
        """
        template = int(rec['TPLT.Template'], 16)
        if int(rec.get('ACBS.TemplateFlags', 0)) & USE_SCRIPT:
            same = rec.get('SCRI') and self._chain_scripts(template) == {rec['SCRI']}
            return with_script(self.builder.scripts, script_of(rec)) if same else None
        void = self.voids.check() if self._draws_void(template) else ()
        return with_script(self.builder.scripts, script_of(rec), void)

    def _chain_scripts(self, fnv: int, seen: tuple = ()) -> set:
        """The SCRI of every actor FNV form `fnv` can resolve to, through lists and Script templates ('': none)."""
        if fnv in self.lists and fnv not in seen:
            return set().union(*(self._chain_scripts(int(form, 16), seen + (fnv,))
                                 for _, form, _ in _entries(self.lists[fnv])))
        rec = None if fnv in seen else self.records.get(fnv) or self.creatures.records.get(fnv)
        if rec is None:
            return {''}
        if int(rec.get('ACBS.TemplateFlags', 0)) & USE_SCRIPT and 'TPLT.Template' in rec:
            return self._chain_scripts(int(rec['TPLT.Template'], 16), seen + (fnv,))
        return {rec.get('SCRI', '')}

    def _draws_void(self, fnv: int) -> bool:
        """Whether FNV template `fnv`, not a list, is all void (void_share 1)."""
        return fnv not in self.lists and self.void_share(fnv) >= 1

    def void_share(self, fnv: int, seen: tuple = ()) -> float:
        """The share of FNV form `fnv`'s draws that are a void creature: 1 for one, a list's entries' mean, a
        template actor's traits template's; 0 otherwise. _list drops pure void entries, and a placed actor rolls
        this share instead (VoidActors.chance): FO4 draws each template part from a list on its own.
        See: docs/fork/fo4_creature_audit.md#void
        """
        if fnv in self.lists:
            entries = [] if fnv in seen else _entries(self.lists[fnv])
            shares = [self.void_share(int(form, 16), seen + (fnv,)) for _, form, _ in entries]
            return sum(shares) / len(shares) if shares else 0.0
        rec = self.creatures.records.get(fnv) or self.records.get(fnv)
        if rec is None:
            return 0.0
        if fnv in self.creatures.records and self.creatures.label(fnv) == VOID_FOLDER:
            return 1.0
        return self.void_share(int(rec['TPLT.Template'], 16), seen) if _traits_templated(rec) else 0.0

    def _template_actor(self, fnv: int, rec: dict, template: int, flags: int, parts: tuple, body=None,
                        traits: int = 0, fid: int = 0) -> int:
        """Write a template actor for FNV form `fnv` (`rec`) on `template` with `flags`, then `parts` edits; a copy
        of `body` (a creature's stand-in, whose class and combat style it keeps), else the male NPC body with its
        class (level-scaled when PC Level Mult); its Traits slot naming `traits` when given; on `fid` if reserved."""
        male = self.bodies[body_kind(False, False)]
        body, fid = body or male, fid or self.builder.new_id(NPC_KEY.format(fnv))
        cls = (with_class(self.classes.of(int(rec.get('CNAM.Class', '0'), 16), self._scaled(fnv)))
               if fnv in self.records else with_class())
        self.builder.writer.add_record('NPC_', R.clone_npc(
            fid, body.body, body.flags, f'FNV_{rec["EditorID"]}', rec.get('FULL', ''), BODY_TIES, b'',
            checked(self.builder.counts, body.body, rec['EditorID'],
                    composed(None if body is not male else cls, *parts, with_template(template, flags, traits),
                             self.attack_races.edit))))
        self.builder.counts['NPC_ (template actor)'] += 1
        return fid

    def _creature(self, fnv: int) -> 'int | None':
        """The FO4 base of FNV creature or leveled creature list `fnv` (made once); None when it does not convert."""
        if fnv not in self.made:
            rec = self.creatures.records.get(fnv)
            if fnv in self.lists:
                listed = self._list(fnv)
                self.made[fnv] = listed and self._template_actor(fnv, self.lists[fnv], listed, ALL_PARTS, ())
            elif rec is not None and (_traits_templated(rec) or _model_templated(rec) and not self.creatures.converts(fnv)):
                self.made[fnv] = self._templated(fnv)
            else:
                converts = self.creatures.converts(fnv)
                self.made[fnv] = self.creatures.reserved(fnv) if converts else None
                packages = (self.builder.packages.for_npc(self.creatures.source(rec, USE_PACKAGES), self.form_map)
                            if converts else [])
                self.made[fnv] = self.creatures.base(fnv, packages) if converts else None
        return self.made[fnv]

    def built(self, fnv: int) -> 'int | None':
        """The FO4 base already made for FNV NPC or creature `fnv`: this build's, else a built master's (its
        ledger); None. Makes nothing.
        See: docs/fork/fo4_pipeline.md#challenges-dlc-filters
        """
        writer = self.builder.writer
        return (self.made.get(fnv) or self.creatures.made.get(fnv)
                or writer.from_master(MADE_SITE, NPC_KEY.format(fnv)) or self.creatures.master_base(fnv))

    def actor_form(self, fnv_hex: str) -> 'int | None':
        """The FO4 form of FNV template `fnv_hex`: an NPC (base()) or a leveled list (_list()); None if neither."""
        fnv = int(fnv_hex, 16)
        if fnv in self.records:
            return self.base(fnv)
        if fnv in self.creatures.records:
            return self.voids.actor() if self.creatures.label(fnv) == VOID_FOLDER else self._creature(fnv)
        return self._list(fnv) if fnv in self.lists else None

    def _list(self, fnv: int) -> 'int | None':
        """FNV leveled NPC list `fnv` as an FO4 LVLN of its entries that convert and are not void (void_share), on
        FNV's FormID; None if none are."""
        if fnv not in self.made_lists:
            rec, fid = self.lists[fnv], self.builder.fnv_id(f'{fnv:08X}')
            self.made_lists[fnv] = fid
            entries = [(level, self.actor_form(form), count) for level, form, count in _entries(rec)
                       if self.void_share(int(form, 16)) < 1]
            entries = [e for e in entries if e[1] is not None]
            self.made_lists[fnv] = fid if entries else None
            if entries:
                glob = self.builder.globals.get(int(rec.get('LVLG.Global', '0'), 16), 0)
                self.builder.writer.add_record('LVLN', R.pack_leveled(
                    'LVLN', fid, f'FNV_{rec["EditorID"]}', int(rec.get('LVLD.ChanceNone', 0)),
                    int(rec.get('LVLF.Flags', 0)), entries, glob))
                self.builder.counts['LVLN'] += 1
        return self.made_lists[fnv]

    def _scaled(self, fnv: int) -> bool:
        """Whether FNV NPC `fnv`'s stats template (or own record) has PC Level Mult."""
        return bool(int((self.source(fnv, USE_STATS) or self.records[fnv]).get('ACBS.Flags', 0)) & PC_LEVEL_MULT)

    def _actor_data(self, fnv: int):
        """The edit giving FNV NPC `fnv` its (or its templates') flags, level band, AI data (actor_data) and hit
        points (with_health); Base Data owns Essential/Respawn, Traits owns Female, and Stats owns PC Level Mult
        (Auto-calc only with PC Level Mult, where FO4 adds FNV's health a level).
        See: docs/fork/fo4_pipeline.md#npc-health
        """
        npc = self.records[fnv]
        base_flags = int((self.source(fnv, USE_BASE_DATA) or npc).get('ACBS.Flags', 0)) & BASE_DATA_FLAGS
        stats_rec = self.source(fnv, USE_STATS) or npc
        stats_flags = int(stats_rec.get('ACBS.Flags', 0))
        female = int((self.source(fnv, USE_TRAITS) or npc).get('ACBS.Flags', 0)) & FEMALE
        scaled = (PC_LEVEL_MULT | AUTO_CALC) if stats_flags & PC_LEVEL_MULT else 0
        flags = (stats_flags & ~(BASE_DATA_FLAGS | FEMALE | AUTO_CALC | PC_LEVEL_MULT)) | base_flags | female | scaled
        stats = {**stats_rec, 'ACBS.Flags': flags}
        proof = hit_proof(self.export_dir, self.source(fnv, USE_SCRIPT) or npc)
        settings = self.builder.combat_styles.settings
        return composed(with_actor_data(stats, self.source(fnv, USE_AI_DATA) or npc, settings, NPC_FLAGS, proof),
                        with_health(stats, settings, self.creatures.stat_tables))

    def _skills(self, fnv: int):
        """FNV NPC `fnv`'s (or stats template's) skills, its lowest level's when they follow it (_leveled), Charisma
        and fists edit; None from a list."""
        stats = self.source(fnv, USE_STATS)
        if not stats:
            return None
        fid, leveled = int(stats['FormID'], 16), self._leveled(fnv)
        lowest = leveled.lowest if leveled else {}
        unarmed = lowest.get('Unarmed', fnv_skill(fid, 'Unarmed'))
        fists = None if unarmed is None else with_fists(unarmed, self.builder.combat_styles.settings,
                                                        self.creatures.stat_tables)
        helpers = self.builder.scripts.helper_index
        return composed(with_skills(fid, helpers, lowest), with_charisma(stats, helpers), fists)

    def _leveled(self, fnv: int):
        """The level_skills of FNV NPC `fnv` (its templates' stats and class)."""
        stats, cls = self.source(fnv, USE_STATS), (self.source(fnv, USE_TRAITS) or self.records[fnv]).get('CNAM.Class', '0')
        rec = self.fnv_classes.get(int(cls, 16))
        return level_skills(self.builder, stats, rec, self.builder.combat_styles.settings) if stats and rec else None

    def _spells(self, fnv: int):
        """An edit adding FNV NPC `fnv`'s (or its template's) abilities and the one of its _leveled skills; None
        without any."""
        leveled = self._leveled(fnv)
        spells = self.builder.perks.actor_abilities(self.source(fnv, USE_SPELLS) or {})
        spells += [leveled.ability] if leveled and leveled.ability else []
        return with_spells(spells) if spells else None

    def _factions(self, fnv: int):
        """factions_edit of FNV NPC `fnv`'s (or template's) factions and its vendor one."""
        return factions_edit(self.builder, self.source(fnv, USE_FACTIONS) or {}, fnv)

    def _inventory(self, fnv: int, child_race: int = 0):
        """The edit giving FNV NPC `fnv` (or its template) its worn items as an outfit, the rest as inventory, a Use
        All list as its entries (Items.given); a child (on FO4 `child_race`) wears only what draws on it
        (_child_worn)."""
        rec, items = self.source(fnv, USE_INVENTORY) or {}, self.builder.items
        worn, carried = [], []
        given = [out for i in range(int(rec.get('ItemCount', 0))) for out in items.given(
            int(rec[f'Item[{i}].FormID'], 16), int(rec[f'Item[{i}].Count']), condition_of(int(rec['FormID'], 16), i))]
        for item, count, condition in given:
            made, entry = items.item(item), (count, condition)
            if made is not None and items.wearable(item):
                worn.append((item, made, entry))
            elif made is not None:
                carried.append((made, *entry))
        dressed = self._dressed([item for item, _, _ in worn])
        dressed = self._child_worn(dressed, child_race) if child_race else dressed
        carried += [(made, *entry) for item, made, entry in worn if item not in dressed]
        outfit = self._outfit(fnv, [made for item, made, _ in worn if item in dressed])
        return with_inventory(outfit, carried, keep=bool(child_race))

    def _child_worn(self, dressed: set, race: int) -> set:
        """The items of `dressed` whose every armor's FO4 copy draws on `race` (Equipment.draws_on), or none when
        none of it clothes the body: the child body's own outfit stays then.
        See: docs/fork/fo4_pipeline.md#child-bodies
        """
        items, draws_on = self.builder.items, self.builder.equipment.draws_on
        armor = {i: [items.records[leaf][1] for leaf in items.leaves(i)] for i in dressed}
        drawn = {i for i, recs in armor.items() if all(draws_on(rec, race) for rec in recs)}
        body = any(all(int(rec.get('BMDT.BipedFlags', 0) or 0) & UPPER_BODY for rec in armor[i]) for i in drawn)
        self.builder.counts['child NPC in child clothes' if body else 'child NPC on the child body outfit'] += 1
        return drawn if body else set()

    def _dressed(self, items: list) -> set:
        """The FNV items of `items` an NPC wears, as FNV equips them: per biped slot the armor with the best
        rating, then value; a leveled list always (its slots are known only when it is drawn).
        See: docs/fork/fo4_pipeline.md#outfit-slots
        """
        records, fields = self.builder.items.records, self.builder.equipment.fnv
        armor = [i for i in items if records.get(i, (None,))[0] == 'ARMO']
        best = sorted(armor, key=lambda i: (-fields.get(i, {}).get('rating', 0), -fields.get(i, {}).get('value', 0)))
        taken, out = 0, {i for i in items if i not in armor}
        for item in best:
            slots = int(records[item][1].get('BMDT.BipedFlags', 0) or 0)
            if not slots & taken:
                taken |= slots
                out.add(item)
        return out

    def _outfit(self, fnv: int, worn: list) -> int:
        """An outfit of `worn` for FNV NPC `fnv`, written; 0 when it wears nothing."""
        if not worn:
            return 0
        fid = self.builder.writer.derive_formid(OUTFIT_SITE, fnv)
        body = pack_subrecord('EDID', f'FNV_{self.records[fnv]["EditorID"]}Outfit\0'.encode('cp1252'))
        body += pack_subrecord('INAM', b''.join(struct.pack('<I', f) for f in sorted(set(worn))))
        self.builder.writer.add_record('OTFT', pack_fo4_record('OTFT', fid, 0, body))
        self.builder.counts['OTFT'] += 1
        return fid

    def _packages(self, fnv: int):
        """The edit giving FNV NPC `fnv` its (or its template's) AI packages, STAY_AT_EDITOR when it lists none, its
        combat override list and fallback list.
        See: docs/fork/fo4_pipeline.md#no-packages
        """
        rec, packages = self.source(fnv, USE_PACKAGES) or {}, self.builder.packages
        made = packages.for_npc(rec, self.form_map) if listed(rec) else [STAY_AT_EDITOR]
        self.builder.counts['NPC with no packages (stays at its placed spot)'] += not listed(rec)
        return composed(R.packages_edit(made), packages.combat_edit(rec, self.source(fnv, USE_AI_DATA)),
                        packages.fallback_edit(rec, made) if listed(rec) else None)

    def _head_assets(self) -> hair.Fo4Assets:
        """Fallout4.esm's head parts and the game's archives (hair.Fo4Assets), read once."""
        self.assets = self.assets or head_assets(self.builder.fo4)
        return self.assets

    def _face(self, npc: dict, female: bool) -> tuple:
        """(sculpt morphs, edit giving tints and head parts) of FNV NPC `npc`'s face fitted on its sex's basis."""
        fitted = fit_face(self.export_dir, npc, female, self._head_assets())
        if fitted is None:
            self.builder.counts['face fit skipped (no calibration)'] += 1
            return b'', None
        sculpted, tinted, chosen = fitted
        self.builder.counts['face fitted'] += 1
        swaps, worn, face, tinted = self.own_heads.of(npc, female, chosen, tinted, self.assets)
        return (sculpted or (b'',))[0], composed(_tint_edit(tinted, female, self.tone_layers), _preset_edit(sculpted),
                                                 head_parts_edit(self.own_heads.coloured(npc, chosen, self.assets),
                                                                 self.assets, swaps, worn),
                                                 self._aged(npc, female), face)

    def _aged(self, npc: dict, female: bool):
        """with_face of the sex's old face set for FNV NPC `npc` on an old race (a younger race, no older); else None.
        See: docs/fork/fo4_facegen_plan.md#age-face-set
        """
        if int(npc.get('RNAM.Race', '0'), 16) not in self.old_races:
            return None
        self.builder.counts['faces on an old face set'] += 1
        return R.with_face(OLD_FACE_SETS[female])

    def warm_faces(self, fnvs: list, workers: int = 0) -> int:
        """Fit in `workers` processes (face_workers by default), each on one BLAS thread, the faces the bases of FNV
        forms `fnvs` need (_faces) that the work cache lacks and the installed published fits can't give
        (face_fits.take), kept under its keys so base() only reads them; how many.
        See: docs/fork/fo4_build_speed.md#faces
        See: docs/fork/fo4_pipeline.md#published-face-fits
        """
        jobs, keys = [], []
        for npc, female in sorted(self._faces(fnvs).values(), key=lambda f: (f[1], f[0].get('RNAM.Race', ''),
                                                                               f[0]['FormID'])):
            key, missing = fit_key(self.export_dir, npc, female), object()
            wanted = [i for i in range(len(FIT_SITES)) if kept(i, key, missing) is missing]
            taken, count = take(female, key, wanted) if wanted else (True, '')
            if not taken:
                jobs.append((self.export_dir, npc, female, wanted))
                keys.append(key)
            if count:
                self.builder.counts[count] += 1
        if not jobs:
            return 0
        workers = min(len(jobs), workers) or face_workers(len(jobs))
        with _blas_threads(WORKER_BLAS_THREADS), ProcessPoolExecutor(max_workers=workers,
                                                                     initializer=_start_face_worker) as pool:
            for key, made in zip(keys, counted(pool.map(_fit_in_worker, jobs, chunksize=1), len(jobs), 'faces')):
                for i, value in (made or {}).items():
                    keep(i, key, value)
        self.builder.counts['faces fitted in worker processes'] += len(jobs)
        return len(jobs)

    def _faces(self, fnvs: list) -> dict:
        """{traits FormID: (traits record, female)} of the faces base() fits making the bases of FNV forms `fnvs`
        and of the templates and leveled list entries those reach."""
        todo, seen, out = list(fnvs), set(), {}
        while todo:
            fnv = todo.pop()
            if fnv not in seen:
                seen.add(fnv)
                todo += self._reaches(fnv, out)
        return out

    def _reaches(self, fnv: int, faces: dict) -> list:
        """The forms whose bases get made with FNV form `fnv`'s (its template, its list's entries: as _make,
        _templated, _creature and _list follow them); the face its base fits, if any, goes in `faces`."""
        if fnv in self.lists:
            return [int(form, 16) for _, form, _ in _entries(self.lists[fnv])]
        traits = self.source(fnv, USE_TRAITS) if fnv in self.records else None
        if traits is not None:
            _, female, face = self._kind(traits)
            faces.update({int(traits['FormID'], 16): (traits, female)} if face else {})
            return []
        rec = self.records.get(fnv) or self.creatures.records.get(fnv) or {}
        follows = fnv in self.records or _traits_templated(rec)
        return [int(rec['TPLT.Template'], 16)] if follows and 'TPLT.Template' in rec else []

    def placed(self, refs: list, cell_of, ids: dict, owners: dict, lift=None) -> dict:
        """{FNV cell: (persistent, temporary) ACHRs} of the actors `refs` placed in built cells (`cell_of(ref)`, None
        outside them), their faces fitted first (warm_faces); enable parents and linked references through `ids`
        {FNV hex: FO4}, owners through `owners`; each position through `lift(ref, pos)` (Exterior.on_ground)."""
        self.lift = lift or (lambda ref, pos: pos)
        built = [(cell, ref) for ref in sorted(refs, key=lambda r: r['FormID']) if (cell := cell_of(ref))]
        self.warm_faces([int(ref['NAME'], 16) for _, ref in built])
        bases = {}
        for _, ref in built:
            bases[ref['FormID']] = self._base_of(int(ref['NAME'], 16))
            if bases[ref['FormID']] is None:
                self.builder.counts[self._unbuilt(ref)] += 1
                continue
            self.builder.actor_ids[ref['FormID']] = self.builder.new_id(ACHR_KEY.format(ref['FormID']))
        links, out = {**ids, **self.builder.actor_ids}, {}
        for cell, ref in built:
            if bases[ref['FormID']] is not None:
                slot = out.setdefault(cell, [b'', b''])
                slot[0 if self._flags(ref) & PERSISTENT else 1] += self._actor(ref, bases[ref['FormID']], links, owners)
        return {cell: tuple(slot) for cell, slot in out.items()}

    def _flags(self, ref: dict) -> int:
        """Actor `ref`'s record flags; a talking machine is persistent (scripts name it).
        See: docs/fork/fo4_creature_audit.md#talking-machine-idles
        """
        return int(ref['RecordFlags']) | (PERSISTENT if self.creatures.speaks(int(ref['NAME'], 16)) else 0)

    def _base_of(self, fnv: int) -> 'int | None':
        """The FO4 base of FNV NPC, creature or creature list `fnv`; None if none."""
        return self.base(fnv) if fnv in self.records else self._creature(fnv)

    def _unbuilt(self, ref: dict) -> str:
        """The count key of placed actor `ref` whose base converts to nothing: its creature's skeleton folder
        (Creatures.label), else the base's EditorID."""
        fnv = int(ref['NAME'], 16)
        if fnv in self.creatures.records:
            return f'{ref["Signature"]} skipped (no FO4 base): {self.creatures.label(fnv)}'
        rec = self.records.get(fnv) or self.lists.get(fnv) or {}
        return f'{ref["Signature"]} skipped (no FO4 base): {rec.get("EditorID", ref["NAME"])}'

    def _actor(self, ref: dict, base: int, ids: dict, owners: dict) -> bytes:
        """The FO4 ACHR of FNV actor `ref` on `base` (its FormID from placed()), with its script, parents and linked
        reference through `ids` (actors included), No AI Acquire and scale; one placed dead takes FNV's ragdoll
        pose on its FO4 skeleton (spike.ragdoll_pose); one whose base can draw the void rolls it (void_share)."""
        fnv = int(ref['NAME'], 16)
        achr = self.builder.actor_ids[ref['FormID']]
        self.builder.scripts.named[ref.get('EditorID', '')] = achr
        vanilla = fnv in self.creatures.records and base in self.creatures.as_is.values()
        own = script_of(self.creatures.records[fnv]) if vanilla else 0
        vmad = self.builder.scripts.vmad(own, self.voids.chance(self.void_share(fnv)))
        linked, (zone, level) = ids.get(ref.get('XLKR.LinkedRef'), 0), leveled_actor(self.builder, ref)
        extra = placement(int(ref['FormID'], 16), ids, owners, pose=False) + level
        extra += pack_subrecord('XLKR', struct.pack('<II', 0, linked)) if linked else b''
        self.builder.counts['ACHR'] += 1
        flags = self._flags(ref) & (PERSISTENT | NO_AI_ACQUIRE)
        flags |= R.INITIALLY_DISABLED if starts_disabled(ref, ids) else 0
        flags |= starts_dead(self.source(fnv, USE_STATS))
        extra = zone + (self._pose(int(ref['FormID'], 16), fnv, base) if flags & STARTS_DEAD else b'') + extra
        pos, rot = place(ref)
        pos, scale = self.lift(ref, pos), float(ref.get('XSCL.Scale', 1.0) or 1.0)
        link, look = self.creatures.speaker_look(fnv, achr, ref['FormID'], (pos, rot, scale, bool(flags & PERSISTENT),
                                                                            bool(flags & R.INITIALLY_DISABLED)))
        return R.pack_achr(achr, base, pos, rot, vmad, extra + link, flags, scale) + look

    def _pose(self, fnv_ref: int, fnv_base: int, base: int) -> bytes:
        """XRGD and XRGB of dead FNV reference `fnv_ref` (base `fnv_base`) on FO4 `base` (Poses, made once)."""
        if self.poses is None:
            fnv = {**self.lists, **self.creatures.records, **self.records}
            self.poses = Poses(self.builder, fnv, ragdolls(source_walk(b'ACHR', b'ACRE')))
        return self.poses.subrecords(fnv_ref, fnv_base, base)


def leveled_actor(builder, ref: dict) -> tuple:
    """(XEZN, XLCM) subrecords of FNV placed actor `ref`: its encounter zone (`builder.zones`) and its level
    modifier, whose four tiers FO4 numbers alike; b'' for each it lacks.
    See: docs/reference/fallout_leveled_lists.md#level-modifier
    """
    zone = builder.zones.get(int(ref.get('XEZN.EncounterZone', '0'), 16), 0)
    level = ref.get('XLCM.LevelModifier')
    return (pack_subrecord('XEZN', struct.pack('<I', zone)) if zone else b'',
            pack_subrecord('XLCM', struct.pack('<i', int(level))) if level is not None else b'')


def _preset_edit(sculpted):
    """A record edit giving the slider fit's morph presets (MSDK/MSDV after QNAM); None without any."""
    picks = sculpted[1] if sculpted else ()
    if not picks:
        return None
    return lambda subs: presets.with_presets(subs, [k for k, _ in picks], [v for _, v in picks])


def _tint_edit(fitted, female: bool, options: frozenset):
    """A record edit giving fitted tint layers and skin tone (tint_fit's result on `female`'s basis; Skin Tone
    options `options`); None without a fit."""
    if fitted is None:
        return None
    values, tone, _ = fitted
    basis = tint.load_basis(female)

    def edit(subs: bytes) -> bytes:
        """The record with the fitted tint layers and its skin tone scaled."""
        rest, kept = tint.without_tints(subs, options)
        rest = tint.with_tints(rest, tint.pack_layers(basis[1], values, kept, basis[3]))
        return tint.with_tone(rest, tone, options)
    return edit
