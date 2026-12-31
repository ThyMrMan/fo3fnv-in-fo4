"""Dialogue conversion: DIAL categories and subtypes, AddTopic unlocks and NPC conversation chains."""

import struct

import pytest

from record_convert.dialogue.converter import (DIAL_TYPE_COMBAT, DIAL_TYPE_CONVERSATION,
                                            DIAL_TYPE_DETECTION, DIAL_TYPE_MISC,
                                            DIAL_TYPE_PERSUASION, DIAL_TYPE_SERVICE, _EDID_SUBTYPE,
                                            classify_topic, should_skip_dial)
from record_convert.dialogue.say_topics import ENGINE_TARGET, build_say_topic_dispositions


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _tes4_ctda(type_byte=0x00, comp=0x3F800000, func=72, p1=0, p2=0) -> bytes:
    """24-byte TES4 CTDA."""
    return struct.pack('<B3xIHHII4x', type_byte, comp, func, 0, p1, p2)


# ---------------------------------------------------------------------------
# CTDA conversion
# ---------------------------------------------------------------------------

class TestCTDAConversion:
    def test_engine_fired_say_topic_disposition(self):
        """A plain `Say Attack` must not strip the combat topic's target tests."""
        by_type = {'DIAL': [{'FormID': '000000DC', 'EditorID': 'Attack'}],
                   'SCPT': [{'SCTX': 'begin OnStartCombat\n\tSay Attack\nend'}]}
        assert build_say_topic_dispositions(by_type) == {0xDC: ('drop', None)}
        assert build_say_topic_dispositions(by_type, frozenset({0xDC})) == {
            0xDC: ENGINE_TARGET}


# ---------------------------------------------------------------------------
# DIAL
# ---------------------------------------------------------------------------

class TestDIAL:
    def test_classify_categories_in_engine_range(self):
        for edid in list(_EDID_SUBTYPE) + ['SomeCustomTopic', '']:
            for dtype in range(7):
                cat, sub, snam, _bark = classify_topic(edid, dtype)
                assert 0 <= cat <= 7, f"{edid}/{dtype}: category {cat}"
                assert len(snam) == 4
                assert 0 <= sub <= 102

    def test_classify_type_fallbacks(self):
        assert classify_topic('Foo', DIAL_TYPE_COMBAT)[3] is True
        assert classify_topic('Foo', DIAL_TYPE_DETECTION)[0] == 5
        assert classify_topic('Foo', DIAL_TYPE_MISC)[0] == 7
        cat, sub, snam, bark = classify_topic('Foo', DIAL_TYPE_CONVERSATION)
        assert (cat, sub, snam, bark) == (0, 0, b'CUST', False)

    def test_should_skip(self):
        assert should_skip_dial({'DATA.Type': str(DIAL_TYPE_PERSUASION)})
        assert should_skip_dial({'DATA.Type': str(DIAL_TYPE_SERVICE)})
        assert should_skip_dial({'DATA.Type': '0', 'EditorID': 'ANY'})
        assert should_skip_dial({'DATA.Type': '0', 'EditorID': 'TestFoo'})
        assert not should_skip_dial({'DATA.Type': '0', 'EditorID': 'Rumors'})

    def test_emotion_response_topics_are_not_converted(self):
        """Oblivion's emotion-response channels have no Skyrim equivalent.

        The engine picks these after a player line to voice the NPC's reaction;
        Skyrim has no such channel, so converting them produced player-visible
        topics ("SadGeneral", "AngerReceive", ...) hanging off every greeting.
        """
        for edid in ('SadGeneral', 'QuestionGeneral', 'FearGeneral',
                     'AngerReceive', 'HappyReceive', 'SurpriseReceive',
                     'FollowupNegative', 'FollowupPositive', 'AnswerNegative',
                     'AnswerPositive', 'AnswerStatus', 'NeutralReceive',
                     'Question'):
            assert should_skip_dial(
                {'DATA.Type': str(DIAL_TYPE_CONVERSATION), 'EditorID': edid}), \
                f'{edid} should not be converted'

        # Rumors is the ONE Oblivion conversation channel Skyrim does have
        # (subtype 2 RUMO), so it must still convert...
        assert not should_skip_dial(
            {'DATA.Type': str(DIAL_TYPE_CONVERSATION),
             'EditorID': 'INFOGENERAL'})
        # ...and CharGenEmperor sits inside the emotion block's FormID range
        # (0002410E..0002411C) but is a real main-quest conversation. This is
        # why the skip list names topics instead of skipping the range.
        assert not should_skip_dial(
            {'DATA.Type': str(DIAL_TYPE_CONVERSATION),
             'EditorID': 'CharGenEmperor'})


