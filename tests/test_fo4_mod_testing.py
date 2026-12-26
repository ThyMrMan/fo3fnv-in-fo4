"""Tests for Tier 1 static mod audit, @plugin error scoping, global/UDF Papyrus frames, and mod-test profile sync."""

import json
import struct
from pathlib import Path
from types import SimpleNamespace

import pytest

from fo4_import.base.ba2_write import write_general
from tools.live import fo4_sweep_steps as sweep
from tools.live.fo4_story_moves import CaseFailed
from tools.release import fo4_mod_test as mod_test
from tools.validate import fo4_mod_audit as audit
from tools.validate.preflight.log_triage import classify


# ---------------------------------------------------------------------------
#  Fixtures & helpers
# ---------------------------------------------------------------------------


def _sub(tag: bytes, data: bytes) -> bytes:
    """One TES4/FO4 subrecord."""
    return tag + struct.pack('<H', len(data)) + data


def _rec(sig: bytes, fid: int, body: bytes) -> bytes:
    """One uncompressed FO4 record."""
    return sig + struct.pack('<IIIIH', len(body), 0, fid, 0, 131) + b'\x00\x00' + body


def _wstr(text: str) -> bytes:
    """Length-prefixed u16 string for VMAD."""
    raw = text.encode('utf-8')
    return struct.pack('<H', len(raw)) + raw


def _vmad(script: str, obj_props: dict = ()) -> bytes:
    """Minimal version-6 VMAD attaching `script` with FormID properties `obj_props`."""
    props = dict(obj_props)
    parts = [struct.pack('<hhH', 6, 2, 1), _wstr(script), struct.pack('<BH', 0, len(props))]
    for name, fid in props.items():
        parts.append(_wstr(name) + struct.pack('<BBhhI', 1, 1, 0, -1, fid))
    return b''.join(parts)


def _mini_plugin(path: Path, qust_edid: str, script: str, obj_props: dict = ()) -> None:
    """Write a minimal FO4 plugin containing TES4 header + one QUST with VMAD."""
    tes4 = _rec(b'TES4', 0, _sub(b'HEDR', struct.pack('<fII', 1.0, 1, 0x800)))
    qust = _rec(b'QUST', 0x00000800, _sub(b'EDID', qust_edid.encode() + b'\0') + _sub(b'VMAD', _vmad(script, obj_props)))
    grup = b'GRUP' + struct.pack('<I4sIII', 24 + len(qust), b'QUST', 0, 0, 0) + qust
    path.write_bytes(tes4 + grup)


def _write_stamp(plugin: Path, status: str = 'finished') -> None:
    """Write `<plugin>.build.json` inside `F3NV_Build.mohidden`."""
    hidden = plugin.parent / 'F3NV_Build.mohidden'
    hidden.mkdir(parents=True, exist_ok=True)
    (hidden / f'{plugin.name}.build.json').write_text(json.dumps({'status': status}), encoding='utf-8')


def _write_ba2(root: Path, archive: Path, script_names: list) -> None:
    """Pack dummy `.pex` files for `script_names` into general BA2 `archive`."""
    src = root / '_pex_src'
    src.mkdir(parents=True, exist_ok=True)
    named = {}
    for stem in script_names:
        pex = src / f'{stem}.pex'
        pex.write_bytes(b'PEX')
        named[f'Scripts/{stem}.pex'] = pex
    write_general(named, archive)


# ---------------------------------------------------------------------------
#  Tier 1 static mod audit tests
# ---------------------------------------------------------------------------


