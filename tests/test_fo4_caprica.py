"""Caprica ahead of FO4's compiler: the header patches, the drop-and-retry runs, and which failures are the
script's own.

See: docs/fork/fo4_pipeline.md#caprica
"""

from pathlib import Path

from fo4_import.base import caprica as CP

UNRESOLVED = "Unresolved identifier 'nGone'!"


def test_the_header_patches_fix_what_capricas_parser_rejects():
    """Leading whitespace goes, a struct member named parent is renamed, a Var parameter loses its None default;
    other text is unchanged."""
    text = ' Scriptname X extends Y\nstruct ConnectPoint\n\tstring parent\n\tstring name\nendstruct\n' \
           'Function F(Var filter = None) native\nint parentCount\n'
    out = CP._patched(text)
    assert out.startswith('Scriptname X')
    assert '\tstring parentNode\n' in out and '\tstring name\n' in out and 'int parentCount' in out
    assert 'Function F(Var filter) native' in out


def _sources(tmp_path, names: str, monkeypatch) -> tuple:
    """(the .psc paths of `names`, an empty output folder); the import list and memory check are passed through."""
    src, out = tmp_path / 'src', tmp_path / 'out'
    src.mkdir()
    out.mkdir()
    for name in names:
        (src / f'{name}.psc').write_text(f'Scriptname {name}\nEvent OnBogus()\nEndEvent\n')
    monkeypatch.setattr(CP, 'caprica_imports', lambda imports: imports)
    monkeypatch.setattr(CP, 'pool_workers', lambda each, jobs, asked=0: max(1, min(asked or jobs, jobs)))
    return [src / f'{name}.psc' for name in names], out


def _stops_at(failing: dict, runs: list):
    """A _run stand-in compiling in name order and stopping at the first script of `failing` {name: message}."""
    def fake_run(folder, out_dir, imports):
        """(1, the failing script's error line) at the first failing script, else (0, '')."""
        runs.append(sorted(p.stem for p in folder.glob('*.psc')))
        for path in sorted(folder.glob('*.psc')):
            if path.stem in failing:
                return 1, f"{path.stem}.psc (2, 1:2): Error: {failing[path.stem]}\nCompilation of '{path.stem}.psc' failed"
            (out_dir / f'{path.stem}.pex').write_bytes(b'pex')
        return 0, ''
    return fake_run


def test_a_source_error_is_the_scripts_own_and_any_other_failure_is_left_to_fo4(tmp_path, monkeypatch):
    """b fails on an unresolved name: its error is kept. d fails on a message not known to be a source error: it
    is in neither result. Each is dropped and the rest run again."""
    files, out = _sources(tmp_path, 'abcde', monkeypatch)
    runs = []
    monkeypatch.setattr(CP, '_run', _stops_at({'b': UNRESOLVED, 'd': "Cannot initialize a 'var' value with a 'None'!"}, runs))
    assert CP.compile_files(files, out, 'headers') == ({'a', 'c', 'e'}, {'b': [UNRESOLVED]}, 3)
    assert runs == [['a', 'b', 'c', 'd', 'e'], ['c', 'd', 'e'], ['e']] and not (out / '_caprica').exists()


def test_a_timeout_or_an_unreadable_header_leaves_the_folder_to_fo4(tmp_path, monkeypatch):
    """A run naming no script of the folder or the shared copy ends it after one run with no error recorded; a
    timeout's .pex is deleted, as one may be half written."""
    files, out = _sources(tmp_path, 'ab', monkeypatch)
    for code, text in ((None, ''), (1, 'ObjectReference.psc (1212, 9:15): Fatal Error: Syntax error!')):
        runs = []

        def fake_run(folder, out_dir, imports, code=code, text=text, runs=runs):
            """Write a.pex, then end as the case says."""
            runs.append(1)
            (out_dir / 'a.pex').write_bytes(b'half')
            return code, text
        monkeypatch.setattr(CP, '_run', fake_run)
        assert CP.compile_files(files, out, 'headers') == (set(), {}, 1) and len(runs) == 1
        assert not (out / 'a.pex').exists()


def test_a_crash_halves_the_folder_down_to_the_script_it_crashes_on(tmp_path, monkeypatch):
    """Caprica crashes with no error line on any folder holding c: halving leaves only c to FO4's compiler, and
    the half-written .pex of a crashed run is deleted."""
    files, out = _sources(tmp_path, 'abcde', monkeypatch)
    runs = []

    def fake_run(folder, out_dir, imports):
        """Write every .pex, or half of a's and crash when c is in the folder."""
        names = sorted(p.stem for p in folder.glob('*.psc'))
        runs.append(names)
        if 'c' in names:
            (out_dir / 'a.pex').write_bytes(b'half')
            return 0xC0000005, 'Importing files...'
        for name in names:
            (out_dir / f'{name}.pex').write_bytes(b'pex')
        return 0, ''
    monkeypatch.setattr(CP, '_run', fake_run)
    assert CP.compile_files(files, out, 'headers') == ({'a', 'b', 'd', 'e'}, {}, 5)
    assert runs == [list('abcde'), ['c', 'd', 'e'], ['d', 'e'], ['c'], ['a', 'b']]


