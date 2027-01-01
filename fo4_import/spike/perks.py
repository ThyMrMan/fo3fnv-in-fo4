"""FNV perks as FO4 PERK records, for the cell spike.

Each FNV perk keeps its FormID, name, description, level and requirements (its
conditions). A perk of several ranks becomes FO4's chain of one record per
rank (NNAM), as vanilla's QuickHands01/02; FNV applies only the current rank's
effects (Swift Learner x1.1, x1.2, x1.3), so an earlier rank's effects are off
once the next rank is held. An entry point maps by meaning (ENTRY_POINTS),
keeping FNV's function, value and condition tabs, or carries the vanilla perk
effect doing the same (VANILLA_EFFECTS); an ability becomes an FO4 ability of
constant effects; a quest stage stays one. What cannot convert is counted.

See: docs/fork/fo4_perks.md#records
"""

import re
import struct
from pathlib import Path

from fo4_import.base.vmad import terminal_fragments
from fo4_import.base.writer import pack_fo4_record
from fo4_import.nif.convert_static import fo4_texture
from fo4_import.helpers_plugin import actor_value_form
from fo4_import.pipeline.export_index import export_records, source_game
from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike.combat_styles import fnv_settings
from fo4_import.spike.consumable_effects import (
    AV_AT, CONSTANT, DELIVERY, DETRIMENTAL, HIDDEN, RECOVER, Effects, effect_pair, fo4_magnitude)
from fo4_import.spike.gun_spread import HIP, RUNNING, WALKING
from fo4_import.spike.healing_skills import RECOVERED_HEALTH, item_healing
from fo4_import.spike.say_topics import conditions_of
from fo4_import.spike.script import PERK, QUEST, prefix, record_name
from fo4_import.spike import perk_specials
from fo4_import.spike import unarmed_moves
from fo4_import.spike.teammates import Teammates, companion_gate
from fo4_import.spike.weapon_skills import SPREAD_TABS, not_fixed
from fo4_import.spike.weapon_speeds import AGILITY, SPEED_VALUES, agility_speed, special_pairs
from fo4_import.spike.weapon_stats import ADD_DT, ATTACK_SPEED, ATTACKER_WEAPON_TAB, owner_tabs, split, tests_attacker
from script_convert.perk_fragments import activate_effects, fragment_name
from record_convert.base.plugin_reader import subrecords, walk
from record_convert.base.writer import pack_string_subrecord, pack_subrecord
from record_convert.character_data_falloutnv import game_of

#: FNV's move spread divisor (Run 'n Gun) and FO4's cone of fire multiplier, which it becomes (_moving).
MOVE_SPREAD, CONE_OF_FIRE = 54, 134
#: FO4's Activate entry point, and EPFT of an activate choice (spell, label, flags) and of a leveled list.
FO4_ACTIVATE, CHOICE_PARAM, LEVELED_PARAM = 14, 4, 3
#: FO4's Mod Incoming Battery Damage, which F3NV's FalloutDamage reads for a DT bonus on attackers (#dt-attacker).
AGAINST_ATTACKER = 118
#: FNV entry point -> the FO4 entry point of the same meaning (fo4_perks.md#census).
ENTRY_POINTS = {0: 35, 1: 1, 2: 2, 4: 3, 6: 4, 8: 123, 9: 22, 11: 5, 12: 6, 17: 8, 21: 9, 23: 11, 25: 13,
                27: FO4_ACTIVATE, 31: 15, 32: 16, 34: 134, 36: 17, 40: 79, MOVE_SPREAD: CONE_OF_FIRE, 58: 37, 59: 103,
                72: 100, ADD_DT: AGAINST_ATTACKER}
#: FNV's Weapon Strength Req (Weapon Handling), which requirement_spread reads (strength_help).
STRENGTH_REQ = 53
#: FNV entry points other parts of the build stand for, or that do nothing in FNV (fo4_perks.md#elsewhere): not counted.
ELSEWHERE = frozenset({3, 41, 47, 48, STRENGTH_REQ, 57, 64, 68})
#: FO4's Mod Ricochet Damage, which F3NV's FalloutDamage reads for FNV's multipliers after DT (fo4_pipeline.md).
AFTER_THRESHOLD = 45
#: Tab counts of FO4 entry points, read in Fallout4.exe, for when no Fallout4.esm perk shows one (fo4_perks.md#activate).
ENGINE_TABS = {9: 2, 17: 3, AFTER_THRESHOLD: 3}
#: FNV's Calculate Weapon Damage, which also writes a copy on AFTER_THRESHOLD for FNV's armor step.
CALCULATE_DAMAGE = 0
#: FNV entry point -> its item tab, which FO4's counterpart gives the vendor (Mod Buy Prices: owner, vendor).
VENDOR_TABS = {17: 1}
#: FNV DT perks on the attacker (58), whose function 1 is Subtract Value; FO4 Add Value; FNV Subtract Value.
IGNORED_DT, ADD_VALUE, SUBTRACT_VALUE = 58, 2, 1
#: The helper actor value Enhanced Sensors (entry 69) sets, which F3NV's V.A.T.S. rule reads (fallout_vats.md).
SEES_CLOAKED = 'VatsSeesCloaked'
#: FNV entry point on a stat -> (FO4 actor value, name or FormID; FO4 units per 1.0 of an FNV multiplier).
STAT_ENTRIES = {26: (0x2E9, -100.0), 39: (0x2D8, 6.0), 42: ('SpeedMult', 100.0),
                44: (0x2E9, -100.0), 43: ('WeaponSpeedMult', 1.0), 51: ('FastTravelOverEncumbered', 1.0),
                56: ('DamageThreshold', 1.0), 10: ('SkillPointsBonus', 1.0), 22: ('CarryWeight', 1.0),
                69: (SEES_CLOAKED, 1.0), **{entry: (value, 1.0) for entry, value in SPEED_VALUES.items()}}