def test_mod_audit_passes_and_catches_missing_pex_and_ini(tmp_path, monkeypatch):
    """Audit passes when stamp, BA2 .pex, and Config INI exist, and fails when .pex or own INI is missing."""
    stage = tmp_path / 'stage'
    stage.mkdir()
    monkeypatch.setattr(audit, 'stage_dir', lambda _data: stage)

    mod_dir = tmp_path / 'F3NV - Sample'
    mod_dir.mkdir()
    plugin = mod_dir / 'Sample.esp'
    _mini_plugin(plugin, 'FNV_F3NVScriptRunner_Sample', 'FALLOUTNV_SampleRunner', {'MyList': 0x801})
    _write_stamp(plugin, 'finished')
    (stage / 'FALLOUTNV_SampleRunner.psc').write_text(
        'ScriptName FALLOUTNV_SampleRunner extends Quest\n'
        'FormList Property MyList Auto Const\n'
        'Function Run()\n'
        '  F3NV_Extender.GetINIFloatOrDefault("Main:bOn", "Sample.ini", "Sample.esp", 1.0)\n'
        '  ;NE: TODO: SetQuestObject\n'
        'EndFunction\n',
        encoding='utf-8',
    )
    _write_ba2(tmp_path, mod_dir / 'Sample - Main.ba2', ['FALLOUTNV_SampleRunner'])
    (mod_dir / 'Config').mkdir()
    (mod_dir / 'Config' / 'Sample.ini').write_text('[Main]\nbOn=1\n', encoding='utf-8')

    ok_res = audit.audit_plugin(plugin)
    assert ok_res['ok'] is True
    assert ok_res['ne_markers'] == 1
    assert ok_res['found_inis'] == ['Sample.ini']

    (mod_dir / 'Config' / 'Sample.ini').unlink()
    bad_ini = audit.audit_plugin(plugin)
    assert bad_ini['ok'] is False
    assert bad_ini['missing_inis'] == ['Sample.ini']

    (mod_dir / 'Sample - Main.ba2').unlink()
    bad_pex = audit.audit_plugin(plugin)
    assert bad_pex['ok'] is False
    assert any('FALLOUTNV_SampleRunner' in m for m in bad_pex['missing_pex'])


def test_mod_audit_warns_on_unfilled_host_props_and_fails_with_strict(tmp_path, monkeypatch):
    """Unfilled host quest properties report as warnings by default and fail under strict=True."""
    stage = tmp_path / 'stage'
    stage.mkdir()
    monkeypatch.setattr(audit, 'stage_dir', lambda _data: stage)

    mod_dir = tmp_path / 'F3NV - StrictMod'
    mod_dir.mkdir()
    plugin = mod_dir / 'StrictMod.esp'
    _mini_plugin(plugin, 'FNV_TES4Host_SampleOnLoad', 'FALLOUTNV_SampleOnLoad', {})
    _write_stamp(plugin, 'finished')
    (stage / 'FALLOUTNV_SampleOnLoad.psc').write_text(
        'ScriptName FALLOUTNV_SampleOnLoad extends Quest\n'
        'FormList Property MissingFLST Auto Const\n'
        'Form Property _EditorIDToFormID__OptionalMod__ Auto Const\n',
        encoding='utf-8',
    )
    _write_ba2(tmp_path, mod_dir / 'StrictMod - Main.ba2', ['FALLOUTNV_SampleOnLoad'])

    res = audit.audit_plugin(plugin, strict=False)
    assert res['ok'] is True
    assert res['unfilled_host_properties'] == ['FNV_TES4Host_SampleOnLoad.FALLOUTNV_SampleOnLoad: unfilled FormList MissingFLST']
    assert audit.audit_plugin(plugin, strict=True)['ok'] is False


# ---------------------------------------------------------------------------
#  @plugin error scoping & global/UDF stack frame tests
# ---------------------------------------------------------------------------


def test_global_udf_unknown_self_frames_are_classified_and_scoped(tmp_path):
    """Global UDF frames (`<unknown self>.Script.TES4Call()`) are charged directly to that UDF script."""
    lines = [
        'error: Cannot call SetName() on a None object, aborting function call',
        'stack:',
        '\t<unknown self>.FALLOUTNV_AguaFriaGRAPatcherUDF.TES4Call() - "AguaFria.psc" Line 15',
        '\t[FNV_TES4Host_AguaFriaOnLoadUDF (156CC578)].FALLOUTNV_AguaFriaOnLoadUDF.TES4Lambda2() - "AguaFria.psc" Line 969',
    ]
    causes = classify(lines)
    assert causes == [('runtime|Cannot call #() on a None object, aborting function call|FALLOUTNV_AguaFriaGRAPatcherUDF.TES4Call',
                       'FALLOUTNV_AguaFriaGRAPatcherUDF',
                       'Cannot call #() on a None object, aborting function call')]

    log = tmp_path / 'Papyrus.0.log'
    log.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    data = tmp_path / 'Data'
    data.mkdir()
    plugin = data / 'AguaFria.esp'
    _mini_plugin(plugin, 'FNV_TES4Host_AguaFriaOnLoadUDF', 'FALLOUTNV_AguaFriaOnLoadUDF', {})
    _write_ba2(tmp_path, data / 'AguaFria - Main.ba2', ['FALLOUTNV_AguaFriaOnLoadUDF', 'FALLOUTNV_AguaFriaGRAPatcherUDF'])
    sweep.plugin_scripts.cache_clear()
    game = SimpleNamespace(refs=SimpleNamespace(data=data), trace=SimpleNamespace(path=log, offset=0))
    with pytest.raises(CaseFailed, match='FALLOUTNV_AguaFriaGRAPatcherUDF'):
        sweep.errors(game, '0 @plugin:AguaFria.esp @extender')


