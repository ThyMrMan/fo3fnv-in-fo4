"""The script-package quest: a collection alias per scripted package, the actors held at their placed spot, and a
plugin's own quest when its master holds the game's."""

import struct
from collections import Counter
from types import SimpleNamespace

from fo4_import.base.vmad import read_quest
from fo4_import.spike import given_keyword as GK
from fo4_import.spike import script_packages as SP
from record_convert.base.plugin_reader import subrecords, walk
from script_convert.given_packages import GIVEN
from script_convert.target import SCRIPT_PACKAGES_SCRIPT

#: FNV forms: Ringo's reference, another actor's, Ringo's greet package and a sandbox package.
RINGO, OTHER, GREET, SANDBOX = '00104C7D', '00104AAA', '0010ABAC', '0010ABA9'
#: The FO4 references the build gave them, and the FO4 copy of the greet package.
REFS, FO4_GREET = {0x104C7D: 0x0A0000AA, 0x104AAA: 0x0A0000BB}, 0x0A00ABAC
#: The trigger script as the export writes it (escaped newlines): one live call, one commented out.
TRIGGER = ('scn GSRingoDialogueTriggerScript\\r\\nbegin OnTriggerEnter player\\r\\n'
           '\\tRingoRef.AddScriptPackage GSRingoDialoguePackage\\r\\n'
           '\\t;OtherRef.AddScriptPackage GSRingoDialoguePackage\\r\\n'
           '\\tOtherRef.AddScriptPackage GSRingoSandboxPackage\\r\\nend')
EXPORT = {
    'SCPT': ({'FormID': '0010ABAD', 'EditorID': 'GSRingoDialogueTriggerScript', 'SCTX': TRIGGER},),
    'ACHR': ({'FormID': RINGO, 'EditorID': 'RingoRef', 'NAME': '00104C6E'},
             {'FormID': OTHER, 'EditorID': 'OtherRef', 'NAME': '00104AA0'}),
    'PACK': ({'FormID': GREET, 'EditorID': 'GSRingoDialoguePackage', 'PKDT.Type': '15', 'PLDT.Type': '3'},
             {'FormID': SANDBOX, 'EditorID': 'GSRingoSandboxPackage', 'PKDT.Type': '12', 'PLDT.Type': '1'}),
}


#: The game's quest as a DLC build sees it (its master's, index 01), and the DLC's own (index 0A).
MASTER_QUEST, DLC_QUEST = 0x0100F000, 0x0A00F001
#: The keyword every plugin's package aliases put on their actors, the game's own.
GIVEN_KEYWORD = 0x0A00F0AA


def _builder(monkeypatch, dlc: bool = False) -> SimpleNamespace:
    """A builder over EXPORT whose writer keeps what it is given; `dlc`: its master holds the game's quest."""
    monkeypatch.setattr(SP, 'export_records', lambda _, sig: EXPORT.get(sig, ()))
    written = []
    own = {(SP.SITE, SP.EDID): MASTER_QUEST, (SP.SITE, SP.PLUGIN_KEY): DLC_QUEST} if dlc else {}
    own[(GK.SITE, GK.KEYWORD)] = GIVEN_KEYWORD & 0xFFFFFF | (0x01000000 if dlc else 0x0A000000)
    formid = lambda site, key: own.get((site, key), 0x0A00F000)
    writer = SimpleNamespace(derive_formid=formid, own_formid=formid, own_index=0x0A,
                             add_record=lambda sig, blob: written.append(blob))
    packs = {r['FormID']: r for r in EXPORT['PACK']}
    packages = SimpleNamespace(packs=packs, guns={FO4_GREET: 0x0A00BEEF}, scripted_made=lambda: [('GSRingoDialoguePackage', FO4_GREET)])
    return SimpleNamespace(export_dir='DeadMoney.esm', packages=packages, actor_refs=REFS, counts=Counter(), writer=writer,
                           scripts=SimpleNamespace(used=[]), written=written)


