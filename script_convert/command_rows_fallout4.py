"""Fallout 4's rows for the commands whose Skyrim row emits a call Fallout 4 lacks.

Keyed by the Skyrim `Cmd` itself, so every spelling that shares a row takes
the Fallout 4 row too; `emit_row` picks it when Fallout 4 is the target.
Actor values are ActorValue form properties (`target.av_property`) declared
through `self_type`; behavior-graph events go through PlayAnimation. Where
Fallout 4 has FO3/FNV's own feature the row uses it (RewardXP is the native
RewardPlayerXP, through TES4Polyfill.RewardXP, which traces who gave it); the character menus, which Skyrim sends as SKSE mod events,
become one custom event from the F3NV_CharacterEvents helper. IsAnimPlaying is the
anim_playing_falloutnv handler's, not a row. IsPlayerInRegion reads
the region's watch global (fo4_regions.md#built); GetTalkedToPC the TalkedToPC helper value (fo4_pipeline.md#talked-to-pc);
IsHardcore, IsAlwaysHardcore and SetHardcore the game's Hardcore quest (fo4_hardcore.md#built);
IncrementScriptedChallenge the game's challenges quest (fo4_pipeline.md#challenges); the casino
openers, GetCasinoWinningsLevel and AddCardToPlayer the casino bank (fo4_casino_plan.md#records-built);
EvaluatePackage ends an NPC chat its new package ends (fo4_pipeline.md#evp-ends-npc-chats);
SendAssaultAlarm records its crime and StopCombatAlarmOnActor ends the player's (fallout_crime_and_aggression.md#how-long).

See: docs/fork/fo4_spikes.md#spike-3-target
"""

import re

from script_convert.command_rows import ACTOR, AV, COMMAND_ROWS, MAP, OBJREF, RAW, Cmd
from script_convert.constants_falloutnv import ENEMY_LIST
from script_convert.target import (CHARACTER_PROPERTY, CHARACTER_SCRIPT, CONTROLS_PROPERTY, CONTROLS_SCRIPT,
                                   HEALTH_RESET, SCRIPT_PACKAGES_PROPERTY, SCRIPT_PACKAGES_SCRIPT, STANDINGS_PROPERTY,
                                   STANDINGS_SCRIPT, av_property, is_fallout4)

#: The script-package quest a converted script reaches (Cmd self_type).
SCRIPT_PACKAGES = (SCRIPT_PACKAGES_PROPERTY, SCRIPT_PACKAGES_SCRIPT)


def _av(name: str) -> tuple:
    """`self_type` declaring the ActorValue property for actor value `name`."""
    return av_property(name), 'ActorValue'


#: The FO4 helper quest sending FO3/FNV's character menus as a custom event.
_CHARACTER = (CHARACTER_PROPERTY, CHARACTER_SCRIPT)
#: The FO4 helper quest holding the shared InputEnableLayer (controls, fast travel).
_CONTROLS = (CONTROLS_PROPERTY, CONTROLS_SCRIPT)
#: FNV's Hardcore mode: the game plugin's quest (fo4_import/spike/hardcore.py), filled by name.
_HARDCORE = ('TES4Hardcore', 'F3NV_Hardcore')
#: FNV's challenges: the game plugin's counting quest (fo4_import/spike/challenges.py HUB_PROPERTY), filled by name.
_CHALLENGES = ('TES4Challenges', 'F3NV_Challenges')
#: FNV's casino bank (fo4_import/casino/records.py), filled by name; a casino (CSNO) is its F3NV_CasinoData quest.
_CASINO, _CASINO_DATA = ('TES4Casino', 'F3NV_Casino'), {0: 'F3NV_CasinoData'}
#: FNV's recipe menu (fo4_import/spike/crafting.py PROPERTY), filled by name; a recipe category is its keyword.
_RECIPE_MENU = ('TES4RecipeMenu', 'F3NV_RecipeMenu')


def _casino_game(game: int) -> Cmd:
    """An FNV casino opener as the bank's Open(`game`, casino, min, max, min won)."""
    return Cmd(f'{_CASINO[0]}.Open({game}, {{p0}}, {{i1}}, {{i2}}, {{i3}})', types=_CASINO_DATA, self_type=_CASINO,
               defaults={1: '1', 2: '200', 3: '0'})


def _menu(kind: str, value: str = '{f0}', **row) -> Cmd:
    """A character-menu command as F3NV_CharacterEvents.Menu(kind, value)."""
    return Cmd(f'{_CHARACTER[0]}.Menu("{kind}", {value})', self_type=_CHARACTER, **row)


#: FO3/FNV commands with a Fallout 4 native of the same meaning (docs/fork/fo4_plan_script_functions.md#decision-table).
_NATIVES = {
    'setcombatstyle': Cmd('{ref}.SetCombatStyle({p0})', ACTOR, types={0: 'CombatStyle'}, flags='actor_only'),
    'setcs': Cmd('{ref}.SetCombatStyle({p0})', ACTOR, types={0: 'CombatStyle'}, flags='actor_only'),
    'setcellpublicflag': Cmd('{p0}.SetPublic({b1})', types={0: 'Cell'}, defaults={1: '1'}),
    'setpublic': Cmd('{p0}.SetPublic({b1})', types={0: 'Cell'}, defaults={1: '1'}),
    'setrumble': Cmd('Game.ShakeController({f0}, {f1}, {f2})'),
    'setcriticalstage': Cmd('{ref}.SetCriticalStage({ref}.CritStage_{s0})', ACTOR, flags='actor_only'),
    'fireweapon': Cmd('{p0}.Fire({ref})', OBJREF, types={0: 'Weapon'}),
    'isplayergrabbedref': Cmd('(Game.GetPlayerGrabbedRef() == {p0})', types={0: 'ObjectReference'},
                              flags='bare_bool cmp_bool'),
    'playmusic': Cmd('TES4Polyfill.PlayMusic({p0})', types={0: 'MusicType'}),
    'pipboyradiooff': Cmd('Game.TurnPlayerRadioOn(false)', max_args=0),
    'systemsave': Cmd('Game.RequestSave()', max_args=0),
    'forcesave': Cmd('Game.RequestSave()', max_args=0),
    'attachashpile': Cmd('{ref}.AttachAshPile()', ACTOR, flags='actor_only', max_args=0),
    'getcontainerinventorycount': Cmd('{ref}.GetItemCount(None)', OBJREF, flags='zero_arg'),
    'cleardestruction': Cmd('{ref}.ClearDestruction()', OBJREF, max_args=0),
    'setitemvalue': Cmd('{ref}.GetBaseObject().SetGoldValue({i0})', OBJREF),
    'showbarbermenu': Cmd(f'{CONTROLS_PROPERTY}.ShowBarberMenu()', self_type=_CONTROLS, max_args=0),
    'showplasticsurgeonmenu': Cmd(f'{CONTROLS_PROPERTY}.ShowPlasticSurgeonMenu()', self_type=_CONTROLS, max_args=0),
    'createdetectionevent': Cmd('{ref}.CreateDetectionEvent({a0} as Actor, {i1})', OBJREF, defaults={1: '0'}),
    'exitgame': Cmd('Game.QuitToMainMenu()', max_args=0),
    'getxpfornextlevel': Cmd('Game.GetXPForLevel(Game.GetPlayer().GetLevel() + 1)', flags='zero_arg'),
    'showallmapmarkers': Cmd('Game.ShowAllMapMarkers()', max_args=0),
    **dict.fromkeys(('forceflee', 'flee'), Cmd(
        'F3NV_Combat.ForceFlee({ref}, {p0}, {a1})', ACTOR, types={0: 'Cell'},
        defaults={0: 'None', 1: 'None'}, flags='actor_only zero_arg', max_args=2)),
    'detonateplacedexplosives': Cmd('F3NV_Extender.DetonatePlaced({ref})', ACTOR, flags='actor_only', max_args=0),
    'disableallmines': Cmd('F3NV_Extender.DisarmMines()', max_args=0),
    'reset3dstate': Cmd('F3NV_Extender.Reset3DState({ref})', OBJREF, max_args=0),
    'setminimaluse': Cmd('F3NV_Extender.SetMinimalUse({ref}, {b0})', OBJREF),
    'setlastextdooractivated': Cmd('TES4Polyfill.SetLastExteriorDoor({p0})', types={0: 'ObjectReference'}),
    'setvatstarget': Cmd('F3NV_Combat.SetVATSTarget({ref}, {b0})', OBJREF, defaults={0: '1'}),
    'setactorfullname': Cmd('{ref}.GetBaseObject().SetName({p0}.GetName())', OBJREF, types={0: 'Message'}),
    #: FO3/FNV's enable never waits; FO4's latent Enable never returns for a loaded reference without 3D.
    'enable': Cmd('EnableNoWait', MAP, flags='objref_self'),
}

