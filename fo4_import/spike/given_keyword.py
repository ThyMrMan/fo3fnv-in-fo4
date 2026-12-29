"""The keyword on an actor running a script's package, and the conditions it lets that package skip.

An actor may list a package a script also gives it. Its conditions count when the actor's own list is picked from,
not when the script gives it. Every script-package alias puts this keyword on its actors, so the copy's conditions
pass for an actor that has it.

See: docs/fork/fo4_pipeline.md#script-package-done
"""

from fo4_import.spike.conditions import FO4
from fo4_import.spike.records import pack_ctda, pack_kywd
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_subrecord

#: derive_formid site and key of the keyword, the game's own for every plugin on it.
SITE, KEYWORD = 'FNV script packages', 'F3NV_GivenPackage'
#: The CTDA flag joining a condition to the next by OR, and FO4's HasKeyword.
OR, HAS_KEYWORD = 0x01, FO4.index('HasKeyword')


def given_keyword(writer) -> int:
    """The keyword's FormID, its master's in a plugin on the game."""
    return writer.derive_formid(SITE, KEYWORD)


def write_given_keyword(writer) -> int:
    """Write the keyword unless a master holds it; its FormID."""
    keyword = given_keyword(writer)
    if keyword >> 24 == writer.own_index:
        writer.add_record('KYWD', pack_kywd(keyword, KEYWORD, 0))
    return keyword


def start_anyway(writer, conditions: bytes) -> bytes:
    """Packed `conditions`, each block joined by OR also passing for an actor with the keyword."""
    given, out, opens = pack_ctda(OR, 1.0, HAS_KEYWORD, given_keyword(writer)), b'', True
    for tag, data in subrecords(conditions):
        if tag == b'CTDA':
            out, opens = out + (given if opens else b''), not data[0] & OR
        out += pack_subrecord(tag.decode(), data)
    return out
