"""The character data file TESRuntime's leveling rules read.

See: docs/commentary/record_convert_character_data.md#the-character-data-file
"""

from fo3fnv_export.plugin_reader import Record, Subrecord
from fo3fnv_export.record_types.actors import export_SKIL

#: SkillAthletics (Oblivion.esm SKIL 0000003E), INDX and DATA verbatim.
ATHLETICS_INDX = bytes.fromhex('0d000000')
ATHLETICS_DATA = bytes.fromhex('0d00000004000000000000008fc2f53c0ad7233d')


def test_the_exporter_reads_every_skil_field_at_its_offset():
    """INDX is the skill; DATA is action, attribute, specialization, two use values."""
    rec = Record(type='SKIL', data_size=0, flags=0, form_id=0x3E,
                 subrecords=[Subrecord('INDX', ATHLETICS_INDX),
                             Subrecord('DATA', ATHLETICS_DATA)])
    lines = dict(line.split('=', 1) for line in export_SKIL(rec))
    assert lines['INDX.Skill'] == '13'
    assert lines['DATA.Action'] == '13'
    assert lines['DATA.Attribute'] == '4'
    assert lines['DATA.Specialization'] == '0'
    assert round(float(lines['DATA.UseValue1']), 6) == 0.03
    assert round(float(lines['DATA.UseValue2']), 6) == 0.04
