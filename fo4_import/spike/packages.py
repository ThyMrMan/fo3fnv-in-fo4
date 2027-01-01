"""FNV AI packages as FO4 package instances, for the cell spike.

FO4 packages, like Skyrim's, are instances of template packages filled with
data inputs. Each FNV package becomes a copy of a vanilla FO4 instance of the
matching template (PLANS) with its first input, schedule, conditions and
EditorID replaced, and its owner quest and scripts dropped. Packages whose
type, location or target do not convert are left out and counted by reason.

See: docs/fork/fo4_pipeline.md#packages
"""

import math
import struct

from fo4_import.base.vmad import package_fragments
from fo4_import.spike.acquire import (ACTOR_TYPES, OBJECT_TYPES, acquire_values, activate_values, activated_selector,
                                      find_acquire, find_activate, find_escort, find_follow, flee_via, follow_values,
                                      selector)
from fo4_import.spike.items import ITEM_TYPES
from fo4_import.base.writer import pack_fo4_record
from fo4_import.spike.condition_forms import condition_effects, condition_items
from fo4_import.spike.dialogue import GREETING
from fo4_import.spike import greet_template
from fo4_import.spike.given_keyword import start_anyway
from fo4_import.spike.greet_once import GreetOnce
from fo4_import.spike.package_fallback import Fallbacks
from fo4_import.spike.idle_markers import listed_idles
from fo4_import.spike.conditions import ABSENT_ZERO, ENGINE_FORMS, PARKED
from fo4_import.spike.say_topics import blocker, conditions_of, parsed
from fo4_import.spike.readiness import PACKAGE_LEFT_OUT
from fo4_import.spike.records import pack_ctda, pack_flst, with_sub
from fo4_import.spike.script import PACKAGE, QUEST, declared_properties, prefix, record_name
from script_convert.constants import FALLOUT4_ACTOR_VALUE_IDS, FALLOUT4_CHAT_PREFIX, FALLOUT4_WALK_PREFIX
from script_convert.target import SCRIPT_PACKAGES_PROPERTY
from script_convert.package_events import (CHAT_REACH, CHAT_SEATED, CHAT_SPEED, CHAT_TARGET, DAY_DONE, ONCE_PER_DAY,
                                           WALK_DONE, WALK_FILE, WALK_PLACE, WALK_REACH, WALK_SCENE, WALK_TRIGGER, daily,
                                           day_marked, package_hooks, quest_gated)
from script_convert.given_packages import GIVEN, ends, given
from script_convert.machine_calls import with_machine_idle
from script_convert.package_end_idles import MUST_COMPLETE, minutes, reaches
from fo4_import.pipeline.converters import base_records
from fo4_import.pipeline.export_index import export_records
from record_convert.base.plugin_reader import subrecords, walk
from record_convert.packages.scripts_falloutnv import (chat_topic, find_talks, package_flags, says_to_player,
                                                    talks_to_npc)
from record_convert.base.writer import pack_subrecord
from record_convert.base.text_reader import get_hex_bytes
from record_convert.record_types.navm_falloutnv import parse_vertices

#: Vanilla instances copied per template, inputs in its order at its defaults; their conditions give way to FNV's.
INSTANCES = {'Travel': 0x248982, 'Sit': 0x2471DB, 'Sandbox': 0x24674E, 'ForceGreet': 0x1BEAD3, 'Sleep': 0x1B9EB0,
             'Eat': 0x1AE26C, 'HoldPosition': 0x2491F8, 'Patrol': 0x248492, 'FollowNPC': 0x232257,
             'FleeTo': 0x204C1D, 'FleeFrom': 0x1D4388, 'UseWeapon': 0x19632E, 'EscortPlayer': 0x112EED,
             'SitFoundRef': 0x08CA6A, 'Activate': 0x0BB011, 'Acquire': 0x0E9876}
#: Authored templates (acquire.py): Find of an item type, of containers or flora; Follow or Escort of a found actor.
FIND_ACQUIRE, FIND_ACTIVATE, FIND_FOLLOW, FIND_ESCORT = 'FindAcquire', 'FindActivate', 'FindFollow', 'FindEscort'
#: The authored flee from a target by way of a location (acquire.flee_via).
FLEE_VIA = 'FleeVia'
#: FNV PKDT types whose copy goes to an actor found by base, list, faction or type: Find, Follow, Accompany.
FOLLOW_TYPES = ('0', '1', '7')
#: SitFoundRef's Target Selector: its second location or target input.
SEAT_SELECTOR = 1
#: FNV base types a package sits at: furniture, and terminals (FO4's TERM is furniture: fo4_pipeline.md#find-furniture).
SEAT_BASES = ('FURN', 'TERM')
#: FNV base types a Find's target reference is activated as (the GECK's Find: a door opens, an activator runs).
ACTIVATED = frozenset({'DOOR', 'ACTI'})
#: FNV item types a Find picks up (the GECK's Find: an inventory object is picked up).
CARRIED = frozenset(ITEM_TYPES) - {'LVLI', 'CONT', 'FLST'}
#: FNV PKDT type Find, and its PTDT object type Furniture (wbObjectTypeEnum, the same code in FO3 and FNV).
FNV_FIND, FURNITURE_TYPE = '0', '11'
#: A copy's first input from FNV: its location, its target, its location as a Patrol start, or the template's.
PLACE, TARGET, START, KEEP = 'place', 'target', 'start', 'keep'
#: FNV PKDT type: (FO4 template, first input). Wander sandboxes; Patrol walks linked refs; Guard and Ambush: stay().
PLANS = {'1': ('FollowNPC', TARGET), '7': ('FollowNPC', TARGET), '3': ('Eat', PLACE), '4': ('Sleep', PLACE), '5': ('Sandbox', PLACE),
         '6': ('Travel', PLACE), '8': ('Sit', TARGET), '12': ('Sandbox', PLACE), '13': ('Patrol', START),
         '15': ('ForceGreet', PLACE)}
FNV_SLEEP, FNV_TRAVEL, FNV_DIALOGUE, FNV_FLEE, FNV_AMBUSH, FNV_GUARD = '4', '6', '15', '10', '9', '14'
#: FNV package types whose copy sits in the seat its location names (a Travel, an NPC chat's Travel).
SEATED_PLANS = {('6', 'Travel'), ('15', 'Travel')}
#: FNV PKDT type Eat; FO4 Eat's Chair Object input and Sleep's Search Criteria input (each its second PLDT/PTDA).
FNV_EAT, CHAIR_INPUT, BED_INPUT = '3', 1, 1
#: Radius given to a Sandbox, Eat or Sleep with FNV PLDT radius 0, where FO4 finds nothing at 0.
SANDBOX_RADIUS, SANDBOX_PLANS = 256, ('Sandbox', 'Eat', 'Sleep')
#: FNV PKDT type Escort: lead its target (PTDT) to its location; FO4 EscortPlayer's Target to Escort input.
FNV_ESCORT, ESCORTED_INPUT = '2', 1
#: FNV PKDT type Use Weapon: weapon in PTDT, target in PTD2, firing in PKW3; FO4's UseWeapon inputs 1 and 2.
FNV_USE_WEAPON, WEAPON_INPUT, SHOT_INPUT = '16', 1, 2
#: PTDA target types naming an object by form or by type (the same codes in both games).
TARGET_OBJECT, TARGET_TYPE = 1, 2
#: FNV object type codes for weapons (any, ranged, melee, none) as FO4's.
WEAPON_TYPES = {code: OBJECT_TYPES[code] for code in ('12', '21', '22', '23')}
#: FO4 UseWeapon Bool inputs and the FNV PKW3 flag each copies.
WEAPON_FLAGS = {'Always Hit?': 0x1, 'Do No Damage?': 0x100, 'Crouch Reload?': 0x10000,
                'Hold When Blocked?': 0x1000000}
#: FNV Ambush type flag Hide While Ambushing (xEdit wbDefinitionsFNV), and the general flag both games call Always Sneak.
HIDE_WHILE_AMBUSHING, ALWAYS_SNEAK = 0x1, 0x20000
#: FO4 PLDT location type near the package's start location (FNV's near current location, the same code).
NEAR_START = 2
#: Fragments of a flee with no location or target: Cowardly while it runs (fo4_pipeline.md#packages).
COWER_SCRIPT = 'F3NV_CowerPackage'
#: Its fragment flags: OnBegin and OnEnd.
COWER_FRAGMENTS = 0x01 | 0x02
#: Fragments of a Dialogue package aimed at an NPC: its arrival plays the topic's chat scene; and their flags.
DIALOGUE_SCRIPT, DIALOGUE_FRAGMENTS = 'F3NV_DialoguePackage', 0x01 | 0x02
#: FNV PLDT location type "in cell", and FO4's near reference.
IN_CELL, NEAR_REFERENCE = '1', 0
#: Record flag Persistent; an FO4 package's place stays loaded only on a persistent reference.
PERSISTENT = 0x400
#: FNV package types whose copy is a Sandbox with FNV's own No flags: Wander, Sandbox.
SANDBOX_TYPES = ('5', '12')
#: FO4 Sandbox Allow inputs and the FNV type-specific No flag each negates (No Furniture covers both seats).
ALLOWS = {'Allow Eating': 0x1, 'Allow Sleeping': 0x2, 'Allow Conversation': 0x4, 'Allow Idle Markers': 0x8,
          'Allow Sitting': 0x10, 'Allow Special Furniture': 0x10, 'Allow Wandering': 0x20}
#: FO3/FNV PKDT flags (xEdit wbPackageFlags): Lock Doors At Package Start, End, Location; Unlock Doors At Location.
LOCK_DOORS, UNLOCK_AT_LOCATION = 0x8 | 0x10 | 0x20, 0x100
#: FO4 template door inputs and the FO3/FNV flags setting each; Unlock At Start and End stay PKDT flags (SHARED_FLAGS).
DOOR_INPUTS = {'Eat': ('Unlock on Arrival?', UNLOCK_AT_LOCATION), 'Sandbox': ('Unlock on Arrival?', UNLOCK_AT_LOCATION),
               'Sleep': ('Lock Doors?', LOCK_DOORS)}
