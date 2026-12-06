"""The original-against-ours diff on small runs in the shared format."""
from tools.validate import source_diff as D

Q, DOC, P1, P2 = 'FalloutNV.esm:104C1C', 'FalloutNV.esm:104C0F', 'FalloutNV.esm:105BD1', 'FalloutNV.esm:105BD2'
ORIGINAL_HEADER = {'k': 'header', 'game': 'falloutnv', 'names': {Q: 'VCG01'}}
OURS_HEADER = {'k': 'header', 'game': 'fallout4', 'names': {}}


def original(stage_list, infos, extra_pkg=()):
    """An original run: a first sample, then stages, lines, and Doc's packages and places."""
    events = [{'t': 0, 'k': 'stage', 'quest': Q, 'stage': 0}, {'t': 0, 'k': 'stage', 'quest': 'X.esm:000001', 'stage': 5}]
    events += [{'t': 10 + i, 'k': 'stage', 'quest': Q, 'stage': s} for i, s in enumerate(stage_list)]
    events += [{'t': 20 + i, 'k': 'line', 'info': info, 'speaker': DOC, 'phase': 'begin'} for i, info in enumerate(infos)]
    events += [{'t': 30, 'k': 'pkg', 'ref': DOC, 'package': P1}, {'t': 31, 'k': 'pos', 'ref': DOC, 'x': 0, 'y': 0, 'z': 0},
               {'t': 32, 'k': 'pkg', 'ref': DOC, 'package': P2}]
    events += [{'t': 33, 'k': 'pkg', 'ref': DOC, 'package': p} for p in extra_pkg]
    return ORIGINAL_HEADER, events


def ours(stage_list, infos, at='at 0,0,0'):
    """Our trace: stages set (and one asked but not set), lines, and Doc's nearby samples."""
    events = [{'t': i, 'k': 'stage', 'quest': Q, 'asked': s, 'set': 'true', 'stage': s} for i, s in enumerate(stage_list)]
    events.append({'t': 9, 'k': 'stage', 'quest': Q, 'asked': 99, 'set': 'false', 'stage': 99})
    events += [{'t': 20 + i, 'k': 'line', 'info': info, 'speaker': DOC, 'phase': 'begin'} for i, info in enumerate(infos)]
    events += [{'t': 30, 'k': 'nearby', 'fields': ['0016B740', DOC, P1, 'state 0', 'target None', at]},
               {'t': 31, 'k': 'nearby', 'fields': ['0016B740', DOC, P2, 'state 0', 'target None', 'at 5,5,5']}]
    return OURS_HEADER, events


def test_the_same_route_has_no_differences():
    """Equal stages, lines and packages, and spots within the units: nothing reported."""
    text = D.compare([original([10, 20], ['A.esm:000001'])], [ours([10, 20], ['A.esm:000001'])], set(), 256)
    assert 'No differences.' in text


def test_missing_extra_and_moved_items_are_listed_by_stream():
    """A stage ours skipped, a line only ours spoke, two lines swapped, and a spot far off."""
    text = D.compare([original([10, 20, 30], ['A.esm:000001', 'A.esm:000002'])],
                     [ours([10, 30], ['A.esm:000002', 'A.esm:000001', 'A.esm:000003'], at='at 900,0,0')], set(), 256)
    assert '## stages FalloutNV.esm:104C1C (VCG01)\n- missing: 20\n' in text
    assert '- extra: A.esm:000003' in text and '- moved: A.esm:00000' in text
    assert 'ended FalloutNV.esm:105BD1 at (0, 0, 0), ours at (900.0, 0.0, 0.0): 900 units' in text
    assert 'X.esm:000001' not in text


def test_a_stream_only_one_run_has_is_one_line():
    """A speaker only ours has is summed up, not listed line by line."""
    mine = ours([10], ['A.esm:000001'])
    mine[1].append({'t': 25, 'k': 'line', 'info': 'A.esm:000009', 'speaker': 'A.esm:000777', 'phase': 'begin'})
    text = D.compare([original([10], ['A.esm:000001'])], [mine], set(), 256)
    assert '- lines A.esm:000777: only ours, 1 items' in text and 'A.esm:000009' not in text


def test_what_repeats_disagree_on_is_noise():
    """A package only one original repeat ran is not reported."""
    runs = [original([10], [], extra_pkg=[P1]), original([10], [])]
    text = D.compare(runs, [ours([10], [])], set(), 256)
    assert 'packages' not in text


