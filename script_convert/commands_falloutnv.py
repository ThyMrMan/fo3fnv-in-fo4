"""FO3/FNV command handlers whose behaviour depends on the RECEIVER's record.

A row in `FALLOUT_COMMAND_ROWS` renders one template for every call site. A
handler belongs here only where FO3/FNV spell one command against two different
receiver types, or where its output names a property built from its arguments,
which a single template cannot express.

Exported as a plain table rather than through `commands.command`, so this module
imports nothing from `commands` and the two cannot form a cycle.

See: docs/commentary/script_convert.md#getfactionrelation-has-two-receivers
"""

import re

from fo4_import.base.bink import movie_key
from fo4_import.spike.type_tests import BIPED_SLOT_PREFIX, CREATURE_TYPES, WEAPON_SLOT, creature_keyword, equipped_slot
from script_convert.constants import (FALLOUT4_POSE_PREFIX, FALLOUT4_USE_WEAPON_PREFIX, is_player,
                                      fallout4_screen_property, fallout4_swap_property, papyrus_script_name,
                                      safe_property_name, typed_already)
from script_convert.anim_action_falloutnv import anim_action, play_idle
from script_convert.anim_playing_falloutnv import anim_playing
from script_convert.extender_fallout4 import EXTENDER_HANDLERS, list_arg
from script_convert.lambdas_fallout4 import (STAT_EVENTS, ar_foreach, call_after, call_when, main_loop, message_box,
                                             remove_event_handler,
                                             set_event_handler, set_on_crippled_limb, set_on_dying, set_on_fast_travel,
                                             set_on_hit, set_on_key, set_on_menu_click, set_on_menu_event,
                                             set_on_note_added, set_on_quest_complete, set_on_quest_stage,
                                             set_on_stat, set_on_use_aid)
from script_convert.script_helpers import PC_MOVED_CELL
from script_convert.command_rows import ACTOR, COMMAND_ROWS, OBJREF, Cmd
from script_convert.constants_falloutnv import ITEM_TYPE_LISTS, SHOW_NUMBERS
from script_convert.emit.commands import emit_row
from script_convert.message_menus import authored_site
from script_convert.resolve_name import record_formid, record_property
from script_convert.target import (CHARACTER_PROPERTY, CHARACTER_SCRIPT, CONTROLS_PROPERTY, CONTROLS_SCRIPT,
                                   SCRIPT_PACKAGES_PROPERTY, SCRIPT_PACKAGES_SCRIPT, arm_update, av_property,
                                   fallout4_av_name, is_fallout4)
from record_convert.record_types.equipment_falloutnv import WEAPON_ANIM_LISTS

#: The source a rendered PlaySound3D plays at: `Sound.Play(<source>)`.
PLAY_SOURCE = re.compile(r'\.Play\((.+)\)\s*$')
#: Fallout 4's FNV IsActorRefEssential: the reference's essential flag, as SetActorRefEssential sets it.
IS_ESSENTIAL = Cmd('{ref}.IsEssential()', ACTOR, flags='actor_only zero_arg cmp_bool')
#: IsLimbGone with a second number: any body part of the range.
LIMBS_GONE = Cmd('TES4Polyfill.LimbsGone({ref}, {i0}, {i1})', ACTOR, flags='actor_only cmp_bool')
#: KillActor naming a limb.
KILL_LIMB = Cmd('TES4Polyfill.KillLimb({ref}, {a0}, {i1})', ACTOR, flags='actor_only actor_arg')
#: IsPlayerActionActive's numbers to Fallout 4's, where a mine is thrown like a grenade (4 was laying one).
PLAYER_ACTIONS = {'1': 1, '2': 2, '3': 3, '4': 2, '5': 4, '6': 5, '7': 6, '8': 7, '9': 8, '10': 9}
#: The Fallout animation types that are guns and launchers: 3 Pistol (Ballistic) to 9 Launcher.
GUN_ANIM_TYPES = range(3, 10)
#: FNV's achievement for finishing the game in Hardcore, and what stands in for it.
HARDCORE_ACHIEVEMENT = '30'
HARDCORE_REWARD = Cmd('F3NV_Hardcore.Reward(TES4Hardcore)', self_type=('TES4Hardcore', 'F3NV_Hardcore'), max_args=0)
#: Fallout 4's FNV `SetNPCRadio <flag> <station>`: the actor plays the station's program.
NPC_RADIO = Cmd('TES4Polyfill.SetNPCRadio({ref}, {b0}, {p1})', ACTOR, types={1: 'ObjectReference'},
                flags='actor_only')
#: FireWeapon in a pass that moves things: its source may still have to turn.
AIMED_FIRE = Cmd('TES4Polyfill.FireAimed({p0}, {ref}, TES4_GlideRefs, TES4_GlideGoals)', OBJREF, types={0: 'Weapon'})