#: Stat entries whose FNV function is Set Value (Long Haul, Enhanced Sensors); only Add Value (Educated, Hoarder).
SET_STATS, ADD_STATS = frozenset({51, 69}), frozenset({10, 22})
#: FNV entry point -> (Fallout4.esm perk, its entry point) whose effect does the same in FO4.
VANILLA_EFFECTS = {20: ('Hacker04', 127), 29: ('IronFist05', 155), 33: ('ConcentratedFire01', 109),
                   35: ('GrimReaperSprint01', 107)}
#: FO4 PRKE effect types, by the FNV export's names.
QUEST_STAGE, ABILITY, ENTRY_POINT = 0, 1, 2
EFFECT_TYPES = {'QuestStage': QUEST_STAGE, 'Ability': ABILITY, 'EntryPoint': ENTRY_POINT}
#: FNV's quest stage effect: the stage is the low byte, 0xCD fill above it (Scrounger 0xCD46: Generic's stage 70).
STAGE_MASK = 0xFF
#: FNV entry point parameter types FO4 reads alike (EPFT): none, a float, two floats, a leveled list, a choice.
VALUE_TYPES = (0, 1, 2, LEVELED_PARAM, CHOICE_PARAM)
#: Condition tabs of an entry point vanilla never uses: the perk owner's, which every one has.
OWNER_TABS = 1
#: Fallout4.esm's ability lending SPIT and ETYP; constant effects copied where vanilla lacks one (TEMPLATES).
SPELL_TEMPLATE, RAISE, LOWER, RESTORE = 'AbPerkQuickHands', 'AbFortifyStrength', 'AbReduceCarryWeight', 'abRestoreHealth'
#: The copied template by (lowers, recovers): raise, lower, and restore (raise per second, without Recover).
TEMPLATES = {(False, True): RAISE, (True, True): LOWER, (False, False): RESTORE}
#: Fallout4.esm's constant value effects by EditorID prefix (any case).
CONSTANT_PREFIXES = ('abfortify', 'abreduce', 'abrestore')
#: Fallout4.esm's attack spell shape and touch effects (lowers; lowers and recovers), read for attack_spells.
ATTACK_TEMPLATES = ('PoisonRadscorpion', 'crPoisonEffect', 'StingwingPoisonEffectNPC')
#: FNV effect -> Fallout4.esm constant effect of the same archetype (Chameleon: vanilla's NPC cloak ability's).
CONSTANT_EFFECTS = {'StealthBoyInvis': 'AssaultronStealthEFFECT'}
#: FNV spell type Ability.
ABILITY_TYPE = 4
#: FNV condition tab captions whose subject is an item, not an actor (xEdit wbPERKCondition).
ITEM_CAPTIONS = frozenset({'Item', 'Weapon', 'Attacker Weapon'})
#: Perk DATA: trait, level, ranks, playable, hidden.
PERK_DATA = '<5B'
#: FO4 entry points gating the minigames' tiers (Set Player Gate Lockpick, Hacking) and the FNV skill each follows.
SKILL_GATES = ((62, 'Lockpick'), (98, 'Science'))
#: Skill opening FO4's Advanced, Expert and Master tiers: FNV's lock and terminal levels 50, 75 and 100.
GATE_SKILLS = (50.0, 75.0, 100.0)
#: The gate entries' count: the first entry id free for the perk's other entries.
GATE_ENTRIES = len(SKILL_GATES) * len(GATE_SKILLS)
#: Entry point function Set Value, its float parameter type (EPFT), and CTDA's greater-or-equal.
SET_VALUE, FLOAT_PARAM, AT_LEAST = 1, 1, 0x60
#: The critical chance entry point (FNV's and FO4's) and the Multiply Value function (folded by spike.criticals).
CRIT_CHANCE, MULTIPLY = 1, 3
#: The skill gates perk: its EditorID and FormID key, and DATA (no trait or level, one rank, unplayable, hidden).
GATES_EDID, GATES_KEY, GATES_DATA = 'FNV_SkillGates', 'PERK skill gates', struct.pack(PERK_DATA, 0, 0, 1, 0, 1)
#: The actor value a held marker's effect names, at magnitude 0 (it changes nothing).
MARKER_AV = 'Strength'