def test_held_actors_are_those_given_a_dialogue_package_waiting_at_their_editor_location(monkeypatch):
    """Ringo's live call holds him; a commented-out one or a sandbox package none."""
    builder = _builder(monkeypatch)
    assert SP.held_actors(builder, SP.given_actors(builder)) == [REFS[0x104C7D]]
    assert builder.counts['held actor outside the build'] == 0


def test_a_held_actor_gets_a_forced_alias_running_vanillas_stay_at_editor_package(monkeypatch):
    """After the package aliases, Hold0 is forced to Ringo and runs DefaultStayAtEditorLocation; not a collection."""
    builder = _builder(monkeypatch)
    assert SP.write_script_packages(builder) == 1
    subs = subrecords(_record(builder, b'QUST').body)
    names = [d.rstrip(b'\0') for t, d in subs if t == b'ALID']
    assert names == [b'Package0', b'Hold0'] and sum(t == b'ALCS' for t, _ in subs) == 1
    hold = subs[[i for i, (t, d) in enumerate(subs) if t == b'ALID'][1]:]
    get = dict(hold)
    assert struct.unpack('<I', get[b'ALFR'])[0] == REFS[0x104C7D]
    assert struct.unpack('<I', get[b'ALPC'])[0] == SP.STAY_AT_EDITOR
    assert struct.unpack('<I', get[b'FNAM'])[0] & 0x2 and b'KWDA' not in get
    assert builder.counts['actors held at their placed spot'] == 1



def _record(builder, sig: bytes):
    """The one `sig` record `builder` wrote, GIVEN_KEYWORD aside."""
    (blob,) = [b for b in builder.written if b[:4] == sig and struct.unpack_from('<I', b, 12)[0] != GIVEN_KEYWORD]
    (rec, _), = list(walk(blob, span=(0, len(blob))))
    return rec


def _quest(builder) -> tuple:
    """(FormID, EditorID, script entry) of the one quest `builder` wrote."""
    rec = _record(builder, b'QUST')
    get = dict(subrecords(rec.body))
    (entry,), _ = read_quest(get[b'VMAD'])
    return rec.form_id, get[b'EDID'].rstrip(b'\0').decode(), entry


def test_the_game_build_writes_the_hub_with_no_hub_of_its_own(monkeypatch):
    """The game's quest keeps its EditorID and FormID, and names no Hub."""
    builder = _builder(monkeypatch)
    assert SP.quest_id(builder) == 0x0A00F000
    SP.write_script_packages(builder)
    fid, edid, (script, objects, _) = _quest(builder)
    assert (fid, edid, script) == (0x0A00F000, SP.EDID, SCRIPT_PACKAGES_SCRIPT) and 'Hub' not in objects


def test_the_quest_pairs_a_built_in_weapon_with_its_package(monkeypatch):
    """GunPackages and Guns, in one order: a package's own script is not attached when UseWeapon wants the weapon.
    See: docs/fork/fo4_weapon_routes_plan.md#creature-gear
    """
    builder = _builder(monkeypatch)
    SP.write_script_packages(builder)
    _, _, (_, _, values) = _quest(builder)
    assert values['GunPackages'] == ('objects', [FO4_GREET]) and values['Guns'] == ('objects', [0x0A00BEEF])


def test_a_package_without_hold_flags_is_loose():
    """Must Complete, Must Reach Location or Dialogue is not."""
    flags = lambda n, kind='12': {'PKDT.Type': kind, 'PKDT.Flags': str(n)}
    assert SP.loose(flags(0)) and SP.loose({'PKDT.Type': '6'})
    assert not (SP.loose(flags(4)) or SP.loose(flags(2)) or SP.loose(flags(0, SP.DIALOGUE)))


