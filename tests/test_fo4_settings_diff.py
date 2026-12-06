"""fo4_settings_diff: the original's settings against Fallout4.esm's and ours."""
from tools.validate.fo4_settings_diff import compare, report


def test_each_setting_is_fo4s_ours_carried_differing_or_the_exe_default():
    """FO4's differing value wins unless ours sets it; a setting Fallout4.esm lacks is the exe default."""
    source = {'fa': ('fA', 1.0), 'fb': ('fB', 2.0), 'fc': ('fC', 3.0), 'fd': ('fD', 4.0), 'fe': ('fE', 5.0)}
    fo4 = {'fa': ('fA', 1.00001), 'fb': ('fB', 20.0), 'fc': ('fC', 30.0), 'fd': ('fD', 40.0)}
    ours = {'fc': ('fC', 3.0), 'fd': ('fD', 9.0)}
    rows = compare(source, fo4, ours)
    assert [row[0] for row in rows] == ['same', 'FO4 wins', 'ours carries', 'ours differs', 'exe default']
    lines = report(rows)
    assert '| FO4 wins | fB | 2 | 20 | — |' in lines and '| exe default | fE | 5 | — | — |' in lines
    assert not any('| fA |' in line or '| fC |' in line for line in lines)