#: The No flags of a Guard's Sandbox copy: all but No Wandering, as an FNV Guard with a radius only wanders in it.
GUARD_NO_FLAGS = 0x1F
#: FNV PLDT location types near a reference and near the actor's linked reference, as the export writes them.
NEAR_LOCATION, NEAR_LINKED = '0', '6'
#: The condition function testing an actor's race.
RACE_TEST = 'GetIsRace'
#: FO4 condition function HasLinkedRef (xEdit wbDefinitionsFO4), no keyword: the actor's plain linked reference.
HAS_LINKED_REF = 362
#: FNV FURN MNAM flag of sleep furniture.
SLEEP_FURNITURE = 0x80000000
#: FNV PKDT package type names (xEdit's wbPackageTypeEnum), for the build's counts.
FNV_TYPES = {'0': 'Find', '1': 'Follow', '2': 'Escort', '3': 'Eat', '4': 'Sleep', '5': 'Wander', '6': 'Travel',
             '7': 'Accompany', '8': 'UseItemAt', '9': 'Ambush', '10': 'FleeNotCombat', '12': 'Sandbox',
             '13': 'Patrol', '14': 'Guard', '15': 'Dialogue', '16': 'UseWeapon'}
#: FNV PTDT target of a Dialogue package that talks to the player.
PLAYER_TARGET = '00000014'
#: FNV PLDT location types FO4 shares: near reference, in cell, near start or editor location, near linked reference.
SHARED_LOCATIONS = ('0', '1', '2', '3', '6')
#: FNV PLDT location types naming a form: a reference, a cell.
NAMED_LOCATIONS = ('0', '1')
#: ForceGreet's Target Trigger Location: its second location input (after the NPC Wait Location).
TRIGGER_INPUT = 1
#: ForceGreet's Forcegreet Distance (the NPC must get within it to greet): its third location input.
GREET_INPUT = 2
#: FO4 PLDT location type Near Self (xEdit), and FNV's loaded area: uGridsToLoad 5, two 4,096-unit cells each side.
NEAR_SELF, FNV_LOADED_REACH = 12, 8192
#: FNV's standard Activate Distance, iActivatePickLength (GECK Dialogue Package), where PTDT's count is 0.
ACTIVATE_DISTANCE = 150
#: The farthest a force greeter stops: 122 of vanilla's 217 use 225, inside fAIInDialogueModeWithPlayerDistance 250.
TALK_REACH = 225
#: PKDT general flags FNV and FO4 define alike (xEdit wbPackageFlags), e.g. Continue If PC Near 0x200.
SHARED_FLAGS = 0x1 | MUST_COMPLETE | 0x40 | 0x80 | 0x200 | 0x400 | 0x20000 | 0x40000 | 0x200000 | 0x800000 | 0x8000000
#: The tags vanilla's ECOR (all 1,339) comes right before.
ECOR_BEFORE = (b'FCPL', b'RCLR', b'PRKZ', b'PRKR', b'PRPS', b'FTYP', b'NTRM', b'COCT')
#: PKDT interrupt override byte and None: vanilla's 1,872 NPC-list packages have 0, its 1,499 combat overrides 4.
INTERRUPT_OVERRIDE, NO_OVERRIDE, COMBAT_OVERRIDE = 5, 0, 4
#: FNV general flag 0x1000 (xEdit: Skip Fallout Behavior), set on every FNV package that authors its behavior flags.
OWN_BEHAVIOR = 0x1000
#: FO4 PKDT interrupt flags offset; the bits FNV's behavior flags share with them (Hellos To Player ... Idle Chatter).
INTERRUPT_FLAGS, SHARED_BEHAVIOR = 8, 0xFF
#: FNV general flag Continue During Combat.
CONTINUE_DURING_COMBAT = 0x4000000
#: FNV general flags as FO4's: No Idle Anims as Request Block Idles, Pretend In Combat as Weapon Drawn (approximate).
RENAMED_FLAGS = {0x1000000: 0x100, 0x2000000: 0x800000}
#: FNV general flag No Warn/Attack Behavior, and the interrupt flag it clears (Aggro Radius Behavior, both games).
NO_WARN_ATTACK, AGGRO_RADIUS = 0x10000000, 0x40
#: The FNV types kept through combat as an override copy: Guard holds, Patrol (Cowardly actors only).
FNV_PATROL, COWARDLY = '13', '0'
#: Fallout4.esm DefaultCombatMasterPackage, last on an override list as on vanilla's 4 that mix it with others.
COMBAT_MASTER = 0x042240
#: derive_formid sites: a package's combat override copy (key: FNV package), an NPC's override list (key: FNV NPC).
COMBAT_SITE, COMBAT_LIST_SITE = 'FNV PACK combat', 'FNV ECOR'
#: derive_formid site of a SayTo-to-the-player package's walk-up Travel (key: FNV package).
WALK_SITE = 'FNV PACK walk'
#: FNV PKDT flag Always Run; FO4's flag at that bit, Preferred Speed, uses PKDT byte SPEED (0 walk, 1 jog, 2 run).
ALWAYS_RUN, SPEED, RUN = 0x2000, 6, 2
#: PTDA/PTDT target types (the same codes in both games): a specific reference, the actor's linked reference.
TARGET_REFERENCE, TARGET_LINKED = 0, 3
#: PSDT month offset of form version 122+ records (xEdit wbPackagePSDTMonthValueToStr): 0 is Any, as vanilla's 1,872.
MONTH_SHIFT = 1
#: PSDT minute vanilla writes on 242 of its 252 timed schedules (FNV schedules start on the hour).
ANY_MINUTE = -1
#: Vanilla subrecords a copy drops: its owner quest, its scripts and its conditions.
DROPPED = (b'QNAM', b'VMAD', b'CTDA', b'CIS1', b'CIS2')
#: FO4 package event markers, each followed by its idle (INAM), and FNV's idle of each event, in that order.
EVENT_MARKERS, EVENT_IDLES = (b'POBA', b'POEA', b'POCA'), ('OnBegin.Idle', 'OnEnd.Idle', 'OnChange.Idle')
#: FO4's idle list subrecords, which follow a package's conditions.
IDLE_LIST = (b'IDLF', b'IDLC', b'IDLT', b'IDLA', b'IDLB')
#: The idle list flag all 12 vanilla lists set (xEdit names it only for FO76: Loose Only).
IDLE_LIST_LOOSE = 0x08
#: The idle list flags FNV and FO4 share: Run In Sequence, Do Once.
IDLE_LIST_SHARED = 0x05


