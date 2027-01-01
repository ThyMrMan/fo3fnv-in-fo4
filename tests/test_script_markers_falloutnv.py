"""FNV commands that used to convert to inert `;NE:` markers, now FO4-native calls.

See: docs/fork/script_markers.md#built
"""

import pytest

from script_convert import anim_action_falloutnv as _anim
from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph, authored_trigger_blocks
from script_convert.constants import papyrus_script_name, record_type_to_papyrus
from script_convert.emit import script as _S
from script_convert import symbols as _symbols
from script_convert import udf_fallout4 as _udf4
from script_convert.source import nodes as N
from script_convert.source.lexer import T as TokenKind, tokenize
from script_convert.source.parser import Mode, parse


@pytest.fixture
def converter(monkeypatch):
    """A Fallout 4 converter over an empty graph."""
    monkeypatch.setenv('TES4SKYRIM_PAPYRUS_TARGET', 'fallout4')
    return ScriptConverter(CrossRefGraph())


def _lines(conv, source, extends='ObjectReference'):
    """Every Papyrus line one TES4 statement emits, newline-joined; the variable it sets is declared."""
    body = [st for st in parse(source, Mode.FRAGMENT).body if not isinstance(st, N.Blank)]
    if isinstance(body[0], N.Assign) and isinstance(body[0].target, N.Ident):
        conv.sc.local_vars.add(body[0].target.name.lower())
    return '\n'.join(ln.strip() for ln in _S.emit_stmt(conv, body[0], extends, 0))


@pytest.mark.parametrize('source, papyrus', [
    ('BossREF.KillActor', '.Kill()'),
    ('BossREF.ResurrectActor 0', '.Resurrect()'),
    ('ArcadeREF.SetPlayerTeammate 0', 'F3NV_CompanionWheel.SetTeammate(ArcadeREF, false)'),
    ('LiREF.SetPlayerTeammate', 'F3NV_CompanionWheel.SetTeammate(LiREF, true)'),
    ('BooneREF.SetPlayerTeammate 1', 'F3NV_CompanionWheel.SetTeammate(BooneREF, true)'),
    ('ArcadeREF.MoveToMarkerWithFade WaitMarker', 'ArcadeREF.MoveTo(WaitMarker)'),
    ('NeroREF.RemoveFromAllFactions', '.RemoveFromAllFactions()'),
    ('AddFormToFormList GiftList KidREF', 'GiftList.AddForm(KidREF)'),
    ('GateREF.do 50', 'GateREF.DamageObject(50'),
    ('ResetQuest RadioQuest', 'RadioQuest.Reset()'),
])
def test_command_is_a_native_call(converter, source, papyrus):
    """Each command converts to its Papyrus native, with no `;NE:` marker."""
    out = _lines(converter, source)
    assert papyrus in out and ';NE:' not in out


def test_a_shot_in_a_pass_that_turns_its_source_is_aimed_first(converter):
    """Broken Steel's Tesla chain step: SetAngle is a glide here, so the shot takes its angle itself."""
    turned = 'scn S\nfloat z\nbegin GameMode\nSetAngle Z z\nFireWeapon WeapGrenadeFrag\nend\n'
    still = 'scn S\nbegin GameMode\nFireWeapon WeapGrenadeFrag\nend\n'
    aimed = 'TES4Polyfill.FireAimed(WeapGrenadeFrag, Self, TES4_GlideRefs, TES4_GlideGoals)'
    assert aimed in converter.convert_standalone('S', turned, 'ObjectReference', 'S')
    assert 'WeapGrenadeFrag.Fire(Self)' in converter.convert_standalone('S', still, 'ObjectReference', 'S')


