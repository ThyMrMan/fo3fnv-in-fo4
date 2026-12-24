"""The plugin writer, the text reader, and the shared record and script conversion rules."""

import os
import struct
import tempfile

import pytest

from record_convert.base.text_reader import (
    get_formid,
    get_int,
    parse_record_block,
    unescape_value,
)
from record_convert.base.plugin_reader import records as reader_records
from record_convert.base.writer import (FORM_VERSION_SSE, GROUP_HEADER_SIZE, PluginWriter,
                                     pack_record, pack_string_subrecord, pack_subrecord,
                                     pack_tes4_header, pack_top_group)

# ---------------------------------------------------------------------------
# Writer tests
# ---------------------------------------------------------------------------

class TestWriter:
    def test_subrecord_packing(self):
        data = pack_subrecord('EDID', b'TestEdid\x00')
        assert data[:4] == b'EDID'
        size = struct.unpack_from('<H', data, 4)[0]
        assert size == 9
        assert data[6:] == b'TestEdid\x00'

    def test_string_subrecord(self):
        data = pack_string_subrecord('FULL', 'Iron Sword')
        assert data[:4] == b'FULL'
        size = struct.unpack_from('<H', data, 4)[0]
        assert data[6:6 + size] == b'Iron Sword\x00'

    def test_record_packing(self):
        subs = pack_string_subrecord('EDID', 'Test')
        rec = pack_record('STAT', 0x12345, 0, subs)
        assert rec[:4] == b'STAT'
        data_size = struct.unpack_from('<I', rec, 4)[0]
        assert data_size == len(subs)
        flags = struct.unpack_from('<I', rec, 8)[0]
        assert flags == 0
        form_id = struct.unpack_from('<I', rec, 12)[0]
        assert form_id == 0x12345
        form_ver = struct.unpack_from('<H', rec, 20)[0]
        assert form_ver == FORM_VERSION_SSE  # 44

    def test_group_packing(self):
        content = pack_record('STAT', 1, 0, b'')
        group = pack_top_group('STAT', content)
        assert group[:4] == b'GRUP'
        group_size = struct.unpack_from('<I', group, 4)[0]
        assert group_size == GROUP_HEADER_SIZE + len(content)
        label = group[8:12]
        assert label == b'STAT'
        group_type = struct.unpack_from('<i', group, 12)[0]
        assert group_type == 0

    def test_tes4_header(self):
        header = pack_tes4_header(['Skyrim.esm'], num_records=100, next_object_id=0x800)
        assert header[:4] == b'TES4'
        form_ver = struct.unpack_from('<H', header, 20)[0]
        assert form_ver == 44
        # Data should contain HEDR
        assert b'HEDR' in header
        assert b'MAST' in header
        # Check HEDR version
        hedr_pos = header.index(b'HEDR')
        ver = struct.unpack_from('<f', header, hedr_pos + 6)[0]
        assert abs(ver - 1.71) < 0.01

    def test_plugin_writer(self):
        w = PluginWriter(masters=['Skyrim.esm'])
        subs = pack_string_subrecord('EDID', 'TestStat')
        rec = pack_record('STAT', 0x800, 0, subs)
        w.add_record('STAT', rec)

        with tempfile.NamedTemporaryFile(suffix='.esm', delete=False) as f:
            tmp = f.name
        try:
            w.write(tmp)
            assert os.path.getsize(tmp) > 0

            # Read back and verify structure
            with open(tmp, 'rb') as f:
                data = f.read()
            assert data[:4] == b'TES4'  # File header
            # Find GRUP
            grup_pos = data.index(b'GRUP')
            assert grup_pos > 0
            label = data[grup_pos + 8:grup_pos + 12]
            assert label == b'STAT'
        finally:
            os.unlink(tmp)


# ---------------------------------------------------------------------------
# Text reader tests
# ---------------------------------------------------------------------------