def faction_relation(ctx, call):
    """`<x>.GetFactionRelation <actor>` -- reaction toward another actor.

    Declines (returns None) for an ACTOR receiver so the row renders the real
    `Actor.GetFactionReaction`; only the FACTION receiver is handled here,
    because Papyrus has no faction-toward-actor read at all.
    """
    ref = call.ref or ''
    fid = ctx.xref.edid_to_formid.get(ref.lower(), '') if ctx.xref else ''
    if not fid or ctx.xref.record_type.get(fid, '') != 'FACT':
        return None
    return ctx.note(f'NE: {ref}.GetFactionRelation - Papyrus has no '
                    f'faction-toward-actor reaction (read as 0)')


#: The radio topic a station's program starts at (StartRadioConversation without a topic).
RADIO_HELLO = 'RadioHello'
#: Quest natives FO4 ignores on a quest not running, where FO3/FNV kept the objective (StartForObjective first).
_OBJECTIVE_SETTERS = ('SetObjectiveDisplayed', 'SetObjectiveCompleted')
#: FO3/FNV command -> Quest native it becomes, the quest argument as receiver.
_QUEST_NATIVES = {
    'setobjectivedisplayed': 'SetObjectiveDisplayed',
    'setobjectivecompleted': 'SetObjectiveCompleted',
    'setobjectivefailed': 'SetObjectiveFailed',
    'getobjectivedisplayed': 'IsObjectiveDisplayed',
    'getobjectivecompleted': 'IsObjectiveCompleted',
    'getobjectivefailed': 'IsObjectiveFailed',
    'setquestdelay': 'RegisterForSingleUpdate',
}
#: Papyrus arguments each native takes after the quest; the engine ignored any further ones the author wrote.
_NATIVE_ARGS = {'SetObjectiveDisplayed': 3, 'SetObjectiveCompleted': 2, 'SetObjectiveFailed': 2}


#: FO3/FNV quest command -> the argument-less Quest native it becomes (ForceActiveQuest: the tracked quest).
_QUEST_CALLS = {'forceactivequest': 'SetActive', 'completeallobjectives': 'CompleteAllObjectives'}
#: Owner record type -> (Cell native setting it as owner, its property type).
_OWNER_SETTERS = {'FACT': ('SetFactionOwner', 'Faction'), 'NPC_': ('SetActorOwner', 'ActorBase')}


#: Quest EditorID (lower) -> frozenset of authored QOBJ indices, per process.
_QUEST_OBJECTIVES: dict = {}


def set_quest_objectives(index: dict) -> None:
    """Install the authored-objective index in this process."""
    _QUEST_OBJECTIVES.clear()
    _QUEST_OBJECTIVES.update(index)


def quest_objective_indices(by_type: dict) -> dict:
    """Quest EditorID (lower) -> frozenset of authored QOBJ indices.

    Only quests that author an Objective[] block appear; a quest absent from
    this map is never second-guessed.
    See: docs/commentary/script_convert.md#fnv-unknown-objective-index
    """
    out = {}
    for rec in by_type.get('QUST', []):
        edid = (rec.get('EditorID') or '').lower()
        count = rec.get('ObjectiveCount')
        if not edid or count is None:
            continue
        idx = set()
        for i in range(int(count or 0)):
            raw = rec.get(f'Objective[{i}].Index')
            if raw is not None:
                try:
                    idx.add(int(raw))
                except (TypeError, ValueError):
                    pass
        if idx:
            out[edid] = frozenset(idx)
    return out


def _unauthored_objective(quest_edid: str, index_src: str) -> bool:
    """True when this quest authors objectives but not THIS index.

    FO3/FNV scripts call objective indices their own quest never defines
    (nVPrimmDeputyConv polls 31 of an authored 10).  Fallout ignored the call;
    Skyrim logs "unknown quest objective N" on every one, and these sit in
    GameMode polls.  Unknown quest or non-literal index -> never suppressed.
    """
    authored = _QUEST_OBJECTIVES.get(quest_edid.lower())
    if not authored:
        return False
    src = (index_src or '').strip()
    return src.isdigit() and int(src) not in authored


def quest_native(ctx, call):
    """`<cmd> <quest> <args...>` -- Papyrus makes the quest the receiver.

    The quest property keeps a type it already has (a TES4_<script> class
    answers these natives and its variable reads need that type).
    See: docs/commentary/script_convert.md#fnv-objective-commands
    """
    parts = ctx.arg_srcs()
    if len(parts) < 2:
        return None
    quest_edid = parts[0].strip()
    native = _QUEST_NATIVES[call.name]
    if (native != 'RegisterForSingleUpdate'
            and _unauthored_objective(quest_edid, parts[1])):
        return ctx.note(f'{call.name} {quest_edid} {parts[1].strip()} - '
                        f'{quest_edid} authors no such objective')
    prop = safe_property_name(quest_edid)
    if not typed_already(ctx.sc.property_refs, prop):
        ctx.sc.property_refs[prop] = 'Quest'
    args = ', '.join(call.arg(i) for i in range(1, min(len(parts), 1 + _NATIVE_ARGS.get(native, 1))))
    if native == 'RegisterForSingleUpdate':
        return _quest_delay(ctx, quest_edid, prop, args)
    started = (f'TES4Polyfill.StartForObjective({prop})\n  '
               if is_fallout4() and native in _OBJECTIVE_SETTERS else '')
    return f'{started}{prop}.{native}({args})' + _objective_mirror(ctx, call, quest_edid, parts)