#: FO3/FNV commands on state F3NV_State keeps (docs/fork/fo4_plan_closing_drift.md#g16).
_KEPT_STATE = {
    'setforcesneak': Cmd('F3NV_Extender.ForceSneak({ref}, {b0})', ACTOR, flags='actor_only'),
    'getforcesneak': Cmd('F3NV_Extender.SneakForced({ref})', ACTOR, flags='actor_only bare_bool cmp_bool zero_arg'),
    'ignorecrime': Cmd('TES4Polyfill.IgnoreCrime({ref}, {b0})', ACTOR, flags='actor_only'),
    'getignorecrime': Cmd('TES4Polyfill.GetIgnoreCrime({ref})', ACTOR, flags='actor_only zero_arg'),
    'setinchargen': Cmd('TES4Polyfill.SetInCharGen({b0})'),
    'getinchargen': Cmd('TES4Polyfill.GetInCharGen()', flags='zero_arg'),
    'resetinventory': Cmd('TES4Polyfill.ResetInventory({ref})', OBJREF),
    'setpackduration': Cmd('TES4Polyfill.SetPackDuration({ref} as Actor, {f0})', OBJREF, defaults={0: '0.0'}),
    'startcannibal': Cmd('TES4Polyfill.StartCannibal({a0} as Actor, {ref})', OBJREF),
    'startmistersandman': Cmd('TES4Polyfill.StartMisterSandman({a0} as Actor, {ref})', OBJREF),
    'hasbeeneaten': Cmd('TES4Polyfill.HasBeenEaten({ref})', OBJREF, flags='bare_bool cmp_bool zero_arg'),
    'istalking': Cmd('TES4Polyfill.IsTalking({ref})', OBJREF, flags='bare_bool cmp_bool zero_arg'),
}

#: FO3/FNV weather commands keeping their override flag. See: docs/fork/fo4_pipeline.md#weather-override
_WEATHER = {
    'israining': Cmd('(Weather.GetCurrentWeather() && Weather.GetCurrentWeather().GetClassification() == 2)',
                     flags='zero_arg bare_bool cmp_bool'),
    'forceweather': Cmd('{p0}.ForceActive({b1})', types={0: 'Weather'}, defaults={1: '0'}),
    'fw': Cmd('{p0}.ForceActive({b1})', types={0: 'Weather'}, defaults={1: '0'}),
    'setweather': Cmd('{p0}.SetActive({b1}, False)', types={0: 'Weather'}, defaults={1: '0'}),
    'sw': Cmd('{p0}.SetActive({b1}, False)', types={0: 'Weather'}, defaults={1: '0'}),
}

