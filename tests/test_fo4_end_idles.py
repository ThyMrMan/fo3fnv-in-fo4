"""A finished package its end idle holds on Fallout 4: its OnEnd fragment lets the actor go when the idle is over.

See: docs/fork/fo4_pipeline.md#end-idle-hold
"""

from types import SimpleNamespace

import pytest
from pyffi.formats.nif import NifFormat

from script_convert import package_end_idles as EI
from script_convert import package_events as PE
from script_convert.cross_ref import CrossRefGraph
from script_convert.package_fragments import package_psc

GATE = {'Signature': 'PACK', 'FormID': '000C6DE4', 'EditorID': 'CG01DadCloseGate', 'PKDT.Type': '6',
        'PKDT.Flags': str(EI.MUST_COMPLETE), 'OnEnd.Idle': '000C5687'}


@pytest.fixture
def idle(tmp_path, monkeypatch):
    """GATE's end idle, its clip playing from 1 to 3.5 s."""
    sequence = NifFormat.NiControllerSequence()
    sequence.start_time, sequence.stop_time = 1.0, 3.5
    (tmp_path / 'a').mkdir()
    (tmp_path / 'a' / 'gate.kf').write_bytes(b'')
    rec = {'FormID': '000C5687', 'Model.MODL': r'a\gate.kf', 'DATA.LoopMax': '0'}
    monkeypatch.setattr(EI.fnv_file, 'read', lambda path: SimpleNamespace(roots=[sequence]))
    monkeypatch.setattr(EI, 'asset_root', lambda export, *parts: tmp_path)
    monkeypatch.setattr(EI, 'export_records', lambda export, sig: [rec])
    monkeypatch.setenv('TES4SKYRIM_PAPYRUS_TARGET', 'fallout4')
    return rec


@pytest.mark.parametrize('change, held', [
    ({}, True), ({'PKDT.Flags': str(EI.MUST_REACH)}, True), ({'PKDT.Flags': '0'}, False),
    ({'PSDT.Duration': '24'}, False), ({'PKDT.Type': '15'}, False), ({'OnEnd.Idle': '00000000'}, False)])
def test_which_packages_their_end_idle_holds(change, held):
    """Must Complete or Must Reach, untimed, not Dialogue, with an idle."""
    assert EI.holds_end({**GATE, **change}) is held


@pytest.mark.parametrize('loops, seconds', [('0', 2.5), ('3', 7.5), (str(EI.FOREVER), 0.0)])
def test_the_fragment_waits_for_the_clip_times_its_loops(idle, loops, seconds):
    """Its last line waits the clip's length, once per loop; a forever idle gets no such line."""
    idle['DATA.LoopMax'] = loops
    (rec, hooks), = PE.package_work({'PACK': [GATE]}, 'export')
    body = package_psc(rec, CrossRefGraph(), hooks).split('Fragment_0(Actor akActor)', 1)[1].split('EndFunction')[0]
    line = f'TES4Polyfill.EndIdleOver(akActor, Self, {seconds})'
    assert body.strip().endswith(line) if seconds else 'EndIdleOver' not in body


@pytest.mark.parametrize('section, call', [('OnBegin', 'EvaluatePackage'), ('OnEnd', 'ResetAI'), ('OnChange', 'ResetAI')])
def test_a_package_does_not_restart_itself_as_it_begins(monkeypatch, section, call):
    """YUP's VMS23CrockerSit runs `resetai` as it begins: a reset there would run it again for ever.
    See: docs/fork/fo4_pipeline.md#reset-ai
    """
    monkeypatch.setenv('TES4SKYRIM_PAPYRUS_TARGET', 'fallout4')
    psc = package_psc({'FormID': '00117E79', f'{section}.Script': 'resetai'}, CrossRefGraph())
    assert f'TES4Polyfill.{call}((akSpeakerRef as Actor))' in psc
