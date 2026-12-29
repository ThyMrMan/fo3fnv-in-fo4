"""An ActorBase script property names an FNV NPC or creature; its base is made on demand (attach.ObjectScripts).

See: docs/fork/fo4_plugin_layout.md#dlc-script-bases
"""

import collections
import struct
from pathlib import Path
from types import SimpleNamespace

from fo4_import.spike import attach as A
from fo4_import.spike import npcs as N
from fo4_import.spike import sounds as S
from fo4_import.spike import standings as ST


def _scripts(monkeypatch, builder) -> A.ObjectScripts:
    """ObjectScripts on `builder`, naming Sawbones, over one FNV NPC and one templated creature."""
    records = {'CREA': [{'FormID': '01008E70', 'EditorID': 'NVDLC04DivideCaveTBrute'}],
               'NPC_': [{'FormID': '00001234', 'EditorID': 'Sawbones'}]}
    monkeypatch.setattr(A, 'export_records', lambda export_dir, sig: records.get(sig, []))
    scripts = A.ObjectScripts.__new__(A.ObjectScripts)
    scripts.builder, scripts.export_dir, scripts.actor_bases = builder, None, None
    scripts.named = A.NameMap({'Sawbones': 0x03001234})
    return scripts


def test_an_actor_base_property_makes_the_base_through_the_people_maker(monkeypatch):
    """A base the build already named is used as is; one it has not is made by Npcs.actor_form (which makes
    templated creatures too); an unknown name stays unfilled."""
    made = []
    npcs = SimpleNamespace(actor_form=lambda fnv_hex: made.append(fnv_hex) or 0x04118A44)
    scripts = _scripts(monkeypatch, SimpleNamespace(npcs=npcs, counts=collections.Counter()))
    assert scripts.actor_base('sawbones') == 0x03001234
    assert scripts.actor_base('nvdlc04dividecavetbrute') == 0x04118A44 and made == ['01008E70']
    assert scripts.actor_base('NoSuchBase') is None


def test_the_player_enemy_list_is_written_empty_once_like_the_destroyed_list():
    """TES4PlayerEnemyFactions (GetPCEnemyOfFaction's list) and TES4DestroyedRefs get one empty FLST each; another
    name gets none."""
    written = []
    writer = SimpleNamespace(derive_formid=lambda site, name: hash(name) & 0xFFFF,
                             add_record=lambda sig, body: written.append(sig))
    scripts = A.ObjectScripts.__new__(A.ObjectScripts)
    scripts.builder, scripts.globals = SimpleNamespace(writer=writer), {}
    enemies = scripts.form_list('TES4PlayerEnemyFactions')
    assert enemies and scripts.form_list('TES4PlayerEnemyFactions') == enemies
    assert scripts.form_list('TES4DestroyedRefs') and scripts.form_list('SomethingElse') is None
    assert written == ['FLST', 'FLST']


def test_the_track_crime_list_is_the_standings_crime_faction_list():
    """TES4TrackCrimeFactions (SendAssaultAlarm's assault rule) is the standings quest's CrimeFactions list, which
    that quest writes; this writes nothing.
    See: docs/fork/fo4_pipeline.md#crime-faction
    """
    written = []
    writer = SimpleNamespace(derive_formid=lambda site, name: hash((site, name)) & 0xFFFF,
                             add_record=lambda sig, body: written.append(sig))
    scripts = A.ObjectScripts.__new__(A.ObjectScripts)
    scripts.builder, scripts.globals = SimpleNamespace(writer=writer), {}
    assert scripts.form_list('TES4TrackCrimeFactions') == writer.derive_formid(ST.SITE, 'CrimeFactions')
    assert written == []


def test_before_the_people_stage_the_base_is_reserved_then_made(monkeypatch):
    """With no Npcs yet (an activator's script names the roaches it spawns) the property gets the FormID the actor is
    made on once the people stage has run; one that does not convert is counted."""
    monkeypatch.setattr(A, 'reserved_actor', lambda builder, fnv: 0x04000000 | fnv & 0xFFFF)
    builder = SimpleNamespace(counts=collections.Counter())
    scripts = _scripts(monkeypatch, builder)
    scripts.named, scripts.pending_actors = A.NameMap(), {}
    assert scripts.actor_base('NVDLC04DivideCaveTBrute') == 0x04008E70 and scripts.actor_base('Sawbones') == 0x04001234
    builder.npcs = SimpleNamespace(actor_form=lambda fnv_hex: 0x04008E70 if fnv_hex == '01008E70' else None)
    scripts.make_pending()
    assert builder.counts == {'ActorBase property reserved, made': 1, 'ActorBase property reserved, not made': 1}


