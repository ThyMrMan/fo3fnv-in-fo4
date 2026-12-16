"""Fallout 4 story cases turned into the original game's case-driver steps."""
from types import SimpleNamespace

from tools.live import case_menus as CM
from tools.live import fo4_story_cases as C
from tools.live import source_case as SC

SRC = SC.Source('FalloutNV.esm', {'vcg01': 0x104C0C, 'gseasypete': 0x104C80},
                [('does goodsprings get many visitors?', 0x105159), ('goodbye.', 0x15EBF1)],
                {'ok': (0, 'OK'), "i'm not ready yet.": (1, "I'm not ready yet."),
                 'up yours!': (1, '"Up yours!"')})

CASE = """
case pete
run coc GSProspectorSaloonInterior
until 20 GetStage FNV_VCG01 >= 10 && FNV_Unknown
walk {FalloutNV.esm:00104C80}
talk {FalloutNV.esm:00104C80}
choose 15 many visitors
choose nothing like this
hear Pete 0010515C
heard 40 Pete 0010515C,0015EBF1
menu 5 DialogueMenu
closed PipboyMenu
answer I'm not ready yet.
unless GetStage FNV_VCG01 >= 10 | talk {FalloutNV.esm:104C80}
check choose nothing like this
bye
sweep 3
end
"""


def steps():
    """The case's converted lines past its `case` line."""
    return SC.convert(C.parse(CASE, {}), SRC, 'falloutnv').splitlines()[1:]


def test_a_menu_step_is_each_games_own():
    """`special` is the Vit-o-matic's clicks in New Vegas and the SPECIAL card's calls in Fallout 4; `name` is
    New Vegas's name box and nothing in Fallout 4 (the card names); Fallout 3's menus skip."""
    text = 'case c\nname Courier\nspecial Strength 2 Courier\ntags\nend\n'
    out = SC.convert(C.parse(text, {}), SRC, 'falloutnv').splitlines()[1:-1]
    assert out[0] == '2 dismiss 60 1051'
    assert [line for line in out if line.startswith('3 click')] == ['3 click 10 1074 #2'] * 2 + ['3 click 10 1074 #4']
    assert out[-2:] == ['4 click 10 1048 DONE', '4 closed 30 1048']
    card = CM.fallout4('special', 'Strength 2 Courier')
    assert card[1] == ('invoke', 'SPECIALMenu List_mc.selectedIndex=1') and card.count(card[2]) == 2
    assert CM.fallout4('name', 'Courier') == [] and CM.source('fallout3', 'tags', '')[0][0] == 'skip'
    assert CM.falloutnv('special', 'Luck 1 Courier')[0][0] == 'skip'


def test_a_ttw_new_game_starts_in_the_capital_wasteland():
    """TTW's new game clicks its start box's Capital Wasteland button; New Vegas's doesn't."""
    ttw = CM.source('ttw', 'newgame', '')
    assert ttw[0] == ('newgame', str(CM.NV_NEW_GAME))
    assert ttw[1:3] == [('click', '60 1001 ' + CM.TTW_START), ('closed', '30 1001')]
    assert ttw[3:] == [('wait', '3'), ('unless', 'GetStage {Fallout3.esm:01F388} >= 5 | run TapKey 1')] * 2
    assert CM.source('falloutnv', 'newgame', '') == ttw[:1] and CM.source('ttw', 'tags', '')[-1][0] == 'closed'


def test_a_terminal_entry_is_its_row_in_fallout4_and_its_text_in_new_vegas():
    """`terminal <row> <text>`: Fallout 4 presses S to the row, then E; New Vegas clicks the text in ComputersMenu;
    `logoff` closes either game's terminal."""
    fo4 = CM.fallout4('terminal', "2 Open Overseer's Tunnel")
    assert fo4[0] == ('menu', '60 TerminalMenu') and fo4.count(('press', 's')) == 2 and fo4[-1] == ('press', 'e')
    nv = CM.source('ttw', 'terminal', "3 Open Overseer's Tunnel")
    assert nv[0] == ('menu', '60 1057') and nv[-1] == ('click', "10 1057 @> Open Overseer's Tunnel")
    assert CM.source('ttw', 'logoff', '') == [('logoff', '30')]
    assert CM.fallout4('logoff', '')[-1] == ('closed', '30 TerminalMenu')


