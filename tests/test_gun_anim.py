"""FO3/FNV gun clips: the reload letters."""
from asset_convert.havok.gun_vocabulary_falloutnv import RELOAD_LETTERS


def test_reload_enum_order_is_xedits():
    """RELOAD_LETTERS follows wbReloadAnimEnum: A-S then W X Y Z."""
    assert RELOAD_LETTERS[0] == 'a' and RELOAD_LETTERS[18] == 's'
    assert RELOAD_LETTERS[19:] == 'wxyz'
