"""Moving a doc keeps every link that points at it, and every link it holds, working."""
from tools.validate.doc_migrate import repoint

MOVES = {'docs/fork/plan.md': 'docs/plans/plan.md'}


def test_a_link_beside_the_moved_doc_follows_it():
    """A same-folder link becomes a relative path to the new folder, its anchor kept."""
    assert repoint('[p](plan.md#a) [o](other.md)', 'docs/fork/ROADMAP.md', MOVES) == (
        '[p](../plans/plan.md#a) [o](other.md)')


def test_the_moved_docs_own_links_still_reach_their_targets():
    """Links are resolved from the old folder; URLs and same-page anchors stay."""
    text = '[r](ROADMAP.md) [x](../../README.md) [s](#here) [w](https://a.b/c)'
    assert repoint(text, 'docs/fork/plan.md', MOVES) == (
        '[r](../fork/ROADMAP.md) [x](../../README.md) [s](#here) [w](https://a.b/c)')


def test_a_bare_citation_is_rewritten_in_code_and_prose():
    """A longer name that only starts the same is not the moved doc."""
    (old, new), = MOVES.items()
    assert repoint(f'{old}#a game_bridge/{old}', 'core/x.py', MOVES) == f'{new}#a game_bridge/{old}'


def test_a_link_from_the_repo_root():
    """CLAUDE.md links with `docs/...`, which is both relative and a bare citation."""
    (old, new), = MOVES.items()
    assert repoint(f'[p]({old}#a)', 'CLAUDE.md', MOVES) == f'[p]({new}#a)'