class Perks:
    """The build's FO4 perks: `ids` hands out each FNV perk's rank records, `write` writes them all."""

    #: Whether damage perks also go on AFTER_THRESHOLD: FNV's armor step applies them after DT, Fallout 3's before.
    after_threshold = False
    #: The reload and equip speed at Agility 1 and what each point above adds (weapon_speeds.agility_speed).
    agility = (1.0, 0.0)

    def __init__(self, builder, export_dir: Path, helper_index: int):
        """Perks of `export_dir`'s PERK records, drawing on Fallout4.esm's abilities and perks."""
        self.builder, self.helper_index = builder, helper_index
        self.after_threshold = source_game(export_dir) == 'fnv'
        self.agility = agility_speed(fnv_settings(export_dir), game_of(str(export_dir)))
        self.records = export_records(export_dir, 'PERK')
        self.spells = {int(r['FormID'], 16): r for r in export_records(export_dir, 'SPEL')}
        self.spell_names = {fid: r.get('EditorID', '') for fid, r in self.spells.items()}
        self.abilities = {r['EditorID'].lower(): r for r in self.spells.values()
                          if r.get('EditorID') and int(r.get('SPIT.Type', 0) or 0) == ABILITY_TYPE}
        self.fnv_effects = {r['EditorID']: r for r in export_records(export_dir, 'MGEF') if r.get('EditorID')}
        self.ids = {int(r['FormID'], 16): self._rank_ids(r) for r in self.records}
        self.first = {fnv: ids[0] for fnv, ids in self.ids.items()}
        self.constants, self.tabs, self.vanilla, self.written, self.pending = {}, {}, {}, set(), set()
        #: {FNV perk FormID: (marker spell, its effect, the perk's EditorID)} of held_marker.
        self.markers = {}
        #: [(FO4 perk rank, quest, stage, fragment script)] of every converted quest stage effect, for the rules.
        self.stage_effects = []
        #: [(EPFB entry id, fragment function)] of the activate choices the last _effects wrote.
        self.activations = []
        self.quest_names = {int(r['FormID'], 16): r.get('EditorID', '') for r in export_records(export_dir, 'QUST')}
        self._index_vanilla()
        self.effects = Effects(builder, helper_index, self.vanilla)
        self.gates = builder.new_id(GATES_KEY, key=GATES_KEY)
        self.teammates = Teammates(builder, export_dir, self.records)

    def _rank_ids(self, rec: dict) -> list:
        """FO4 FormIDs of an FNV perk's ranks: FNV's own for the first."""
        later = [self.builder.new_id(f'PERK {rec["FormID"]} rank {r + 1}') for r in range(1, _ranks(rec))]
        return [self.builder.fnv_id(rec['FormID'])] + later

    def _index_vanilla(self) -> None:
        """Fallout4.esm's constant effects by (actor value, lowers, recovers), entry points' tab counts, and
        templates."""
        perks = {p for p, _ in VANILLA_EFFECTS.values()}
        for rec, _ in walk(self.builder.fo4, b'MGEF', b'PERK', b'SPEL'):
            subs = subrecords(rec.body)
            edid = dict(subs).get(b'EDID', b'').rstrip(b'\0').decode()
            if rec.sig == b'PERK':
                for block in effect_blocks(subs):
                    self.tabs[block[0][0]] = max(self.tabs.get(block[0][0], 0), block[0][2])
                if edid in perks:
                    self.vanilla[edid] = (rec.form_id, effect_blocks(subs))
            elif edid in (SPELL_TEMPLATE, *TEMPLATES.values(), *CONSTANT_EFFECTS.values(), *ATTACK_TEMPLATES):
                self.vanilla[edid] = (rec.form_id, dict(subs))
            if rec.sig == b'MGEF' and edid.lower().startswith(CONSTANT_PREFIXES):
                data = dict(subs)[b'DATA']
                key = (struct.unpack_from('<I', data, AV_AT)[0], bool(data[0] & DETRIMENTAL), bool(data[0] & RECOVER))
                self.constants.setdefault(key, rec.form_id)

    def trait_records(self) -> list:
        """FNV's playable traits, in record order."""
        return [r for r in self.records if r.get('DATA.Trait') == '1' and r.get('DATA.Playable') == '1']

    def traits(self) -> list:
        """The FO4 perks of trait_records()."""
        return [self.ids[int(r['FormID'], 16)][0] for r in self.trait_records()]

    def offered(self) -> list:
        """FNV perks a level-up offers (playable, shown, no traits), by level, name."""
        out = [r for r in self.records if r.get('DATA.Playable') == '1' and r.get('DATA.Trait') != '1'
               and r.get('DATA.Hidden') != '1']
        return sorted(out, key=lambda r: (int(r.get('DATA.MinLevel', 0) or 0), r.get('FULL', '')))

    def playable(self) -> list:
        """The first-rank FO4 perks of offered(), in its order."""
        return [self.ids[int(r['FormID'], 16)][0] for r in self.offered()]

    def form_map(self) -> dict:
        """{FNV perk FormID: first-rank FO4 perk}, held at any rank."""
        return self.first

    def strength_help(self) -> 'tuple | None':
        """(FO4 perk, points) of the first FNV perk easing weapons' Strength requirements; None without one.
        See: docs/fork/fo4_pipeline.md#requirement-spread
        """
        for rec in self.records:
            for i in range(int(rec.get('EffectCount', 0) or 0)):
                if int(rec.get(f'Effect[{i}].EntryPoint', -1)) == STRENGTH_REQ:
                    points = struct.unpack('<f', bytes.fromhex(rec[f'Effect[{i}].Value']))[0]
                    return self.first[int(rec['FormID'], 16)], points
        return None

    def held_marker(self, fnv: int) -> 'int | None':
        """The hidden effect FNV perk `fnv`'s holder carries, for a "not held" test without HasPerk; None for no
        such perk.
        See: docs/fork/fo4_perks.md#held-marker
        """
        if fnv not in self.first:
            return None
        if fnv not in self.markers:
            edid = next(r['EditorID'] for r in self.records if int(r['FormID'], 16) == fnv)
            effect = self.effects.copy(RAISE, MARKER_AV, 'copy', f'held marker {edid}', f'FNV_{edid}_Held', HIDDEN)
            self.markers[fnv] = (self.builder.new_id(f'SPEL held {edid}', key=f'SPEL held {edid}'), effect, edid)
        return self.markers[fnv][1]

    def _marker(self, fnv: int) -> bytes:
        """The ability effect putting held_marker on FNV perk `fnv`'s holder, its spell written; b'' when unasked."""
        if fnv not in self.markers:
            return b''
        spell, effect, edid = self.markers[fnv]
        self.builder.writer.add_record('SPEL', pack_spell(spell, f'FNV_{edid}_Held', '', self.vanilla[SPELL_TEMPLATE][1],
                                                          effect_pair(effect, 0.0, 0, 0)))
        return pack_effect(ABILITY, struct.pack('<I', spell), {}, [])

    def named(self) -> dict:
        """{FNV perk EditorID: first-rank FO4 perk}, for scripts' Perk properties."""
        return {r['EditorID']: self.ids[int(r['FormID'], 16)][0] for r in self.records if r.get('EditorID')}

    def write(self, form_map: dict, script_vars: dict, gate_extras: bytes = b'', gate_vmad: bytes = b'') -> None:
        """Write every perk's rank records; their conditions see `form_map` and `script_vars` (conditions_of). The
        skill gates perk also carries `gate_extras` (lock_rules' and leveling's, entry ids from GATE_ENTRIES) and
        `gate_vmad` (its Force Lock script's)."""
        self.forms, self.script_vars = form_map, script_vars
        for rec in self.records:
            ids = self.ids[int(rec['FormID'], 16)]
            needs = conditions_of(rec, form_map, script_vars)
            if needs is None:
                self.builder.counts['perk requirements not converted'] += 1
            teammates = self.teammates.perks.get(int(rec['FormID'], 16))
            for rank, fid in enumerate(ids):
                after = ids[rank + 1] if rank + 1 < len(ids) else 0
                edid = f'FNV_{rec["EditorID"]}' + (f'_Rank{rank + 1}' if rank else '')
                effects = b'' if teammates else self._effects(rec, rank, after, edid)
                vmad = b'' if teammates else self._vmad(rec)
                effects += b'' if rank else self._marker(int(rec['FormID'], 16))
                if not teammates:
                    self._stages(rec, rank, fid)
                text = (edid, rec.get('FULL', ''), rec.get('DESC', ''), fo4_icon(rec))
                self.builder.writer.add_record('PERK', pack_perk(fid, text, needs or b'', _data(rec, len(ids), bool(teammates)),
                                                                 after, effects, vmad))
                self.builder.counts['PERK'] += 1
            if teammates:
                self._companion_perk(rec, ids[0], teammates)
        self.builder.writer.add_record('PERK', pack_perk(self.gates, (GATES_EDID, '', ''), b'', GATES_DATA, 0,
                                                         gate_effects(self.helper_index) + gate_extras, gate_vmad))
        for fnv in sorted(self.pending):
            self._ability(fnv, b'', '') or self._empty(fnv)

    def _stages(self, rec: dict, rank: int, fid: int) -> None:
        """Add rank `rank` (FO4 perk `fid`) of FNV perk `rec`'s quest stage effects on a built quest to
        stage_effects.
        See: docs/fork/fo4_pipeline.md#intense-training
        """
        for i in range(int(rec.get('EffectCount', 0) or 0)):
            key = f'Effect[{i}]'
            fnv = int(rec.get(f'{key}.Quest', '0'), 16)
            quest = self.forms.get(fnv)
            if rec.get(f'{key}.Type') == 'QuestStage' and int(rec.get(f'{key}.Rank', 0)) == rank and quest:
                stage = int(rec.get(f'{key}.Stage', 0)) & STAGE_MASK
                self.stage_effects.append((fid, quest, stage, f'{prefix(QUEST)}{self.quest_names.get(fnv, '')}'))

    def ability(self, fnv: int) -> 'int | None':
        """The FO4 ability of FNV spell `fnv` (an actor's), written with the perks (its conditions need their
        form map); a script-effect ability (the glowing one's glow) is ScriptEffects'; None, counted, when no
        effect has an FO4 counterpart or one paralyzes (it would be cast on the actor)."""
        spell = self.spells.get(fnv) or {}
        keys = [f'Effect[{j}]' for j in range(int(spell.get('EffectCount', 0) or 0))]
        if not any(self.constant_target(spell, key) for key in keys):
            held = spell and not any(self.effects.paralyzes(spell[f'{key}.EFID']) for key in keys)
            scripted = self.builder.scripts.effects.spell(spell['EditorID']) if held else None
            self.builder.counts['actor ability left out' if not scripted else 'actor ability (script effect)'] += 1
            return scripted or None
        self.pending.add(fnv)
        return self.builder.fnv_id(fnv)

    def actor_abilities(self, rec: dict) -> list:
        """ability() of each ability in FNV actor `rec`'s effect list; the engine casts no other kind from it.
        See: docs/fork/fo4_perks.md#actor-abilities
        """
        listed = (int(rec[f'Spell[{i}]'], 16) for i in range(int(rec.get('SpellCount', 0) or 0)))
        kept = [fnv for fnv in listed if int((self.spells.get(fnv) or {}).get('SPIT.Type', 0) or 0) == ABILITY_TYPE]
        return [fid for fid in map(self.ability, kept) if fid]

    def named_ability(self, edid: str) -> 'int | None':
        """ability() of FNV ability `edid` (any case); None for another spell."""
        spell = self.abilities.get(edid.lower())
        return self.ability(int(spell['FormID'], 16)) if spell else None

    def _empty(self, fnv: int) -> None:
        """Ability `fnv` with no effect, as an actor names it but none of its effects' conditions convert."""
        spell = self.spells[fnv]
        self.builder.writer.add_record('SPEL', pack_spell(self.builder.fnv_id(fnv), f'FNV_{spell["EditorID"]}',
                                                          spell.get('FULL', ''), self.vanilla[SPELL_TEMPLATE][1], b''))
        self.builder.counts['actor ability with no effect'] += 1

    def _companion_perk(self, rec: dict, player_perk: int, teammates: tuple) -> None:
        """Write teammate perk `rec`'s companion perk (`teammates`: its FormID, holders): FNV's entry points, on while
        the holder is a teammate and the player holds `player_perk`; counted, not written, when it names no NPC.
        See: docs/fork/fo4_perks.md#teammate-perks
        """
        fid, holders = teammates
        if not holders:
            self.builder.counts['teammate perk naming no companion'] += 1
            return
        edid = f'FNV_{rec["EditorID"]}_Teammates'
        effects = self._effects(rec, 0, 0, edid, companion_gate(player_perk))
        self.builder.writer.add_record('PERK', pack_perk(fid, (edid, rec.get('FULL', ''), rec.get('DESC', '')), b'',
                                                         GATES_DATA, 0, effects, self._vmad(rec)))
        self.builder.counts['PERK (companion)'] += 1

    def _effects(self, rec: dict, rank: int, after: int, edid: str, gate: bytes = b'') -> bytes:
        """The packed effects of rank `rank` of FNV perk `rec`; off while perk `after` (its next rank) is held.
        With `gate` (a companion perk's conditions), only entry points, each gated by it."""
        off = (R.pack_ctda(0, 0.0, C.FO4.index('HasPerk'), after) if after else b'') + gate
        out, entry, self.activations = [], 0, []
        for i in range(int(rec.get('EffectCount', 0) or 0)):
            key = f'Effect[{i}]'
            if int(rec.get(f'{key}.Rank', 0)) != rank:
                continue
            kind = EFFECT_TYPES.get(rec.get(f'{key}.Type'))
            ep = int(rec.get(f'{key}.EntryPoint', -1)) if kind == ENTRY_POINT else -1
            as_ability = ep in perk_specials.ABILITY_ENTRIES or ep in STAT_ENTRIES and not tests_attacker(
                ep, _tabs(rec, key))
            kind = ABILITY if as_ability else kind
            if gate and kind != ENTRY_POINT and not as_ability:
                self.builder.counts['companion perk effect left out (not an entry point)'] += 1
                continue
            made = self._effect(rec, key, kind, off, f'{edid} {i}', bool(gate))
            for data, tabs, params in [] if made is None else made if isinstance(made, list) else [made]:
                if kind == ENTRY_POINT:
                    tabs = {**tabs, 0: off + tabs.get(0, b'')} if off else tabs
                    params, entry = _with_entry_id(params, entry), entry + 1
                    self.activations += [(entry - 1, fragment_name(i))] if data[0] == FO4_ACTIVATE else []
                out.append((int(rec.get(f'{key}.Priority', 0)), kind, pack_effect(kind, data, tabs, params)))
        return b''.join(e for _, _, e in sorted(out, key=lambda e: e[:2]))

    def _effect(self, rec: dict, key: str, kind: int, off: bytes, owner: str, companion: bool = False) -> 'tuple | None':
        """(DATA, {tab: conditions}, parameters) of one FNV perk effect (a `companion` perk's when so), or a list of
        them (a folded critical chance multiplier); None, counted, when it cannot convert."""
        if kind == QUEST_STAGE:
            quest = self.forms.get(int(rec.get(f'{key}.Quest', '0'), 16))
            if quest is None:
                self.builder.counts['perk effect left out (quest not built)'] += 1
                return None
            return struct.pack('<IH', quest, int(rec.get(f'{key}.Stage', 0)) & STAGE_MASK), {}, []
        if kind == ABILITY:
            if f'{key}.EntryPoint' in rec and int(rec[f'{key}.EntryPoint']) in perk_specials.ABILITY_ENTRIES:
                spell = perk_specials.special_ability(self, rec, key, off, owner)
            elif f'{key}.EntryPoint' in rec:
                spell = self._stat_ability(rec, key, off, owner, companion)
            else:
                spell = self._ability(int(rec.get(f'{key}.Ability', '0'), 16), off, owner)
            return None if spell is None else (struct.pack('<I', spell), {}, [])
        return self._entry_point(rec, key)

    def _stat_ability(self, rec: dict, key: str, off: bytes, owner: str, companion: bool = False) -> 'int | None':
        """An FNV entry point on one of the actor's stats (STAT_ENTRIES) as an ability: constant effects on its FO4
        actor values (weapon_stats.split; Add Value as is, Multiply Value m as (m - 1) x its units), under the owner
        conditions and `off`; None, counted, when a tab or condition cannot convert. A `companion`'s attack speed
        brings its base 1 (player_abilities has the player's); SPEED_VALUES grow with Agility.
        See: docs/fork/fo4_perks.md#stat-abilities
        """
        ep, function = int(rec[f'{key}.EntryPoint']), int(rec[f'{key}.Function'])
        owner_raws, names = split(ep, _tabs(rec, key), STAT_ENTRIES[ep][0])
        conds = conditions_of(owner_raws, self.forms, self.script_vars) if owner_raws else b''
        allowed = (SET_VALUE,) if ep in SET_STATS else (ADD_VALUE,) if ep in ADD_STATS else (ADD_VALUE, MULTIPLY)
        if conds is None or not names or function not in allowed:
            self.builder.counts['perk effect left out (stat entry: another tab or condition)'] += 1
            return None
        value = struct.unpack('<f', bytes.fromhex(rec[f'{key}.Value']))[0]
        magnitude = STAT_ENTRIES[ep][1] * (value - 1.0) if function == MULTIPLY else value
        magnitude += 1.0 if companion and ep == ATTACK_SPEED else 0.0
        effects = [self.raise_of(name) for name in names]
        if not all(effects):
            self.builder.counts['perk effect left out (stat entry: no FO4 effect)'] += 1
            return None
        fid = self.builder.new_id(f'SPEL {owner} stat')
        tests = off + conds
        first, step = self.agility if ep in SPEED_VALUES else (1.0, 0.0)
        body = b''.join(special_pairs(effect, AGILITY, magnitude * first, magnitude * step, tests) for effect in effects)
        self.builder.writer.add_record('SPEL', pack_spell(fid, f'FNV_{owner.split()[0]}Stat{owner.split()[-1]}', '',
                                                          self.vanilla[SPELL_TEMPLATE][1], body))
        self.builder.counts['SPEL (perk stat ability)'] += 1
        return fid

    def vanilla_raise(self, fo4_av: int) -> 'int | None':
        """Fallout4.esm's effect raising AV form `fo4_av` (recovering first), or None."""
        return self.constants.get((fo4_av, False, True)) or self.constants.get((fo4_av, False, False))

    def raise_of(self, value: 'int | str') -> 'int | None':
        """The effect raising an actor value by name, or Fallout4.esm's own by FormID."""
        return self.vanilla_raise(value) if isinstance(value, int) else self.raising(value)

    def raising(self, name: str) -> int:
        """The effect raising actor value `name`: vanilla's, else a RAISE copy."""
        return (self.vanilla_raise(actor_value_form(name, self.helper_index))
                or self.effects.copy(RAISE, name, 'copy', f'{RAISE} {name}', f'FNV_{RAISE}_{name}'))

    def _entry_point(self, rec: dict, key: str) -> 'tuple | None':
        """An FNV entry-point effect on FO4's (ENTRY_POINTS) or vanilla's (VANILLA_EFFECTS), a critical chance
        multiplier as additions (spike.criticals), an FNV damage perk's with its AFTER_THRESHOLD copy; None,
        counted, when FO4 has neither, a condition cannot convert or it tests a tab FO4's entry point lacks.
        See: docs/fork/fo4_pipeline.md#after-threshold
        """
        ep, value_type = int(rec[f'{key}.EntryPoint']), int(rec.get(f'{key}.ValueType', 0))
        if ep in VANILLA_EFFECTS:
            perk, fo4 = VANILLA_EFFECTS[ep]
            return next(b for b in self.vanilla[perk][1] if b[0][0] == fo4)
        if ep in unarmed_moves.MOVES:
            return unarmed_moves.entry(self, ep)
        if ep in perk_specials.HIT_ENTRIES:
            return perk_specials.special_entry(self, rec, key, _tabs)
        if ep not in ENTRY_POINTS or value_type not in VALUE_TYPES:
            if ep not in ELSEWHERE:
                self.builder.counts[f'perk effect left out (FNV entry point {ep})'] += 1
            return None
        fo4 = ENTRY_POINTS[ep]
        count = self.tabs.get(fo4) or ENGINE_TABS.get(fo4, OWNER_TABS)
        tabs = self._entry_tabs(ep, _tabs(rec, key), count)
        if tabs is None:
            return None
        value = bytes.fromhex(rec.get(f'{key}.Value', ''))
        function = int(rec[f'{key}.Function'])
        if ep == CRIT_CHANCE and function == MULTIPLY and value_type == FLOAT_PARAM:
            return self.builder.criticals.folded(tabs, struct.unpack('<f', value)[0])
        if ep == IGNORED_DT and function == SUBTRACT_VALUE and value_type == FLOAT_PARAM:
            function, value = ADD_VALUE, struct.pack('<f', -struct.unpack('<f', value)[0])
        if ep == MOVE_SPREAD:
            return self._moving(tabs, struct.unpack('<f', value)[0])
        params = self._params(rec, key, value_type, value)
        if params is None:
            return None
        return self._with_copies(ep, (bytes([fo4, function, count]), tabs, params))

    def _entry_tabs(self, ep: int, tabs: dict, count: int) -> 'dict | None':
        """{tab: FO4 conditions} of FNV entry point `ep`'s `tabs` on an FO4 one of `count` tabs (owner_tabs); None,
        counted, when a condition cannot convert or it tests a tab FO4's entry point lacks."""
        out, items = {}, FNV_ITEM_TABS.get(ep, frozenset())
        for tab, raws in owner_tabs(ep, tabs, self.builder).items():
            lacks = tab >= count or VENDOR_TABS.get(ep) == tab
            out[tab] = None if lacks else conditions_of(raws, self.forms, self.script_vars, item=tab in items)
            if out[tab] is None:
                self.builder.counts['perk effect left out (' + ('tab FO4 lacks)' if lacks else 'condition)')] += 1
                return None
        return out

    def _with_copies(self, ep: int, made: tuple) -> 'tuple | list':
        """`made` (DATA, tabs, parameters) of FNV entry point `ep`, and its copies: on AFTER_THRESHOLD for an FNV
        damage perk's, on Mod Spell Magnitude for Mod Recovered Health's item part (item_healing).
        See: docs/fork/fo4_combat_feel.md#better-healing
        """
        after = ep == CALCULATE_DAMAGE and self.after_threshold
        extra = [(bytes([AFTER_THRESHOLD]) + made[0][1:], *made[1:])] if after else []
        extra += [item_healing(self.builder.type_keywords, made)] if ep == RECOVERED_HEALTH else []
        return [made, *extra] if extra else made

    def _params(self, rec: dict, key: str, value_type: int, value: bytes) -> 'list | None':
        """EPFT then the parameters of FNV perk `rec`'s effect `key`: its float(s); FO4's leveled list for FNV's; an
        activate choice's label and flags, which needs the perk's converted fragment script; None, counted, when the
        list or script is missing.
        See: docs/fork/fo4_perks.md#activate
        """
        params = [(b'EPFT', bytes([value_type]))]
        if value_type == LEVELED_PARAM:
            item = self.builder.items.item(struct.unpack('<I', value)[0])
            if not item:
                self.builder.counts['perk effect left out (leveled list not converted)'] += 1
                return None
            return params + [(b'EPFD', struct.pack('<I', item))]
        if value_type == CHOICE_PARAM:
            index = int(key[len('Effect['):-1])
            if index not in activate_effects(rec) or not self._fragments(rec):
                self.builder.counts['perk effect left out (activate: no converted script)'] += 1
                return None
            label = rec.get(f'{key}.ButtonLabel', '').encode('cp1252', errors='replace') + b'\0'
            return params + [(b'EPF2', label), (b'EPF3', struct.pack('<H', int(rec.get(f'{key}.ScriptFlags', 0))))]
        return params + ([(b'EPFD', value)] if value_type else [])

    def _fragments(self, rec: dict) -> 'str | None':
        """FNV perk `rec`'s converted activate script; None when there is none."""
        scripts, name = self.builder.scripts, record_name(PERK, rec['FormID'])
        return name if scripts.dir and (scripts.dir / f'{name}.psc').exists() else None

    def _vmad(self, rec: dict) -> bytes:
        """The VMAD binding FNV perk `rec`'s converted activate scripts to the choices the last _effects wrote (its
        `activations`); b'' with none.
        See: docs/fork/fo4_perks.md#activate
        """
        if not self.activations:
            return b''
        name = self._fragments(rec)
        self.builder.scripts.used.append(name)
        props = self.builder.scripts.properties(name)
        return pack_subrecord('VMAD', terminal_fragments(name, self.activations, props))

    def _moving(self, tabs: dict, divisor: float) -> list:
        """Run 'n Gun's effects: walking and running's share of a hip-fired cone over `divisor` (gun_spread.HIP).
        See: docs/fork/fo4_perks.md#move-spread
        """
        out, hip = [], R.pack_ctda(0, 0.0, C.FO4.index('GetInIronSights'))
        for running, moving in ((0.0, WALKING), (1.0, RUNNING)):
            stance = (R.pack_ctda(0, 1.0, C.FO4.index('IsMoving')) + R.pack_ctda(0, running, C.FO4.index('IsRunning'))
                      + hip + tabs.get(0, b''))
            value = struct.pack('<f', (HIP + moving / divisor) / (HIP + moving))
            varying = {1: tabs.get(1, b'') + not_fixed(self.builder)}
            out.append((bytes([CONE_OF_FIRE, MULTIPLY, SPREAD_TABS]), {**tabs, 0: stance, **varying},
                        [(b'EPFT', bytes([FLOAT_PARAM])), (b'EPFD', value)]))
        return out

    def _ability(self, fnv: int, off: bytes, owner: str) -> 'int | None':
        """The FO4 ability of FNV spell `fnv`, its effects off when `off` holds (an earlier rank's); a script's own
        copy when one names it (ScriptEffects.made); None, counted, when none of its effects converts."""
        spell = self.spells.get(fnv)
        if spell is None:
            self.builder.counts['perk effect left out (no ability)'] += 1
            return None
        cast, name = self.builder.scripts.effects.made if not off else {}, spell['EditorID'].lower()
        if cast.get(name):
            return cast[name]
        fid = self.builder.fnv_id(fnv) if not off else self.builder.new_id(f'SPEL {owner}')
        if fid in self.written:
            return fid
        cast[name], effects = fid, b''
        for j in range(int(spell.get('EffectCount', 0) or 0)):
            made = self.constant_effect(spell, f'Effect[{j}]')
            if made is None:
                self.builder.counts[f'ability effect left out ({spell.get(f"Effect[{j}].EFID")})'] += 1
                continue
            effects += made[0] + off + made[1]
        if not effects:
            del cast[name]
            return None
        self.written.add(fid)
        template = self.vanilla[SPELL_TEMPLATE][1]
        edid = f'FNV_{spell["EditorID"]}' + ('_' + owner.split()[0] if off else '')
        self.builder.writer.add_record('SPEL', pack_spell(fid, edid, spell.get('FULL', ''), template, effects))
        self.builder.counts['SPEL (perk ability)'] += 1
        return fid

    def constant_effect(self, spell: dict, key: str) -> 'tuple | None':
        """(EFID and EFIT, conditions) of an FNV effect worn or held: its script's constant effect, else
        constant_target(); None when it cannot.
        See: docs/fork/fo4_pipeline.md#worn-scripts
        """
        conds = self.effect_conditions(spell, key)
        if conds is None:
            return None
        scripted = self.builder.scripts.effects.effect(spell[f'{key}.EFID'], CONSTANT, DELIVERY['Self'])
        effect = scripted or self.constant_target(spell, key)
        if effect is None:
            return None
        magnitude = fo4_magnitude(spell[f'{key}.EFID'], float(spell[f'{key}.Magnitude']))
        pair = effect_pair(effect, magnitude, int(spell.get(f'{key}.Area', 0)), int(spell.get(f'{key}.Duration', 0)))
        return pair, conds

    def effect_conditions(self, spell: dict, key: str) -> 'bytes | None':
        """FNV effect `key`'s conditions as FO4 CTDAs; None if one cannot convert."""
        raws = {f'Condition[{c}].Raw': spell[f'{key}.Condition[{c}].Raw']
                for c in range(int(spell.get(f'{key}.ConditionCount', 0) or 0))}
        return conditions_of(raws, self.forms, self.script_vars)

    def constant_target(self, spell: dict, key: str) -> 'int | None':
        """The FO4 constant effect of FNV ability effect `key`: vanilla's on its actor value that lowers and
        recovers as FNV's does, else a copy of that kind's template; None without either. An effect FO4 has by
        archetype, not actor value, is CONSTANT_EFFECTS'."""
        if spell[f'{key}.EFID'] in CONSTANT_EFFECTS:
            return self.vanilla[CONSTANT_EFFECTS[spell[f'{key}.EFID']]][0]
        av = self.effects.actor_value(spell[f'{key}.EFID'], int(spell.get(f'{key}.ActorValue', -1)))
        name = C.fnv_av_name(av) if 0 <= av < len(C.FNV_AV_NAMES) else ''
        fo4_av = actor_value_form(name, self.helper_index) if name else None
        flags = int(self.fnv_effects.get(spell[f'{key}.EFID'], {}).get('DATA.Flags', 0))
        kind = (bool(flags & DETRIMENTAL), bool(flags & RECOVER))
        if fo4_av is None or (fo4_av, *kind) in self.constants:
            return self.constants.get((fo4_av, *kind))
        template = TEMPLATES.get(kind)
        return self.effects.copy(template, name, 'copy', f'{template} {name}',
                                 f'FNV_{template}_{name}') if template else None