# ---------------------------------------------------------------------------
# QUST
# ---------------------------------------------------------------------------


class TestFalloutConditions:
    """A 28-byte CTDA is Fallout's: function remapped, Run On carried.

    See docs/commentary/record_convert_conditions.md#fallout-ctda.
    """

    def test_objective_tests_are_mirrored_for_own_quests(self):
        """Only the tested states of the plugin's own quests get globals."""
        from record_convert.base.objectives_falloutnv import objective_script_globals
        cond = struct.pack('<B3xfHHIIII', 0, 1.0, 421, 0, 0x104C1C, 40, 0, 0).hex()
        other = struct.pack('<B3xfHHIIII', 0, 1.0, 420, 0, 0x999999, 5, 0, 0).hex()
        by_type = {'QUST': [{'FormID': '00104C1C', 'EditorID': 'VCG01'}],
                   'INFO': [{'Condition[0].Raw': cond, 'Condition[1].Raw': other}]}
        assert objective_script_globals(by_type) == {
            ('vcg01', 40): {'Shown': 'TES4ObjShown_VCG01_40'}}
        button, option = ({f'{part}[1].Condition[0].Raw': struct.pack('<B3xfHHIIII', 0, 1.0, 421, 0, 0x104C1C, n, 0, 0).hex()}
                          for part, n in (('Button', 15), ('Item', 30)))
        assert set(objective_script_globals({**by_type, 'MESG': [button], 'TERM': [option]})) == {
            ('vcg01', 40), ('vcg01', 15), ('vcg01', 30)}


# ---------------------------------------------------------------------------
# Quest ownership + per-INFO gating (build_dialog_groups)
# ---------------------------------------------------------------------------