def test_an_actor_falls_back_when_its_own_list_surely_has_a_package(monkeypatch):
    """The package itself in the list, or an always valid one; not a list with only tested ones, nor a master's list."""
    tested, always = {'PKDT.Type': '12', 'ConditionCount': '1'}, {'PKDT.Type': '12'}
    lists = {'00000A01': ['00000001'], '00000A02': ['00000003'], '00000A03': ['00000002']}
    actors = tuple({'FormID': fid, 'AIPackageCount': '1', 'AIPackage[0]': own[0]} for fid, own in lists.items())
    export = {'NPC_': actors, 'ACHR': ({'FormID': '00000B01', 'NAME': '00000A01'},)}
    monkeypatch.setattr(SP, 'export_records', lambda _, sig: export.get(sig, ()))
    packs = {'00000001': tested, '00000002': tested, '00000003': always}
    builder = SimpleNamespace(export_dir='', packages=SimpleNamespace(packs=packs))
    given = {1: {0xB01, 0xA02}, 4: {0xA02}, 5: {0xA03}, 6: {0xA02, 0xA03}, 7: {0xFFF}}
    assert SP.falls_back(builder, given, SP.own_lists(builder, given)) == {1, 4}


def test_a_finished_package_is_over_unless_an_actor_given_it_has_no_other(monkeypatch):
    """A walk scripts give ends for an actor with packages, a leveled one or one not known; not for one with none."""
    actors = ({'FormID': '00000A01', 'AIPackageCount': '1', 'AIPackage[0]': '00000009'}, {'FormID': '00000A02'})
    monkeypatch.setattr(SP, 'export_records', lambda _, sig: actors if sig == 'NPC_' else ())
    walk_, sandbox = {'PKDT.Type': '6', GIVEN: '1'}, {'PKDT.Type': '12', GIVEN: '1'}
    packs = {'00000001': walk_, '00000002': walk_, '00000003': walk_, '00000004': sandbox, '00000005': {'PKDT.Type': '6'}}
    builder = SimpleNamespace(export_dir='', packages=SimpleNamespace(packs=packs))
    given = {1: {0xA01}, 2: {0xA01, 0xA02}, 4: {0xA01}, 5: {0xA01}}
    own = SP.own_lists(builder, given)
    assert own == {0xA01: [9], 0xA02: []} and SP.over_when_done(builder, given, own) == {1, 3}
    assert SP.over_when_done(builder, {1: {7}}, {7: None}) == {1, 2, 3}


def test_the_quest_names_the_packages_that_let_an_unloaded_actor_go(monkeypatch):
    """The sandbox is Loose, the greet package is not; OtherRef lists neither, so nothing falls back."""
    builder = _builder(monkeypatch)
    builder.packages.scripted_made = lambda: [('GSRingoDialoguePackage', FO4_GREET), ('GSRingoSandboxPackage', 0x0A00ABA9)]
    SP.write_script_packages(builder)
    _, _, (_, _, values) = _quest(builder)
    assert values['Loose'] == ('objects', [0x0A00ABA9]) and values['Talks'] == ('objects', [FO4_GREET])
    assert not values.get('FallBack', ('objects', []))[1]


def test_package_aliases_put_the_quests_keyword_on_their_actors(monkeypatch):
    """Release skips the alias search for an actor without the keyword, so every package alias applies it, and the
    game's that lets a listed package start anyway."""
    builder = _builder(monkeypatch)
    SP.write_script_packages(builder)
    keyword = _record(builder, b'KYWD')
    _, _, (_, objects, _) = _quest(builder)
    package = dict(subrecords(_record(builder, b'QUST').body))
    assert objects['InPackage'] == keyword.form_id
    assert struct.unpack('<2I', package[b'KWDA']) == (keyword.form_id, GIVEN_KEYWORD)


def test_a_dlc_writes_its_own_quest_naming_the_games_as_hub(monkeypatch):
    """A DLC whose master holds the game's quest writes one of its own (kept: not a master record), its scripts are
    filled with it, and it names the game's so its packages and the game's share one actor's script package."""
    builder = _builder(monkeypatch, dlc=True)
    assert SP.quest_id(builder) == DLC_QUEST
    assert SP.write_script_packages(builder) == 1
    fid, edid, (_, objects, values) = _quest(builder)
    assert (fid, edid) == (DLC_QUEST, f'{SP.EDID}_DeadMoney')
    assert objects['Hub'] == MASTER_QUEST and values['Packages'] == ('objects', [FO4_GREET])