def fnv_item_tabs(defs: str) -> dict:
    """{FNV entry point: its tabs whose subject is an item} from xEdit's FNV definitions `defs`."""
    kinds = re.search(r'TPERKEntryPointConditionType = \((.*?)\);', defs, re.S).group(1).replace(',', ' ').split()
    rows = re.search(r'wbPERKCondition : array.*?= \((.*?)\n  \);', defs, re.S).group(1)
    captions = [re.findall(r"Caption\d: '([^']*)'", row) for row in rows.splitlines() if 'Count:' in row]
    table = re.search(r'wbPERKEntryPoints : array.*?= \((.*?)\n  \);', defs, re.S).group(1)
    points = [m.group(1) or 'epcDefault' for m in re.finditer(r"Name: '[^']*'(?:; Condition: (epc\w+))?", table)]
    return {ep: frozenset(i for i, c in enumerate(captions[kinds.index(kind)]) if c in ITEM_CAPTIONS)
            for ep, kind in enumerate(points)}


#: {FNV entry point: tabs whose subject is an item} (fnv_item_tabs); ADD_DT's as the engine calls it (#dt-attacker).
FNV_ITEM_TABS = {**fnv_item_tabs(C.FNV_DEFS.read_text(errors='replace')), ADD_DT: frozenset({ATTACKER_WEAPON_TAB})}