def test_plugin_token_includes_vmad_scripts_even_when_pex_missing(tmp_path):
    """@plugin: expands VMAD script names too, so missing-class/bind-script errors are caught."""
    data = tmp_path / 'Data'
    data.mkdir()
    plugin = data / 'Broken.esm'
    _mini_plugin(plugin, 'FNV_TES4Host_Missing', 'FALLOUTNV_MissingMasterSCRIPT', {})
    log = tmp_path / 'Papyrus.0.log'
    log.write_text('Cannot open store for class "FALLOUTNV_MissingMasterSCRIPT", missing file?\n', encoding='utf-8')
    sweep.plugin_scripts.cache_clear()
    game = SimpleNamespace(refs=SimpleNamespace(data=data), trace=SimpleNamespace(path=log, offset=0))
    with pytest.raises(CaseFailed, match='missing-class\\|FALLOUTNV_MissingMasterSCRIPT'):
        sweep.errors(game, '0 @plugin:Broken.esm')


# ---------------------------------------------------------------------------
#  Mod manifest & mirrored profile sync tests
# ---------------------------------------------------------------------------


def test_sync_profile_clones_base_and_orders_masters_before_the_rest(tmp_path):
    """sync-profile clones a missing mirrored profile from its base and inserts masters before the rest before LOD."""
    mo2 = tmp_path / 'mo2'
    base = mo2 / 'profiles' / 'FO3'
    base.mkdir(parents=True)
    (base / 'modlist.txt').write_text('# header\n+F3NV - LOD\n+F3NV - Fallout 3 Hotfix\n+F3NV - Fallout 3\n', encoding='utf-8')
    (base / 'plugins.txt').write_text('*Fallout3.esm\n*F3NV - LOD.esp\n', encoding='utf-8')
    (base / 'loadorder.txt').write_text('Fallout3.esm\nF3NV - LOD.esp\n', encoding='utf-8')
    for mod_dir, plugin in (('F3NV - ModA', 'ModA.esm'), ('F3NV - ModB', 'ModB.esp')):
        d = mo2 / 'mods' / mod_dir
        d.mkdir(parents=True)
        (d / plugin).write_bytes(b'TES4')

    prof = mod_test._ensure_profile(mo2, 'FO3_Mods', 'FO3', dry_run=False)
    modlist = mod_test._insert_modlist((prof / 'modlist.txt').read_text().splitlines(), ['F3NV - ModA', 'F3NV - ModB'])
    plugins = mod_test._insert_plugins((prof / 'plugins.txt').read_text().splitlines(), {'ModA.esm': True, 'ModB.esp': False}, True)
    assert modlist.index('+F3NV - Fallout 3 Hotfix') < modlist.index('+F3NV - ModA') < modlist.index('+F3NV - Fallout 3')
    assert plugins == ['*Fallout3.esm', '*ModA.esm', '*ModB.esp', '*F3NV - LOD.esp']


def test_sync_profile_puts_a_marked_esp_with_the_masters_in_the_manifests_order():
    """A plugin already listed moves to the manifest's order; a marked .esp sits among the .esm; the rest stay."""
    lines = ['# header', '*FalloutNV.esm', '*AguaFria.esm', '*Trace.esl', '*Mine.esp', 'Goodies.esp', '*F3NV - LOD.esp']
    order = {'Goodies.esp': True, 'AguaFria.esm': True, 'Menu.esp': False}
    synced = ['# header', '*FalloutNV.esm', '*Goodies.esp', '*AguaFria.esm', '*Trace.esl', '*Mine.esp', '*Menu.esp',
              '*F3NV - LOD.esp']
    assert mod_test._insert_plugins(lines, order, True) == synced
    assert mod_test._insert_plugins(synced, order, True) == synced
