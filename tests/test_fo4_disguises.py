"""FNV disguises on FO4: faction outfits keep their equip scripts, their quest joins the build, the pulse spell
converts, and DropMe drops.

See: docs/fork/fo4_pipeline.md#disguises
"""

import collections
import struct
from types import SimpleNamespace

from fo4_import.spike.creature_gear import CreatureGear
from fo4_import.spike import equipment as E
from fo4_import.spike import items as IT
from fo4_import.spike import quest_scope as QS
from fo4_import.spike import replacements as RP
from fo4_import.spike import script_effects as SE
from fo4_import.spike.weapon_routes import WeaponRoutes
from script_convert.converter import ScriptConverter
from script_convert.cross_ref import CrossRefGraph
from script_convert.target import STANDINGS_PROPERTY
from record_convert.base.plugin_reader import subrecords


def _writer(written: list, keys: 'list | None' = None) -> SimpleNamespace:
    """A plugin writer stub keeping (signature, record) in `written`, (key, legacy) asked for in `keys`."""
    def derive(site, key, legacy=None):
        """An id of `legacy`, else `key`, as the ledger hashes it."""
        (keys if keys is not None else []).append((key, legacy))
        return 0x01000000 + len(str(legacy or key))
    return SimpleNamespace(derive_formid=derive, add_record=lambda sig, rec: written.append((sig, rec)))


def test_an_outfit_copy_carries_fnv_s_own_script_after_its_editor_id():
    """NCR Trooper Fatigues on FO4's clothes keep NCRFactionOutfitWarningScript (OnEquipped/OnUnequipped); the
    template's own VMAD stays dropped."""
    dnam = bytearray(132)
    dnam[E.DNAM_ANIM] = 1
    template = [(b'EDID', b'BaseballBat\0'), (b'VMAD', b'theirs'), (b'FULL', struct.pack('<I', 1)),
                (b'DNAM', bytes(dnam))]
    written, attached, marked = [], [], []
    scripts = SimpleNamespace(vmad=lambda scpt: attached.append((scpt, list(marked))) or b'ours', name=lambda s: None)
    builder = SimpleNamespace(counts=collections.Counter(), keywords={E.FEATURED: 0},
                              type_keywords=SimpleNamespace(of=lambda fnv: []),
                              writer=_writer(written), scripts=scripts,
                              items=SimpleNamespace(writing=lambda fnv, fid: marked.append((fnv, fid))))
    eq = E.Equipment.__new__(E.Equipment)
    eq.gear = CreatureGear(None)
    eq.builder, eq.fnv, eq.vanilla, eq.by_anim, eq.strings = builder, {}, {'BaseballBat': template}, {}, {1: b'Bat'}
    eq.table = {'WeapScripted': RP.Replacement('Fallout4.esm', 'BaseballBat', 'stats')}
    eq.routes = WeaponRoutes(eq.table, (), collections.Counter())
    eq.weapon_mods = eq.ammo_mods = SimpleNamespace(wire=lambda fnv, subs: subs)
    eq.weight_speed = SimpleNamespace(on=False, keywords=lambda weight: [])
    eq.masters = SimpleNamespace(subs=lambda fnv, rec: None)
    eq.condition = SimpleNamespace(wire=lambda fnv, fid, subs: subs)
    eq.fired, eq.reach_scale, eq.enchantments, eq.ahead = {}, 1.0, {}, {'WEAP'}
    eq.melee = SimpleNamespace(keywords=lambda rec, template: {})
    eq.vats = SimpleNamespace(apply=lambda rec, dnam, template: template.get(b"CRDT", b""))
    eq.guns = SimpleNamespace(default_only=lambda subs: None)
    eq.weap(1, {'EditorID': 'WeapScripted', 'FULL': 'Bat', 'SCRI': '0012B03C', 'FormID': '00000001',
                'Signature': 'WEAP'})
    subs = list(subrecords(written[0][1][24:]))
    assert [s for s, _ in subs][:2] == [b'EDID', b'VMAD'] and dict(subs)[b'VMAD'] == b'ours'
    assert attached == [(0x12B03C, [(1, 0x01000001)])]