#: FOSE/xNVSE/JIP commands on Fallout 4 (pure Papyrus natives, TES4Polyfill, and F3NV_Extender Bool flags).
_EXTENDER = {
    'getgamerestarted': Cmd('F3NV_Extender.GameRestarted("")', flags='zero_arg bare_bool cmp_bool'),
    'getgameloaded': Cmd('F3NV_Extender.GameLoaded("")', flags='zero_arg bare_bool cmp_bool'),
    'fileexists': Cmd('F3NV_Extender.FileExists({a0}, {b1})', defaults={1: '0'}, flags='bare_bool cmp_bool'),
    'setinifloat': Cmd('F3NV_Extender.SetINIFloat({a0}, {f1}, "", "")', flags='bare_bool cmp_bool'),
    'setinistring': Cmd('F3NV_Extender.SetINIString({a0}, {a1}, "", "")', flags='bare_bool cmp_bool'),
    'isformvalid': Cmd('({a0} != None)', flags='bare_bool cmp_bool'),
    **dict.fromkeys(('iskeypressed', 'iskeypressed2', 'iskeypressed3'),
                    Cmd('F3NV_Extender.KeyPressed({c0})', defaults={0: '0'}, flags='bare_bool cmp_bool', max_args=1)),
    'iscontrolpressed': Cmd('F3NV_Extender.ControlPressed({c0})', defaults={0: '-1'}, flags='bare_bool cmp_bool',
                            max_args=1),
    'getcontrol': Cmd('F3NV_Extender.ControlKey({c0}, {b1})', defaults={0: '-1', 1: '0'}, max_args=2),
    'getaltcontrol': Cmd('F3NV_Extender.ControlKey({c0}, True)', defaults={0: '-1'}, max_args=1),
    'iskeydisabled': Cmd('F3NV_Extender.KeyOff({c0})', defaults={0: '0'}, flags='bare_bool cmp_bool', max_args=1),
    'iscontroldisabled': Cmd('F3NV_Extender.ControlOff({c0})', defaults={0: '-1'}, flags='bare_bool cmp_bool',
                             max_args=1),
    'disablekey': Cmd('F3NV_Extender.SwitchOffKey({c0}, True, {c1})', defaults={0: '0', 1: '0'}, max_args=2),
    'enablekey': Cmd('F3NV_Extender.SwitchOffKey({c0}, False, {c1})', defaults={0: '0', 1: '0'}, max_args=2),
    'disablecontrol': Cmd('F3NV_Extender.SwitchOffControl({c0}, True, {c1})', defaults={0: '-1', 1: '0'}, max_args=2),
    'enablecontrol': Cmd('F3NV_Extender.SwitchOffControl({c0}, False, {c1})', defaults={0: '-1', 1: '0'}, max_args=2),
    'tapkey': Cmd('F3NV_Extender.TapKey({c0})', defaults={0: '0'}, max_args=1),
    'holdkey': Cmd('F3NV_Extender.HoldKey({c0}, True)', defaults={0: '0'}, max_args=1),
    'releasekey': Cmd('F3NV_Extender.HoldKey({c0}, False)', defaults={0: '0'}, max_args=1),
    'tapcontrol': Cmd('F3NV_Extender.TapControl({c0})', defaults={0: '-1'}, flags='bare_bool cmp_bool', max_args=1),
    **dict.fromkeys(('getcrosshairref', 'getcrosshairreference'),
                    Cmd('F3NV_Extender.CrosshairRef()', max_args=0)),
    'iscompasshostile': Cmd('F3NV_Extender.CompassHostile({ref})', OBJREF, flags='zero_arg bare_bool cmp_bool'),
    'isactorinvisibletoplayer': Cmd('F3NV_Combat.HiddenFromPlayer({ref})', OBJREF,
                                    flags='zero_arg bare_bool cmp_bool'),
    'getwaterimmersionperc': Cmd('F3NV_Extender.WaterImmersion({ref})', OBJREF, flags='zero_arg'),
    'isloaddoor': Cmd('F3NV_Extender.LoadDoor({ref})', OBJREF, flags='zero_arg bare_bool cmp_bool'),
    **dict.fromkeys(('getteleportdoor', 'getlinkeddoor'),
                    Cmd('F3NV_Extender.TeleportDoor({ref})', OBJREF, flags='zero_arg')),
    'getpipboymode': Cmd('((UI.IsMenuOpen("PipboyMenu") as Int) * 3)', max_args=0),
    'getcustommapmarker': Cmd('F3NV_Extender.CustomMapMarker()', max_args=0),
    'objectunderreticle': Cmd('F3NV_Extender.RefInSight({f0}, {f1})', defaults={0: '0.0', 1: '0.0'}, max_args=2),
    'placeatreticle': Cmd('TES4Polyfill.PlaceAtReticle({p0}, {f3})', types={0: 'Form'}, defaults={3: '0.0'},
                          max_args=4),
    'scriptwait': Cmd('Utility.Wait(({f0}) / 60.0)'),
    'movetoeditorposition': Cmd('{ref}.MoveToMyEditorLocation()', OBJREF, max_args=0),
    'getdistance3d': Cmd('{ref}.GetDistance({a0})', OBJREF),
    'listaddform': Cmd('TES4Polyfill.ListAddForm({p0}, {p1})', types={0: 'FormList', 1: 'Form'}, max_args=2),
    'listgetcount': Cmd('{p0}.GetSize()', types={0: 'FormList'}, max_args=1),
    'listgetnthform': Cmd('{p0}.GetAt({i1})', types={0: 'FormList'}, max_args=2),
    'additemalt': Cmd('TES4Polyfill.AddItemAlt({ref}, {p0}, {i1}, {f2}, {b3}, {b4})', OBJREF,
                      types={0: 'Form'}, defaults={1: '1', 2: '100.0', 3: '0', 4: '1'}, max_args=5),
    'equipitemalt': Cmd('TES4Polyfill.EquipItemAlt({ref}, {p0}, {b1}, {b2})', ACTOR,
                        types={0: 'Form'}, defaults={1: '0', 2: '1'}, flags='actor_only', max_args=3),
    'unequipitemalt': Cmd('{ref}.UnequipItem({p0}, {b1}, {b2})', ACTOR,
                          types={0: 'Form'}, defaults={1: '0', 2: '1'}, flags='actor_only', max_args=3),
    **dict.fromkeys(('getradiationlevel', 'getradiationlevelalt'),
                    Cmd('TES4Polyfill.GetRadiationLevel({ref})', ACTOR, flags='actor_only zero_arg')),
    'setlinkedreference': Cmd('{ref}.SetLinkedRef({a0})', OBJREF, defaults={0: 'None'}, max_args=1),
    'setlinkedref': Cmd('{ref}.SetLinkedRef({a0})', OBJREF, defaults={0: 'None'}, max_args=1),
    'setgamehour': Cmd('GameHour.SetValue({f0})', self_type=('GameHour', 'GlobalVariable')),
    'setposex': Cmd('{ref}.SetPosition({f0}, {f1}, {f2})', OBJREF, max_args=3),
    'isspelltargetalt': Cmd('{ref}.HasSpell({p0})', ACTOR, types={0: 'Form'}, flags='actor_only bare_bool cmp_bool'),
    'failquest': Cmd('F3NV_Extender.FailQuest({p0})', types={0: 'Quest'}, max_args=1),
    'getplayerteammatecount': Cmd('TES4Polyfill.Teammates().Length', max_args=0),
    'getquestfailed': Cmd('F3NV_Extender.QuestFailed({p0})', types={0: 'Quest'}, flags='bare_bool cmp_bool', max_args=1),
    'getformdescription': Cmd('{p0}.GetDescription()', types={0: 'Form'}, max_args=1),
    'setbit': Cmd('TES4Polyfill.SetBit({i0}, {i1}, {b2})', defaults={2: '1'}, max_args=3),
    'clearbit': Cmd('Math.LogicalAnd({i0}, Math.LogicalNot(Math.LeftShift(1, {i1})))', max_args=2),
    'getbit': Cmd('Math.RightShift(Math.LogicalAnd({i0}, Math.LeftShift(1, {i1})), {i1})', max_args=2),
    'listremoveform': Cmd('{p0}.RemoveAddedForm({p1})', types={0: 'FormList', 1: 'Form'}, max_args=2),
    'removeformfromformlist': Cmd('{p0}.RemoveAddedForm({p1})', types={0: 'FormList', 1: 'Form'}, max_args=2),
    'getparentworldspace': Cmd('{ref}.GetWorldSpace()', OBJREF, flags='zero_arg'),
    'gpw': Cmd('{ref}.GetWorldSpace()', OBJREF, flags='zero_arg'),
    'isreference': Cmd('({a0} != None && {a0} is ObjectReference)', flags='bare_bool cmp_bool'),
    'getselfalt': Cmd('{ref}', OBJREF, flags='zero_arg'),
    'getnumitems': Cmd('{ref}.GetInventoryItems().Length', OBJREF, flags='zero_arg'),
    'getinventoryobject': Cmd('{ref}.GetInventoryItems()[{i0}]', OBJREF, max_args=1),
    'getstringgamesetting': Cmd('Game.GetGameSettingString({a0})', max_args=1),
    'haskeyword': Cmd('F3NV_Extender.HasKeyword({a0}, {a1})', flags='bare_bool cmp_bool'),
    'sv_length': Cmd('F3NV_Extender.StrLength({a0})', max_args=1),
    'sv_tolower': Cmd('F3NV_Extender.StrLower({a0})', max_args=1),
    'tolower': Cmd('F3NV_Extender.StrLower({a0})', max_args=1),
    'sv_toupper': Cmd('F3NV_Extender.StrUpper({a0})', max_args=1),
    'toupper': Cmd('F3NV_Extender.StrUpper({a0})', max_args=1),
    'sv_percentify': Cmd('F3NV_Extender.StrPercentify({a0})', max_args=1),
    'getpluginversion': Cmd('F3NV_Extender.PluginVersion({a0})', max_args=1),
    'togglehardcoretracking': Cmd(f'{_HARDCORE[0]}.ToggleTracking({{b0}})', self_type=_HARDCORE, defaults={0: '1'}),
    'setvaluealt': Cmd('{p0}.SetGoldValue({i1})', types={0: 'Form'}, max_args=2),
    'setvalue': Cmd('{p0}.SetGoldValue({i1})', types={0: 'Form'}, max_args=2),
    'setbaseform': Cmd('TES4Polyfill.SetBaseForm({ref}, {p0})', OBJREF, types={0: 'Form'}, max_args=1),
    'listreplaceform': Cmd('TES4Polyfill.ListReplaceForm({p0}, {p1}, {p2})',
                           types={0: 'FormList', 1: 'Form', 2: 'Form'}, flags='bare_bool cmp_bool', max_args=3),
    'getitemrefcurrenthealth': Cmd('TES4Polyfill.ItemRefHealth({ref}, {b0})', OBJREF, defaults={0: '0'}, max_args=1),
    'leveledlistremoveform': Cmd('F3NV_Extender.LeveledListRemoveForm({p0}, {p1})',
                                 types={0: 'Form', 1: 'Form'}, max_args=2),
    'llistremoveform': Cmd('F3NV_Extender.LeveledListRemoveForm({p0}, {p1})',
                           types={0: 'Form', 1: 'Form'}, max_args=2),
    'leveledlistreplaceform': Cmd('F3NV_Extender.LeveledListReplaceForm({p0}, {p1}, {p2})',
                                  types={0: 'Form', 1: 'Form', 2: 'Form'}, max_args=3),
    'llistreplaceform': Cmd('F3NV_Extender.LeveledListReplaceForm({p0}, {p1}, {p2})',
                            types={0: 'Form', 1: 'Form', 2: 'Form'}, max_args=3),
    'leveledlisthasform': Cmd('F3NV_Extender.LeveledListHasForm({p0}, {p1}, false)',
                              types={0: 'Form', 1: 'Form'}, flags='bare_bool cmp_bool', max_args=2),
    'llisthasform': Cmd('F3NV_Extender.LeveledListHasForm({p0}, {p1}, false)',
                        types={0: 'Form', 1: 'Form'}, flags='bare_bool cmp_bool', max_args=2),
    'leveledlisthasformdeep': Cmd('F3NV_Extender.LeveledListHasForm({p0}, {p1}, true)',
                                  types={0: 'Form', 1: 'Form'}, flags='bare_bool cmp_bool', max_args=2),
    'llisthasformdeep': Cmd('F3NV_Extender.LeveledListHasForm({p0}, {p1}, true)',
                            types={0: 'Form', 1: 'Form'}, flags='bare_bool cmp_bool', max_args=2),
    'getfactioncombatreaction': Cmd('F3NV_Extender.GetFactionCombatReaction({p0}, {p1})',
                                    types={0: 'Faction', 1: 'Faction'}, max_args=2),
    'playidleex': Cmd('{ref}.PlayIdle({p0})', ACTOR, types={0: 'Idle'}, flags='actor_only', max_args=1),
    'getmodindex': Cmd('F3NV_Extender.GetModIndex({a0})', max_args=1),
    'buildref': Cmd('F3NV_Extender.BuildRef({i0}, {i1})', max_args=2),
    'getmessageflags': Cmd('F3NV_Extender.GetMessageFlags({p0})', types={0: 'Message'}, max_args=1),
    'setmessageflags': Cmd('F3NV_Extender.SetMessageFlags({p0}, {i1})', types={0: 'Message'}, max_args=2),
    'setmessagedisplaytime': Cmd('F3NV_Extender.SetMessageDisplayTime({p0}, {i1})', types={0: 'Message'}, max_args=2),
    'setmessagedisabled': Cmd('F3NV_Extender.SetMessageDisabled({p0}, {b1})', types={0: 'Form'}, max_args=2),
    'getmessagedisabled': Cmd('F3NV_Extender.GetMessageDisabled({p0})', types={0: 'Form'},
                              flags='bare_bool cmp_bool', max_args=1),
    'getmenutargetref': Cmd('TES4Polyfill.MenuTarget({i0})', max_args=1),
    'getoptionalpatch': Cmd('0', max_args=1),
    'getsolditeminvref': Cmd('None', flags='zero_arg'),
    'getrefcount': Cmd('0', OBJREF, flags='zero_arg'),
    'fmod': Cmd('F3NV_Extender.Fmod({f0}, {f1})', max_args=2),
    'setopenkey': Cmd('F3NV_Extender.SetOpenKey({ref}, {p0})', OBJREF,
                      types={0: 'Key'}, defaults={0: 'None'}, max_args=1),
    'ispowerarmor': Cmd('F3NV_Extender.IsPowerArmor({a0})', flags='bare_bool cmp_bool'),
    'addnotens': Cmd('Game.GetPlayer().AddItem({p0}, 1, True)', types={0: 'Form'}, max_args=1),
    'setweaponout': Cmd('TES4Polyfill.SetWeaponOut({ref}, {b0})', ACTOR,
                        defaults={0: '1'}, flags='actor_only', max_args=1),
    'isowned': Cmd('TES4Polyfill.IsOwned({ref}, {a0})', OBJREF,
                   defaults={0: 'None'}, flags='bare_bool cmp_bool', max_args=1),
    'castimmediate': Cmd('{p0}.Cast({ref}, {a1})', OBJREF, types={0: 'Spell'}, defaults={1: 'None'}, max_args=2),
    'movetocell': Cmd('TES4Polyfill.MoveToCell({ref}, {p0}, {f1}, {f2}, {f3})', OBJREF,
                      types={0: 'Cell'}, defaults={1: '0.0', 2: '0.0', 3: '0.0'}, max_args=4),
    'getselfmodindex': Cmd('F3NV_Extender.GetModIndex("")', flags='zero_arg'),
    'dsin': Cmd('Math.sin({f0})', max_args=1),
    'dcos': Cmd('Math.cos({f0})', max_args=1),
    'dtan': Cmd('Math.tan({f0})', max_args=1),
    'dasin': Cmd('Math.asin({f0})', max_args=1),
    'dacos': Cmd('Math.acos({f0})', max_args=1),
    'datan': Cmd('Math.atan({f0})', max_args=1),
    'atan2': Cmd('F3NV_Extender.MathOp(0, {f0}, {f1})', max_args=2),
    'datan2': Cmd('F3NV_Extender.MathOp(1, {f0}, {f1})', max_args=2),
    'sinh': Cmd('F3NV_Extender.MathOp(2, {f0}, 0.0)', max_args=1),
    'cosh': Cmd('F3NV_Extender.MathOp(3, {f0}, 0.0)', max_args=1),
    'tanh': Cmd('F3NV_Extender.MathOp(4, {f0}, 0.0)', max_args=1),
    'dsinh': Cmd('F3NV_Extender.MathOp(5, {f0}, 0.0)', max_args=1),
    'dcosh': Cmd('F3NV_Extender.MathOp(6, {f0}, 0.0)', max_args=1),
    'dtanh': Cmd('F3NV_Extender.MathOp(7, {f0}, 0.0)', max_args=1),
    'log10': Cmd('F3NV_Extender.MathOp(8, {f0}, 0.0)', max_args=1),
    'ispcoverencumbered': Cmd('Game.GetPlayer().IsOverEncumbered()', flags='bare_bool cmp_bool'),
    'getrandominrange': Cmd('Utility.RandomInt({i0}, {i1})', max_args=2),
    'logicaland': Cmd('Math.LogicalAnd({i0}, {i1})', max_args=2),
    'logicalor': Cmd('Math.LogicalOr({i0}, {i1})', max_args=2),
    'logicalxor': Cmd('Math.LogicalXor({i0}, {i1})', max_args=2),
    'logicalnot': Cmd('Math.LogicalNot({i0})', max_args=1),
    'leftshift': Cmd('Math.LeftShift({i0}, {i1})', max_args=2),
    'rightshift': Cmd('Math.RightShift({i0}, {i1})', max_args=2),
    'isdigit': Cmd('F3NV_Extender.CharTest(0, {i0})', flags='bare_bool cmp_bool', max_args=1),
    'isletter': Cmd('F3NV_Extender.CharTest(1, {i0})', flags='bare_bool cmp_bool', max_args=1),
    'isprintable': Cmd('F3NV_Extender.CharTest(2, {i0})', flags='bare_bool cmp_bool', max_args=1),
    'ispunctuation': Cmd('F3NV_Extender.CharTest(3, {i0})', flags='bare_bool cmp_bool', max_args=1),
    'isuppercase': Cmd('F3NV_Extender.CharTest(4, {i0})', flags='bare_bool cmp_bool', max_args=1),
    'asciitochar': Cmd('F3NV_Extender.AsciiToChar({i0})', max_args=1),
    'chartoascii': Cmd('F3NV_Extender.CharToAscii({a0})', max_args=1),
    'numtohex': Cmd('F3NV_Extender.NumToHex({i0}, {i1})', defaults={1: '8'}, max_args=2),
    'numtohex_old': Cmd('F3NV_Extender.NumToHex({i0}, {i1})', defaults={1: '8'}, max_args=2),
    'stringtoref': Cmd('F3NV_Extender.StringToForm({a0})', max_args=1),
    'getbaseform': Cmd('{ref}.GetBaseObject()', OBJREF, flags='zero_arg'),
    'listaddref': Cmd('TES4Polyfill.ListAddForm({p0}, {p1})', types={0: 'FormList', 1: 'Form'}, max_args=2),
    'listaddreference': Cmd('TES4Polyfill.ListAddForm({p0}, {p1})', types={0: 'FormList', 1: 'Form'}, max_args=2),
    'listgetformindex': Cmd('{p0}.Find({p1})', types={0: 'FormList', 1: 'Form'}, max_args=2),
    'listclear': Cmd('{p0}.Revert()', types={0: 'FormList'}, max_args=1),
    'listremoventhform': Cmd('TES4Polyfill.ListRemoveNthForm({p0}, {i1})', types={0: 'FormList'}, max_args=2),
    'listremoventh': Cmd('TES4Polyfill.ListRemoveNthForm({p0}, {i1})', types={0: 'FormList'}, max_args=2),
    'listreplacenthform': Cmd('TES4Polyfill.ListReplaceNthForm({p0}, {i1}, {p2})',
                              types={0: 'FormList', 2: 'Form'}, flags='bare_bool cmp_bool', max_args=3),
    'listreplacenth': Cmd('TES4Polyfill.ListReplaceNthForm({p0}, {i1}, {p2})',
                          types={0: 'FormList', 2: 'Form'}, flags='bare_bool cmp_bool', max_args=3),
    'listgetsavebakedobjectcount': Cmd('{p0}.GetSize()', types={0: 'FormList'}, max_args=1),
    'leveledlistaddform': Cmd('TES4Polyfill.LeveledListAddForm({p0}, {p1}, {i2}, {i3})',
                              types={0: 'Form', 1: 'Form'}, defaults={2: '1', 3: '1'}, max_args=4),
    'additemtoleveledlist': Cmd('TES4Polyfill.LeveledListAddForm({p0}, {p1}, {i2}, {i3})',
                                types={0: 'Form', 1: 'Form'}, defaults={2: '1', 3: '1'}, max_args=4),
    'llistaddform': Cmd('TES4Polyfill.LeveledListAddForm({p0}, {p1}, {i2}, {i3})',
                        types={0: 'Form', 1: 'Form'}, defaults={2: '1', 3: '1'}, max_args=4),
    'leveledlistclear': Cmd('F3NV_Extender.LeveledListClear({p0})', types={0: 'Form'}, max_args=1),
    'llistclear': Cmd('F3NV_Extender.LeveledListClear({p0})', types={0: 'Form'}, max_args=1),
    'getnumlevitems': Cmd('F3NV_Extender.LeveledListCount({p0})', types={0: 'Form'}, max_args=1),
    'llistgetcount': Cmd('F3NV_Extender.LeveledListCount({p0})', types={0: 'Form'}, max_args=1),
    'llistgetsavebakedcount': Cmd('F3NV_Extender.LeveledListCount({p0})', types={0: 'Form'}, max_args=1),
    'getnthlevitem': Cmd('F3NV_Extender.LeveledListGetNthForm({p0}, {i1})', types={0: 'Form'}, max_args=2),
    'llistgetnthform': Cmd('F3NV_Extender.LeveledListGetNthForm({p0}, {i1})', types={0: 'Form'}, max_args=2),
    'setnthlevitem': Cmd('F3NV_Extender.LeveledListSetNthForm({p0}, {i1}, {p2})',
                         types={0: 'Form', 2: 'Form'}, max_args=3),
    'llistsetnthform': Cmd('F3NV_Extender.LeveledListSetNthForm({p0}, {i1}, {p2})',
                           types={0: 'Form', 2: 'Form'}, max_args=3),
    'getnthlevitemlevel': Cmd('F3NV_Extender.LeveledListNthInt({p0}, {i1}, 0, false, 0)', types={0: 'Form'}, max_args=2),
    'llistgetnthlevel': Cmd('F3NV_Extender.LeveledListNthInt({p0}, {i1}, 0, false, 0)', types={0: 'Form'}, max_args=2),
    'setnthlevitemlevel': Cmd('F3NV_Extender.LeveledListNthInt({p0}, {i1}, 0, true, {i2})', types={0: 'Form'}, max_args=3),
    'llistsetnthlevel': Cmd('F3NV_Extender.LeveledListNthInt({p0}, {i1}, 0, true, {i2})', types={0: 'Form'}, max_args=3),
    'getnthlevitemcount': Cmd('F3NV_Extender.LeveledListNthInt({p0}, {i1}, 1, false, 0)', types={0: 'Form'}, max_args=2),
    'llistgetnthcount': Cmd('F3NV_Extender.LeveledListNthInt({p0}, {i1}, 1, false, 0)', types={0: 'Form'}, max_args=2),
    'setnthlevitemcount': Cmd('F3NV_Extender.LeveledListNthInt({p0}, {i1}, 1, true, {i2})', types={0: 'Form'}, max_args=3),
    'llistsetnthcount': Cmd('F3NV_Extender.LeveledListNthInt({p0}, {i1}, 1, true, {i2})', types={0: 'Form'}, max_args=3),
    'llistremoventhform': Cmd('F3NV_Extender.LeveledListRemoveNth({p0}, {i1})', types={0: 'Form'}, max_args=2),
    'getlevitemindexbyform': Cmd('F3NV_Extender.LeveledListFind({p0}, {p1}, -1)',
                                 types={0: 'Form', 1: 'Form'}, max_args=2),
    'llistgetformindex': Cmd('F3NV_Extender.LeveledListFind({p0}, {p1}, -1)',
                             types={0: 'Form', 1: 'Form'}, max_args=2),
    'getlevitemindexbylevel': Cmd('F3NV_Extender.LeveledListFind({p0}, None, {i1})', types={0: 'Form'}, max_args=2),
    'llistgetlevelindex': Cmd('F3NV_Extender.LeveledListFind({p0}, None, {i1})', types={0: 'Form'}, max_args=2),
    'getchancenone': Cmd('F3NV_Extender.LeveledListTrait({p0}, 0, false, 0)', types={0: 'Form'}, max_args=1),
    'setchancenone': Cmd('F3NV_Extender.LeveledListTrait({p0}, 0, true, {i1})', types={0: 'Form'}, max_args=2),
    'llistgetflags': Cmd('F3NV_Extender.LeveledListTrait({p0}, 1, false, 0)', types={0: 'Form'}, max_args=1),
    'llistsetflags': Cmd('F3NV_Extender.LeveledListTrait({p0}, 1, true, {i1})', types={0: 'Form'}, max_args=2),
    'sv_regexmatch': Cmd('(F3NV_Extender.StrRegex(0, {a0}, {a1}, "") != "")', flags='bare_bool cmp_bool'),
    'getformflag': Cmd('(F3NV_Extender.FormFlags({a0}, 6, {i1}) != 0)', flags='bare_bool cmp_bool'),
    'ispersistent': Cmd('(F3NV_Extender.FormFlags({ref}, 6, 1024) != 0)', OBJREF, flags='bare_bool cmp_bool zero_arg'),
    'isquestitem': Cmd('F3NV_Extender.IsQuestItem({ref})', OBJREF, flags='bare_bool cmp_bool zero_arg'),
    'hasinisetting': Cmd('F3NV_Extender.HasINISetting({a0}, {a1}, "")', defaults={1: '""'}, flags='bare_bool cmp_bool'),
    'hasinisetting_cached': Cmd('F3NV_Extender.HasINISetting({a0}, {a1}, "")', defaults={1: '""'}, flags='bare_bool cmp_bool'),
    'removeinikey': Cmd('F3NV_Extender.RemoveINIKey({a0}, {a1}, "")', defaults={1: '""'}, flags='bare_bool cmp_bool'),
    'removeinisection': Cmd('F3NV_Extender.RemoveINISection({a0}, {a1}, "")', defaults={1: '""'}, flags='bare_bool cmp_bool'),
    'dispatchevent': Cmd('TES4Polyfill.DispatchEvent({a0}, None)', flags='bare_bool cmp_bool'),
    'dispatcheventalt': Cmd('TES4Polyfill.DispatchEvent({a0}, None)', flags='bare_bool cmp_bool'),
    'getactivemenumode': Cmd('TES4Polyfill.ActiveMenuMode()', flags='zero_arg'),
    #: See: docs/fork/nvse_script_language.md#small-commands
    'getpcdetectionstate': Cmd('TES4Polyfill.PlayerDetection()', flags='zero_arg'),
    'isactordetected': Cmd('TES4Polyfill.ActorDetected({ref})', ACTOR, flags='bare_bool cmp_bool zero_arg'),
    'getglobaltimemultiplier': Cmd('1.0', flags='zero_arg'),
    'clamp': Cmd('Math.Min(Math.Max({f0}, {f1}), {f2})', max_args=3),
    'stopidle': Cmd('TES4Polyfill.StopIdle({ref})', ACTOR, flags='actor_only zero_arg'),
    **dict.fromkeys(('isincombatwith', 'iscombattarget'),
                    Cmd('TES4Polyfill.InCombatWith({ref}, {a0})', ACTOR, flags='actor_only bare_bool cmp_bool', max_args=1)),
    'getdistance2d': Cmd('TES4Polyfill.Distance2D({ref}, {a0})', OBJREF, max_args=1),
    'dismemberlimb': Cmd('TES4Polyfill.DismemberLimb({ref}, {i0}, {b1})', ACTOR, flags='actor_only',
                         defaults={1: '0'}, max_args=2),
    'getgamedayspassed': Cmd('GameDaysPassed.GetValue()', self_type=('GameDaysPassed', 'GlobalVariable'), max_args=0),
    'sethardcorestagethreshold': Cmd(f'{_HARDCORE[0]}.SetStageThreshold("{{s0}}", {{f1}})', self_type=_HARDCORE, max_args=2),
    'getperkflag': Cmd('F3NV_Extender.GetPerkTrait({p0}, {c1})', types={0: 'Form'}, max_args=2),
    'setperkflag': Cmd('F3NV_Extender.SetPerkTrait({p0}, {c1}, {c2})', types={0: 'Form'}, max_args=3),
    'getperklevel': Cmd('F3NV_Extender.GetPerkTrait({p0}, 3)', types={0: 'Form'}, max_args=1),
    'setperklevel': Cmd('F3NV_Extender.SetPerkTrait({p0}, 3, {c1})', types={0: 'Form'}, max_args=2),
    'getfactionflags': Cmd('F3NV_Extender.GetFactionFlags({p0})', types={0: 'Faction'}, max_args=1),
    'setfactionflags': Cmd('F3NV_Extender.SetFactionFlags({p0}, {c1})', types={0: 'Faction'}, max_args=2),
    'getnumeffects': Cmd('F3NV_Extender.GetNumEffects({p0})', types={0: 'Form'}, max_args=1),
    'getntheffectbase': Cmd('F3NV_Extender.GetNthEffectBase({p0}, {c1})', types={0: 'Form'}, max_args=2),
    'removetheffect': Cmd('F3NV_Extender.RemoveNthEffect({p0}, {c1})', types={0: 'Form'}, max_args=2),
    'removentheffect': Cmd('F3NV_Extender.RemoveNthEffect({p0}, {c1})', types={0: 'Form'}, max_args=2),
    'addneweffect': Cmd('F3NV_Extender.AddNewEffect({p0}, {p1}, {c2}, {f3})',
                        types={0: 'Form', 1: 'Form'}, defaults={2: '0', 3: '0.0'}, max_args=4),
    'sendstealingalarm': Cmd('Game.GetPlayer().SendStealAlarm(Game.GetPlayer())', OBJREF, max_args=1),
}