def quest_call(ctx, call):
    """`<cmd> <quest>` -- the Quest native _QUEST_CALLS names, no arguments, on the quest."""
    parts = ctx.arg_srcs()
    if not parts:
        return None
    prop = safe_property_name(parts[0].strip())
    if not typed_already(ctx.sc.property_refs, prop):
        ctx.sc.property_refs[prop] = 'Quest'
    return f'{prop}.{_QUEST_CALLS[call.name]}()'


def cell_ownership(ctx, call):
    """`SetCellOwnership <cell> [owner]` -- Cell.SetFactionOwner for a faction, SetActorOwner for an NPC or, with
    no owner, the player (as FO3/FNV gave the cell to the player); None (a note) for any other owner."""
    parts = [p.strip() for p in ctx.arg_srcs()]
    if not parts:
        return None
    cell = safe_property_name(parts[0])
    ctx.sc.property_refs.setdefault(cell, 'Cell')
    if len(parts) < 2:
        return f'{cell}.SetActorOwner(Game.GetPlayer().GetActorBase())'
    fid = ctx.xref.edid_to_formid.get(parts[1].lower(), '') if ctx.xref else ''
    setter = _OWNER_SETTERS.get(ctx.xref.record_type.get(fid, '') if fid else '')
    if setter is None:
        return None
    owner = safe_property_name(parts[1])
    kind = ctx.sc.property_refs.setdefault(owner, setter[1])
    base = '.GetActorBase()' if setter[1] == 'ActorBase' and kind not in ('ActorBase', 'Form') else ''
    return f'{cell}.{setter[0]}({owner}{base})'


def _quest_delay(ctx, quest_edid: str, prop: str, secs: str) -> str:
    """SetQuestDelay: Fallout 4's quest script keeps the delay (assemble._quest_delay); else guarded timer.
    See: docs/fork/performance.md#papyrus
    """
    script = ctx.xref.get_quest_script_type(quest_edid) if ctx.xref else 'Quest'
    if is_fallout4() and script != 'Quest':
        return f'{script}.TES4SetDelay({prop} as {script}, {secs})'
    if is_fallout4():
        return f'If {prop}\n  {arm_update(secs, f"{prop}.")}\nEndIf'
    return arm_update(secs, f'{prop}.')


def _mirror_values(name: str, flag: str, value: str) -> dict:
    """{state: Papyrus value} an objective command sets; completing also displays."""
    if name == 'setobjectivedisplayed':
        return {'Shown': value}
    return {'Done': value, **({'Shown': '1'} if flag not in ('0', '') else {})}


def _objective_mirror(ctx, call, quest_edid: str, parts: list) -> str:
    """The SetValue lines keeping this objective's condition globals in step, or ''.

    See: docs/commentary/record_convert_conditions.md#fallout-objective-conditions
    """
    index = parts[1].strip()
    if call.name not in ('setobjectivecompleted', 'setobjectivedisplayed') or not index.isdigit():
        return ''
    globs = ctx.objective_globals.get((quest_edid.lower(), int(index)), {})
    flag = parts[2].strip() if len(parts) > 2 else '1'
    value = call.arg(2) if len(parts) > 2 else '1'
    out = ''
    for state, setting in _mirror_values(call.name, flag if flag.isdigit() else '', value).items():
        if state in globs:
            ctx.sc.property_refs.setdefault(globs[state], 'GlobalVariable')
            out += f'\n  {globs[state]}.SetValue({setting})'
    return out


def show_message(ctx, call):
    """`ShowMessage <MESG> ...` -- a buttoned MESG is a menu: Show() parks
    this thread and the pick feeds the script's GetButtonPressed poll.

    Declines (None) so the row renders a plain Show() unless the MESG is one
    of this script's planned button sites (message_menus.button_messages).
    On Fallout 4 the script's only box, when it picks the player's sex, is
    answered from the sex FO4's character creation set (TES4Polyfill.SexButton).
    See: docs/commentary/script_convert.md#fnv-showmessage-menus
    """
    name = authored_site(ctx.message_menus, ctx.sc.edid,
                         call.source(0).strip() if len(call) else '')
    if not name:
        return None
    ctx.sc.uses_msg_buttons = True
    if is_fallout4() and ctx.sc.sex_buttons and len(ctx.message_menus[ctx.sc.edid.lower()]) == 1:
        return 'TES4_MsgButton = TES4Polyfill.SexButton(%d, %d)' % ctx.sc.sex_buttons
    mesg = safe_property_name(name)
    ctx.sc.property_refs[mesg] = 'Message'
    numbers = ''.join(f', {call.arg(i)}' for i in range(1, min(len(call), SHOW_NUMBERS + 1)))
    return f'TES4_MsgButton = TES4_ShowMsg({mesg}{numbers})'