def _ranks(rec: dict) -> int:
    """How many ranks an FNV perk has (at least one)."""
    return max(1, int(rec.get('DATA.Ranks', 1) or 1))


def _data(rec: dict, ranks: int, hidden: bool = False) -> bytes:
    """FO4 perk DATA of FNV perk `rec`, its chain `ranks` long; `hidden` for a teammate perk's player switch.
    See: docs/fork/fo4_perks.md#teammate-perks
    """
    flags = (int(rec.get(f'DATA.{k}', 0) or 0) for k in ('Trait', 'MinLevel'))
    return struct.pack(PERK_DATA, *flags, ranks, int(rec.get('DATA.Playable', 0) or 0),
                       int(hidden or rec.get('DATA.Hidden', 0) or 0))


def _tabs(rec: dict, key: str) -> dict:
    """{tab: {'Condition[j].Raw': raw}} of an FNV perk effect's condition tabs."""
    out, k = {}, 0
    while f'{key}.Tab[{k}].RunOn' in rec:
        tab, j, raws = int(rec[f'{key}.Tab[{k}].RunOn']), 0, {}
        while f'{key}.Tab[{k}].Condition[{j}].Raw' in rec:
            raws[f'Condition[{j}].Raw'] = rec[f'{key}.Tab[{k}].Condition[{j}].Raw']
            j += 1
        out[tab], k = raws, k + 1
    return out