#: Condition functions Papyrus lacks, asked of the game. See: docs/fork/fo4_pipeline.md#engine-checks
_CHECKS = {
    'getinzone': Cmd('TES4Polyfill.InZone({ref}, {p0})', OBJREF, types={0: 'EncounterZone'}, flags='bare_bool cmp_bool',
                     max_args=1),
    'isidleplaying': Cmd('F3NV_Extender.IdlePlaying({ref})', ACTOR, flags='actor_only bare_bool cmp_bool zero_arg'),
    #: Only ever compared with 0, no marker in use. See: docs/fork/script_markers.md#getfurnituremarkerid
    'getfurnituremarkerid': Cmd('({ref}.GetSitState() + {ref}.GetSleepState())', ACTOR, flags='actor_only zero_arg'),
    'getshouldattack': Cmd('TES4Polyfill.EngineCheck({ref}, "GetShouldAttack", {a0})', OBJREF, max_args=1),
    'isincriticalstage': Cmd('TES4Polyfill.InCritStage({ref}, {ref}.CritStage_{s0})', ACTOR,
                             flags='actor_only bare_bool cmp_bool', max_args=1),
    **{name.lower(): Cmd(f'TES4Polyfill.HitPart({{ref}}, "{name}")', OBJREF, flags='zero_arg')
       for name in ('GetHitLocation', 'GetKillingBlowLimb')},
    'getcauseofdeath': Cmd('TES4Polyfill.EngineAnswer({ref}, "GetCauseofDeath", None, 0, -1.0)', OBJREF,
                           flags='zero_arg'),
    **{name.lower(): Cmd(f'TES4Polyfill.EngineCheck({{ref}}, "{name}")', OBJREF, flags='zero_arg')
       for name in ('GetFriendHit', 'GetRestrained', 'IsInWater', 'IsMoving')},
    **{name.lower(): Cmd(f'TES4Polyfill.EngineCheck(Game.GetPlayer(), "{name}")', flags='zero_arg')
       for name in ('GetLastPlayerAction', 'GetVATSMode', 'IsGoreDisabled', 'IsPC1stPerson', 'IsPlayerMovingIntoNewSpace', 'IsPleasant')},
}