class TestTextReader:
    def test_unescape(self):
        assert unescape_value('Hello\\nWorld') == 'Hello\nWorld'
        assert unescape_value('Path\\\\File') == 'Path\\File'
        assert unescape_value('Tab\\there') == 'Tab\there'

    def test_parse_record_block(self):
        lines = [
            'Signature=STAT',
            'FormID=00012345',
            'EditorID=TestRock',
            'RecordFlags=0',
            'Model.MODL=Rocks\\\\Rock01.nif',  # Double-escaped in export format
        ]
        rec = parse_record_block(lines)
        assert rec['Signature'] == 'STAT'
        assert rec['FormID'] == '00012345'
        assert rec['EditorID'] == 'TestRock'
        assert rec['Model.MODL'] == 'Rocks\\Rock01.nif'

    def test_get_formid(self):
        rec = {'FormID': '0001A2B3'}
        assert get_formid(rec, 'FormID') == 0x0001A2B3

    def test_get_int(self):
        rec = {'DATA.Value': '42'}
        assert get_int(rec, 'DATA.Value') == 42
        assert get_int(rec, 'Missing', 0) == 0


# ---------------------------------------------------------------------------
# Integration test: Full pipeline on synthetic data
# ---------------------------------------------------------------------------

class TestIntegration:
    def test_minimal_plugin(self):
        """Test creating a minimal valid plugin with just a header."""
        w = PluginWriter(masters=['Skyrim.esm'])
        with tempfile.NamedTemporaryFile(suffix='.esm', delete=False) as f:
            tmp = f.name
        try:
            w.write(tmp)
            with open(tmp, 'rb') as f:
                data = f.read()
            # Should at least have a TES4 header
            assert data[:4] == b'TES4'
            # Check header version
            hedr_pos = data.index(b'HEDR')
            ver = struct.unpack_from('<f', data, hedr_pos + 6)[0]
            assert abs(ver - 1.71) < 0.01
        finally:
            os.unlink(tmp)


class TestSkyrimRecordFormat:
    """Tests that verify our understanding of Skyrim's record format
    by looking at actual Skyrim.esm data (if available)."""

    SKYRIM_ESM = r"C:\Program Files (x86)\Steam\steamapps\common\Skyrim Special Edition\Data\Skyrim.esm"

    @pytest.fixture(autouse=True)
    def _skip_if_no_skyrim(self):
        if not os.path.exists(self.SKYRIM_ESM):
            pytest.skip("Skyrim.esm not found")

    def _read_record(self, fid):
        """Read a record by FormID from Skyrim.esm."""
        with open(self.SKYRIM_ESM, 'rb') as f:
            data = f.read()
        for rec in reader_records(data, bodies=()):
            if rec.form_id == fid:
                return data[rec.offset:rec.end]
        return None

    def test_skyrim_dialogue_generic_qust(self):
        """Skyrim's DialogueGeneric (0x00013EB3) must NOT have HasDialogueData."""
        rec = self._read_record(0x00013EB3)
        assert rec is not None, "DialogueGeneric not found"
        dnam = _find_subrecord(rec, b'DNAM')
        assert dnam is not None
        flags = struct.unpack_from('<H', dnam, 0)[0]
        assert not (flags & 0x8000), "Skyrim DialogueGeneric must not have HasDialogueData"
        assert flags & 0x0001, "Must have StartGameEnabled"
        assert flags & 0x0010, "Must have StartsEnabled"
        formver = dnam[3]
        assert formver == 0, "Skyrim QUST DNAM FormVer must be 0"

    def test_skyrim_vtyp_has_allow_default(self):
        """Skyrim MaleNord VTYP (0x00013AE6) should have AllowDefaultDialogue."""
        rec = self._read_record(0x00013AE6)
        if rec is None:
            pytest.skip("MaleNord VTYP not found")
        dnam = _find_subrecord(rec, b'DNAM')
        assert dnam is not None
        assert dnam[0] & 0x01, "AllowDefaultDialogue flag must be set"

    def test_skyrim_ctda_32_bytes(self):
        """Skyrim INFO conditions must be 32 bytes."""
        # We'll check DialogueGeneric's quest-level conditions
        rec = self._read_record(0x00013EB3)
        if rec is None:
            pytest.skip("DialogueGeneric not found")
        ctdas = _find_all_subrecords(rec, b'CTDA')
        for ctda in ctdas:
            assert len(ctda) == 32, f"CTDA should be 32 bytes, got {len(ctda)}"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _find_subrecord(record_bytes: bytes, sig: bytes) -> bytes | None:
    """Find the first subrecord with the given signature in a record."""
    # Skip the 24-byte record header
    pos = 24
    while pos < len(record_bytes) - 6:
        sub_sig = record_bytes[pos:pos+4]
        sub_size = struct.unpack_from('<H', record_bytes, pos+4)[0]
        if sub_sig == sig:
            return record_bytes[pos+6:pos+6+sub_size]
        pos += 6 + sub_size
    return None


