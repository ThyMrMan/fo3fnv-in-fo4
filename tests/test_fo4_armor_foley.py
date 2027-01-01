"""An outfit's movement sounds: whose list, its footstep set, and the armor and addons carrying it."""
import collections
import struct
from types import SimpleNamespace

from fo4_import.spike import armor_foley as F
from record_convert.base.plugin_reader import subrecords, zstr

#: The armors: a template, one that names it, one with its own list, one with neither.
TEMPLATE, NAMES_IT, OWN, NONE = 0x10, 0x11, 0x12, 0x13


def _entry(sound: int, kind: int, chance: int = 100) -> tuple:
    """A SNAM subrecord."""
    return b'SNAM', F.SOUND_ENTRY.pack(sound, chance, kind)


def _foley(monkeypatch, silent: tuple = ()) -> tuple:
    """(ArmorFoley on the armors above, {FormID: (type, subrecords)} written); SOUNs `silent` have no file."""
    armors = {TEMPLATE: [(b'EDID', b'Heavy\0'), (b'BNAM', struct.pack('<I', 1)), _entry(1, 20), _entry(2, 21), _entry(3, 22)],
              NAMES_IT: [(b'EDID', b'Suit\0'), (b'BNAM', bytes(4)), _entry(9, 18), (b'TNAM', struct.pack('<I', TEMPLATE))],
              OWN: [(b'EDID', b'Plastic\0'), (b'BNAM', struct.pack('<I', 1)), _entry(8, 18, 0), _entry(4, 18), _entry(5, 18)],
              NONE: [(b'EDID', b'Rags\0')]}
    monkeypatch.setattr(F, 'source_walk', lambda sig: ())
    written, ids = {}, {}
    writer = SimpleNamespace(
        derive_formid=lambda site, key: ids.setdefault(key, 0x800 + len(ids)),
        add_record=lambda sig, rec: written.update({struct.unpack_from('<I', rec, 12)[0]: (sig, subrecords(rec[24:]))}))
    sounds = SimpleNamespace(descriptor=lambda fnv: 0 if fnv in silent else 0x5000 + fnv,
                             records={n: {'EditorID': f'Fol{n}'} for n in range(10)})
    foley = F.ArmorFoley(SimpleNamespace(writer=writer, sounds=sounds, counts=collections.Counter()))
    foley.armors = armors
    return foley, written


def _paces(written: dict, addon: int) -> list:
    """Per pace of `addon`'s set (walk, run, sprint, sneak, swim): {step tag: its impact's sounds}."""
    def one(fid, tag):
        return struct.unpack('<I', dict(written[fid][1])[tag])[0]
    subs = dict(written[one(addon, b'SNDD')][1])
    steps, out = list(struct.unpack(f'<{len(subs[b"DATA"]) // 4}I', subs[b'DATA'])), []
    for count in struct.unpack('<5I', subs[b'XCNT']):
        part, steps = steps[len(steps) - count:], steps[:len(steps) - count]
        impacts = {zstr(dict(written[s][1])[b'ANAM']): struct.unpack('<II', dict(written[one(s, b'DATA')][1])[b'PNAM'])
                   for s in part}
        out.append({tag: (ground, one(ipct, b'SNAM'), one(ipct, b'NAM1')) for tag, (ground, ipct) in impacts.items()})
    return out


def test_an_armor_uses_its_own_list_else_its_templates(monkeypatch):
    """BNAM decides; an entry that never comes up and a second of one type are passed over."""
    armors = _foley(monkeypatch)[0].armors
    assert F.sounds_of(armors, NAMES_IT) == (TEMPLATE, {20: 1, 21: 2, 22: 3})
    assert F.sounds_of(armors, OWN) == (OWN, {18: 4})
    assert F.sounds_of(armors, NONE)[1] == {}


def test_one_addon_plays_the_sounds_of_every_pace_on_any_ground(monkeypatch):
    """Two armors of one list share it; sprinting runs; it has a slot, people's races, and no model."""
    foley, written = _foley(monkeypatch)
    addon = foley.addon(NAMES_IT)
    assert addon == foley.addon(TEMPLATE) and foley.addon(NONE) == 0
    walk, run, sneak = ((F.ANY_GROUND, 0x5000 + n, 0x5000 + n) for n in (2, 3, 1))
    assert _paces(written, addon) == [dict.fromkeys(F.STEPS, walk), dict.fromkeys(F.STEPS, run),
                                      dict.fromkeys(F.SPRINT, run), dict.fromkeys(F.STEPS, sneak), {}]
    subs = written[addon][1]
    assert dict(subs)[b'BOD2'] == struct.pack('<I', F.SLOT) and not {b'MOD2', b'MOD3'} & dict(subs).keys()
    assert sum(sig == 'ARMA' for sig, _ in written.values()) == 1


def test_a_sound_without_its_file_plays_on_no_step(monkeypatch):
    """A pace of it is empty; an armor with no other sound gets no addon."""
    foley, written = _foley(monkeypatch, silent=(1, 4))
    assert _paces(written, foley.addon(TEMPLATE))[3] == {}
    assert foley.addon(OWN) == 0


def test_the_outfits_addon_leaves_the_slot_and_keeps_the_normal_steps():
    """Only an addon on the body names Fallout 4's default set."""
    body = struct.pack('<I', F.BODY | F.SLOT)
    assert F.without_slot(body) == struct.pack('<I', F.BODY)
    assert F.default_steps(body) == [(b'SNDD', struct.pack('<I', F.DEFAULT_SET))]
    assert F.default_steps(struct.pack('<I', F.SLOT)) == []