@pytest.mark.parametrize('source, extends, papyrus', [
    ('LilyRef.SetCombatStyle FollowersCombatStyleMelee', 'Quest', 'LilyRef.SetCombatStyle(FollowersCombatStyleMelee)'),
    ('setCS DefaultCombatstyle', 'Actor', 'Self.SetCombatStyle(DefaultCombatstyle)'),
    ('SetCellPublicFlag ULKitchen 1', 'Quest', 'ULKitchen.SetPublic(true)'),
    ('setpublic CottonwoodCoveHQ 0', 'Quest', 'CottonwoodCoveHQ.SetPublic(false)'),
    ('setRumble left right 2', 'Quest', 'Game.ShakeController(left as Float, right as Float, 2 as Float)'),
    ('SetCriticalStage GooStart', 'ActiveMagicEffect',
     'GetTargetActor().SetCriticalStage(GetTargetActor().CritStage_GooStart)'),
    ('Turret01REF.FireWeapon WeapGrenadeFrag', 'Quest', 'WeapGrenadeFrag.Fire(Turret01REF)'),
    ('SystemSave', 'Quest', 'Game.RequestSave()'),
    ('ForceSave', 'Quest', 'Game.RequestSave()'),
    ('AttachAshPile 2', 'ActiveMagicEffect', 'GetTargetActor().AttachAshPile()'),
    ('BarrelREF.ClearDestruction', 'Quest', 'BarrelREF.ClearDestruction()'),
    ('SetItemValue 10', 'ObjectReference', 'Self.GetBaseObject().SetGoldValue(10)'),
    ('ShowBarberMenu', 'TopicInfo', 'TES4PlayerControls.ShowBarberMenu()'),
    ('ShowPlasticSurgeonMenu', 'TopicInfo', 'TES4PlayerControls.ShowPlasticSurgeonMenu()'),
    ('SetPlayerTeammate', 'TopicInfo', 'F3NV_CompanionWheel.SetTeammate((akSpeakerRef as Actor), true)'),
    ('Trap.CreateDetectionEvent player 100 3', 'Quest', 'Trap.CreateDetectionEvent(Game.GetPlayer() as Actor, 100)'),
    ('ExitGame', 'Quest', 'Game.QuitToMainMenu()'),
    ('SetPCSleepHours 3', 'Quest', 'TES4Polyfill.SleepHours(3)'),
    ('ShowAllMapMarkers 1 0 0', 'Quest', 'Game.ShowAllMapMarkers()'),
    ('KochREF.SetActorFullName KochNameMsg', 'Quest', 'KochREF.GetBaseObject().SetName(KochNameMsg.GetName())'),
    ('SetSecExp MessengerREF Police Neutral', 'TopicInfo', 'TES4Screen_Police_Neutral'),
    ('set n to GetPCMiscStat "Locks Picked"', 'Quest', 'Game.QueryStat("Locks Picked")'),
    ('set n to GetPCMiscStat "Bobbleheads Found"', 'Quest', 'Game.QueryStat("Bobbleheads Collected")'),
    ('ModPCMiscStat "Bobbleheads Found", 1', 'Quest', 'Game.IncrementStat("Bobbleheads Collected", 1)'),
    ('ModPcMiscStat "Creatures Killed" 1', 'Quest', 'Game.IncrementStat("Creatures Killed", 1)'),
    ('set n to GetXPForNextLevel', 'Quest', 'Game.GetXPForLevel(Game.GetPlayer().GetLevel() + 1)'),
    ('if GetContainerInventoryCount > 0\nendif', 'ObjectReference', 'Self.GetItemCount(None) > 0'),
    ('if obj.IsInList TrapList\nendif', 'ObjectReference', 'TrapList.HasForm(obj.GetBaseObject())'),
    ('set holder to GetContainer', 'ObjectReference', 'holder = GetContainer()'),
])
def test_fallout4_native_rows(converter, source, extends, papyrus):
    """Each route-1 command converts to its Fallout 4 native, with no `;NE:` marker.
    See: docs/fork/fo4_plan_script_functions.md#decision-table
    """
    out = _lines(converter, source, extends)
    assert papyrus in out and ';NE:' not in out


