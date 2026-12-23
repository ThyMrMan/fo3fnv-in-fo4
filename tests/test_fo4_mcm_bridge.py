"""FO4 Mod Configuration Menu bridge for FNV MCM Extender JSONs (`mcm_extender`, `mcm_bridge`, `script_runner`).

See: docs/fork/nvse_script_language.md
"""

import json
from pathlib import Path

from fo4_import.spike import mcm_bridge, script_runner as fo4_sr
from script_convert import script_runner as sr
from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from script_convert.record_names import PLUGINS_ENV
from script_convert.target import FALLOUT4, TARGET_ENV

ROOT = Path(__file__).resolve().parents[1]
EXTENDER_IO_CPP = (ROOT / 'tes_runtime/fo4_condition/extender_io.cpp').read_text(encoding='utf-8')
EXTENDER_CPP = (ROOT / 'tes_runtime/fo4_condition/extender.cpp').read_text(encoding='utf-8')


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _write_sample_mod(tmp_path: Path, *, with_runner: bool = True) -> tuple:
    """Create a synthetic ingested mod directory with MCM JSON, translations, Config INI, and optional ScriptRunner."""
    group = tmp_path / 'SampleMod'
    exp = group / 'SampleMod.esp'
    exp.mkdir(parents=True)
    (exp / '_HEADER.txt').write_text('SourceFile=SampleMod.esp\n', encoding='utf-8')
    mcm = group / 'misc' / 'MCM'
    (mcm / 'Translations').mkdir(parents=True)
    (mcm / 'Translations' / 'SampleMod.ini').write_text(
        '[Translations]\n$Title=Sample Mod\n$Page1=Main\n$Page2=Extra\n'
        '$Toggle=Enable Feature\n$ToggleHelp=Turns feature on.\n$ChoiceA=Alpha\n$ChoiceB=Beta\n',
        encoding='utf-8',
    )
    (mcm / 'SampleMod.json').write_text(json.dumps({
        'modName': 'SampleMod',
        'displayName': '$Title',
        'saveFile': 'SampleMod.ini',
        'requirements': [{'type': 'file', 'file': 'SampleMod.esp'}],
        'submenus': {
            '0': {'listTitle': 'Splash', 'enable': 1, 'options': {
                '1': {'title': 'Banner', 'type': 0, 'filename': 'Interface/MCMExtender/Sample.dds'},
            }},
            '1': {'listTitle': '$Page1', 'columns': 2, 'enable': 1, 'options': {
                '1': {'title': 'Left:', 'type': 0},
                '2': {'title': 'Right:', 'type': 0},
                '3': {'title': '$Toggle', 'type': 5, 'mouse': '$ToggleHelp',
                      'vars': [{'form': 'SampleQUEST', 'numVar': 'iEnabled', 'configINI': 'Main:bEnabled', 'default': 1}]},
                '4': {'title': 'Rate', 'type': 2, 'mouse': 'Float multiplier.',
                      'scale': {'valueMin': 0, 'valueMax': 10.0, 'valueIncrement': 0.5, 'valueDecimal': 1},
                      'vars': [{'form': 'SampleQUEST', 'numVar': 'fRate', 'configINI': 'Main:fRate', 'default': 1.5}]},
            }},
            '2': {'listTitle': '$Page2', 'columns': 1, 'enable': 1, 'options': {
                '1': {'title': 'Mode', 'type': 1, 'strings': ['$ChoiceA', '$ChoiceB'],
                      'vars': [{'form': 'SampleQUEST', 'numVar': 'iMode', 'configINI': 'Extra:iMode', 'default': 1}]},
            }},
        },
    }), encoding='utf-8')
    (mcm / 'SiblingOptional.json').write_text(json.dumps({
        'modName': 'SiblingOptional',
        'displayName': 'Sibling',
        'saveFile': 'Sibling.ini',
        'requirements': [{'type': 'file', 'file': 'SiblingOptional.esp'}],
        'submenus': {'1': {'listTitle': 'Opt', 'options': {
            '1': {'title': 'Ignored', 'type': 5, 'vars': [{'form': 'Q', 'numVar': 'iX', 'configINI': 'S:bX', 'default': 0}]},
        }}},
    }), encoding='utf-8')
    cfg = group / 'misc' / 'Config'
    cfg.mkdir(parents=True)
    (cfg / 'SampleMod.ini').write_text('[Main]\nbEnabled=1\n', encoding='utf-8')
    if with_runner:
        scripts = group / 'misc' / 'NVSE' / 'Plugins' / 'Scripts'
        scripts.mkdir(parents=True)
        (scripts / 'ln_SampleMod.txt').write_text('call SampleOnLoadUDF\n', encoding='utf-8')
    return exp, group