def _find_all_subrecords(record_bytes: bytes, sig: bytes) -> list[bytes]:
    """Find all subrecords with the given signature in a record."""
    results = []
    pos = 24
    while pos < len(record_bytes) - 6:
        sub_sig = record_bytes[pos:pos+4]
        sub_size = struct.unpack_from('<H', record_bytes, pos+4)[0]
        if sub_sig == sig:
            results.append(record_bytes[pos+6:pos+6+sub_size])
        pos += 6 + sub_size
    return results


def _make_info_rec(data_flags=0, conditions=None, responses=None):
    """Create a minimal INFO test record dict."""
    rec = {
        'Signature': 'INFO', 'FormID': '00012345', 'RecordFlags': '0',
        'EditorID': 'TestInfo', 'DATA.Flags': str(data_flags),
        'ConditionCount': '0', 'ResponseCount': '0',
        'ChoiceCount': '0',
    }
    if conditions:
        rec['ConditionCount'] = str(len(conditions))
        for i, (raw_hex,) in enumerate(conditions):
            rec[f'Condition[{i}].Raw'] = raw_hex
    if responses:
        rec['ResponseCount'] = str(len(responses))
        for i, (text, emotion, value) in enumerate(responses):
            rec[f'Response[{i}].ResponseText'] = text
            rec[f'Response[{i}].EmotionType'] = str(emotion)
            rec[f'Response[{i}].EmotionValue'] = str(value)
            rec[f'Response[{i}].ResponseNumber'] = str(i + 1)
    return rec


