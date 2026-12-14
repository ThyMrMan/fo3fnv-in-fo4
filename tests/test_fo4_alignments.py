"""FO3/FNV GetIsAlignment as FO4 alignment keyword tests, or karma tests on the player.

See: docs/fork/fo4_perks.md#alignment
"""

from fo4_import.spike import alignments as A
from fo4_import.spike import conditions as C
from record_convert.character_data_falloutnv import actor_alignments
from record_convert.record_types.reputation_falloutnv import KARMA_AV

SETTINGS = {'fAlignVeryEvilMaxKarma': -750.0, 'fAlignEvilMaxKarma': -250.0, 'fAlignGoodMinKarma': 250.0,
            'fAlignVeryGoodMinKarma': 750.0}
GOOD, NEUTRAL, EVIL, VERY_GOOD, VERY_EVIL = range(5)


class _Keywords:
    """Stand-in TypeKeywords: one FormID per EditorID."""

    def __init__(self):
        """No keyword handed out yet."""
        self.ids = {}

    def keyword(self, edid: str) -> int:
        """A stable FormID for `edid`."""
        return self.ids.setdefault(edid, 0x0B200000 + len(self.ids))


def _alignments(actors: dict = None) -> A.Alignments:
    """Alignments over `actors` {FormID: alignment} and SETTINGS, reading no export."""
    out = A.Alignments(_Keywords(), None)
    out.actors, out.settings = actors or {}, SETTINGS
    return out


def _cond(p1: int, op: int = 0x00, value: float = 1.0, run_on: int = 0, or_next: bool = False) -> dict:
    """A parsed GetIsAlignment `p1` `op` `value` run on `run_on`."""
    return {'func': A.ALIGNMENT, 'op_flags': op | (C.OR_NEXT if or_next else 0), 'value': value, 'p1': p1, 'p2': 0,
            'run_on': run_on, 'ref': 0, 'global': 0}


def test_contract_killers_good_or_very_good_victim_is_an_or_of_keywords():
    """GetIsAlignment Good == 1 OR Very Good == 1 on the subject: HasKeyword of each, the OR kept."""
    al = _alignments()
    out = A.aligned([_cond(GOOD, or_next=True), _cond(VERY_GOOD)], al)
    ids = al.keywords.ids
    assert [(c['func'], c['p1'], c['value'], c['op_flags']) for c in out] == [
        ('HasKeyword', ids['FNV_AlignmentGood'], 1.0, C.OR_NEXT), ('HasKeyword', ids['FNV_AlignmentVeryGood'], 1.0, 0)]


def test_neutral_is_none_of_the_keywords_and_cannot_sit_in_an_or_group():
    """Neutral == 1: each keyword == 0, ANDed; inside an OR group it cannot convert; != 1 is any keyword, OR'd."""
    al = _alignments()
    out = A.aligned([_cond(NEUTRAL)], al)
    assert [(c['func'], c['value'], c['op_flags']) for c in out] == [('HasKeyword', 0.0, 0x00)] * 4
    assert A.aligned([_cond(NEUTRAL, or_next=True), _cond(GOOD)], al) is None
    out = A.aligned([_cond(NEUTRAL, op=0x20)], al)
    assert [c['op_flags'] for c in out] == [0x20 | C.OR_NEXT] * 3 + [0x20]


def test_a_target_test_reads_the_players_karma_band():
    """On the line's target (the player): Very Evil is karma <= -750; Good is >= 250 and < 750."""
    al = _alignments()
    (out,) = A.aligned([_cond(VERY_EVIL, run_on=1)], al)
    assert (out['func'], out['p1'], out['op_flags'], out['value']) == ('GetActorValue', KARMA_AV, 0xA0, -750.0)
    out = A.aligned([_cond(GOOD, run_on=1)], al)
    assert [(c['op_flags'], c['value']) for c in out] == [(0x60, 250.0), (0x80, 750.0)]


def test_an_actor_takes_its_alignment_keyword_and_its_templates_karma():
    """An NPC of karma 500 is good; one with Use Traits takes its template's; a neutral one has none."""
    npcs = [{'FormID': '00000001', 'ACBS.Karma': '500'}, {'FormID': '00000002', 'ACBS.Karma': '0'},
            {'FormID': '00000003', 'ACBS.Karma': '0', 'ACBS.TemplateFlags': '1', 'TPLT.Template': '00000004'},
            {'FormID': '00000004', 'ACBS.Karma': '-900'}]
    found = actor_alignments({'NPC_': npcs}, SETTINGS)
    assert found == {1: 'good', 3: 'very_evil', 4: 'very_evil'}
    al = _alignments(found)
    assert al.of(1) == [al.keywords.ids['FNV_AlignmentGood']] and al.of(2) == []