#: TES4 command name -> handler, merged into `commands.REGISTRY`.
def weapon_anim_type(ctx, call) -> str:
    """`<actor>.GetWeaponAnimType`: the Fallout animation type of the equipped weapon.

    Each type's weapons are a FormList the importer writes, so the value is
    the sum of each type times whether its list holds the weapon; no weapon
    reads 0, Hand to Hand, as in Fallout. Skyrim's own weapon types number
    differently (a converted rifle is a crossbow).
    See: docs/commentary/script_convert.md#fallout-weapon-anim-type
    """
    ref = ctx._convert_ref(call.ref, call.extends, as_receiver=True) if call.ref else \
        ctx._self_reference(call.extends)
    weapon = f'({ref} as Actor).GetEquippedWeapon()'
    for name in WEAPON_ANIM_LISTS.values():
        ctx.sc.property_refs[name] = 'FormList'
    terms = (f'{kind} * ({name}.HasForm({weapon}) as Int)' for kind, name in WEAPON_ANIM_LISTS.items())
    return '(' + ' + '.join(terms) + ')'


def weapon_ranged(ctx, call):
    """`IsWeaponRanged <weapon>`: whether its Fallout animation type is a gun's or a launcher's.
    See: docs/commentary/script_convert.md#fallout-weapon-anim-type
    """
    if not (is_fallout4() and len(call)):
        return None
    lists = [WEAPON_ANIM_LISTS[kind] for kind in GUN_ANIM_TYPES]
    ctx.sc.property_refs.update(dict.fromkeys(lists, 'FormList'))
    return '(' + ' || '.join(f'{name}.HasForm({call.arg(0)})' for name in lists) + ')'


def _open_state_target(ctx, call) -> str:
    """The receiver of an open-state command, `Self` when bare."""
    return ctx._resolve_objref_ref(call.ref, call.extends) if call.ref else 'Self'


def get_open_state(ctx, call):
    """FO3/FNV GetOpenState, two-state activators included; declines elsewhere.

    See: docs/commentary/script_convert.md#two-state-activators
    """
    if not (ctx.xref and ctx.xref.is_fallout()):
        return None
    return f'TES4_TwoStateActivator.OpenState({_open_state_target(ctx, call)})'


def pc_moved_cell(ctx, call):
    """JIP GetPCMovedCell on Fallout 4: the script's TES4_PCMovedCell().
    See: docs/fork/nvse_script_language.md#script-helpers
    """
    return f'{PC_MOVED_CELL}()' if is_fallout4() else None


def set_open_state(ctx, call):
    """FO3/FNV SetOpenState and SetDefaultOpen, two-state activators included; declines elsewhere.

    See: docs/fork/nvse_script_language.md#default-open
    """
    if not (ctx.xref and ctx.xref.is_fallout()):
        return None
    arg = call.arg(0)
    state = {'0': 'false', '1': 'true'}.get(arg.strip(), f'({arg} != 0)')
    return f'TES4_TwoStateActivator.SetOpenState({_open_state_target(ctx, call)}, {state})'


def sound_at(ctx, call):
    """Fallout 4 PlaySound3D: plays only while its source's 3D is loaded, as FO3/FNV's played nothing at an unloaded
    reference where Fallout 4 logs "has no 3D"; declines elsewhere.
    See: docs/fork/fo4_pipeline.md#unloaded-sound
    """
    if not is_fallout4():
        return None
    play = emit_row(ctx, COMMAND_ROWS['playsound3d'], call.ref, call.raw_name, call.src, call.extends)
    source = PLAY_SOURCE.search(play)
    if not source or source.group(1) == 'None':
        return play
    return '\n  '.join([f'If {loaded_3d(source.group(1))}', f'  {play}', 'EndIf'])


def apply_imod(ctx, call):
    """FNV imod/ApplyImageSpaceModifier of a modifier with a sound of its own, on Fallout 4, whose modifiers have
    none: applied, then the sound played; declines for any other.
    See: docs/fork/fo4_pipeline.md#imod-sounds
    """
    found = ctx.xref.imod_sounds.get(call.source(0, '').strip().lower()) if ctx.xref and is_fallout4() else None
    sound = ctx.xref.formid_to_edid.get(found) if found else None
    if not sound:
        return None
    applied = emit_row(ctx, COMMAND_ROWS['imod'], call.ref, call.raw_name, call.src, call.extends)
    return f'{applied}\n{record_property(ctx, sound)}.Play(Game.GetPlayer())'


def loaded_3d(obj: str) -> str:
    """Fallout 4: `obj` has 3D, waiting out a load under way (EnableNoWait)."""
    return f'TES4Polyfill.Has3D({obj})'


def enable_child(ctx, call):
    """FO3/FNV Enable or Disable on a reference with an enable parent: nothing, as in the source, where the parent
    alone sets its state (Fallout 4 logs an error for the call); declines elsewhere.
    See: docs/fork/fo4_pipeline.md#enable-children
    """
    xref = ctx.xref if ctx.xref and ctx.xref.is_fallout() else None
    if not (xref and call.ref and xref.edid_to_formid.get(call.ref.lower()) in xref.enable_children):
        return None
    return ctx.note(f'NE: {call.written()} - its enable parent sets its state')