def test_done_lines_give_every_stage_set_once():
    """An original's `done` lines are its stages, each once, even a stage set twice in one sample."""
    events = [{'t': 0, 'k': 'stage', 'quest': Q, 'stage': 0}, {'t': 5, 'k': 'done', 'quest': Q, 'stage': 10},
              {'t': 5, 'k': 'done', 'quest': Q, 'stage': 15}, {'t': 6, 'k': 'stage', 'quest': Q, 'stage': 15},
              {'t': 7, 'k': 'done', 'quest': Q, 'stage': 10}]
    assert [s for _, _, s in D.stages(events, False)] == [10, 15]


def test_a_quest_limits_both_runs_to_its_span():
    """Only events between the named quest's first and last stage count."""
    events = original([10, 20], ['A.esm:000001'])[1]
    assert [e['t'] for e in D.window(events, {Q}, False)] == [10, 11]
    assert D.window(events, set(), False) == events


def test_stages_set_in_one_sample_follow_ours():
    """Stages the original set in one sample are in no order of their own: ours decides it."""
    run = original([75, 76, 79], [])
    for e in run[1]:
        e['t'] = 10 if e.get('stage') in (75, 76, 79) else e['t']
    text = D.compare([run], [ours([79, 76, 75], [])], {Q}, 256)
    assert 'stages' not in text


def test_packages_at_the_edges_of_the_span_count():
    """The package running as the span opens and the one just after it closes."""
    rows = [(1, DOC, P1, None), (2, DOC, None, (0, 0, 0)), (5, DOC, None, (1, 1, 1)), (9, DOC, P2, None),
            (12, DOC, None, (2, 2, 2))]
    assert [r[0] for r in D.clip(rows, (4, 8))] == [1, 5, 9]


def test_a_speakers_line_samples_its_package_in_time_order():
    """Our line's package is a sample of the speaker, placed by time among the nearby samples."""
    events = [{'t': 31, 'k': 'nearby', 'fields': ['0016B740', DOC, P2, 'state 0', 'target None', 'at 5,5,5']},
              {'t': 20, 'k': 'line', 'speaker': DOC, 'info': 'A.esm:000001', 'phase': 'begin', 'package': P1},
              {'t': 22, 'k': 'line', 'speaker': DOC, 'info': 'A.esm:000001', 'phase': 'end', 'package': 'package none'},
              {'t': 25, 'k': 'package', 'fields': [DOC, 'FALLOUTNV_PF__00105BD2.Fragment_0', P2]}]
    assert [(t, p) for t, _, p, _ in D.samples(events, True)] == [(20, P1), (25, P2), (31, P2)]


def test_fights_compare_hits_on_shared_targets_kills_and_deaths_over_runs():
    """Hits count only on targets ours records; each count is a range over runs; ours adds swings and HitFrames."""
    guard, roach, other = 'A.esm:000001', 'A.esm:000002', 'A.esm:000003'
    theirs = [[{'t': 1000, 'k': 'ev', 'event': 'onhit', 'ref': guard, 'other': roach},
               {'t': 1500, 'k': 'ev', 'event': 'onhit', 'ref': roach, 'other': guard},
               {'t': 3000, 'k': 'ev', 'event': 'ondeath', 'ref': roach, 'other': guard}],
              [{'t': 2000, 'k': 'ev', 'event': 'ondeath', 'ref': roach, 'other': guard}]]
    mine = [{'t': 0, 'k': 'hit', 'fields': [guard, roach, 'bite', '1/40']},
            {'t': 0, 'k': 'hit', 'fields': [guard, other, 'bite', '1/40']},
            {'t': 100, 'k': 'anim', 'fields': [guard, 'attackStop']},
            {'t': 200, 'k': 'anim', 'fields': [guard, 'weaponFire']},
            {'t': 9000, 'k': 'death', 'fields': [roach, guard]}]
    text = '\n'.join(D.combat(theirs, [mine], {guard: 'Kendall'}))
    assert '| A.esm:000001 (Kendall) | 0 / 0 | 0–1 / 2 | 1 / 1 | 0 / 1 | 0 / 0 | 0 / 1 | - / - |' in text
    assert '| A.esm:000002 | 0–1 / 1 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0–2 / 9 |' in text


def test_the_first_sample_is_known_after_the_window():
    """A stage done after the first sample still counts once the window has cut the first sample off."""
    events = [{'t': 0, 'k': 'stage', 'quest': Q, 'stage': 0}, {'t': 5, 'k': 'done', 'quest': Q, 'stage': 0},
              {'t': 6, 'k': 'stage', 'quest': Q, 'stage': 1}, {'t': 6, 'k': 'done', 'quest': Q, 'stage': 1}]
    kept = D.window(events, {Q}, False)
    assert [s for _, _, s in D.stages(kept, False, D.snapshot(events))] == [0, 1]
