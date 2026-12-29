"""The tag FO3/FNV write before a dialogue option, from its line's KNAM: `[Speech 50]`, `[Cherchez La Femme]`.

The engine tags a line whose INFO names an actor value or perk (KNAM) with that form's name. A Speech challenge
adds its live chance; any other line adds the int value of its first GetActorValue condition, whatever the
operator. Fallout 3 shows the name alone. The build bakes the tag; the dialogue menu DLL rewrites a numbered one
live from its check row (FNV's `[Speech 30/50]` on a fail), and a challenge's `[Speech]` as `[Speech, 40%]` from its
chance row (speech_checks.check_rows).

See: docs/reference/fallout_dialogue_checks.md#the-tag-both-games
"""

from dataclasses import dataclass

from fo4_import.pipeline.export_index import export_records, source_game
from fo4_import.spike import conditions as C
from record_convert.dialogue.speech_chance_falloutnv import is_challenge

#: The export's INFO KNAM key; the record types it names.
KNAM, NAMED = 'KNAM.ActorValuePerk', ('AVIF', 'PERK')
#: FNV's GetActorValue.
ACTOR_VALUE = 'GetActorValue'


@dataclass(frozen=True)
class Tag:
    """A line's tag: its KNAM form's `name`, `check` (FNV actor value index, number) from its first GetActorValue
    condition, whether it is a Speech `challenge`, and whether the game shows the number (`numbered`, FNV)."""

    name: str
    check: 'tuple | None' = None
    challenge: bool = False
    numbered: bool = False


def first_check(rec: dict) -> 'tuple | None':
    """(actor value index, int value) of FNV line `rec`'s first GetActorValue condition; None without one or when
    it compares with a global."""
    cond = next((c for c in map(C.parse, C.raws(rec)) if c['func'] == ACTOR_VALUE), None)
    if cond is None or cond['op_flags'] & C.USE_GLOBAL:
        return None
    return cond['p1'], int(cond['value'])


class Tags:
    """The tags of a game's lines: `names` {KNAM FormID: name}; `numbered` (FNV) shows a check's number."""

    def __init__(self, names: dict, numbered: bool):
        """Tags by KNAM name; numbered ones for FNV."""
        self.names, self.numbered = names, numbered

    @classmethod
    def of_export(cls, export_dir) -> 'Tags':
        """The tags of `export_dir`'s game, by its and its masters' names."""
        names = {r['FormID'].upper(): r['FULL'] for sig in NAMED for r in export_records(export_dir, sig)
                 if r.get('FULL')}
        return cls(names, source_game(export_dir) == 'fnv')

    def of(self, rec: dict) -> 'Tag | None':
        """FNV line `rec`'s tag; None when its KNAM names nothing."""
        name = self.names.get((rec.get(KNAM) or '').upper())
        if not name:
            return None
        if is_challenge(rec):
            return Tag(name, challenge=True)
        return Tag(name, first_check(rec), numbered=self.numbered)


def shown(tag: 'Tag | None') -> 'tuple | None':
    """The check `tag` shows a number for (the menu DLL's row), else None."""
    return tag.check if tag and tag.numbered else None


def tagged(text: str, tag: 'Tag | None') -> str:
    """Prompt `text` led by `tag`, if any."""
    if tag is None:
        return text
    check = shown(tag)
    return f'[{tag.name}{f" {check[1]}" if check else ""}] {text}'