def test_a_reserved_actor_takes_the_id_its_maker_gives_it():
    """A creature made through Creatures.base is reserved on that base's id; a traits-templated creature, one that
    does not convert and an NPC on the NPC's or template actor's (Npcs._creature, Npcs._make)."""
    creatures = SimpleNamespace(records={1: {}, 2: {'TPLT.Template': '3', 'ACBS.TemplateFlags': '75'}, 4: {}},
                                converts=lambda fnv: fnv != 4, reserved=lambda fnv: f'creature {fnv}')
    builder = SimpleNamespace(creatures=creatures, first_id=lambda owner: owner)
    assert N.reserved_actor(builder, 1) == 'creature 1'
    assert [N.reserved_actor(builder, fnv) for fnv in (2, 4, 9)] == [N.NPC_KEY.format(fnv) for fnv in (2, 4, 9)]


def test_a_name_starting_with_a_digit_is_found_without_its_d(tmp_path):
    """Papyrus names 1ECookCook `d1ECookCook`; a name authored with the d keeps it (d1PurifiedWater0r30h)."""
    (tmp_path / 'S.psc').write_text('ActorBase Property d1ECookCook Auto\nCell Property d2ETops Auto\n'
                                    'Cell Property d1Water Auto\nObjectReference Property Other Auto\n')
    scripts = A.ObjectScripts.__new__(A.ObjectScripts)
    scripts.dir, scripts.messages, scripts.forms, scripts.helper_index, scripts.unique_actors = tmp_path, {}, {}, 1, {}
    scripts.named = A.NameMap({'1ECookCook': 5, '2ETops': 6, 'd1Water': 7, '1Water': 8})
    scripts._made = lambda kind, name: None
    assert scripts.properties('S') == {'d1ECookCook': 5, 'd2ETops': 6, 'd1Water': 7}


def test_a_base_typed_property_names_a_placed_base_its_own_too(monkeypatch):
    """Nero's couch script names its own base: a Form, Activator or other base-typed property naming an FNV base by
    EditorID (any case) gets that base, made on demand (counted when first made); while the couch is written its
    own script reads its FNV-derived FormID, so making it does not recurse. A base no reference places (a script
    spawns it) joins builder.bases and is made the same way."""
    from fo4_import.spike import cell as CL
    couch, sparks = ('FURN', {'EditorID': 'VMS21NeroCouch'}), ('ACTI', {'EditorID': 'FXSparks'})
    monkeypatch.setattr(A, 'base_records', lambda export_dir: [(0x11C245, *couch), (0x2000, *sparks)])
    builder = CL.CellBuilder.__new__(CL.CellBuilder)
    builder.counts, builder.made, builder.bases = collections.Counter(), {}, {0x11C245: couch}
    builder.in_masters = None
    builder.fnv_id = lambda fid: 0x03000000 | fid
    scripts = A.ObjectScripts.__new__(A.ObjectScripts)
    scripts.builder, scripts.base_names, scripts.export_dir = builder, None, None
    seen = []

    def record(fnv_fid, sig, rec):
        """A converter whose base's script names the couch while the base is written."""
        seen.append(scripts._base('vms21nerocouch'))
        return builder.fnv_id(fnv_fid)
    builder.record = record
    assert scripts._base('VMS21NeroCouch') == 0x0311C245 and seen == [0x0311C245]
    assert scripts._base('FXSparks') == 0x03002000 and scripts._base('NoSuchBase') is None
    assert builder.counts['base made for a script property'] == 2 and builder.bases[0x2000] == sparks