def creature_type(ctx, call):
    """FNV `GetIsCreatureType <n>` on Fallout 4: the actor's creature type keyword (HasKeyword, as the build
    stamps it); declines elsewhere or for a type number the enum lacks.
    See: docs/fork/script_markers.md#creature-type
    """
    kind = call.arg(0).strip()
    if not is_fallout4() or not kind.isdigit() or int(kind) >= len(CREATURE_TYPES):
        return None
    keyword = creature_keyword(int(kind))
    row = Cmd(f'{{ref}}.HasKeyword({keyword})', ACTOR, self_type=(keyword, 'Keyword'),
              flags='actor_only cmp_bool', max_args=0)
    return emit_row(ctx, row, call.ref, call.raw_name, '', call.extends)


def equipped_object(ctx, call):
    """FNV `GetEquippedObject <slot>` on Fallout 4: the weapon slot's GetEquippedWeapon, another biped slot's
    F3NV_Items.EquippedIn (the armor the build marks with that slot's keyword); declines elsewhere.
    See: docs/fork/fo4_perks.md#biped-slots
    """
    if not is_fallout4():
        return None
    slot = equipped_slot(call.arg(0))
    if slot is None:
        return ctx.note(f'NE: GetEquippedObject {call.arg(0).strip()} - the slot must be a number', 'None')
    keyword = f'{BIPED_SLOT_PREFIX}{slot}'
    row = (Cmd('{ref}.GetEquippedWeapon()', ACTOR, flags='actor_only', max_args=0) if slot == WEAPON_SLOT else
           Cmd(f'F3NV_Items.EquippedIn({{ref}}, {keyword})', ACTOR, self_type=(keyword, 'Keyword'),
               flags='actor_only', max_args=0))
    return emit_row(ctx, row, call.ref, call.raw_name, '', call.extends)


def dlc_installed(ctx, call):
    """FNV `IsDLCInstalled "<name>"` on Fallout 4: Game.IsPluginInstalled of the name's plugin (spaces dropped,
    `.esm`: "Tribal Pack" is TribalPack.esm); declines elsewhere or without a name.
    See: docs/fork/script_markers.md#creature-type
    """
    name = call.arg(0).strip().strip('"').replace(' ', '')
    if not is_fallout4() or not name:
        return None
    row = Cmd(f'Game.IsPluginInstalled("{name}.esm")', flags='cmp_bool', max_args=0)
    return emit_row(ctx, row, call.ref, call.raw_name, '', call.extends)


def add_achievement(ctx, call):
    """FNV's ending `AddAchievement 30` (finished always in Hardcore) on Fallout 4: the Hardcore quest's notice, none
    without the quest; any other achievement declines.
    See: docs/fork/fo4_hardcore.md#built
    """
    if not is_fallout4() or call.arg(0).strip() != HARDCORE_ACHIEVEMENT:
        return None
    return emit_row(ctx, HARDCORE_REWARD, call.ref, call.raw_name, '', call.extends)


def is_essential(ctx, call):
    """FNV IsActorRefEssential on Fallout 4: IsEssential(); declines elsewhere."""
    if not is_fallout4():
        return None
    return emit_row(ctx, IS_ESSENTIAL, call.ref, call.raw_name, '', call.extends)


def limbs_gone(ctx, call):
    """FNV `IsLimbGone <first> <last>` on Fallout 4; declines for one limb."""
    if not is_fallout4() or len(call) < 2:
        return None
    return emit_row(ctx, LIMBS_GONE, call.ref, call.raw_name, '', call.extends)


def kill_limb(ctx, call):
    """FO3/FNV `KillActor <killer> <limb>` on Fallout 4: the kill, and the limb burst; declines without a limb.
    See: docs/fork/fo4_pipeline.md#kill-limb
    """
    if not is_fallout4() or len(call) < 2:
        return None
    return emit_row(ctx, KILL_LIMB, call.ref, call.raw_name, '', call.extends)


def player_action(ctx, call):
    """FO3/FNV `IsPlayerActionActive <action>` by Fallout 4's number.
    See: docs/fork/fo4_pipeline.md#engine-checks
    """
    action = PLAYER_ACTIONS.get(call.source(0).strip()) if is_fallout4() else None
    return action and f'TES4Polyfill.EngineCheck(Game.GetPlayer(), "IsPlayerActionActive", None, {action})'


def broadcast_state(ctx, call):
    """FNV Get/SetBroadcastState on a radio station on Fallout 4: TES4Polyfill's, the station reference's enabled
    state (a disabled transmitter broadcasts nothing); declines elsewhere.
    See: docs/fork/fo4_radio.md#broadcast-state
    """
    if not is_fallout4():
        return None
    target = _open_state_target(ctx, call)
    if call.name == 'getbroadcaststate':
        return f'TES4Polyfill.GetBroadcastState({target})'
    if not len(call):
        return None
    return f'TES4Polyfill.SetBroadcastState({target}, ({call.arg(0)}) != 0)'


def start_radio_conversation(ctx, call):
    """FO3/FNV StartRadioConversation on a radio station on Fallout 4: its program starts at the topic, named by
    its EditorID (RadioHello when none); declines elsewhere.
    See: docs/fork/fo4_radio.md#start-radio-conversation
    """
    if not is_fallout4():
        return None
    parts = ctx.arg_srcs()
    topic = parts[0].strip().split()[0] if parts and parts[0].strip() else RADIO_HELLO
    return f'TES4Polyfill.StartRadioConversation({_open_state_target(ctx, call)}, "{topic}")'