class TestServiceConversion:
    """Barter/training services: trainer CLAS clones, vendor gold, dialogue."""

    def _trainer_npc(self, teaches='7', maxtrain='70', services='16385'):
        # services 16385 = 0x4001 (weapons vendor + training)
        return {'Signature': 'NPC_', 'FormID': '00000500', 'RecordFlags': '0',
                'EditorID': 'TestTrainer', 'FULL': 'Trainer',
                'ACBS.Flags': '0', 'ACBS.Level': '5', 'ACBS.CalcMin': '5',
                'ACBS.CalcMax': '10', 'ACBS.BarterGold': '800',
                'FactionCount': '0', 'SpellCount': '0', 'ItemCount': '0',
                'AIPackageCount': '0',
                'AIDT.Aggression': '5', 'AIDT.Confidence': '50',
                'AIDT.Responsibility': '50', 'AIDT.Services': services,
                'AIDT.Teaches': teaches, 'AIDT.MaxTraining': maxtrain,
                'CNAM.Class': '00000900',
                'DATA.Health': '50', 'DATA.Intelligence': '40',
                'DATA.Strength': '60', 'DATA.Endurance': '45',
                'HCLR.R': '100', 'HCLR.G': '80', 'HCLR.B': '60'}

    def _clas_rec(self):
        return {'Signature': 'CLAS', 'FormID': '00000900', 'RecordFlags': '0',
                'EditorID': 'TestClass', 'FULL': 'Warrior', 'DESC': '',
                'DATA.Specialization': '0', 'DATA.Teaches': '0',
                'DATA.MaxTraining': '0'}

    def _merchant_npc(self, fid='00000501', services='132227'):
        npc = self._trainer_npc(services=services)
        npc['FormID'] = fid
        npc['EditorID'] = 'TestMerchant'
        return npc

    def test_service_menu_kind(self):
        from record_convert.dialogue.converter import (service_menu_kind,
                                                  should_skip_dial)
        barter = {'Signature': 'DIAL', 'FormID': '0000010F',
                  'EditorID': 'Barter', 'DATA.Type': '5'}
        refusal = {'Signature': 'DIAL', 'FormID': '0000010E',
                   'EditorID': 'ServiceRefusal', 'DATA.Type': '5'}
        renamed = dict(barter, EditorID='BarterStart')
        plugin_own = dict(barter, FormID='0100010F')
        assert service_menu_kind(barter) == 'barter'
        assert service_menu_kind(renamed) == 'barter'
        assert service_menu_kind(plugin_own) == ''
        assert not should_skip_dial(barter)
        assert service_menu_kind(refusal) == ''
        assert should_skip_dial(refusal)

    def test_bark_prose_mention_does_not_ungate_topic(self):
        """A gated topic whose FULL name merely appears in a GREETING's prose
        must STAY gated. Only an explicit AddTopic/Choice from a bark reveals a
        topic on first contact; a prose mention rides that bark line's own
        (stage) conditions. Azzan's 'Advancement' was showing before joining
        the guild because 6 late-game greetings say the word 'advancement'."""
        from record_convert.dialogue.unlocks import build_unlock_plan
        # A conversation topic 'Advancement', AddTopic'd by a normal join line.
        topic = {'Signature': 'DIAL', 'FormID': '0003568F',
                 'EditorID': 'advancementFG', 'FULL': 'Advancement',
                 'DATA.Type': '0'}
        join_info = {'Signature': 'INFO', 'FormID': '0002427B',
                     'ParentDIAL': '00024279',   # a conversation topic (FGJoin1)
                     'AddTopicCount': '1', 'AddTopic[0]': '0003568F'}
        join_topic = {'Signature': 'DIAL', 'FormID': '00024279',
                      'EditorID': 'FGJoin1', 'DATA.Type': '0'}
        # A GREETING (bark) whose response text mentions 'Advancement'.
        greeting = {'Signature': 'DIAL', 'FormID': '000000C8',
                    'EditorID': 'GREETING', 'DATA.Type': '0'}
        greet_info = {'Signature': 'INFO', 'FormID': '00023F7B',
                      'ParentDIAL': '000000C8',
                      'ResponseCount': '1',
                      'Response[0].ResponseText':
                          'You are ready for advancement.'}
        by_type = {'DIAL': [topic, join_topic, greeting],
                   'INFO': [join_info, greet_info], 'QUST': []}
        plan = build_unlock_plan(by_type)
        assert 0x03568F in plan['gated'], \
            'topic mentioned only in bark prose must stay gated'


if __name__ == '__main__':
    pytest.main([__file__, '-v', '--tb=short'])


class TestNpcToNpcConversationDrop:
    """Oblivion Type-1 Conversation topics are NPC-to-NPC chatter with no
    Skyrim equivalent short of a SCEN scene, so they are dropped rather than
    converted into player-menu entries labelled with their EditorID
    (2026-07-25). See docs/commentary/record_convert_dialogue.md Step 1."""

    def _dial(self, edid, dtype=1, fid='00001234'):
        return {'EditorID': edid, 'DATA.Type': str(dtype), 'FormID': fid}

    def test_npc_to_npc_topic_is_dropped(self):
        import record_convert.dialogue.converter as dc
        dc.SAY_TOPIC_DISPOSITIONS.clear()
        dc.SAY_TOPIC_DISPOSITIONS[0x0000AAAA] = ('drop', None)   # unrelated
        try:
            assert dc.should_skip_dial(self._dial('SkingradNQDResponses'))
        finally:
            dc.SAY_TOPIC_DISPOSITIONS.clear()

    def test_script_driven_topic_is_kept(self):
        """CharGen's lines are spoken by an explicit Say/SayTo in a quest
        script — a real Skyrim Actor.Say(). Dropping Type-1 by DATA.Type alone
        would delete the whole tutorial conversation."""
        import record_convert.dialogue.converter as dc
        dc.SAY_TOPIC_DISPOSITIONS.clear()
        dc.SAY_TOPIC_DISPOSITIONS[0x00001234] = ('drop', None)
        try:
            assert not dc.should_skip_dial(
                self._dial('CharGenMain', fid='00001234'))
        finally:
            dc.SAY_TOPIC_DISPOSITIONS.clear()

    def test_named_keeps_survive(self):
        """INFOGENERAL is Oblivion's Rumors channel (a real Skyrim player
        topic); HELLO/GOODBYE are engine bark channels that happen to carry
        DIAL Type 1."""
        import record_convert.dialogue.converter as dc
        dc.SAY_TOPIC_DISPOSITIONS.clear()
        dc.SAY_TOPIC_DISPOSITIONS[0x0000BBBB] = ('drop', None)
        try:
            for name in ('INFOGENERAL', 'HELLO', 'GOODBYE'):
                assert not dc.should_skip_dial(self._dial(name)), name
        finally:
            dc.SAY_TOPIC_DISPOSITIONS.clear()

    def test_empty_say_map_drops_nothing(self):
        """FAIL-SAFE: an empty map means the say-driven scan has not run yet
        (dialog_unlocks.build_unlock_plan calls should_skip_dial long before
        build_dialog_groups populates it). Treating that as 'nothing is
        script-driven' would drop all 293 scripted topics including CharGen."""
        import record_convert.dialogue.converter as dc
        dc.SAY_TOPIC_DISPOSITIONS.clear()
        assert not dc.should_skip_dial(self._dial('SkingradNQDResponses'))

    def test_other_dial_types_unaffected(self):
        """Only Type 1 is NPC-to-NPC; Type 0 player topics must be untouched."""
        import record_convert.dialogue.converter as dc
        dc.SAY_TOPIC_DISPOSITIONS.clear()
        dc.SAY_TOPIC_DISPOSITIONS[0x0000CCCC] = ('drop', None)
        try:
            assert not dc.should_skip_dial(
                self._dial('SomePlayerTopic', dtype=0))
        finally:
            dc.SAY_TOPIC_DISPOSITIONS.clear()