#: TES4 command -> its Fallout 4 row, then keyed by the Skyrim row it replaces.
FALLOUT4_ROWS = {COMMAND_ROWS[name]: row for name, row in {
    'menumode': Cmd('TES4Polyfill.MenuMode({i0})', defaults={0: '0'}),
    'evp': Cmd('TES4Polyfill.EvaluatePackage({ref})', AV, flags='actor_arg actor_only'),
    'evaluatepackage': Cmd('TES4Polyfill.EvaluatePackage({ref})', AV, flags='actor_arg actor_only zero_arg'),
    'resetai': Cmd('TES4Polyfill.ResetAI({ref})', ACTOR, flags='actor_only zero_arg'),
    'setpcsleephours': Cmd('TES4Polyfill.SleepHours({i0})'),
    'setlocationspecificloadscreensonly': Cmd('TES4OwnLoadScreensOnly.SetValue({f0})',
                                              self_type=('TES4OwnLoadScreensOnly', 'GlobalVariable')),
    'getarmorrating': Cmd(f'{{ref}}.GetValue({av_property("DamageThreshold")})', ACTOR,
                          self_type=_av('DamageThreshold'), flags='actor_only'),
    'setcurrenthealth': Cmd(f'{{ref}}.SetValue({av_property("Health")}, {{a0}})', RAW,
                            self_type=_av('Health'), defaults={0: '0'}),
    'resethealth': Cmd(f'{{ref}}.{HEALTH_RESET}', AV,
                       self_type=_av('Health'), flags='actor_only branch_only'),
    'advancepclevel': Cmd(f'Game.GetPlayer().ModValue({av_property("Level")}, 1)', self_type=_av('Level')),
    'setforcerun': Cmd(f'{{ref}}.SetValue({av_property("SpeedMult")}, {{?01}})', ACTOR, self_type=_av('SpeedMult'),
                       defaults={0: '0'}, arms=('150.0', '100.0'), flags='actor_only branch_only'),
    'gethealthpercentage': Cmd(f'{{ref}}.GetValuePercentage({av_property("Health")})', ACTOR,
                               self_type=_av('Health'), flags='actor_only zero_arg'),
    'player.gethealthpercentage': Cmd(f'Game.GetPlayer().GetValuePercentage({av_property("Health")})',
                                      self_type=_av('Health'), flags='zero_arg'),
    'pickidle': Cmd('TES4Polyfill.StopIdle({ref})', ACTOR, flags='actor_only zero_arg'),
    'playidle': Cmd('{ref}.PlayIdle({p0})', ACTOR, types={0: 'Idle'}),
    'rewardxp': Cmd('TES4Polyfill.RewardXP({i0})'),
    'setrestrained': Cmd('TES4Polyfill.Restrain({ref}, {b0})', ACTOR, defaults={0: '0'}),
    'setalert': Cmd('TES4Polyfill.Alert({ref}, {b0})', ACTOR, defaults={0: '0'}),
    'getlos': Cmd('HasDetectionLOS', MAP, flags='actor_only'),
    'removeallitems': Cmd('RemoveAllItems', MAP, flags='actor_only objref_shared', max_args=2),
    'enablefasttravel': Cmd(f'{CONTROLS_PROPERTY}.FastTravel({{b0}})', self_type=_CONTROLS, defaults={0: '1'}),
    'setcanfasttravelfromworld': Cmd(f'{CONTROLS_PROPERTY}.FastTravel({{b1}})', self_type=_CONTROLS,
                                     defaults={1: '1'}),
    'setspecialpoints': _menu('special'),
    'addspecialpoints': _menu('addspecial'),
    'showlovetestermenuparams': _menu('special'),
    'showspecialbookmenu': _menu('special', defaults={0: '40'}),
    'ssbmp': _menu('special', defaults={0: '40'}),
    'settagskills': _menu('tags'),
    'addtagskills': _menu('addtags'),
    'showsleepwaitmenu': Cmd('TES4Polyfill.ShowSleepWaitMenu({b0})', max_args=2),
    'setcellfullname': Cmd('TES4Polyfill.SetCellName({p0}, {p1})', types={0: 'Cell', 1: 'Message'}, max_args=2),
    'showtraitmenu': _menu('traits', '0.0', flags='zero_arg'),
    'showracemenu': Cmd(f'{CONTROLS_PROPERTY}.ShowRaceMenu()', self_type=_CONTROLS, flags='zero_arg'),
    'sexchange': Cmd('TES4Polyfill.SetSex({ref}, "{s0}")', ACTOR, defaults={0: '-1'}, flags='actor_only zero_arg'),
    'agerace': Cmd('TES4Polyfill.AgeRace({ref}, {i0})', ACTOR, flags='actor_only'),
    'showtraitselectmenu': _menu('traits', '0.0', flags='zero_arg'),
    'rewardkarma': Cmd(f'{STANDINGS_PROPERTY}.ModKarma({{f0}})', self_type=(STANDINGS_PROPERTY, STANDINGS_SCRIPT)),
    'unlockchallenge': Cmd('F3NV_Challenges.Unlock({p0})', types={0: 'GlobalVariable'}),
    'removerecurringfromchallenge': Cmd('F3NV_Challenges.StopRecurring({p0})', types={0: 'GlobalVariable'}),
    'getchallengecompleted': Cmd('F3NV_Challenges.Completed({p0})', types={0: 'GlobalVariable'}),
    'incrementscriptedchallenge': Cmd(f'{_CHALLENGES[0]}.Scripted({{p0}})', types={0: 'GlobalVariable'},
                                      self_type=_CHALLENGES),
    'addnote': Cmd('Game.GetPlayer().AddItem({p0}, 1, False)', types={0: 'Form'}),
    'removenote': Cmd('Game.GetPlayer().RemoveItem({p0}, 1, True)', types={0: 'Form'}),
    'gethasnote': Cmd('Game.GetPlayer().GetItemCount({p0})', types={0: 'Form'}),
    'showbartermenu': Cmd('TES4Polyfill.ShowBarterMenu({ref}, {i0})', ACTOR, flags='actor_only', defaults={0: '0'}),
    'setcellimagespace': Cmd('TES4Polyfill.SetCellImageSpace({p0}, "{s1}")', types={0: 'Cell'}, max_args=2),
    'setzonerespawns': Cmd('TES4Polyfill.SetZoneRespawns({p0}, {b1})', types={0: 'EncounterZone'}, max_args=2),
    'setmerchantcontainer': Cmd('TES4Polyfill.SetMerchantChest({ref}, {a0})', OBJREF, max_args=1),
    'showrepairmenu': Cmd('F3NV_ConditionCalls.ShowRepairMenu({ref})', ACTOR, flags='actor_only', max_args=0),
    'showrecipemenu': Cmd(f'{_RECIPE_MENU[0]}.Show({{p0}})', types={0: 'Keyword'}, self_type=_RECIPE_MENU),
    'addscriptpackage': Cmd(f'{SCRIPT_PACKAGES_PROPERTY}.Add({{ref}}, {{p0}})', ACTOR, types={0: 'Package'},
                            self_type=SCRIPT_PACKAGES, flags='actor_only'),
    'removescriptpackage': Cmd(f'{SCRIPT_PACKAGES_PROPERTY}.Remove({{ref}})', ACTOR, max_args=0,
                               self_type=SCRIPT_PACKAGES, flags='actor_only'),
    'getweaponhealthperc': Cmd('F3NV_ConditionCalls.WeaponPercent({ref})', ACTOR, flags='actor_only zero_arg'),
    'setweaponhealthperc': Cmd('F3NV_ConditionCalls.SetWeaponPercent({ref}, {f0})', ACTOR, flags='actor_only'),
    'modweaponhealthperc': Cmd('F3NV_ConditionCalls.ModWeaponPercent({ref}, {f0})', ACTOR, flags='actor_only'),
    'additemhealthpercent': Cmd('F3NV_ConditionCalls.AddWithHealth({ref}, {p0}, {i1}, {f2}, {b3})', OBJREF,
                                types={0: 'Form'}, defaults={1: '1', 2: '1.0', 3: '0'}),
    'removeme': Cmd('TES4Polyfill.RemoveMe({ref}, {a0})', OBJREF, types={0: 'ObjectReference'},
                    defaults={0: 'None'}),
    'getlocked': Cmd('TES4Polyfill.LockState({ref})', OBJREF, flags='number zero_arg'),
    'isplayerinregion': Cmd('TES4Polyfill.InRegion({p0})', types={0: 'GlobalVariable'}, flags='cmp_bool'),
    'getcurrentaiprocedure': Cmd('TES4Polyfill.AIProcedure({ref})', ACTOR, flags='actor_only zero_arg'),
    'islimbgone': Cmd('TES4Polyfill.LimbGone({ref}, {i0})', ACTOR, flags='actor_only cmp_bool'),
    'setactorrefessential': Cmd('TES4Polyfill.SetRefEssential({ref}, {b0})', ACTOR, flags='actor_only', max_args=1),
    'ishardcore': Cmd(f'{_HARDCORE[0]}.IsOn()', self_type=_HARDCORE, flags='zero_arg cmp_bool'),
    'isalwayshardcore': Cmd(f'{_HARDCORE[0]}.IsAlways()', self_type=_HARDCORE, flags='zero_arg cmp_bool'),
    'behemoth': Cmd(f'{_HARDCORE[0]}.IsAlways()', self_type=_HARDCORE, flags='zero_arg cmp_bool'),
    'sethardcore': Cmd(f'{_HARDCORE[0]}.SetHardcore({{b0}})', self_type=_HARDCORE, defaults={0: '1'}),
    'showblackjackmenuparams': _casino_game(1),
    'showroulettemenuparams': _casino_game(2),
    'showslotmachinemenuparams': _casino_game(3),
    'getcasinowinningslevel': Cmd('{p0}.GetLevel()', types=_CASINO_DATA),
    'showcaravanmenu': Cmd(f'{_CASINO[0]}.OpenCaravan({{ref}}, {{p0}}, {{i1}}, {{f2}})', ACTOR, types={0: 'FormList'},
                           self_type=_CASINO, defaults={1: '0', 2: '0.0'}, flags='actor_only'),
    'addcardtoplayer': Cmd(f'{_CASINO[0]}.AddCard({{ref}})', OBJREF, self_type=_CASINO, flags='zero_arg'),
    'sendassaultalarm': Cmd(f'{STANDINGS_PROPERTY}.AssaultAlarm({{ref}}, {{a0}}, {{a1}})', ACTOR, types={1: 'Faction'},
                            defaults={0: 'None', 1: 'None'}, flags='actor_only actor_arg',
                            self_type=(STANDINGS_PROPERTY, STANDINGS_SCRIPT)),
    'stopcombatalarmonactor': Cmd('TES4_FalloutCrime.TES4StopAlarm({ref}, TES4PlayerEnemyFactions)', ACTOR,
                                  self_type=ENEMY_LIST, flags='zero_arg'),
    'gettalkedtopc': Cmd(f'({{ref}}.GetValue({av_property("TalkedToPC")}) != 0.0)', ACTOR,
                         self_type=_av('TalkedToPC'), flags='actor_only zero_arg cmp_bool'),
    'gettalkedtopcp': Cmd(f'({{ref}}.GetValue({av_property("TalkedToPC")}) != 0.0)', ACTOR,
                          self_type=_av('TalkedToPC'), flags='actor_only zero_arg cmp_bool'),
    **_NATIVES, **_KEPT_STATE, **_WEATHER, **_EXTENDER, **_CHECKS,
}.items()}