def npc_radio(ctx, call):
    """FO3/FNV SetNPCRadio on Fallout 4: the actor plays the station (a receiver placed at it); declines elsewhere.
    See: docs/fork/fo4_radio.md#npc-radio
    """
    if not is_fallout4() or len(call) < 2:
        return None
    return emit_row(ctx, NPC_RADIO, call.ref, call.raw_name, '', call.extends)


def fire_weapon(ctx, call):
    """FireWeapon on Fallout 4 in a pass that moves things: aimed first; declines elsewhere.
    See: docs/fork/fo4_pipeline.md#aimed-fire
    """
    if not is_fallout4() or not ctx.sc.glide_secs:
        return None
    return emit_row(ctx, AIMED_FIRE, call.ref, call.raw_name, call.src, call.extends)


def swap_texture(ctx, call):
    """FNV `SwapTexture <ref> "<node>" "<texture>"` on Fallout 4: TES4Polyfill.SwapMaterial (F4SE) with its MatSwap.

    The importer writes each MatSwap from the property's name (fallout4_swap_property); declines elsewhere.
    See: docs/fork/fo4_spikes.md#spike-2-vcg01
    """
    if not is_fallout4() or len(call) < (2 if call.ref else 3):
        return None
    first = 0 if call.ref else 1
    ref = _open_state_target(ctx, call) if call.ref else call.arg(0)
    prop = fallout4_swap_property(call.source(first).strip('"'), call.source(first + 1).strip('"'))
    ctx.sc.property_refs[prop] = 'MatSwap'
    return f'TES4Polyfill.SwapMaterial({ref}, {prop})'


def securitron_expression(ctx, call):
    """FNV `SetSecuritronExpression <ref> <face> <expression>` on Fallout 4: the reference equips that face's screen
    armor (the importer makes it from the property's name, fallout4_screen_property); declines elsewhere.

    See: docs/fork/fo4_own_rig.md#expressions
    """
    first = 0 if call.ref else 1
    if not is_fallout4() or len(call) < first + 2:
        return None
    ref = _open_state_target(ctx, call) if call.ref else call.arg(0)
    prop = fallout4_screen_property(call.source(first).strip('"'), call.source(first + 1).strip('"'))
    ctx.sc.property_refs[prop] = 'Armor'
    return f'({ref} as Actor).EquipItem({prop}, true, true)'


def player_package(ctx, call):
    """FO3/FNV `player.AddScriptPackage <package>` / `RemoveScriptPackage` on Fallout 4: HoldPlayer / ReleasePlayer.

    FO4 runs no package on the player; the importer fills the `TES4Pose_<package>` ObjectReference property with
    the seat that package becomes, or leaves it empty. Declines for other receivers and targets.
    See: docs/fork/fo4_spikes.md#spike-2-vcg01
    """
    if not is_fallout4() or not is_player(call.ref):
        return None
    ctx.sc.property_refs[CONTROLS_PROPERTY] = CONTROLS_SCRIPT
    if call.name == 'removescriptpackage' or not len(call):
        return f'{CONTROLS_PROPERTY}.ReleasePlayer()'
    prop = FALLOUT4_POSE_PREFIX + safe_property_name(call.source(0).strip('"'))
    ctx.sc.property_refs[prop] = 'ObjectReference'
    return f'{CONTROLS_PROPERTY}.HoldPlayer({prop})'


def add_script_package(ctx, call):
    """FO3/FNV `<actor>.AddScriptPackage <package>` on Fallout 4: the player's is player_package's; one using a
    potion the actor carries (a Stealth Boy) is TES4Polyfill.UseCarried of it. Declines any other.
    See: docs/fork/fo4_pipeline.md#script-package-item
    """
    held = player_package(ctx, call)
    if held or not is_fallout4() or not len(call):
        return held
    item = ctx.xref.pack_item.get(record_formid(ctx, call.source(0).strip('"'))[0], '')
    if ctx.xref.record_type.get(item) != 'ALCH':
        return None
    row = Cmd(f'TES4Polyfill.UseCarried({{ref}}, {record_property(ctx, ctx.xref.formid_to_edid[item])})', ACTOR,
              flags='actor_only', max_args=0)
    return emit_row(ctx, row, call.ref, call.raw_name, '', call.extends)


def use_weapon(ctx, call):
    """FNV `<actor>.UseWeapon <weapon> <stand at> <target> <shots> [crouch] [hold] [always hit] [no damage]` on
    Fallout 4: TES4Polyfill.UseWeapon gives the actor the package the importer builds from the call
    (FALLOUT4_USE_WEAPON_PREFIX: the arguments but the target, which the package reads as a linked ref). Declines
    elsewhere or short of four arguments.
    See: docs/fork/fo4_pipeline.md#script-use-weapon
    """
    if not is_fallout4() or len(call) < 4:
        return None
    actor = ctx._convert_ref(call.ref, call.extends, as_receiver=True) if call.ref else \
        ctx._self_reference(call.extends)
    kept = [call.source(i).strip('"') for i in range(len(call)) if i != 2][:7]
    prop = FALLOUT4_USE_WEAPON_PREFIX + '__'.join(_number_or_name(a) for a in kept)
    ctx.sc.property_refs[prop] = 'Package'
    ctx.sc.property_refs[SCRIPT_PACKAGES_PROPERTY] = SCRIPT_PACKAGES_SCRIPT
    return (f'TES4Polyfill.UseWeapon({actor} as Actor, {call.arg(2)} as ObjectReference, {prop}, '
            f'{SCRIPT_PACKAGES_PROPERTY})')