class TestSayLineDurations:
    """Measured voice-line lengths feed the converted Say() timers.

    TES4Polyfill.SayLine blocks until the engine has begun the line and
    returns THAT line's measured length (`info:<FID>`, reported by the INFO's
    Begin fragment); the per-topic maximum is only the fallback for a line with
    no voice file, and is what the call site passes as SayLine's last argument.
    """

    def test_call_site_fallback_is_the_topics_measured_maximum(self):
        from script_convert.converter import (ScriptConverter,
                                              SAY_LINE_SECONDS)
        from script_convert.cross_ref import CrossRefGraph
        conv = ScriptConverter(CrossRefGraph())
        saved = ScriptConverter.say_durations
        try:
            ScriptConverter.say_durations = {'chargentaunt2': 14.63}
            assert conv._say_fallback_seconds('Self.Say(CharGenTaunt2)') == 14.63
            # Unmeasured topics fall back to the generic stand-in, still > 0.
            assert conv._say_fallback_seconds('Self.Say(X)') == SAY_LINE_SECONDS
            assert SAY_LINE_SECONDS > 0
        finally:
            ScriptConverter.say_durations = saved

    def test_mp3_duration_reads_frame_headers(self, tmp_path):
        """A silent MPEG-1 Layer III CBR stream of known length."""
        from script_convert.say_durations import mp3_duration
        # 128kbps, 44100Hz, no padding -> 417-byte frames of 1152 samples
        frame = bytes([0xFF, 0xFB, 0x90, 0x00]) + b'\x00' * 413
        n = 38  # 38 * 1152 / 44100 ~= 0.9927s
        p = tmp_path / 'x.mp3'
        p.write_bytes(frame * n)
        assert abs(mp3_duration(str(p)) - n * 1152 / 44100) < 0.01