class Packages:
    """FO4 copies of FNV packages; `package` writes one through the builder, `greets` lists the force greets."""

    def __init__(self, builder, export_dir, refs: list, helper_index: int):
        """Index FNV packages and read the vanilla instances; `refs` are the references a package can name, the
        build's and its built masters', `helper_index` the helper plugin's master index (GreetOnce).
        See: docs/fork/fo4_pipeline.md#master-seats
        """
        self.builder, self.made = builder, {}
        self.bases = {fid: (sig, rec) for fid, sig, rec in base_records(export_dir)}
        kinds = {int(r['FormID'], 16): self.bases.get(int(r['NAME'], 16), ('',))[0] for r in refs}
        self.furniture = {ref for ref, sig in kinds.items() if sig in SEAT_BASES}
        self.activated = {ref for ref, sig in kinds.items() if sig in ACTIVATED}
        self.beds = beds(self.bases, [r for r in refs if int(r['FormID'], 16) in self.furniture])
        self.once, self.fallbacks = GreetOnce(builder, helper_index), Fallbacks(builder)
        self.greets = self.once.greets
        self.topics, self.cell_refs, self.navmeshes, self.combat, self.combat_lists = {}, {}, {}, {}, {}
        for ref in refs:
            self.cell_refs.setdefault(ref.get('ParentCELL'), []).append(ref)
        self.boxes = {int(r['FormID'], 16): min(float(r['XPRM.BoundX']), float(r['XPRM.BoundY'])) for r in refs
                      if 'XPRM.BoundX' in r}
        for rec in export_records(export_dir, 'NAVM'):
            self.navmeshes.setdefault(rec.get('DATA.Cell'), []).append(rec)
        self.why, self.pending, self.scripted, self.making, self.runners = {}, set(), set(), set(), None
        self.calls, self.walk_packs = {}, {}
        #: {FO4 package of a script UseWeapon call: the creature's built-in weapon it fires} (creature_gear).
        self.guns = {}
        self.packs = {r['FormID']: r for r in given(with_machine_idle(talking_packs(export_dir), export_dir), export_dir)}
        self.carried = {int(r['FormID'], 16) for r in refs if self._carried(int(r['NAME'], 16))}
        self.hooks = package_hooks(export_records(export_dir, 'SCPT'), self.packs.values())
        self.topic_names = {r['FormID'].upper(): r.get('EditorID') for r in export_records(export_dir, 'DIAL')}
        self.by_name = {r['EditorID'].lower(): fid for fid, r in self.packs.items() if r.get('EditorID')}
        self.links = linked_by_package(export_dir)
        packs ={r.form_id: r.body for r, _ in walk(builder.fo4, b'PACK')}
        self.vanilla = {name: packs[fid] for name, fid in INSTANCES.items()} | {
            FIND_ACQUIRE: find_acquire(), FIND_ACTIVATE: find_activate(), FIND_FOLLOW: find_follow(),
            FIND_ESCORT: find_escort(), FLEE_VIA: flee_via()}
        self.slots = {name: value_slots(self.vanilla[name], packs)
                      for name in ('Sandbox', 'FollowNPC', 'UseWeapon', 'EscortPlayer', 'Eat', 'Sleep', 'Patrol')}
        self.vanilla['ForceGreet'] = greet_template.write(builder, self.vanilla['ForceGreet'], packs)

    def named(self, name: str) -> 'int | None':
        """The FO4 package for a script property naming FNV package `name`: made now once the NPCs' forms are known,
        else reserved on FNV's own id until write_pending(); None for no such package or one left out."""
        fnv = self.by_name.get(name.lower())
        self.scripted |= {fnv} - {None}
        npcs = getattr(self.builder, 'npcs', None)
        if fnv is None or npcs is None:
            self.pending |= {fnv} - {None}
            return self.builder.fnv_id(fnv) if fnv else None
        return self.package(fnv, npcs.form_map) or None

    def named_by_quests(self, scripts, quests: list) -> None:
        """Make now the Dialogue packages the scripts and stage fragments of FNV `quests` name, whose properties
        fill with the quest record, after the greeting takes the force greets' topics (self.topics).
        See: docs/fork/fo4_pipeline.md#greeting-scene
        """
        names = [scripts.name(int(q['SCRI'], 16)) for q in quests if q.get('SCRI')]
        names += [f'{prefix(QUEST)}{q["EditorID"]}' for q in quests]
        for path in (scripts.dir / f'{n}.psc' for n in names if n and scripts.dir):
            props = declared_properties(path.read_text(encoding='utf-8')) if path.exists() else []
            for prop in (p for _, p in props if self.packs.get(self.by_name.get(p.lower()), {}).get('PKDT.Type')
                         == FNV_DIALOGUE):
                self.named(prop)

    def scripted_made(self) -> list:
        """[(name, FO4 package)] scripts named and written, then script UseWeapon calls."""
        made = [(self.packs[fnv].get('EditorID', fnv), self.made.get(fnv)) for fnv in self.scripted]
        return sorted((name, fid) for name, fid in made if fid) + sorted(self.calls.items())

    def write_pending(self, form_map: dict) -> None:
        """Write the packages named() reserved; count those left out."""
        for fnv in sorted(self.pending):
            if not self.package(fnv, form_map):
                self.builder.counts['package property names a package left out'] += 1

    def for_npc(self, npc: dict, form_map: dict) -> list:
        """FO4 FormIDs of FNV NPC `npc`'s packages that convert, in its order; `form_map` maps FNV forms. Each
        one left out is counted against the NPC: why, and how many of its packages it keeps."""
        out, lost = [], []
        total = len(listed(npc))
        for fnv in listed(npc):
            fid = self.package(fnv, form_map, int(npc['FormID'], 16))
            out += [fid, self.once.parked[fnv]] if fnv in self.once.parked else [fid] if fid else []
            lost += [] if fid else [fnv]
        for fnv in lost:
            reason = self.why.get(fnv, 'cyclic package reference')
            detail = f'{self.packs.get(fnv, {}).get("EditorID", fnv)} ({reason}; keeps {len(out)} of {total})'
            self.builder.counts[f'package left out for {npc.get("EditorID")}: {detail}'] += 1
            self.builder.readiness.add(PACKAGE_LEFT_OUT, npc['FormID'], detail)
        return out

    def package(self, fnv: str, form_map: dict, npc: int = 0) -> int:
        """The FO4 package for FNV package `fnv` (made once, for the first NPC `npc` that runs it), 0 when it
        does not convert, then counted and recorded in the readiness report by why. Items its conditions test
        are made and added to `form_map`. Its id is taken before it is written, so a fragment script naming it
        (or a package naming it back) resolves to it instead of writing it again; planning it may make it too."""
        if fnv not in self.packs:
            return self._unlisted(fnv)
        if fnv not in self.made and fnv not in self.making:
            rec = self.packs[fnv]
            self.making.add(fnv)
            self.tested([rec], form_map, getattr(self.builder, 'npcs', None))
            self.making.discard(fnv)
            plan = self._plan(rec, form_map, npc)
            form_map.update({} if isinstance(plan, str) else condition_items(self.builder, [rec], form_map))
            form_map.update(condition_effects(getattr(self.builder, 'scripts', None), [rec]))
            target = target_reference(rec, form_map)
            conditions = conditions_of(rec, form_map, self.builder.script_vars, reference=target)
            if fnv in self.made:
                return self.made[fnv]
            if isinstance(plan, str) or conditions is None:
                why = plan if isinstance(plan, str) else f'condition {blocker(rec, form_map, self.builder.script_vars)}'
                self.builder.counts[f'package left out ({why})'] += 1
                self.builder.readiness.add(PACKAGE_LEFT_OUT, fnv, f'{rec.get("EditorID", fnv)} ({why})')
                self.made[fnv], self.why[fnv] = 0, why
            else:
                self.made[fnv] = self.builder.fnv_id(fnv)
                conditions = start_anyway(self.builder.writer, conditions) if rec.get(GIVEN) else conditions
                self.made[fnv] = self._write(fnv, rec, plan, linked_test(rec) + conditions, form_map)
        return self.made.get(fnv, 0)

    def _unlisted(self, fnv: str) -> int:
        """An unlisted master's converted package `fnv`; 0 for none.
        See: docs/fork/fo4_plugin_layout.md#unlisted-masters
        """
        fid = self.builder.ids.held(int(fnv, 16))
        return fid if fid in (self.builder.in_masters or ()) else 0

    def tested(self, recs: list, form_map: dict, npcs=None) -> None:
        """Make now, into `form_map`, the packages (for their first NPC) and, given `npcs`, the actor bases FNV
        packages' or lines' `recs` conditions test, so a test of one a script names later converts; for a GetIsRace,
        the races too (Npcs.trait_forms).
        See: docs/fork/fo4_pipeline.md#package-conditions
        """
        tests = [c for rec in recs for c in parsed(rec)]
        if npcs and any(c['func'] == RACE_TEST for c in tests):
            form_map.update(npcs.trait_forms())
        absent = {c['p1'] for c in tests if c['func'] in ABSENT_ZERO and c['p1'] >= ENGINE_FORMS}
        for p1 in sorted(absent - form_map.keys()):
            fnv = f'{p1:08X}'
            made = self.package(fnv, form_map, self.runner(fnv)) if fnv in self.packs else \
                npcs.actor_form(fnv) if npcs else None
            form_map.update({p1: made} if made else {})

    def runner(self, fnv: str) -> int:
        """The first FNV NPC or creature (export order) listing package `fnv`; 0 for none."""
        return next(iter(self._listers().get(fnv, ())), 0)

    def chat_speakers(self, topic: str) -> set:
        """The FNV actors listing an NPC chat package that says `topic` (EditorID, any case).
        See: docs/fork/fo4_pipeline.md#chat-quests
        """
        chats = (fnv for fnv, rec in self.packs.items()
                 if talks_to_npc(rec) and chat_topic(rec, self.topic_names).lower() == topic.lower())
        return {actor for fnv in chats for actor in self._listers().get(fnv, ())}

    def _listers(self) -> dict:
        """{FNV package: [FNV NPCs and creatures listing it, in export order]}, read once the NPCs are known."""
        if self.runners is None:
            npcs = getattr(self.builder, 'npcs', None)
            actors = [*npcs.records.values(), *npcs.creatures.records.values()] if npcs else []
            self.runners = {}
            for actor in actors:
                for pack in listed(actor):
                    self.runners.setdefault(pack, []).append(int(actor['FormID'], 16))
        return self.runners

    def combat_list(self, npc: dict, ai: 'dict | None' = None) -> int:
        """The FO4 Combat Override Package List (FLST) of FNV NPC or creature `npc`'s packages held through combat
        (_held), its Patrols only when its AI data record `ai` (None: a leveled list's) is Cowardly, after
        for_npc(npc); written once per such actor, 0 without any.
        See: docs/fork/fo4_pipeline.md#combat-patrol
        """
        coward = (ai or {}).get('AIDT.Confidence') == COWARDLY
        held = [fnv for fnv in listed(npc) if fnv in self.combat
                and (coward or self.packs[fnv].get('PKDT.Type') != FNV_PATROL)]
        if not held:
            return 0
        key, patrols = int(npc['FormID'], 16), any(self.packs[fnv].get('PKDT.Type') == FNV_PATROL for fnv in held)
        key = f'{key:08X} patrol' if patrols else key
        if key not in self.combat_lists:
            self.combat_lists[key] = fid = self.builder.writer.derive_formid(COMBAT_LIST_SITE, key)
            name = f'FNV_{npc["EditorID"]}CombatOverrides' + ('Patrol' if patrols else '')
            self.builder.writer.add_record('FLST', pack_flst(
                fid, name, [*(self.combat[fnv] for fnv in held), COMBAT_MASTER]))
            self.builder.counts['FLST (combat override packages)'] += 1
        return self.combat_lists[key]

    def combat_edit(self, npc: dict, ai: 'dict | None'):
        """The ECOR edit giving an actor `npc`'s combat_list; None without one."""
        fid = self.combat_list(npc, ai)
        return with_sub(b'ECOR', struct.pack('<I', fid), ECOR_BEFORE) if fid else None

    def fallback_edit(self, npc: dict, made: list):
        """The DPLT edit keeping an actor on the last of its packages `made` (for_npc(npc)) when all of them are
        invalid; None when one never is.
        See: docs/fork/fo4_pipeline.md#package-fallback
        """
        if not made or any(always_valid(self.packs[fnv]) for fnv in listed(npc) if self.made.get(fnv)):
            return None
        return self.fallbacks.edit(npc, made)

    def _write(self, fnv: str, rec: dict, plan: tuple, conditions: bytes, form_map: dict) -> int:
        """Write FNV package `rec`'s copy by `plan` (_plan) with `conditions`, its combat override copy (_held) and,
        for a ForceGreet, its number and parked copy (GreetOnce). The copy's FormID."""
        template, fid = plan[0], self.builder.fnv_id(fnv)
        number = self.once.walk_number(fid) if says_to_player(rec) else self.once.number(fid) if template == 'ForceGreet' else 0
        values = {0: plan[2]} if len(plan) > 2 else self._values(rec, template)
        inputs = {'ForceGreet': self._trigger, 'UseWeapon': self._weapon, 'EscortPlayer': self._escorted,
                  FIND_ACQUIRE: self._sought, FIND_ACTIVATE: lambda r, _: {1: activated_selector(r)},
                  FLEE_VIA: lambda r, fm: {1: _fled(r, fm)},
                  'SitFoundRef': self._seat_sought, 'Eat': self._chair, 'Sleep': self._bed_target,
                  FIND_FOLLOW: self._follow_found, FIND_ESCORT: self._follow_found}.get(
            template, lambda *_: {})(rec, form_map)
        own = self.once.unspoken(number) if number else b''
        own += self.once.undone(rec) if day_marked(rec) or self._chat(rec) and daily(rec) else b''
        args, idle_list, style = (self.vanilla[template], plan[1], conditions + own), self._idle_list(rec), self._style(rec)
        self.builder.writer.add_record('PACK', pack_package(fid, held_on_the_way(rec) if template == 'Travel' else rec,
                                                            *args, self._fragments(rec, form_map, number),
                                                            values, inputs, idles=self._event_idles(rec),
                                                            idle_list=idle_list, style=style))
        if says_to_player(rec):
            self._walk(fnv, rec, form_map)
        self.builder.counts[f'PACK {template}'] += 1
        self._held(fnv, rec, plan[1], args[2], idle_list, style)
        if number:
            form_map[(PARKED, int(fnv, 16))] = self._park(fnv, rec, number, conditions)
        topic = int(rec.get('PKDD.Topic', '0'), 16)
        self.topics.update({f'{topic:08X}': fid} if template == 'ForceGreet' and topic != GREETING else {})
        return fid

    def _held(self, fnv: str, rec: dict, first: bytes, conditions: bytes, idle_list: bytes, style: int) -> None:
        """Write the combat override copy, without fragments, of FNV package `rec` kept through combat
        (CONTINUE_DURING_COMBAT): a Guard's HoldPosition, a Patrol's Patrol, on its first input and `conditions`.
        See: docs/fork/fo4_pipeline.md#combat-patrol
        """
        template = {FNV_GUARD: 'HoldPosition', FNV_PATROL: 'Patrol'}.get(rec.get('PKDT.Type'))
        if template is None or not fnv_flags(rec) & CONTINUE_DURING_COMBAT:
            return
        self.combat[fnv] = held = self.builder.writer.derive_formid(COMBAT_SITE, int(fnv, 16))
        copy = {**rec, 'EditorID': rec['EditorID'] + 'Combat'}
        self.builder.writer.add_record('PACK', pack_package(held, copy, self.vanilla[template], first, conditions, b'',
                                                            values=self._values(rec, template),
                                                            override=COMBAT_OVERRIDE, idle_list=idle_list, style=style))
        self.builder.counts[f'PACK {template} (combat override)'] += 1

    def _style(self, rec: dict) -> int:
        """FO4 combat style of FNV package `rec`'s exported CNAM; else 0.
        See: docs/fork/fo4_pipeline.md#package-styles
        """
        fnv = int(rec.get('CNAM.CombatStyle', '0') or '0', 16)
        styles = self.builder.combat_styles if fnv else None
        return styles.of(fnv) if styles and fnv in styles.records else 0

    def _walk(self, fnv: str, rec: dict, form_map: dict) -> None:
        """Write the Travel to the player that SayTo `rec`'s walk-up scene runs (walk_package, _toward), with no
        conditions or fragments.
        See: docs/fork/fo4_pipeline.md#say-to-packages
        """
        template, place = self._toward(rec, form_map)
        walk = {**rec, 'EditorID': rec['EditorID'] + 'Walk'}
        self.builder.writer.add_record('PACK', pack_package(walk_package(self.builder.writer, fnv), walk,
                                                            self.vanilla[template], place, b''))
        self.builder.counts['PACK Travel (walk-up scene)'] += 1

    def _park(self, fnv: str, rec: dict, number: int, conditions: bytes) -> int:
        """Write ForceGreet `number`'s parked copy (GreetOnce.park): FNV package `rec`'s schedule and `conditions`;
        its FormID."""
        def copy(fid, suffix, template, first, extra, vmad):
            """Write copy `fid` of vanilla `template`, from `first`, with `extra` conditions."""
            self.builder.writer.add_record('PACK', pack_package(fid, {**rec, 'EditorID': rec['EditorID'] + suffix},
                                                                self.vanilla[template], first, conditions + extra, vmad))
        return self.once.park(fnv, number, copy, says_to_player(rec))

    def _values(self, rec: dict, template: str) -> dict:
        """{value slot: CNAM} of `rec`'s `template` copy (door input, Allows, radii, firing)."""
        own = {'Sandbox': self._allows, 'FollowNPC': self._radii, 'UseWeapon': self._firing, 'Eat': self._stay_seated,
               'Patrol': self._repeats, 'EscortPlayer': self._escort_wait, FIND_ACQUIRE: acquire_values, FIND_ACTIVATE: activate_values,
               FIND_FOLLOW: follow_values}.get(template, lambda _: {})(rec)
        return {**self._doors(rec, template), **own}

    def _doors(self, rec: dict, template: str) -> dict:
        """{value slot: Bool} of `rec`'s `template` copy's door input (DOOR_INPUTS), set from its own lock flags.
        See: docs/reference/fallout_ownership_doors.md#package-door-inputs
        """
        name, bits = DOOR_INPUTS.get(template, (None, 0))
        slot = self.slots[template].get(name) if name else None
        return {} if slot is None else {slot: bytes([bool(fnv_flags(rec) & bits)])}

    def _sought(self, rec: dict, _form_map: dict) -> dict:
        """{input: PTDA} of Find `rec`'s FIND_ACQUIRE copy: its Target Selector."""
        return {1: selector(rec, self._carried_item)}

    def _carried(self, fnv: int) -> bool:
        """Whether FNV base `fnv` is an item a Find picks up (CARRIED)."""
        return self.builder.items.records.get(fnv, ('',))[0] in CARRIED

    def _carried_item(self, fnv: int) -> 'int | None':
        """The FO4 record of FNV item `fnv` a Find picks up; else None."""
        return self.builder.items.item(fnv) if self._carried(fnv) else None

    def _firing(self, rec: dict) -> dict:
        """{value slot: CNAM} of FNV Use Weapon `rec`'s firing (PKW3): its flags, volley fire, the pause between
        volleys, how many (Repeat Fire: 0, without end) and the shots in each.
        See: docs/fork/fo4_pipeline.md#use-weapon
        """
        slots, flags = self.slots['UseWeapon'], int(rec.get('PKW3.Flags', 0) or 0)
        repeat = rec.get('PKW3.FireCount') == '1'
        values = {name: bytes([bool(flags & bit)]) for name, bit in WEAPON_FLAGS.items()}
        values.update({'Volley Fire?': bytes([rec.get('PKW3.FireRate') == '1']),
                       'Volley Wait Min': struct.pack('<f', float(rec.get('PKW3.PauseMin', 0) or 0)),
                       'Volley Wait Max': struct.pack('<f', float(rec.get('PKW3.PauseMax', 0) or 0)),
                       'Volleys To Fire': struct.pack('<i', 0 if repeat else int(rec.get('PKW3.Bursts', 0) or 0)),
                       'Volley Shots Min': struct.pack('<i', int(rec.get('PKW3.ShotsMin', 0) or 0)),
                       'Volley Shots Max': struct.pack('<i', int(rec.get('PKW3.ShotsMax', 0) or 0))})
        return {slots[name]: value for name, value in values.items() if name in slots}

    def _weapon(self, rec: dict, form_map: dict) -> dict:
        """{input: PTDA} of FNV Use Weapon `rec`: the weapon by form or type (unconverted: the template's ranged
        weapon) and the reference or linked reference it shoots at (_plan checked it is built)."""
        kind, weapon = rec.get('PTDT.Type'), int(rec.get('PTDT.Target', '0') or '0', 16)
        fo4 = self.builder.items.item(weapon) if kind == str(TARGET_OBJECT) else None
        out = {WEAPON_INPUT: struct.pack('<iIi', TARGET_OBJECT, fo4, 0)} if fo4 else {}
        if kind == str(TARGET_TYPE) and rec['PTDT.Target'].lstrip('0') in WEAPON_TYPES:
            out[WEAPON_INPUT] = struct.pack('<iIi', TARGET_TYPE, WEAPON_TYPES[rec['PTDT.Target'].lstrip('0')], 0)
        shot = int(rec.get('PTD2.Target', '0') or '0', 16)
        out[SHOT_INPUT] = struct.pack('<iIi', int(rec.get('PTD2.Type', TARGET_TYPE)), form_map.get(shot, 0), 0)
        return out

    def _escorted(self, rec: dict, form_map: dict) -> dict:
        """{input: PTDA} of FNV Escort `rec`'s Target to Escort, its built target."""
        return {ESCORTED_INPUT: struct.pack('<iIi', TARGET_REFERENCE, form_map[int(rec['PTDT.Target'], 16)], 0)}

    def _escort_wait(self, rec: dict) -> dict:
        """{value slot: Float} of FNV Escort `rec`'s distance (PTDT count) as FO4's Distance to Wait for Followers;
        none at 0, where the template's stays.
        See: docs/fork/fo4_pipeline.md#escort
        """
        distance = int(rec.get('PTDT.Count', 0) or 0)
        slot = self.slots['EscortPlayer']['Distance to Wait for Followers']
        return {slot: struct.pack('<f', distance)} if distance else {}

    def _allows(self, rec: dict) -> dict:
        """{value slot: Bool} of an FNV Sandbox or Wander `rec`'s copy: each FO4 Allow input from FNV's No flag;
        a Guard's copy only wanders (GUARD_NO_FLAGS).
        See: docs/fork/fo4_pipeline.md#sandbox-allows
        """
        kind = rec.get('PKDT.Type')
        if kind not in (*SANDBOX_TYPES, FNV_GUARD):
            return {}
        flags = GUARD_NO_FLAGS if kind == FNV_GUARD else int(rec.get('PKDT.TypeFlags', 0) or 0)
        slots = self.slots['Sandbox']
        return {slots[name]: bytes([not flags & bit]) for name, bit in ALLOWS.items() if name in slots}

    def _repeats(self, rec: dict) -> dict:
        """{value slot: Bool} of FNV Patrol `rec`'s copy: whether it repeats (PKPT).
        See: docs/fork/fo4_pipeline.md#patrol-once
        """
        return {self.slots['Patrol']['Repeatable?']: bytes([rec.get('PKPT.Repeatable') != '0'])}

    def _radii(self, rec: dict) -> dict:
        """{value slot: Float} of an FNV Follow or Accompany `rec`'s FollowNPC radii: its distance (PTDT count) as
        Min Radius, where the follower stops; Max Radius, where it runs, the vanilla one or that distance if farther.
        See: docs/fork/fo4_pipeline.md#follow-distance
        """
        distance, slots = int(rec.get('PTDT.Count', 0) or 0), self.slots['FollowNPC']
        if not distance:
            return {}
        cnams = [data for tag, data in subrecords(self.vanilla['FollowNPC']) if tag == b'CNAM']
        far = max(float(distance), struct.unpack('<f', cnams[slots['Max Radius']])[0])
        return {slots['Min Radius']: struct.pack('<f', distance), slots['Max Radius']: struct.pack('<f', far)}

    def _trigger(self, rec: dict, form_map: dict) -> dict:
        """{location input: PLDT} of FNV Dialogue `rec`'s ForceGreet copy: its Trigger Location (PLD2), else near the
        actor within FNV's loaded area (FNV_LOADED_REACH), and its Forcegreet Distance, near the player within FNV's
        Activate Distance (PTDT count, else ACTIVATE_DISTANCE) but no farther than TALK_REACH, as FO4 talks only
        within its dialogue range. A PLD2 that does not convert keeps the template's
        trigger. A trigger box (XPRM) with radius 0 reaches its smaller half extent.
        See: docs/fork/fo4_pipeline.md#greet-trigger
        """
        reach = min(int(rec.get('PTDT.Count', 0) or 0) or ACTIVATE_DISTANCE, TALK_REACH)
        greet = {GREET_INPUT: struct.pack('<iIi', NEAR_REFERENCE, int(PLAYER_TARGET, 16), reach)}
        if rec.get('PLD2.Type') is None:
            return {TRIGGER_INPUT: struct.pack('<iIi', NEAR_SELF, 0, FNV_LOADED_REACH), **greet}
        area = self.trigger_area(rec, form_map)
        return {**({TRIGGER_INPUT: struct.pack('<iIi', *area)} if area else {}), **greet}

    def trigger_area(self, rec: dict, form_map: dict) -> 'tuple | None':
        """(FNV PLD2 type, built form, radius) of Dialogue `rec`'s Trigger Location, a trigger box with radius 0
        reaching its smaller half extent; None without one or for one that does not convert.
        See: docs/fork/fo4_pipeline.md#greet-trigger
        """
        place, ref = rec.get('PLD2.Type'), int(rec.get('PLD2.Location', '0') or '0', 16)
        if place is None or place not in SHARED_LOCATIONS or place in NAMED_LOCATIONS and ref not in form_map:
            return None
        return int(place), form_map.get(ref, 0), int(rec.get('PLD2.Radius', 0) or 0) or round(self.boxes.get(ref, 0))

    def _idle_list(self, rec: dict) -> bytes:
        """The FO4 idle list (pack_idle_list) of FNV package `rec`'s idles that convert (Idles.idle; a seated one is
        left out); b'' when none does.
        See: docs/fork/fo4_idle_review.md#plan
        """
        idles = [fid for fid in (self.builder.idles.idle(i) for i in listed_idles(rec)) if fid]
        if not idles:
            return b''
        self.builder.counts['PACK idle lists'] += 1
        return pack_idle_list(int(rec.get('IDLF.Flags', 0) or 0), float(rec.get('IDLT.Timer', 0) or 0), idles)

    def _event_idles(self, rec: dict) -> tuple:
        """FO4 idles of FNV package `rec`'s OnBegin, OnEnd, OnChange (0: none)."""
        return tuple(self.builder.idles.idle(int(rec[key], 16)) or 0 if rec.get(key) else 0 for key in EVENT_IDLES)

    def _chat(self, rec: dict) -> bool:
        """Whether NPC chat `rec` (talks_to_npc) has no script blocks of its own."""
        return talks_to_npc(rec) and not package_flags(rec, self.hooks.get(rec['FormID'].upper(), {}))

    def _fragments(self, rec: dict, form_map: dict, number: int = 0) -> bytes:
        """VMAD binding FNV package `rec`'s converted PF_ script, filled (a SayTo to the player's walk_up properties:
        its GreetOnce `number`, its trigger_area, place -1 without one); a cower's (cowers()) COWER_SCRIPT; a _chat's
        DIALOGUE_SCRIPT, its topic's chat scene, target and, when daily, its day_faction; b'' without any."""
        flags, name = package_flags(rec, self.hooks.get(rec['FormID'].upper(), {})), record_name(PACKAGE, rec['FormID'])
        scripts = self.builder.scripts
        if cowers(rec) and not flags:
            self.builder.counts['cower package'] += 1
            return pack_subrecord('VMAD', package_fragments(COWER_SCRIPT, COWER_FRAGMENTS,
                                                            {'Confidence': FALLOUT4_ACTOR_VALUE_IDS['Confidence']}))
        if self._chat(rec):
            self.builder.counts['dialogue package with an NPC'] += 1
            self.builder.counts['dialogue package with an NPC, once a day'] += daily(rec)
            props, values = self._chat_inputs(rec, form_map)
            props['Chat'] = scripts.talk(FALLOUT4_CHAT_PREFIX + chat_topic(rec, self.topic_names))
            props.update({DAY_DONE: self.once.day_faction(rec)} if daily(rec) else {})
            props.update({SCRIPT_PACKAGES_PROPERTY: scripts.named[SCRIPT_PACKAGES_PROPERTY]} if ends(rec) else {})
            return pack_subrecord('VMAD', package_fragments(DIALOGUE_SCRIPT, DIALOGUE_FRAGMENTS, props, values))
        if not flags or not scripts.dir or not (scripts.dir / f'{name}.psc').exists():
            return b''
        scripts.used.append(name)
        self.builder.counts['package fragments'] += 1
        props, values = scripts.properties(name), None
        done = day_marked(rec) or talks_to_npc(rec) and daily(rec)
        props.update({DAY_DONE: self.once.day_faction(rec)} if done else {})
        if talks_to_npc(rec):
            chat_props, values = self._chat_inputs(rec, form_map)
            props.update(chat_props)
        if says_to_player(rec):
            place, form, reach = self.trigger_area(rec, form_map) or (-1, 0, 0)
            props.update({WALK_TRIGGER: form} if form else {})
            walk_prop = next((k for k in props if k.startswith(FALLOUT4_WALK_PREFIX)),
                             FALLOUT4_WALK_PREFIX + rec['FormID'].upper())
            self.walk_packs[walk_prop], scene = rec['FormID'].upper(), props.pop(walk_prop, 0)
            values = {WALK_DONE: ('int', number), WALK_PLACE: ('int', place), WALK_REACH: ('float', float(reach)),
                      WALK_SCENE: ('int', scene & 0xFFFFFF), WALK_FILE: ('string', scripts.owner_file(scene))}
        return pack_subrecord('VMAD', package_fragments(name, flags, props, values))

    def _chat_inputs(self, rec: dict, form_map: dict) -> tuple:
        """({object property: form}, {value property: (type, value)}) of NPC chat `rec`'s ChatArrived arguments: its
        target, Trigger Location (trigger_area; place -1: none), Activate Distance (PTDT count), pace, and whether
        it waits seated (_seat: the chat starts as the package begins).
        See: docs/fork/fo4_pipeline.md#npc-chat-wait
        """
        place, form, reach = self.trigger_area(rec, form_map) or (-1, 0, 0)
        distance = int(rec.get('PTDT.Count', 0) or 0) or ACTIVATE_DISTANCE
        values = {WALK_PLACE: ('int', place), WALK_REACH: ('float', float(reach)),
                  CHAT_REACH: ('float', float(distance)), CHAT_SEATED: ('bool', self._seat(rec)),
                  CHAT_SPEED: ('float', 1.0 if fnv_flags(rec) & ALWAYS_RUN else 0.0)}
        return {CHAT_TARGET: form_map[int(rec['PTDT.Target'], 16)], **({WALK_TRIGGER: form} if form else {})}, values

    def _plan(self, rec: dict, form_map: dict, npc: int) -> 'tuple | str':
        """(template, first input payload[, second input payload]) for FNV package `rec` run by NPC `npc`; why it
        does not convert otherwise. A Travel to the linked reference sits in it when every placed actor running
        it links to a seat (self.links).
        See: docs/fork/fo4_pipeline.md#packages
        """
        kind = rec.get('PKDT.Type')
        special = {FNV_FLEE: self._flee, FNV_USE_WEAPON: self._use_weapon, FNV_ESCORT: self._escort,
                   FNV_FIND: self._find}.get(kind)
        if special:
            return special(rec, form_map)
        if kind in (FNV_GUARD, FNV_AMBUSH):
            return self._at(rec, kind, stay(rec), form_map)
        if kind not in PLANS:
            return f'type {FNV_TYPES.get(kind, kind)}'
        if talks_to_npc(rec) or says_to_player(rec):
            return self._talk_to(rec, form_map)
        template, first = PLANS[kind]
        if first == PLACE:
            bed = self._bed(rec, npc) if kind == FNV_SLEEP else None
            if bed in form_map:
                return 'Sleep', struct.pack('<iIi', NEAR_REFERENCE, form_map[bed], SANDBOX_RADIUS)
            return ('Sit', struct.pack('<iIi', TARGET_LINKED, 0, 0)) if kind == FNV_TRAVEL and rec.get('PLDT.Type') == NEAR_LINKED \
                and self.links.get(rec['FormID'], {0}) <= self.furniture else self._at(rec, kind, template, form_map)
        if first == START:
            return self._start(rec, template, form_map)
        return self._aimed(rec, template, form_map) if first == TARGET else (template, b'')

    def _use_weapon(self, rec: dict, form_map: dict) -> 'tuple | str':
        """(UseWeapon, PLDT payload) at FNV Use Weapon `rec`'s location, shooting at its built target reference
        or linked reference, or with none (FNV fires ahead) at object type NONE (_weapon); why not, otherwise.
        See: docs/fork/fo4_pipeline.md#use-weapon
        """
        shot, kind = int(rec.get('PTD2.Target', '0') or '0', 16), rec.get('PTD2.Type')
        if kind is not None and kind not in (str(TARGET_REFERENCE), str(TARGET_LINKED)):
            return 'weapon target not a reference'
        if kind == str(TARGET_REFERENCE) and shot not in form_map:
            return 'weapon target not built'
        return self._at(rec, FNV_USE_WEAPON, 'UseWeapon', form_map)

    def _escort(self, rec: dict, form_map: dict) -> 'tuple | str':
        """(EscortPlayer, PLDT payload) leading FNV Escort `rec`'s built target reference to its location, or one
        found by base, list, faction or type (FIND_ESCORT); why not, otherwise.
        See: docs/fork/fo4_pipeline.md#escort
        """
        if rec.get('PTDT.Type') != str(TARGET_REFERENCE) and self._followed(rec, form_map):
            return self._at(rec, FNV_ESCORT, FIND_ESCORT, form_map)
        if rec.get('PTDT.Type') != str(TARGET_REFERENCE) or int(rec.get('PTDT.Target', '0') or '0', 16) not in form_map:
            return 'escort target not built'
        return self._at(rec, FNV_ESCORT, 'EscortPlayer', form_map)

    def _find(self, rec: dict, form_map: dict) -> 'tuple | str':
        """(SitFoundRef, PLDT payload) of FNV Find `rec` aimed at a furniture type: vanilla's sit in a chair found
        near its location (Target Selector Furniture: Chairs, kept from the instance); aimed at a built seat, a Sit
        in it; at a built door or activator, an Activate of it; at a built item, vanilla's Acquire of it; at an
        item by form or type, a FIND_ACQUIRE near its location; with no target, a Sandbox at its location (FNV
        wanders there once out of targets); why not, otherwise.
        See: docs/fork/fo4_pipeline.md#find-furniture
        """
        if 'PTDT.Type' not in rec:
            return self._at(rec, FNV_FIND, 'Sandbox', form_map)
        target = _target(rec, form_map)
        if target in self.furniture:
            return 'Sit', struct.pack('<iI', TARGET_REFERENCE, form_map[target])
        found = self._worked(rec, form_map) or self._found_seat(rec, form_map)
        if found:
            return found
        if selector(rec, self._carried_item):
            return self._at(rec, FNV_FIND, FIND_ACQUIRE, form_map)
        if activated_selector(rec):
            return self._at(rec, FNV_FIND, FIND_ACTIVATE, form_map)
        return self._found_actor(rec, form_map) or 'find target not furniture, an item, a container, flora or an actor'

    def _worked(self, rec: dict, form_map: dict) -> 'tuple | None':
        """(Activate, PTDA) of the door or activator aimed at, (Acquire, PTDA) of an item."""
        target = _target(rec, form_map)
        kind = 'Activate' if target in self.activated else 'Acquire' if target in self.carried else None
        return (kind, struct.pack('<iIi', TARGET_REFERENCE, form_map[target], 0)) if kind else None

    def _talk_to(self, rec: dict, form_map: dict) -> 'tuple | str':
        """(template, PLDT payload) of FNV Dialogue `rec`: to an NPC, a Travel to its Wait Location (_at), else to
        the NPC (_toward), whose arrival plays the topic (_fragments, ChatArrived); a SayTo to the player, a
        HoldPosition at its wait location that never completes, until its walk-up scene takes it to the player
        (_walk). Why not, otherwise.
        See: docs/fork/fo4_pipeline.md#npc-chat-wait
        """
        toward = self._toward(rec, form_map)
        if isinstance(toward, str):
            return toward
        if says_to_player(rec):
            return self._at(rec, FNV_DIALOGUE, 'HoldPosition', form_map)
        return self._at(rec, FNV_DIALOGUE, 'Travel', form_map) if 'PLDT.Type' in rec else toward

    def _toward(self, rec: dict, form_map: dict) -> 'tuple | str':
        """(Travel, PLDT payload) near the reference FNV Dialogue `rec` talks to, within its distance (PTDT count; 0
        keeps the template's radius); why not, otherwise."""
        ref, distance = int(rec.get('PTDT.Target', '0') or '0', 16), int(rec.get('PTDT.Count', 0) or 0)
        form_map = {**form_map, int(PLAYER_TARGET, 16): int(PLAYER_TARGET, 16)}
        if rec.get('PTDT.Type') != str(TARGET_REFERENCE) or ref not in form_map:
            return 'dialogue target not built'
        near = struct.pack('<iI', NEAR_REFERENCE, form_map[ref])
        return 'Travel', near + (struct.pack('<i', distance) if distance else b'')

    def _start(self, rec: dict, template: str, form_map: dict) -> tuple:
        """(template, PTDA payload) of a Patrol starting at FNV package `rec`'s location reference; the actor's
        linked reference (the template's) when it names none."""
        ref = int(rec.get('PLDT.Location', '0') or '0', 16)
        if rec.get('PLDT.Type') != NEAR_LOCATION or ref not in form_map:
            return template, b''
        return template, struct.pack('<iIi', TARGET_REFERENCE, form_map[ref], 0)

    def _at(self, rec: dict, kind: str, template: str, form_map: dict) -> 'tuple | str':
        """(template, PLDT payload) at FNV package `rec`'s location (none: where it starts, as FNV runs it, but a
        Dialogue's waits where the actor is, as FNV sends it for its target at once); a Travel, an Eat or an NPC
        chat at a seat sits in it.
        See: docs/fork/fo4_pipeline.md#greet-wait
        See: docs/fork/fo4_pipeline.md#seat-packages
        """
        if kind == FNV_DIALOGUE and 'PLDT.Type' not in rec:
            return template, struct.pack('<iIi', NEAR_SELF, 0, 0)
        place = rec.get('PLDT.Type', str(NEAR_START))
        ref = int(rec.get('PLDT.Location', '0') or '0', 16)
        if place not in SHARED_LOCATIONS:
            return f'location type {place}'
        if place in NAMED_LOCATIONS and ref not in form_map:
            return 'location not built'
        if (kind, template) in SEATED_PLANS and self._seat(rec):
            return 'Sit', struct.pack('<iI', TARGET_REFERENCE, form_map[ref])
        if place == IN_CELL and (near := self._in_cell(ref, form_map)):
            return template, near
        radius = int(rec.get('PLDT.Radius', 0)) or (SANDBOX_RADIUS if template in SANDBOX_PLANS else 0)
        return template, struct.pack('<iIi', int(place), form_map.get(ref, 0), radius)

    def _seat(self, rec: dict) -> bool:
        """Whether FNV package `rec`'s location is near one seat reference."""
        return rec.get('PLDT.Type') == NEAR_LOCATION and int(rec.get('PLDT.Location', '0') or '0', 16) in self.furniture

    def _one_chair(self, rec: dict) -> bool:
        """Whether FNV Eat `rec` eats in one seat (near it, no radius)."""
        return rec.get('PKDT.Type') == FNV_EAT and self._seat(rec) and not int(rec.get('PLDT.Radius', 0) or 0)

    def _chair(self, rec: dict, form_map: dict) -> dict:
        """{input: PTDA} of Eat `rec`'s copy: its one seat as Chair Object."""
        seat = int(rec.get('PLDT.Location', '0') or '0', 16)
        return {CHAIR_INPUT: struct.pack('<iIi', TARGET_REFERENCE, form_map[seat], 0)} if self._one_chair(rec) else {}

    def _one_bed(self, rec: dict) -> bool:
        """Whether FNV Sleep `rec` sleeps in one bed (near it, no radius)."""
        return rec.get('PKDT.Type') == FNV_SLEEP and self._seat(rec) and not int(rec.get('PLDT.Radius', 0) or 0)

    def _bed_target(self, rec: dict, form_map: dict) -> dict:
        """{input: PTDA} of Sleep `rec`'s copy: its one bed as Search Criteria."""
        bed = int(rec.get('PLDT.Location', '0') or '0', 16)
        return {BED_INPUT: struct.pack('<iIi', TARGET_REFERENCE, form_map[bed], 0)} if self._one_bed(rec) else {}

    def _stay_seated(self, rec: dict) -> dict:
        """{value slot: Bool} of Eat `rec`'s copy: no wandering at one seat."""
        return {self.slots['Eat']['Allow Wandering?']: b'\0'} if self._one_chair(rec) else {}

    def _in_cell(self, cell: int, form_map: dict) -> bytes:
        """PLDT near the built reference of FNV cell `cell` nearest its navmesh's middle (a persistent one when the
        cell has any), its radius reaching the navmesh's farthest vertex; b'' without navmesh or reference.
        See: docs/fork/fo4_pipeline.md#in-cell-places
        """
        verts = [v for rec in self.navmeshes.get(f'{cell:08X}', []) for v in parse_vertices(get_hex_bytes(rec, 'NVVX'))]
        refs = [r for r in self.cell_refs.get(f'{cell:08X}', []) if int(r['FormID'], 16) in form_map]
        refs = [r for r in refs if _persistent(r)] or refs
        if not verts or not refs:
            return b''
        middle = [(min(v[i] for v in verts) + max(v[i] for v in verts)) / 2 for i in range(3)]
        anchor = min(refs, key=lambda r: math.dist(_at_ref(r), middle))
        radius = math.ceil(max(math.dist(_at_ref(anchor), v) for v in verts))
        return struct.pack('<iIi', NEAR_REFERENCE, form_map[int(anchor['FormID'], 16)], radius)

    def _flee(self, rec: dict, form_map: dict) -> 'tuple | str':
        """FNV Flee Not Combat `rec` as FleeTo its location, FleeFrom its target reference with its PTDT distance
        as FO4's Distance to Flee, with both FLEE_VIA (to the location first, as FNV), or with neither (cowering) a
        HoldPosition where it starts, made Cowardly by COWER_SCRIPT (_vmad); why not, otherwise."""
        place, target = 'PLDT.Type' in rec, 'PTDT.Type' in rec
        if not place and not target:
            return 'HoldPosition', struct.pack('<iIi', NEAR_START, 0, 0)
        if not target:
            return self._at(rec, FNV_FLEE, 'FleeTo', form_map)
        fled = _fled(rec, form_map)
        if fled is None:
            return 'target not built'
        distance = struct.pack('<f', float(rec.get('PTDT.Count', 0) or 0))
        if not place:
            return 'FleeFrom', fled, distance
        at = self._at(rec, FNV_FLEE, FLEE_VIA, form_map)
        return at if isinstance(at, str) else (*at, distance)

    def _bed(self, rec: dict, npc: int) -> 'int | None':
        """In-cell Sleep `rec`'s bed for `npc`: one it owns, else an unowned one."""
        cell = int(rec.get('PLDT.Location', '0') or '0', 16) if rec.get('PLDT.Type') == IN_CELL else None
        owned = {owner: ref for ref, owner in reversed(self.beds.get(cell, []))}
        return owned.get(npc, owned.get(0))

    def _aimed(self, rec: dict, template: str, form_map: dict) -> 'tuple | str':
        """(template, PTDA payload) at FNV package `rec`'s target reference, or its actor's linked reference (FO4's
        Linked Reference with no keyword, as FNV links have none). A Sit with no seat as target sits in its
        location's (_seat_at) or activates its door (_worked); one at furniture by type or base sits in one found
        (_found_seat); a Follow of an actor by base, list, faction or type follows one found (FIND_FOLLOW)."""
        found = self._found_seat(rec, form_map) if template == 'Sit' else self._found_actor(rec, form_map)
        if found:
            return found
        if rec.get('PTDT.Type') == str(TARGET_LINKED) and template != 'Sit':
            return template, struct.pack('<iIi', TARGET_LINKED, 0, int(rec.get('PTDT.Count', 0) or 0))
        ref = _target(rec, form_map)
        if template == 'Sit' and ref not in self.furniture:
            return self._seat_at(rec, form_map) or self._worked(rec, form_map) or 'target not a seat'
        if ref is None:
            return 'target not built'
        return template, struct.pack('<iIi', TARGET_REFERENCE, form_map[ref], int(rec.get('PTDT.Count', 0) or 0))

    def _seat_at(self, rec: dict, form_map: dict) -> 'tuple | None':
        """(Sit, PTDA) in the built seat FNV package `rec`'s location names, as a Travel to a seat sits; else None.
        See: docs/fork/fo4_pipeline.md#seat-location
        """
        ref = int(rec.get('PLDT.Location', '0') or '0', 16)
        if rec.get('PLDT.Type') != NEAR_LOCATION or ref not in self.furniture or ref not in form_map:
            return None
        return 'Sit', struct.pack('<iIi', TARGET_REFERENCE, form_map[ref], 0)


    def _found_seat(self, rec: dict, form_map: dict) -> 'tuple | str | None':
        """(SitFoundRef, PLDT payload) of FNV package `rec` aimed at furniture by type or by a FURN base: a sit in
        one found near its location (_seat_sought); None for another target.
        See: docs/fork/fo4_pipeline.md#find-furniture
        """
        kind, target = rec.get('PTDT.Type'), int(rec.get('PTDT.Target', '0') or '0', 16)
        typed = kind == str(TARGET_TYPE) and rec.get('PTDT.Target') == FURNITURE_TYPE
        based = kind == str(TARGET_OBJECT) and self.bases.get(target, ('',))[0] == 'FURN'
        return self._at(rec, FNV_FIND, 'SitFoundRef', form_map) if typed or based else None

    def _seat_sought(self, rec: dict, _form_map: dict) -> dict:
        """{input: PTDA} of a SitFoundRef copy: its FURN base as Target Selector."""
        target = int(rec.get('PTDT.Target', '0') or '0', 16)
        made = self.builder.base(target) if rec.get('PTDT.Type') == str(TARGET_OBJECT) else None
        return {SEAT_SELECTOR: struct.pack('<iIi', TARGET_OBJECT, made, 0)} if made else {}

    def _found_actor(self, rec: dict, form_map: dict) -> 'tuple | None':
        """(FIND_FOLLOW, PLDT payload) of FNV Follow or Find `rec` aimed at an actor by base, list, faction or type:
        go to one found near its location, else within FNV's loaded area; None for another target.
        See: docs/fork/fo4_pipeline.md#follow-found
        """
        if rec.get('PKDT.Type') not in FOLLOW_TYPES or self._followed(rec, form_map) is None:
            return None
        if 'PLDT.Type' not in rec:
            return FIND_FOLLOW, struct.pack('<iIi', NEAR_SELF, 0, FNV_LOADED_REACH)
        found = self._at(rec, FNV_FIND, FIND_FOLLOW, form_map)
        return None if isinstance(found, str) else found

    def _followed(self, rec: dict, form_map: dict) -> 'bytes | None':
        """The Target Selector PTDA of FNV Follow `rec`'s actor: by its FO4 base, list or faction (made now), or
        Actors: Any for an actor type (ACTOR_TYPES); None for another target or one that is not made."""
        kind, target = rec.get('PTDT.Type'), int(rec.get('PTDT.Target', '0') or '0', 16)
        if kind == str(TARGET_TYPE):
            code = ACTOR_TYPES.get((rec.get('PTDT.Target') or '').lstrip('0'))
            return struct.pack('<iIi', TARGET_TYPE, code, 0) if code else None
        if kind != str(TARGET_OBJECT):
            return None
        npcs = getattr(self.builder, 'npcs', None)
        made = form_map.get(target) or (npcs.actor_form(f'{target:08X}') if npcs else None) \
            or self.builder.items.item(target)
        return struct.pack('<iIi', TARGET_OBJECT, made, 0) if made else None

    def _follow_found(self, rec: dict, form_map: dict) -> dict:
        """{input: PTDA} of a FIND_FOLLOW copy: its Target Selector (_followed)."""
        return {1: self._followed(rec, form_map)}


