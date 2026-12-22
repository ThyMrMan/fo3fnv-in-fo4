"""FOSE, xNVSE and JIP LN runtime natives (F3NV.dll) and converter lowering on Fallout 4.

See: docs/fork/nvse_script_language.md
"""

import collections
from pathlib import Path
import re
import struct
from types import SimpleNamespace

import pytest

from fo4_import.spike import attach as fo4_attach, globals as fo4_globals, script_runner as fo4_script_runner
from script_convert import script_runner as sr
from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from script_convert.record_names import PLUGINS_ENV
from script_convert.target import FALLOUT4, TARGET_ENV
from script_convert.terminal_fragments import terminal_fragments_psc

ROOT = Path(__file__).resolve().parents[1]
EXTENDER_CPP = (ROOT / 'tes_runtime/fo4_condition/extender.cpp').read_text(encoding='utf-8')
AUXVAR_CPP = (ROOT / 'tes_runtime/fo4_condition/auxvar.cpp').read_text(encoding='utf-8')
EXTENDER_PSC = (ROOT / 'script_convert/static_scripts/fallout4/F3NV_Extender.psc').read_text(encoding='utf-8')
HARDCORE_PSC = (ROOT / 'script_convert/static_scripts/fallout4/F3NV_Hardcore.psc').read_text(encoding='utf-8')
POLYFILL_FO4 = (ROOT / 'script_convert/static_scripts/fallout4/overrides/TES4Polyfill.psc').read_text(encoding='utf-8')
PLUGIN_CPP = (ROOT / 'tes_runtime/fo4_condition/plugin.cpp').read_text(encoding='utf-8')
BUILD_BAT = (ROOT / 'tes_runtime/fo4_condition/build.bat').read_text(encoding='utf-8')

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
    """extender.cpp and auxvar.cpp are built, wired into plugin.cpp, and register every F3NV_Extender native."""
    assert ' extender.cpp ' in BUILD_BAT and ' auxvar.cpp ' in BUILD_BAT
    assert 'RegisterExtender(vm)' in PLUGIN_CPP and 'OnExtenderGameLoaded(' in PLUGIN_CPP
    assert 'RegisterAuxVars(vm)' in PLUGIN_CPP and 'InitAuxVarSerialization(' in PLUGIN_CPP
    declared = re.findall(r'^(?:\w+(?:\[\])? )?Function (\w+)\(.*Global Native', EXTENDER_PSC, re.M)
    registered = re.findall(r'"(\w+)", EXTENDER_SCRIPT', EXTENDER_CPP + AUXVAR_CPP)
    assert sorted(declared) == sorted(registered) and len(declared) == 54


def test_polyfill_defines_every_extender_helper():
    """TES4Polyfill and F3NV_Hardcore FO4 scripts define all extender helpers."""
    for name in ('IsRefInList', 'ListAddForm', 'ListReplaceForm', 'AddItemAlt', 'EquipItemAlt',
                 'FailQuest', 'SetBit', 'ListToArray', 'ItemRefHealth'):
        assert re.search(rf'Function {name}\(', POLYFILL_FO4)
    assert re.search(r'Function ToggleTracking\(', HARDCORE_PSC)


# ---------------------------------------------------------------------------
# Version, load flags, FileExists and INI
# ---------------------------------------------------------------------------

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
        'end\n'
    )
    got = [ln.strip() for ln in ScriptConverter(xref).convert_standalone('PreLoad', src, 'Quest', 'PreLoad').splitlines()]
    assert not any('None.GetBaseObject()' in ln for ln in got)
    for want in (
        '; MyQuest.Stop()  ;FO4: kept running for registered remote events',
        'If F3NV_Extender.NewGame("PreLoad")',
        'TES4Lambda1()',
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
        'Debug.Notification("Hi " + (f as String))',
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
        'TES4Polyfill.FailQuest(MyQuest)',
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
        'If (MyActor is ObjectReference)',
        's = Game.GetGameSettingString("sTest")',
        'f = Game.GetGameSettingFloat("fJumpHeightMin")',
        'n = Game.GetGameSettingInt("iCrimeGold") as Int',
        'arr = TES4Polyfill.ListToArray(MyList)',
        'UnregisterForRemoteEvent(Game.GetPlayer(), "OnPlayerLoadGame")',
        'UnregisterForRemoteEvent(MyActor as Actor, "OnDeath")',
    ):
        assert want in got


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

    data = tmp_path / 'data'
    assert fo4_script_runner.copy_inis(exp, data) == 1
    assert (data / 'Config' / 'Goodies.ini').exists()

    xref = CrossRefGraph()
    ctx = {'initargs': (xref,), 'scpt_work': [{'EditorID': 'GoodiesOnLoadUDF'}], 'stats': {'scpt_total': 1}}
    assert sr.attach(str(exp), ctx)
    sctx = ctx['scpt_work'][-1]['SCTX']
    assert 'call GoodiesOnLoadUDF' in sctx and 'ExtraGoodiesMenuUDF' not in sctx
