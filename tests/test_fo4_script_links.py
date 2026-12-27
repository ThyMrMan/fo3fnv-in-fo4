"""A dependent plugin's changed master script looks its new links up itself (spike.script_links).

See: docs/fork/fo4_plugin_layout.md#changed-scripts
"""

import collections
from types import SimpleNamespace

import pytest

from fo4_import.pipeline.export_index import Layered
from fo4_import.spike import script_links as SL
from fo4_import.spike.attach import NameMap, ObjectScripts
from script_convert.symbols import form_property
from script_convert.target import FALLOUT4, TARGET_ENV
from script_convert.topic_lookup import TopicForm, topic_property

SCRIPT = 'FALLOUTNV_VNPCFollowersQuestSCRIPT'
#: The master's version.
MASTER = ('Scriptname X\nActorValue Property TES4AV_Assistance Auto Const\nQuest Property VMS18 Auto Const\n'
          'Int Property bDone Auto Conditional\n')
#: The mod's: Ammo5mmRobot and topic Hello added, the actor value gone, VMS18 in another case.
MINE = ('Scriptname X\nAmmo Property Ammo5mmRobot Auto Const\n' + topic_property('Hello')
        + '\nQuest Property vms18 Auto Const\nInt Property bDone Auto Conditional\n')
LINKS = {'held': {'Ammo5mmRobot': [0x73B979, 'YUP.esm'], 'Hello': [0x359F, 'FalloutNV.esm']},
         'kept': ['ActorValue Property TES4AV_Assistance Auto Const']}


@pytest.fixture(autouse=True)
def _fallout4(monkeypatch):
    """The Fallout 4 target."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)


def test_only_what_one_version_fills_differs():
    """New forms and topics are the mod's; variables and case do not count."""
    assert SL.differing(MINE, MASTER) == ({'Ammo5mmRobot', 'Hello'}, LINKS['kept'])


def test_a_linked_script_looks_its_links_up_and_keeps_the_dropped_one():
    """The new properties read their form by id and file, no record fills them, and the dropped one is declared."""
    text = SL.linked(MINE, LINKS)
    assert SL.lookup('Ammo', 'Ammo5mmRobot', 0x73B979, 'YUP.esm') in text
    assert 'Return Game.GetFormFromFile(0x00359F, "FalloutNV.esm") as Topic' in text and 'Hello__Id' not in text
    assert text.endswith('\nActorValue Property TES4AV_Assistance Auto Const\n')
    assert SL.looked_up(text) == {'ammo5mmrobot', 'hello'}
    assert SL.looked_up(MINE) == set()


def test_a_mod_of_that_mod_sees_its_links_as_unfilled():
    """A third plugin changing the script holds those links itself too."""
    assert SL.differing(MINE, SL.linked(MINE, LINKS)) == ({'Ammo5mmRobot', 'Hello'}, LINKS['kept'])


def test_a_dropped_link_whose_name_the_script_uses_is_not_declared():
    """A variable now has the name: a second declaration would not compile."""
    text = SL.linked('Scriptname X\nInt tes4av_assistance = 0\n', {'held': {}, 'kept': LINKS['kept']})
    assert 'ActorValue' not in text


def _scripts(tmp_path) -> ObjectScripts:
    """ObjectScripts of a mod on FalloutNV.esm whose folder holds MINE and whose master's holds MASTER."""
    for name, text in (('mod', MINE), ('master', MASTER)):
        (tmp_path / name).mkdir()
        (tmp_path / name / f'{SCRIPT}.psc').write_text(text, encoding='utf-8')
    scripts = object.__new__(ObjectScripts)
    scripts.builder = SimpleNamespace(
        writer=SimpleNamespace(masters=['Fallout4.esm', 'FalloutNV.esm']), plugin_file='YUP.esm', scripts=scripts,
        counts=collections.Counter(), items=SimpleNamespace(by_name={'Ammo5mmRobot': 0x0273B979}.get),
        in_masters=None)
    scripts.dir, scripts.quest_ids = Layered((tmp_path / 'mod', tmp_path / 'master')), {}
    scripts.forms, scripts.messages, scripts.helper_index, scripts.used = {}, {}, 3, []
    scripts.named, scripts.unique_actors = NameMap({'VMS18': 0x01000018, 'HELLO': 0x0100359F}), {}
    links = scripts.links = object.__new__(SL.ScriptLinks)
    links.builder, links.compared, links.forms, links.changed = scripts.builder, {}, {}, [SCRIPT]
    links.folders = list(scripts.dir.folders)
    return scripts


