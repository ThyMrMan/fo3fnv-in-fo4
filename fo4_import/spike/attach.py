"""Converted FNV scripts attached to the cell spike's records, their properties filled from the cell.

A record's FNV script (its SCRI) becomes its conversion (`papyrus_script_name`)
by VMAD. A property is filled when the spike has the form: a reference,
actor or quest of the cell named as the property (FNV EditorIDs), the
player, a helper quest or global (FalloutHelpers.esl), the FNV item it names
through the cell's item converter (its conversion or FO4 stand-in), else a
Fallout4.esm misc item or potion of the same name, or the FNV message it
names (converted once), the FNV spell of script effects it names
(script_effects.py), the FNV global it names (globals.py), or a dialogue
global it sets (an AddTopic unlock or a Follow Up mark, made once, its FormID
hashed from its name). Same-named
Fallout4.esm forms are not used otherwise.

See: docs/fork/fo4_spikes.md#spike-2-vcg01
"""

import collections
import functools
import re
from pathlib import Path

from fo4_import.base.support_records import pack_global, pack_mesg, pack_script_quest
from fo4_import.base.vmad import object_scripts, quest_fragments
from fo4_import.base.writer import pack_fo4_record
from fo4_import.spike.condition_forms import condition_forms
from fo4_import.spike.controls import fo4_controls
from fo4_import.spike.music import music_of
from fo4_import.spike.npcs import MADE_SITE, reserved_actor
from fo4_import.spike.quest import QVAR_SITE, objective_key
from fo4_import.spike.readables import Readables
from fo4_import.spike import conditions as C
from fo4_import.spike import records as R
from fo4_import.spike.say_topics import blocker, conditions_of, conditions_under, never_true, settled_by
from script_convert.quest_var_mirrors import PREFIX as QVAR_PREFIX
from script_convert.player_health_fallout4 import HEALTH_GAP
from fo4_import.spike.combat_feel import PlayerRules
from fo4_import.spike.script import base_forms, declared_properties, fill, prefix
from fo4_import.spike.script_effects import ScriptEffects
from fo4_import.spike.script_facts import script_facts
from fo4_import.spike.script_links import ScriptLinks, looked_up
from fo4_import.spike import weathers
from fo4_import.spike.type_tests import BIPED_SLOT_PREFIX, CREATURE_TYPE_PREFIX
from fo4_import.pipeline.converters import base_records
from fo4_import.pipeline.export_index import export_records
from record_convert.base.writer import pack_string_subrecord
from record_convert.dialogue.speech_chance_falloutnv import NO_CHANCE, chance_settings, first_needs
from record_convert.record_types.crime_falloutnv import CRIME_LIST_EDID, ENEMY_LIST_EDID
from fo4_import.spike.standings import crime_list_id
from fo4_import.spike.script_use_weapon import use_weapon_package
from script_convert.constants import (FALLOUT4_CHAT_PREFIX, FALLOUT4_EFFECT_PREFIX, FALLOUT4_POSE_PREFIX,
                                      FALLOUT4_SCREEN_PREFIX, FALLOUT4_SOUND_PREFIX, FALLOUT4_SWAP_PREFIX,
                                      FALLOUT4_TALK_PREFIX, FALLOUT4_UDF_HOST_PREFIX, FALLOUT4_USE_WEAPON_PREFIX,
                                      FALLOUT4_WALK_PREFIX, TALKING_LISTS_PROPERTY, papyrus_script_name,
                                      source_names)
from script_convert.topic_lookup import TopicForm