def test_ttw_menus_its_book_the_race_confirm_and_only_steps():
    """TTW's `special` turns the book's cover before it raises; the race menu answers Yes; `only` gates a step."""
    book = [rest for verb, rest in CM.source('ttw', 'special', 'Strength 2 Tester') if verb == 'click']
    assert book == ['10 1060 #0', '10 1060 #2', '10 1060 #2', '10 1060 #4']
    assert CM.source('falloutnv', 'appearance', '')[-2:] == [('click', '30 1001 Yes'), ('closed', '30 1036')]
    assert CM.source('ttw', 'traits', 'only ttw')[0] == ('menu', '60 1084')
    assert CM.source('falloutnv', 'traits', 'only ttw') == [] and CM.fallout4('traits', 'only ttw') == []


def test_steps_name_source_records_and_original_menus():
    """`FNV_` names and forms take one spelling; menus become the original game's IDs; seconds default."""
    out = steps()
    assert out[0] == '3 run coc GSProspectorSaloonInterior'
    assert out[1] == '4 until 20 GetStage {FalloutNV.esm:104C0C} >= 10 && Unknown'
    assert out[2:4] == ['5 walk {FalloutNV.esm:104C80}', '6 talk 60 {FalloutNV.esm:104C80}']
    assert out[8:10] == ['11 menu 5 1009', '12 skip closed PipboyMenu']


def test_choose_hear_and_answer_find_the_original_records():
    """`choose` names the records with its words, `hear`/`heard` wait on INFOs, `answer` presses a button index."""
    out = steps()
    assert out[4] == '7 choose 15 {FalloutNV.esm:105159}'
    assert out[5] == '8 skip choose nothing like this (no such text)'
    assert out[6:8] == ['9 line %g {FalloutNV.esm:10515C} begin' % C.HEAR_SECONDS,
                        '10 line 40 {FalloutNV.esm:10515C},{FalloutNV.esm:15EBF1} end']
    assert out[10] == '13 answer 30 1'


def test_shoot_fires_the_named_weapon_or_skips_without_one():
    """`shoot` keeps its shot count, target and weapon as source records; with no weapon it is a skip."""
    assert SC.step('shoot', '3 {FalloutNV.esm:0010A209} {FalloutNV.esm:07EA24}', SRC) == (
        'shoot', '3 {FalloutNV.esm:10A209} {FalloutNV.esm:07EA24}')
    assert SC.step('shoot', '{FalloutNV.esm:10A209} {FalloutNV.esm:07EA24}', SRC)[1].startswith('1 ')
    assert SC.step('shoot', '1 {FalloutNV.esm:10A209}', SRC)[0] == 'skip'


def test_shoot_carries_its_targets_authored_position(tmp_path):
    """`places` reads PosX/PosY/PosZ of the shot refs from the placed-ref exports; `shoot` appends them."""
    (tmp_path / 'REFR.txt').write_text('FormID=0010A209\nPosX=-68198.5\nPosY=5050.25\nPosZ=8800\n'
                                       'FormID=0010A208\nPosX=1\nPosY=2\nPosZ=3\n', encoding='utf-8')
    (tmp_path / 'ACHR.txt').write_text('', encoding='utf-8')
    (tmp_path / 'ACRE.txt').write_text('FormID=0010A1FE\nPosX=4\nPosY=5\nPosZ=6\n', encoding='utf-8')
    cases = C.parse('case c\nshoot 1 {FalloutNV.esm:10A209} {FalloutNV.esm:07EA24}\n'
                    'shoot 4 {FalloutNV.esm:10A1FE} {FalloutNV.esm:07EA24}\nend\n', {})
    src = SC.Source('FalloutNV.esm', {}, [], {}, SC.places(tmp_path, SC.targets(cases)))
    assert src.places == {0x10A209: (-68198.5, 5050.25, 8800.0), 0x10A1FE: (4.0, 5.0, 6.0)}
    assert SC.step('shoot', '1 {FalloutNV.esm:10A209} {FalloutNV.esm:07EA24}', src) == (
        'shoot', '1 {FalloutNV.esm:10A209} {FalloutNV.esm:07EA24} -68198.5 5050.2 8800.0')
    assert SC.step('walk', '{FalloutNV.esm:10A1FE}', src) == ('walk', '{FalloutNV.esm:10A1FE} 4.0 5.0 6.0')
    assert SC.step('walk', '{FalloutNV.esm:10A1FD}', src) == ('walk', '{FalloutNV.esm:10A1FD}')
    assert SC.step('look', '{FalloutNV.esm:10A1FE}', src) == ('look', '{FalloutNV.esm:10A1FE} 4.0 5.0 6.0')
    assert 0x10A1FE in SC.targets(C.parse('case c\nlook {FalloutNV.esm:10A1FE}\nend\n', {}))