def test_the_build_fills_only_what_every_record_holds_and_writes_the_rest_into_the_script(tmp_path):
    """The mod's own record of the quest gets the shared link; the script gets the two new ones, a master's form by
    the master's name, and joins the compile."""
    scripts = _scripts(tmp_path)
    assert scripts.properties(SCRIPT) == {'vms18': 0x01000018}
    assert scripts.links.write() == {SCRIPT: LINKS} and scripts.used == [SCRIPT]
    assert (tmp_path / 'mod' / f'{SCRIPT}.psc').read_text(encoding='utf-8') == SL.linked(MINE, LINKS)
    assert scripts.properties(SCRIPT)['vms18'] == 0x01000018 and 'Ammo5mmRobot' not in scripts.properties(SCRIPT)


def test_a_link_with_no_form_yet_is_asked_for_again(tmp_path):
    """find() runs before the records, write() asks once more; one never found stays a plain empty property."""
    scripts = _scripts(tmp_path)
    scripts.builder.items.by_name = lambda name: None
    scripts.links.find()
    assert scripts.links.forms == {SCRIPT: {'Hello': TopicForm(0x0100359F)}}
    links = scripts.links.write()
    assert list(links[SCRIPT]['held']) == ['Hello']
    assert scripts.builder.counts['links changed master scripts add, not found'] == 1


def test_a_quest_no_master_holds_is_looked_up_by_its_name(tmp_path):
    """Agua Fria stops the Caravan Pack's quest without having the pack as a master: the script asks the running
    game for it, and a later mod sees that lookup as one."""
    scripts = _scripts(tmp_path)
    path = tmp_path / 'mod' / f'{SCRIPT}.psc'
    path.write_text(MINE + 'Quest Property VPreorderCaravan Auto Const\n', encoding='utf-8')
    links = scripts.links.write()
    assert links[SCRIPT]['held']['VPreorderCaravan'] == [None, 'FNV_VPreorderCaravan']
    text = path.read_text(encoding='utf-8')
    assert 'Return F3NV_Extender.QuestNamed("FNV_VPreorderCaravan") as Quest' in text
    assert 'vpreordercaravan' in SL.looked_up(text) and 'Quest Property vms18 Auto Const' in text
    assert scripts.builder.counts['links changed master scripts add, not found'] == 0


def test_scripts_converted_again_get_the_same_links(tmp_path):
    """A replay or a hotfix converts the script anew and relinks it to what the build compiled; a script gone from
    the folder is passed over."""
    path = tmp_path / f'{SCRIPT}.psc'
    path.write_text(MINE + form_property('Quest', 'Later') + '\n', encoding='utf-8')
    SL.relink(tmp_path, {SCRIPT: LINKS, 'FALLOUTNV_Gone': LINKS})
    text = path.read_text(encoding='utf-8')
    assert SL.looked_up(text) == {'ammo5mmrobot', 'hello'} and 'Quest Property Later Auto Const' in text


def test_a_masters_script_converted_again_counts_as_changed(tmp_path, monkeypatch):
    """The mod's folder holds a script its plugin has no SCPT for (master_readers); a script only the master's
    folder holds, and the mod's own, do not count.

    See: docs/commentary/script_convert.md#rescripted-readers
    """
    rows = [{'FormID': '00000800', 'EditorID': 'Reader'}, {'FormID': '00000801', 'EditorID': 'Other'},
            {'FormID': '01000800', 'EditorID': 'Mine'}]
    monkeypatch.setattr(SL, 'export_records', lambda _dir, _sig: rows)
    for name in ('mod/FALLOUTNV_Reader', 'mod/FALLOUTNV_Mine', 'master/FALLOUTNV_Reader', 'master/FALLOUTNV_Other'):
        path = tmp_path / f'{name}.psc'
        path.parent.mkdir(exist_ok=True)
        path.write_text(MASTER, encoding='utf-8')
    builder = SimpleNamespace(ids=SimpleNamespace(is_own=lambda fid: fid >> 24 == 1))
    links = SL.ScriptLinks(builder, tmp_path, Layered((tmp_path / 'mod', tmp_path / 'master')))
    assert links.changed == ['FALLOUTNV_Reader']
