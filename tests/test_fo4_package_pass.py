"""The package pass (closing-drift G2): looting Finds, flee by way of a location, a seat at the location, a
creature's own packages naming it, package flags and combat styles, and script UseWeapon calls.

See: docs/fork/fo4_plan_closing_drift.md#g2
"""

import itertools
import struct
from collections import Counter
from types import SimpleNamespace

from fo4_import.spike import acquire as AQ
from fo4_import.spike import cell as C
from fo4_import.spike import creatures as CRE
from fo4_import.spike import npcs as NP
from fo4_import.spike import package_fallback as FB
from fo4_import.spike import packages as PK
from fo4_import.spike import script_use_weapon as UW
from script_convert import package_end_idles as EI
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_subrecord


def _procedures(body: bytes) -> list:
    """[(procedure name, Success Completes, PKC2 input indexes)] of an authored package body, in tree order."""
    subs = list(subrecords(body))
    return [(subs[i + 2][1].rstrip(b'\0').decode(), struct.unpack('<I', subs[i + 3][1])[0],
             [d[0] for _, d in itertools.takewhile(lambda s: s[0] == b'PKC2', subs[i + 4:])])
            for i, (t, d) in enumerate(subs) if t == b'ANAM' and d == b'Procedure\0']


def _bare_packages(**kw) -> PK.Packages:
    """A Packages with no index but `kw`'s attributes, and none of the find targets placed."""
    packages = PK.Packages.__new__(PK.Packages)
    packages.furniture, packages.activated, packages.carried, packages.bases = set(), set(), set(), {}
    packages.builder = SimpleNamespace(items=SimpleNamespace(records={}, item=lambda fid: None))
    packages.__dict__.update(kw)
    return packages


def test_a_find_of_containers_or_flora_activates_what_it_finds():
    """A prospector's Find of containers (FNV 5) and a bighorner's of flora (10) are a FindActivate near their
    place selecting FO4's Containers (4) and Flora (9), their count how many to activate; its Activate takes the
    Find's list and completes the package.
    See: docs/fork/fo4_pipeline.md#find-activate
    """
    loot = {'PKDT.Type': PK.FNV_FIND, 'PTDT.Type': '2', 'PTDT.Target': '5', 'PTDT.Count': '5', 'PLDT.Type': '2',
            'PLDT.Radius': '4000'}
    assert _bare_packages()._find(loot, {}) == (PK.FIND_ACTIVATE, struct.pack('<iIi', 2, 0, 4000))
    assert AQ.activated_selector(loot) == struct.pack('<iIi', 2, 4, 0)
    assert AQ.activated_selector({**loot, 'PTDT.Target': '10'}) == struct.pack('<iIi', 2, 9, 0)
    assert AQ.activate_values(loot) == {AQ.COUNT_SLOT: struct.pack('<i', 5)}
    procs = _procedures(AQ.find_activate())
    assert procs[0] == ('Find', 0, [0, 1, 2, 5, 5]) and procs[-1] == ('Activate', 1, [2, 3])


def test_a_flee_from_a_target_by_way_of_a_location_flees_to_it_first():
    """VMS49ChaseePackage flees Stacey's chaser by way of her editor location: a FleeVia there, the chaser its
    second input and the PTDT count its Distance to Flee; one Flee procedure gets both, as vanilla's two flees do.
    See: docs/fork/fo4_pipeline.md#flee-via
    """
    rec = {'PKDT.Type': PK.FNV_FLEE, 'PLDT.Type': '3', 'PLDT.Radius': '2048', 'PTDT.Type': '0',
           'PTDT.Target': '0014EB3A', 'PTDT.Count': '256'}
    forms = {0x14EB3A: 0x0214EB3A}
    assert _bare_packages()._flee(rec, forms) == (PK.FLEE_VIA, struct.pack('<iIi', 3, 0, 2048),
                                                  struct.pack('<f', 256.0))
    assert PK._fled(rec, forms) == struct.pack('<iIi', 0, 0x0214EB3A, 0)
    assert _bare_packages()._flee(rec, {}) == 'target not built'
    assert _procedures(AQ.flee_via()) == [('Flee', 0, [1, 0, 5, 3, 3, 2, 5, 4, 4, 4, 255])]