def test_a_stat_fallout4_does_not_track_is_a_note(converter):
    """Raising a stat only Fallout 3 has converts to nothing."""
    out = _lines(converter, 'ModPCMiscStat "Weapons Created" 1', 'Quest')
    assert 'Fallout 4 tracks no such stat' in out and 'IncrementStat' not in out


def test_a_bare_worldspace_test_asks_about_the_scripts_own_reference(converter):
    """FO3's slave collar asks if its wearer, not the player, is there.
    See: docs/fork/fo4_pipeline.md#worn-scripts
    """
    for extends, whose in (('ObjectReference', 'Self'), ('ActiveMagicEffect', 'GetTargetActor()')):
        assert _lines(converter, 'set x to GetInWorldspace Wasteland', extends) == f'myX = {whose}.GetWorldSpace() == Wasteland'


def test_open_teammate_container_opens_the_speakers_inventory(converter):
    """A companion's 'let's trade' line opens that companion's inventory."""
    out = _lines(converter, 'OpenTeammateContainer 1', 'TopicInfo')
    assert '(akSpeakerRef as Actor).OpenInventory(True)' in out


def test_casino_comp_guard_reads_the_casino_bank(converter):
    """GetCasinoWinningsLevel reads the casino's winnings level from its casino-bank quest."""
    out = _lines(converter, 'if GetCasinoWinningsLevel GomorrahCasinoData == 1 && SmallFry == 0\nendif')
    assert out.startswith('If GomorrahCasinoData.GetLevel() == 1 && SmallFry == 0')


def test_in_chargen_reads_the_remembered_flag(converter):
    """GetInCharGen reads the flag SetInCharGen remembers in F3NV_State."""
    out = _lines(converter, 'if ( GetInCharGen == 1 )\nreturn\nendif', 'Quest')
    assert out.startswith('If (TES4Polyfill.GetInCharGen() == 1)') and ';NE:' not in out


def _placed_graph() -> CrossRefGraph:
    """A graph of a placed reference `DoorREF`, a global `DoorCount` and a spell `HeadExplodeSpell`."""
    xref = CrossRefGraph()
    xref.edid_to_formid.update({'doorref': '00000B02', 'doorcount': '00000B03', 'headexplodespell': '00000B04'})
    xref.record_type.update({'00000B02': 'REFR', '00000B03': 'GLOB', '00000B04': 'SPEL'})
    return xref


@pytest.mark.parametrize('source, papyrus', [
    ('if DoorREF != 3\nendif', 'If (True)'),
    ('if DoorREF == 3\nendif', 'If (False)'),
    ('if 3 != DoorREF\nendif', 'If (True)'),
    ('if DoorREF != -1\nendif', 'If (True)'),
    ('if DoorREF != 1\nendif', 'If (True)'),
    ('if HeadExplodeSpell == 1\nendif', 'If (False)'),
    ('if GetActionRef == 1\nendif', 'If (False)'),
])
def test_a_form_against_a_number_is_its_formid(monkeypatch, source, papyrus):
    """FNV reads a form's name as its FormID, never 1 or 3: `!= 3` always passes, `== 3` never does."""
    monkeypatch.setenv('TES4SKYRIM_PAPYRUS_TARGET', 'fallout4')
    out = _lines(ScriptConverter(_placed_graph()), source)
    assert out.replace('(', '').replace(')', '').startswith(papyrus.replace('(', '').replace(')', ''))
    assert 'Type mismatch fix' in out


@pytest.mark.parametrize('source', ['if DoorREF == 0\nendif', 'if DoorREF >= 1\nendif', 'if DoorCount == 1\nendif',
                                    'if DoorCount == 3\nendif', 'if active == -1\nendif'])
def test_a_null_test_or_a_global_is_not_a_formid_pun(monkeypatch, source):
    """`ref == 0`, `ref >= 1` stay null tests and a global keeps its comparison."""
    monkeypatch.setenv('TES4SKYRIM_PAPYRUS_TARGET', 'fallout4')
    out = _lines(ScriptConverter(_placed_graph()), source)
    assert 'Type mismatch fix' not in out