#: The player reference, which converted scripts name `Player`.
PLAYER = ('Player', 0x14)
#: Name prefixes of the Scene properties the conversation builder makes: a talk, a chat, a SayTo package's walk-up.
TALK_PREFIXES = (FALLOUT4_TALK_PREFIX, FALLOUT4_CHAT_PREFIX, FALLOUT4_WALK_PREFIX)
#: MESG DNAM Message Box, the one flag FNV and FO4 share (FNV bit 1 is Auto Display, FO4's Delay Initial Display).
MESSAGE_BOX = 0x1
#: A message button's test that never passes: the player is not the player's base (FO4 Player 0x7).
NEVER_SHOWN = R.pack_ctda(0, 0.0, C.FO4.index('GetIsID'), 0x7, run_on=R.RUN_REFERENCE, ref=C.PLAYER_REF)
#: Name prefixes of the dialogue globals converted lines set: AddTopic unlocks and Follow Up marks.
DIALOGUE_GLOBALS = ('TES4Unlock_', 'TES4FollowUpFrom_', 'TES4FollowUpSaid_')
#: derive_formid site of the dialogue globals (key: the global's name).
GLOBAL_SITE = 'FNV dialogue GLOB'
#: derive_formid site of start-game quests hosting Global UDF events and timers (key: script name).
UDF_HOST_SITE = 'FNV UDF event host'
#: The FormList the polyfill's SetDestroyed mirrors destroyed references into (converter._destroyed_formlist).
DESTROYED_LIST = 'TES4DestroyedRefs'
#: Name prefix of an effect family keyword property (script_convert.constants.mgef_family_keyword_name).
FAMILY_PREFIX = 'TES4FX_'
#: The FormLists scripts fill at run time, written empty: destroyed references, factions the player is an enemy of.
RUNTIME_LISTS = (DESTROYED_LIST, ENEMY_LIST_EDID)
#: Mirror global name prefix of an objective state, and its parts: state, quest EditorID, objective index.
OBJECTIVE_PREFIX = 'TES4Obj'
OBJECTIVE_GLOBAL = re.compile(r'TES4Obj(Done|Shown)_(.+)_(\d+)$')
#: Papyrus types of the item properties the cell's item converter fills by FNV name.
ITEM_TYPES = frozenset({'Potion', 'MiscObject', 'LeveledItem', 'Weapon', 'Armor', 'Ammo', 'Book', 'Key', 'Holotape'})
#: Papyrus types of placed bases a property may name by its FNV EditorID (VMS21NeroCouchScript's own couch).
BASE_TYPES = frozenset({'Form', 'Activator', 'Furniture', 'Door', 'Light', 'Static', 'MovableStatic'})
#: Papyrus types of a property that may name an FNV explosion (PlaceAtMe of one).
EXPLOSION_TYPES = frozenset({'Form', 'Explosion'})
#: Papyrus type -> (builder attribute, its method) that makes or finds a property's form from the property name.
NAMED_MAKERS = {'ImageSpaceModifier': ('imods', 'modifier'), 'Package': ('packages', 'named'),
                'Idle': ('idles', 'named'), 'EffectShader': ('effect_shaders', 'of'), 'Sound': ('sounds', 'named'),
                'CombatStyle': ('combat_styles', 'named')}

#: (Papyrus type, name prefix) -> the ObjectScripts method making such a property's form.
PREFIXED_MAKERS = {('MatSwap', FALLOUT4_SWAP_PREFIX): '_swap', ('Armor', FALLOUT4_SCREEN_PREFIX): '_screen',
                   ('ObjectReference', FALLOUT4_POSE_PREFIX): '_pose', ('Keyword', FAMILY_PREFIX): '_family',
                   ('Keyword', CREATURE_TYPE_PREFIX): '_type_keyword', ('Keyword', BIPED_SLOT_PREFIX): '_type_keyword',
                   ('Package', FALLOUT4_USE_WEAPON_PREFIX): '_use_weapon',
                   ('MagicEffect', FALLOUT4_EFFECT_PREFIX): '_consumed_effect',
                   ('Form', FALLOUT4_SOUND_PREFIX): '_sound_marker'}
#: Papyrus type -> the ObjectScripts method making a property of that type by its name.
TYPED_MAKERS = {'GlobalVariable': '_global_form', 'FormList': '_list_form', 'Spell': 'spell_form',
                'ActorBase': 'actor_base', 'MusicType': '_music_type', 'Weather': '_weather'}


class NameMap(dict):
    """A dict of form names that also keeps `lower`: {lower-case name: the value of the last name, in insertion
    order, spelled that way ignoring case}, kept as names are set (a rebuild per lookup cost minutes).
    See: docs/fork/fo4_plugin_layout.md#stage-times
    """

    def __init__(self, *args):
        """As dict(*args)."""
        super().__init__()
        self.spellings, self.lower = {}, {}
        self.update(*args)

    def __setitem__(self, key, value):
        """Set `key`, then its lower-case entry from the last spelling of it."""
        new = key not in self
        super().__setitem__(key, value)
        spellings = self.spellings.setdefault(key.lower(), [])
        spellings += [key] if new else []
        self.lower[key.lower()] = dict.__getitem__(self, spellings[-1])

    def update(self, *args, **kwargs):
        """Set each pair through __setitem__, in order."""
        for key, value in dict(*args, **kwargs).items():
            self[key] = value