def test_packages_get_the_masters_references_the_build_does_not_cover(monkeypatch):
    """Rosa leaves for a Rivet City cell Broken Steel does not touch: its references come from Fallout3.esm's build.
    See: docs/fork/fo4_pipeline.md#master-seats
    """
    own, deck = ({'Signature': 'REFR', 'FormID': fid} for fid in ('02000800', '0006A13D'))
    actor = {'Signature': 'ACHR', 'FormID': '00029E3D'}
    monkeypatch.setattr(C, '_master_held', lambda builder, export_dir: [(deck, 1), (actor, 2), (own, 3)])
    assert C._other_master_refs(None, None, [own]) == [deck]


def test_a_use_item_at_aimed_at_an_actor_sits_in_its_seat_location():
    """VMS21CachinoSalSit uses Big Sal at a chair: Cachino sits in the chair, as a Travel to a seat does; a target
    that is no seat with a location that is none stays left out.
    See: docs/fork/fo4_pipeline.md#seat-location
    """
    packages = _bare_packages(furniture={0x117D9B})
    rec = {'PKDT.Type': '8', 'PTDT.Type': '0', 'PTDT.Target': '000E686E', 'PLDT.Type': '0',
           'PLDT.Location': '00117D9B'}
    forms = {0xE686E: 0x020E686E, 0x117D9B: 0x02117D9B}
    assert packages._aimed(rec, 'Sit', forms) == ('Sit', struct.pack('<iIi', 0, 0x02117D9B, 0))
    assert packages._aimed({**rec, 'PLDT.Location': '000E686E'}, 'Sit', forms) == 'target not a seat'


def test_a_use_item_at_with_no_seat_sits_at_its_location_or_activates_its_door():
    """General Chase's briefing package aims at object type NONE from the battle map: a Sit there. Sally's run aims
    at a teleporter door with a marker as location: an Activate of it.
    See: docs/fork/fo4_pipeline.md#seat-location
    """
    packages = _bare_packages(furniture={0x10089FC})
    packages.activated = {0x1007FF2}
    forms = {0x10089FC: 0x020089FC, 0x1007FF2: 0x02007FF2, 0x1008009: 0x02008009}
    chase = {'PKDT.Type': '8', 'PTDT.Type': '2', 'PTDT.Target': '0', 'PLDT.Type': '0', 'PLDT.Location': '010089FC'}
    assert packages._aimed(chase, 'Sit', forms) == ('Sit', struct.pack('<iIi', 0, 0x020089FC, 0))
    sally = {'PKDT.Type': '8', 'PTDT.Type': '0', 'PTDT.Target': '01007FF2', 'PLDT.Type': '0', 'PLDT.Location': '01008009'}
    assert packages._aimed(sally, 'Sit', forms) == ('Activate', struct.pack('<iIi', 0, 0x02007FF2, 0))


def test_a_creatures_own_packages_can_name_it():
    """Fisto's packages test GetIsID VFSFisto: the creature's FormID is reserved before its packages convert, so
    the test sees it built; its base is then written on that id."""
    seen = []
    creatures = SimpleNamespace(records={0x11E4C2: {}}, converts=lambda fnv: True, reserved=lambda fnv: 0x2BC827,
                                source=lambda rec, flag: rec, base=lambda fnv, packages: 0x2BC827)
    npcs = NP.Npcs.__new__(NP.Npcs)
    npcs.made, npcs.lists, npcs.creatures, npcs.form_map = {}, {}, creatures, {}
    npcs.builder = SimpleNamespace(packages=SimpleNamespace(for_npc=lambda rec, fm: seen.append(dict(npcs.made)) or []))
    assert npcs._creature(0x11E4C2) == 0x2BC827 and seen == [{0x11E4C2: 0x2BC827}]


def test_fnv_flags_fo4_names_otherwise_are_renamed():
    """No Idle Anims is Request Block Idles, Pretend In Combat Weapon Drawn; No Warn/Attack Behavior clears the
    Aggro Radius interrupt, from FNV's own behavior flags or the vanilla instance's.
    See: docs/fork/fo4_pipeline.md#package-flags
    """
    vanilla = struct.pack('<I4BHH', 0, 18, 0, 0, 0, 0xFFFF, 0)
    flags = PK._pkdt({'PKDT.Flags': str(0x1000000 | 0x2000000 | PK.NO_WARN_ATTACK)}, vanilla, 0)
    assert struct.unpack_from('<I', flags)[0] == 0x100 | 0x800000
    assert struct.unpack_from('<H', flags, PK.INTERRUPT_FLAGS)[0] == 0xFFFF & ~PK.AGGRO_RADIUS
    own = PK._pkdt({'PKDT.Flags': str(PK.OWN_BEHAVIOR | PK.NO_WARN_ATTACK), 'PKDT.BehaviorFlags': '255'}, vanilla, 0)
    assert struct.unpack_from('<H', own, PK.INTERRUPT_FLAGS)[0] & PK.AGGRO_RADIUS == 0