def test_a_stored_reference_is_never_1(converter):
    """The Tops' guard: `ref != 1` passes with a companion stored."""
    converter.sc.var_types['companion1ref'] = 'ObjectReference'
    assert _lines(converter, 'if Companion1REF != 1\nendif').startswith('If True')


@pytest.mark.parametrize('command,function', [
    ('GetPermanentActorValue', 'PermanentStat'), ('GetPermAV', 'PermanentStat'),
    ('GetBaseActorValue', 'BaseStat'), ('GetBaseAV', 'BaseStat'), ('GetAV', 'GetTES4ActorValue')])
def test_each_special_read_has_its_own_function(converter, command, function):
    """See: docs/fork/fo4_pipeline.md#permanent-stats"""
    out = _lines(converter, f'if Player.{command} Strength < 10\nendif')
    assert f'TES4Polyfill.{function}(Game.GetPlayer(), "Strength") < 10' in out


def test_weapon_in_list_tests_the_equipped_weapon(converter):
    """IsWeaponInList asks the list for the actor's equipped weapon."""
    out = _lines(converter, 'if VictimREF.IsWeaponInList GasList\nendif')
    assert 'GasList.HasForm(' in out and 'GetEquippedWeapon()' in out


def test_self_cast_to_actor_goes_through_object_reference(converter):
    """FO4 rejects `Self as Actor` in a script extending ObjectReference."""
    assert ScriptConverter._cast('Self', 'Actor') == '((Self as ObjectReference) as Actor)'


@pytest.mark.parametrize('source, papyrus, lists', [
    ('player.RemoveAllTypedItems LockerREF 1 0 40 NVHoldoutWeapons',
     'TES4Polyfill.RemoveAllTypedItems(Game.GetPlayer(), LockerREF, true, false, 40, TES4ItemType40, NVHoldoutWeapons)',
     {'TES4ItemType40', 'NVHoldoutWeapons'}),
    ('LockerREF.RemoveAllTypedItems player 1 1',
     'TES4Polyfill.RemoveAllTypedItems(LockerREF, Game.GetPlayer(), true, true, 0, None, None)', set()),
    ('RemoveAllTypedItems player 0 0 47',
     'TES4Polyfill.RemoveAllTypedItems(Self, Game.GetPlayer(), false, false, 47, TES4ItemType47, None)',
     {'TES4ItemType47'}),
])
def test_remove_all_typed_items_moves_the_type_list(converter, source, papyrus, lists):
    """RemoveAllTypedItems moves its type code's list, keeping the except list."""
    out = _lines(converter, source)
    assert out == papyrus
    assert {p for p, kind in converter.sc.property_refs.items() if kind == 'FormList'} == lists


def test_add_item_with_a_form_list_adds_every_form(converter, monkeypatch):
    """AddItem of a FLST goes through F3NV_Items.AddList (FO4's AddItem rejects lists); other items stay AddItem.
    See: docs/fork/fo4_pipeline.md#form-list-items
    """
    lists = {'nvlilyweapons': 'FLST', 'weap10mmpistol': 'WEAP'}
    monkeypatch.setattr(converter.xref, 'get_base_signature', lambda name: lists.get(name.lower(), ''))
    assert _lines(converter, 'LilyREF.AddItem NVLilyWeapons 1') == 'F3NV_Items.AddList(LilyREF, NVLilyWeapons, 1, false)'
    assert 'AddList' not in _lines(converter, 'LilyREF.AddItem Weap10mmPistol 1')


def test_remove_all_typed_items_unknown_type_stays_a_marker(converter):
    """A type code with no inventory list stays a note."""
    out = _lines(converter, 'player.RemoveAllTypedItems LockerREF 1 0 99')
    assert out.startswith(';NE: player.RemoveAllTypedItems') and 'TES4Polyfill' not in out