def _is_reference_type(kind: str) -> bool:
    """Whether a `kind` property holds a placed reference.
    See: docs/fork/fo4_pipeline.md#unique-actors
    """
    return kind in ('Actor', 'ObjectReference') or kind.lower().startswith(prefix().lower())


def _first(names: tuple, find) -> 'int | None':
    """The first form `find` gives for one of `names`; None."""
    return next(filter(None, map(find, names)), None)


def _kept(_cond: dict) -> None:
    """No test settled up front: each converts or blocks."""
    return None


class ObjectScripts:
    """Converted scripts for the cell's records; `used` lists those attached, `named` the cell's forms by FNV name."""

    #: ScriptLinks of the build's changed master scripts.
    links = None

    def __init__(self, builder, export_dir: Path, scripts_dir: 'Path | None', helper_index: int):
        """Scripts from the converted `scripts_dir` (None: none attached); helpers at master `helper_index`."""
        self.builder, self.dir, self.helper_index, self.used = builder, scripts_dir, helper_index, []
        self.names = {int(r['FormID'], 16): r['EditorID'] for r in export_records(export_dir, 'SCPT')}
        self.messages = {r.get('EditorID'): r for r in export_records(export_dir, 'MESG')}
        self.global_names = {r['EditorID']: int(r['FormID'], 16) for r in export_records(export_dir, 'GLOB')
                             if r.get('EditorID')}
        self.forms, self.made_messages, self.globals = base_forms(helper_index), {}, {}
        self.gated_messages, self.gate_forms = [], None
        self.effects = ScriptEffects(builder, export_dir)
        self.named, self.talks = NameMap([PLAYER]), {}
        self.quest_ids = {r['EditorID'].lower(): r['FormID'] for r in export_records(export_dir, 'QUST')
                          if r.get('EditorID')}
        self.export_dir, self.actor_bases, self.base_names, self.unique_actors = export_dir, None, None, {}
        self.speech_needs, self.explosion_names, self.pending_actors, self.udf_hosts = None, None, {}, {}
        self.links = ScriptLinks(builder, export_dir, scripts_dir)

    @functools.cached_property
    def facts(self) -> collections.ChainMap:
        """script_facts() of the build's converted scripts and its masters'."""
        return script_facts(self.dir)

    def name(self, scpt: int) -> 'str | None':
        """The converted script of FNV script `scpt`; None when it was not converted."""
        name = papyrus_script_name(self.names.get(scpt, ''), prefix())
        return name if self.dir and (self.dir / f'{name}.psc').exists() else None

    def properties(self, script: str, only: 'set | None' = None) -> dict:
        """{property: FormID} of converted `script`'s properties the spike can fill (those in `only`, else those
        it does not look up itself: script_links).

        A `TES4Talk_<topic>` scene (TALK_PREFIXES) gets its FormID here, kept in `talks` for the conversation builder;
        others are made on demand (_made). A name matches the build's
        forms ignoring case (SunnyREF is the reference SunnyRef) and under a renamed word's source (source_names).
        A topic is a TopicForm.
        """
        text = (self.dir / f'{script}.psc').read_text(encoding='utf-8')
        own = looked_up(text) | {name.lower() for name in self.links.differing(script)[0]} if self.links else set()
        declared = [(kind, prop) for kind, prop in declared_properties(text)
                    if (prop.lower() not in own if only is None else prop in only)]
        messages = {prop: self.message(prop) for kind, prop in declared if kind == 'Message' and prop in self.messages}
        props = fill(declared, {**self.forms, 'Message': messages}, self.helper_index)
        talks = {prop: self.talk(prop) for kind, prop in declared if kind == 'Scene' and prop.startswith(TALK_PREFIXES)}
        names = {prop: source_names(prop, fallout4=True) for _, prop in declared}
        made = {prop: _first(names[prop], lambda name, kind=kind: self._made(kind, name)) for kind, prop in declared}
        named = {prop: _first(names[prop], lambda name: self.named_lower().get(name.lower())) for _, prop in declared}
        placed = {prop: _first(names[prop], lambda name: self.unique_actors.get(name.lower()))
                  for kind, prop in declared if _is_reference_type(kind)}
        filled = {**props, **talks, **{p: f for found in (made, named, placed) for p, f in found.items() if f}}
        topics = {prop for kind, prop in declared if kind == 'Topic'}
        return {p: TopicForm(f, self.owner_file(f)) if p in topics else f for p, f in filled.items()}

    def owner_file(self, fid: int) -> str:
        """The name of the plugin that owns `fid`: a master's, else the build's."""
        masters = self.builder.writer.masters
        return masters[fid >> 24] if fid >> 24 < len(masters) else self.builder.plugin_file

    def named_lower(self) -> dict:
        """`named` keyed by lower-case name (NameMap.lower; read only)."""
        return self.named.lower

    def _made(self, kind: str, prop: str) -> 'int | None':
        """A property's form the spike converts on demand (PREFIXED_MAKERS, TYPED_MAKERS, NAMED_MAKERS), a
        master-built quest, or a Form-typed/item property's item (a note: paper or holotape)."""
        maker = next((m for (k, prefix), m in PREFIXED_MAKERS.items() if k == kind and prop.startswith(prefix)),
                     None) or TYPED_MAKERS.get(kind)
        if maker:
            return getattr(self, maker)(prop)
        if kind in NAMED_MAKERS:
            owner, maker = NAMED_MAKERS[kind]
            return getattr(getattr(self.builder, owner), maker)(prop)
        if prop.startswith(FALLOUT4_UDF_HOST_PREFIX) and kind.startswith(prefix()):
            return self._udf_host_quest(kind, prop)
        if kind == 'Quest' or kind.startswith(prefix()):
            quest = self._master_quest(prop)
            if quest is not None:
                return quest
        item = self.builder.items.by_name(prop) if kind in ITEM_TYPES or kind == 'Form' else None
        return (item or (self._base(prop) if kind in BASE_TYPES else None)
                or (self._explosion(prop) if kind in EXPLOSION_TYPES else None)
                or (self._master_quest(prop) if kind == 'Form' else None))

    def by_name(self, name: str) -> 'int | None':
        """The record of the item, base, quest, sound or actor `name`, made if need be."""
        return _first(('Form', 'Sound', 'ActorBase'), lambda kind: self._made(kind, name))

    def _udf_host_quest(self, script_name: str, prop: str) -> 'int | None':
        """Deterministic start-game QUST hosting a Global UDF's remote events, timers and custom events."""
        key = script_name.lower()
        if key in self.udf_hosts:
            return self.udf_hosts[key]
        if not (self.dir and (self.dir / f'{script_name}.psc').exists()):
            return None
        fid = self.builder.writer.derive_formid(UDF_HOST_SITE, script_name)
        self.udf_hosts[key] = fid
        props = {k: v for k, v in self.properties(script_name).items() if k.lower() != prop.lower()}
        vmad = quest_fragments('', [], scripts=[(script_name, props, {})])
        self.builder.writer.add_record('QUST', pack_script_quest(fid, f'FNV_{prop}', vmad))
        if script_name not in self.used:
            self.used.append(script_name)
        self.builder.counts['UDF event host QUST'] += 1
        return fid

    def _master_quest(self, prop: str) -> 'int | None':
        """FO4 FormID of a master-built quest named `prop` when `builder.in_masters` holds it; else None."""
        held = self.builder.in_masters
        fnv = self.quest_ids.get(prop.lower()) if held is not None else None
        if not fnv:
            return None
        fid = int(fnv, 16)
        if self.builder.ids.is_own(fid):
            return None
        fo4 = self.builder.ids.held(fid)
        return fo4 if fo4 in held else None

    def _weather(self, prop: str) -> 'int | None':
        """The FO4 weather of the FNV weather named `prop` (weathers.named)."""
        return weathers.named(self.builder, prop)

    def _explosion(self, prop: str) -> 'int | None':
        """The FO4 explosion for the FNV explosion named `prop` (any case): Destruction.explosion's stand-in copy.
        See: docs/fork/fo4_pipeline.md#script-explosions
        """
        if self.explosion_names is None:
            self.explosion_names = {r['EditorID'].lower(): fid for fid, r in
                                    self.builder.projectiles.copies.explosions.items() if r.get('EditorID')}
        fnv = self.explosion_names.get(prop.lower())
        return (self.builder.destruction.explosion(fnv) or None) if fnv is not None else None

    def _base(self, prop: str) -> 'int | None':
        """The FO4 base of the FNV base whose EditorID is `prop` (any case), made if need be (CellBuilder.base); one
        no reference places (a script spawns it) joins builder.bases first.
        See: docs/fork/fo4_pipeline.md#base-properties
        """
        if self.base_names is None:
            self.base_names = {}
            for fid, sig, rec in base_records(self.export_dir):
                if rec.get('EditorID'):
                    self.base_names.setdefault(rec['EditorID'].lower(), (fid, sig, rec))
        if prop.lower() not in self.base_names:
            return None
        fid, sig, rec = self.base_names[prop.lower()]
        self.builder.counts['base made for a script property'] += fid not in self.builder.made
        return self.builder.unplaced_base(fid, sig, rec)

    def _swap(self, prop: str) -> int:
        """A `TES4Swap_` material swap (swaps.Swaps)."""
        return self.builder.swaps.swap(prop)

    def _screen(self, prop: str) -> 'int | None':
        """A `TES4Screen_<race>_<name>` screen armor (creatures.screen_armor)."""
        return self.builder.creatures.screen_armor(*prop[len(FALLOUT4_SCREEN_PREFIX):].rsplit('_', 1))

    def _music_type(self, prop: str) -> 'int | None':
        """The music type a script's PlayMusic plays (music.Music.played)."""
        return music_of(self.builder).played(prop)

    def _use_weapon(self, prop: str) -> int:
        """A `TES4UseWeapon_` script UseWeapon package (script_use_weapon)."""
        return use_weapon_package(self.builder.packages, prop, lambda name: self.named_lower().get(name.lower()))

    def _consumed_effect(self, prop: str) -> 'int | None':
        """A `TES4Effect_` FO4 effect of a consumable (Effects.named)."""
        consumables = getattr(self.builder, 'consumables', None)
        return consumables and consumables.effects.named(prop[len(FALLOUT4_EFFECT_PREFIX):])

    def _sound_marker(self, prop: str) -> 'int | None':
        """The marker of a sound a script places (Sounds.marker_named)."""
        name = prop[len(FALLOUT4_SOUND_PREFIX):]
        return _first(source_names(name, fallout4=True), self.builder.sounds.marker_named)

    def _pose(self, prop: str) -> 'int | None':
        """A `TES4Pose_` player seat (poses.Poses)."""
        return self.builder.poses.pose(prop)

    def _family(self, prop: str) -> 'int | None':
        """A `TES4FX_` effect family keyword (script_effects.ScriptEffects.family_named)."""
        return self.effects.family_named(prop)

    def _type_keyword(self, prop: str) -> int:
        """A creature type or biped slot keyword (type_tests.TypeKeywords)."""
        return self.builder.type_keywords.keyword(prop)

    def _global_form(self, prop: str) -> 'int | None':
        """A GlobalVariable property: a dialogue global, a quest-variable or objective mirror, FNV's, else a tested
        region's watch global (region_watch); the player rules ability's Health (HEALTH_GAP)."""
        if prop.startswith(DIALOGUE_GLOBALS):
            return self.global_(prop)
        if prop == HEALTH_GAP:
            return self.globals.get(prop) or self.global_(prop, 'f', PlayerRules(
                self.builder, self.export_dir, self.builder.combat.settings).health())
        mirror = self.mirror_global(prop) if prop.startswith((QVAR_PREFIX, OBJECTIVE_PREFIX)) else None
        watch = getattr(self.builder, 'region_watch', None)
        return mirror or self.builder.globals.get(self.global_names.get(prop)) or (watch and watch.global_of(prop))

    def _list_form(self, prop: str) -> 'int | None':
        """A FormList property: an animation, type or runtime list; an item."""
        return (self.builder.equipment.anim_list(prop) or self.builder.items.type_list(prop)
                or self.builder.package_types.list_form(prop)
                or self.form_list(prop) or self.builder.items.by_name(prop))

    def spell_form(self, prop: str) -> 'int | None':
        """A Spell property: script-effect spell, perk ability, else FO4 addiction."""
        consumables = getattr(self.builder, 'consumables', None)
        return (self.effects.spell(prop) or (self.builder.perks and self.builder.perks.named_ability(prop))
                or (consumables and consumables.addictions.spell(prop)))

    def actor_base(self, name: str) -> 'int | None':
        """The FO4 base of FNV NPC or creature `name` (EditorID, any case), made on demand by the people stage's
        maker (Npcs.actor_form: a template actor for a templated creature) as a placed one's (a base a script only
        names: GetDeadCount on a leveled spawn's base), or before that stage reserved for make_pending; None when it
        does not convert or names none.
        See: docs/fork/fo4_plugin_layout.md#dlc-script-bases
        """
        if name.lower() in self.named_lower():
            return self.named_lower()[name.lower()]
        if self.actor_bases is None:
            self.actor_bases = {r['EditorID'].lower(): r['FormID'] for sig in ('NPC_', 'CREA')
                                for r in export_records(self.export_dir, sig) if r.get('EditorID')}
        found, npcs = self.actor_bases.get(name.lower()), getattr(self.builder, 'npcs', None)
        if found and npcs is None:
            self.pending_actors[found] = reserved_actor(self.builder, int(found, 16))
            return self.pending_actors[found]
        return npcs.actor_form(found) if found else None

    def make_pending(self) -> None:
        """Make the actor bases actor_base() reserved; count those that do not convert (their properties are cleared
        with the dangling ones).
        See: docs/fork/fo4_plugin_layout.md#dlc-script-bases
        """
        for found, reserved in sorted(self.pending_actors.items()):
            made = self.builder.npcs.actor_form(found) == reserved
            self.builder.counts[f'ActorBase property reserved, {"made" if made else "not made"}'] += 1

    def mirror_global(self, name: str) -> 'int | None':
        """A quest-variable or objective mirror global (`TES4QVar_<quest>_<var>`, `TES4Obj<state>_<quest>_<n>`):
        the build's own when written, else written for a quest the build leaves out on the FormID that quest's
        own build gives it (quest_var_globals, objective_globals); None for an unknown objective quest."""
        named = self.named_lower().get(name.lower())
        if named:
            return named
        objective = OBJECTIVE_GLOBAL.match(name)
        if objective is None:
            fid = self.builder.writer.derive_formid(QVAR_SITE, name)
        elif objective[2].lower() in self.quest_ids:
            fid = self.builder.new_id(objective_key(self.quest_ids[objective[2].lower()], int(objective[3]),
                                                    objective[1]))
        else:
            return None
        self.builder.writer.add_record('GLOB', pack_global(fid, name))
        self.named[name] = fid
        self.builder.counts['mirror GLOB of a quest not built'] += 1
        return fid

    def global_(self, name: str, kind: str = 's', value: float = 0.0) -> int:
        """The dialogue global `name` (type `kind`, starting at `value`), written once; its FormID hashed from the
        name."""
        if name not in self.globals:
            self.globals[name] = fid = self.builder.writer.derive_formid(GLOBAL_SITE, name)
            self.builder.writer.add_record('GLOB', pack_global(fid, name, kind, value))
            self.builder.counts['dialogue GLOB'] += 1
        return self.globals[name]

    def speech_need(self, name: str) -> int:
        """Speech challenge threshold global `name` (NEED_GLOBALS), a float starting at first_needs (from the export's
        GMSTs); F3NV_FalloutStandings.RollSpeech sets it as a talk opens and after each challenge.
        See: docs/fork/fo4_pipeline.md#speech-challenges
        """
        if self.speech_needs is None:
            self.speech_needs = first_needs(chance_settings(export_records(self.export_dir, 'GMST')))
        return self.global_(name, 'f', self.speech_needs[name])

    def speech_chance(self, name: str) -> int:
        """Speech challenge chance global `name` (CHANCE_GLOBALS), set with speech_need's.
        See: docs/fork/fo4_dialogue_menu_plan.md#converter
        """
        return self.global_(name, 'f', NO_CHANCE)

    def form_list(self, name: str) -> 'int | None':
        """The helper FormList `name` (RUNTIME_LISTS), written once and empty, the talking-as lists'
        (talking_activators) or the crime-tracking factions (standings' CRIME_LIST); None for other names."""
        if name == TALKING_LISTS_PROPERTY:
            return self.builder.talkers.all_lists
        if name == CRIME_LIST_EDID:
            return crime_list_id(self.builder)
        if name not in RUNTIME_LISTS:
            return None
        if name not in self.globals:
            self.globals[name] = fid = self.builder.writer.derive_formid(GLOBAL_SITE, name)
            self.builder.writer.add_record('FLST', pack_fo4_record('FLST', fid, 0, pack_string_subrecord('EDID', name)))
        return self.globals[name]

    def talk(self, prop: str) -> int:
        """The FormID of the scene a `TES4Talk_<topic>` property starts, reserved once per topic in any case (FNV
        names ignore case); a master's spelling keys it, else its first."""
        if prop not in self.talks:
            same = next((fid for name, fid in self.talks.items() if name.lower() == prop.lower()), None)
            self.talks[prop] = same or self.builder.new_id(
                self.builder.writer.master_ledgers.spelled(MADE_SITE, f'SCEN {prop}'))
        return self.talks[prop]

    def entries(self, scpt: int) -> list:
        """[(name, object properties, value properties)] attaching FNV script `scpt`'s conversion (0: none), filled."""
        name = self.name(scpt) if scpt else None
        self.builder.counts['script not attached'] += 1 if scpt and name is None else 0
        self.used += [name] if name else []
        return [(name, self.properties(name), {})] if name else []

    def vmad(self, scpt: int, extra: tuple = ()) -> bytes:
        """VMAD of script `scpt`'s filled conversion and `extra` entries; b'' if none."""
        entries = self.entries(scpt) + list(extra)
        return object_scripts(entries) if entries else b''

    def message(self, edid: str) -> int:
        """The FO4 MESG for FNV message `edid`, made once; with no text it shows its title (FO4 shows only DESC), its
        control tokens FO4's (controls)."""
        if edid not in self.made_messages:
            rec = self.messages[edid]
            self.made_messages[edid] = self.builder.fnv_id(rec['FormID'])
            if not any('.Condition[' in key for key in rec):
                self._write_message(edid, [])
            elif self.gate_forms is None:
                self.gated_messages.append(edid)
            else:
                self._write_gated(edid, *self.gate_forms)
        return self.made_messages[edid]

    def _write_message(self, edid: str, shows: list) -> None:
        """Write FNV message `edid` as made: its buttons, each shown by its CTDAs in `shows` (b'': always)."""
        rec = self.messages[edid]
        buttons, i = [], 0
        while f'Button[{i}].Text' in rec:
            buttons.append(rec[f'Button[{i}].Text'])
            i += 1
        self.builder.writer.add_record('MESG', pack_mesg(
            self.made_messages[edid], f'FNV_{edid}', rec.get('FULL', ''),
            fo4_controls(rec.get('DESC') or rec.get('FULL', '')), int(rec.get('DNAM', 0)) & MESSAGE_BOX, buttons,
            shows))
        self.builder.counts['MESG'] += 1

    def write_gated_messages(self, forms: dict, script_vars: dict) -> None:
        """Write the messages whose buttons have conditions, once the build's condition forms (`forms`, the dialogue's
        map) and `script_vars` are known; a button whose conditions cannot convert shows always, counted.
        See: docs/fork/fo4_pipeline.md#message-buttons
        """
        self.builder.readables = self.builder.readables or Readables(self.builder)
        self.gate_forms = ({**self.builder.readables.form_map(), **forms}, script_vars)
        for edid in self.gated_messages:
            self._write_gated(edid, *self.gate_forms)

    def _write_gated(self, edid: str, forms: dict, script_vars: dict) -> None:
        """Write gated message `edid`, its buttons' conditions converted against `forms` and the forms they name."""
        rec = self.messages[edid]
        count = sum(1 for key in rec if key.startswith('Button[') and key.endswith('].Text'))
        parts = [conditions_under(rec, f'Button[{i}].') for i in range(count)]
        gates = [{**part, 'ConditionCount': str(len(part))} for part in parts]
        known = {**forms, **condition_forms(self.builder, gates)}
        self._write_message(edid, [self._gate(edid, gate, known, script_vars) for gate in gates])

    def _gate(self, edid: str, gate: dict, known: dict, script_vars: dict) -> bytes:
        """One button's FO4 CTDAs: NEVER_SHOWN when its conditions never pass (a form the build lacks), b'' to show
        it always when they cannot convert (counted, with message `edid`)."""
        settled = settled_by(gate, _kept)
        if settled is None or never_true(settled, known):
            return NEVER_SHOWN
        show = conditions_of(settled, known, script_vars)
        if show is None:
            self.builder.counts[f'message button not gated: {blocker(settled, known, script_vars)} ({edid})'] += 1
        return show or b''