def test_a_package_keeps_its_own_combat_style_before_pkcu():
    """FNV PACK CNAM (exported CNAM.CombatStyle) becomes the copy's CNAM ahead of PKCU, as Fallout4.esm orders it;
    none without one.
    See: docs/fork/fo4_pipeline.md#package-styles
    """
    vanilla = (pack_subrecord('EDID', b'V\0') + pack_subrecord('PKDT', bytes(12)) + pack_subrecord('PSDT', bytes(12))
               + pack_subrecord('PKCU', bytes(12)) + pack_subrecord('CNAM', b'\1'))
    rec = {'EditorID': 'Ambush'}
    tags = [(t, d) for t, d in subrecords(PK.pack_package(0x10, rec, vanilla, b'', b'', style=0x0200ABCD)[24:])]
    at = [t for t, _ in tags].index(b'PKCU')
    assert tags[at - 1] == (b'CNAM', struct.pack('<I', 0x0200ABCD)) and tags[at + 1] == (b'CNAM', b'\1')
    assert b'CNAM' not in [t for t, _ in subrecords(PK.pack_package(0x10, rec, vanilla, b'', b'')[24:])][:3]
    styles = SimpleNamespace(records={0x3A371: {}}, of=lambda fnv: 0x0203A371)
    packages = _bare_packages(builder=SimpleNamespace(combat_styles=styles))
    assert packages._style({'CNAM.CombatStyle': '0003A371'}) == 0x0203A371 and packages._style({}) == 0


def test_a_script_use_weapon_call_is_one_package_shooting_the_linked_target():
    """Duke's `useWeapon weapNVServiceRifle DukeShootStairsREF <trap> 4 1 1 0 0` is one Use Weapon package at the
    stairs, the converted rifle, 4 single shots, crouch and hold, not always hit, the target the helper keyword's
    linked ref; made once, its OnEnd F3NV_UseWeaponPackage, and listed among the script packages.
    See: docs/fork/fo4_pipeline.md#script-use-weapon
    """
    added = []
    slots = {name: i for i, name in enumerate(('Always Hit?', 'Volley Fire?', 'Crouch Reload?', 'Do No Damage?',
                                                'Hold When Blocked?', 'Volleys To Fire', 'Volley Shots Min',
                                                'Volley Shots Max'))}
    body = (pack_subrecord('EDID', b'V\0') + pack_subrecord('PKDT', bytes(12)) + pack_subrecord('PSDT', bytes(12))
            + pack_subrecord('PKCU', bytes(12)) + pack_subrecord('PLDT', bytes(16))
            + b''.join(pack_subrecord('PTDA', bytes(12)) for _ in range(2))
            + b''.join(pack_subrecord('CNAM', bytes(4)) for _ in slots))
    builder = SimpleNamespace(writer=SimpleNamespace(derive_formid=lambda site, key: 0x0A00F00D, own_index=0x0A,
                                                     add_record=lambda sig, data: added.append(data)),
                              scripts=SimpleNamespace(helper_index=1, used=[]), counts=Counter(),
                              items=SimpleNamespace(by_name={'weapNVServiceRifle': 0x0200BEEF}.get, gear={}))
    packages = _bare_packages(builder=builder, calls={}, guns={}, vanilla={'UseWeapon': body},
                              slots={'UseWeapon': slots}, packs={}, scripted=set(), made={})
    prop = 'TES4UseWeapon_weapNVServiceRifle__DukeShootStairsREF__4__1__1__0__0'
    named = {'DukeShootStairsREF': 0x0201AAAA}.get
    assert UW.use_weapon_package(packages, prop, named) == UW.use_weapon_package(packages, prop, named) == 0x0A00F00D
    assert len(added) == 1 and builder.scripts.used == [UW.SCRIPT]
    subs = list(subrecords(added[0][24:]))
    assert [d for t, d in subs if t == b'PLDT'][0][:12] == struct.pack('<iIi', PK.NEAR_REFERENCE, 0x0201AAAA, 0)
    assert [d for t, d in subs if t == b'PTDA'] == [struct.pack('<iIi', PK.TARGET_OBJECT, 0x0200BEEF, 0),
                                                    struct.pack('<iIi', PK.TARGET_LINKED, 0x01000C06, 0)]
    values = [d for t, d in subs if t == b'CNAM']
    assert values[slots['Volleys To Fire']] == struct.pack('<i', 4) and values[slots['Volley Fire?']] == b'\0'
    assert [values[slots[n]] for n in ('Crouch Reload?', 'Hold When Blocked?', 'Always Hit?')] == [b'\1', b'\1', b'\0']
    assert packages.scripted_made() == [(prop, 0x0A00F00D)] and not packages.guns
    builder.items.gear, packages.calls = {0x1234: 0x0200BEEF}, {}
    assert UW.use_weapon_package(packages, prop, named) == 0x0A00F00D and packages.guns == {0x0A00F00D: 0x0200BEEF}