def test_a_weapon_s_hit_script_names_the_weapon_while_it_is_written(monkeypatch):
    """The Mean Sonofabitch's knockdown names its sledge; the script goes to its effect, not the weapon."""
    marked, sledge = [], {'SCRI': '00143FB2', 'FormID': '0013E4DE', 'Signature': 'WEAP'}
    eq = E.Equipment.__new__(E.Equipment)
    eq.gear = CreatureGear(None)
    eq.builder = SimpleNamespace(writer=_writer([]), items=SimpleNamespace(writing=lambda fnv, fid: marked.append(fnv)))
    monkeypatch.setattr(eq, '_on_hit', lambda rec: 'Knockdown')
    assert eq._script(sledge) == [] and marked == [0x13E4DE]


def test_a_weapon_is_named_by_its_enchantment_s_script_while_it_is_written():
    """WeapSuperSledgeMeanie has no script of its own, its enchantment's knockdown names it; a creature's built-in
    weapon never reads as an item."""
    marked = []
    eq = E.Equipment.__new__(E.Equipment)
    eq.gear = SimpleNamespace(made={0x2B})
    eq.builder = SimpleNamespace(writer=_writer([]), items=SimpleNamespace(writing=lambda fnv, fid: marked.append(fnv)))
    recs = [{'FormID': fid, 'Signature': 'WEAP', 'EITM': '0013E53F'} for fid in ('0013E540', '0000002B')]
    assert [eq._script(rec) for rec in recs] == [[], []]
    assert marked == [0x13E540]


def test_an_item_s_own_script_names_the_item_while_it_is_written():
    """MQ04RollingPinScript names MQ04RollingPin: the fill reads the FormID the item is being written as."""
    written, seen = [], []
    builder = SimpleNamespace(counts=collections.Counter(), writer=_writer(written), fnv_id=lambda fid: 0x0200002A)
    items = IT.Items(builder, {0x2A: ('MISC', {'EditorID': 'Pin', 'FormID': '0000002A'})}, {})
    items.makers = {'MISC': lambda fnv, rec: items._write('MISC', lambda fid: seen.append(items.item(0x2A)) or bytes(24), rec)}
    assert items.item(0x2A) == 0x0200002A and seen == [0x0200002A]


def test_an_outfit_s_script_names_the_list_that_holds_the_outfit():
    """Two outfits of one faction list each read the list, whichever the build makes first."""
    seen = {}
    builder = SimpleNamespace(counts=collections.Counter(), writer=_writer([]), fnv_id=lambda fid: 0x02000000 | int(fid, 16))
    records = {n: ('ARMO', {'EditorID': f'Outfit{n}', 'FormID': f'{n:08X}'}) for n in (0x2A, 0x2B)}
    records[0x30] = ('FLST', {'EditorID': 'Gear', 'FormID': '00000030', 'LNAMCount': '2', 'LNAM[0]': '0000002A',
                              'LNAM[1]': '0000002B'})
    items = IT.Items(builder, records, {})

    def outfit(fnv, _rec):
        """An armor maker filling a script that names the list."""
        items.writing(fnv, 0x01000000 | fnv)
        seen[fnv] = items.by_name('Gear')
        return 0x01000000 | fnv

    items.makers = {'ARMO': outfit}
    assert items.item(0x2A) == 0x0100002A and seen == {0x2A: 0x02000030, 0x2B: 0x02000030}


def test_quest_scope_follows_what_actors_and_containers_carry():
    """An actor's inventory, its leveled entries and an inventory template reach an item; a template that does not
    give the inventory, and loose records, do not."""
    scope = QS.QuestScope.__new__(QS.QuestScope)
    npc = {'Item[0].FormID': '00000010', 'Item[0].Count': '1', 'ACBS.TemplateFlags': str(QS.USE_INVENTORY),
           'TPLT.Template': '00000030'}
    scope.holds = {0x1: QS._holds(npc), 0x10: QS._holds({'Entry[0].FormID': '00000020', 'Entry[0].Level': '1'}),
                   0x30: QS._holds({'Item[0].FormID': '00000031'}),
                   0x2: QS._holds({'ACBS.TemplateFlags': '1', 'TPLT.Template': '00000040'}),
                   0x40: QS._holds({'Item[0].FormID': '00000041'})}
    assert scope._held({0x1}) == {0x10, 0x20, 0x30, 0x31}
    assert scope._held({0x2}) == set()