class TestAddTopicUnlocks:
    """AddTopic visibility -> unlock globals. Oblivion only shows a topic once
    it has been ADDED (data Add-Topics list, AddTopic script command, or a
    spoken line mentioning the topic's name). Skyrim has no AddTopic, so the
    conversion gates each explicitly-added topic on a GLOB the revealing
    fragments set."""

    def _by_type(self):
        return {
            'QUST': [
                {'FormID': '000A0001', 'EditorID': 'FGQuest',
                 'DATA.Flags': '1', 'StageCount': '1',
                 'Stage[0].Index': '10', 'Stage[0].LogCount': '1',
                 'Stage[0].Log[0].Flags': '0',
                 'Stage[0].Log[0].Text': 'Journal.',
                 'Stage[0].Log[0].ResultScript': 'AddTopic stageTopic'},
            ],
            'DIAL': [
                {'FormID': '000B0001', 'EditorID': 'contract',
                 'DATA.Type': '0', 'QuestCount': '1', 'Quest[0]': '000A0001',
                 'FULL': 'Contract'},
                {'FormID': '000B0002', 'EditorID': 'ratsTOPIC',
                 'DATA.Type': '0', 'QuestCount': '1', 'Quest[0]': '000A0001',
                 'FULL': 'Rats'},
                {'FormID': '000B0003', 'EditorID': 'choiceTopic',
                 'DATA.Type': '1', 'QuestCount': '1', 'Quest[0]': '000A0001',
                 'FULL': 'A choice'},
                {'FormID': '000B0004', 'EditorID': 'stageTopic',
                 'DATA.Type': '0', 'QuestCount': '1', 'Quest[0]': '000A0001',
                 'FULL': 'Stage things'},
            ],
            'INFO': [
                # Revealer: adds ratsTOPIC via data list, links choiceTopic via TCLT
                {'FormID': '000C0001', 'ParentDIAL': '000B0001',
                 'QSTI.Quest': '000A0001', 'ResponseCount': '1',
                 'Response[0].ResponseText': 'Arvena has a rat problem.',
                 'Response[0].EmotionType': '0', 'Response[0].EmotionValue': '0',
                 'Response[0].ResponseNumber': '1',
                 'AddTopic[0]': '000B0002',
                 'ChoiceCount': '1', 'Choice[0]': '000B0003',
                 'ConditionCount': '0', 'DATA.Flags': '0'},
                # Mention revealer: response text names the gated topic "Rats"
                {'FormID': '000C0002', 'ParentDIAL': '000B0004',
                 'QSTI.Quest': '000A0001', 'ResponseCount': '1',
                 'Response[0].ResponseText':
                     'Ask Azzan about Rats and his Contract sometime.',
                 'Response[0].EmotionType': '0', 'Response[0].EmotionValue': '0',
                 'Response[0].ResponseNumber': '1',
                 'ChoiceCount': '0', 'ConditionCount': '0', 'DATA.Flags': '0'},
                # Gated topic's own INFO
                {'FormID': '000C0003', 'ParentDIAL': '000B0002',
                 'QSTI.Quest': '000A0001', 'ResponseCount': '0',
                 'ChoiceCount': '0', 'ConditionCount': '0', 'DATA.Flags': '0'},
                # Choice-target topic INFO (must never be unlock-gated)
                {'FormID': '000C0004', 'ParentDIAL': '000B0003',
                 'QSTI.Quest': '000A0001', 'ResponseCount': '0',
                 'ChoiceCount': '0', 'ConditionCount': '0', 'DATA.Flags': '0'},
                {'FormID': '000C0006', 'ParentDIAL': '000B0003',
                 'ResultScriptEnd': 'AddTopic ratsTOPIC',
                 'QSTI.Quest': '000A0001', 'ResponseCount': '0',
                 'ChoiceCount': '0', 'ConditionCount': '0', 'DATA.Flags': '0'},
            ],
        }

    def test_unlock_plan(self):
        from record_convert.dialogue.unlocks import build_unlock_plan
        plan = build_unlock_plan(self._by_type())
        # ratsTOPIC gated (data list); stageTopic gated (stage script AddTopic);
        # choiceTopic NOT gated (only a TCLT target, never explicitly added);
        # contract NOT gated (never added)
        assert plan['gated'] == {0x0B0002: 'TES4Unlock_ratsTOPIC',
                                 0x0B0004: 'TES4Unlock_stageTopic'}
        # data-list revealer + mention revealer
        assert plan['info_reveals'][0x0C0001] == ['TES4Unlock_ratsTOPIC']
        assert plan['info_reveals'][0x0C0002] == ['TES4Unlock_ratsTOPIC']
        assert plan['info_reveals'][0x0C0006] == ['TES4Unlock_ratsTOPIC']
        # stage script revealer
        assert plan['stage_reveals'] == {('fgquest', 10): ['TES4Unlock_stageTopic']}

    def _with_greeting(self, bt, add_topic):
        """Append a GREETING topic whose INFO explicitly adds `add_topic`."""
        bt['DIAL'].append({'FormID': '000B0005', 'EditorID': 'GREETING',
                           'DATA.Type': '6', 'QuestCount': '1',
                           'Quest[0]': '000A0001'})
        bt['INFO'].append({'FormID': '000C0005', 'ParentDIAL': '000B0005',
                           'QSTI.Quest': '000A0001', 'ResponseCount': '0',
                           'AddTopic[0]': add_topic,
                           'ChoiceCount': '0', 'ConditionCount': '0',
                           'DATA.Flags': '0'})
        return bt

    def test_bark_only_revealed_topics_are_not_gated(self):
        """A topic revealed ONLY by a GREETING/HELLO info must NOT be gated:
        the bark fires on first contact, so in Oblivion it's effectively
        visible immediately (Azzan's 'Join the Fighters Guild' via his FG-ad
        greeting). A gate only risks the fragment racing the topic menu."""
        from record_convert.dialogue.unlocks import build_unlock_plan
        bt = self._by_type()
        # stageTopic is otherwise revealed only by the quest-stage script; give
        # it a bark revealer and drop the stage one so the bark is its sole
        # explicit revealer.
        bt['QUST'][0]['Stage[0].Log[0].ResultScript'] = ''
        plan = build_unlock_plan(self._with_greeting(bt, '000B0004'))
        assert 0x0B0004 not in plan['gated'], \
            "bark-only-revealed topic must be ungated"
        assert 0x0B0002 in plan['gated'], \
            "conversation-revealed topic stays gated"
        # no lingering revealer entries for the dropped global
        for gs in plan['info_reveals'].values():
            assert 'TES4Unlock_stageTopic' not in gs

    def test_bark_said_by_another_npc_keeps_the_gate(self):
        """Sheogorath's greeting adds Haskill's 'Greymarch': the bark only
        ungates a topic whose every speaker says that bark, or Haskill offers
        the topic before the greeting ever plays."""
        from record_convert.dialogue.unlocks import build_unlock_plan
        sheo = '000000000000803f48000000010d00000000000000000000'
        bt = self._by_type()
        bt['QUST'][0]['Stage[0].Log[0].ResultScript'] = ''
        bt = self._with_greeting(bt, '000B0004')
        bt['INFO'][-1].update({'ConditionCount': '1', 'Condition[0].Raw': sheo})
        assert 0x0B0004 in build_unlock_plan(bt)['gated'], \
            "a conditionless topic line is not covered by one NPC's bark"
        stage_line = next(r for r in bt['INFO'] if r['FormID'] == '000C0002')
        stage_line.update({'ConditionCount': '1', 'Condition[0].Raw': sheo})
        assert 0x0B0004 not in build_unlock_plan(bt)['gated'], \
            "topic spoken only by the greeting NPC is ungated"

    def test_mention_reveals_every_topic_sharing_the_name(self):
        """Several gated topics may share one FULL name (SE04..SE10
        'Greymarch'); a line naming it reveals all of them."""
        from record_convert.dialogue.unlocks import build_unlock_plan
        bt = self._by_type()
        bt['DIAL'].append({'FormID': '000B0006', 'EditorID': 'ratsTOPIC2',
                           'DATA.Type': '0', 'QuestCount': '1',
                           'Quest[0]': '000A0001', 'FULL': 'Rats'})
        bt['INFO'][0]['AddTopic[1]'] = '000B0006'
        plan = build_unlock_plan(bt)
        assert plan['info_reveals'][0x0C0002] == ['TES4Unlock_ratsTOPIC',
                                                  'TES4Unlock_ratsTOPIC2']

    def test_topic_revealed_by_both_bark_and_conversation_stays_gated(self):
        """A greeting revealer belongs to whichever NPC that greeting is gated
        to, and says nothing about a DIFFERENT NPC whose reveal comes from a
        topic line.  Vanilla `contract` is added by three greetings AND by the
        Fighters Guild join line; ungating it on the greetings' account
        detached it from the join, desynchronising the menu.  So a topic with
        BOTH revealer kinds keeps its gate — the reveal is then explicit and
        idempotent from either side."""
        from record_convert.dialogue.unlocks import build_unlock_plan
        # ratsTOPIC is already added by the `contract` conversation INFO.
        bt = self._with_greeting(self._by_type(), '000B0002')
        plan = build_unlock_plan(bt)
        assert 0x0B0002 in plan['gated'], \
            "topic with a conversation revealer must keep its gate"
        # both revealers set the same global
        gname = plan['gated'][0x0B0002]
        assert gname in plan['info_reveals'][0x0C0001], 'conversation revealer'
        assert gname in plan['info_reveals'][0x0C0005], 'bark revealer'

    def test_gated_choice_target_revealed_by_tclt_parent(self):
        """A gated topic that is also a choice target keeps its gate but the
        TCLT-parent INFO becomes a revealer, so taking the choice unlocks it
        permanently (Oblivion: choices work regardless of added state)."""
        from record_convert.dialogue.unlocks import build_unlock_plan
        bt = self._by_type()
        # make choiceTopic explicitly added by the stage script too
        bt['QUST'][0]['Stage[0].Log[0].ResultScript'] = \
            'AddTopic stageTopic\r\nAddTopic choiceTopic'
        plan = build_unlock_plan(bt)
        assert 0x0B0003 in plan['gated']
        # the TCLT parent (infoA links Choice[0]=choiceTopic) now reveals it
        assert plan['gated'][0x0B0003] in plan['info_reveals'][0x0C0001]

    def test_never_added_topic_is_unreachable(self):
        """A regular topic nothing adds, links to or names never lists in
        Oblivion (Nehrim's SayTo-only NQ00Soldat01); a master's topic is
        never judged, since the master's adders are not in this export."""
        from record_convert.dialogue.unlocks import build_unlock_plan
        bt = self._by_type()
        bt['DIAL'].append({'FormID': '000B0007', 'EditorID': 'sayOnly',
                           'DATA.Type': '0', 'QuestCount': '1',
                           'Quest[0]': '000A0001', 'FULL': 'sayOnly'})
        bt['INFO'].append({'FormID': '000C0007', 'ParentDIAL': '000B0007',
                           'QSTI.Quest': '000A0001', 'ResponseCount': '0',
                           'ChoiceCount': '0', 'ConditionCount': '0',
                           'DATA.Flags': '0'})
        plan = build_unlock_plan(bt)
        assert plan['unreachable'] == {0x0B0007}, \
            "added, choice-linked and name-mentioned topics stay reachable"
        assert build_unlock_plan(bt, own_index=1)['unreachable'] == set()


