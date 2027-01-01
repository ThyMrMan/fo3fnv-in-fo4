"""FNV notes and books as FO4 readables."""
from pathlib import Path
from types import SimpleNamespace

from fo4_import.spike.challenges import FO4_STATS
from fo4_import.spike.readables import Readables

BOOK = Path(__file__).resolve().parents[1] / 'script_convert/static_scripts/fallout4/F3NV_SkillBook.psc'


def test_an_image_note_authored_without_an_image_reads_blank():
    """An image note with no XNAM gets an empty page instead of a texture copy."""
    readables = SimpleNamespace(builder=None)
    assert Readables._image(readables, {'XNAM': ''}) == ''
    assert Readables._image(readables, {}) == ''


def test_comprehension_is_a_skill_book_bonus_perk_on_its_own_fo4_perk():
    """An Adjust Book Skill Points (11) Add Value perk effect is a bonus; other entry points are not."""
    comprehension = {'FormID': '00031DE1', 'EffectCount': '1', 'Effect[0].EntryPoint': '11',
                     'Effect[0].Function': '2', 'Effect[0].Value': '0000803f'}
    other = {**comprehension, 'FormID': '00031DE0', 'Effect[0].EntryPoint': '56'}
    readables = Readables.__new__(Readables)
    readables.bonuses = None
    readables.builder = SimpleNamespace(perks=SimpleNamespace(records=[comprehension, other],
                                                              first={0x31DE1: 0x0A031DE1, 0x31DE0: 0x0A031DE0}))
    assert readables.book_bonuses() == ([0x0A031DE1], [1.0])


def test_a_skill_book_is_refused_in_combat_before_anything_is_gained_or_used_up():
    """FO3 (0x73cea0) and FNV (0x515040): the message, then out, with the copy kept."""
    read = BOOK.read_text(encoding='utf-8').split('Event OnRead()')[1].split('EndEvent')[0]
    refused, rest = read.split('    Return\n')
    assert 'If player.IsInCombat()' in refused and '"You cannot read a book during combat!"' in refused
    assert not any(step in refused for step in ('ModValue', 'RemoveItem', 'Delete', 'IncrementStat'))
    assert 'Skill.GetName() + " increased by " + (gained as Int)' in rest and 'RemoveItem' in rest


def test_a_skill_book_raises_the_stat_the_books_read_challenge_counts():
    """The script's stat is the challenges' stand-in for Books Read."""
    (stat,) = FO4_STATS['Books Read']
    assert f'Game.IncrementStat("{stat}")' in BOOK.read_text(encoding='utf-8')
