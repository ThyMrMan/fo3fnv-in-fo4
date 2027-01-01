"""Topics converted Fallout 4 scripts name: declared as an id and a file, looked up when used (topic_lookup).

See: docs/fork/fo4_pipeline.md#topic-lookup
"""

from collections import Counter
from pathlib import Path
from types import SimpleNamespace

from fo4_import.base.vmad import info_fragments, object_scripts, read_entry
from fo4_import.spike.attach import NameMap, ObjectScripts
from fo4_import.spike.packages import Packages
from fo4_import.spike.radio_program import PLAYLIST_SCRIPT, Program
from fo4_import.spike.script import PACKAGE, declared_properties, record_name
from script_convert.package_events import WALK_FILE, WALK_SCENE
from script_convert.symbols import form_property
from script_convert.target import FALLOUT4, SKYRIM, TARGET_ENV
from script_convert.topic_lookup import TopicForm, named_topics
from tools.release.fo4_hotfix import needs_build
from tools.validate.fo4_audit import attachments, check_properties

#: The helper scripts Fallout 4 builds ship.
STATICS = Path(__file__).parent.parent / 'script_convert' / 'static_scripts' / 'fallout4'


def test_a_fallout4_topic_is_looked_up_by_id_and_file(monkeypatch):
    """On Fallout 4 the script holds an id and a file, and the topic's name reads the form they give; readers of
    the declarations still see a Topic. The Skyrim target is unchanged."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    text = form_property('Topic', 'DesmondStage01')
    assert declared_properties(text) == [('Int', 'DesmondStage01__Id'), ('String', 'DesmondStage01__File'),
                                         ('Topic', 'DesmondStage01')]
    assert 'Return Game.GetFormFromFile(DesmondStage01__Id, DesmondStage01__File) as Topic' in text
    monkeypatch.setenv(TARGET_ENV, SKYRIM)
    assert form_property('Topic', 'DesmondStage01') == 'Topic Property DesmondStage01 Auto'


def _scripts(tmp_path, named: dict) -> ObjectScripts:
    """ObjectScripts of a DLC (PointLookout.esm on Fallout4.esm and Fallout3.esm) knowing the forms `named`."""
    scripts = object.__new__(ObjectScripts)
    scripts.builder = SimpleNamespace(writer=SimpleNamespace(masters=['Fallout4.esm', 'Fallout3.esm']),
                                      plugin_file='PointLookout.esm', items=SimpleNamespace(by_name=lambda name: None),
                                      in_masters=None)
    scripts.dir, scripts.forms, scripts.messages, scripts.helper_index = tmp_path, {}, {}, 3
    scripts.named, scripts.unique_actors = NameMap(named), {}
    return scripts


def test_a_topic_property_is_filled_with_its_id_and_owning_file(tmp_path, monkeypatch):
    """A DLC script's own topic is found in the DLC, the base game's in its file, and an unknown one stays
    unfilled; other forms stay object properties."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    text = '\n'.join(form_property(kind, name) for kind, name in (
        ('Topic', 'Chatter'), ('Topic', 'GREETING'), ('Topic', 'Missing'), ('Quest', 'DLC04MQ02')))
    (tmp_path / 'X.psc').write_text(f'ScriptName X\n{text}\n', encoding='utf-8')
    scripts = _scripts(tmp_path, {'CHATTER': 0x0200359F, 'GREETING': 0x01ABCDEF, 'DLC04MQ02': 0x02000010})
    props = scripts.properties('X')
    assert props == {'Chatter': 0x0200359F, 'GREETING': 0x01ABCDEF, 'DLC04MQ02': 0x02000010}
    _, objects, values = read_entry(object_scripts([('X', props, {})]), 6)[0]
    assert objects == {'DLC04MQ02': 0x02000010}
    assert values == {'Chatter__Id': ('int', 0x359F), 'Chatter__File': ('string', 'PointLookout.esm'),
                      'GREETING__Id': ('int', 0xABCDEF), 'GREETING__File': ('string', 'Fallout3.esm')}
    assert named_topics(values) == {'Chatter': (0x359F, 'PointLookout.esm'), 'GREETING': (0xABCDEF, 'Fallout3.esm')}


def test_the_audit_counts_a_looked_up_topic_as_its_property():
    """The plugin audit reads the id and file back as the topic's FormID, in a master or the plugin itself."""
    vmad = info_fragments('X', {'Own': TopicForm(0x0200359F, 'PointLookout.esm'),
                                'Base': TopicForm(0x01ABCDEF, 'Fallout3.esm')})
    plugin = SimpleNamespace(records={5: (b'INFO', 0, [(b'VMAD', vmad)])}, index=2,
                             files={'fallout4.esm': 0, 'fallout3.esm': 1})
    assert list(attachments(plugin)) == [(5, 'X', {'Own': 0x0200359F, 'Base': 0x01ABCDEF})]


def test_the_audit_counts_a_walk_up_scene_and_skips_script_variables(tmp_path):
    """A package gives its walk-up scene as an id and a file (an add-on's script name ends in its plugin's); a
    property without Const is a variable. The form the build left out is the one reported."""
    name = 'FALLOUTNV_PF__00A7BF_HonestHearts'
    vmad = object_scripts([(name, {}, {WALK_SCENE: ('int', 0x359F), WALK_FILE: ('string', 'Own.esm')})])
    (tmp_path / f'{name}.psc').write_text(
        f'ScriptName {name}\nScene Property TES4Walk_0100A7BF Auto Const\nActor Property Follower Auto\n'
        'Faction Property Missing Auto Const\n', encoding='utf-8')
    plugin = SimpleNamespace(records={5: (b'PACK', 0, [(b'VMAD', vmad)])}, index=2, files={'fallout4.esm': 0},
                             edid=str, defined={0x0200359F}, unread=())
    assert check_properties(plugin, tmp_path) == ([('5', name, 'Missing')], [])