if __name__ == '__main__':
    pytest.main([__file__, '-v', '--tb=short'])


# ---------------------------------------------------------------------------
# NPC-to-NPC conversation chains (npc_conversations.py)
# ---------------------------------------------------------------------------

class TestNpcConversationChains:
    """Oblivion's engine-scheduled NPC-to-NPC conversations have no Skyrim
    scheduler; quest-advancing chains are replayed by a generated driver
    (CharacterGen 26->27 is the canonical case). The plan is the mirroring
    contract between the importer (VMAD bindings) and the script pipeline
    (generated .psc) — these tests pin the analysis both sides share."""

    A_BASE, B_BASE = 0x000AAA01, 0x000AAA02
    QUEST = 0x000AAA10
    HELLO_D, MID_D, GBYE_D = 0x000000D2, 0x000AAA20, 0x000AAA21

    @staticmethod
    def _f(v: float) -> int:
        return struct.unpack('<I', struct.pack('<f', v))[0]

    def _info(self, fid, parent, text, conds, choices=(), result='', ns='0'):
        rec = {'Signature': 'INFO', 'FormID': f'{fid:08X}',
               'ParentDIAL': f'{parent:08X}', 'DATA.DialogType': '1',
               'DATA.NextSpeaker': ns, 'DATA.Flags': '0',
               'QSTI.Quest': f'{self.QUEST:08X}',
               'Response[0].ResponseText': text,
               'ConditionCount': str(len(conds))}
        for i, c in enumerate(conds):
            rec[f'Condition[{i}].Raw'] = c.hex()
        rec['ChoiceCount'] = str(len(choices))
        for i, ch in enumerate(choices):
            rec[f'Choice[{i}]'] = f'{ch:08X}'
        if result:
            rec['ResultScript'] = result
        return rec

    def _by_type(self, head_conds=None, goodbye_result='setstage MyQuest 27'):
        head_conds = head_conds if head_conds is not None else [
            _tes4_ctda(func=72, p1=self.A_BASE),
            _tes4_ctda(type_byte=0x02, func=72, p1=self.B_BASE),
            _tes4_ctda(func=58, comp=self._f(26.0), p1=self.QUEST),
        ]
        head = self._info(0x000AAA30, self.HELLO_D,
                          'Are you all right, sire?', head_conds,
                          choices=(self.MID_D,))
        mid = self._info(0x000AAA31, self.MID_D, 'Captain Renault?', [
            _tes4_ctda(func=72, p1=self.B_BASE),
            _tes4_ctda(func=58, comp=self._f(26.0), p1=self.QUEST),
        ], choices=(self.GBYE_D,))
        gbye = self._info(0x000AAA32, self.GBYE_D, 'She is dead.', [
            _tes4_ctda(func=72, p1=self.A_BASE),
            _tes4_ctda(func=58, comp=self._f(26.0), p1=self.QUEST),
        ], result=goodbye_result)
        return {
            'DIAL': [
                {'Signature': 'DIAL', 'FormID': f'{self.HELLO_D:08X}',
                 'EditorID': 'HELLO', 'DATA.Type': '1'},
                {'Signature': 'DIAL', 'FormID': f'{self.MID_D:08X}',
                 'EditorID': 'MidTopic', 'DATA.Type': '1'},
                {'Signature': 'DIAL', 'FormID': f'{self.GBYE_D:08X}',
                 'EditorID': 'GOODBYE', 'DATA.Type': '1'},
            ],
            'INFO': [head, mid, gbye],
            'QUST': [{'Signature': 'QUST', 'FormID': f'{self.QUEST:08X}',
                      'EditorID': 'MyQuest'}],
            'SCPT': [],
            'ACHR': [
                {'Signature': 'ACHR', 'FormID': '000AAB01',
                 'EditorID': 'ARef', 'NAME': f'{self.A_BASE:08X}'},
                {'Signature': 'ACHR', 'FormID': '000AAB02',
                 'EditorID': 'BRef', 'NAME': f'{self.B_BASE:08X}'},
            ],
            'ACRE': [],
        }

    def _plan(self, **kw):
        from record_convert.dialogue.conversations import build_conversation_plan
        return build_conversation_plan(self._by_type(**kw),
                                       plugin_stem='Test')

    def test_quest_advancing_chain_is_restored(self):
        plan = self._plan()
        assert len(plan['chains']) == 1
        c = plan['chains'][0]
        assert c['subj']['ref_edid'] == 'ARef'
        assert c['tgt']['ref_edid'] == 'BRef'
        assert [h['topic_edid'] for h in c['hops']] == ['MidTopic', 'GOODBYE']
        # NextSpeaker=Target alternates: head is A, so Mid is B, GOODBYE is A.
        assert [h['speaker'] for h in c['hops']] == ['B', 'A']
        assert c['gates'] == [{'kind': 'stage', 'quest_fid': self.QUEST,
                               'quest_edid': 'MyQuest', 'op': '==',
                               'value': 26}]

    def test_dropped_mid_topic_is_undropped_not_skipped(self):
        """MidTopic is Type-1 chatter the NPC-to-NPC drop would remove; a
        restored chain must instead carry it (the driver Says it)."""
        plan = self._plan()
        assert plan['chains'][0]['undrop_topic_fids'] == [self.MID_D]

    def test_flavor_chain_stays_dropped(self):
        """No quest-advancing result anywhere -> not restored (the
        better-absent-than-wrong rule for pure chatter)."""
        plan = self._plan(goodbye_result='')
        assert plan['chains'] == []

    def test_negative_identity_is_not_an_address(self):
        """GetIsID(npc)[Target] == 0 EXCLUDES that npc — such a head is a
        player greeting with an exclusion, not an NPC-to-NPC opener."""
        conds = [
            _tes4_ctda(func=72, p1=self.A_BASE),
            _tes4_ctda(type_byte=0x02, comp=0, func=72, p1=self.B_BASE),
            _tes4_ctda(func=58, comp=self._f(26.0), p1=self.QUEST),
        ]
        plan = self._plan(head_conds=conds)
        assert plan['chains'] == []

    def test_unsupported_gate_skips_the_chain(self):
        """A gate the driver cannot compile must SKIP the chain — firing a
        conversation early is worse than leaving it absent."""
        conds = [
            _tes4_ctda(func=72, p1=self.A_BASE),
            _tes4_ctda(type_byte=0x02, func=72, p1=self.B_BASE),
            _tes4_ctda(func=45, comp=self._f(1.0), p1=self.A_BASE),
        ]
        plan = self._plan(head_conds=conds)
        assert plan['chains'] == []
        assert any('unsupported gate' in why for _fid, why in plan['skipped'])

    def test_generated_psc_shape(self):
        """Each hop waits out TES4Polyfill.SayLine plus the 0.6s beat.

        The measured length is only the FALLBACK argument, and the `!= None`
        guards disable a chain whose binding diverged instead of aborting the
        poll function.
        """
        from record_convert.dialogue.conversations import generate_driver_psc
        plan = self._plan()
        psc = generate_driver_psc(plan, {'info:000AAA31': 3.0})
        assert psc.startswith('ScriptName TES4NPCConvTest extends Quest')
        assert 'Utility.Wait(TES4Polyfill.SayLine(Conv0A, Conv0T0, 4.00) + 0.6)' in psc
        assert 'TES4Polyfill.SayLine(Conv0B, Conv0T1, 3.00) + 0.6' in psc
        assert 'TES4Polyfill.SayLine(Conv0A, Conv0T2, 4.00) + 0.6' in psc
        assert '.Say(' not in psc
        assert 'Conv0Q0.GetStage() == 26' in psc
        assert 'Conv0T0 != None' in psc and 'Conv0Q0 != None' in psc

    def test_overlapping_chains_are_mutually_exclusive(self):
        """Two heads opening the same authored talk must retire each other,
        or the whole conversation replays (MS91 Weebam-Na/Mazoga)."""
        from record_convert.dialogue.conversations import (build_conversation_plan,
                                                   generate_driver_psc)
        by_type = self._by_type()
        second = self._info(0x000AAA33, self.HELLO_D, 'You wanted me?', [
            _tes4_ctda(func=72, p1=self.B_BASE),
            _tes4_ctda(type_byte=0x02, func=72, p1=self.A_BASE),
            _tes4_ctda(func=58, comp=self._f(26.0), p1=self.QUEST),
        ], choices=(self.GBYE_D,))
        by_type['INFO'].append(second)
        plan = build_conversation_plan(by_type, plugin_stem='Test')
        assert len(plan['chains']) == 2
        assert plan['chains'][0]['exclusive_with'] == [1]
        assert plan['chains'][1]['exclusive_with'] == [0]
        psc = generate_driver_psc(plan, {})
        done1 = [l for l in psc.splitlines() if l.strip() == '_done1 = True']
        assert len(done1) == 2      # its own block and chain 0's