# ---------------------------------------------------------------------------
# Unit tests
# ---------------------------------------------------------------------------

def test_mcm_bridge_install_pages_translations_and_settings_ini(tmp_path, monkeypatch):
    """FNV MCM JSON translates splash-free pages, 2-col order, $Key strings, steppers, sliders and merged settings.ini."""
    exp, group = _write_sample_mod(tmp_path)
    monkeypatch.setattr(sr, 'asset_dirs', lambda _p: (exp, group))
    data = tmp_path / 'data'
    assert fo4_sr.copy_inis(exp, data) == 1
    assert mcm_bridge.install(exp, data, 'SampleMod.esp') == 2

    assert not (data / 'MCM' / 'Config' / 'SiblingOptional').exists()
    cfg = json.loads((data / 'MCM' / 'Config' / 'SampleMod' / 'config.json').read_text(encoding='utf-8'))
    assert cfg['modName'] == 'SampleMod' and cfg['displayName'] == 'Sample Mod' and cfg['minMcmVersion'] == 2
    assert [p['pageDisplayName'] for p in cfg['pages']] == ['Main', 'Extra']

    p1 = cfg['pages'][0]['content']
    assert [c['text'] for c in p1] == ['Left:', 'Enable Feature', 'Right:', 'Rate']
    assert p1[1]['type'] == 'switcher' and p1[1]['id'] == 'bEnabled:Main'
    assert p1[1]['help'] == 'Turns feature on.' and p1[1]['valueOptions'] == {'sourceType': 'ModSettingBool'}
    assert p1[3]['type'] == 'slider' and p1[3]['id'] == 'fRate:Main'
    assert p1[3]['valueOptions'] == {
        'sourceType': 'ModSettingFloat', 'min': 0, 'max': 10.0, 'step': 0.5, 'formatString': '{1}',
    }

    p2 = cfg['pages'][1]['content']
    assert p2[0]['type'] == 'stepper' and p2[0]['id'] == 'iMode:Extra'
    assert p2[0]['valueOptions'] == {'sourceType': 'ModSettingInt', 'options': ['Alpha', 'Beta']}

    ini = (data / 'MCM' / 'Config' / 'SampleMod' / 'settings.ini').read_text(encoding='utf-8')
    assert '[Main]\nbEnabled=1\nfRate=1.5' in ini
    assert '[Extra]\niMode=1' in ini


def test_mcm_bridge_property_value_fallback():
    """An option without `configINI` falls back to FO4 MCM `PropertyValue*` targeting the converted quest script."""
    cfg = {
        'modName': 'PropOnly',
        'displayName': 'Prop Only',
        'submenus': {'1': {'listTitle': 'Main', 'options': {
            '1': {'title': 'Flag', 'type': 5, 'vars': [{'form': 'MyQuest', 'numVar': 'iFlag', 'default': 1}]},
        }}},
    }
    out = mcm_bridge.build_config(cfg, 'PropOnly.esp', {'myquest': (0x01000ABC, 'FALLOUTNV_MyQuestSCRIPT')})
    assert 'content' in out and out['minMcmVersion'] == 1
    assert out['content'][0]['valueOptions'] == {
        'sourceType': 'PropertyValueBool',
        'sourceForm': 'PropOnly.esp|ABC',
        'scriptName': 'FALLOUTNV_MyQuestSCRIPT',
        'propertyName': 'iFlag',
    }