def test_a_walk_up_names_the_plugin_that_holds_its_scene(tmp_path):
    """YUP's LilyTabithaBark changes FalloutNV's package and keeps the scene FalloutNV's build made.
    See: docs/fork/fo4_pipeline.md#say-to-packages
    """
    rec = {'FormID': '00161900', 'PKDT.Type': '15', 'PKDD.Type': 'SayTo', 'PTDT.Target': '00000014'}
    (tmp_path / f'{record_name(PACKAGE, rec["FormID"])}.psc').write_text('', encoding='utf-8')
    files, found = ('Fallout4.esm', 'FalloutNV.esm', 'YUP.esm'), []
    for scene in (0x01E7A604, 0x02000801):
        packages = Packages.__new__(Packages)
        packages.hooks, packages.walk_packs = {rec['FormID']: {'OnBegin': []}}, {}
        scripts = SimpleNamespace(dir=tmp_path, used=[], owner_file=lambda fid: files[fid >> 24],
                                  properties=lambda name, scene=scene: {'TES4Walk_00161900': scene})
        packages.builder = SimpleNamespace(scripts=scripts, counts=Counter())
        plugin = SimpleNamespace(records={5: (b'PACK', 0, [(b'VMAD', packages._fragments(rec, {})[6:])])}, index=2,
                                 files={name.lower(): n for n, name in enumerate(files)})
        found += [objects for _, _, objects in attachments(plugin)]
    assert found == [{'TES4Walk_': 0x01E7A604}, {'TES4Walk_': 0x02000801}]


def test_a_hotfix_of_a_newly_looked_up_topic_is_refused(tmp_path, monkeypatch):
    """The built plugin fills no topic id yet, so the script alone would say nothing."""
    monkeypatch.setenv(TARGET_ENV, FALLOUT4)
    scripts, stage = tmp_path / 'scripts', tmp_path / 'stage'
    scripts.mkdir()
    stage.mkdir()
    (stage / 'Q.psc').write_text('ScriptName Q\nTopic Property Hello Auto Const\n')
    (scripts / 'Q.psc').write_text(f'ScriptName Q\n{form_property("Topic", "Hello")}\n')
    assert needs_build([scripts / 'Q.psc'], stage) == ['Q: property hello__file (string) added',
                                                       'Q: property hello__id (int) added']
    assert needs_build([scripts / 'Q.psc'], scripts) == []


def test_a_radio_playlist_gets_its_step_scenes_as_ids(monkeypatch):
    """The playlist of a station not yet started looks its step scenes up too: it declares no scene, and the build
    fills their ids in step order and the plugin's name. A station placed twice also names both references
    (Transmitters), each in its own alias after Host. Steps in two plugins (a DLC's program on its game's station)
    name each one's plugin instead (StepFiles).
    See: docs/fork/fo4_radio.md#transmitter-aliases
    See: docs/fork/fo4_plugin_layout.md#dlc-station-quests
    """
    psc = (STATICS / f'{PLAYLIST_SCRIPT}.psc').read_text()
    declared = declared_properties(psc)
    assert 'scene' not in {kind.lower() for kind, _ in declared} and ('String', 'StepFile') in declared
    assert 'String[] Property StepFiles Auto Const' in psc
    program, ids = Program.__new__(Program), iter((0x02000801, 0x02000802) * 2 + (0x01000801, 0x02000802))
    files = {1: 'FalloutNV.esm', 2: 'DeadMoney.esm'}
    program.builder = SimpleNamespace(new_id=lambda key: next(ids), counts=Counter(), say=SimpleNamespace(dials={}),
                                      scripts=SimpleNamespace(used=[], owner_file=lambda fid: files[fid >> 24]))
    program.steps, program.on_demand, program.rec = [('A',), ('B',)], False, {'FormID': '1'}
    program.topics = {'A': [], 'B': []}
    program.views, program.numbers = [(program.topics, program.steps)], {}
    program.speakers = SimpleNamespace(voices=lambda: 0)
    for name, value in (('_topic', (b'', 1)), ('_scene', b''), ('_display', 0)):
        monkeypatch.setattr(Program, name, lambda *_, value=value: value)
    aliases, _, _, [(script, objects, values)] = program.build({}, [7], {}, ((), 9))
    assert (script, objects) == (PLAYLIST_SCRIPT, {'NPCReceiver': 9}) and [a[:3] for a in aliases] == [(2000, 'Host', 7)]
    assert values == {'StepIds': ('ints', [0x801, 0x802]), 'StepFile': ('string', 'DeadMoney.esm'),
                      'StepTopics': ('strings', ['A', 'B'])}
    aliases, _, _, [(_, _, values)] = program.build({}, [7, 8], {}, ((), 0))
    assert [a[:3] for a in aliases] == [(2000, 'Host', 7), (2001, 'Transmitter1', 7), (2002, 'Transmitter2', 8)]
    assert values['Transmitters'] == ('objects', [7, 8])
    _, _, _, [(_, _, values)] = program.build({}, [7], {}, ((), 0))
    assert 'StepFile' not in values and values['StepFiles'] == ('strings', ['FalloutNV.esm', 'DeadMoney.esm'])