def _with_entry_id(params: list, entry: int) -> list:
    """`params` with EPFB `entry` (unique in its perk) after EPFT."""
    rest = [p for p in params if p[0] not in (b'EPFT', b'EPFB')]
    return [p for p in params if p[0] == b'EPFT'] + [(b'EPFB', struct.pack('<H', entry))] + rest


def effect_blocks(subs: list) -> list:
    """[(DATA, {tab: conditions}, [(tag, data)] parameters)] of a Fallout4.esm perk's entry-point effects."""
    out, tab, block = [], 0, None
    for tag, data in subs:
        if tag == b'PRKE':
            block = [b'', {}, []] if data[0] == ENTRY_POINT else None
            continue
        if block is None:
            continue
        if tag == b'PRKF':
            out.append(tuple(block))
            block = None
        elif tag == b'PRKC':
            tab = struct.unpack('<b', data)[0]
            block[1][tab] = b''
        else:
            _add_part(block, tab, tag, data)
    return out


def _add_part(block: list, tab: int, tag: bytes, data: bytes) -> None:
    """Add subrecord `tag` to an effect_blocks block: its DATA, a condition of tab `tab`, or a parameter."""
    if tag == b'DATA':
        block[0] = data
    elif tag in (b'CTDA', b'CIS1', b'CIS2'):
        block[1][tab] += pack_subrecord(tag.decode(), data)
    else:
        block[2].append((tag, data))