def _number_or_name(arg: str) -> str:
    """A UseWeapon argument in its property name: a number as a whole, at least 0; a name as a property's."""
    try:
        return str(max(int(float(arg)), 0))
    except ValueError:
        return safe_property_name(arg)


def tag_skill(ctx, call):
    """FNV `IsPlayerTagSkill <skill>` and `SetPlayerTagSkill <skill> <slot>` on Fallout 4, on the skill's ActorValue:
    F3NV_CharacterEvents' IsTagged, and its SuggestTag (tagged ahead of the tag menu, which the player may still
    change; FNV's slot is the menu's order). The tag menu is our level-up menu's (F3NV_CharacterRules).
    See: docs/fork/fo4_level_up_plan.md#tags
    """
    if not is_fallout4() or not len(call):
        return None
    raw = call.source(0).strip('"')
    if not re.fullmatch(r'\w+', raw):
        return ctx.note(call.written())
    prop = av_property(fallout4_av_name(raw) or raw)
    ctx.sc.property_refs[prop] = 'ActorValue'
    ctx.sc.property_refs[CHARACTER_PROPERTY] = CHARACTER_SCRIPT
    method = 'SuggestTag' if call.name == 'setplayertagskill' else 'IsTagged'
    return f'{CHARACTER_PROPERTY}.{method}({prop})'


#: FO3/FNV PlayBink's optional flags after the file -- interruptible, mute audio, pause music, letterbox -- defaults.
_BINK_FLAG_DEFAULTS = ('0', '1', '1', '1')


def _flag(call, n: int, default: str) -> str:
    """Argument `n` as a Papyrus Bool under FO3/FNV's nonzero-is-true, `default` when absent."""
    raw = call.source(n).strip() if len(call) > n else default
    if raw.lstrip('-').replace('.', '', 1).isdigit():
        return 'true' if float(raw) else 'false'
    return f'({call.arg(n)} != 0)'


def play_bink(ctx, call):
    """FO3/FNV `PlayBink "<movie>" [flags]` on Fallout 4: Game.PlayBink with the same flags, for a shipped movie only.

    Fallout 4 hangs on a movie it cannot find, so a call naming one the build
    does not ship (ctx.xref.movies) is dropped. Declines elsewhere.
    See: docs/fork/bink_movies.md#plan
    """
    if not is_fallout4() or not len(call):
        return None
    movie = call.source(0).strip().strip('"')
    if movie_key(movie) not in ctx.xref.movies:
        return ctx.note(f'{call.written()} - movie not shipped (a missing movie hangs Fallout 4)')
    flags = ', '.join(_flag(call, n, default) for n, default in enumerate(_BINK_FLAG_DEFAULTS, 1))
    return f'Game.PlayBink("{movie.replace(chr(92), chr(92) * 2)}", {flags})'


def enter_trigger(ctx, call):
    """`<trigger>.EnterTrigger <actor>`: the trigger script's OnTriggerEnter, called with the actor.

    Only for a script that authors OnTriggerEnter and no OnTrigger: an OnTrigger
    body becomes a loop that waits for a leave event a forced entry never sends.
    See: docs/fork/script_markers.md#entertrigger
    """
    edid = ctx.xref.record_script_edid(call.ref or '') if ctx.xref else ''
    if not edid or ctx.xref.trigger_blocks.get(edid.lower()) != frozenset({'ontriggerenter'}):
        return ctx.note(f'TODO: {call.written()} - no script with only an OnTriggerEnter block')
    actor, src = call.arg(0, 'None'), call.source(0, '').strip()
    if src.isidentifier() and actor == src:
        ctx.sc.property_refs.setdefault(src, 'ObjectReference')
    ref = ctx._resolve_objref_ref(call.ref, call.extends)
    return f'({ref} as {papyrus_script_name(edid)}).OnTriggerEnter({actor})'


def remove_all_typed_items(ctx, call):
    """FO3/FNV `[from.]RemoveAllTypedItems <to> [keepOwner] [silent] [type] [except]` on Fallout 4.

    TES4Polyfill.RemoveAllTypedItems moves the build's list of the type code's
    items (ITEM_TYPE_LISTS), all items for type 0, minus the except list.
    A type code that is not a literal inventory type stays a note; declines
    off Fallout 4, which has no type lists.
    See: docs/fork/script_markers.md#removealltypeditems
    """
    if not is_fallout4() or not len(call):
        return None
    code = call.source(3, '0').strip()
    if not code.isdigit() or (int(code) and int(code) not in ITEM_TYPE_LISTS):
        return ctx.note(f'{call.written()} - type {code} is not an inventory type code')
    types = 'None'
    if int(code):
        types = ITEM_TYPE_LISTS[int(code)]
        ctx.sc.property_refs[types] = 'FormList'
    target, src = call.arg(0, 'None'), call.source(0, '').strip()
    if src.isidentifier() and target == src:
        ctx.sc.property_refs.setdefault(src, 'ObjectReference')
    source = ctx._resolve_objref_ref(call.ref, call.extends)
    return (f'TES4Polyfill.RemoveAllTypedItems({source}, {target}, {_flag(call, 1, "0")}, {_flag(call, 2, "0")}, '
            f'{int(code)}, {types}, {list_arg(ctx, call, 4)})')