def test_an_error_in_another_folders_script_drops_it_from_the_shared_copy(tmp_path, monkeypatch):
    """Folder 0 (a, c) stops in b, which is folder 1's: b leaves the shared copy of the scripts' own folder and
    folder 0 runs again; b's own folder records b's error."""
    files, out = _sources(tmp_path, 'abc', monkeypatch)
    shared = []

    def fake_run(folder, out_dir, imports):
        """Stop in b while the shared copy holds it, else compile as _stops_at does."""
        own = Path(imports.split(';')[1])
        shared.append((folder.name, sorted(p.stem for p in own.glob('*.psc'))))
        if folder.name == '0' and (own / 'b.psc').is_file():
            return 1, f'b.psc (2, 1:2): Error: {UNRESOLVED}'
        return _stops_at({'b': UNRESOLVED}, [])(folder, out_dir, imports)
    monkeypatch.setattr(CP, '_run', fake_run)
    written, errors, count = CP.compile_files(files, out, f'{files[0].parent};headers', workers=2)
    assert (written, errors) == ({'a', 'c'}, {'b': [UNRESOLVED]})
    zero = [names for folder, names in shared if folder == '0']
    assert zero[0] == ['a', 'b', 'c'] and zero[-1] == ['a', 'c'] and count == 3


def test_the_scripts_are_dealt_into_folders_run_at_once(tmp_path, monkeypatch):
    """With two workers, five scripts go into two folders; each folder's failing script costs that folder one more
    run, and the group folder leads its import list."""
    files, out = _sources(tmp_path, 'abcde', monkeypatch)
    runs, imports = [], []

    def fake_run(folder, out_dir, given):
        """Record the import list, then compile as _stops_at does."""
        imports.append(given.split(';'))
        return _stops_at({'a': UNRESOLVED, 'b': UNRESOLVED}, runs)(folder, out_dir, given)
    monkeypatch.setattr(CP, '_run', fake_run)
    written, errors, count = CP.compile_files(files, out, 'own;headers', workers=2)
    assert (written, set(errors), count) == ({'c', 'd', 'e'}, {'a', 'b'}, 4)
    assert sorted(runs) == [['a', 'c', 'e'], ['b', 'd'], ['c', 'e'], ['d']]
    assert all(given[0].endswith(('0', '1')) and given[1].endswith('own') and given[2:] == ['headers']
               for given in imports)


def test_source_errors_take_fo4s_wording_where_it_has_one():
    """A missing function, an impossible cast and a new event read as FO4's compiler words them; an unresolved
    name stays in Caprica's words; a message not known to be a source error is None."""
    assert CP.source_error("Unresolved function name 'IsCompleted'!", '') == \
        'IsCompleted is not a function or does not exist'
    assert CP.source_error("Cannot convert from 'FALLOUTNV_GloveScript' to 'Actor'!", '') == \
        'cannot cast a falloutnv_glovescript to a actor, types are incompatible'
    assert CP.source_error(CP.NEW_EVENT, 'Event OnDeath(Actor akKiller)') == \
        'new event ondeath cannot be defined because the script is not flagged as native'
    assert CP.source_error(UNRESOLVED, '') == UNRESOLVED
    assert CP.source_error("Cannot initialize a 'var' value with a 'None'!", '') is None
    assert CP.source_error('Syntax error!', '') is None


def test_only_the_known_header_folders_are_swapped_for_patched_copies(monkeypatch, tmp_path):
    """The known header folders become their safe copies; the scripts' own stay."""
    monkeypatch.setattr(CP, 'safe_headers', lambda folder, shadowed: tmp_path / f'safe_{folder.name}')
    base = str(CP.HEADER_FOLDERS[1])
    assert CP.caprica_imports(f'{tmp_path / "mine"};{base}') == f'{tmp_path / "mine"};{tmp_path / "safe_Base"}'


def test_a_header_copy_leaves_out_the_scripts_an_earlier_header_folder_has(monkeypatch, tmp_path):
    """F4SE;Base: Base's copy has no Actor.psc, F4SE's keeps it; Base;F4SE the other way round."""
    f4se, base = tmp_path / 'F4SE', tmp_path / 'Base'
    for folder, names in ((f4se, ('Actor',)), (base, ('Actor', 'Quest'))):
        folder.mkdir()
        for name in names:
            (folder / f'{name}.psc').write_text(f'Scriptname {name}\n')
    monkeypatch.setattr(CP, 'HEADER_FOLDERS', (f4se, base))
    monkeypatch.setattr(CP, 'HEADER_CACHE', tmp_path / 'cache')

    def copies(imports: str) -> list:
        """The .psc names in each copy caprica_imports gives for `imports`."""
        return [sorted(p.name for p in Path(d).glob('*.psc')) for d in CP.caprica_imports(imports).split(';')]
    assert copies(f'{f4se};{base}') == [['Actor.psc'], ['Quest.psc']]
    assert copies(f'{base};{f4se}') == [['Actor.psc', 'Quest.psc'], []]