#: FNV's own cast of the pulse, and the caster's cast its comment keeps (DisguiseFactionQuestScript).
QUEST_SCRIPT = ';DisguiseFactionPulseCasterREF.Cast DisguiseFactionPulseActorEffect Player\r\n' \
               '\tPlayer.CIOS DisguiseFactionPulseActorEffect\r\n'


def _effects(builder, texts: tuple = (QUEST_SCRIPT,)) -> SE.ScriptEffects:
    """ScriptEffects over FNV's disguise pulse (DisguiseFactionPulseActorEffect; its effect allows Self, Touch and
    Target, FNV flags 0x70) and a non-script effect, cast by script `texts`."""
    fx = SE.ScriptEffects.__new__(SE.ScriptEffects)
    fx.builder, fx.made, fx.made_effects, fx.families = builder, {}, {}, {}
    fx.self_cast = SE.self_cast_spells(texts)
    fx.templates = ({b'DATA': bytes(152), b'ETYP': b'\x44\x3f\x01\x00'}, {b'ETYP': b'\x44\x3f\x01\x00'},
                    {b'DATA': b'\x10\x00\x20\x04' + bytes(148)})
    fx.effects = {'DisguiseFactionPulseEffect': {'EditorID': 'DisguiseFactionPulseEffect', 'FormID': '001411A2',
                                                 'DATA.Flags': '119', 'DATA.AssocItem': '001411A4', 'FULL': 'Pulse'}}
    pulse = {'EditorID': 'DisguiseFactionPulseActorEffect', 'FormID': '001413D1', 'FULL': 'Disguise Faction Pulse',
             'SPIT.Type': '0', 'SPIT.Flags': '96', 'EffectCount': '1', 'Effect[0].EFID': 'DisguiseFactionPulseEffect',
             'Effect[0].Magnitude': '1', 'Effect[0].Area': '25', 'Effect[0].Duration': '5', 'Effect[0].Type': 'Touch',
             'Effect[0].ConditionCount': '0'}
    fx.spells = {'disguisefactionpulseactoreffect': pulse,
                 'restorehealth': {**pulse, 'Effect[0].EFID': 'RestoreHealth', 'EditorID': 'RestoreHealth'}}
    fx.by_family = {'tes4fx_disguisefactionpulseeffect': fx.effects['DisguiseFactionPulseEffect']}
    return fx


def _pulse(texts: tuple = (QUEST_SCRIPT,), area: str = '25') -> tuple:
    """(effects, records written, derive_formid (key, legacy) asks) after converting the pulse of `area`, cast by
    `texts`."""
    written, keys = [], []
    scripts = SimpleNamespace(name=lambda scpt: 'FALLOUTNV_DisguiseFactionPulseScript', vmad=lambda scpt: b'vmad')
    builder = SimpleNamespace(counts=collections.Counter(), writer=_writer(written, keys), scripts=scripts,
                              fnv_id=lambda fid: 0x02000000 | int(fid, 16))
    fx = _effects(builder, texts)
    fx.spells['disguisefactionpulseactoreffect']['Effect[0].Area'] = area
    assert fx.spell('DisguiseFactionPulseActorEffect') == 0x021413D1 == fx.spell('disguisefactionpulseactoreffect')
    return fx, written, keys


