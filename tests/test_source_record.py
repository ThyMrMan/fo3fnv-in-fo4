"""The original games' recorder: the parts that need no game."""
import re

from tools.live import source_record as R

TIMELINE = '\n'.join([
    '0|start|falloutnv|runtime 040020D0|xse 06030000',
    '10|fault|no eval for IsTalking',
    '500|cell|0001A2B3',
    '510|actor|00000014|00000007',
    '515|idle|00000014|0001F00D',
    '520|stage|VCG01|00012345|0',
    '900|stage|VCG01|00012345|5',
    '950|pos|00000014|1|2|3|90',
]) + '\n'


def test_follow_stops_at_the_until_line(tmp_path, capsys):
    """Following reads every whole line and stops once one matches `--until`."""
    out = tmp_path / 'timeline.log'
    out.write_text(TIMELINE + '960|partial', encoding='utf-8')
    lines, matched = R.follow(out, 5, re.compile(r'\|stage\|VCG01\|[^|]*\|5$'))
    assert matched and len(lines) == 8 and '960|partial' not in capsys.readouterr().out


def test_launcher_prefers_an_exe_that_loads_its_extender(tmp_path):
    """An exe naming its extender's DLL starts directly; a plain one goes through the extender's loader."""
    for game in R.GAMES.values():
        exe = tmp_path / game.exe
        exe.write_bytes(b'MZ...' + game.xse_dll + b'\0...')
        assert R.launcher(game, tmp_path) == exe
        exe.write_bytes(b'MZ...xlive.dll\0...')
        assert R.launcher(game, tmp_path) == tmp_path / game.loader


def test_install_replaces_the_earlier_fallout3_recorder(tmp_path, monkeypatch):
    """Installing puts SourceRecorder.dll in the extender's plugins and removes F3Recorder.dll."""
    plugin = tmp_path / 'SourceRecorder.dll'
    plugin.write_bytes(b'dll')
    monkeypatch.setattr(R, 'PLUGIN', plugin)
    plugins = tmp_path / 'game' / 'Data' / 'FOSE' / 'Plugins'
    plugins.mkdir(parents=True)
    (plugins / 'F3Recorder.dll').write_bytes(b'old')
    R.install(R.GAMES['fallout3'], tmp_path / 'game')
    assert sorted(p.name for p in plugins.iterdir()) == ['SourceRecorder.dll']
    assert not (tmp_path / 'game' / 'steam_appid.txt').exists()


def test_install_lets_a_steam_new_vegas_run_outside_steam(tmp_path, monkeypatch):
    """A Steam copy (steam_api.dll beside the exe) gets steam_appid.txt with New Vegas's app id."""
    plugin = tmp_path / 'SourceRecorder.dll'
    plugin.write_bytes(b'dll')
    monkeypatch.setattr(R, 'PLUGIN', plugin)
    game = tmp_path / 'nv'
    game.mkdir()
    (game / 'steam_api.dll').write_bytes(b'')
    R.install(R.GAMES['falloutnv'], game)
    assert (game / 'steam_appid.txt').read_text() == '22380'
    assert (game / 'Data' / 'NVSE' / 'Plugins' / 'SourceRecorder.dll').is_file()


def test_run_header_names_what_made_the_run(tmp_path, monkeypatch):
    """The header hashes the exe and recorder, lists each `mod` line's plugin by size and CRC, and keeps settings."""
    monkeypatch.setattr(R, 'PLUGIN', tmp_path / 'missing.dll')
    (tmp_path / 'Data').mkdir()
    (tmp_path / 'Data' / 'FalloutNV.esm').write_bytes(b'esm')
    (tmp_path / 'FalloutNV.exe').write_bytes(b'exe')
    lines = TIMELINE.splitlines() + ['20|mod|00|FalloutNV.esm', '21|mod|01|Gone.esp']
    args = R.parse_args(['--game', 'falloutnv', '--dir', str(tmp_path), '--cell', 'coc X'])
    header = R.run_header(args, lines)
    assert header['schema'] == R.SCHEMA and header['runtime'] == ['runtime 040020D0', 'xse 06030000']
    assert header['exe']['sha1'] and header['recorder'] == {'name': 'missing.dll'}
    assert header['plugins'] == [{'index': '00', 'name': 'FalloutNV.esm', 'size': 3, 'crc32': '864CE709'},
                                 {'index': '01', 'name': 'Gone.esp'}]
    assert header['settings']['cell'] == 'coc X'


def test_launch_answers_message_boxes_unless_kept(tmp_path, monkeypatch):
    """The recorder is told to answer message boxes (no player to click OK) unless `--keep-messages`."""
    seen = []
    monkeypatch.setattr(R.subprocess, 'Popen', lambda cmd, cwd, env: seen.append(env))
    (tmp_path / 'FalloutNV.exe').write_bytes(b'nvse_1_4.dll')
    for answer in (True, False):
        R.launch(R.GAMES['falloutnv'], tmp_path, tmp_path / 'out.log', '', '', 'lines', answer)
    assert seen[0]['SOURCE_RECORD_ANSWER'] == '1' and 'SOURCE_RECORD_ANSWER' not in seen[1]
    assert seen[0]['SOURCE_RECORD_SKIP'] == 'lines'