def _folder(path: Path, **scripts) -> Path:
    """Folder `path` holding {script name: text}."""
    path.mkdir()
    for name, text in scripts.items():
        (path / f'{name}.psc').write_text(text)
    return path


def test_caprica_gets_the_first_folders_copy_of_a_script_only(tmp_path):
    """Two masters and the plugin's own hold Shared: only the own copy is left, each folder's other scripts stay,
    a folder with nothing new goes, one with nothing shared stays itself, and the sources are untouched."""
    own = _folder(tmp_path / 'own', Shared='own')
    late, early = _folder(tmp_path / 'late', shared='late', Both='late'), _folder(tmp_path / 'early', Both='early', One='1')
    alone, again = _folder(tmp_path / 'alone', Two='2'), _folder(tmp_path / 'again', Shared='own')
    given = [Path(d) for d in CP.one_copy([own, again, late, early, alone], tmp_path / 'root')]
    assert [{p.name: p.read_text() for p in d.glob('*.psc')} for d in given] == \
        [{'Shared.psc': 'own'}, {'Both.psc': 'late'}, {'One.psc': '1'}, {'Two.psc': '2'}]
    assert (given[0], given[-1]) == (tmp_path / 'root' / 'own', alone)
    assert sorted(p.name for p in early.glob('*.psc')) == ['Both.psc', 'One.psc']


def test_the_runs_import_only_what_is_reached_and_a_failure_compiles_again_importing_all(tmp_path, monkeypatch):
    """a compiles beside Used alone. b needs Hidden, which nothing told of: it compiles in a second run with every
    script imported, and only that run's result counts."""
    files, out = _sources(tmp_path, 'ab', monkeypatch)
    head, seen = _folder(tmp_path / 'head', Used='1', Hidden='2'), []

    def fake_run(folder, out_dir, imports):
        """b fails without Hidden."""
        found = {p.stem for d in imports.split(';')[1:] for p in Path(d).glob('*.psc')}
        seen.append((sorted(p.stem for p in folder.glob('*.psc')), sorted(found)))
        return _stops_at({} if 'Hidden' in found else {'b': UNRESOLVED}, [])(folder, out_dir, imports)
    monkeypatch.setattr(CP, '_run', fake_run)
    assert CP.compile_files(files, out, f'{files[0].parent};{head}', 1, {'a', 'b', 'used'}) == ({'a', 'b'}, {}, 2)
    assert seen == [(['a', 'b'], ['Used', 'a', 'b']), (['b'], ['Hidden', 'Used', 'a', 'b'])]


#: Caprica's assembly of `If a < 10 && n <= 30` then `If Yes(a) == 1`: the compare reads ::temp0 twice.
ALIASED = ('COMPARELTE ::temp0 ::n_var 30 ;@line 17\nASSIGN ::temp0 ::temp0 ;@line 17\nlabel0:\n'
           'CALLSTATIC clobberProbe Yes ::temp0 a ;@line 18\nCAST ::temp0 1 ;@line 18\n'
           'COMPAREEQ ::temp0 ::temp0 ::temp0 ;@line 18\n')
#: Caprica's assembly of `If Yes(a) == 1` alone: the cast gets its own temp; a result slot may also be a source.
SOUND = ('.local ::temp0 Bool\nCALLSTATIC clobberProbe Yes ::temp0 a ;@line 26\nCAST ::temp1 1 ;@line 26\n'
         'COMPAREEQ ::temp1 ::temp0 ::temp1 ;@line 26\nCALLMETHOD Absorbed self ::temp2 damage ::temp2\n'
         'ARRAYFINDELEMENT Rounds ::temp0 ::temp2 ::temp0\n')


def test_an_instruction_reading_one_temp_twice_is_aliased_and_a_result_slot_does_not_count():
    """The aliased compare is caught; a temp read once and written as result is not."""
    assert CP.aliased(ALIASED) and not CP.aliased(SOUND)


def test_an_aliased_script_loses_its_pex_and_is_left_to_fo4(tmp_path, monkeypatch):
    """a's assembly is aliased: its .pex is deleted and it is in neither result; b is written; no .pas stays and
    Caprica runs once."""
    files, out = _sources(tmp_path, 'ab', monkeypatch)

    def fake_run(folder, out_dir, imports):
        """Compile both, a's assembly aliased."""
        for name, asm in (('a', ALIASED), ('b', SOUND)):
            (out_dir / f'{name}.pex').write_bytes(b'pex')
            (out_dir / f'{name}.pas').write_text(asm, encoding='utf-8')
        return 0, ''
    monkeypatch.setattr(CP, '_run', fake_run)
    assert CP.compile_files(files, out, 'headers') == ({'b'}, {}, 1)
    assert sorted(p.name for p in out.iterdir()) == ['b.pex']