def test_a_spell_s_own_script_names_the_spell_while_it_is_written():
    """Zeta's teleport effect takes its own spell off its bearer: the script's fill reads the spell's FormID."""
    seen = []
    scripts = SimpleNamespace(name=lambda scpt: 'FALLOUT3_Teleport',
                              vmad=lambda scpt: seen.append(fx.spell('disguisefactionpulseactoreffect')) or b'vmad')
    fx = _effects(SimpleNamespace(counts=collections.Counter(), writer=_writer([]), scripts=scripts,
                                  fnv_id=lambda fid: 0x02000000 | int(fid, 16)))
    assert fx.spell('DisguiseFactionPulseActorEffect') == 0x021413D1 and seen == [0x021413D1]


def _deliveries(written: list) -> tuple:
    """(effect's, spell's) FO4 delivery of the pulse's records written."""
    (_, _), (_, mgef), (_, spel) = written
    return (struct.unpack_from('<I', dict(subrecords(mgef[24:]))[b'DATA'], SE.CAST_AT + 4)[0],
            struct.unpack_from('<IIIfII', dict(subrecords(spel[24:]))[b'SPIT'])[5])


def test_the_disguise_pulse_fnv_casts_on_self_is_a_cloak_of_the_script_effect():
    """FNV's pulse (Touch, area 25, 5 s, scripted; `Player.CIOS`) keeps its id as a fire-and-forget Self spell of one
    cloak (DetectLifeChem's DATA, area 25, 5 s) whose inner spell (concentration, aimed) carries the Script effect:
    the converted script, FNV's magnitude, duration and flags, no area; the effect keeps its Touch key's id.
    See: docs/fork/fo4_pipeline.md#cast-on-self
    """
    fx, written, keys = _pulse()
    (_, kywd), (_, mgef), (_, inner), (_, cloak), (_, spel) = written
    effect = dict(subrecords(mgef[24:]))
    assert dict(subrecords(kywd[24:]))[b'EDID'] == b'TES4FX_disguisefactionpulseeffect\0'
    assert effect[b'KWDA'] == kywd[12:16] and fx.family_named('TES4FX_DisguiseFactionPulseEffect') == fx.family(
        'DisguiseFactionPulseEffect')
    assert effect[b'VMAD'] == b'vmad' and struct.unpack_from('<I', effect[b'DATA'])[0] == 0x7
    aimed = (SE.CONCENTRATION, SE.DELIVERY['Target'])
    assert struct.unpack_from('<II', effect[b'DATA'], SE.CAST_AT) == aimed
    inner_spell = dict(subrecords(inner[24:]))
    assert struct.unpack_from('<IIIfII', inner_spell[b'SPIT'])[4:] == aimed
    assert struct.unpack_from('<I', inner_spell[b'SPIT'], 4)[0] == SE.MANUAL_COST | SE.CLOAKED_SPELL_FLAGS
    assert inner_spell[b'EFID'] == mgef[12:16] and struct.unpack('<fII', inner_spell[b'EFIT']) == (1.0, 0, 5)
    cloak_effect = dict(subrecords(cloak[24:]))
    assert b'VMAD' not in cloak_effect and struct.unpack_from('<II', cloak_effect[b'DATA']) == (0x04200010, 0)
    assert struct.unpack_from('<I', cloak_effect[b'DATA'], SE.ASSOC_AT)[0] == struct.unpack_from('<I', inner, 12)[0]
    assert struct.unpack_from('<II', cloak_effect[b'DATA'], SE.CAST_AT) == (SE.FIRE_AND_FORGET, 0)
    spell = dict(subrecords(spel[24:]))
    cost, flags, kind, _, cast, delivery = struct.unpack_from('<IIIfII', spell[b'SPIT'])
    assert (cost, flags, kind, cast, delivery) == (0, SE.MANUAL_COST | 0x200000, 0, SE.FIRE_AND_FORGET, 0)
    assert struct.unpack('<fII', spell[b'EFIT']) == (25.0, 25, 5) and spell[b'EFID'] == cloak[12:16]
    assert ('DisguiseFactionPulseEffect 2 2', ('DisguiseFactionPulseEffect 1 1', 'DisguiseFactionPulseEffect 1 0')) \
        in keys
    assert ('DisguiseFactionPulseActorEffect spell', None) in keys
    assert ('DisguiseFactionPulseActorEffect effect', None) in keys


