"""xNVSE functions kept in files of their own (script_convert.source.file_functions, script_runner)."""

import pytest

from script_convert import script_runner as sr, udf_fallout4
from script_convert.cross_ref import CrossRefGraph
from script_convert.source import file_functions, lexer
from script_convert.source.parser import parse
from script_convert.target import TARGET_ENV


@pytest.mark.parametrize('text, want', [
    ('Call (CompileScript "A b/On.gek") 1\n', 'call F3NVFile_a_b_on_gek 1'),
    ('CallAfter 1 (CompileScript "x\\y.txt" 0)\n', 'callafter 1 F3NVFile_x_y_txt'),
    ('ref rF = CompileScript "x.gek"\nCall rF 2\n', 'ref rf call F3NVFile_x_gek 2'),
    ('set rF to CompileScript "x.gek"\nset rF to 0\nCall rF\n', 'set rf to F3NVFile_x_gek set rf to 0 call rf'),
    ('Call (CompileScript "..\\Other\\a\\..\\x.gek")\n', 'call F3NVFile_other_x_gek'),
    ('Call (CompileScript ("x.gek")) 1\n', 'call F3NVFile_x_gek 1'),
    ('Call (CompileScript sPath)\n', 'call ( compilescript spath )'),
])
def test_a_function_file_is_named_by_its_path(text, want):
    """So is a variable set once to it; a path that is no literal stays."""
    toks = [t.text for t in file_functions.named(lexer.tokenize(text)) if t.text.strip()]
    assert ' '.join(t if t.startswith('F3NVFile') else t.lower() for t in toks) == want


def test_function_files_become_scripts_a_plugin_can_call(tmp_path, monkeypatch):
    """The files named, and those they name, each once; a ScriptRunner file that returns is a function of its own."""
    monkeypatch.setenv(TARGET_ENV, 'fallout4')
    exp = tmp_path / 'Mod.esp'
    nvse = exp / 'misc' / 'NVSE'
    for name, text in {
            'plugins/scripts/gr_a.txt': 'if x\nreturn\nendif\nCall (CompileScript "Dir/One.gek")\n',
            'plugins/scripts/ln_b.txt': 'CallAfter 1 (begin function {}\nreturn\nend)\n',
            'user_defined_functions/dir/one.gek': 'begin Function {}\nCall (CompileScript "Dir\\two.txt")\nend\n',
            'user_defined_functions/dir/two.txt': 'begin Function {}\nSetFunctionValue 1\nend\n',
            **{f'user_defined_functions/dir/{name}.txt': 'begin Function {}\nend\n'
               for name in ('unused', 'package', 'terminal')}}.items():
        (nvse / name).parent.mkdir(parents=True, exist_ok=True)
        (nvse / name).write_text(text, encoding='utf-8')
    monkeypatch.setattr(sr, 'asset_dirs', lambda _p: (exp,))
    xref = CrossRefGraph()
    ctx = {'initargs': (xref,), 'scpt_work': [], 'stats': {'scpt_total': 0},
           'pack_work': [({'Text': 'Call (CompileScript "dir/package.txt")'}, {'hook': ('GameMode',)})],
           'term_work': [[{'Text': 'Call (CompileScript "dir/terminal.txt")'}]]}
    assert sr.attach(str(exp), ctx)
    made = {r['EditorID']: r['SCTX'] for r in ctx['scpt_work']}
    assert set(made) == {'F3NVFile_run_gr_a_txt', 'F3NVFile_dir_one_gek', 'F3NVFile_dir_two_txt', 'F3NVFile_dir_package_txt',
                         'F3NVFile_dir_terminal_txt', 'F3NVScriptRunner_Mod'}
    runner = made['F3NVScriptRunner_Mod']
    assert 'call F3NVFile_run_gr_a_txt' in runner and 'CompileScript' not in runner and 'CallAfter 1' in runner
    assert xref.record_type[xref.edid_to_formid['f3nvfile_dir_one_gek']] == 'SCPT'
    assert list(xref.user_functions.sources) == ['f3nvfile_dir_two_txt']


def test_a_function_file_can_be_outside_the_functions_folder(tmp_path):
    """`..` leaves it, whether or not the mod has that folder; the folder's own file wins, and only scripts count."""
    nvse = tmp_path / 'NVSE'
    for name in ('CompileScript/Mod/Loop.gek', 'Plugins/x.dll'):
        (nvse / name).parent.mkdir(parents=True, exist_ok=True)
        (nvse / name).write_text('begin Function {}\nend\n', encoding='utf-8')
    name = file_functions.script_name('..\\CompileScript\\Mod\\Loop.gek').lower()
    assert sr.function_files((tmp_path,)) == {name: nvse / 'CompileScript/Mod/Loop.gek'}
    own = nvse / 'user_defined_functions/compilescript/mod/loop.gek'
    own.parent.mkdir(parents=True)
    own.write_text('begin Function {}\nend\n', encoding='utf-8')
    assert sr.function_files((tmp_path,)) == {name: own}


def test_typed_parameters_need_no_comma():
    """`{ref a ref b}` declares both, as `{ref a, ref b}` does."""
    tree = parse('begin function {ref rA int iB}\nend\n')
    assert tree.blocks[0].filter == '{rA, iB}'
    assert [(v.vtype, v.name) for v in tree.variables] == [('ref', 'rA'), ('int', 'iB')]


def test_a_functions_event_wrapper_gets_the_forms_its_handler_needs():
    """The wrapper is no part of the Global TES4Call, so its forms are properties as well as parameters."""
    text = ('ScriptName X extends Quest\n{Converted from TES4: X}\n\nFunction TES4Call(Form a) Global\nEndFunction\n\n'
            'Function TES4On_onhit_Y(Form akFirst, Form akSecond)\n  Y.TES4Call(None)\nEndFunction\n')
    got = udf_fallout4._declare(text, [('WeapShovel', 'Weapon')], True)
    assert 'Weapon Property WeapShovel Auto' in got and 'Function TES4Call(Form a, Weapon WeapShovel) Global' in got
