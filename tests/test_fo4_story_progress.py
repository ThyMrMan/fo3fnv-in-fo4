"""fo4_story_progress: each route block's outcome from the case file and the run log."""
from tools.live.fo4_story_progress import progress, report, world_events

CASE = """case MQ01
# start route talk: info 00000001
unless GetQuestRunning FNV_MQ01 == 1 | check talk 30 {Fallout3.esm:00000002} | FNV_MQ01 start: talk 1 with A
unless GetQuestRunning FNV_MQ01 == 1 | run startquest FNV_MQ01
# stage 10 route gap: no route
unless GetStageDone FNV_MQ01 10 == 1 | run setstage FNV_MQ01 10
# stage 20 route talk: info 00000003
# stage 20 else talk: info 00000004
unless GetStageDone FNV_MQ01 20 == 1 | check talk 30 {Fallout3.esm:00000002} | FNV_MQ01 stage 20: talk 1 with A
unless GetStageDone FNV_MQ01 20 == 1 | run setstage FNV_MQ01 20
# stage 30 route trigger: object script S
unless GetStageDone FNV_MQ01 30 == 1 | run setstage FNV_MQ01 30
end
"""

LOG = """    . unless GetQuestRunning FNV_MQ01 == 1 | check talk 30 {Fallout3.esm:00000002} | FNV_MQ01 start: talk 1 with A
    . unless GetQuestRunning FNV_MQ01 == 1 | run startquest FNV_MQ01
    setstage FNV_MQ01 10 -> ''
    . unless GetStageDone FNV_MQ01 10 == 1 | run setstage FNV_MQ01 10
    CHECK FAILED FNV_MQ01 stage 20: talk 1 with A: no option "Hi" in []
    . unless GetStageDone FNV_MQ01 20 == 1 | check talk 30 {Fallout3.esm:00000002} | FNV_MQ01 stage 20: talk 1 with A
    setstage FNV_MQ01 20 -> ''
    . unless GetStageDone FNV_MQ01 20 == 1 | run setstage FNV_MQ01 20
"""


def test_blocks_are_played_forced_gap_or_not_run_and_the_first_forced_is_named(tmp_path):
    """A held start is played, a set gap is gap, a set talk is forced with its failure, an unreached one not run."""
    case = tmp_path / 'q_MQ01.f4test'
    case.write_text(CASE, encoding='utf-8')
    rows, first, failed = progress([case], LOG.splitlines())
    assert rows == [('FNV_MQ01 start', 'talk', 'played'), ('FNV_MQ01 stage 10', 'gap', 'gap'),
                    ('FNV_MQ01 stage 20', 'talk', 'forced'), ('FNV_MQ01 stage 30', 'trigger', 'not run')]
    assert first == 'FNV_MQ01 stage 20'
    assert failed == {'FNV_MQ01 stage 20': ['talk 1 with A: no option "Hi" in []']}
    lines = report(rows, first, failed)
    assert '| FNV_MQ01 | 1 | 1 | 1 | 1 |' in lines
    assert '- **FNV_MQ01 stage 20** (talk): talk 1 with A: no option "Hi" in []' in lines


def test_world_events_list_unexpected_boxes_and_talks_a_fight_was_near():
    """Each unexpected box is counted once by its text; a failure naming a fight marks its stage."""
    log = ['    unexpected box accepted: A riverboat has docked.'] * 2 + ['    unexpected box accepted: Distress call']
    failed = {'FNV_DC stage 11': ['talk 1 with H: no dialogue menu from 1: timed out; in combat: 1, player'],
              'FNV_DC stage 12': ['the route: still 0']}
    assert world_events(log, failed)[3:] == ['- 2x box: A riverboat has docked.', '- 1x box: Distress call',
                                             '- a fight near the talk: **FNV_DC stage 11**']