def _target(rec: dict, form_map: dict) -> 'int | None':
    """The built reference FNV package `rec` aims at, if any."""
    ref = int(rec.get('PTDT.Target', '0') or '0', 16)
    return ref if rec.get('PTDT.Type') == str(TARGET_REFERENCE) and ref in form_map else None


def _persistent(ref: dict) -> bool:
    """True when FNV reference `ref` is written persistent (flagged, or a door)."""
    return bool(int(ref['RecordFlags']) & PERSISTENT) or 'XTEL.Door' in ref


def _at_ref(ref: dict) -> tuple:
    """FNV reference `ref`'s position."""
    return tuple(float(ref[f'Pos{k}']) for k in 'XYZ')


def beds(bases: dict, refs: list) -> dict:
    """{FNV cell: [(bed reference, its XOWN owner or 0)]} of FNV furniture references `refs` that are beds, by
    FormID; `bases` {FNV base: (type, record)}."""
    out = {}
    for ref in sorted(refs, key=lambda r: r['FormID']):
        if int(bases[int(ref['NAME'], 16)][1].get('MNAM.Flags', 0)) & SLEEP_FURNITURE:
            out.setdefault(int(ref['ParentCELL'], 16), []).append(
                (int(ref['FormID'], 16), int(ref.get('XOWN.Owner', '0'), 16)))
    return out