class TestScriptStartedChains:
    """`StartConversation A B topic` hands a whole chain to Oblivion's
    scheduler; Skyrim's Say plays ONE line, so the chain must be replayed.
    See: docs/commentary/record_convert_dialogue.md#script-started-conversation-chains"""

    QUEST, TOPIC = 0x000BBB10, 0x000BBB20
    A_BASE, B_BASE = 0x000BBB01, 0x000BBB02

    @staticmethod
    def _f(v: float) -> int:
        """`v` as its raw float bits, the CTDA comparison encoding."""
        return struct.unpack('<I', struct.pack('<f', v))[0]

    def _line(self, fid, conv_value, npc_addressed=True):
        """One INFO gated on `conv == conv_value`."""
        conds = [_tes4_ctda(func=72, p1=self.A_BASE)]
        if npc_addressed:
            conds.append(_tes4_ctda(type_byte=0x02, func=72, p1=self.B_BASE))
        conds.append(_tes4_ctda(func=79, comp=self._f(float(conv_value)),
                                p1=self.QUEST, p2=9))
        rec = {'Signature': 'INFO', 'FormID': f'{fid:08X}',
               'ParentDIAL': f'{self.TOPIC:08X}', 'DATA.DialogType': '1',
               'DATA.NextSpeaker': '0',
               'QSTI.Quest': f'{self.QUEST:08X}',
               'ConditionCount': str(len(conds))}
        for i, c in enumerate(conds):
            rec[f'Condition[{i}].Raw'] = c.hex()
        return rec

    def _map(self, edid='MyConvo', lines=3, npc_addressed=True):
        """The chain map for one topic carrying `lines` gated INFOs."""
        from record_convert.dialogue.conversations import build_script_chain_map
        infos = [self._line(0x000BBB30 + n, n, npc_addressed)
                 for n in range(lines)]
        return build_script_chain_map({
            'DIAL': [{'Signature': 'DIAL', 'FormID': f'{self.TOPIC:08X}',
                      'EditorID': edid, 'DATA.Type': '1'}],
            'INFO': infos,
        })

    def test_consecutive_counter_run_is_a_chain(self):
        """A run of conv==0..3 is four lines to replay."""
        assert self._map(lines=4) == {'myconvo': 4}

    def test_single_line_topic_is_not_a_chain(self):
        """One line needs no replay -- it keeps the plain Say."""
        assert self._map(lines=1) == {}

    def test_player_facing_topic_is_excluded(self):
        """No run-on-target identity means no chain: else GREETING loops."""
        assert self._map(edid='GREETING', npc_addressed=False) == {}
