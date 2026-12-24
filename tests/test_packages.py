"""PACK conversion: script-driven topics, patrol markers and commented-out script packages."""

import struct


# --- GetVMScriptVariable actor scripts move base->placed ref --------------
# GetVMScriptVariable(ref, "::var_var") reads the property off the script on the
# REFERENCE named in param1, not the base actor.  So an actor gated by such a
# package condition must carry the variable-bearing script on its placed ACHR,
# or the condition never passes and the quest package never wins (Pinarus stays
# put).  Verified against Skyrim.esm: 100% of vanilla func-630 package
# conditions name a REFR that carries its own VMAD.


def test_commented_out_addscriptpackage_is_not_resurrected():
    """A disabled call must stay disabled.

    The export escapes script newlines/tabs as the LITERAL sequences \r\n and
    \t, so a `;` comment runs to the escaped newline rather than a real one.
    Scanning the raw text treats every commented-out call as live — Nehrim's
    StartCelleTrigZonePlayerStoryvar01SCRIPT carries
    `;\tCelebroRef.AddScriptPackage, ...`, and attaching it would resurrect
    content the author deliberately cut. The escaped `\t` also has to be
    resolved or the ref name is captured as `tCelebroRef` and resolves to
    nothing.
    """
    from record_convert.packages.aliases import build_script_assigned_packages

    by_type = {'SCPT': [{
        'FormID': '00001111', 'EditorID': 'S',
        'SCTX': 'scn S\r\n;\tCelebroRef.AddScriptPackage, Pkg\r\n'
                '\tCelebroRef.AddScriptPackage, LivePkg\r\n',
    }]}
    fid_to_edid = {0x00000D91: 'CelebroRef', 0x00000E9D: 'Pkg',
                   0x00000E9E: 'LivePkg'}
    assigned = build_script_assigned_packages(by_type, fid_to_edid)
    assert 0x00000E9D not in assigned, 'commented-out call was resurrected'
    assert assigned.get(0x00000E9E) == {0x00000D91}, \
        'the live call on the next line must still resolve (tab-stripped)'


class TestFalloutPackageTypes:
    """FO3/FNV Patrol, Guard, Dialogue and Use Weapon get their Skyrim templates.

    See docs/commentary/record_convert_package.md#fallout-package-types.
    """

    def test_a_dialogue_package_topic_is_script_driven(self):
        """Kept from the NPC-to-NPC drop, and aimed at its target for the retarget."""
        from record_convert.dialogue.say_topics import build_say_topic_dispositions
        by_type = {'DIAL': [{'FormID': '00118A74', 'EditorID': 'VFSOrrisLeaves'}],
                   'PACK': [{'FormID': '1', 'PKDT.Type': '15', 'PTDT.Target': '00000014',
                             'PKDD.Topic': '00118A74', 'PKDD.Type': 'SayTo'}]}
        assert build_say_topic_dispositions(by_type)[0x118A74][0] == 'ref'


class TestFalloutPatrolPoints:
    """FO3/FNV patrol points: Skyrim's patrol data, and an arrival topic for the embedded script.

    See docs/commentary/record_convert_package.md#patrol-points.
    """

    @staticmethod
    def _by_type():
        """A patrol package starting at M1, the chain M1 -> M2, and M2's script."""
        return {'PACK': [{'FormID': '00001000', 'PKDT.Type': '13', 'PLDT.Type': '0',
                          'PLDT.Location': '0000A001'}],
                'REFR': [{'FormID': '0000A001', 'XLKR.LinkedRef': '0000A002',
                          'Patrol.IdleTime': '0.5'},
                         {'FormID': '0000A002', 'XLKR.LinkedRef': '0000A001',
                          'Patrol.IdleTime': '2.0', 'Patrol.Topic': '00107470',
                          'Patrol.Script': 'moveto REPHQ2ndTeleport1'}]}

    def test_the_marker_fragment_runs_the_body_then_says_its_topic(self):
        """A TopicInfo fragment: the body on akSpeakerRef as the line ends, then the marker's own topic."""
        from script_convert.cross_ref import CrossRefGraph
        from script_convert.patrol_scripts import patrol_psc
        xref = CrossRefGraph()
        xref.formid_to_edid['00107470'] = 'VFreeformNellisPeteMural01'
        psc = patrol_psc(self._by_type()['REFR'][1], xref)
        assert 'extends TopicInfo' in psc and 'OnCellAttach' not in psc
        end = psc.split('Function Fragment_0(ObjectReference akSpeakerRef)', 1)[1].split('EndFunction')[0]
        assert 'akSpeakerRef.MoveTo(' in end
        assert end.index('MoveTo(') < end.index('Say(')

    def test_a_form_array_property_packs_every_formid(self):
        """VMAD property type 11: a count, then one object entry per FormID."""
        from script_convert.pipeline import build_vmad_object_script
        vmad = build_vmad_object_script('X', None, {'P': ('objects', [0x0100A001, 0x0100A002])})
        at = vmad.index(b'P') + 1
        assert struct.unpack_from('<BBI', vmad, at) == (11, 1, 2)
        assert struct.unpack_from('<HhIHhI', vmad, at + 6) == (0, -1, 0x0100A001, 0, -1, 0x0100A002)

    def test_a_topic_only_a_marker_says_is_script_driven(self):
        """Kept from the NPC-to-NPC drop, so the marker's PDTO names a real topic."""
        from script_convert.pipeline import scan_say_topics
        by_type = dict(self._by_type(), DIAL=[{'FormID': '00107470',
                                               'EditorID': 'VFreeformNellisPeteMural01'}])
        assert 'vfreeformnellispetemural01' in scan_say_topics(by_type)
