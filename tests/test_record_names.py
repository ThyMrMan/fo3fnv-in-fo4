"""Converted script names of records without one of their own (script_convert.record_names): add-ons never share one."""
import pytest

from fo4_import.spike import say_topics, script as spike_script
from script_convert import package_fragments, record_names, target
from script_convert.constants import PAPYRUS_MAX_SCRIPT_NAME
from script_convert.record_names import record_script

TIF = 'FALLOUT3_TIF__'
LOOKOUT, PITT = ('Fallout3.esm', 'PointLookout.esm'), ('Fallout3.esm', 'ThePitt.esm')


def test_two_add_ons_lines_with_one_formid_get_their_own_scripts():
    """01009B42 is Plik's line in Point Lookout and another in The Pitt: both shipped FALLOUT3_TIF__01009B42."""
    assert record_script(TIF, '01009b42', LOOKOUT) == 'FALLOUT3_TIF__009B42_PointLookout'
    assert record_script(TIF, '01009B42', PITT) == 'FALLOUT3_TIF__009B42_ThePitt'


def test_the_base_games_records_keep_their_name_in_an_add_on():
    """An add-on that changes a Fallout 3 line replaces its script, whichever master number Fallout3.esm has."""
    assert record_script(TIF, '00024140', LOOKOUT) == record_script(TIF, '00024140', ('Fallout3.esm',))
    assert record_script(TIF, '01024140', ('Other.esm', 'Fallout3.esm', 'Mod.esp')) == 'FALLOUT3_TIF__00024140'


def test_a_mod_on_an_add_on_names_that_add_ons_record_as_it_does():
    """Point Lookout's line is 02009B42 to a mod listing it as master 2; a byte past the list is the mod's own."""
    mod = ('Fallout3.esm', 'ThePitt.esm', 'PointLookout.esm', 'Mod.esp')
    assert record_script(TIF, '02009B42', mod) == record_script(TIF, '01009B42', LOOKOUT)
    assert record_script(TIF, '05009B42', mod) == 'FALLOUT3_TIF__009B42_Mod'


def test_no_plugins_is_skyrims_name():
    """Skyrim's records keep the FormID."""
    assert record_script('TES4_TIF__', '01F8E968', ()) == 'TES4_TIF__01F8E968'


@pytest.mark.parametrize('kind', ['TIF__', 'PF__', 'TM__', 'PM__', 'PK__'])
def test_a_long_plugin_name_fits_papyrus_and_stays_its_own(kind):
    """Papyrus takes 38 characters; two long names that differ past the cut keep apart."""
    names = [record_script('FALLOUTNV_' + kind, '01000801', ('FalloutNV.esm', f'A Really Long Quest Mod Name {n}.esp'))
             for n in (1, 2)]
    assert len(set(names)) == 2 and all(len(n) <= PAPYRUS_MAX_SCRIPT_NAME and n.isidentifier() for n in names)


def test_the_converter_and_the_build_name_one_record_alike(tmp_path, monkeypatch):
    """The .psc the script stage writes is the one the FO4 build looks for."""
    export = tmp_path / 'PointLookout.esm'
    export.mkdir()
    (export / '_HEADER.txt').write_text('Master[0]=Fallout3.esm\n', encoding='utf-8')
    monkeypatch.setenv(record_names.PLUGINS_ENV, '')
    monkeypatch.setenv(target.TARGET_ENV, target.FALLOUT4)
    monkeypatch.setattr(package_fragments, 'script_prefix', lambda suffix: 'FALLOUT3' + suffix)
    monkeypatch.setitem(spike_script._PREFIX, 'run', '')
    monkeypatch.setitem(spike_script._PLUGINS, 'run', ())
    record_names.set_plugins(record_names.plugins_of(export))
    spike_script.use_prefix(export)
    built = spike_script.record_name(spike_script.PACKAGE, '0100e16c')
    assert package_fragments.package_fragment_name('0100E16C') == built == 'FALLOUT3_PF__00E16C_PointLookout'


def test_a_quests_variables_name_its_converted_script(tmp_path, monkeypatch):
    """GetQuestVariable finds the quest's script under the game's prefix, by its variable's converted name."""
    records = {'SCPT': [{'FormID': '00001000', 'EditorID': 'MS03Script', 'Variable[0].Index': '1',
                         'Variable[0].Name': 'foodCount'}],
               'QUST': [{'FormID': '00002000', 'SCRI': '00001000'}]}
    monkeypatch.setattr(say_topics, 'export_records', lambda folder, sig: records.get(sig, []))
    monkeypatch.setitem(spike_script._PREFIX, 'run', '')
    spike_script.use_prefix(tmp_path / 'Fallout3.esm')
    name, variables = say_topics.script_vars(tmp_path)[0x2000]
    assert name == spike_script.prefix() + 'MS03Script' and variables[1].lower().startswith('foodcount')