class TestLoadGatedPollStart:
    """A load-gated update loop must start from OnLoad, not OnInit alone.

    OnInit on a PLACED REFERENCE runs at load BEFORE the actor's 3D exists, so
    an `If Is3DLoaded()` guard there is false and the poll never starts.
    OnCellAttach cannot cover it either — it fires only when a cell BECOMES
    attached, never for an actor already standing in the player's current cell.

    This silenced Valen Dreth the moment actor scripts moved to the ACHR (which
    reference events like OnPackageEnd require). Vanilla starts update loops
    from OnLoad in 27 scripts vs 2 that gate OnInit on Is3DLoaded; per
    ObjectReference.psc OnLoad is "fired every time this object is loaded".
    """

    def _emit(self, src):
        from script_convert.converter import ScriptConverter
        from script_convert.cross_ref import CrossRefGraph
        conv = ScriptConverter(CrossRefGraph())
        return conv.convert_standalone('T', src, 'Actor', 'T')

    def test_gamemode_actor_script_registers_from_onload(self):
        out = self._emit('scn T\nbegin gamemode\nset x to 1\nend\n')
        assert 'Event OnLoad()' in out
        onload = out.split('Event OnLoad()', 1)[1].split('EndEvent', 1)[0]
        assert 'RegisterForSingleUpdate' in onload

    def test_oncellattach_and_onload_both_present(self):
        """OnCellAttach still handles streaming in; OnLoad covers the rest.

        There must be NO OnCellDetach unregister: detach events for the old
        cell can land after OnLoad already re-armed the poll in the new one
        and kill a loaded actor's loop (CharacterGen escorts going mute).
        The arm-first Is3DLoaded() gate in OnUpdate stops the loop instead.
        """
        out = self._emit('scn T\nbegin gamemode\nset x to 1\nend\n')
        assert 'Event OnCellAttach()' in out
        assert 'UnregisterForUpdate()' not in out


# ---------------------------------------------------------------------------
# Weather / climate conversion
# ---------------------------------------------------------------------------


class TestWeatherImageSpace:
    """WTHR HDR tone mapping -> companion IMGS records.

    Oblivion stores HDR per WEATHER (WTHR.HNAM, 14 floats); Skyrim has NO
    per-weather HDR field -- it lives in imagespaces the weather points at
    (WTHR.IMSP -> IMGS.HNAM, 9 floats), FOUR of them, one per time of day.
    Pointing every weather at the stock 0x161 left HDR undefined: 0x161 is one
    of only two vanilla imagespaces that ship ENAM and no HNAM.
    """

    class _FakeWriter:
        def __init__(self):
            self.next_fid = 0x01001000

        def alloc_formid(self):
            self.next_fid += 1
            return self.next_fid

        def derive_formid(self, site, key):
            # Test double: derived ids need only be stable per
            # (site, key) and distinct, like the real allocator.
            if not hasattr(self, '_derived'):
                self._derived = {}
            k = (site, repr(key))
            if k not in self._derived:
                self._derived[k] = self.alloc_formid()
            return self._derived[k]
    # (min, max) per field across the 213 vanilla imagespaces a Skyrim.esm
    # WEATHER actually references (interior/dungeon ones excluded).
    VANILLA_RANGES = [
        (15.0, 50.0), (0.8, 8.0), (0.0, 0.80), (0.0, 7.0), (0.2, 1.0),
        (0.6, 1.075), (0.4, 3.85), (0.0, 0.45), (1.0, 30.0),
    ]
    DAWN, DAY, DUSK, NIGHT = 0, 1, 2, 3

    def _nam0(self, day_rgb=(100, 141, 191), night_rgb=(6, 8, 14)):
        """TES4 NAM0 with a bright day sky and a dark night sky."""
        raw = bytearray(160)
        for t, rgb in ((0, day_rgb), (1, day_rgb), (2, day_rgb), (3, night_rgb)):
            o = (0 * 4 + t) * 4          # slot 0 = Sky-Upper
            raw[o:o + 3] = bytes(rgb)
        return bytes(raw).hex().upper()

    def _rec(self, **over):
        rec = {
            'Signature': 'WTHR', 'FormID': '00000200', 'RecordFlags': '0',
            'EditorID': 'TestWeather',
            'NAM0.Size': '160', 'NAM0.Data': self._nam0(),
            'HNAM.EyeAdaptSpeed': '0.7', 'HNAM.BlurRadius': '4.0',
            'HNAM.BlurPasses': '2.0', 'HNAM.EmissiveMult': '1.0',
            'HNAM.TargetLum': '1.2', 'HNAM.UpperLumClamp': '1.0',
            'HNAM.BrightScale': '1.75', 'HNAM.BrightClamp': '0.3',
            'HNAM.SunlightDimmer': '1.3', 'HNAM.GrassDimmer': '1.3',
            'HNAM.TreeDimmer': '1.2',
        }
        rec.update(over)
        return rec

    def _hnam(self, imgs_bytes):
        return struct.unpack('<9f', _find_subrecord(imgs_bytes, b'HNAM')[:36])

    def test_imagespace_is_written_before_the_weather(self):
        """IMGS must precede WTHR in the group order: the weather's IMSP
        resolves against it, and CLMT then resolves against the weather."""
        import inspect

        from record_convert.base.writer import PluginWriter
        src = inspect.getsource(PluginWriter)
        assert src.index("'IMGS'") < src.index("'WTHR'")
        assert src.index("'WTHR'") < src.index("'CLMT'")


