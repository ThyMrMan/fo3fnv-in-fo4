"""FOSE, xNVSE and JIP LN runtime natives (F3NV.dll) and converter lowering on Fallout 4.

See: docs/fork/nvse_script_language.md
"""

import collections
from pathlib import Path
import re
import struct
from types import SimpleNamespace

import pytest

from fo4_import.spike import attach as fo4_attach, conditions as C, globals as fo4_globals, items as fo4_items, script_runner as fo4_script_runner
from fo4_import.spike.say_topics import conditions_of
from fo4_import.spike.type_tests import ANIM_TYPES, anim_keyword
from script_convert import lambdas_fallout4, pipeline as sc_pipeline, script_runner as sr, udf_fallout4
from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from script_convert.record_names import PLUGINS_ENV
from script_convert.target import FALLOUT4, TARGET_ENV
from script_convert.terminal_fragments import terminal_fragments_psc

ROOT = Path(__file__).resolve().parents[1]
EXTENDER_CPP = (ROOT / 'fo4_runtime/fo4_condition/extender.cpp').read_text(encoding='utf-8')
EXTENDER_TRAITS_CPP = (ROOT / 'fo4_runtime/fo4_condition/extender_traits.cpp').read_text(encoding='utf-8')
EXTENDER_IO_CPP = (ROOT / 'fo4_runtime/fo4_condition/extender_io.cpp').read_text(encoding='utf-8')
EVENTS_CPP = (ROOT / 'fo4_runtime/fo4_condition/events.cpp').read_text(encoding='utf-8')
CROSSHAIR_CPP = (ROOT / 'fo4_runtime/fo4_condition/crosshair.cpp').read_text(encoding='utf-8')
CELL_REFS_CPP = (ROOT / 'fo4_runtime/fo4_condition/cell_refs.cpp').read_text(encoding='utf-8')
NAMES_CPP = (ROOT / 'fo4_runtime/fo4_condition/names.cpp').read_text(encoding='utf-8')
WATER_CPP = (ROOT / 'fo4_runtime/fo4_condition/water.cpp').read_text(encoding='utf-8')
SOUNDS_CPP = (ROOT / 'fo4_runtime/fo4_condition/sounds.cpp').read_text(encoding='utf-8')
COMPASS_CPP = (ROOT / 'fo4_runtime/fo4_condition/compass.cpp').read_text(encoding='utf-8')
INPUT_CPP = (ROOT / 'fo4_runtime/fo4_condition/input.cpp').read_text(encoding='utf-8')
TEXTS_CPP = (ROOT / 'fo4_runtime/fo4_condition/texts.cpp').read_text(encoding='utf-8')
QUEST_ITEMS_CPP = (ROOT / 'fo4_runtime/fo4_condition/quest_items.cpp').read_text(encoding='utf-8')
QUEST_FAIL_CPP = (ROOT / 'fo4_runtime/fo4_condition/quest_fail.cpp').read_text(encoding='utf-8')
QUEST_RESTART_CPP = (ROOT / 'fo4_runtime/fo4_condition/quest_restart.cpp').read_text(encoding='utf-8')
CHECKS_CPP = (ROOT / 'fo4_runtime/fo4_condition/checks.cpp').read_text(encoding='utf-8')
BARTER_CPP = (ROOT / 'fo4_runtime/fo4_condition/barter.cpp').read_text(encoding='utf-8')
PLACES_CPP = (ROOT / 'fo4_runtime/fo4_condition/places.cpp').read_text(encoding='utf-8')
SNEAK_CPP = (ROOT / 'fo4_runtime/fo4_condition/sneak.cpp').read_text(encoding='utf-8')
MINES_CPP = (ROOT / 'fo4_runtime/fo4_condition/mine_xp.cpp').read_text(encoding='utf-8')
WAIT_CPP = (ROOT / 'fo4_runtime/fo4_condition/wait_travel.cpp').read_text(encoding='utf-8')
ACTIVATION_CPP = (ROOT / 'fo4_runtime/fo4_condition/activation.cpp').read_text(encoding='utf-8')
MESSAGE_BOX_CPP = (ROOT / 'fo4_runtime/fo4_condition/message_box.cpp').read_text(encoding='utf-8')
AUXVAR_CPP = (ROOT / 'fo4_runtime/fo4_condition/auxvar.cpp').read_text(encoding='utf-8')
EXTENDER_PSC = (ROOT / 'script_convert/static_scripts/fallout4/F3NV_Extender.psc').read_text(encoding='utf-8')
HARDCORE_PSC = (ROOT / 'script_convert/static_scripts/fallout4/F3NV_Hardcore.psc').read_text(encoding='utf-8')
POLYFILL_FO4 = (ROOT / 'script_convert/static_scripts/fallout4/overrides/TES4Polyfill.psc').read_text(encoding='utf-8')
PLUGIN_CPP = (ROOT / 'fo4_runtime/fo4_condition/plugin.cpp').read_text(encoding='utf-8')
BUILD_BAT = (ROOT / 'fo4_runtime/fo4_condition/build.bat').read_text(encoding='utf-8')