def linked_by_package(export_dir) -> dict:
    """{FNV package: the linked references (0: none) of every placed actor whose base lists it}."""
    bases = {r['FormID']: listed(r) for sig in ('NPC_', 'CREA') for r in export_records(export_dir, sig)}
    out = {}
    for actor in (r for sig in ('ACHR', 'ACRE') for r in export_records(export_dir, sig)):
        for pack in bases.get(actor['NAME'], ()):
            out.setdefault(pack, set()).add(int(actor.get('XLKR.LinkedRef', '0') or '0', 16))
    return out


def talking_packs(export_dir) -> list:
    """The export's PACK records, each read through find_talks.
    See: docs/fork/fo4_pipeline.md#find-talks
    """
    actors = {r['FormID'].upper() for sig in ('ACHR', 'ACRE') for r in export_records(export_dir, sig)}
    return [find_talks(r, actors) for r in export_records(export_dir, 'PACK')]


def listed(npc: dict) -> list:
    """The FNV packages actor record `npc` lists, in its order."""
    return [npc[f'AIPackage[{i}]'] for i in range(int(npc.get('AIPackageCount', 0) or 0))]


def walk_package(writer, fnv: str) -> int:
    """The FormID of FNV SayTo package `fnv`'s walk-up Travel (Packages._walk)."""
    return writer.derive_formid(WALK_SITE, int(fnv, 16))


