"""The converted-worldspace rename table.

See: docs/commentary/script_convert.md#worldspace-property-rename
"""

from core.worldspace_names import converted_worldspace_edid, renames_for, source_worldspace_edid


def test_tamriel_renamed_for_every_plugin():
    """Oblivion's Tamriel becomes TES4Tamriel whatever the chain."""
    assert converted_worldspace_edid('Tamriel', renames_for([])) == \
        'TES4Tamriel'


def test_arktwend_gets_its_own_worldspace_name():
    """Arktwend's WrldMorrowind becomes WrldArktwend, and reverses back."""
    table = renames_for(['export/Arktwend_English.esm'])
    assert converted_worldspace_edid('WrldMorrowind', table) == 'WrldArktwend'
    assert source_worldspace_edid('WrldArktwend', table) == 'wrldmorrowind'


def test_morrowind_keeps_wrldmorrowind():
    """Neither Morrowind mode nor a Morrowind dependent renames it."""
    for chain in (['Morrowind.esm'], ['Morrowind_ob.esm', 'Oblivion.esm'],
                  ['TR_Mainland.esm', 'Morrowind.esm', 'Tribunal.esm']):
        assert converted_worldspace_edid('WrldMorrowind',
                                         renames_for(chain)) == 'WrldMorrowind'


def test_a_dependent_of_arktwend_inherits_the_rename():
    """A plugin with Arktwend as a master sees the renamed worldspace."""
    table = renames_for(['ArktwendPatch.esp', 'Arktwend_English.esm'])
    assert converted_worldspace_edid('WrldMorrowind', table) == 'WrldArktwend'
