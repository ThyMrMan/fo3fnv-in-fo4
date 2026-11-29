"""A DLC or mod build deletes the game's plugins an older deploy copied into its folder when the game's own folder
holds them; it leaves them where they are the only copy, and never touches the game's folder.

See: docs/fork/fo4_pipeline.md#game-plugin-copies
"""

from fo4_import.spike.build_finish import GAME_PLUGINS, drop_game_copies


def test_a_dlc_folder_loses_the_game_plugins_the_games_folder_holds(tmp_path):
    """Lonesome Road's stale FalloutHelpers.esl and CleanroomUI.esl go; FalloutNV's stay."""
    game, dlc = tmp_path / 'F3NV - Fallout New Vegas', tmp_path / 'F3NV - Lonesome Road'
    for folder in (game, dlc):
        folder.mkdir()
        for name in GAME_PLUGINS:
            (folder / name).write_bytes(b'x')
    (game / 'FalloutNV.esm').write_bytes(b'x')
    gone = drop_game_copies(dlc, [game / 'FalloutNV.esm'])
    assert sorted(p.name for p in gone) == sorted(GAME_PLUGINS)
    assert not any((dlc / name).exists() for name in GAME_PLUGINS)
    assert all((game / name).is_file() for name in GAME_PLUGINS)


def test_a_copy_stays_when_it_is_the_only_one_or_shares_the_games_folder(tmp_path):
    """No copy beside the game's plugin: the DLC's stays. A DLC built in the game's own folder deletes nothing."""
    game, dlc = tmp_path / 'game', tmp_path / 'dlc'
    game.mkdir()
    dlc.mkdir()
    (dlc / GAME_PLUGINS[0]).write_bytes(b'x')
    assert drop_game_copies(dlc, [game / 'FalloutNV.esm']) == []
    (game / GAME_PLUGINS[0]).write_bytes(b'x')
    assert drop_game_copies(game, [game / 'FalloutNV.esm']) == []
    assert (dlc / GAME_PLUGINS[0]).is_file() and (game / GAME_PLUGINS[0]).is_file()