def test_each_case_saves_its_checkpoint_and_from_loads_the_one_before():
    """With values every case ends saving Fallout 4's checkpoint name; a run from a later case loads the save
    of the case before it first."""
    cases = C.parse('case a\nwait 1\nend\ncase b\nwait 2\nend\n', {})
    out = SC.convert(cases[1:], SRC, 'falloutnv', {'SEX': 'male'}, C.start_save(cases, 'b', {'SEX': 'male'}))
    assert out.splitlines() == ['case load_f3nvtest_a_male', '0 load f3nvtest_a_male', '0 wait 5', '0 ready 120',
                                'end', 'case b', '5 wait 2', '5 check save f3nvtest_b_male', 'end']
    assert C.start_save(cases, 'a', {}) == '' and 'save' not in SC.convert(cases, SRC, 'falloutnv')


def test_choosing_nothing_stays_an_alternative():
    """`|| -` keeps `-` last, so the driver passes when none is offered."""
    assert SC.step('choose', '20 many visitors || -', SRC) == ('choose', '20 {FalloutNV.esm:105159},-')


def test_choosing_leave_is_the_goodbye_topic():
    """Fallout 4's `[Leave]` row is the original's GOODBYE: the driver's `bye`."""
    src = SC.Source('Fallout3.esm', {}, [], {}, {})
    assert SC.step('choose', '60 [Leave]', src) == ('bye', '60')


def test_wrapping_steps_keep_their_inner_step_or_skip_whole():
    """`unless` converts its condition and step; a wrapped step only Fallout 4 has skips the whole line."""
    out = steps()
    assert out[11] == '14 unless GetStage {FalloutNV.esm:104C0C} >= 10 | talk 60 {FalloutNV.esm:104C80}'
    assert out[12] == '15 skip check choose nothing like this'
    assert out[13:] == ['16 bye 30', '17 skip sweep 3', 'end']


def test_generated_route_steps_drop_their_note_and_read_the_source():
    """A route's `check <step> | note` loses the note; `choose A || B || -` picks any; `coc`/`cow` keep the
    bare EditorID; our objective mirror globals become the source's objective conditions."""
    assert SC.step('check', 'choose 20 Goodbye. || many visitors || - | VCG01 stage 5: talk 1', SRC) == (
        'check', 'choose 20 {FalloutNV.esm:15EBF1},{FalloutNV.esm:105159},-')
    assert SC.step('run', 'coc FNV_VCG01', SRC) == ('run', 'coc VCG01')
    assert SC.step('run', 'setstage FNV_VCG01 5', SRC) == ('run', 'setstage {FalloutNV.esm:104C0C} 5')
    assert SC.step('run', 'setpqv FNV_VCG01 bTalked 1', SRC) == ('run', 'set VCG01.bTalked to 1')
    assert SC.step('run', 'set TES4QVar_VCG01_bTalked to 1', SRC) == ('skip', 'run set TES4QVar_VCG01_bTalked to 1')
    assert SC.step('answer', '60 "OK"', SRC) == ('answer', '60 0')
    clicking = SC.Source(SRC.plugin, SRC.ids, SRC.prompts, SRC.buttons, clicks=True)
    assert SC.step('answer', "I'm not ready yet.", clicking) == ('click', "30 1001 I'm not ready yet.")
    assert SC.step('answer', '"Up yours!"', clicking) == ('click', '30 1001 "Up yours!"')
    assert SC.button_key(' "Up Yours!" ') == 'up yours!'
    assert SC.step('unless', 'GetGlobalValue TES4ObjShown_VCG01_18 == 1 | wait 2', SRC) == (
        'unless', 'GetObjectiveDisplayed {FalloutNV.esm:104C0C} 18 == 1 | wait 2')