def test_script_runner_synthesizes_mcm_sync_and_lowers_to_papyrus(tmp_path, monkeypatch):
    """ScriptRunner attaches MCM external event + PauseMenu sync and lowers it cleanly to typed FO4 Papyrus."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    monkeypatch.setenv(PLUGINS_ENV, 'FalloutNV.esm|SampleMod.esp')
    exp, group = _write_sample_mod(tmp_path, with_runner=False)
    monkeypatch.setattr(sr, 'asset_dirs', lambda _p: (exp, group))

    xref = CrossRefGraph()
    xref.edid_to_formid['samplequest'] = '01000100'
    xref.formid_to_edid['01000100'] = 'SampleQUEST'
    xref.record_type['01000100'] = 'QUST'
    xref.edid_to_formid['samplequestscript'] = '01000101'
    xref.formid_to_edid['01000101'] = 'SampleQuestSCRIPT'
    xref.record_type['01000101'] = 'SCPT'
    xref.record_scri['01000100'] = '01000101'
    xref.script_formid_to_edid['01000101'] = 'SampleQuestSCRIPT'
    xref.script_all_vars['samplequestscript'] = {'ienabled': 'Int', 'frate': 'Float', 'imode': 'Int'}

    ctx = {'initargs': (xref,), 'scpt_work': [], 'stats': {'scpt_total': 0}}
    assert sr.attach(str(exp), ctx)
    sctx = ctx['scpt_work'][0]['SCTX']
    psc = ScriptConverter(xref).convert_standalone(
        'F3NVScriptRunner_SampleMod', sctx, 'Quest', 'F3NVScriptRunner_SampleMod',
    )
    for want in (
        'Int Property TES4_McmDirty Auto Conditional',
        'TES4_SampleQuestSCRIPT Property SampleQUEST Auto Const',
        'RegisterForExternalEvent("OnMCMSettingChange|SampleMod", "TES4Ext_OnMCMSettingChange_SampleMod")',
        'RegisterForMenuOpenCloseEvent("PauseMenu")',
        'Function TES4Ext_OnMCMSettingChange_SampleMod(String asModName, String asId)',
        'SampleQUEST.iEnabled = F3NV_Extender.GetINIFloatOrDefault("Main:bEnabled", "SampleMod.ini", "SampleMod.esp", 1 as Float) as Int',
        'SampleQUEST.fRate = F3NV_Extender.GetINIFloatOrDefault("Main:fRate", "SampleMod.ini", "SampleMod.esp", 1.5 as Float)',
        'SampleQUEST.iMode = F3NV_Extender.GetINIFloatOrDefault("Extra:iMode", "SampleMod.ini", "SampleMod.esp", 1 as Float) as Int',
        'TES4Polyfill.DispatchEvent("MCMExtUpdate", CRUI_Array.List(1, "SampleMod",',
    ):
        assert want in psc


def test_dll_ini_overlay_and_real_vnv_mcm_jsons(tmp_path):
    """F3NV.dll overlays Data/MCM/Settings on Config, and exported Goodies/YUPDate/AguaFria JSONs convert cleanly."""
    assert 'McmIniPath' in EXTENDER_IO_CPP and '"MCM" / "Settings"' in EXTENDER_IO_CPP
    assert 'ReadIniMerged' in EXTENDER_CPP and 'WriteIniSynced' in EXTENDER_CPP

    for folder, plugin, expected_mod, expect_pages in (
        (ROOT / 'export/Goodies/Goodies.esp', 'Goodies.esp', 'Goodies', False),
        (ROOT / 'export/YUPDate', 'YUPDate.esm', 'YUPDate', False),
        (ROOT / 'export/Agua Fria', 'AguaFria.esm', 'AguaFria', True),
    ):
        if not folder.exists():
            continue
        out_dir = tmp_path / expected_mod
        fo4_sr.copy_inis(folder, out_dir)
        assert mcm_bridge.install(folder, out_dir, plugin) == 2
        cfg = json.loads((out_dir / 'MCM' / 'Config' / expected_mod / 'config.json').read_text(encoding='utf-8'))
        assert cfg['modName'] == expected_mod
        assert ('pages' in cfg) is expect_pages
        text = json.dumps(cfg)
        assert '"$' not in text