def _combat_packages() -> tuple:
    """(Packages whose writer hashes nothing: ids count up from 0x900, the records it adds)."""
    added = []
    ids = itertools.count(0x900)
    writer = SimpleNamespace(add_record=lambda sig, data: added.append((sig, data)),
                             derive_formid=lambda site, key: next(ids))
    packages = _bare_packages(combat={}, combat_lists={}, topics={}, slots={'Patrol': {'Repeatable?': 1}}, vanilla={
        name: pack_subrecord('EDID', b'V\0') + pack_subrecord('PKDT', bytes(12)) + pack_subrecord('PKCU', name.encode())
        for name in ('HoldPosition', 'Patrol', 'UseWeapon')})
    packages.builder = SimpleNamespace(writer=writer, counts=Counter())
    return packages, added


def test_only_a_cowards_patrol_is_kept_through_combat():
    """A Patrol flagged Continue During Combat gets a Patrol copy with the Combat override, on the list of a Cowardly
    actor only (an FO4 override Patrol does not fight); a Guard's hold is on both lists, each ending in
    DefaultCombatMasterPackage; a Use Weapon gets none, as FNV ignores the flag there.
    See: docs/fork/fo4_pipeline.md#combat-patrol
    """
    packages, added = _combat_packages()
    flags = {'EditorID': 'P', 'PKDT.Flags': str(PK.CONTINUE_DURING_COMBAT)}
    packages.packs = {'10': {**flags, 'PKDT.Type': '13'}, '11': {**flags, 'PKDT.Type': '14'},
                      '12': {**flags, 'PKDT.Type': PK.FNV_USE_WEAPON}}
    for fnv, rec in packages.packs.items():
        packages._held(fnv, rec, b'', b'', b'', 0)
    assert packages.combat == {'10': 0x900, '11': 0x901}
    assert [dict(subrecords(d[24:]))[b'PKCU'] for _, d in added] == [b'Patrol', b'HoldPosition']
    assert all(dict(subrecords(d[24:]))[b'PKDT'][5] == PK.COMBAT_OVERRIDE for _, d in added)
    actor = {'FormID': '00000020', 'EditorID': 'A', 'AIPackageCount': '3',
             **{f'AIPackage[{i}]': fnv for i, fnv in enumerate(packages.packs)}}
    lists = [packages.combat_list(actor, ai) for ai in ({'AIDT.Confidence': '0'}, {'AIDT.Confidence': '4'}, None)]
    assert lists == [0x902, 0x903, 0x903]
    assert [[struct.unpack('<I', v)[0] for t, v in subrecords(d[24:]) if t == b'LNAM'] for _, d in added[2:]] == [
        [0x900, 0x901, PK.COMBAT_MASTER], [0x901, PK.COMBAT_MASTER]]


def test_an_override_list_goes_before_an_actors_perks_and_none_is_written_without_one():
    """combat_edit puts ECOR before PRPS as vanilla orders it, in place of a stand-in's; no held package, no edit."""
    packages, _ = _combat_packages()
    packages.packs, packages.combat = {'11': {'PKDT.Type': '14'}}, {'11': 0x901}
    actor = {'FormID': '00000020', 'EditorID': 'A', 'AIPackageCount': '1', 'AIPackage[0]': '11'}
    body = pack_subrecord('ECOR', bytes(4)) + pack_subrecord('RNAM', bytes(4)) + pack_subrecord('PRPS', bytes(8))
    out = list(subrecords(packages.combat_edit(actor, None)(body)))
    assert [t for t, _ in out] == [b'RNAM', b'ECOR', b'PRPS'] and out[1][1] == struct.pack('<I', 0x900)
    assert packages.combat_edit({}, None) is None