def test_a_pulse_some_script_casts_with_cast_or_without_area_stays_touch():
    """A spell also cast with Cast at a target, cast only in a comment, or of no area keeps FNV's Touch and key."""
    assert _deliveries(_pulse((QUEST_SCRIPT, 'MyRef.Cast DisguiseFactionPulseActorEffect Player'))[1]) == (1, 1)
    assert _deliveries(_pulse(('; Player.CIOS DisguiseFactionPulseActorEffect',))[1]) == (1, 1)
    _, written, keys = _pulse(area='0')
    assert _deliveries(written) == (1, 1) and ('DisguiseFactionPulseEffect 1 1', None) in keys


def test_self_cast_spells_are_those_every_cast_names_with_cios():
    """CIOS / CastImmediateOnSelf only; not Cast, a comment, or a word ending in Cast."""
    texts = ('player.cios A\r\nCastImmediateOnSelf B ; Cast C\r\n', 'X.CIOS C\nRef.Cast D Player\nCIOS D',
             'set PulseCast E to 1\nCIOS E')
    assert SE.self_cast_spells(texts) == {'a', 'b', 'c', 'e'}


def test_a_self_cast_area_spell_cloaks_even_without_the_mgef_self_flag():
    """Honest Hearts' NVDLC02DarkDaturaAttackSpell (Touch, area, MGEF DATA.Flags 0x20 lacking Self) still cloaks when
    every script cast is CastImmediateOnSelf."""
    written, keys = [], []
    scripts = SimpleNamespace(name=lambda scpt: 'FALLOUTNV_Datura', vmad=lambda scpt: b'vmad')
    builder = SimpleNamespace(counts=collections.Counter(), writer=_writer(written, keys), scripts=scripts,
                              fnv_id=lambda fid: 0x02000000 | int(fid, 16))
    fx = _effects(builder, ('Ambusher.CastImmediateOnSelf DisguiseFactionPulseActorEffect',))
    fx.effects['DisguiseFactionPulseEffect']['DATA.Flags'] = '32'
    assert fx.spell('DisguiseFactionPulseActorEffect') == 0x021413D1
    assert [sig for sig, _ in written] == ['KYWD', 'MGEF', 'SPEL', 'MGEF', 'SPEL']
    assert struct.unpack_from('<IIIfII', dict(subrecords(written[-1][1][24:]))[b'SPIT'])[5] == SE.DELIVERY['Self']


def test_a_cloak_does_not_claim_a_legacy_key_still_used_by_a_non_cloak():
    """LegateKnockdownSpell2 shares LegateKnockdownEffect2 (Touch) with VLegateSwordEffect; the cloak omits that
    live (1, 1) pair from legacy so both MGEFs keep distinct FormIDs (#230)."""
    written, keys = [], []
    scripts = SimpleNamespace(name=lambda scpt: 'FALLOUTNV_Legate', vmad=lambda scpt: b'vmad')
    builder = SimpleNamespace(counts=collections.Counter(), writer=_writer(written, keys), scripts=scripts,
                              fnv_id=lambda fid: 0x02000000 | int(fid, 16))
    fx = _effects(builder)
    fx.live_effects = {('DisguiseFactionPulseEffect', SE.FIRE_AND_FORGET, SE.DELIVERY['Touch'])}
    assert fx.spell('DisguiseFactionPulseActorEffect') == 0x021413D1
    assert ('DisguiseFactionPulseEffect 2 2', ('DisguiseFactionPulseEffect 1 0',)) in keys