#: FNV AddItem with a form list on Fallout 4: every form in the list (FO4's AddItem rejects lists).
ADD_LIST = Cmd('F3NV_Items.AddList({ref}, {p0}, {i1}, {b2})', OBJREF, types={0: 'FormList'},
               defaults={1: '1', 2: '0'})


def add_item(ctx, call):
    """FNV `AddItem <list> <count>` on Fallout 4: F3NV_Items.AddList; declines for any other item or game.
    See: docs/fork/fo4_pipeline.md#form-list-items
    """
    item = call.source(0, '').strip()
    if not is_fallout4() or not item or ctx.xref.get_base_signature(item) != 'FLST':
        return None
    return emit_row(ctx, ADD_LIST, call.ref, call.raw_name, '', call.extends)


FALLOUT_HANDLERS = {'getfactionrelation': faction_relation,
                    'fireweapon': fire_weapon,
                    'additem': add_item,
                    'removealltypeditems': remove_all_typed_items,
                    'entertrigger': enter_trigger,
                    'getanimaction': anim_action,
                    'isanimplaying': anim_playing,
                    'playidle': play_idle,
                    'playidleex': play_idle,
                    'getpcmovedcell': pc_moved_cell,
                    **dict.fromkeys(('callafterseconds', 'callafterframes', 'callafter',
                                     'callafter_old', 'callafterseconds_old'), call_after),
                    **dict.fromkeys(('callwhen', 'callwhen_old'), call_when),
                    'ar_foreach': ar_foreach,
                    **dict.fromkeys(('seteventhandler', 'seteventhandleralt'), set_event_handler),
                    'removeeventhandler': remove_event_handler,
                    'setonnoteaddedeventhandler': set_on_note_added,
                    'setonuseaiditemeventhandler': set_on_use_aid,
                    'setonhiteventhandler': set_on_hit,
                    'setoncrippledlimbeventhandler': set_on_crippled_limb,
                    'setonfasttraveleventhandler': set_on_fast_travel,
                    **dict.fromkeys(STAT_EVENTS, set_on_stat),
                    'setondyingeventhandler': set_on_dying,
                    'setonqueststageeventhandler': set_on_quest_stage,
                    'setjohnnyoncompletequesteventhandler': set_on_quest_complete,
                    'setonmenuopeneventhandler': set_on_menu_event,
                    'setonmenucloseeventhandler': set_on_menu_event,
                    'setonmenuclickeventhandler': set_on_menu_click,
                    **dict.fromkeys(('setonkeydowneventhandler', 'setonkeyupeventhandler',
                                     'setoncontroldowneventhandler', 'setoncontrolupeventhandler',
                                     'setontriggerdowneventhandler', 'setontriggerupeventhandler'), set_on_key),
                    **dict.fromkeys(('setgamemainloopcallback', 'sgmlc'), main_loop),
                    'messageboxexalt': message_box,
                    **EXTENDER_HANDLERS,
                    'playbink': play_bink,
                    'isplayertagskill': tag_skill,
                    'setplayertagskill': tag_skill,
                    'useweapon': use_weapon,
                    'addscriptpackage': add_script_package,
                    'removescriptpackage': player_package,
                    'getopenstate': get_open_state,
                    'setopenstate': set_open_state,
                    'setdefaultopen': set_open_state,
                    'getweaponanimtype': weapon_anim_type,
                    'isweaponranged': weapon_ranged,
                    'showmessage': show_message,
                    'swaptexture': swap_texture,
                    'getbroadcaststate': broadcast_state,
                    'addachievement': add_achievement,
                    'isactorrefessential': is_essential,
                    'islimbgone': limbs_gone,
                    'isplayeractionactive': player_action,
                    **dict.fromkeys(('kill', 'killactor'), kill_limb),
                    'getiscreaturetype': creature_type,
                    'isdlcinstalled': dlc_installed,
                    'getequippedobject': equipped_object,
                    'setbroadcaststate': broadcast_state,
                    'startradioconversation': start_radio_conversation,
                    'setnpcradio': npc_radio,
                    'setsecuritronexpression': securitron_expression,
                    'setcellownership': cell_ownership,
                    'playsound3d': sound_at,
                    **dict.fromkeys(('imod', 'applyimagespacemodifier'), apply_imod),
                    'enable': enable_child,
                    'disable': enable_child,
                    **{name: quest_call for name in _QUEST_CALLS},
                    **{name: quest_native for name in _QUEST_NATIVES}}