def target_reference(rec: dict, form_map: dict) -> 'int | None':
    """The built reference FNV package `rec` targets (PTDT), the one its Run On Target tests test; None without one.
    See: docs/fork/fo4_pipeline.md#package-target
    """
    if rec.get('PTDT.Type') != str(TARGET_REFERENCE):
        return None
    target = int(rec['PTDT.Target'], 16)
    return form_map.get(target, target)


def linked_test(rec: dict) -> bytes:
    """HasLinkedRef == 1 when FNV package `rec` runs near the linked reference.
    See: docs/fork/fo4_pipeline.md#linked-ref-packages
    """
    return pack_ctda(0, 1.0, HAS_LINKED_REF) if rec.get('PLDT.Type') == NEAR_LINKED else b''


def day_of_month(rec: dict) -> int:
    """`rec`'s scheduled day, dumped unsigned; 0 and any negative are any day."""
    day = int(rec.get('PSDT.Date', 0))
    return day if day < 0x80 else 0


def always_valid(rec: dict) -> bool:
    """True for an FNV package no schedule, condition, daily limit or finished greeting ever rules out."""
    free = all(rec.get(f'PSDT.{part}', '-1') == '-1' for part in ('Month', 'DayOfWeek', 'Time'))
    return (free and not day_of_month(rec) and not int(rec.get('ConditionCount', 0) or 0)
            and rec.get('PKDT.Type') != FNV_DIALOGUE and not linked_test(rec)
            and not int(rec.get('PKDT.Flags', 0) or 0) & ONCE_PER_DAY)