@pytest.mark.parametrize('source, papyrus', [
    ('if GetAnimAction == 2 && Cloaked == 1\nendif', 'If TES4_AnimAction(Self) == 2 && Cloaked == 1'),
    ('if Owner.GetAnimAction == 2 && Firing == 0\nendif', 'If TES4_AnimAction(Owner) == 2 && Firing == 0'),
])
def test_anim_action_reads_the_attack_listener(converter, source, papyrus):
    """GetAnimAction reads, and asks for, the attack listener on its actor."""
    assert _lines(converter, source, 'Actor').startswith(papyrus)
    assert converter.sc.uses_anim_action


def _tree(body: str):
    """The parsed script of one GameMode block holding `body`."""
    return parse(f'scn X\nbegin GameMode\n{body}\nend\n', Mode.SCRIPT)


@pytest.mark.parametrize('body, asked', [
    ('if GetAnimAction == 2\nendif', (True, False)),
    ('if GetAnimAction >= 2 && GetAnimAction <= 6\nendif', (True, True)),
    ('if Target.GetAnimAction == 7\nendif', (False, True)),
    ('if GetAnimAction != 13 || GetAnimAction == 2\nendif', (True, True)),
    ('set n to GetAnimAction', (True, True)),
    ('set n to 1', (False, False))])
def test_which_actions_a_script_asks_about(body, asked):
    """Attacks (2 to 6), other actions, or both for a range or a stored read."""
    assert _anim.reads(_tree(body)) == asked


def test_a_script_asking_only_for_a_block_hears_no_events(converter):
    """Its read goes to the shared helper: nothing registered, no OnAnimationEvent."""
    converter.sc.uses_anim_action = True
    merged, order = {}, []
    declared = '\n'.join(_anim.listen(converter, _tree('if Target.GetAnimAction == 7\nendif'), merged, order))
    assert 'Return TES4Polyfill.AnimAction(akRef)' in declared
    assert not merged and not order and 'Register' not in declared


def test_a_played_idle_is_recorded_only_where_a_script_asks(converter, monkeypatch):
    """PlayIdle puts its clip's length on the shared record once a script tests for 13, else stays the plain call."""
    converter.xref.edid_to_formid['burrow'], converter.xref.record_model['00000B01'] = '00000B01', 'burrow.kf'
    monkeypatch.setattr(_anim, 'sequence_seconds', lambda folder, model: {'burrow': 1.3333} if model else {})
    assert 'AnimPlayed' not in _lines(converter, 'PlayIdle Burrow', 'Actor')
    monkeypatch.setitem(_anim.anim_store.SHARED, 'idles', True)
    played = _lines(converter, 'PlayIdle Burrow', 'Actor')
    assert '.PlayIdle(Burrow)' in played and 'TES4Polyfill.AnimPlayed(Self, "PlayIdle", 1.3333)' in played
    assert 'AnimPlayed' not in _lines(converter, 'PlayIdle Unknown', 'Actor')


def test_an_idle_a_stand_in_creature_loops_ends_with_its_package(converter, monkeypatch):
    """PlayIdle of one is the shared helper's, on the actor named or the script's own; another stays the plain call.
    See: docs/fork/fo4_idles.md#creatures
    """
    monkeypatch.setattr(_anim, 'looping_idles', lambda folder: frozenset({'devour'}))
    assert 'TES4Polyfill.PlayLoopIdle(Self, Devour)' in _lines(converter, 'PlayIdle Devour', 'Actor')
    assert 'TES4Polyfill.PlayLoopIdle(DogREF, Devour)' in _lines(converter, 'DogREF.PlayIdle Devour')
    assert '.PlayIdle(NeckSnap)' in _lines(converter, 'PlayIdle NeckSnap', 'Actor')


