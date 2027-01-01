"""FalloutHelpers.esl's race gates: FNV creatures on Fallout 4's races drop FO4-only race behaviour.

A converted creature is a copy of an FO4 creature on its race, so it runs
that race's ability. Some abilities do what FNV's creature never did: the
protectron, Mister Handy and sentry bot scripts (RobotSelfDestructScript)
self-destruct a robot left without an attack and set it on fire, the
deathclaw's (deathclawRaceScript) roar places a fear explosion, the
behemoth's slams place damaging explosions and the mirelurk king blurs
itself. Each such ability is overridden here: its scripted effects run only
without the converted-creature keyword (a condition put first, so it ANDs with
the effect's own). A robot ability also gains F3NV_RobotFrenzy,
on with the keyword, since the vanilla script is also what frenzies a robot
with a crippled combat inhibitor, which FNV robots do. Vanilla creatures
carry no such keyword.

What the races' unarmed weapons do besides damage (a ghoul's radiation) is
off in the same way for an attacker with the keyword.

See: docs/fork/fo4_creature_audit.md#race-abilities, docs/fork/fo4_creature_audit.md#stings
"""

import struct

from fo4_import.base.strings import as_text
from fo4_import.base.vmad import object_scripts, read_entry
from fo4_import.base.writer import pack_fo4_record
from fo4_import.spike.records import RUN_SUBJECT, RUN_TARGET, pack_ctda, pack_kywd
from record_convert.base.plugin_reader import first_sub, subrecords, walk
from record_convert.base.writer import pack_string_subrecord, pack_subrecord
from script_convert.constants import FALLOUT4_HELPER_CREATURE_KEYWORD, FALLOUT4_HELPER_ROBOT_FRENZY

#: Fallout4.esm race abilities with FO4-only behaviour -> whether FNV's robot frenzy replaces it.
GATED_ABILITIES = {'AbRaceProtectron': True, 'AbRaceMrHandy': True, 'AbRaceSentryBot': True,
                   'AbRaceDeathclaw': False, 'AbRaceBehemoth': False, 'AbMirelurkKingCloakSpell': False}
TEMPLATE_EFFECT = 'abSentryBotRaceEffect'
KEYWORD_EDID, FRENZY_EDID, SCRIPT = 'F3NV_FalloutCreature', 'F3NV_RobotFrenzyEffect', 'F3NV_RobotFrenzy'
#: F3NV_RobotFrenzy property -> the template effect's RobotSelfDestructScript property it takes the form of.
FRENZY_PROPS = {'BrainCondition': 'BrainCondition', 'FrenzyShader': 'PRobotFrenzyFXS',
                'FrenzyLight': 'PFrenzyFXSLightVE'}
#: Condition function HasKeyword; record flag Compressed, cleared on a copied record (its body is written raw).
HAS_KEYWORD, COMPRESSED = 560, 0x40000
#: A VMAD's header before its first script entry (version, object format, script count).
VMAD_HEADER = 6


def race_records(fo4: bytes, own_id) -> list:
    """[(signature, record)]: the keyword, the frenzy effect, the overridden race abilities and sting_records, `own_id`
    giving a helper object id's FormID."""
    keyword, frenzy = own_id(FALLOUT4_HELPER_CREATURE_KEYWORD), own_id(FALLOUT4_HELPER_ROBOT_FRENZY)
    found, scripted = {}, set()
    for rec, _ in walk(fo4, b'SPEL', b'MGEF'):
        subs = dict(subrecords(rec.body))
        if rec.sig == b'MGEF' and b'VMAD' in subs:
            scripted.add(rec.form_id)
        edid = subs.get(b'EDID', b'').rstrip(b'\0').decode('cp1252')
        if edid in GATED_ABILITIES or edid == TEMPLATE_EFFECT:
            found[edid] = rec
    out = [('KYWD', pack_kywd(keyword, KEYWORD_EDID, 0)), ('MGEF', frenzy_effect(found[TEMPLATE_EFFECT], frenzy))]
    out += [('SPEL', gated(found[edid], keyword, RUN_SUBJECT, scripted, frenzy if robot else 0))
            for edid, robot in GATED_ABILITIES.items()]
    return out + sting_records(fo4, keyword)


def sting_records(fo4: bytes, keyword: int) -> list:
    """[('ENCH', record)]: the object effects of the races' unarmed weapons, off when the attacker has `keyword`.
    See: docs/fork/fo4_creature_audit.md#stings
    """
    found = {rec.form_id: rec for rec, _ in walk(fo4, b'RACE', b'WEAP', b'ENCH')}
    stings = {}
    for race in [rec for rec in found.values() if rec.sig == b'RACE']:
        weapon = found.get(_link(race, b'UNWP'))
        sting = found.get(_link(weapon, b'EITM')) if weapon else None
        if sting:
            stings[sting.form_id] = sting
    return [('ENCH', gated(sting, keyword, RUN_TARGET)) for _, sting in sorted(stings.items())]


def _link(rec, tag: bytes) -> int:
    """The FormID `rec` holds under `tag`, 0 for none."""
    return int.from_bytes(first_sub(rec.body, tag) or b'', 'little')


def frenzy_effect(template, fid: int) -> bytes:
    """MGEF `fid`: script effect `template` (a robot race effect) running F3NV_RobotFrenzy, with no conditions."""
    _, objects, _ = read_entry(dict(subrecords(template.body))[b'VMAD'], VMAD_HEADER)[0]
    vmad = object_scripts([(SCRIPT, {prop: objects[theirs] for prop, theirs in FRENZY_PROPS.items()}, {})])
    subs = b''
    for tag, data in subrecords(template.body):
        if tag == b'EDID':
            subs += pack_string_subrecord('EDID', FRENZY_EDID)
        elif tag == b'VMAD':
            subs += pack_subrecord('VMAD', vmad)
        elif tag != b'CTDA':
            subs += pack_subrecord(tag.decode(), data)
    return pack_fo4_record('MGEF', fid, template.flags & ~COMPRESSED, subs)


def gated(rec, keyword: int, whose: int, only: 'set | None' = None, frenzy: int = 0) -> bytes:
    """SPEL or ENCH `rec` with its effects (`only` the MGEFs given) off when the actor in the condition slot `whose`
    has `keyword`, its other effects (Mister Handy's water walking) as they were, and `frenzy` (0: none) added, on
    for it."""
    groups, head = [], b''
    for tag, data in subrecords(rec.body):
        data = as_text(tag, data)
        if tag == b'EFID':
            groups.append([struct.unpack('<I', data)[0], pack_subrecord('EFID', data), b''])
        elif groups:
            groups[-1][1 if tag == b'EFIT' else 2] += pack_subrecord(tag.decode(), data)
        else:
            head += pack_subrecord(tag.decode(), data)
    subs, effect = head, None
    for fid, item, conditions in groups:
        off = only is None or fid in only
        effect = item[item.index(b'EFIT'):] if off else effect
        subs += item + (pack_ctda(0, 0.0, HAS_KEYWORD, keyword, run_on=whose) if off else b'') + conditions
    if frenzy:
        subs += pack_subrecord('EFID', struct.pack('<I', frenzy)) + effect + pack_ctda(0, 1.0, HAS_KEYWORD, keyword)
    return pack_fo4_record(rec.sig.decode(), rec.form_id, rec.flags & ~COMPRESSED, subs)