def cowers(rec: dict) -> bool:
    """True for a Flee Not Combat with no location or target (it cowers)."""
    return rec.get('PKDT.Type') == FNV_FLEE and 'PLDT.Type' not in rec and 'PTDT.Type' not in rec


def stay(rec: dict) -> str:
    """Guard or Ambush `rec`'s template: Sandbox within its radius, else Travel.
    See: docs/fork/fo4_pipeline.md#guard-goes-to-its-post
    """
    return 'Sandbox' if int(rec.get('PLDT.Radius', 0) or 0) else 'Travel'


def fnv_flags(rec: dict) -> int:
    """`rec`'s general flags, Always Sneak added when an Ambush hides."""
    hides = rec.get('PKDT.Type') == FNV_AMBUSH and int(rec.get('PKDT.TypeFlags', 0) or 0) & HIDE_WHILE_AMBUSHING
    return int(rec.get('PKDT.Flags', 0) or 0) | (ALWAYS_SNEAK if hides else 0)


def held_on_the_way(rec: dict) -> dict:
    """FNV package `rec` whose copy travels, Must Complete added when it reaches().
    See: docs/fork/fo4_pipeline.md#package-holds
    """
    return {**rec, 'PKDT.Flags': str(int(rec['PKDT.Flags']) | MUST_COMPLETE)} if reaches(rec) else rec