def test_a_spell_with_another_effect_converts_as_a_consumables_unless_an_ability():
    """An ability with any other effect is left out; a plain spell takes its effects as a consumable's (fire and
    forget, on self); one none of whose effects converts is counted, not made."""
    written, pairs = [], {'RestoreHealth': [b'EFIDheal']}
    effects = SimpleNamespace(pairs=lambda rec: pairs.get(rec['EditorID'], []), when_ready=lambda write: write(),
                              subs=lambda rec, pairs: b''.join(pairs))
    builder = SimpleNamespace(counts=collections.Counter(), writer=_writer(written), consumables=SimpleNamespace(
        effects=effects), scripts=SimpleNamespace(name=lambda scpt: 'X'), fnv_id=lambda fid: 0x02000000 | int(fid, 16))
    fx = _effects(builder)
    fx.spells['ability'] = {**fx.spells['restorehealth'], 'EditorID': 'Ability', 'SPIT.Type': '4'}
    fx.spells['nothing'] = {**fx.spells['restorehealth'], 'EditorID': 'Nothing'}
    assert fx.spell('Ability') is None and builder.counts['SPEL left out (not all unconditioned script effects)'] == 1
    assert fx.spell('Nothing') is None and builder.counts['SPEL left out (no effect converts)'] == 1
    assert fx.spell('RestoreHealth') == 0x021413D1 and written[-1][1].endswith(b'EFIDheal')
    spit = written[-1][1][written[-1][1].index(b'SPIT') + 6:][:36]
    assert struct.unpack('<IIIfII', spit[:24])[4:] == (SE.FIRE_AND_FORGET, SE.DELIVERY['Self'])


def test_a_sniffers_assault_alarm_keeps_its_victim_and_its_faction():
    """`SendAssaultAlarm Player NCRFactionNV` passes the faction on (it picks the victim); a named victim is kept; both
    carry the Track Crime list the assault rule walks.
    See: docs/reference/fallout_crime_and_aggression.md#send-assault-alarm
    """
    src = ('scn T\nbegin OnStartCombat Player\n  sendAssaultAlarm Player NCRFactionNV\n'
           '  KimREF.sendAssaultAlarm KimREF\nend\n')
    out = ScriptConverter(CrossRefGraph()).convert_standalone('T', src, 'Actor', 'T')
    lists = 'TES4TrackCrimeFactions, TES4PlayerEnemyFactions)'
    assert f'TES4AssaultAlarm(Self, Game.GetPlayer(), NCRFactionNV, {lists}' in out
    assert f'TES4AssaultAlarm(KimREF, KimREF, None, {lists}' in out
    assert 'Faction Property NCRFactionNV' in out and 'FormList Property TES4PlayerEnemyFactions' in out
    assert 'FormList Property TES4TrackCrimeFactions' in out


def test_fallout4_assault_alarms_record_their_crime_and_the_players_alarm_stop_clears_enmity(monkeypatch):
    """On Fallout 4 SendAssaultAlarm goes through the standings quest, which records the crime's length;
    player.StopCombatAlarmOnActor clears the player-enemy list too, another actor's only its alarms.
    See: docs/reference/fallout_crime_and_aggression.md#how-long
    """
    monkeypatch.setenv('TES4SKYRIM_PAPYRUS_TARGET', 'fallout4')
    src = ('scn T\nbegin OnStartCombat Player\n  sendAssaultAlarm Player NCRFactionNV\n'
           '  player.StopCombatAlarmOnActor\n  KimREF.StopCombatAlarmOnActor\nend\n')
    out = ScriptConverter(CrossRefGraph()).convert_standalone('T', src, 'Actor', 'T')
    assert f'{STANDINGS_PROPERTY}.AssaultAlarm(Self, Game.GetPlayer(), NCRFactionNV)' in out
    assert f'F3NV_FalloutStandings Property {STANDINGS_PROPERTY}' in out
    assert 'TES4_FalloutCrime.TES4StopAlarm(Game.GetPlayer(), TES4PlayerEnemyFactions)' in out
    assert 'TES4_FalloutCrime.TES4StopAlarm(KimREF, TES4PlayerEnemyFactions)' in out
    assert 'FormList Property TES4PlayerEnemyFactions' in out and 'TODO' not in out


def test_dropme_drops_the_scripted_item():
    """DropMe (a companion refusing faction armor) is the item's Drop()."""
    src = 'scn T\nbegin OnAdd\n  DropMe\nend\n'
    out = ScriptConverter(CrossRefGraph()).convert_standalone('T', src, 'ObjectReference', 'T')
    assert 'Drop()' in out and 'TODO' not in out