def test_a_creature_gets_its_packages_and_override_list():
    """A plain creature's edit lists its FO4 packages and the list its package source's held packages make, with its
    own AI data; the sized copy a template's Traits slot names (SANDBOX) gets no list."""
    asked = []
    creatures = CRE.Creatures.__new__(CRE.Creatures)
    creatures.records = {}
    creatures.builder = SimpleNamespace(packages=SimpleNamespace(
        combat_edit=lambda rec, ai: asked.append((rec, ai)) or (lambda subs: subs + pack_subrecord('ECOR', bytes(4))),
        fallback_edit=lambda rec, made: None))
    rec = {'FormID': '00000030', 'AIDT.Confidence': '0'}
    body = pack_subrecord('AIDT', bytes(4))
    tags = [t for t, _ in subrecords(creatures._packages(rec, [0x10])(body))]
    assert tags == [b'AIDT', b'PKID', b'ECOR'] and asked == [(rec, rec)]
    assert [t for t, _ in subrecords(creatures._packages(rec, [CRE.SANDBOX])(body))] == [b'AIDT', b'PKID']


def test_an_actor_whose_packages_can_all_fail_keeps_the_last_one():
    """Its DPLT is FO4's list with the last package a copy valid only while none of the actor's packages runs; an
    actor with a package nothing rules out keeps the stand-in's list.
    See: docs/fork/fo4_pipeline.md#package-fallback
    """
    packages, added = _combat_packages()
    packages.fallbacks = FB.Fallbacks(packages.builder)
    master = pack_subrecord('EDID', b'D\0') + pack_subrecord('PSDT', bytes(12)) + pack_subrecord('PKCU', bytes(12))
    packages.fallbacks.vanilla = [0x66513], master
    packages.packs = {'10': {'PKDT.Type': '12', 'PSDT.Time': '8'}, '11': {'PKDT.Type': '12', 'PSDT.Time': '-1'},
                      '12': {'PKDT.Type': '6', 'ConditionCount': '1'}}
    packages.made = {'10': 0x10, '11': 0, '12': 0x12}
    actor = {'FormID': '00000020', 'EditorID': 'A', 'AIPackageCount': '3',
             'AIPackage[0]': '10', 'AIPackage[1]': '11', 'AIPackage[2]': '12'}
    body = pack_subrecord('DPLT', bytes(4)) + pack_subrecord('DOFT', bytes(4)) + pack_subrecord('QNAM', bytes(4))
    out = list(subrecords(packages.fallback_edit(actor, [0x10, 0x12])(body)))
    assert out[:2] == [(b'DOFT', bytes(4)), (b'DPLT', struct.pack('<I', 0x901))]
    (_, pack), (_, flst) = added
    tests = [struct.unpack('<B3xfH2xI', d[:16]) for t, d in subrecords(pack[24:]) if t == b'CTDA']
    assert tests == [(0, 0.0, 161, 0x10), (0, 0.0, 161, 0x12)]
    assert [t for t, _ in subrecords(pack[24:])] == [b'EDID', b'PSDT', b'CTDA', b'CTDA', b'PKCU']
    assert [struct.unpack('<I', d)[0] for t, d in subrecords(flst[24:]) if t == b'LNAM'] == [0x66513, 0x900]
    packages.fallback_edit(actor, [0x10, 0x12])
    packages.made['11'] = 0x11
    assert len(added) == 2 and packages.fallback_edit(actor, [0x10, 0x11, 0x12]) is None
    assert packages.fallback_edit(actor, []) is None


def test_a_patrol_walked_once_does_not_repeat():
    """FNV PKPT is FO4 Repeatable?; without one it repeats, as vanilla does."""
    packages = _bare_packages(slots={'Patrol': {'Repeatable?': 1}})
    asked = ({'PKPT.Repeatable': '0'}, {'PKPT.Repeatable': '1'}, {})
    assert [packages._values(rec, 'Patrol') for rec in asked] == [{1: b'\0'}, {1: b'\1'}, {1: b'\1'}]