class TestPlayGroupTargetRouting:
    """`PlayGroup` picks its API from WHAT THE TARGET IS, not from syntax.

    Animated OBJECTS (ACTI/DOOR/STAT/MSTT with a NiControllerManager) keep
    their TES4 sequence names in the converted NIF, so they need
    `PlayAnimation("Forward")`. ACTORS need `Debug.SendAnimationEvent` — a
    PlayAnimation() on an actor corrupts its behavior graph.

    Routing every EXPLICIT-REF call to SendAnimationEvent broke every
    lever-operated secret door in the game (196 calls across 86 scripts:
    Anvil/Bravil castle doors, Anga, mine traps). CharacterGen's
    `CGPrisonSecretWallRef.playgroup forward 1` became
    `SendAnimationEvent(..., "moveStart")`, which an activator has no behavior
    graph to receive, so Renault threw the switch and the wall never moved.
    The tell: the SELF-call on the very next TES4 line converted correctly, so
    two identical statements behaved differently.
    """

    def _xref(self, sigs):
        """A real CrossRefGraph with just the records this test needs.

        `sigs` is {EditorID: base signature}; each entry gets a FormID, a
        record_type, and (for placed refs) a record_base so
        get_base_signature() resolves exactly as it does in a real run.
        """
        from script_convert.cross_ref import CrossRefGraph
        x = CrossRefGraph()
        for i, (name, sig) in enumerate(sigs.items()):
            ref_fid = f'{0x00010000 + i * 2:08X}'
            base_fid = f'{0x00010001 + i * 2:08X}'
            x.edid_to_formid[name.lower()] = ref_fid
            x.formid_to_edid[ref_fid] = name
            x.record_type[ref_fid] = 'REFR'
            x.record_base[ref_fid] = base_fid
            x.record_type[base_fid] = sig
        return x

    def _convert(self, line, sigs, extends='ObjectReference'):
        from script_convert.converter import ScriptConverter
        conv = ScriptConverter(self._xref(sigs))
        return '\n'.join(conv.convert_fragment(line, extends))

    def test_activator_ref_gets_playanimation(self):
        out = self._convert('CGPrisonSecretWallRef.playgroup forward 1',
                            {'CGPrisonSecretWallRef': 'ACTI'})
        assert 'PlayAnimation("Forward")' in out, out
        assert 'SendAnimationEvent' not in out, (
            'an activator has no behavior graph — SendAnimationEvent is inert '
            'and the door never moves')
        assert 'CGPrisonSecretWallRef.PlayAnimation' in out, (
            'PlayAnimation is an ObjectReference method: it must play on the '
            'named ref, not on Self')

    def test_actor_ref_keeps_animation_event(self):
        out = self._convert('ArmandChristopheRef.playgroup idle 1',
                            {'ArmandChristopheRef': 'NPC_'})
        assert 'SendAnimationEvent' in out, out
        assert 'PlayAnimation' not in out, (
            'PlayAnimation on an actor corrupts its behavior graph')

    def test_unknown_ref_falls_back_to_the_safe_api(self):
        """Unknown target: the event is inert on an object but never corrupts
        an actor, so it is the safe default."""
        out = self._convert('SomeUnknownRef.playgroup forward 1', {})
        assert 'SendAnimationEvent' in out, out

    def test_self_call_in_object_script_still_plays_the_sequence(self):
        out = self._convert('playgroup forward 1', {})
        assert 'Self.PlayAnimation("Forward")' in out, out