def schedule(rec: dict) -> bytes:
    """FO4 PSDT of FNV package `rec`'s schedule (MONTH_SHIFT, minutes())."""
    return struct.pack('<bbbbb3xi', int(rec.get('PSDT.Month', -1)) + MONTH_SHIFT, int(rec.get('PSDT.DayOfWeek', -1)),
                       day_of_month(rec), int(rec.get('PSDT.Time', -1)), ANY_MINUTE, minutes(rec))


def _pkdt(rec: dict, vanilla: bytes, override: int) -> bytes:
    """The vanilla PKDT with FNV package `rec`'s general flags the games share or RENAMED_FLAGS renames, interrupt
    `override`, FNV's Always Run (or a flee: FNV's flee always runs) as preferred speed Run, its own behavior flags
    (OWN_BEHAVIOR) as FO4's interrupt flags less Aggro Radius under NO_WARN_ATTACK; Once Per Day dropped when a
    quest test gates it (day_marked marks such a package done instead).
    See: docs/fork/fo4_pipeline.md#package-flags
    """
    flags = fnv_flags(rec) & ~(ONCE_PER_DAY if quest_gated(rec) else 0)
    run = ALWAYS_RUN if flags & ALWAYS_RUN or rec.get('PKDT.Type') == FNV_FLEE else 0
    speed = bytes([RUN]) if run else vanilla[SPEED:SPEED + 1]
    interrupt = struct.unpack_from('<H', vanilla, INTERRUPT_FLAGS)[0]
    if flags & OWN_BEHAVIOR:
        interrupt = interrupt & ~SHARED_BEHAVIOR | int(rec.get('PKDT.BehaviorFlags', 0) or 0) & SHARED_BEHAVIOR
    interrupt &= ~AGGRO_RADIUS if flags & NO_WARN_ATTACK else 0xFFFF
    renamed = sum(fo4 for fnv, fo4 in RENAMED_FLAGS.items() if flags & fnv)
    return (struct.pack('<I', flags & SHARED_FLAGS | run | renamed) + vanilla[4:INTERRUPT_OVERRIDE] + bytes([override])
            + speed + vanilla[SPEED + 1:INTERRUPT_FLAGS] + struct.pack('<H', interrupt) + vanilla[INTERRUPT_FLAGS + 2:])


def _fled(rec: dict, form_map: dict) -> 'bytes | None':
    """PTDA of FNV Flee `rec`'s built target reference; else None."""
    ref = int(rec.get('PTDT.Target', '0') or '0', 16)
    ok = rec.get('PTDT.Type') == str(TARGET_REFERENCE) and ref in form_map
    return struct.pack('<iIi', TARGET_REFERENCE, form_map[ref], 0) if ok else None


def value_slots(instance: bytes, packs: dict) -> dict:
    """{template data name: value slot (CNAM ordinal)} of vanilla package `instance`, its template in `packs`."""
    subs, names, last = list(subrecords(instance)), {}, None
    for tag, data in subrecords(packs[struct.unpack_from('<I', dict(subs)[b'PKCU'], 4)[0]]):
        last = data[0] if tag == b'UNAM' else last
        names.update({last: data[:-1].decode()} if tag == b'BNAM' and last is not None else {})
    order, slots, inputs, slot = [data[0] for tag, data in subs if tag == b'UNAM'], {}, -1, 0
    for tag, _ in subs:
        inputs += tag == b'ANAM'
        if tag == b'CNAM':
            slots[names.get(order[inputs]) if inputs < len(order) else None] = slot
            slot += 1
    return slots


def with_event_idles(vanilla: bytes, idles: tuple) -> bytes:
    """Package subrecords `vanilla` with each event's idle (the INAM after POBA/POEA/POCA) from `idles` (0 keeps it)."""
    out, event = b'', None
    for tag, data in subrecords(vanilla):
        if tag == b'INAM' and event is not None and idles[event]:
            data = struct.pack('<I', idles[event])
        out += pack_subrecord(tag.decode(), data)
        event = EVENT_MARKERS.index(tag) if tag in EVENT_MARKERS else None
    return out


def pack_idle_list(flags: int, timer: float, idles: list) -> bytes:
    """FO4 idle list of `idles`: FNV `flags`' shared bits, loose, `timer`."""
    return (pack_subrecord('IDLF', bytes([flags & IDLE_LIST_SHARED | IDLE_LIST_LOOSE]))
            + pack_subrecord('IDLC', bytes([len(idles)])) + pack_subrecord('IDLT', struct.pack('<f', timer))
            + pack_subrecord('IDLA', struct.pack(f'<{len(idles)}I', *idles)))


def pack_package(fid: int, rec: dict, vanilla: bytes, first_input: bytes, conditions: bytes,
                 vmad: bytes = b'', values: 'dict | None' = None, inputs: 'dict | None' = None,
                 override: int = NO_OVERRIDE, idles: tuple = (0, 0, 0), idle_list: bytes = b'', style: int = 0) -> bytes:
    """A copy of vanilla instance `vanilla` for FNV package `rec`: its EditorID, `vmad`, schedule, conditions and
    `idle_list` (for vanilla's) after PSDT, the first PLDT/PTDA from `first_input`, later ones from `inputs` (by
    ordinal; vanilla bytes past each kept), CNAMs (by slot) from `values`, shared PKDT flags (_pkdt), interrupt
    `override` (none in an NPC's list: a combat one hangs the load), event `idles` and combat `style` (0 none).
    See: docs/fork/fo4_pipeline.md#packages
    """
    fields, out = {b'EDID': f'FNV_{rec["EditorID"]}'.encode() + b'\0', b'PSDT': schedule(rec)}, b''
    values, slot, inputs, ordinal = values or {}, 0, {**(inputs or {}), 0: first_input}, 0
    for tag, data in subrecords(with_event_idles(vanilla, idles)):
        if tag == b'PKDT':
            data = _pkdt(rec, data, override)
        elif tag in (b'PLDT', b'PTDA'):
            payload, ordinal = inputs.get(ordinal, b''), ordinal + 1
            data = payload + data[len(payload):]
        elif tag == b'CNAM':
            data, slot = values.get(slot, data), slot + 1
        if tag == b'PKCU' and style:
            out += pack_subrecord('CNAM', struct.pack('<I', style))
        if tag not in DROPPED and not (idle_list and tag in IDLE_LIST):
            after = {b'PSDT': conditions + idle_list, b'EDID': vmad}.get(tag, b'')
            out += pack_subrecord(tag.decode(), fields.get(tag, data)) + after
    return pack_fo4_record('PACK', fid, 0, out)