#: (FormID, EditorID, signature) for converter fixture records.
RECORDS = (
    ('00000001', 'MyList', 'FLST'),
    ('00000002', 'MyItem', 'MISC'),
    ('00000003', 'MyQuest', 'QUST'),
    ('00000004', 'MyUDF', 'SCPT'),
    ('00000005', 'MyActor', 'ACHR'),
    ('00000006', 'MyFaction', 'FACT'),
    ('00000007', 'MyFaction2', 'FACT'),
    ('00000008', 'MyIdle', 'IDLE'),
    ('0000000A', 'MyMsg', 'MESG'),
    ('0000000B', 'MyWeap', 'WEAP'),
    ('0000000C', 'MyArmor', 'ARMO'),
    ('0000000D', 'MyKey', 'KEYM'),
    ('0000000E', 'MySpell', 'SPEL'),
    ('0000000F', 'MyCell', 'CELL'),
    ('00000010', 'MyEffect', 'MGEF'),
    ('00000011', 'MyWorld', 'WRLD'),
    ('00000012', 'MySellUDF', 'SCPT'),
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

@pytest.fixture
def fo4_convert(monkeypatch):
    """Converter targeting Fallout 4 with TestMod.esp active and RECORDS in its graph."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    monkeypatch.setenv(PLUGINS_ENV, 'FalloutNV.esm|TestMod.esp')
    xref = CrossRefGraph()
    for fid, edid, sig in RECORDS:
        xref.edid_to_formid[edid.lower()], xref.formid_to_edid[fid], xref.record_type[fid] = fid, edid, sig

    def convert(source: str, extends: str = 'Quest', edid: str = 'TestScript') -> list:
        """Convert `source` and return stripped Papyrus lines."""
        return [ln.strip() for ln in ScriptConverter(xref).convert_standalone(edid, source, extends, edid).splitlines()]
    return convert


def _block(statements: str, decls: str = '') -> str:
    """Wrap `decls` and `statements` in a GameMode script."""
    return f'scn TestScript\n{decls}begin GameMode\n{statements}\nend\n'


# ---------------------------------------------------------------------------
# F3NV.dll and Papyrus contract
# ---------------------------------------------------------------------------

def test_extender_cpp_registers_every_native_in_f3nv_extender_psc():
    """The DLL's sources register every F3NV_Extender native, and plugin.cpp starts each of them."""
    for src in (' extender.cpp ', ' extender_traits.cpp ', ' extender_io.cpp ', ' auxvar.cpp ', ' events.cpp ',
                ' crosshair.cpp ', ' input.cpp ', ' texts.cpp ', ' quest_items.cpp ', ' quest_fail.cpp ', ' quest_restart.cpp ',
                ' cell_refs.cpp ', ' compass.cpp ', ' activation.cpp ', ' message_box.cpp ', ' names.cpp ', ' water.cpp ',
                ' sounds.cpp ', ' checks.cpp ', ' places.cpp ', ' sneak.cpp ', ' mine_xp.cpp '):
        assert src in BUILD_BAT
    for call in ('RegisterExtender(vm)', 'RegisterExtenderTraits(vm)', 'RegisterExtenderIO(vm)',
                 'OnExtenderGameLoaded(', 'RegisterAuxVars(vm)', 'InitAuxVarSerialization(',
                 'RegisterEngineEvents(vm)', 'RegisterTexts(vm)', 'ListenForEngineEvents()', 'HookDescriptions()',
                 'HookStageDone()', 'RegisterQuestFail(vm)', 'RegisterQuestItems(vm)', 'HookQuestItems()',
                 'RegisterCellRefs(vm)', 'RegisterCompass(vm)', 'RegisterActivation(vm)', 'RegisterMessageBox(vm)',
                 'HookActivation(', 'ResetActivations()', 'RegisterInput(vm)', 'ListenForKeys(', 'ResetLoops()', 'HookButtons()',
                 'RegisterNames(vm)', 'RegisterWater(vm)', 'RegisterQuestRestart(vm)', 'HookQuestRestart()', 'RegisterChecks(vm)',
                 'RegisterBarter(vm)', 'RegisterPlaces(vm)', 'RegisterWait(vm, g_tasks)', 'RegisterSneak(vm)',
                 'RegisterMines(vm)'):
        assert call in PLUGIN_CPP
    declared = re.findall(r'^(?:\w+(?:\[\])? )?Function (\w+)\(.*Global Native', EXTENDER_PSC, re.M)
    registered = re.findall(r'"(\w+)", EXTENDER_SCRIPT',
                            EXTENDER_CPP + EXTENDER_TRAITS_CPP + EXTENDER_IO_CPP + AUXVAR_CPP + EVENTS_CPP + TEXTS_CPP
                            + QUEST_ITEMS_CPP + QUEST_FAIL_CPP + QUEST_RESTART_CPP + INPUT_CPP + CROSSHAIR_CPP + CELL_REFS_CPP
                            + COMPASS_CPP + ACTIVATION_CPP + MESSAGE_BOX_CPP + NAMES_CPP + WATER_CPP + SOUNDS_CPP + CHECKS_CPP
                            + BARTER_CPP + PLACES_CPP + WAIT_CPP + SNEAK_CPP + MINES_CPP)
    assert sorted(declared) == sorted(registered) and len(declared) == 189


def test_the_detonator_sets_off_the_charges_its_user_placed(fo4_convert):
    """FNV's Detonator script: the command on the player, as a native."""
    out = fo4_convert(_block('player.DetonatePlacedExplosives'))
    assert 'F3NV_Extender.DetonatePlaced(Game.GetPlayer())' in out and ';NE:' not in out


def test_every_mine_laid_is_disarmed(fo4_convert):
    """Fallout 3's DisableAllMines, before Dad's last scene."""
    out = fo4_convert(_block('DisableAllMines'))
    assert 'F3NV_Extender.DisarmMines()' in out and ';NE:' not in out


def test_a_script_hides_the_general_loading_screens(fo4_convert):
    """SetLocationSpecificLoadScreensOnly sets the helper global the screens test."""
    out = fo4_convert(_block('SetLocationSpecificLoadScreensOnly 1'))
    assert {'TES4OwnLoadScreensOnly.SetValue(1 as Float)',
            'GlobalVariable Property TES4OwnLoadScreensOnly Auto Const'} <= set(out), out


def test_a_projectiles_weapon_and_shooter(fo4_convert):
    """GetProjectileRefWeapon is a form, GetProjectileRefSource a reference; both read the projectile in the world."""
    got = fo4_convert(_block('set r to GetLinkedRef\nset w to r.GetProjectileRefWeapon\nset s to r.GetProjectileRefSource\n'
                             'if GetWeaponType (r.GetProjectileRefWeapon) == 10\nset n to 1\nendif', 'ref r\nref w\nref s\nint n\n'))
    assert 'Form Property w Auto' in got and 'ObjectReference Property s Auto' in got
    assert 'w = F3NV_Extender.ProjectileForm(r, 1)' in got
    assert any(ln.startswith('s = ') and 'F3NV_Extender.ProjectileForm(r, 0) as ObjectReference' in ln for ln in got), got
    assert 'If F3NV_Extender.GetWeaponFloat(F3NV_Extender.ProjectileForm(r, 1), 20) == 10' in got


def test_how_deep_an_actor_stands_in_water(fo4_convert):
    """GetWaterImmersionPerc is a number, 0 to 1."""
    got = fo4_convert(_block('set r to GetLinkedRef\nif r.GetWaterImmersionPerc < 0.5\nset n to 1\nendif', 'ref r\nint n\n'))
    assert 'If F3NV_Extender.WaterImmersion(r) < 0.5' in got


def test_a_sound_a_script_plays_can_be_stopped(fo4_convert):
    """From one reference, or from anywhere; whether it plays is a Bool."""
    got = fo4_convert(_block('set r to GetLinkedRef\nStopSound MySound\nStopSoundAlt MySound r\n'
                             'if player.IsSoundPlaying MySound == 0\nset n to 1\nendif', 'ref r\nint n\n'))
    assert 'F3NV_Extender.StopSound(MySound)' in got and 'F3NV_Extender.StopSound(MySound, r)' in got
    assert any('F3NV_Extender.IsSoundPlaying(MySound)' in line and line.startswith('If ') for line in got), got


def test_the_dll_knows_every_weapon_type_keyword_in_order():
    """GetWeaponFloat reads the keywords type_tests stamps, in FNV's order."""
    listed = re.search(r'FNV_WEAPON_TYPES\[\] = \{(.*?)\};', EXTENDER_TRAITS_CPP, re.S)[1]
    assert re.findall(r'"(\w+)"', listed) == [anim_keyword(n) for n in range(len(ANIM_TYPES))]


@pytest.mark.parametrize('line', ['set n to GetWeaponType MyWeap', 'set n to GetWeapType MyWeap'])
def test_a_weapons_type_is_its_fnv_type(fo4_convert, line):
    """GetWeaponType reads trait 20."""
    assert 'n = F3NV_Extender.GetWeaponFloat(MyWeap, 20) as Int' in fo4_convert(_block(line, 'int n\n'))


@pytest.mark.parametrize(('line', 'want'), [
    ('if r.LNGetName == "Floor Sit"', 'If r.GetBaseObject().GetName() == "Floor Sit"'),
    ('if r.LNGetName != ""', 'If r.GetBaseObject().GetName() != ""')])
def test_lngetname_on_a_reference_is_a_call(fo4_convert, line, want):
    """A bare `ref.LNGetName` is the command, not a variable of the reference's script."""
    got = fo4_convert(_block(f'set r to GetLinkedRef\n{line}\nset n to 1\nendif', 'ref r\nint n\n'))
    assert want in got, got


#: Natives that change engine lists or actors, which only the game's own thread may.
GAME_THREAD = {'BaseAddItem', 'BaseRemoveItem', 'BaseGetItemCount', 'SetBaseKarma', 'AddNewEffect', 'RemoveNthEffect',
               'GetNumEffects', 'GetNthEffectBase', 'LeveledListClear', 'LeveledListRemoveNth', 'LeveledListRemoveForm',
               'LeveledListReplaceForm', 'FormFlags', 'SetOpenKey', 'SetWeaponDrawn', 'RetryWeapon',
               'SetObjectiveText', 'MenuReference', 'SetQuestItem', 'ReleaseQuestItem', 'QuestItems', 'FailQuest',
               'RefInSight', 'AimPoint'}


def test_only_thread_safe_natives_skip_the_frame_wait():
    """Each AnyThread name is registered in the same file; one that changes engine lists or actors is not there."""
    flagged = []
    for source in (EXTENDER_CPP, EXTENDER_TRAITS_CPP, EXTENDER_IO_CPP, AUXVAR_CPP, EVENTS_CPP, TEXTS_CPP, QUEST_FAIL_CPP,
                   QUEST_RESTART_CPP, INPUT_CPP, CROSSHAIR_CPP):
        names = re.findall(r'"(\w+)"', re.search(r'AnyThread\(vm, \{(.*?)\}\);', source, re.S)[1])
        assert set(names) <= set(re.findall(r'"(\w+)", EXTENDER_SCRIPT', source))
        flagged += names
    assert len(flagged) == len(set(flagged)) and not GAME_THREAD & set(flagged)
    assert {'GetLoadedTypeSlice', 'GetPerkTrait', 'AuxVarGetFlt'} <= set(flagged)


def test_a_refused_draw_is_asked_for_again():
    """SetWeaponOut and SetAlert start FinishWeapon, which repeats while F3NV.dll says the draw still waits."""
    out = POLYFILL_FO4.split('Function SetWeaponOut(')[1].split('EndFunction')[0]
    assert 'F3NV_Extender.SetWeaponDrawn(akActor, False)' in out and '"FinishWeapon"' in out
    again = POLYFILL_FO4.split('Function FinishWeapon(')[1].split('EndFunction')[0]
    assert 'While tries > 0 && F3NV_Extender.RetryWeapon(akActor)' in again
    assert 'SetWeaponOut(a, True)' in POLYFILL_FO4.split('Function Alert(')[1].split('EndFunction')[0]


def test_polyfill_defines_every_extender_helper():
    """TES4Polyfill and F3NV_Hardcore FO4 scripts define all extender helpers."""
    for name in ('IsRefInList', 'ListAddForm', 'ListReplaceForm', 'ListRemoveNthForm', 'ListReplaceNthForm',
                 'PlayerDetection', 'ActorDetected', 'GetScriptForm', 'AddItemAlt', 'EquipItemAlt', 'FailQuest', 'SetBit', 'ListToArray', 'StringsToArray',
                 'ItemRefHealth', 'SetWeaponOut', 'SetLockedOut', 'IsOwned', 'MoveToCell', 'LeveledListAddForm',
                 'PairsToMap', 'ArrayKeys', 'ArrayPacked', 'ArrayCat', 'ArrayInsert', 'ArrayInsertRange',
                 'ArrayResize', 'ArrayFirst', 'ArrayLast', 'ArrayStep', 'ArraySort', 'ArrayUnique',
                 'ArrayRange', 'InCombatWith', 'Distance2D', 'DismemberLimb', 'LimbPart', 'LimbsGone', 'KillLimb', 'EngineCheck', 'InZone', 'InCritStage', 'HitPart', 'SetRefEssential', 'ActorUp', 'ArrayInit', 'ArrayCount', 'ArrayEquals', 'ArrayGetNth', 'ArrayDump',
                 'GetActorsByLevel', 'GetRefs', 'DispatchEvent', 'ActiveMenuMode', 'LoadedTypeForms'):
        assert re.search(rf'Function {name}\(', POLYFILL_FO4)
    assert re.search(r'Function ToggleTracking\(', HARDCORE_PSC)
    assert re.search(r'Function SetStageThreshold\(', HARDCORE_PSC)


# ---------------------------------------------------------------------------
# Version, load flags, FileExists and INI
# ---------------------------------------------------------------------------

def test_small_jip_commands_use_fallout_4s_own_calls(fo4_convert):
    """Combat targets, 2D distance, dismemberment and days passed; a date argument is dropped."""
    got = fo4_convert(_block('  if rA.IsInCombatWith player == 0 && rA.GetDistance2D player < 512\n'
                             '    rA.DismemberLimb 1 1\n    rA.DismemberLimb 5\n  endif\n'
                             '  set fDays to GetGameDaysPassed\n  set fDays to GetGameDaysPassed 2277 8 18 + 1',
                             'ref rA\nfloat fDays\n'))
    text = '\n'.join(got)
    assert 'TES4Polyfill.InCombatWith(' in text and 'TES4Polyfill.Distance2D(rA, Game.GetPlayer()) < 512' in text
    assert re.findall(r'DismemberLimb\(.*?, (\d+), (\w+)\)', text) == [('1', 'true'), ('5', 'false')]
    assert 'fDays = GameDaysPassed.GetValue()' in got and 'fDays = GameDaysPassed.GetValue() + 1' in got
    assert not any(mark in text for mark in (';NE:', ';TODO'))


def test_a_script_reads_the_radiation_where_an_actor_stands(fo4_convert):
    """GetRadiationLevel and JIP's Alt read it from the actor's effects.

    See: docs/fork/fo4_pipeline.md#radiation-level
    """
    got = fo4_convert(_block('  set f to player.GetRadiationLevel\n  if rA.GetRadiationLevelAlt >= 1\n    set f to 0\n  endif',
                             'ref rA\nfloat f\n'))
    assert 'f = TES4Polyfill.GetRadiationLevel(Game.GetPlayer())' in got
    assert any('TES4Polyfill.GetRadiationLevel(rA' in ln and '>= 1' in ln for ln in got)


def test_the_commands_quest_mods_use(fo4_convert):
    """Being seen, dividing by the time multiplier, moving items, renaming, stopping an idle, clamping."""
    got = fo4_convert(_block('  if GetPCDetectionState > 0 && player.GetPCDetectionState < 3\n    rA.StopIdle\n  endif\n'
                             '  set f to f + GetSecondsPassed/GetGlobalTimeMultiplier\n  set i to clamp (20 * (GetItemValue MyItem)) 1 1000\n'
                             '  player.RemoveItemTarget MyItem rA 2\n  player.RemoveItemTarget MyItem rA\n'
                             '  player.RemoveItemTarget MyItem rA 0 0\n  RemoveFormFromFormlist MyList MyItem\n'
                             '  rA.SetFullNameAlt "Mary"\n  SetFullNameAlt "Mary" MyItem',
                             'ref rA\nfloat f\nint i\n'))
    text = '\n'.join(got)
    assert 'If TES4Polyfill.PlayerDetection() > 0 && TES4Polyfill.PlayerDetection() < 3' in got
    assert re.search(r'^f = f \+ \S+ / 1\.0$', text, re.M) and 'TES4Polyfill.StopIdle(rA)' in text
    assert 'i = Math.Min(Math.Max((20 * MyItem.GetGoldValue()) as Float, 1 as Float), 1000 as Float) as Int' in got
    assert [line.split('RemoveItem')[1] for line in got if '.RemoveItem(' in line] == \
        [f'(MyItem, {n}, True, rA)' for n in ('2 as Int', '-1', '-1')]
    assert 'MyList.RemoveAddedForm(MyItem)' in got
    assert 'rA.GetBaseObject().SetName("Mary")' in got and 'MyItem.SetName("Mary")' in got
    assert not any(mark in text for mark in (';NE:', ';TODO'))


def test_the_name_of_a_reference_is_its_base_forms(fo4_convert):
    """A placed reference has no name of its own; a base record does."""
    got = fo4_convert(_block('  let s := LNGetName rA\n  let s := LNGetName MyItem\n  let s := GetName rA',
                             'ref rA\nstring_var s\n'))
    assert got.count('s = rA.GetBaseObject().GetName()') == 2 and 's = MyItem.GetName()' in got


def test_fose_and_nvse_version_reads(fo4_convert):
    """FOSE 1.3.2 and xNVSE 6.49 version commands emit numeric literals."""
    got = fo4_convert(_block('set i to GetFOSEVersion + GetFOSERevision + GetFOSEBeta\nset f to GetNVSEVersionFull',
                             'int i\nfloat f\n'))
    assert 'i = 1 + 3 + 2' in got
    assert 'f = 6.49' in got


def test_game_restarted_and_game_loaded_call_f3nv_extender(fo4_convert):
    """GetGameRestarted and GetGameLoaded pass the script name and simplify == 0 / == 1 comparisons."""
    got = fo4_convert(_block('if (GetGameRestarted)\n  set b to 1\nendif\n'
                             'if GetGameLoaded == 0\n  set b to 2\nendif\n'
                             'set b to GetGameLoaded', 'int b\n'))
    assert 'If (F3NV_Extender.GameRestarted("TestScript"))' in got
    assert 'If !(F3NV_Extender.GameLoaded("TestScript"))' in got
    assert 'b = F3NV_Extender.GameLoaded("TestScript") as Int' in got


def test_file_exists_and_ini_commands(fo4_convert):
    """FileExists and Get/SetINI* emit F3NV_Extender calls with active plugin fallback and Float->Int casts."""
    got = fo4_convert(_block(
        'if FileExists "config\\Mod.ini" == 1\n'
        '  set iFlag to GetINIFloat "General:iFlag" "Sub\\Mod.ini"\n'
        '  let sVal := GetINIString "General:sName"\n'
        '  SetINIFloat "General:iFlag" 2.5 "Mod.ini"\n'
        '  SetINIString "General:sName" "hi"\n'
        'endif\n'
        'if FileExists "meshes" 1\n'
        '  set iFlag to 1\n'
        'endif',
        'int iFlag\nstring_var sVal\n'))
    assert 'If F3NV_Extender.FileExists("config\\\\Mod.ini", false)' in got
    assert 'iFlag = F3NV_Extender.GetINIFloat("General:iFlag", "Sub\\\\Mod.ini", "TestMod.esp") as Int' in got
    assert 'sVal = F3NV_Extender.GetINIString("General:sName", "", "TestMod.esp")' in got
    assert 'F3NV_Extender.SetINIFloat("General:iFlag", 2.5, "Mod.ini", "TestMod.esp")' in got
    assert 'F3NV_Extender.SetINIString("General:sName", "hi", "", "TestMod.esp")' in got
    assert 'If F3NV_Extender.FileExists("meshes", true)' in got


# ---------------------------------------------------------------------------
# Forms, lists, items, movement and ScriptWait
# ---------------------------------------------------------------------------

def test_get_form_from_mod_and_is_form_valid(fo4_convert):
    """Literal hex IDs fold to Game.GetFormFromFile; dynamic IDs call HexToInt; VarDecl refs type as Form."""
    got = fo4_convert(_block(
        'ref rLit = GetFormFromMod "Other.esp", "0055BB"\n'
        'set rDyn to GetFormFromMod "Other.esp", sHex\n'
        'if IsFormValid rLit == 1\n'
        '  set i to 1\n'
        'endif',
        'string_var sHex\nref rDyn\nint i\n'))
    assert 'Form Property rLit Auto' in got
    assert 'Form Property rDyn Auto' in got
    assert 'rLit = Game.GetFormFromFile(0x0055BB, "Other.esp")' in got
    assert 'rDyn = Game.GetFormFromFile(F3NV_Extender.HexToInt(sHex), "Other.esp")' in got
    assert 'If (rLit != None)' in got


def test_list_item_movement_and_script_wait_commands(fo4_convert):
    """FormList, AddItemAlt, EquipItemAlt, MoveToEditorPosition, GetDistance3D and ScriptWait lower cleanly."""
    got = fo4_convert(_block(
        'ListAddForm MyList MyItem\n'
        'set n to ListGetCount MyList\n'
        'set r to ListGetNthForm MyList 0\n'
        'if IsRefInList MyList MyActor >= 0\n'
        '  set n to MyActor.IsRefInList MyList\n'
        'endif\n'
        'player.AddItemAlt MyItem 2 75 1 0\n'
        'player.EquipItemAlt MyItem\n'
        'set d to MyActor.GetDistance3D PlayerRef\n'
        'MyActor.MoveToEditorPosition 1\n'
        'ScriptWait 120',
        'int n\nfloat d\nref r\n'))
    assert 'Form Property r Auto' in got
    assert 'TES4Polyfill.ListAddForm(MyList, MyItem)' in got
    assert 'n = MyList.GetSize()' in got
    assert 'r = MyList.GetAt(0)' in got
    assert 'If TES4Polyfill.IsRefInList(MyList, MyActor) >= 0' in got
    assert 'n = TES4Polyfill.IsRefInList(MyList, MyActor)' in got
    assert 'TES4Polyfill.AddItemAlt(Game.GetPlayer(), MyItem, 2, 75 as Float, true, false)' in got
    assert 'TES4Polyfill.EquipItemAlt(Game.GetPlayer(), MyItem, false, true)' in got
    assert 'd = MyActor.GetDistance(Game.GetPlayer())' in got
    assert 'MyActor.MoveToMyEditorLocation()' in got
    assert 'Utility.Wait((120 as Float) / 60.0)' in got


# ---------------------------------------------------------------------------
# Event handlers and Skyrim isolation
# ---------------------------------------------------------------------------

def test_post_load_note_added_and_quest_stage_event_handlers(fo4_convert):
    """PostLoadGame, SetOnNoteAddedEventHandler and SetOnQuestStageEventHandler register FO4 remote events."""
    got = fo4_convert(_block(
        'SetEventHandler "PostLoadGame" MyUDF\n'
        'SetOnNoteAddedEventHandler (begin Function {ref rNote}\n  AddNote rNote\nend) 1\n'
        'SetOnQuestStageEventHandler MyUDF 1 MyQuest 100'))
    assert 'RegisterForRemoteEvent(Game.GetPlayer(), "OnPlayerLoadGame")' in got
    assert 'Event Actor.OnPlayerLoadGame(Actor akSender)' in got
    assert 'TES4_MyUDF.TES4Call(None, 1)' in got
    assert 'RegisterForRemoteEvent(Game.GetPlayer(), "OnItemAdded")' in got
    assert 'If (akBaseItem is Book || akBaseItem is Holotape)' in got
    assert 'TES4Lambda1(akBaseItem)' in got
    assert 'RegisterForRemoteEvent(MyQuest, "OnStageSet")' in got
    assert 'Event Quest.OnStageSet(Quest akSender, int auiStageID, int auiItemID)' in got
    assert 'If akSender == MyQuest && auiStageID == 100' in got
    assert 'TES4_MyUDF.TES4Call(None, akSender, auiStageID)' in got


def test_a_number_as_an_event_filter(fo4_convert):
    """`"first"::1` on PostLoadGame is its success flag, not a form named 1."""
    got = fo4_convert(_block('SetEventHandler "PostLoadGame" MyUDF "first"::1'))
    assert 'If 1 == 1' in got
    assert not any('d1' in line for line in got)
    got = fo4_convert(_block('SetEventHandler "OnMagicEffectHit" MyUDF "first"::0'))
    assert any(line.strip().endswith(', None, None)') for line in got) and not any('d0' in line for line in got)


def test_on_add_formlist_filter_and_note_added_base_form(fo4_convert):
    """OnAdd FormList filters use HasForm, skip AddInventoryEventFilter beside NoteAdded, and type params Form."""
    got = fo4_convert(_block(
        'SetEventHandler "OnAdd" (begin Function {ref rItem}\n'
        '  set n to 1\n'
        'end) "first"::MyList "second"::PlayerRef\n'
        'SetOnNoteAddedEventHandler (begin Function {ref rNote}\n'
        '  set n to 2\n'
        'end) 1',
        'int n\n'))
    for want in (
        'FormList Property MyList Auto Const',
        'If MyList.HasForm(akBaseItem) && akSender == Game.GetPlayer()',
        'Form Property rItem Auto',
        'Form Property rNote Auto',
        'rItem = akArg0',
        'rNote = akArg0',
    ):
        assert want in got
    assert 'AddInventoryEventFilter(MyList)' not in got
    only_on_add = fo4_convert(_block(
        'SetEventHandler "OnAdd" (begin Function {ref rItem}\n  set n to 1\nend) "first"::MyList "second"::PlayerRef',
        'int n\n'))
    assert 'AddInventoryEventFilter(MyList)' in only_on_add


def test_slice4_bugfixes_none_base_object_form_downcast_and_quest_stop(monkeypatch):
    """Unimplemented None avoids .GetBaseObject(), Form assigns downcast, and StopQuest keeps event quests alive."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    monkeypatch.setenv(PLUGINS_ENV, 'FalloutNV.esm|TestMod.esp')
    xref = CrossRefGraph()
    for fid, edid, sig in RECORDS:
        xref.edid_to_formid[edid.lower()], xref.formid_to_edid[fid], xref.record_type[fid] = fid, edid, sig
    xref.record_scri['00000003'] = '00000009'
    xref.script_formid_to_edid['00000009'] = 'PreLoad'

    src = (
        'scn PreLoad\nint n\nref rObj\nbegin MenuMode 4\n'
        '  StopQuest MyQuest\n'
        '  if GetWeaponItemMod 1 MyItem == MyItem\n'
        '    set rObj to GetFormFromMod "Other.esp" "001984"\n'
        '    rObj.Enable\n'
        '  endif\n'
        '  SetEventHandler "NewGame" (begin Function {}\n    set n to 1\n  end)\n'
        '  SetEventHandler "NewGame" (begin Function {}\n    set n to 2\n  end)\n'
        'end\n'
    )
    got = [ln.strip() for ln in ScriptConverter(xref).convert_standalone('PreLoad', src, 'Quest', 'PreLoad').splitlines()]
    assert not any('None.GetBaseObject()' in ln for ln in got)
    for want in (
        '; MyQuest.Stop()  ;FO4: kept running for registered remote events',
        'If F3NV_Extender.NewGame("PreLoad:TES4Lambda1")',
        'TES4Lambda1()',
        'If F3NV_Extender.NewGame("PreLoad:TES4Lambda2")',
        'TES4Lambda2()',
    ):
        assert want in got

    frag_rec = {
        'FormID': '000E2C55', 'EditorID': 'VMS03Terminal', 'ItemCount': '1',
        'Item[0].Text': 'Freeside',
        'Item[0].Script': 'ref rForm\nset rForm to GetFormFromMod "Other.esp" "001984"\nrForm.Enable\n',
    }
    frag = [ln.strip() for ln in terminal_fragments_psc(frag_rec, xref).splitlines()]
    assert 'ObjectReference rForm = None' in frag
    assert 'rForm = Game.GetFormFromFile(0x001984, "Other.esp") as ObjectReference' in frag


def test_slice4_ini_default_leveled_list_base_inventory_faction_and_idle(fo4_convert):
    """Slice 4 INI-or-default, LeveledList*, Base*Item, GetFactionCombatReaction, PlayIdleEx and GetCauseOfDeath."""
    got = fo4_convert(_block(
        'set n to GetINIFloatOrDefault_Cached "Features:bOnFire" "Goodies.ini" 1\n'
        'let s := GetINIStringOrDefault "General:sTag" "Goodies.ini" "def"\n'
        'set f to GetINIFloat_Cached "General:fVal" "Goodies.ini"\n'
        'LeveledListRemoveForm MyList MyItem\n'
        'LeveledListReplaceForm MyList MyItem MyActor\n'
        'if LeveledListHasFormDeep MyList MyItem == 1\n'
        '  set n to BaseGetItemCount MyItem MyActor\n'
        '  BaseAddItem MyItem 2 MyActor\n'
        '  BaseRemoveItem MyItem 1 MyActor\n'
        'endif\n'
        'set n to GetFactionCombatReaction MyFaction MyFaction2\n'
        'MyActor.PlayIdleEx MyIdle\n'
        'set n to MyActor.GetCauseOfDeath',
        'int n\nfloat f\nstring_var s\n'))
    for want in (
        'n = F3NV_Extender.GetINIFloatOrDefault("Features:bOnFire", "Goodies.ini", "TestMod.esp", 1 as Float) as Int',
        's = F3NV_Extender.GetINIStringOrDefault("General:sTag", "Goodies.ini", "TestMod.esp", "def")',
        'f = F3NV_Extender.GetINIFloat("General:fVal", "Goodies.ini", "TestMod.esp")',
        'F3NV_Extender.LeveledListRemoveForm(MyList, MyItem)',
        'F3NV_Extender.LeveledListReplaceForm(MyList, MyItem, MyActor)',
        'If F3NV_Extender.LeveledListHasForm(MyList, MyItem, true)',
        'n = F3NV_Extender.BaseGetItemCount(MyActor, MyItem)',
        'F3NV_Extender.BaseAddItem(MyActor, MyItem, 2 as Int)',
        'F3NV_Extender.BaseRemoveItem(MyActor, MyItem, 1 as Int)',
        'n = F3NV_Extender.GetFactionCombatReaction(MyFaction, MyFaction2)',
        'MyActor.PlayIdle(MyIdle)',
    ):
        assert want in got
    assert not any('not declared' in ln for ln in got)


def test_batch3_strings_keywords_menu_events_and_helpers(fo4_convert):
    """Batch 3 string, JIP keyword, menu event, hardcore, item value/health and MessageExAlt lower cleanly."""
    got = fo4_convert(_block(
        'set n to sv_Length s\n'
        'set n to sv_Find "ab" s 1 5 1\n'
        'set n to sv_Count "a" s\n'
        'sv_Replace "a|b" s\n'
        'sv_Insert "x" s 2\n'
        'let s2 := sv_SubString s 1 3\n'
        'set n to sv_Compare "hi" s 1\n'
        'let s2 := ToLower s\n'
        'let s2 := sv_ToUpper s\n'
        'let s2 := sv_Percentify s\n'
        'set f to GetPluginVersion "JIP LN NVSE"\n'
        'AssignKeyword MyItem "MyTag"\n'
        'if HasKeyword MyItem "MyTag" == 1\n'
        '  let arr := GetKeywordForms "MyTag"\n'
        'endif\n'
        'ToggleHardcoreTracking 0\n'
        'set n to GetValueAlt MyItem\n'
        'SetValueAlt MyItem 50\n'
        'ListReplaceForm MyList MyItem MyActor\n'
        'set f to MyActor.GetItemRefCurrentHealth\n'
        'MessageExAlt 2 "Hi %g" f\n'
        'SetOnMenuOpenEventHandler MyUDF 1 1009\n'
        'SetOnMenuCloseEventHandler MyUDF 0 1009',
        'int n\nfloat f\nstring_var s\nstring_var s2\narray_var arr\n'))
    for want in (
        'n = F3NV_Extender.StrLength(s)',
        'n = F3NV_Extender.StrFind(s, "ab", 1 as Int, 5 as Int, true)',
        'n = F3NV_Extender.StrCount(s, "a", 0, -1, false)',
        's = F3NV_Extender.StrReplace(s, "a|b", 0, -1, false)',
        's = F3NV_Extender.StrInsert(s, "x", 2 as Int)',
        's2 = F3NV_Extender.StrSub(s, 1 as Int, 3 as Int)',
        'n = F3NV_Extender.StrCompare(s, "hi", true)',
        's2 = F3NV_Extender.StrLower(s)',
        's2 = F3NV_Extender.StrUpper(s)',
        's2 = F3NV_Extender.StrPercentify(s)',
        'f = F3NV_Extender.PluginVersion("JIP LN NVSE")',
        'F3NV_Extender.AssignKeyword(MyItem, "MyTag")',
        'If F3NV_Extender.HasKeyword(MyItem, "MyTag")',
        'arr = CRUI_Array.FromForms(F3NV_Extender.GetKeywordForms("MyTag"))',
        'TES4Hardcore.ToggleTracking(false)',
        'n = MyItem.GetGoldValue()',
        'MyItem.SetGoldValue(50)',
        'TES4Polyfill.ListReplaceForm(MyList, MyItem, MyActor)',
        'f = TES4Polyfill.ItemRefHealth(MyActor, false)',
        'Debug.Notification("Hi " + F3NV_Extender.FormatText("%g", 1, (f as String)))',
        'RegisterForMenuOpenCloseEvent("DialogueMenu")',
        'UnregisterForMenuOpenCloseEvent("DialogueMenu")',
        'Event OnMenuOpenCloseEvent(String asMenuName, Bool abOpening)',
    ):
        assert want in got


def test_script_runner_discovery_synthesis_and_ini_copy(tmp_path):
    """ScriptRunner discovers gr_/ln_ files, synthesizes a MenuMode 4 Quest script, and copies mod INIs."""
    mod = tmp_path / 'mod_root'
    scripts = mod / 'NVSE' / 'Plugins' / 'Scripts'
    scripts.mkdir(parents=True)
    (scripts / 'gr_01_init.txt').write_text('call MyRestartUDF\n', encoding='utf-8')
    (scripts / 'ln_01_load.txt').write_text('call MyLoadUDF\n', encoding='utf-8')
    (scripts / 'ignored.txt').write_text('call SkipMe\n', encoding='utf-8')
    cfg = mod / 'Config'
    cfg.mkdir()
    (cfg / 'CoolMod.ini').write_text('[General]\niFlag=1\n', encoding='utf-8')

    gr, ln = sr.find_scripts((mod,))
    assert [p.name for p in gr] == ['gr_01_init.txt'] and [p.name for p in ln] == ['ln_01_load.txt']
    src = sr.synthesize('F3NVScriptRunner_CoolMod', gr, ln)
    assert 'begin MenuMode 4' in src and 'if (GetGameRestarted)' in src and 'call MyRestartUDF' in src
    assert 'if (GetGameLoaded)' in src and 'call MyLoadUDF' in src and 'SkipMe' not in src
    assert sr.is_vanilla_plugin('FalloutNV.esm') and not sr.is_vanilla_plugin('CoolMod.esp')

    exp = tmp_path / 'export' / 'CoolMod.esp'
    (exp / 'Config').mkdir(parents=True)
    (exp / 'Config' / 'CoolMod.ini').write_text('[General]\niFlag=1\n', encoding='utf-8')
    data = tmp_path / 'data'
    assert fo4_script_runner.copy_inis(exp, data) == 1
    assert (data / 'Config' / 'CoolMod.ini').read_text(encoding='utf-8') == '[General]\niFlag=1\n'


def test_globals_strip_fnv_constant_flag(monkeypatch, tmp_path):
    """Converted FNV GLOB records drop 0x40 (Constant) so FO4 GlobalVariable.SetValue() succeeds at run time."""
    records = [{'FormID': '0500CF91', 'EditorID': 'PWBDLCxDMSkillBookTracking',
                'FNAM.Type': 's', 'FLTV.Value': '0.0', 'RecordFlags': '64'}]
    monkeypatch.setattr(fo4_globals, 'export_records', lambda _d, _s: records)
    monkeypatch.setattr(fo4_globals, 'fo4_forms', lambda: {'GlobalVariable': {}})
    written = []
    builder = SimpleNamespace(
        fnv_id=lambda fid: int(fid, 16),
        writer=SimpleNamespace(add_record=lambda sig, blob: written.append((sig, blob))),
        counts=collections.Counter(),
    )
    out = fo4_globals.write_all(builder, tmp_path)
    assert out == {0x0500CF91: 0x0500CF91} and len(written) == 1
    sig, blob = written[0]
    flags = struct.unpack_from('<I', blob, 8)[0]
    assert sig == 'GLOB' and flags == 0


def test_attach_resolves_master_built_quest_script_properties():
    """ObjectScripts._made binds master-built QUST properties for both Quest and generated quest-script types."""
    scripts = fo4_attach.ObjectScripts.__new__(fo4_attach.ObjectScripts)
    scripts.quest_ids = {'vms42': '0013E5AF', 'unbuiltquest': '0013E5B0', 'ownquest': '01001000'}
    scripts.base_names, scripts.explosion_names = {}, {}
    scripts.builder = SimpleNamespace(
        in_masters=frozenset({0x0113E5AF}),
        ids=SimpleNamespace(is_own=lambda fid: (fid >> 24) == 1, held=lambda fid: 0x01000000 | (fid & 0xFFFFFF)),
        items=SimpleNamespace(by_name=lambda _n: None),
    )
    assert scripts._made('FALLOUTNV_VMS42QuestScript', 'VMS42') == 0x0113E5AF
    assert scripts._made('Quest', 'VMS42') == 0x0113E5AF
    assert scripts._made('Form', 'VMS42') == 0x0113E5AF
    assert scripts._made('Quest', 'UnbuiltQuest') is None
    assert scripts._made('Quest', 'OwnQuest') is None
    scripts.messages, scripts.message = {'NewTextMESG': {}}, {'NewTextMESG': 0x01005EE8}.get
    assert scripts._made('Form', 'NewTextMESG') == 0x01005EE8, 'GetFormDescription takes any form, a message too'
    assert scripts._made('Form', 'NoSuchForm') is None


def test_slice5_fo3_and_fnv_commands(fo4_convert):
    """Slice 5 FOSE/xNVSE/JIP mod index, BuildRef, messages, weapon/armor traits, locks, notes, cells & trace."""
    got = fo4_convert(_block(
        'set n to GetModIndex "Fallout3.esm"\n'
        'set n to GetSelfModIndex\n'
        'set r to BuildRef n 100\n'
        'set n to GetMessageFlags MyMsg\n'
        'SetMessageFlags MyMsg 1\n'
        'SetMessageDisplayTime MyMsg 4\n'
        'SetWeaponReach 1.5 MyWeap\n'
        'SetArmorAR 25 MyArmor\n'
        'set r to GetObjectEffect MyArmor\n'
        'SetObjectEffect MyArmor MySpell\n'
        'if IsPowerArmor MyArmor == 1\n'
        '  set f to Fmod 5.5 2.0\n'
        'endif\n'
        'AddNoteNS MyItem\n'
        'MyActor.SetWeaponOut 1\n'
        'SetLockedOut 1 MyActor\n'
        'MyActor.SetOpenKey MyKey\n'
        'if MyActor.IsOwned == 1\n'
        '  MyActor.CastImmediate MySpell PlayerRef\n'
        '  MyActor.MoveToCell MyCell 1 2 3\n'
        '  MyActor.RemoveAllPackages\n'
        'endif\n'
        'PrintDebug "hi"\n'
        'DebugPrint "val %g" f',
        'int n\nfloat f\nref r\n'))
    for want in (
        'Form Property r Auto',
        'n = F3NV_Extender.GetModIndex("Fallout3.esm")',
        'n = F3NV_Extender.GetModIndex("TestMod.esp")',
        'r = F3NV_Extender.BuildRef(n, 100)',
        'n = F3NV_Extender.GetMessageFlags(MyMsg)',
        'F3NV_Extender.SetMessageFlags(MyMsg, 1)',
        'F3NV_Extender.SetMessageDisplayTime(MyMsg, 4)',
        'F3NV_Extender.SetWeaponFloat(MyWeap, 0, 1.5 as Float)',
        'F3NV_Extender.SetArmorInt(MyArmor, 0, 25 as Int)',
        'r = F3NV_Extender.GetObjectEffect(MyArmor)',
        'F3NV_Extender.SetObjectEffect(MyArmor, MySpell)',
        'If F3NV_Extender.IsPowerArmor(MyArmor)',
        'f = F3NV_Extender.Fmod(5.5 as Float, 2.0 as Float)',
        'Game.GetPlayer().AddItem(MyItem, 1, True)',
        'TES4Polyfill.SetWeaponOut(MyActor, true)',
        'TES4Polyfill.SetLockedOut(MyActor, true)',
        'F3NV_Extender.SetOpenKey(MyActor, MyKey)',
        'If TES4Polyfill.IsOwned(MyActor, None)',
        'MySpell.Cast(MyActor, Game.GetPlayer())',
        'TES4Polyfill.MoveToCell(MyActor, MyCell, 1 as Float, 2 as Float, 3 as Float)',
        'TES4ScriptPackages.Remove(MyActor as Actor)',
        'Debug.Trace("hi")',
        'Debug.Trace("val " + F3NV_Extender.FormatText("%g", 1, (f as String)))',
    ):
        assert want in got


def test_breadth_math_bitwise_char_and_string_commands(fo4_convert):
    """Math/trig, bitwise, ASCII char tests, NumToHex, ToNumber, sv_Erase/Trim/GetChar/Split/Regex lower cleanly."""
    got = fo4_convert(_block(
        'set f to dSin 30 + dCos 60 + ATan2 1 2 + dATan2 1 2 + Log10 100\n'
        'set n to GetRandomInRange 1 10\n'
        'set n to LogicalAnd (LeftShift 1 3) (LogicalOr 8 2)\n'
        'if IsDigit 48 == 1\n'
        '  let s := AsciiToChar 65\n'
        '  set n to CharToAscii s\n'
        '  let s := NumToHex n 4\n'
        '  set f to ToNumber s 1\n'
        '  sv_Erase s 1 2\n'
        '  set n to sv_GetChar s 0\n'
        '  let s := sv_Trim s\n'
        '  let arr := sv_Split s ","\n'
        '  if sv_RegexMatch s "^[0-9]+$" == 1\n'
        '    let s := sv_RegexReplace s "0" "1"\n'
        '  endif\n'
        'endif',
        'int n\nfloat f\nstring_var s\narray_var arr\n'))
    for want in (
        'f = Math.sin(30 as Float) + Math.cos(60 as Float) + F3NV_Extender.MathOp(0, 1 as Float, 2 as Float) + '
        'F3NV_Extender.MathOp(1, 1 as Float, 2 as Float) + F3NV_Extender.MathOp(8, 100 as Float, 0.0)',
        'n = Utility.RandomInt(1, 10)',
        'n = Math.LogicalAnd(Math.LeftShift(1, 3), Math.LogicalOr(8, 2))',
        'If F3NV_Extender.CharTest(0, 48)',
        's = F3NV_Extender.AsciiToChar(65)',
        'n = F3NV_Extender.CharToAscii(s)',
        's = F3NV_Extender.NumToHex(n, 4)',
        'f = F3NV_Extender.ToNumber(s, true)',
        's = F3NV_Extender.StrErase(s, 1 as Int, 2 as Int)',
        'n = F3NV_Extender.StrGetChar(s, 0 as Int)',
        's = F3NV_Extender.StrTrim(s)',
        'arr = TES4Polyfill.StringsToArray(F3NV_Extender.StrSplit(s, ","))',
        'If (F3NV_Extender.StrRegex(0, s, "^[0-9]+$", "") != "")',
        's = F3NV_Extender.StrRegex(2, s, "0", "1")',
    ):
        assert want in got


def test_breadth_weapon_and_armor_traits(fo4_convert):
    """Indexed Weapon and Armor getters/setters lower cleanly through Get/SetWeapon* and Get/SetArmorInt."""
    got = fo4_convert(_block(
        'set f to GetWeaponMinRange MyWeap\n'
        'SetWeaponMaxRange 2500 MyWeap\n'
        'set n to GetWeaponClipRounds MyWeap\n'
        'SetWeaponClipRounds 30 MyWeap\n'
        'set r to GetWeaponAmmo MyWeap\n'
        'SetWeaponAmmo MyItem MyWeap\n'
        'set n to GetArmorDT MyArmor\n'
        'SetArmorDT 18 MyArmor\n'
        'set n to GetEquipmentBipedMask MyArmor\n'
        'SetEquipmentBipedMask 4 MyArmor\n'
        'set n to GetArmorClass MyArmor\n'
        'SetHealth 200 MyArmor',
        'int n\nfloat f\nref r\n'))
    for want in (
        'Form Property r Auto',
        'f = F3NV_Extender.GetWeaponFloat(MyWeap, 1)',
        'F3NV_Extender.SetWeaponFloat(MyWeap, 2, 2500 as Float)',
        'n = F3NV_Extender.GetWeaponFloat(MyWeap, 10) as Int',
        'F3NV_Extender.SetWeaponFloat(MyWeap, 10, 30 as Float)',
        'r = F3NV_Extender.GetWeaponForm(MyWeap, 0)',
        'F3NV_Extender.SetWeaponForm(MyWeap, 0, MyItem)',
        'n = F3NV_Extender.GetArmorInt(MyArmor, 0)',
        'F3NV_Extender.SetArmorInt(MyArmor, 0, 18 as Int)',
        'n = F3NV_Extender.GetArmorInt(MyArmor, 1)',
        'F3NV_Extender.SetArmorInt(MyArmor, 1, 4 as Int)',
        'n = F3NV_Extender.GetArmorInt(MyArmor, 2)',
        'F3NV_Extender.SetArmorInt(MyArmor, 3, 200 as Int)',
    ):
        assert want in got


def test_breadth_formlist_leveledlist_and_form_flags(fo4_convert):
    """FormList, LeveledList and Form/Flag utilities lower cleanly on Fallout 4."""
    got = fo4_convert(_block(
        'set n to ListGetFormIndex MyList MyItem\n'
        'set r to ListRemoveNthForm MyList 0\n'
        'ListReplaceNthForm MyList 0 MyItem\n'
        'ListClear MyList\n'
        'LeveledListAddForm MyList MyItem 1 2\n'
        'set n to GetNumLevItems MyList\n'
        'set r to GetNthLevItem MyList 0\n'
        'SetNthLevItem MyList 0 MyItem\n'
        'set n to GetNthLevItemLevel MyList 0\n'
        'SetNthLevItemCount MyList 0 3\n'
        'LListRemoveNthForm MyList 0\n'
        'set n to GetLevItemIndexByForm MyList MyItem\n'
        'set n to GetChanceNone MyList\n'
        'SetChanceNone MyList 25\n'
        'LeveledListClear MyList\n'
        'let s := GetFormIDString MyItem\n'
        'set r to StringToRef s\n'
        'set n to GetSourceModIndex MyItem\n'
        'if GetFormFlag MyItem 1024 == 1\n'
        '  SetFormFlag MyItem 1024 0\n'
        'endif\n'
        'set n to MyActor.GetFlagsLow\n'
        'set r to MyActor.GetBaseForm\n'
        'set n to MyActor.GetInvWeight',
        'int n\nref r\nstring_var s\n'))
    for want in (
        'n = MyList.Find(MyItem)',
        'r = TES4Polyfill.ListRemoveNthForm(MyList, 0)',
        'TES4Polyfill.ListReplaceNthForm(MyList, 0, MyItem)',
        'MyList.Revert()',
        'n = MyActor.GetInventoryWeight() as Int',
        'TES4Polyfill.LeveledListAddForm(MyList, MyItem, 1, 2)',
        'n = F3NV_Extender.LeveledListCount(MyList)',
        'r = F3NV_Extender.LeveledListGetNthForm(MyList, 0)',
        'F3NV_Extender.LeveledListSetNthForm(MyList, 0, MyItem)',
        'n = F3NV_Extender.LeveledListNthInt(MyList, 0, 0, false, 0)',
        'F3NV_Extender.LeveledListNthInt(MyList, 0, 1, true, 3)',
        'F3NV_Extender.LeveledListRemoveNth(MyList, 0)',
        'n = F3NV_Extender.LeveledListFind(MyList, MyItem, -1)',
        'n = F3NV_Extender.LeveledListTrait(MyList, 0, false, 0)',
        'F3NV_Extender.LeveledListTrait(MyList, 0, true, 25)',
        'F3NV_Extender.LeveledListClear(MyList)',
        's = F3NV_Extender.FormIDString(MyItem)',
        'r = F3NV_Extender.StringToForm(s)',
        'n = F3NV_Extender.SourceModIndex(MyItem)',
        'If (F3NV_Extender.FormFlags(MyItem, 6, 1024 as Int) != 0)',
        'F3NV_Extender.FormFlags(MyItem, 8, 1024 as Int)',
        'n = F3NV_Extender.FormFlags(MyActor, 0, 0)',
        'r = MyActor.GetBaseObject()',
    ):
        assert want in got


def test_radio_swap_and_vendor_list_commands(fo4_convert):
    """PipBoyRadio in its forms, AddItemToLeveledList (its health dropped), SetValue of a form and SetBaseForm."""
    got = fo4_convert(_block(
        'PipBoyRadioOff\nPipBoyRadio 0\nPipBoyRadio 1\nPipBoyRadio tune MyActor\n'
        'AddItemToLeveledList MyList MyItem 1 2 80\nSetValue MyItem 50\nrRef.SetBaseForm MyItem', 'ref rRef\n'))
    assert got.count('Game.TurnPlayerRadioOn(false)') == 2
    for want in ('TES4Polyfill.PlayerRadioOn(None)', 'TES4Polyfill.PlayerRadioOn(MyActor)', 'MyItem.SetGoldValue(50)',
                 'TES4Polyfill.LeveledListAddForm(MyList, MyItem, 1, 2)', 'TES4Polyfill.SetBaseForm(rRef, MyItem)'):
        assert want in got


def test_base_karma_is_the_records(fo4_convert, monkeypatch):
    """GetBaseKarma of a named actor is its record's karma; of a variable a note."""
    monkeypatch.setattr(CrossRefGraph, 'actor_karma', {fid: -750 for fid, edid, _ in RECORDS if edid == 'MyActor'})
    got = fo4_convert(_block('set k to GetBaseKarma MyActor\nset k to GetBaseKarma rRef', 'ref rRef\nint k\n'))
    assert 'k = -750' in got and any(line.startswith('k = 0  ;NE:') for line in got)


def test_a_stored_string_that_names_a_record_is_text(fo4_convert):
    """`AuxVarSetStr "town" "MyCell"` stores the text and binds no property."""
    got = fo4_convert(_block('MyActor.AuxVarSetStr "town" "MyCell"\nRefMapSetStr "towns" "MyCell" MyActor'))
    assert sum('"MyCell"' in line for line in got) == 2
    assert not any(line.startswith('Cell Property') for line in got)


def test_auxvar_and_refmap_commands(fo4_convert):
    """AuxVar* and RefMap* emit F3NV_Extender calls with subject, index defaults, plugin and casts."""
    got = fo4_convert(_block(
        'MyActor.AuxVarSetFlt "*temp" 3.5\n'
        'set n to MyActor.AuxVarGetFlt "*temp"\n'
        'AuxiliaryVariableSetRef "owner" MyItem -1 MyActor\n'
        'set r to MyActor.AuxVarGetRef "owner" 0\n'
        'let s := MyActor.AuxVarGetStr "tag"\n'
        'set n to MyActor.AuxVarSize "tag"\n'
        'set n to MyActor.AuxVarErase "tag"\n'
        'MyActor.AuxVarEraseAll 1\n'
        'RefMapSetFlt "_shared" 2.0 MyActor\n'
        'set n to RefMapGetFlt "_shared" MyActor\n'
        'set r to RefMapFirst "_shared"\n'
        'set r to RefMapNext "_shared"\n'
        'RefMapErase "_shared" MyActor\n'
        'RefMapDestroy "_shared"',
        'int n\nref r\nstring_var s\n'))
    for want in (
        'Form Property r Auto',
        'F3NV_Extender.AuxVarSetFlt(MyActor, "*temp", 3.5, 0, "TestMod.esp")',
        'n = F3NV_Extender.AuxVarGetFlt(MyActor, "*temp", 0, "TestMod.esp") as Int',
        'F3NV_Extender.AuxVarSetRef(MyActor, "owner", MyItem, -1 as Int, "TestMod.esp")',
        'r = F3NV_Extender.AuxVarGetRef(MyActor, "owner", 0 as Int, "TestMod.esp")',
        's = F3NV_Extender.AuxVarGetStr(MyActor, "tag", 0, "TestMod.esp")',
        'n = F3NV_Extender.AuxVarSize(MyActor, "tag", "TestMod.esp")',
        'n = F3NV_Extender.AuxVarErase(MyActor, "tag", -1, "TestMod.esp")',
        'F3NV_Extender.AuxVarEraseAll(MyActor, 1 as Int, "TestMod.esp")',
        'F3NV_Extender.RefMapSetFlt("_shared", 2.0, MyActor, "TestMod.esp")',
        'n = F3NV_Extender.RefMapGetFlt("_shared", MyActor, "TestMod.esp") as Int',
        'r = F3NV_Extender.RefMapFirst("_shared", "TestMod.esp")',
        'r = F3NV_Extender.RefMapNext("_shared", "TestMod.esp")',
        'F3NV_Extender.RefMapErase("_shared", MyActor, "TestMod.esp")',
        'F3NV_Extender.RefMapDestroy("_shared", "TestMod.esp")',
    ):
        assert want in got


def test_batch2_utility_form_list_and_remove_event_handler(fo4_convert):
    """Batch 2 FO4/F4SE commands, GetListForms array lowering and RemoveEventHandler emit valid Papyrus."""
    got = fo4_convert(_block(
        'MyActor.SetLinkedReference PlayerRef\n'
        'SetGameHour 12.5\n'
        'MyActor.SetPosEx 1 2 3\n'
        'if MyActor.IsSpellTargetAlt MyItem == 1\n'
        '  FailQuest MyQuest\n'
        'endif\n'
        'player.UnequipItemAlt MyItem\n'
        'let s := GetFormDescription MyItem\n'
        'let s := GetName MyItem\n'
        'LNSetName "New" MyItem\n'
        'set f to GetWeight MyItem\n'
        'SetWeight 4.5 MyItem\n'
        'set f to GetMinOf 1 2 3\n'
        'set f to GetMaxOf 4 5\n'
        'set n to SetBit n 2\n'
        'set n to ClearBit n 2\n'
        'set n to GetBit n 2\n'
        'ListRemoveForm MyList MyItem\n'
        'set w to MyActor.GetParentWorldspace\n'
        'if IsReference MyActor == 1\n'
        '  let s := GetStringGameSetting "sTest"\n'
        '  set f to GetNumericGameSetting "fJumpHeightMin"\n'
        '  set n to GetNumericGameSetting "iCrimeGold"\n'
        'endif\n'
        'let arr := GetListForms MyList\n'
        'RemoveEventHandler "PostLoadGame" MyUDF\n'
        'RemoveEventHandler "OnDeath" MyUDF "first"::MyActor',
        'int n\nfloat f\nstring_var s\nref w\narray_var arr\n'))
    for want in (
        'WorldSpace Property w Auto',
        'MyActor.SetLinkedRef(Game.GetPlayer())',
        'GameHour.SetValue(12.5 as Float)',
        'MyActor.SetPosition(1 as Float, 2 as Float, 3 as Float)',
        'If MyActor.HasSpell(MyItem)',
        'F3NV_Extender.FailQuest(MyQuest)',
        'Game.GetPlayer().UnequipItem(MyItem, false, true)',
        's = MyItem.GetDescription()',
        's = MyItem.GetName()',
        'MyItem.SetName("New")',
        'f = MyItem.GetWeight()',
        'MyItem.SetWeight(4.5 as Float)',
        'f = Math.Min(Math.Min(1, 2), 3)',
        'f = Math.Max(4, 5)',
        'n = TES4Polyfill.SetBit(n, 2, true)',
        'n = Math.LogicalAnd(n, Math.LogicalNot(Math.LeftShift(1, 2)))',
        'n = Math.RightShift(Math.LogicalAnd(n, Math.LeftShift(1, 2)), 2)',
        'MyList.RemoveAddedForm(MyItem)',
        'w = MyActor.GetWorldSpace()',
        'If (MyActor != None && MyActor is ObjectReference)',
        's = Game.GetGameSettingString("sTest")',
        'f = Game.GetGameSettingFloat("fJumpHeightMin")',
        'n = Game.GetGameSettingInt("iCrimeGold") as Int',
        'arr = TES4Polyfill.ListToArray(MyList)',
        'UnregisterForRemoteEvent(Game.GetPlayer(), "OnPlayerLoadGame")',
        'UnregisterForRemoteEvent(MyActor as Actor, "OnDeath")',
    ):
        assert want in got


def test_teammates_come_from_the_wheels_list(fo4_convert):
    """GetPlayerTeammateCount counts, and GetTeammates lists, the companion wheel's teammates."""
    got = fo4_convert(_block(
        'if GetPlayerTeammateCount > 0\n  set n to 1\nendif\nif player.GetPlayerTeammateCount != 0\n  set n to 2\nendif\n'
        'let arr := player.GetTeammates\nforeach it <- GetTeammates\n  set n to 3\nloop', 'int n\narray_var arr\narray_var it\n'))
    assert 'If TES4Polyfill.Teammates().Length > 0' in got and 'If TES4Polyfill.Teammates().Length != 0' in got
    assert 'arr = TES4Polyfill.TeammateArray()' in got
    assert any('= TES4Polyfill.TeammateArray()' in line and not line.startswith('arr ') for line in got)


def test_a_failed_quest_condition_asks_the_stage_the_dll_answers():
    """GetQuestFailed on a built quest is GetStageDone at stage 0xFFFF, which quest_fail.cpp answers; on a quest the
    build leaves out it reads 0: `== 0` drops out, `== 1` leaves the line out.
    See: docs/fork/nvse_script_language.md#quest-failed"""
    failed = [struct.pack('<B3xfIIIII', 0, value, 8549, 0x1010, 0, 0, 0).hex() for value in (0.0, 1.0)]
    lines = [{'Condition[0].Raw': raw} for raw in failed]
    stage = C.FO4.index('GetStageDone')
    for line, value in zip(lines, (0.0, 1.0)):
        ctda = conditions_of(line, {0x1010: 0x03001010}, {})[6:]
        assert struct.unpack_from('<B3xfHxxII', ctda) == (0, value, stage, 0x03001010, C.FAILED_STAGE)
    assert conditions_of(lines[0], {}, {}) == b'' and conditions_of(lines[1], {}, {}) is None
    assert f'FAILED_STAGE = 0x{C.FAILED_STAGE:X};' in QUEST_FAIL_CPP


def test_get_quest_failed_keeps_its_place_in_a_condition(fo4_convert):
    """GetQuestFailed compared with 0 or 1, or alone, asks the DLL and leaves the rest of the test as it was."""
    got = fo4_convert(_block(
        'if GetQuestCompleted MyQuest == 1 && GetQuestFailed MyQuest == 0\n  set n to 1\nendif\n'
        'if GetQuestFailed MyQuest == 1\n  set n to 2\nendif\n'
        'if GetQuestFailed MyQuest\n  set n to 3\nendif', 'int n\n'))
    assert 'If MyQuest.IsCompleted() && !(F3NV_Extender.QuestFailed(MyQuest))' in got
    assert got.count('If F3NV_Extender.QuestFailed(MyQuest)') == 2


def test_menumode_4_runs_on_init_and_load_for_fo4_quests(fo4_convert):
    """begin MenuMode 4 on a Fallout 4 Quest emits TES4_MenuMode4 called from OnInit and OnPlayerLoadGame."""
    src = ('scn PreLoad\nbegin MenuMode 4\n'
           '  if (GetGameRestarted)\n    SetEventHandler "PostLoadGame" MyUDF\n  endif\nend\n')
    got = fo4_convert(src, extends='Quest', edid='PreLoad')
    assert 'Function TES4_MenuMode4()' in got
    assert 'If (F3NV_Extender.GameRestarted("PreLoad"))' in got
    init_at = got.index('Event OnInit()')
    assert got[init_at + 1:init_at + 3] == [
        'RegisterForRemoteEvent(Game.GetPlayer(), "OnPlayerLoadGame")', 'TES4_MenuMode4()']
    load_at = got.index('Event Actor.OnPlayerLoadGame(Actor akSender)')
    assert got[load_at + 1:load_at + 3] == ['TES4_MenuMode4()', 'TES4_MyUDF.TES4Call(None, 1)']


def test_a_startup_quest_runs_its_load_handlers_for_the_save_that_started_it(fo4_convert):
    """The load event comes before OnInit, so OnInit runs the handlers itself, unless the game is new."""
    src = ('scn PreLoad\nbegin MenuMode 4\n  if (GetGameRestarted)\n    SetEventHandler "PostLoadGame" MyUDF\n'
           '  endif\nend\n')
    got = fo4_convert(src, extends='Quest', edid='PreLoad')
    init_at, just_at = got.index('Event OnInit()'), got.index('Function TES4_JustLoaded()')
    assert got[init_at + 3:init_at + 5] == ['TES4_JustLoaded()', 'EndEvent']
    assert got[just_at + 1:just_at + 6] == [
        'If F3NV_Extender.NewGame("PreLoad:TES4_JustLoaded")', 'Return', 'EndIf', 'TES4_MyUDF.TES4Call(None, 1)',
        'EndFunction']
    plain = fo4_convert('scn PreLoad\nint n\nbegin MenuMode 4\n  set n to 1\nend\n', extends='Quest', edid='PreLoad')
    assert not [line for line in plain if 'TES4_JustLoaded' in line]


def test_skyrim_does_not_emit_fo4_extender_calls(monkeypatch):
    """Off Fallout 4, extender commands stay inert notes and never name F3NV_Extender."""
    monkeypatch.delenv(TARGET_ENV, raising=False)
    out = ScriptConverter(CrossRefGraph()).convert_standalone(
        'T', _block('if GetGameRestarted\n  set x to GetINIFloat "G:k" "a.ini"\nendif\nScriptWait 60', 'int x\n'),
        'Quest', 'T')
    assert 'F3NV_Extender' not in out and 'Utility.Wait' not in out


def test_ref_variable_in_elseif_branch_scans_usage(fo4_convert):
    """scan_var_usage handles 3-tuple parsed elifs without unpacking errors and narrows actor refs inside them."""
    got = fo4_convert(_block(
        'if n == 1\n'
        '  set r to 0\n'
        'elseif n == 2\n'
        '  set r to GetActionRef\n'
        '  r.AddItem MyItem 1\n'
        'endif',
        'int n\nref r\n'))
    assert 'ObjectReference Property r Auto' in got
    assert 'r.AddItem(MyItem, 1)' in got


def test_script_runner_ingested_misc_and_sibling_filtering(tmp_path, monkeypatch):
    """Ingested mod misc/ folders supply Config INIs and ScriptRunner files, skipping sibling plugins' UDFs."""
    monkeypatch.setenv(TARGET_ENV, 'fallout4')
    group = tmp_path / 'Goodies'
    exp = group / 'Goodies.esp'
    (exp / '_HEADER.txt').parent.mkdir(parents=True)
    (exp / '_HEADER.txt').write_text('SourceFile=Goodies.esp\n', encoding='utf-8')
    monkeypatch.setattr(sr, 'asset_dirs', lambda _p: (exp, group))
    (group / 'misc' / 'config').mkdir(parents=True)
    (group / 'misc' / 'config' / 'Goodies.ini').write_text('[General]\niX=1\n', encoding='utf-8')
    scripts = group / 'misc' / 'nvse' / 'plugins' / 'scripts'
    scripts.mkdir(parents=True)
    (scripts / 'ln_Goodies.txt').write_text('call GoodiesOnLoadUDF\n', encoding='utf-8')
    (scripts / 'gr_ExtraGoodies.txt').write_text('call ExtraGoodiesMenuUDF\n', encoding='utf-8')
    (scripts / 'gr_File.txt').write_text('Call CompileScript ("Lime/Reset.gek")\n', encoding='utf-8')

    data = tmp_path / 'data'
    assert fo4_script_runner.copy_inis(exp, data) == 1
    assert (data / 'Config' / 'Goodies.ini').exists()

    xref = CrossRefGraph()
    ctx = {'initargs': (xref,), 'scpt_work': [{'EditorID': 'GoodiesOnLoadUDF'}], 'stats': {'scpt_total': 1}}
    assert sr.attach(str(exp), ctx)
    sctx = ctx['scpt_work'][-1]['SCTX']
    assert 'call GoodiesOnLoadUDF' in sctx and 'ExtraGoodiesMenuUDF' not in sctx
    assert 'ScriptRunner gr_File.txt' in sctx


def test_slice4_ini_sections_dirs_json_arrays_and_cell_scans(fo4_convert):
    """INI sections, directory scans, ReadFromJSON, extended ar_* and GetRefs/GetActorsByProcessingLevel lower."""
    got = fo4_convert(_block(
        'if HasINISetting "General:iFlag" "Mod.ini" == 1\n'
        '  let aSec := GetINISection "General" "Mod.ini"\n'
        '  let aNames := GetINISectionNames "Mod.ini"\n'
        '  RemoveINIKey "General:iOld" "Mod.ini"\n'
        '  RemoveINISection "Old" "Mod.ini"\n'
        '  CloseFileSO "Mod.ini"\n'
        'endif\n'
        'let aFiles := GetFilesInFolder "Config" "*.ini"\n'
        'let aDirs := GetFoldersInFolder "Meshes"\n'
        'let sVal := ReadFromJSON "Data\\test.json" "/1/folder" 0\n'
        'set fVal to ReadFromJSON "Data\\test.json" "/count" 1\n'
        'let aKeys := ar_Keys aSec\n'
        'ar_Cat aFiles aDirs\n'
        'ar_Insert aFiles 0 "x"\n'
        'ar_InsertRange aFiles 1 aDirs\n'
        'ar_Resize aFiles 5\n'
        'set n to ar_First aFiles\n'
        'set n to ar_Last aFiles\n'
        'set n to ar_Next aFiles 0\n'
        'set n to ar_Prev aFiles 1\n'
        'let aSorted := ar_SortAlpha aFiles 1\n'
        'let aUniq := ar_Unique aFiles\n'
        'let aRng := ar_Range 1 5 2\n'
        'let aInit := ar_Init 3 0\n'
        'set n to ar_Count "x" aFiles\n'
        'if ar_Exists aFiles == 1\n'
        '  let aPack := ar_Packed aSec\n'
        '  if ar_DeepEquals aFiles aUniq == 1\n'
        '    ar_Dump aFiles\n'
        '  endif\n'
        'endif\n'
        'let aActors := GetActorsByProcessingLevel 0\n'
        'let aRefs := GetRefs 42 1\n'
        'let aCellRefs := GetRefsInCell MyCell 200',
        'int n\nfloat fVal\nstring_var sVal\narray_var aSec\narray_var aNames\narray_var aFiles\n'
        'array_var aDirs\narray_var aKeys\narray_var aSorted\narray_var aUniq\narray_var aRng\n'
        'array_var aInit\narray_var aPack\narray_var aActors\narray_var aRefs\narray_var aCellRefs\n'))
    for want in (
        'If F3NV_Extender.HasINISetting("General:iFlag", "Mod.ini", "TestMod.esp")',
        'aSec = TES4Polyfill.PairsToMap(F3NV_Extender.GetINISectionKeys("General", "Mod.ini", "TestMod.esp"), '
        'F3NV_Extender.GetINISectionVals("General", "Mod.ini", "TestMod.esp"), false)',
        'aNames = TES4Polyfill.StringsToArray(F3NV_Extender.GetINISectionNames("Mod.ini", "TestMod.esp"))',
        'F3NV_Extender.RemoveINIKey("General:iOld", "Mod.ini", "TestMod.esp")',
        'F3NV_Extender.RemoveINISection("Old", "Mod.ini", "TestMod.esp")',
        'aFiles = TES4Polyfill.StringsToArray(F3NV_Extender.ListDirectory("Config", "*.ini", false))',
        'aDirs = TES4Polyfill.StringsToArray(F3NV_Extender.ListDirectory("Meshes", "*", true))',
        'sVal = F3NV_Extender.ReadJSONString("Data\\\\test.json", "/1/folder", "")',
        'fVal = F3NV_Extender.ReadJSONFloat("Data\\\\test.json", "/count", 0.0)',
        'aKeys = TES4Polyfill.ArrayKeys(aSec)',
        'TES4Polyfill.ArrayCat(aFiles, aDirs)',
        'TES4Polyfill.ArrayInsert(aFiles, 0, "x")',
        'TES4Polyfill.ArrayInsertRange(aFiles, 1, aDirs)',
        'TES4Polyfill.ArrayResize(aFiles, 5, None)',
        'aSorted = TES4Polyfill.ArraySort(aFiles, true, true)',
        'aUniq = TES4Polyfill.ArrayUnique(aFiles)',
        'aRng = TES4Polyfill.ArrayRange(1, 5, 2)',
        'aInit = TES4Polyfill.ArrayInit(3, 0)',
        'n = TES4Polyfill.ArrayCount("x", aFiles)',
        'aPack = TES4Polyfill.ArrayPacked(aSec)',
        'TES4Polyfill.ArrayDump(aFiles)',
        'aActors = TES4Polyfill.GetActorsByLevel(0)',
        'aRefs = TES4Polyfill.GetRefs(42, 1)',
        'aCellRefs = TES4Polyfill.GetRefsInCell(MyCell, 200, 0)',
    ):
        assert want in got


def test_get_refs_passes_distance_angle_base_and_the_calling_reference(fo4_convert):
    """GetRefs and GetRefsInCell keep every filter; the script's own reference calls when none is written."""
    decls = 'float fDist\narray_var aRefs\n'
    for line, extends, want in (
        ('Player.GetRefs 51 2 1 fDist', 'Quest',
         'GetRefs(51, 2, (fDist as Float), -1.0, None, Game.GetPlayer())'),
        ('GetRefs 27 -1 0 500 45', 'ObjectReference',
         'GetRefs(27, (-1 as Int), (500 as Float), (45 as Float), None, Self)'),
        ('GetRefs 27 1 0 500', 'Quest', 'GetRefs(27, 1, (500 as Float), -1.0, None, None)'),
        ('GetRefsInCell MyCell 31 0 1 0 0 MyItem', 'Quest',
         'GetRefsInCell(MyCell, 31, 0, (0 as Float), (0 as Float), MyItem, None)'),
    ):
        assert f'aRefs = TES4Polyfill.{want}' in fo4_convert(_block(f'let aRefs := {line}', decls), extends), line


def test_slice5_jip_events_and_custom_event_bus(fo4_convert):
    """JIP aid/hit/cripple/fast-travel events, CallAfter UDFs and custom DispatchEvent/SetEventHandler lower."""
    got = fo4_convert(_block(
        'SetOnUseAidItemEventHandler (begin Function {ref rAid}\n  set n to 1\nend) 1 MyList\n'
        'SetOnHitEventHandler MyUDF 1 PlayerRef\n'
        'SetOnCrippledLimbEventHandler MyUDF 1 MyActor\n'
        'SetOnFastTravelEventHandler MyUDF 1\n'
        'CallAfter 1.5 MyUDF\n'
        'SetEventHandler "MCMExtUpdate" MyUDF\n'
        'SetEventHandler "CustomEv" (begin Function {int iVal}\n  set n to iVal\nend)\n'
        'RemoveEventHandler "MCMExtUpdate" MyUDF\n'
        'DispatchEvent "MCMExtUpdate"\n'
        'DispatchEventAlt "CustomEv" 42',
        'int n\n'))
    for want in (
        'RegisterForRemoteEvent(Game.GetPlayer(), "OnItemEquipped")',
        'If akBaseObject is Potion && MyList.HasForm(akBaseObject)',
        'Function TES4On_onhit_MyUDF(Form akFirst, Form akSecond)',
        'TES4_MyUDF.TES4Call(akFirst as ObjectReference)',
        'RegisterForRemoteEvent(MyActor as Actor, "OnCripple")',
        'Event Actor.OnCripple(Actor akSender, ActorValue akActorValue, Bool abCrippled)',
        'F3NV_Extender.ListenForEvent("onfasttravel", Self, "TES4_TestScript", "TES4On_onfasttravel_MyUDF", '
        'None, None)',
        'CallFunctionNoWait("TES4Delayed_MyUDF_1_5000", new Var[0])',
        'Function TES4Delayed_MyUDF_1_5000()',
        'F3NV_Extender.RegisterCustomEvent("MCMExtUpdate", Self, "TES4_TestScript", "TES4Event_mcmextupdate_MyUDF")',
        'F3NV_Extender.UnregisterCustomEvent("MCMExtUpdate", Self, "TES4_TestScript", "TES4Event_mcmextupdate_MyUDF")',
        'Function TES4Event_mcmextupdate_MyUDF(Var[] akArgs)',
        'Function TES4Event_customev_TES4Lambda2(Var[] akArgs)',
        'TES4Lambda2((CRUI_Array.ValueAt(akArgs, 0) as Int))',
        'TES4Polyfill.DispatchEvent("MCMExtUpdate", None)',
        'TES4Polyfill.DispatchEvent("CustomEv", CRUI_Array.List(1, 42, None, None, None, None, None, None, None, '
        'None, None, None, None, None, None, None, None, None, None, None, None))',
    ):
        assert want in got


def test_slice5_udf_hosted_events_and_attach_quest(monkeypatch, tmp_path):
    """Global UDFs host events/timers via TES4Host_<edid>, and ObjectScripts creates a deterministic host QUST."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    monkeypatch.setenv(PLUGINS_ENV, 'FalloutNV.esm|TestMod.esp')
    xref = CrossRefGraph()
    for fid, edid, sig in RECORDS:
        xref.edid_to_formid[edid.lower()], xref.formid_to_edid[fid], xref.record_type[fid] = fid, edid, sig
    src = (
        'scn MyLoadUDF\nint iFlag\nbegin Function {}\n'
        '  SetEventHandler "OnLoad" (begin Function {ref rRef}\n    set iFlag to 1\n  end) "first"::MyActor\n'
        '  SetEventHandler "MCMExtUpdate" MyUDF\n'
        '  CallAfterSeconds 2.0 (begin Function {}\n    set iFlag to 2\n  end)\n'
        'end\n'
    )
    psc = ScriptConverter(xref).convert_standalone('MyLoadUDF', src, 'Quest', 'MyLoadUDF')
    lines = [ln.strip() for ln in psc.splitlines()]
    assert any(ln.startswith('Function TES4Call(') and 'TES4_MyLoadUDF TES4Host_MyLoadUDF' in ln
               and ln.endswith(') Global') for ln in lines)
    assert 'TES4Host_MyLoadUDF.RegisterForRemoteEvent(MyActor, "OnLoad")' in lines
    assert 'TES4Host_MyLoadUDF.CallFunctionNoWait("TES4Lambda2", new Var[0])' in lines
    assert 'F3NV_Extender.RegisterCustomEvent("MCMExtUpdate", TES4Host_MyLoadUDF, "TES4_MyLoadUDF", ' \
           '"TES4Event_mcmextupdate_MyUDF")' in lines
    assert 'Event ObjectReference.OnLoad(ObjectReference akSender)' in lines
    assert not any('Property TES4Host_MyLoadUDF' in ln for ln in lines)

    (tmp_path / 'FALLOUTNV_MyLoadUDF.psc').write_text(
        'ScriptName FALLOUTNV_MyLoadUDF extends Quest\nInt Property iFlag Auto Conditional\n', encoding='utf-8')
    written = []
    scripts = fo4_attach.ObjectScripts.__new__(fo4_attach.ObjectScripts)
    scripts.dir, scripts.used, scripts.udf_hosts = tmp_path, [], {}
    scripts.messages, scripts.forms, scripts.helper_index = {}, {}, 0
    scripts.named, scripts.talks, scripts.unique_actors = fo4_attach.NameMap(), {}, {}
    scripts.quest_ids, scripts.base_names, scripts.explosion_names = {}, {}, {}
    scripts.builder = SimpleNamespace(
        in_masters=None, counts=collections.Counter(),
        items=SimpleNamespace(by_name=lambda _n: None),
        writer=SimpleNamespace(
            masters=[], derive_formid=lambda site, key: 0x01000888,
            add_record=lambda sig, blob: written.append((sig, blob)),
        ),
        plugin_file='TestMod.esp',
    )
    fid = scripts._made('FALLOUTNV_MyLoadUDF', 'TES4Host_MyLoadUDF')
    assert fid == 0x01000888 and len(written) == 1 and written[0][0] == 'QUST'
    assert scripts.used == ['FALLOUTNV_MyLoadUDF']
    assert scripts._made('FALLOUTNV_MyLoadUDF', 'TES4Host_MyLoadUDF') == 0x01000888 and len(written) == 1


def test_event_udf_arity_reconciliation_and_custom_event_unpack(monkeypatch, tmp_path):
    """finish_udf_calls reconciles remote/custom event UDF arity before appending lifted form parameters."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    monkeypatch.setenv(PLUGINS_ENV, 'FalloutNV.esm|TestMod.esp')
    xref = CrossRefGraph()
    for fid, edid, sig in (*RECORDS, ('00000020', 'LoadHandlerUDF', 'SCPT'),
                           ('00000021', 'McmHandlerUDF', 'SCPT'), ('00000022', 'MainLoadUDF', 'SCPT')):
        xref.edid_to_formid[edid.lower()], xref.formid_to_edid[fid], xref.record_type[fid] = fid, edid, sig

    sources = {
        'LoadHandlerUDF': 'scn LoadHandlerUDF\nref rA\nref rB\nbegin Function {rA, rB}\n  MyActor.Enable\nend\n',
        'McmHandlerUDF': 'scn McmHandlerUDF\narray_var aMods\nbegin Function {aMods}\n  MyActor.Enable\nend\n',
        'MainLoadUDF': (
            'scn MainLoadUDF\nbegin Function {}\n'
            '  SetEventHandler "OnLoad" LoadHandlerUDF "first"::MyActor\n'
            '  SetEventHandler "MCMExtUpdate" McmHandlerUDF\n'
            'end\n'
        ),
    }
    stats = {'udf_sigs': {}, 'udf_forms': {}, 'udf_callers': {}}
    for edid, src in sources.items():
        conv = ScriptConverter(xref)
        psc = conv.convert_standalone(edid, src, 'Quest', edid)
        sname = f'TES4_{edid}'
        (tmp_path / f'{sname}.psc').write_text(psc, encoding='utf-8')
        if conv.sc.udf_signature is not None:
            stats['udf_sigs'][sname.lower()] = conv.sc.udf_signature
        if conv.sc.udf_forms is not None:
            stats['udf_forms'][sname.lower()] = conv.sc.udf_forms
        if conv.sc.udf_calls:
            types = {k.lower(): v for k, v in conv.get_property_refs().items()}
            types.update(conv.sc.var_types)
            types.update(udf_fallout4.called_scripts(conv.sc.udf_calls))
            stats['udf_callers'][sname] = (conv.sc.udf_calls, types)

    sc_pipeline.finish_udf_calls(str(tmp_path), stats)
    main_lines = [ln.strip() for ln in (tmp_path / 'TES4_MainLoadUDF.psc').read_text(encoding='utf-8').splitlines()]
    assert 'TES4_LoadHandlerUDF.TES4Call(None, akSender, None, MyActor)' in main_lines
    assert 'TES4_McmHandlerUDF.TES4Call(None, akArgs, MyActor)' in main_lines
    caller_text = 'Function TES4Call(ObjectReference akCallingRef, Form Stimpak) Global\nEndFunction\n'
    assert udf_fallout4.passed(caller_text, [('Stimpak', 'Potion')]) == ['Stimpak as Potion']


def test_extender_compound_casts_and_mixed_base_ref_typing(fo4_convert):
    """Compound expressions wrap before `as Int`; mixed/compared base-form `ref` locals widen to Form."""
    got = fo4_convert(_block(
        'SetArmorAR (GetArmorDT MyArmor * 1.5 / 1.25) MyArmor\n'
        'set rEffect to GetNthEffectBase MyItem 0\n'
        'if rEffect == MyEffect\n'
        '  set rWorld to rWorld.GPW\n'
        'else\n'
        '  set rWorld to Player.GPW\n'
        'endif\n'
        'if rWorld == MyWorld\n'
        '  set n to 1\n'
        'endif',
        'int n\nref rEffect\nref rWorld\n'))
    assert 'F3NV_Extender.SetArmorInt(MyArmor, 0, (F3NV_Extender.GetArmorInt(MyArmor, 0) * 1.5 / 1.25) as Int)' in got
    assert 'Form Property rEffect Auto' in got
    assert 'Form Property rWorld Auto' in got
    assert 'rWorld = (rWorld as ObjectReference).GetWorldSpace()' in got


def test_three_mods_completion_commands_and_events(fo4_convert):
    """GMST, BaseKarma, Hardcore thresholds, Perks, Factions, Effects, GLTA/ar_ForEach and events lower cleanly."""
    got = fo4_convert(_block(
        'SetNumericGameSetting fAVDCarryWeightsBase 150\n'
        'SetBaseKarma 500 MyActor\n'
        'SetBaseKarma -500 MyActor\n'
        'SetBaseKarma n (aL[n])\n'
        'SetHardcoreStageThreshold Water1 200\n'
        'set n to GetPerkFlag MyItem 0\n'
        'SetPerkFlag MyItem 1 0\n'
        'set n to GetPerkLevel MyItem\n'
        'SetPerkLevel MyItem 12\n'
        'set n to GetFactionFlags MyFaction\n'
        'SetFactionFlags MyFaction 2\n'
        'set n to GetNumEffects MyItem\n'
        'set r to GetNthEffectBase MyItem 0\n'
        'RemoveNthEffect MyItem 0\n'
        'AddNewEffect MyItem MyEffect 0 1\n'
        'if GetActiveMenuMode == 0\n'
        '  player.SendStealingAlarm MyItem\n'
        'endif\n'
        'let aL := GLTA 52\n'
        'ar_ForEach (GLTA 86) MyUDF\n'
        'ar_ForEach (GetListForms MyList) MyUDF\n'
        'CallWhen MyUDF ({}=> n > 0)\n'
        'SetEventHandlerAlt "ShowOff:OnAdd" MyUDF 1::(Ar_List MyItem, MyWeap) 2::PlayerRef\n'
        'SetEventHandler "ShowOff:OnAdd" MyUDF "first"::MyArmor\n'
        'SetEventHandler "OnCellEnter" MyUDF "first"::MyCell\n'
        'SetEventHandler "OnCellExit" MyUDF "first"::MyList\n'
        'SetJohnnyOnCompleteQuestEventHandler 1 MyUDF 0 MyQuest\n'
        'SetJohnnyOnCompleteQuestEventHandler 1 MyUDF 0 MyList',
        'int n\nref r\narray_var aL\n'))
    for want in (
        'F3NV_Extender.SetNumericGameSetting("fAVDCarryWeightsBase", 150 as Float)',
        'F3NV_Extender.SetBaseKarma(MyActor, 500 as Int)',
        'F3NV_Extender.SetBaseKarma(MyActor, -500 as Int)',
        'F3NV_Extender.SetBaseKarma(((CRUI_Array.Get(aL, n) as Form) as ActorBase), n as Int)',
        'TES4Hardcore.SetStageThreshold("Water1", 200 as Float)',
        'n = F3NV_Extender.GetPerkTrait(MyItem, 0 as Int)',
        'F3NV_Extender.SetPerkTrait(MyItem, 1 as Int, 0 as Int)',
        'n = F3NV_Extender.GetPerkTrait(MyItem, 3)',
        'F3NV_Extender.SetPerkTrait(MyItem, 3, 12 as Int)',
        'n = F3NV_Extender.GetFactionFlags(MyFaction)',
        'F3NV_Extender.SetFactionFlags(MyFaction, 2 as Int)',
        'n = F3NV_Extender.GetNumEffects(MyItem)',
        'r = F3NV_Extender.GetNthEffectBase(MyItem, 0 as Int)',
        'F3NV_Extender.RemoveNthEffect(MyItem, 0 as Int)',
        'F3NV_Extender.AddNewEffect(MyItem, MyEffect, 0 as Int, 1 as Float)',
        'If TES4Polyfill.ActiveMenuMode() == 0',
        'Game.GetPlayer().SendStealAlarm(Game.GetPlayer())',
        'aL = TES4Polyfill.LoadedTypeForms(52)',
        'Int TES4_FETot1 = F3NV_Extender.GetLoadedTypeCount(86 as Int)',
        'Var[] TES4_FEArr2 = TES4Polyfill.ListToArray(MyList)',
        'CallFunctionNoWait("TES4When_MyUDF", new Var[0])',
        'Function TES4When_MyUDF()',
        'If (akBaseItem == MyItem || akBaseItem == MyWeap) && akSender == Game.GetPlayer()',
        'If akBaseItem == MyArmor && akSender == Game.GetPlayer()',
        'RegisterForRemoteEvent(Game.GetPlayer(), "OnLocationChange")',
        'Event Actor.OnLocationChange(Actor akSender, Location akOldLoc, Location akNewLoc)',
        'RegisterForRemoteEvent(MyQuest, "OnQuestShutdown")',
        'Event Quest.OnQuestShutdown(Quest akSender)',
    ):
        assert want in got


def test_laptop_verify_unbox_perk_cast_inline_assign_and_filter_order(fo4_convert):
    """Array unbox/index widens to Form, $form calls GetName, inline assigns hoist, and filter precedes register."""
    got = fo4_convert(_block(
        'rForm = *aIter\n'
        'sv_Replace " (GRA)|" (sText = $rForm) 0 99 0 1\n'
        'SetName $sText rForm\n'
        'if eval (iSize = Ar_Size aPerks) > 0\n'
        '  while (iSize -= 1) > -1\n'
        '    rPerk = aPerks[iSize]\n'
        '    if eval GetPerkFlag rPerk 2\n'
        '      continue\n'
        '    endif\n'
        '    player.RemovePerk rPerk\n'
        '  loop\n'
        'endif\n'
        'SetQuestDelay MyQuest 5\n'
        'rItemRef = GetAddedItemRefSO\n'
        'if IsReference rItemRef\n'
        '  set iSize to 7 * (iSize == 0) + (2 * player.IsInInterior)\n'
        'endif\n'
        'SetEventHandler "ShowOff:OnAdd" MyUDF "first"::MyWeap',
        'array_var aIter\narray_var aPerks\nref rForm\nref rPerk\nref rItemRef\nstring_var sText\nint iSize\n'))
    for want in (
        'Form Property rForm Auto',
        'Form Property rPerk Auto',
        'rForm = (CRUI_Array.Unbox(aIter) as Form)',
        'sText = rForm.GetName()',
        'sText = F3NV_Extender.StrReplace(sText, " (GRA)|", 0 as Int, 99 as Int, false)',
        'rForm.SetName(sText)',
        'iSize = CRUI_Array.Size(aPerks)',
        'If iSize > 0',
        'While iSize > -1',
        'rPerk = (CRUI_Array.Get(aPerks, iSize) as Form)',
        'Game.GetPlayer().RemovePerk(rPerk as Perk)',
        'If MyQuest',
        'MyQuest.StartTimer(5)',
        'rItemRef = None  ;NE: GetAddedItemRefSO - no Papyrus equivalent (read as None)',
        'If (rItemRef != None && rItemRef is ObjectReference)',
        'iSize = 7 * ((iSize == 0) as Int) + 2 * (Game.GetPlayer().GetParentCell().IsInterior() as Int)',
    ):
        assert want in got
    while_at, end_at = got.index('While iSize > -1'), got.index('EndWhile')
    assert got[while_at - 2] == 'iSize = iSize - 1' and got[end_at - 1] == 'iSize = iSize - 1'
    filt_at = got.index('AddInventoryEventFilter(MyWeap)')
    reg_at = got.index('RegisterForRemoteEvent(Game.GetPlayer(), "OnItemAdded")')
    assert filt_at < reg_at


def test_laptop_verify_ismodloaded_gmst_alias_and_master_flst(tmp_path, monkeypatch):
    """FO4 TES4Polyfill bounds GetModIndex < 255, QUST-attached UDFs keep properties/TES4Start, and Items checks masters."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    sc_pipeline.deploy_static_scripts('', str(tmp_path))
    polyfill = (tmp_path / 'TES4Polyfill.psc').read_text(encoding='utf-8')
    assert 'Game.IsPluginInstalled(asPlugin) || (idx >= 0 && idx < 255)' in polyfill
    assert 'If item' in polyfill
    assert 'fAVDCarryWeightsBase' in EXTENDER_IO_CPP and 'fAVDCarryWeightBase' in EXTENDER_IO_CPP

    xref = CrossRefGraph()
    xref.edid_to_formid['myquestudf'] = '0600321F'
    xref.formid_to_edid['0600321F'] = 'MyQuestUDF'
    xref.record_type['0600321F'] = 'SCPT'
    xref.record_type['0600321E'] = 'QUST'
    xref.record_scri['0600321E'] = '0600321F'
    psc = ScriptConverter(xref).convert_standalone(
        'MyQuestUDF', 'scn MyQuestUDF\nshort ReadyFlag\nbegin function {}\n  set ReadyFlag to 1\nend\n',
        'Quest', 'MyQuestUDF')
    assert 'Int Property ReadyFlag Auto Conditional' in psc
    assert 'Function TES4Start(TES4_MyQuestUDF akQuest) Global' in psc
    assert 'Function TES4Call(ObjectReference akCallingRef)\n' in psc

    builder = SimpleNamespace(
        in_masters={0x001214AA},
        ids=SimpleNamespace(is_own=lambda fid: (fid >> 24) == 6, held=lambda fid: fid),
        fnv_types={0x001214AA: 'QUST'},
    )
    items = fo4_items.Items(builder, {}, {})
    assert items._built(0x001214AA) == 0x001214AA
    assert items._built(0x00999999) is None


# ---------------------------------------------------------------------------
# Events of any reference, menu targets and texts
# ---------------------------------------------------------------------------

def test_an_event_without_one_reference_listens_through_the_dll(fo4_convert):
    """No listened reference: ListenForEvent and a two-form wrapper; one placed reference keeps the remote event."""
    got = fo4_convert(_block(
        'SetEventHandler "OnStartCombat" MyUDF "second"::PlayerRef\n'
        'SetEventHandler "OnLoad", MyUDF, "first"::MyItem\n'
        'SetEventHandler "OnMagicEffectHit" MyUDF "second"::MyList\n'
        'SetEventHandler "OnSell" MyUDF\n'
        'SetEventHandler "OnDeath" MyUDF "first"::MyActor\n'
        'RemoveEventHandler "OnSell" MyUDF'))
    listen = 'F3NV_Extender.ListenForEvent("{0}", Self, "TES4_TestScript", "TES4On_{0}_MyUDF", {1})'
    for event, forms in (('onstartcombat', 'None, Game.GetPlayer()'), ('onload', 'MyItem, None'),
                         ('onmagiceffecthit', 'None, MyList'), ('onsell', 'None, None')):
        assert listen.format(event, forms) in got
        at = got.index(f'Function TES4On_{event}_MyUDF(Form akFirst, Form akSecond)')
        assert got[at + 1] == 'TES4_MyUDF.TES4Call(None, akFirst, akSecond)'
    assert listen.format('onsell', 'None, None').replace('ListenForEvent', 'StopListening') in got
    assert 'RegisterForRemoteEvent(MyActor as Actor, "OnDeath")' in got and not any('"ondeath"' in ln for ln in got)
    assert 'FormList Property MyList Auto Const' in got


def test_a_crosshair_handler_listens_with_its_type_code(fo4_convert):
    """OnCrosshairOn and OnCrosshairOff go through the DLL; a type code after the colon stays in the event's name."""
    got = fo4_convert(_block(
        'SetEventHandler "OnCrosshairOn:27" MyUDF\nSetEventHandler "OnCrosshairOn:28" MyUDF\n'
        'SetEventHandler "OnCrosshairOff" MyUDF\nRemoveEventHandler "OnCrosshairOn:27" MyUDF'))
    line = 'F3NV_Extender.{0}("{1}", Self, "TES4_TestScript", "TES4On_{2}_MyUDF", None, None)'
    for event, name in (('oncrosshairon:27', 'oncrosshairon_27'), ('oncrosshairon:28', 'oncrosshairon_28'),
                        ('oncrosshairoff', 'oncrosshairoff')):
        assert line.format('ListenForEvent', event, name) in got
        assert f'Function TES4On_{name}_MyUDF(Form akFirst, Form akSecond)' in got
    assert line.format('StopListening', 'oncrosshairon:27', 'oncrosshairon_27') in got


def test_the_crosshair_commands_read_the_dll(fo4_convert):
    """GetCrosshairRef and ObjectUnderReticle <min> <max> give a reference whose actor calls still convert."""
    got = fo4_convert(_block(
        'set rWho to GetCrosshairRef\nset rWho to ObjectUnderReticle 0 125\n'
        'if rWho\n  if rWho.GetDead\n    set i to 1\n  endif\nendif', 'ref rWho\nint i\n'))
    assert 'rWho = F3NV_Extender.CrosshairRef() as Actor' in got
    assert 'rWho = F3NV_Extender.RefInSight(0 as Float, 125 as Float) as Actor' in got
    assert not any('no Papyrus equivalent' in text for text in got)


def test_an_object_is_placed_under_the_crosshair(fo4_convert):
    """PlaceAtReticle, with a reference or none, keeps its object and greatest distance and answers a number."""
    got = fo4_convert(_block(
        'set i to PlaceAtReticle MyItem 1 0 MyRange\nset i to player.PlaceAtReticle MyItem 1 0 20000\nPlaceAtReticle MyItem',
        'int i\nfloat MyRange\n'))
    for call in ('i = TES4Polyfill.PlaceAtReticle(MyItem, MyRange as Float)', 'i = TES4Polyfill.PlaceAtReticle(MyItem, 20000 as Float)',
                 'TES4Polyfill.PlaceAtReticle(MyItem, 0.0 as Float)'):
        assert call in got, got
    body = POLYFILL_FO4.split('Int Function PlaceAtReticle(')[1].split('EndFunction')[0]
    assert body.index('PlaceAtMe(akBase, 1, False, True)') < body.index('SetPosition(') < body.index('made.Enable()')


@pytest.mark.parametrize('asks', ('rWho.GetType == 42', 'GetType rWho == 42', 'rWho.IsActor', 'rWho.IsLoadDoor',
                                  'rWho.GetOpenState == 1'))
def test_a_reference_whose_kind_is_asked_is_not_only_an_actor(fo4_convert, asks):
    """A crosshair reference may be a door: its actor calls are cast and the variable keeps every kind."""
    got = fo4_convert(_block(
        f'set rWho to GetCrosshairRef\nif {asks}\n  if rWho.GetDead\n    set i to 1\n  endif\nendif', 'ref rWho\nint i\n'))
    assert 'rWho = F3NV_Extender.CrosshairRef()' in got
    assert any('(rWho as Actor).IsDead()' in text for text in got)


def test_a_reference_handed_over_as_an_actor_is_cast(fo4_convert):
    """A `ref` asked `IsActor` stays a reference, also as KillActor's killer, with a limb or without."""
    got = fo4_convert(_block('set rWho to GetLinkedRef\nif rWho.IsActor\n  rWho.killactor rWho\n  rWho.killactor rWho 7\n'
                             'endif', 'ref rWho\n'))
    assert '(rWho as Actor).Kill(rWho as Actor)' in got
    assert 'TES4Polyfill.KillLimb((rWho as Actor), rWho as Actor, 7)' in got


def test_a_form_variable_is_cast_for_each_call(fo4_convert):
    """A `ref` filled with a stored form is a Form: actor and reference calls both cast it."""
    got = '\n'.join(fo4_convert(_block(
        'set rWho to AuxVarGetRef "x" 0\nif rWho.IsLoadDoor\nset i to 2\nendif\nif rWho.IsActorsAIOff\nset i to 1\nendif\n'
        'if rWho.GetPlayerTeammate\nset i to 1\nendif\nif rWho.IsInInterior\nset i to 1\nendif\n'
        'if rWho.GetDisabled\nset i to 1\nendif', 'ref rWho\nint i\n')))
    assert 'TES4Polyfill.GetDisabled((rWho as ObjectReference), ' in got
    assert 'Form Property rWho' in got
    assert '(rWho as Actor).IsAIEnabled()' in got and '(rWho as Actor).IsPlayerTeammate()' in got
    assert '(rWho as ObjectReference).GetParentCell().IsInterior()' in got


@pytest.mark.parametrize('call, want', (
    ('IsModLoaded "DeadMoney.esm"', 'TES4Polyfill.IsModLoaded("DeadMoney.esm")'),
    ('IsKeyPressed 5', 'F3NV_Extender.KeyPressed(5 as Int)')))
def test_a_yes_or_no_answer_is_cast_into_a_number(fo4_convert, call, want):
    """A Bool goes into neither an Int nor a Float without the cast."""
    got = fo4_convert(_block(f'set i to {call}\nset f to {call}', 'int i\nfloat f\n'))
    assert f'i = {want} as Int' in got and f'f = {want} as Float' in got


def test_a_fast_travel_handler_gets_where_the_player_lands(fo4_convert):
    """A handler with a parameter is called with the landing reference, one without is called bare; 0 ends either."""
    text = '\n'.join(fo4_convert(_block(
        'SetOnFastTravelEventHandler (begin Function {ref rMark}\n  set n to 1\nend) 1\n'
        'SetOnFastTravelEventHandler (begin Function {}\n  set n to 2\nend) 1\n'
        'SetOnFastTravelEventHandler MyUDF 0', 'int n\n')))
    assert 'TES4Lambda1(akFirst)' in text and 'TES4Lambda2()' in text
    assert 'F3NV_Extender.StopListening("onfasttravel", ' in text and 'OnPlayerTeleport' not in text


def test_a_count_a_call_answers_is_cast(fo4_convert):
    """RemoveItem takes an Int, and AuxVarGetFlt gives a Float."""
    got = '\n'.join(fo4_convert(_block('player.RemoveItem Caps001 (rA.AuxVarGetFlt "*iCost")', 'ref rA\n')))
    assert re.search(r'RemoveItem\(Caps001, F3NV_Extender\.AuxVarGetFlt\(.*\) as Int\)', got)


def test_an_output_argument_declares_its_variable(fo4_convert):
    """GetAngleEx and GetPosEx set each `(float x)` from its axis; an Int one is cast."""
    got = '\n'.join(fo4_convert(_block(
        'rA.GetAngleEx (float fX) (float fY) (iZ)\nPlayer.GetPosEx fX fY fY\nrA.GetAngleEx fX fY fY 1',
        'ref rA\nint iZ\n')))
    assert 'Float Property fX = 0.0 Auto' in got and 'fX = rA.GetAngleX()' in got and 'fY = rA.GetAngleY()' in got
    assert 'iZ = rA.GetAngleZ() as Int' in got and 'fX = Game.GetPlayer().GetPositionX()' in got
    assert ';NE: rA.GetAngleEx' in got


def test_an_actor_values_changes_are_heard_through_the_dll(fo4_convert):
    """The player's radiation by code 54; everyone else's with xMarker; the handler gets code, old and new."""
    lines = fo4_convert(_block(
        'SetOnActorValueChangeEventHandler 1 (begin Function {int iC, float fA, float fB}\nset fX to fB - fA\nend) 0 54\n'
        'SetOnNPCActorValueChangeEventHandler 1 MyUDF 1 xMarker 54\n'
        'SetOnNPCActorValueChangeEventHandler 1 MyUDF 0 MyFaction 54\nSetOnActorValueChangeEventHandler 0 MyUDF 0 16', 'float fX\n'))
    got = '\n'.join(lines)
    assert 'ActorValue Property TES4AV_Rads Auto Const' in got
    assert any(ln.startswith('F3NV_Extender.ListenForStat(Self, "TES4_TestScript", "TES4On_stat_TestScript_')
               and ln.endswith(', True, TES4AV_Rads, 54, 0, Game.GetPlayer())') for ln in lines), got
    assert '"TES4On_npcstat_MyUDF", True, TES4AV_Rads, 54, 1, None)' in got
    assert 'If MyFaction\nF3NV_Extender.ListenForStat(' in got and ', 54, 0, MyFaction)\nEndIf' in got
    assert 'F3NV_Extender.ListenForStat(None, "", "TES4On_stat_MyUDF", False, TES4AV_Health, 16, 0, Game.GetPlayer())' in got
    assert 'Function TES4On_npcstat_MyUDF(Actor akWho, Int aiCode, Float afOld, Float afNew)' in got
    assert 'TES4_MyUDF.TES4Call(None, akWho, aiCode, afOld, afNew)' in got


def test_an_actor_value_fallout_4_lacks_stays_a_note(fo4_convert):
    """Chameleon (49) and every value at once (no code) register nothing."""
    got = '\n'.join(fo4_convert(_block('SetOnActorValueChangeEventHandler 1 MyUDF 0 49\n'
                                       'SetOnActorValueChangeEventHandler 1 MyUDF', '')))
    assert 'ListenForStat' not in got and got.count(';NE:') == 2


def test_the_dll_hears_an_actor_value_in_one_place():
    """The engine's one call that tells a value of its change is hooked."""
    assert 'STAT_CHANGED_CALL(0xCC9FCB)' in EVENTS_CPP and 'HookStatChange()' in PLUGIN_CPP


def test_an_argument_with_a_fallback_record_is_a_form(fo4_convert):
    """The function sets it to a misc item, and callers pass armor."""
    lines = fo4_convert(f'scn MyArgUDF\nref rA\nbegin Function {{rA}}\n  if rA == 0\n    set rA to MyItem\n  endif\nend',
                        edid='MyArgUDF')
    assert any('Function TES4Call(ObjectReference akCallingRef, Form rA' in ln for ln in lines), lines


def test_a_ref_set_to_two_kinds_of_record_is_a_form(fo4_convert):
    """Worn armor, else a misc item: neither record's own type holds both."""
    got = '\n'.join(fo4_convert(_block(
        'set rArmor to Player.GetEquippedObject 10\nset rArmor to MyItem\nset rHat to Player.GetEquippedObject 10',
        'ref rArmor\nref rHat\n')))
    assert 'Form Property rArmor' in got and 'Armor Property rHat' in got


def test_a_value_of_nothing_converted_is_zero(fo4_convert):
    """GetValue of a call with no conversion calls nothing on None."""
    got = '\n'.join(fo4_convert(_block('set i to GetValue (rWeap.GetWeaponItemMod 1)', 'int i\nref rWeap\n')))
    assert 'None.' not in got and 'i = 0  ;NE: TODO: (rWeap.GetWeaponItemMod 1)' in got


def test_an_animation_read_in_a_function_asks_its_host(fo4_convert):
    """A Global function reads GetAnimAction through its own quest."""
    lines = fo4_convert('scn MyAnimUDF\nref rA\nint i\nbegin Function {rA}\n  set i to rA.GetAnimAction\nend', edid='MyAnimUDF')
    assert any('TES4Host_MyAnimUDF.TES4_AnimAction(' in line for line in lines)


def test_the_pip_boy_mode_is_open_or_not(fo4_convert):
    """GetPipBoyMode reads 3 while the Pip-Boy is open, else 0."""
    got = fo4_convert(_block('if GetPipBoyMode != 0\n  set i to 1\nendif', 'int i\n'))
    assert 'If ((UI.IsMenuOpen("PipboyMenu") as Int) * 3) != 0' in got


def test_load_doors_are_read_through_the_dll(fo4_convert):
    """IsLoadDoor is a yes or no, and the door it leads to a reference."""
    got = fo4_convert(_block(
        'if rDoor.IsLoadDoor\n  set rTo to rDoor.GetTeleportDoor\nendif\nset i to rDoor.IsLoadDoor\n'
        'if rDoor.GetTeleportDoor == 0\n  set i to 2\nendif', 'ref rDoor\nref rTo\nint i\n'))
    assert 'If F3NV_Extender.LoadDoor(rDoor)' in got
    assert 'rTo = F3NV_Extender.TeleportDoor(rDoor)' in got
    assert 'i = F3NV_Extender.LoadDoor(rDoor) as Int' in got
    assert 'If F3NV_Extender.TeleportDoor(rDoor) == None' in got


def test_the_compass_cloak_and_map_marker_commands_read_the_dll(fo4_convert):
    """Each is a call; the marker is a reference and a hostile one still an actor for the calls that need one."""
    got = fo4_convert(_block(
        'set rWho to GetCustomMapMarker\nset i to rWho.IsCompassHostile\n'
        'if rWho.IsActorInvisibleToPlayer == 0\n  set i to 2\nendif', 'ref rWho\nint i\n'))
    assert 'rWho = F3NV_Extender.CustomMapMarker()' in got
    assert 'i = F3NV_Extender.CompassHostile(rWho) as Int' in got
    assert 'If !(F3NV_Combat.HiddenFromPlayer(rWho))' in got


def test_a_dying_handler_listens_to_the_death_event(fo4_convert):
    """SetOnDyingEventHandler names who, and 0 stops it."""
    got = fo4_convert(_block('SetOnDyingEventHandler 1 MyUDF 0 MyList\nSetOnDyingEventHandler 0 MyUDF 0 MyList'))
    line = 'F3NV_Extender.{0}("ondeath", Self, "TES4_TestScript", "TES4On_ondeath_MyUDF", MyList, None)'
    assert line.format('ListenForEvent') in got and line.format('StopListening') in got


def test_a_ranged_weapon_is_in_a_gun_list(fo4_convert):
    """IsWeaponRanged asks the FormLists of the gun and launcher animation types."""
    got = fo4_convert(_block('  if IsWeaponRanged MyWeap\n    set i to 1\n  endif', 'int i\n'))
    test = next(line for line in got if 'TES4WeapAnimType' in line and line.startswith('If '))
    assert [f'TES4WeapAnimType{n}.HasForm(MyWeap)' in test for n in (2, 3, 9, 10)] == [False, True, True, False]


def test_a_filter_that_was_not_made_listens_to_nothing(fo4_convert):
    """A record named as a filter guards the call, as None is no filter; the player and a script variable do not."""
    got = fo4_convert(_block(
        'ref rWho\n'
        'SetEventHandler "OnMagicEffectHit" MyUDF "second"::MyList\n'
        'SetEventHandler "OnHit" MyUDF "first"::MyItem "second"::MyList\n'
        'SetEventHandler "OnStartCombat" MyUDF "second"::PlayerRef\n'
        'SetEventHandler "OnSell" MyUDF "first"::rWho'))

    def before(event):
        at = next(i for i, line in enumerate(got) if f'ListenForEvent("{event}"' in line)
        return got[at - 1]
    assert before('onmagiceffecthit') == 'If MyList'
    assert before('onhit') == 'If MyItem && MyList'
    assert not before('onstartcombat').startswith('If ') and not before('onsell').startswith('If ')


def test_every_engine_event_is_one_the_dll_sends():
    """events.cpp names each ENGINE_EVENTS event, and TES4Polyfill has the function it calls."""
    kinds = re.search(r'KINDS\[kKinds\] = \{(.*?)\}', EVENTS_CPP, re.S)[1]
    assert set(re.findall(r'"(\w+)"', kinds)) == lambdas_fallout4.ENGINE_EVENTS
    assert 'CallPolyfill("EngineEvent", ' in EVENTS_CPP
    header = 'Function EngineEvent(Form akHost, String asScript, String asFunc, Form akFirst, Form akSecond) Global'
    assert header in POLYFILL_FO4 and '#include "f4se/GameEvents.h"' in EVENTS_CPP


def test_an_engine_events_forms_are_cast_to_the_handlers_types():
    """The wrapper's Form is cast for an Actor or reference parameter only."""
    text = 'Function TES4On_onhit_X(Form akFirst, Form akSecond)\n  X.TES4Call(None, akFirst, akSecond)\nEndFunction'
    got = sc_pipeline._apply_udf_call_edit(text, 'X', ('None', 'akFirst', 'akSecond'), ['ObjectReference', 'Actor', 'Form'], {})
    assert 'X.TES4Call(None, (akFirst as Actor), akSecond)' in got
    got = sc_pipeline._apply_udf_call_edit(text, 'X', ('None', 'akFirst', 'akSecond'),
                                           ['ObjectReference', 'ObjectReference', 'Actor'], {})
    assert 'X.TES4Call(None, (akFirst as ObjectReference), (akSecond as Actor))' in got


def test_a_lambda_takes_the_sold_item_and_the_magic_effect_as_records(fo4_convert):
    """OnSell's first parameter and OnMagicEffectHit's second are base records, so Form; the target stays a reference."""
    got = fo4_convert(_block(
        'SetEventHandler "OnSell" (begin Function {ref rSold, ref rSeller}\n  set n to 1\nend)\n'
        'SetEventHandler "OnMagicEffectHit" (begin Function {ref rTarget, ref rEffect}\n  set n to 2\nend)', 'int n\n'))
    assert 'Form Property rSold Auto' in got and 'Form Property rEffect Auto' in got
    assert 'ObjectReference Property rTarget Auto' in got and 'ObjectReference Property rSeller Auto' in got


def test_a_sold_item_is_the_events_item(fo4_convert):
    """In an OnSell handler GetSoldItemInvRef is its first parameter and GetRefCount how many were sold."""
    source = ('scn MySellUDF\nref rSold\nref rSeller\nref rVendor\nint n\nbegin Function {rSold, rSeller}\n'
              '  let rVendor := (GetMenuTargetRef 1053)\n  let rSold := GetSoldItemInvRef\n'
              '  let n := (rSold.GetRefCount)\n  if (rSold.GetType == 40) && (rSold.IsInList MyList)\n    set n to 0\n  endif\nend\n')
    got = fo4_convert(source, 'Quest', 'MySellUDF')
    assert 'rSold = rSold' in got and 'n = F3NV_Extender.SoldCount(rSold)' in got
    assert any(ln.startswith('rVendor = TES4Polyfill.MenuTarget(1053)') for ln in got)
    assert any('F3NV_Extender.GetFormType(rSold) == 40' in ln and 'TES4Polyfill.IsRefInList(MyList, rSold) >= 0' in ln
               for ln in got)
    acts = fo4_convert(_block('set a to GetMenuTargetRef 1075\na.ResetHealth\na.EquipItem MyItem', 'ref a\n'))
    assert 'a = TES4Polyfill.MenuTarget(1075) as Actor' in acts
    outside = fo4_convert(_block('set r to GetSoldItemInvRef\nset n to r.GetRefCount', 'ref r\nint n\n'))
    assert not any('SoldCount(' in ln for ln in outside)


def test_texts_messages_cells_and_patches(fo4_convert):
    """Descriptions, objective texts, disabled messages, a public cell and GetOptionalPatch; another cell flag is a note."""
    got = fo4_convert(_block(
        'SetFormDescription MyWeap "Fires %.0f%% faster." f\n'
        'SetObjectiveText MyQuest 20 $s\n'
        'SetMessageDisabled MyMsg 1\n'
        'if GetMessageDisabled MyMsg == 0\n  SetMessageDisabled MyList 0\nendif\n'
        'SetCellFlag MyCell 5 1\nSetCellFlag MyCell 0 1\n'
        'set n to GetOptionalPatch "bAny"', 'float f\nstring_var s\nint n\n'))
    assert 'F3NV_Extender.SetFormDescription(MyWeap, "Fires " + F3NV_Extender.FormatText("%.0f", 1, (f as String)) + "% faster.")' in got
    for want in ('F3NV_Extender.SetObjectiveText(MyQuest, 20 as Int, s)', 'F3NV_Extender.SetMessageDisabled(MyMsg, true)',
                 'If !(F3NV_Extender.GetMessageDisabled(MyMsg))', 'F3NV_Extender.SetMessageDisabled(MyList, false)',
                 'MyCell.SetPublic(true)', 'n = 0', 'Cell Property MyCell Auto Const'):
        assert want in got
    assert sum('.SetPublic(' in ln for ln in got) == 1


def test_form_type_codes_are_fnvs():
    """The type map GetType and GetLoadedTypeArray share uses xNVSE's numbers."""
    codes = dict(re.findall(r'case (\d+): +return kFormType_(\w+);', EXTENDER_IO_CPP))
    want = {'8': 'FACT', '16': 'MGEF', '24': 'ARMO', '40': 'WEAP', '41': 'AMMO', '42': 'NPC_', '85': 'FLST', '86': 'PERK'}
    assert {code: codes.get(code) for code in want} == want and len(set(codes.values())) == len(codes)


def test_quest_items_are_set_and_read_through_f3nv(fo4_convert):
    """SetQuestObject and IsQuestItem call F3NV.dll's quest items, an item variable included."""
    got = fo4_convert(_block('SetQuestObject MyKey 0\nSetQuestObject MyKey 1\nSetQuestObject rItem n\n'
                             'if IsQuestItem MyKey\n  set n to 1\nendif\n', 'ref rItem\nint n\n'))
    for want in ('F3NV_Extender.SetQuestItem(MyKey, false)', 'F3NV_Extender.SetQuestItem(MyKey, true)',
                 'F3NV_Extender.SetQuestItem(rItem, (n != 0))', 'If F3NV_Extender.IsQuestItem(MyKey)'):
        assert any(want in ln for ln in got), (want, got)
    assert 'FormFlags' not in ''.join(got)


def test_quest_item_changes_are_in_the_co_save():
    """auxvar.cpp's co-save callbacks revert, save and load quest_items.cpp's changes."""
    for call in ('RevertQuestItems()', 'SaveQuestItems(ser, CHUNK_QUEST_ITEMS', 'LoadQuestItems(ser)'):
        assert call in AUXVAR_CPP


def test_temporary_values_last_until_a_save_whose_scripts_never_started():
    """A load keeps the '*' values; the scripts that started up are in the co-save, to tell such a save."""
    assert AUXVAR_CPP.count('g_aux[1].clear()') == 1
    assert 'g_aux[1].clear()' in AUXVAR_CPP.split('void ForgetTemporaries()')[1].split('\n}\n')[0]
    for call in ('RevertStarted()', 'SaveStarted(ser, CHUNK_STARTED', 'LoadStarted(ser, length)'):
        assert call in AUXVAR_CPP
    loaded = (ROOT / 'fo4_runtime/fo4_condition/extender.cpp').read_text(encoding='utf-8').split('void OnExtenderGameLoaded')[1]
    assert 'if (anew) ForgetTemporaries();' in loaded.split('\n}\n')[0]
