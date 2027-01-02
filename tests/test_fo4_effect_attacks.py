"""The FO4 attacks that cast a creature's FNV unarmed attack effect.

See: docs/fork/fo4_pipeline.md#effect-attacks
"""

import struct
from types import SimpleNamespace

import pytest

from fo4_import.spike import attack_spells as AS
from fo4_import.spike import creature_attacks as CA
from fo4_import.spike import effect_attacks as EA
from record_convert.base.plugin_reader import subrecords
from record_convert.base.writer import pack_subrecord

#: The radscorpion's groups, and its style: it power attacks half the time, 30 plain to 70 forward.
SCORPION = frozenset({'attackleft', 'attackright', 'attackpower', 'attackforwardpower'})
STINGS = {'CSTD.PowerAttackChance': '49', 'CSTD.FalloutFlags': '1', 'CSTD.PowerAttackNormal': '30',
          'CSTD.PowerAttackForward': '70'}


def _list(*attacks) -> bytes:
    """ATKD/ATKE of `attacks`: (weight, flags)."""
    return b''.join(pack_subrecord('ATKD', CA.ATKD.pack(1.0, weight, 0x999, flags, 0.0, 35.0, 0.0, 0.0, 0.0, 1.0, 0))
                    + pack_subrecord('ATKE', f'a{i}'.encode() + b'\0') for i, (weight, flags) in enumerate(attacks))


def _read(subs: bytes) -> list:
    """[(weight, spell)] of each attack of `subs`."""
    return [CA.ATKD.unpack_from(data)[1:3] for tag, data in subrecords(subs) if tag == b'ATKD']


def test_the_sting_poisons_as_often_as_fnvs():
    """A radscorpion's poison is on 70 % of its power attacks: the two attacks Fallout4.esm gives a sting's spell, not
    the third power attack or a claw; the power attacks keep their share of all attacks."""
    effect = EA.effect_of(0x1234, 'attackforwardpower', SCORPION, [STINGS])
    assert effect == (0x1234, 'attackforwardpower', pytest.approx(0.7), 0.5)
    out = _read(EA.with_effect(_list((2.0, 0), (2.0, CA.POWER), (2.0, CA.POWER), (2.0, CA.POWER), (0.0, CA.POWER)),
                               effect, [0, 1, 1, 0, 1]))
    assert [spell for _, spell in out] == [0, 0x1234, 0x1234, 0, 0]
    weights = [weight for weight, _ in out]
    assert weights[1] + weights[2] == pytest.approx(0.7 * sum(weights[1:])) and weights[4] == 0.0
    assert sum(weights[1:]) == pytest.approx(3 * weights[0]) and min(weights[:4]) >= 1.0


def test_an_effect_of_any_attack_is_on_every_attack():
    """EAMT 255 (the cazador's poison): every attack casts it, the weights unchanged; no effect: none does."""
    attacks = _list((1.0, 0), (3.0, CA.POWER))
    any_attack = EA.effect_of(7, '', SCORPION, [STINGS])
    assert _read(EA.with_effect(attacks, any_attack, [0, 0])) == [(1.0, 7), (3.0, 7)]
    assert _read(EA.with_effect(attacks, None, [1, 1])) == [(1.0, 0), (3.0, 0)]


def test_a_body_without_the_kind_takes_the_share_of_all_attacks():
    """A bighorner's knockback is on its forward power attack; its Brahmin body has none, so one normal attack of the
    three casts it, as often as FNV's forward power attack of all attacks (0.5 x 0.7)."""
    effect = EA.effect_of(5, 'attackforwardpower', SCORPION, [STINGS])
    out = _read(EA.with_effect(_list((1.0, 0), (1.0, 0), (1.0, 0)), effect, [0, 0, 0]))
    assert [spell for _, spell in out] == [5, 0, 0]
    assert out[0][0] / sum(weight for weight, _ in out) == pytest.approx(0.35)


def test_a_normal_attack_is_one_of_those_the_creature_has():
    """The Legion mongrel's hamstring is on the left bite of two; its power attacks never cast it."""
    effect = EA.effect_of(5, 'attackleft', SCORPION, [STINGS])
    assert effect.share == 0.5
    out = _read(EA.with_effect(_list((1.0, 0), (1.0, CA.POWER), (1.0, 0)), effect, [0, 0, 0]))
    assert [spell for _, spell in out] == [5, 0, 0]


def test_a_direction_no_style_picks_casts_nothing():
    """FalloutNV.esm's nightstalker style weights only directions it has no clip for: no poison, and no power attack.
    A spore carrier's script switches it to a style that only bursts: the mean of the two."""
    stuck = {**STINGS, 'CSTD.PowerAttackNormal': '0', 'CSTD.PowerAttackForward': '0', 'CSTD.PowerAttackLeft': '50'}
    assert EA.effect_of(5, 'attackpower', SCORPION, [stuck]) is None
    assert CA.power_share(stuck, SCORPION) == 0.0 and CA.power_share(stuck) == 0.5
    burst = {**STINGS, 'CSTD.PowerAttackNormal': '0', 'CSTD.PowerAttackForward': '0', 'CSTD.PowerAttackBack': '100'}
    effect = EA.effect_of(5, 'attackbackpower', SCORPION | {'attackbackpower'}, [STINGS, burst])
    assert (effect.share, effect.part) == (0.5, 0.5)


def test_an_unarmed_effect_is_read_with_its_attack(monkeypatch):
    """EITM with EAMT 93 is the forward power attack's, with 255 or none any attack's; no EITM: no effect."""
    eitm = pack_subrecord('EITM', struct.pack('<I', 0x1234))
    bodies = {1: eitm + pack_subrecord('EAMT', struct.pack('<H', 93)), 2: eitm + pack_subrecord('EAMT', b'\xff\0'),
              3: eitm, 4: pack_subrecord('EAMT', b'\xff\0')}
    monkeypatch.setattr(AS, 'plugin_walk', lambda plugin, sig: [(SimpleNamespace(form_id=fid, body=body), None)
                                                                for fid, body in bodies.items()])
    assert AS.unarmed_effects(None) == {1: (0x1234, 'attackforwardpower'), 2: (0x1234, ''), 3: (0x1234, '')}


def test_a_script_names_the_styles_it_switches_to(monkeypatch):
    """Only the combat styles among a script's references, and only scripts that name one."""
    records = {'CSTY': [{'FormID': '000000AA'}], 'SCPT': [{'FormID': '00000001', 'SCRO[0]': '000000AA',
                                                           'SCRO[1]': '000000BB'},
                                                          {'FormID': '00000002', 'SCRO[0]': '000000BB'}]}
    monkeypatch.setattr(EA, 'export_records', lambda export, sig: records[sig])
    EA.script_styles.cache_clear()
    assert EA.script_styles('x') == {1: [0xAA]}
    EA.script_styles.cache_clear()