def test_what_rules_a_package_out():
    """A schedule, a condition, Once Per Day, a greeting or a linked reference does; a bare sandbox never fails."""
    assert PK.always_valid({'PKDT.Type': '12', 'PSDT.Time': '-1', 'PSDT.Date': '0', 'PKDT.Flags': '4'})
    for gate in ({'PSDT.Time': '8'}, {'PSDT.Month': '3'}, {'PSDT.Date': '1'}, {'ConditionCount': '1'},
                 {'PKDT.Flags': '1024'}, {'PKDT.Type': PK.FNV_DIALOGUE}, {'PLDT.Type': PK.NEAR_LINKED}):
        assert not PK.always_valid({'PKDT.Type': '12', **gate})


def test_must_reach_location_holds_a_travel_and_an_hour_without_a_length_lasts_one():
    """FO4 ignores Must Reach Location: a Travel without a duration gets Must Complete, one with a window (or a
    chat) does not. Continue If PC Near is copied. A set hour with duration 0 gets FNV's one hour.
    See: docs/fork/fo4_pipeline.md#package-holds
    """
    vanilla = struct.pack('<I4BHH', 0, 18, 0, 0, 0, 0, 0)
    rec = {'PKDT.Type': PK.FNV_TRAVEL, 'PKDT.Flags': str(EI.MUST_REACH | 0x200)}
    flags = [struct.unpack_from('<I', PK._pkdt(PK.held_on_the_way({**rec, **more}), vanilla, 0))[0]
             for more in ({}, {'PSDT.Duration': '2'}, {'PKDT.Type': PK.FNV_DIALOGUE})]
    assert flags == [PK.MUST_COMPLETE | 0x200, 0x200, 0x200]
    assert [PK.minutes({'PSDT.Time': t, 'PSDT.Duration': d}) for t, d in (('23', '0'), ('-1', '0'), ('8', '2'))] == [
        60, 0, 120]


def test_door_inputs_follow_the_source_packages_own_lock_flags():
    """An Eat or Sandbox unlocks on arrival only with Unlock At Location (0x100); Unlock At Start (0x40) stays a PKDT
    flag. A Sleep locks with any Lock flag (0x8, 0x10, 0x20); no flag, no lock. Other templates get no door input.
    See: docs/reference/fallout_ownership_doors.md#package-door-inputs
    """
    packages = _bare_packages(slots={'Eat': {'Unlock on Arrival?': 0}, 'Sandbox': {'Unlock on Arrival?': 0},
                                     'Sleep': {'Lock Doors?': 0, 'Warn Before Locking?': 1}})
    eat = {'PKDT.Type': PK.FNV_EAT, 'PKDT.Flags': '1'}
    assert packages._values(eat, 'Eat') == {0: b'\0'}
    assert packages._values({**eat, 'PKDT.Flags': str(0x100)}, 'Eat') == {0: b'\1'}
    assert packages._values({**eat, 'PKDT.Flags': str(0x40)}, 'Eat') == {0: b'\0'}
    assert struct.unpack_from('<I', PK._pkdt({'PKDT.Flags': str(0x40)}, bytes(12), 0))[0] == 0x40
    sandbox = {'PKDT.Type': '12', 'PKDT.Flags': str(0x100 | 0x8)}
    assert packages._values(sandbox, 'Sandbox') == {0: b'\1'}
    sleep = {'PKDT.Type': PK.FNV_SLEEP, 'PKDT.Flags': '0'}
    assert packages._values(sleep, 'Sleep') == {0: b'\0'}
    assert [packages._values({**sleep, 'PKDT.Flags': str(bit)}, 'Sleep') for bit in (0x8, 0x10, 0x20)] == [{0: b'\1'}] * 3
    assert packages._values({**sleep, 'PKDT.Flags': str(0x100 | 0x80)}, 'Sleep') == {0: b'\0'}
    assert packages._values({**eat, 'PKDT.Flags': str(0x100)}, 'Travel') == {}


def test_a_package_near_the_linked_reference_needs_one():
    """FNV skips a package placed near a linked reference the actor lacks (VCG02's geckos' DefaultPatrolCasual)."""
    test = PK.linked_test({'PKDT.Type': '13', 'PLDT.Type': PK.NEAR_LINKED})
    op, value, func, p1 = struct.unpack('<B3xfH2xI', dict(subrecords(test))[b'CTDA'][:16])
    assert (op, value, func, p1) == (0, 1.0, PK.HAS_LINKED_REF, 0)
    assert PK.linked_test({'PKDT.Type': '12', 'PLDT.Type': PK.NEAR_LOCATION}) == b''