def gate_effects(helper_index: int) -> bytes:
    """The skill gates perk's effects: each gate entry point set to 1, 2 and 3 at its skill's GATE_SKILLS, the
    higher tier at a higher priority so it applies last.

    See: docs/fork/fo4_perks.md#skill-gates
    """
    gates = [(entry, skill, tier, level) for entry, skill in SKILL_GATES for tier, level in enumerate(GATE_SKILLS, 1)]
    out = b''
    for n, (entry, skill, tier, level) in enumerate(gates):
        ctda = R.pack_ctda(AT_LEAST, level, C.FO4.index('GetValue'), actor_value_form(skill, helper_index))
        params = [(b'EPFT', bytes([FLOAT_PARAM])), (b'EPFB', struct.pack('<H', n)), (b'EPFD', struct.pack('<f', tier))]
        out += pack_effect(ENTRY_POINT, bytes([entry, SET_VALUE, OWNER_TABS]), {0: ctda}, params, tier)
    return out


def pack_effect(kind: int, data: bytes, tabs: dict, params: list, priority: int = 0) -> bytes:
    """One FO4 perk effect: PRKE (rank 0, the chain holding ranks; `priority`), DATA, its tabs with a condition,
    parameters and end marker."""
    out = pack_subrecord('PRKE', bytes([kind, 0, priority])) + pack_subrecord('DATA', data)
    for tab in sorted(tab for tab in tabs if tabs[tab]):
        out += pack_subrecord('PRKC', struct.pack('<b', tab)) + tabs[tab]
    return out + b''.join(pack_subrecord(t.decode(), d) for t, d in params) + pack_subrecord('PRKF', b'')