class TestMeshBoundsCacheSchema:
    """A bounds cache written before an entry field existed must be REBUILT.

    Entries are plain lists, so a pre-field cache parses cleanly and reads as
    zero for the missing field — indistinguishable from a computed zero.  That
    is how Nehrim kept a 2026-08-02 cache after the HELD bit (bit 1) shipped on
    2026-08-05: 0 of 11,946 meshes carried the bit, needs_havok_release
    answered False for every one, and no converted `playgroup` emitted
    TES4Polyfill.ReleaseBreakaway — mwallplankbreakaway01's planks hung in the
    air instead of falling.
    """

    def _write(self, tmpdir, payload):
        import json
        p = os.path.join(tmpdir, 'mesh_bounds_cache.json')
        with open(p, 'w', encoding='utf-8') as fh:
            json.dump(payload, fh)
        return p

    def test_preschema_cache_reports_stale(self):
        """The exact shape of the shipped bug: 6-element entries, no stamp."""
        from asset_convert.collision.collision_extract import bounds_cache_is_current
        with tempfile.TemporaryDirectory() as td:
            p = self._write(td, {'tes4/dungeons/caves/mines/'
                                 'mwallplankbreakaway01.nif':
                                 [-13, -136, -87, 9, 148, 85]})
            assert bounds_cache_is_current(p) is False

    def test_stamped_cache_reports_current(self):
        from asset_convert.collision.collision_extract import (bounds_cache_is_current,
                                                     BOUNDS_SCHEMA_VERSION)
        with tempfile.TemporaryDirectory() as td:
            p = self._write(td, {'tes4/a.nif': [0, 0, 0, 1, 1, 1, 2],
                                 '__schema__': [BOUNDS_SCHEMA_VERSION]})
            assert bounds_cache_is_current(p) is True

    def test_older_schema_version_reports_stale(self):
        """Bumping the version must invalidate caches written at the old one."""
        from asset_convert.collision.collision_extract import (bounds_cache_is_current,
                                                     BOUNDS_SCHEMA_VERSION)
        with tempfile.TemporaryDirectory() as td:
            p = self._write(td, {'tes4/a.nif': [0, 0, 0, 1, 1, 1, 2],
                                 '__schema__': [BOUNDS_SCHEMA_VERSION - 1]})
            assert bounds_cache_is_current(p) is False

    def test_missing_and_corrupt_cache_report_stale(self):
        from asset_convert.collision.collision_extract import bounds_cache_is_current
        with tempfile.TemporaryDirectory() as td:
            assert bounds_cache_is_current(
                os.path.join(td, 'nope.json')) is False
            bad = os.path.join(td, 'bad.json')
            with open(bad, 'w', encoding='utf-8') as fh:
                fh.write('{not json')
            assert bounds_cache_is_current(bad) is False


class TestFalloutAidtTiers:
    """FO3/FNV stores Aggression and Confidence in the TES5 enums already.

    See docs/commentary/record_convert_falloutnv_actors.md#aggression-is-already-a-tier.
    """

    def test_tiers_pass_through_unscaled(self):
        """Every legal FNV (aggression, confidence) pair survives verbatim."""
        from record_convert.record_types.actors_falloutnv import aidt_tiers
        for aggr in range(4):
            for conf in range(5):
                rec = {'AIDT.Aggression': str(aggr),
                       'AIDT.Confidence': str(conf)}
                assert aidt_tiers(rec) == (aggr, conf)

    def test_out_of_range_bytes_clamp_to_the_enum(self):
        """A plugin may author a byte the enum has no name for."""
        from record_convert.record_types.actors_falloutnv import aidt_tiers
        rec = {'AIDT.Aggression': '200', 'AIDT.Confidence': '200'}
        assert aidt_tiers(rec) == (3, 4)

    def test_aggro_radius_warns_out_to_it_and_attacks_inside_the_guard_mult(self):
        """Counted warnings (Warn/Attack) out to the radius, attack within radius × fGuardPackageAttackRadiusMult,
        Warn no wider than Attack; none without the behavior."""
        from record_convert.record_types.actors_falloutnv import aggro_radius
        get = {'fGuardPackageAttackRadiusMult': 0.5}.__getitem__
        rec = {'AIDT.AggroRadiusBehavior': '1', 'AIDT.AggroRadius': '700'}
        assert aggro_radius(rec, get) == (1, (350, 700, 350))
        assert aggro_radius({**rec, 'AIDT.AggroRadiusBehavior': '0'}, get) == (0, (0, 0, 0))