def test_anim_action_listener_hears_attack_events(converter):
    """The listener registers for the attack events and holds 2 from a start to a stop."""
    converter.sc.uses_anim_action = True
    merged, order = {}, []
    declared = '\n'.join(_anim.listen(converter, _tree('if GetAnimAction == 2\nendif'), merged, order))
    heard = '\n'.join(merged[order[0]])
    assert order[0][0].startswith('Event OnAnimationEvent(')
    assert 'RegisterForAnimationEvent(akRef, "HitFrame")' in declared and 'Int Function TES4_AnimAction(' in declared
    assert 'TES4_AnimAct = 2' in heard and '"attackStop"' in heard and '"readyState"' in heard
    assert '"attackState"' not in heard + declared
    assert f'now - TES4_AnimStartedAt >= {_anim.ATTACK_SECONDS}' in declared


def test_anim_action_stays_inert_off_fallout4(monkeypatch):
    """Skyrim has no attack events to listen for: the read stays the inert 0."""
    monkeypatch.setenv('TES4SKYRIM_PAPYRUS_TARGET', 'skyrim')
    conv = ScriptConverter(CrossRefGraph())
    assert 'TES4_AnimAction' not in _lines(conv, 'if GetAnimAction == 2 && Cloaked == 1\nendif', 'Actor')
    assert not conv.sc.uses_anim_action


@pytest.mark.parametrize('source, papyrus', [
    ('refvar.SetForceSneak 1', 'F3NV_Extender.ForceSneak(refvar, true)'),
    ('SetForceSneak 0', 'F3NV_Extender.ForceSneak(Self, false)'),
    ('if GetForceSneak == 0\nendif', 'If !(F3NV_Extender.SneakForced(Self))'),
    ('if refvar.GetForceSneak\nendif', 'If F3NV_Extender.SneakForced(refvar)'),
])
def test_a_forced_sneak_is_the_actors_own_flag(converter, source, papyrus):
    """Both commands reach the flag Fallout 4 keeps an actor sneaking by."""
    assert papyrus in _lines(converter, source, 'Actor')


def test_creature_type_stays_in_an_and_guard(converter):
    """The boxing gloves' robot test keeps its place in the guard, as the type keyword (FNV_CreatureTypeRobot)."""
    source = 'If (BoxRef != PlayerRef) && (BoxRef.GetIsCreatureType 6 != 1)\nendif'
    out = _lines(converter, source, 'ActiveMagicEffect')
    assert 'BoxRef.HasKeyword(FNV_CreatureTypeRobot)' in out and ';NE:' not in out
    assert converter.sc.property_refs['FNV_CreatureTypeRobot'] == 'Keyword'


def test_equipped_object_reads_the_slot(converter):
    """GetEquippedObject 0 is the armor marked FNV_BipedSlot0; slot 5 is the weapon held."""
    out = _lines(converter, 'if (rNPC.GetEquippedObject 0 == 0 && rNPC.GetEquippedObject 5 == 0)\nendif', 'Quest')
    assert 'F3NV_Items.EquippedIn(' in out and 'FNV_BipedSlot0)' in out and '.GetEquippedWeapon()' in out
    assert converter.sc.property_refs['FNV_BipedSlot0'] == 'Keyword' and ';NE:' not in out


def test_equipped_object_of_a_biped_slot_is_armor(converter):
    """A variable set from GetEquippedObject 2 holds Armor; from slot 5, a Weapon."""
    calls = parse('scn X\nbegin GameMode\nset r to Player.GetEquippedObject 2\nset r to GetEquippedObject 5\nend')
    assert [_symbols.type_of_expr(s.value, lambda name: '') for s in calls.blocks[0].body] == ['Armor', 'Weapon']


def test_a_ref_copied_from_an_armor_variable_is_armor(converter):
    """TFJacketSCR: LastArmor is set only from CurrentArmor, which holds GetEquippedObject 2; both are Armor."""
    tree = parse('scn X\nref CurrentArmor\nref LastArmor\nbegin GameMode\nset CurrentArmor to GetEquippedObject 2\n'
                 'set LastArmor to CurrentArmor\nend')
    stmts = [st for block in tree.blocks for st in N.walk_stmts(block.body)]
    types = _symbols.resolve_ref_types(stmts, {'currentarmor', 'lastarmor'}, lambda name: '', lambda name: '')
    assert types == {'currentarmor': 'Armor', 'lastarmor': 'Armor'}


