"""A DLC script showing its master's buttoned MESG reads the button picked, as the master's own scripts do.

See: docs/fork/fo4_pipeline.md#master-mirrors
"""

from script_convert import context_setup, pipeline, target
from script_convert.message_menus import build_message_plan


def test_a_mod_script_showing_its_masters_box_reads_the_button(monkeypatch):
    """OldWorldBlues' VCG04ActivatorScript shows FalloutNV's VCG04Message: the master chain plans that box."""
    master = {'MESG': [{'EditorID': 'VCG04Message', 'Button[0].Text': 'Edit Name', 'Button[1].Text': 'Travel'}]}
    monkeypatch.setattr(context_setup, 'export_dirs_with_masters', lambda d: ['master', d])
    monkeypatch.setattr(context_setup, 'load_records', lambda d, sigs: {s: master.get(s, []) for s in sigs})
    monkeypatch.setattr(pipeline, 'export_is_fallout', lambda d: True)
    monkeypatch.setattr(target, 'is_fallout4', lambda: True)
    scpt = [{'EditorID': 'VCG04ActivatorScript', 'SCTX': 'scn X\nbegin OnActivate\n  ShowMessage VCG04Message\nend\n'}]
    own = {'INFO': [], 'MESG': [], 'PACK': [], 'QUST': [], 'SCPT': scpt}
    plan = build_message_plan(scpt, pipeline._master_chain('mod', own)['MESG'])
    assert plan == {'vcg04activatorscript': [('VCG04Message', None, ['Edit Name', 'Travel'])]}