def fo4_icon(record: dict) -> str:
    """`record`'s ICON as its staged path under Textures; '' for none."""
    return fo4_texture(record['ICON']) if record.get('ICON') else ''


def pack_perk(fid: int, text: tuple, conditions: bytes, data: bytes, next_perk: int, effects: bytes,
              vmad: bytes = b'') -> bytes:
    """An FO4 perk: `text` (EditorID, name, description and optionally its image, FO4's otherwise unused ICON),
    requirement `conditions`, DATA, the next rank, effects; `vmad` (a VMAD subrecord) after the EditorID.
    See: docs/fork/fo4_level_up_plan.md#images
    """
    edid, name, desc, *icon = text
    subs = pack_string_subrecord('EDID', edid) + vmad + pack_string_subrecord('FULL', name)
    subs += pack_string_subrecord('DESC', desc)
    subs += (pack_string_subrecord('ICON', icon[0]) if icon and icon[0] else b'') + conditions
    subs += pack_subrecord('DATA', data) + (pack_subrecord('NNAM', struct.pack('<I', next_perk)) if next_perk else b'')
    return pack_fo4_record('PERK', fid, 0, subs + effects)


def pack_spell(fid: int, edid: str, name: str, template: dict, effects: bytes) -> bytes:
    """An FO4 ability of `effects`, with `template`'s equip type and SPIT."""
    subs = pack_string_subrecord('EDID', edid) + pack_subrecord('OBND', bytes(12)) + pack_string_subrecord('FULL', name)
    subs += pack_subrecord('ETYP', template[b'ETYP']) + pack_string_subrecord('DESC', '') + pack_subrecord('SPIT', template[b'SPIT'])
    return pack_fo4_record('SPEL', fid, 0, subs + effects)