def test_wrapped_shoot_walk_and_look_steps_are_targets_too():
    """A route's `unless … | check walk …` and a `check shoot …` still name their ref for its position."""
    case = SimpleNamespace(steps=[(1, 'unless', 'GetStageDone FNV_Q 5 == 1 | check walk 30 {X.esm:000010} | n'),
                                  (2, 'check', 'shoot 1 {X.esm:000020} {X.esm:000030} | n'),
                                  (3, 'check', 'until 10 {X.esm:000040}.IsInCombat == 1 | n')])
    assert SC.targets([case]) == {0x10, 0x20}


def test_our_karma_global_reads_and_sets_the_sources_karma():
    """TES4Karma is the source player's Karma actor value, read and set."""
    assert SC.step('run', 'set TES4Karma to 0', SRC) == ('run', 'player.SetAV Karma 0')
    assert SC.step('check', 'until 10 GetGlobalValue TES4Karma == -5 | the theft', SRC) == (
        'check', 'until 10 player.GetAV 23 == -5')


def test_actor_values_in_conditions_are_the_sources_indexes():
    """A condition's GetAV name is the source index; FO4's renames read theirs; console lines keep names."""
    assert SC.step('check', 'expect player.GetAV CarryWeight == 200 | carry', SRC) == (
        'check', 'expect player.GetAV 13 == 200')
    assert SC.step('until', '10 player.GetAV Rads > 5', SRC) == ('until', '10 player.GetAV 54 > 5')
    assert SC.step('expect', 'player.GetAV DamageResist == 0', SRC) == ('expect', 'player.GetAV 76 == 0')
    assert SC.step('run', 'player.forceav strength 5', SRC) == ('run', 'player.forceav strength 5')


def test_a_helper_plugin_skill_is_the_sources_own():
    """Our TES4Science is the source's Science: its index read, its name set."""
    science = SC.AV_CODES['science']
    assert SC.step('until', '10 player.GetAV TES4Science == 21', SRC) == ('until', f'10 player.GetAV {science} == 21')
    assert SC.step('run', 'player.setav TES4Science 20', SRC) == ('run', 'player.setav Science 20')


def test_a_bare_global_in_a_condition_is_the_sources_form():
    """`GetGlobalValue TimeScale` reads the source's global by its form; an unknown name stays as written."""
    src = SC.Source('Fallout3.esm', {'timescale': 0x3A}, [], {})
    assert SC.step('expect', 'GetGlobalValue TimeScale == 30', src) == (
        'expect', 'GetGlobalValue {Fallout3.esm:00003A} == 30')
    assert SC.step('expect', 'GetGlobalValue TES4Other == 1', src) == ('expect', 'GetGlobalValue TES4Other == 1')


def test_settle_is_a_plain_wait_in_the_source_game():
    """`settle` is a plain wait in the source driver (it has no box step)."""
    assert SC.step('settle', '60', SRC) == ('wait', '60')


def test_talking_is_a_plain_wait_and_a_box_check_is_skipped_in_the_source_game():
    """`talking` waits its seconds in the source game; `box` is skipped."""
    assert SC.step('talking', '120 {FalloutNV.esm:104C6D} <= 18', SRC) == ('wait', '120')
    assert SC.step('box', '20 Paint Gun: 1', SRC)[0] == 'skip'


def test_detection_is_the_toggle_where_it_changes_and_ends_on():
    """`detection off` alone toggles off, then back on at the case's end; off and on make two toggles, no more."""
    alone, pair = [(3, 'detection', 'off'), (4, 'wait', '1')], [(3, 'detection', 'off'), (4, 'detection', 'on')]
    assert SC.toggled(alone) == [(3, 'run', 'tdetect'), (4, 'wait', '1'), (4, 'run', 'tdetect')]
    assert SC.toggled(pair) == [(3, 'run', 'tdetect'), (4, 'run', 'tdetect')]
    assert SC.toggled([]) == []