#: A row that is one call and nothing else: `X.Name({ref}, {a0})`.
_WHOLE_CALL_RE = re.compile(r'(?:[\w{}]+\.)*(\w+)\([^()]*\)')


def target_row(row):
    """`row`, or its Fallout 4 row on that target (None stays None)."""
    return FALLOUT4_ROWS.get(row, row) if is_fallout4() and row is not None else row


def _flagged(flag: str) -> frozenset:
    """Commands whose Fallout 4 row carries `flag`."""
    return frozenset(name for name, row in COMMAND_ROWS.items() if flag in getattr(FALLOUT4_ROWS.get(row), 'flags', ()))


#: Commands a Fallout 4 row makes Bool: `X == 1` is `X` (cmp_bool, and bare_bool too for returns_bool).
#: See: docs/fork/fo4_pipeline.md#caprica-temp-alias
COMPARISON_BOOL = _flagged('cmp_bool')
BOOL_VALUED = COMPARISON_BOOL | _flagged('bare_bool')
#: The Papyrus calls those rows write, in lower case: each answers with a Bool.
BOOL_CALLS = frozenset(match.group(1).lower() for name in BOOL_VALUED
                       if (match := _WHOLE_CALL_RE.fullmatch(FALLOUT4_ROWS[COMMAND_ROWS[name]].emit)))
#: Commands a Fallout 4 row answers with a number (GetLocked's 0/1/2), whatever Skyrim's row says.
NUMBER_VALUED = _flagged('number')