def test_an_equipped_armor_compares_to_a_base_record_directly(converter):
    """Player.GetEquippedObject 0 == aaTFHELMRobby compares the Armor itself; Armor has no GetBaseObject."""
    converter.xref.edid_to_formid['aatfhelmrobby'] = '0100ABCD'
    converter.xref.record_type['0100ABCD'] = 'ARMO'
    out = _lines(converter, 'if Player.GetEquippedObject 0 == aaTFHELMRobby\nendif', 'Quest')
    assert 'FNV_BipedSlot0) == aaTFHELMRobby' in out and 'GetBaseObject' not in out


def test_place_at_me_seven_places_the_players_base(converter):
    """PlaceAtMe 7 names the player's base NPC_ by FormID, as the GECK compiles it."""
    converter.xref.formid_to_edid['00000007'] = 'Player'
    out = _lines(converter, 'set Clone to MarkerREF.PlaceAtMe 7', 'Quest')
    assert 'PlaceAtMe(Game.GetPlayer().GetActorBase(), 1)' in out


def test_place_at_me_places_a_sounds_marker(converter):
    """PlaceAtMe of a SOUN names its marker in a Form property: Fallout 4 does not place a sound descriptor."""
    converter.xref.edid_to_formid['idlelp'] = '0100ABCD'
    converter.xref.record_type['0100ABCD'] = 'SOUN'
    out = _lines(converter, 'set sfx to MarkerREF.PlaceAtMe IdleLP', 'Quest')
    assert 'PlaceAtMe(TES4SoundMarker_IdleLP, 1)' in out
    assert converter.sc.property_refs['TES4SoundMarker_IdleLP'] == 'Form'


def test_a_slash_banner_is_a_comment():
    """A line of only slashes is a comment, not division."""
    tokens = tokenize('set arena to 9\n\n////////\nset x to a / b\n')
    assert [t.text for t in tokens if t.kind is TokenKind.OP and t.text == '/'] == ['/']
    assert any(t.kind is TokenKind.COMMENT and t.text == ';////////' for t in tokens)


def test_heading_plus_ninety_adds_to_the_heading(converter):
    """`GetHeadingAngle x +90` adds 90; a lone `+1` is just 1."""
    out = _lines(converter, 'set angle to GetHeadingAngle combattarget +90', 'ObjectReference')
    assert 'GetHeadingAngle(combattarget) + 90' in out
    assert _lines(converter, 'set n to +1', 'Quest').endswith('n = 1')


def test_a_form_handle_is_cast_for_reference_calls(converter):
    """A Form parameter is cast before MoveTo and Disable (TFMoveToDumpCellFUNCTION)."""
    converter.sc.var_types['rref'] = 'Form'
    assert '(rRef as ObjectReference).MoveTo(DumpMarker)' in _lines(converter, 'rRef.MoveTo DumpMarker', 'Quest')
    assert '(rRef as ObjectReference).Disable()' in _lines(converter, 'rRef.Disable', 'Quest')


def test_a_form_declared_as_another_type_is_cast_for_the_function():
    """TFGenericScript declares its quest Quest; the function takes its script type."""
    text = 'Quest Property TFGenericQuest Auto Const\nForm Property Other Auto Const\n'
    forms = [('TFGenericQuest', 'FALLOUTNV_TFGenericScript'), ('Other', 'Form')]
    assert _udf4.passed(text, forms) == ['TFGenericQuest as FALLOUTNV_TFGenericScript', 'Other']