def test_cases_pass_as_given_or_converted_beside_the_timeline(tmp_path, monkeypatch):
    """A `.srcase` goes to the driver as it is; Fallout 4 case files are converted next to the timeline."""
    seen = []
    monkeypatch.setattr(R.source_case, 'write', lambda paths, game, values, out, first, last:
                        seen.append((game, values, out, first, last)) or out)
    given = tmp_path / 'x.srcase'
    args = R.parse_args(['--game', 'falloutnv', '--dir', str(tmp_path), '--case', str(given)])
    assert R.case_file(args, tmp_path / 't.log') == given and not seen
    args = R.parse_args(['--game', 'fallout3', '--dir', str(tmp_path), '--case', str(tmp_path / 'a.f4test'),
                         '--set', 'SEX=female', '--from', 'b'])
    assert R.case_file(args, tmp_path / 't.log') == tmp_path / 't.srcase'
    assert seen == [('fallout3', {'SEX': 'female'}, tmp_path / 't.srcase', 'b', '')]
    assert R.case_file(R.parse_args(['--game', 'fallout3', '--dir', str(tmp_path)]), tmp_path / 't.log') is None


def test_repeats_record_into_numbered_timelines(tmp_path, monkeypatch):
    """`--repeat 3` records `t.log`, `t_2.log` and `t_3.log`, and returns the worst exit code."""
    runs = []
    monkeypatch.setattr(R, 'install', lambda game, folder: None)
    monkeypatch.setattr(R, 'run_once', lambda args, out, cases: runs.append(out.name) or len(runs) - 1)
    args = R.parse_args(['--game', 'falloutnv', '--dir', str(tmp_path), '--out', str(tmp_path / 't.log'),
                         '--repeat', '3'])
    assert R.record(args) == 2 and runs == ['t.log', 't_2.log', 't_3.log']


def test_ttw_and_new_vegas_each_get_their_fallout_ini(tmp_path):
    """TTW's start quest goes in and New Vegas's comes back; keys keep their case, read-only stays, Prefs gains none."""
    ini = tmp_path / 'Fallout.ini'
    ini.write_bytes(b'[General]\r\nsIntroMovie=Fallout INTRO Vsk.bik\r\nSCharGenQuest=00102037\r\n'
                    b'[Audio]\r\nfVal=1\r\n')
    ini.chmod(0o444)
    prefs = tmp_path / 'FalloutPrefs.ini'
    prefs.write_bytes(b'[BackgroundLoad]\r\nbBackgroundLoadLipFiles=0\r\n')
    R.apply_ini('ttw', tmp_path)
    text = ini.read_bytes().decode('latin-1')
    assert 'SCharGenQuest=001FFFF8' in text and 'sIntroMovie=Fallout INTRO Vsk.bik' in text and 'fVal=1' in text
    assert '[BackgroundLoad]\r\nbBackgroundLoadLipFiles=1' in text and not ini.stat().st_mode & 0o200
    assert prefs.read_bytes() == b'[BackgroundLoad]\r\nbBackgroundLoadLipFiles=1\r\n'
    R.apply_ini('falloutnv', tmp_path)
    text = ini.read_bytes().decode('latin-1')
    assert 'SCharGenQuest=00102037' in text and text.count('SCharGenQuest') == 1
    assert 'bBackgroundLoadLipFiles=0' in text
    R.apply_ini('fallout3', tmp_path / 'none')


def test_the_end_of_all_cases_ends_the_run():
    """The driver's `cases` line, not a `case` line, ends a run with cases."""
    pattern = re.compile(R.CASES_DONE)
    assert pattern.search('71906|cases|1|0') and not pattern.search('71906|case|pete|passed')


def test_a_failed_case_ends_the_run_unless_keep_going(tmp_path):
    """With cases the first failed case stops the run; --keep-going waits for their end; --until wins."""
    base = ['--game', 'ttw', '--dir', str(tmp_path)]
    stop = re.compile(R.stop_at(R.parse_args(base), tmp_path / 'c.srcase'))
    assert stop.search('9|case|cg04_terminal|failed|101|no TerminalMenu') and stop.search('9|cases|1|0')
    assert not stop.search('9|case|cg04_office|passed')
    going = re.compile(R.stop_at(R.parse_args(base + ['--keep-going']), tmp_path / 'c.srcase'))
    assert not going.search('9|case|cg04_terminal|failed|101|x')
    assert R.stop_at(R.parse_args(base + ['--until', 'x']), tmp_path / 'c.srcase') == 'x'
    assert R.stop_at(R.parse_args(base), None) == ''


def test_summary_counts_kinds_and_lists_faults():
    """The summary counts each kind of line and repeats every fault."""
    text = R.summary(TIMELINE.splitlines())
    assert "'stage': 2" in text and "'idle': 1" in text and "'fault': 1" in text
    assert '10|fault|no eval for IsTalking' in text