def test_a_placed_sounds_property_gets_the_sounds_marker():
    """TES4SoundMarker_<sound> is the marker placing that FNV sound, found by name in any case."""
    sounds = S.Sounds.__new__(S.Sounds)
    sounds.by_name, sounds.records = None, {7: {'EditorID': 'OBJIdleLP'}}
    sounds.marker = lambda fnv: 0x03000000 | fnv
    scripts = A.ObjectScripts.__new__(A.ObjectScripts)
    scripts.builder = SimpleNamespace(sounds=sounds)
    assert scripts._made('Form', 'TES4SoundMarker_objidlelp') == 0x03000007
    assert scripts._made('Form', 'TES4SoundMarker_Other') is None


def _function(name: str) -> str:
    """The body of function `name` in the Fallout 4 polyfill."""
    text = (Path(A.__file__).parents[2] / 'script_convert/static_scripts/fallout4/overrides/TES4Polyfill.psc'
            ).read_text(encoding='utf-8')
    return text.split(f' Function {name}(', 1)[1].split('EndFunction', 1)[0]


def test_no_actors_scene_is_asked_for_its_state():
    """An actor's current scene is judged by what its fragments recorded, never by a call on it, since its script
    object unbinds as it ends; a chat's next scene is waited for.
    See: docs/commentary/script_convert.md#unbound-current-scene
    """
    playing, current = _function('PlayingQuest'), _function('CurrentScene')
    assert 'akScene.' not in playing and 'PlayingOwner(akScene)' in playing
    assert 'Utility.Wait(0.1)' in current and 'current.' not in current
    for reader in ('NpcChat', 'Talking', 'InConversation'):
        assert 'CurrentScene(' in _function(reader)
        assert '= akActor.GetCurrentScene()' not in _function(reader)


def test_a_holotape_property_gets_its_note_through_the_item_converter():
    """A Holotape property (an FO3 voice note) is made by the item converter."""
    scripts = A.ObjectScripts.__new__(A.ObjectScripts)
    scripts.builder = SimpleNamespace(items=SimpleNamespace(by_name=lambda name: 0x0300AB12 if name == 'MS08Note2' else None))
    assert scripts._made('Holotape', 'MS08Note2') == 0x0300AB12


def test_a_speech_challenges_globals_are_floats_written_once(monkeypatch):
    """TES4SpeechNeed<n> holds first_needs' value, TES4SpeechChance<n> -1 (no chance to show before a talk)."""
    written = []
    monkeypatch.setattr(A, 'export_records', lambda export_dir, sig: [])
    scripts = A.ObjectScripts.__new__(A.ObjectScripts)
    scripts.export_dir, scripts.speech_needs, scripts.globals = None, None, {}
    scripts.builder = SimpleNamespace(counts=collections.Counter(), writer=SimpleNamespace(
        derive_formid=lambda site, name: 0x0300F000 + len(name), add_record=lambda sig, body: written.append(body)))
    fid = scripts.speech_need('TES4SpeechNeed3')
    assert fid == scripts.speech_need('TES4SpeechNeed3') and len(written) == 1 and b'FNAM\x01\x00f' in written[0]
    assert scripts.speech_chance('TES4SpeechChance3') and written[1].endswith(struct.pack('<4sHf', b'FLTV', 4, -1.0))


def test_the_player_health_gap_property_is_a_global_at_the_abilitys_health(monkeypatch):
    """TES4PlayerHealthGap is written once, a float at PlayerRules.health(), read once.
    See: docs/fork/fo4_combat_feel.md#set-health
    """
    written, rules = [], []
    monkeypatch.setattr(A, 'PlayerRules', lambda *args: rules.append(args) or SimpleNamespace(health=lambda: 20.0))
    scripts = A.ObjectScripts.__new__(A.ObjectScripts)
    scripts.export_dir, scripts.globals = None, {}
    scripts.builder = SimpleNamespace(counts=collections.Counter(), combat=SimpleNamespace(settings={}), writer=SimpleNamespace(
        derive_formid=lambda site, name: 0x0300F000 + len(name), add_record=lambda sig, body: written.append(body)))
    fid = scripts._global_form(A.HEALTH_GAP)
    assert fid == scripts._global_form(A.HEALTH_GAP) and len(written) == len(rules) == 1
    assert b'FNAM\x01\x00f' in written[0] and struct.pack('<f', 20.0) in written[0]