def test_a_form_two_scripts_type_apart_is_passed_through_form():
    """Papyrus casts no ImageSpaceModifier to an ObjectReference, or back."""
    assert record_type_to_papyrus('IMAD') == 'ImageSpaceModifier'
    text = 'ImageSpaceModifier Property NightISFX Auto Const\nObjectReference Property Goo Auto Const\n'
    forms = [('NightISFX', 'ObjectReference'), ('Goo', 'Actor')]
    assert _udf4.passed(text, forms) == ['(NightISFX as Form) as ObjectReference', 'Goo as Actor']


def test_a_recipe_category_is_typed_as_the_keyword_it_becomes():
    """The import writes FNV's RCCT as a KYWD (JSawyer Ultimate's null category)."""
    assert record_type_to_papyrus('RCCT') == 'Keyword'


def test_dlc_installed_asks_for_the_plugin(converter):
    """IsDLCInstalled "Tribal Pack" asks whether TribalPack.esm is loaded."""
    out = _lines(converter, 'if (Once && IsDLCInstalled "Tribal Pack" != 1)\nendif', 'Quest')
    assert 'Game.IsPluginInstalled("TribalPack.esm")' in out and ';NE:' not in out


def _trigger_graph(sctx: str) -> CrossRefGraph:
    """A graph with `CodeBoxREF` placed from a base carrying script `CodeBoxScript` of source `sctx`."""
    xref = CrossRefGraph()
    xref.trigger_blocks = {'codeboxscript': authored_trigger_blocks(sctx)}
    xref.script_formid_to_edid['00000A01'] = 'CodeBoxScript'
    xref.edid_to_formid['codeboxref'] = '00000B01'
    xref.record_base['00000B01'] = '00000C01'
    xref.record_scri['00000C01'] = '00000A01'
    return xref


def test_enter_trigger_calls_the_scripts_entry_event(monkeypatch):
    """EnterTrigger runs the trigger script's own OnTriggerEnter (escaped SCTX, as exported)."""
    monkeypatch.setenv('TES4SKYRIM_PAPYRUS_TARGET', 'fallout4')
    conv = ScriptConverter(_trigger_graph(r'scn CodeBoxScript\r\nbegin OnTriggerEnter player\r\nend'))
    out = _lines(conv, 'CodeBoxREF.EnterTrigger Player')
    assert f'(CodeBoxREF as {papyrus_script_name("CodeBoxScript")}).OnTriggerEnter(' in out


def test_enter_trigger_leaves_an_ontrigger_script_inert(monkeypatch):
    """An OnTrigger body waits on a leave event a forced entry never sends, so it stays a marker."""
    monkeypatch.setenv('TES4SKYRIM_PAPYRUS_TARGET', 'fallout4')
    conv = ScriptConverter(_trigger_graph(r'scn CodeBoxScript\r\nbegin OnTrigger player\r\nend'))
    out = _lines(conv, 'CodeBoxREF.EnterTrigger Player')
    assert 'OnTriggerEnter(' not in out and ';NE: TODO: CodeBoxREF.EnterTrigger' in out


def test_a_backslash_in_a_string_is_doubled(converter):
    """TES4 strings have no escapes; Papyrus reads a backslash as one."""
    out = _lines(converter, r'set sPath to "TheFrontier\TFDC\"', 'Quest')
    assert out.endswith(r'"TheFrontier\\TFDC\\"')
    built = _lines(converter, r'set sPath to sv_Construct "TheFrontier\TFDC\%z" sEDID', 'Quest')
    assert r'"TheFrontier\\TFDC\\" + (' in built


def test_set_vats_target_calls_f3nv_combat_native(converter):
    """SetVatsTarget emits F3NV_Combat.SetVATSTarget with ref and flag."""
    assert _lines(converter, 'SetVatsTarget 1', 'ObjectReference') == 'F3NV_Combat.SetVATSTarget(Self, true)'
    assert _lines(converter, 'TrapRef.SetVatsTarget 0', 'Quest') == 'F3NV_Combat.SetVATSTarget(TrapRef, false)'
