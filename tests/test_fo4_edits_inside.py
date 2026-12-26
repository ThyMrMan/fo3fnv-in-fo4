"""A mod's edits of records our build writes inside others, or makes only on use (edits_inside), and its new
recordings of a master's lines (rerecorded)."""

from collections import Counter
from types import SimpleNamespace

import pytest

from fo4_import.pipeline import export_index as X
from fo4_import.spike import rerecorded, voice
from fo4_import.spike.edits_inside import Edits, remake
from fo4_import.spike.npcs import MADE_SITE
from fo4_import.spike.placeable_water import OPEN_SITE

GAME, MOD = 'FalloutNV.esm', 'Mod.esp'


@pytest.fixture(autouse=True)
def _fresh_exports():
    """No export folder of an earlier test."""
    X.export_masters.cache_clear()
    voice._voice_roots.cache_clear()


def _plugin(root, name: str, masters: list, **types):
    """Export folder `name` under `root` with `masters` and `types` {signature: records}."""
    folder = root / name
    folder.mkdir()
    (folder / '_HEADER.txt').write_text(''.join(f'Master[{i}]={m}\n' for i, m in enumerate(masters)), encoding='utf-8')
    for sig, records in types.items():
        text = ''.join('---RECORD_BEGIN---\n' + ''.join(f'{k}={v}\n' for k, v in {'Signature': sig, **r}.items())
                       + '---RECORD_END---\n' for r in records)
        (folder / f'{sig}.txt').write_text(text, encoding='utf-8')
    return folder


def _rec(fid: str, edid: str, **fields) -> dict:
    """An export record."""
    return {'FormID': fid, 'EditorID': edid, **fields}


def test_a_changed_effect_reaches_the_guns_the_mod_does_not_hold(tmp_path):
    """Effect -> enchantment -> gun are followed by name or FormID; a record held just as the game has it, and a gun
    on another enchantment, are no edit."""
    weapons = [_rec('00000030', 'Burner', EITM='00000020'), _rec('00000031', 'Plain', EITM='00000021')]
    _plugin(tmp_path, GAME, [], WEAP=weapons, MGEF=[_rec('00000010', 'Fire', Speed='1'), _rec('00000011', 'Ice')],
            ENCH=[_rec('00000020', 'Burn', **{'Effect[0].EFID': 'Fire'}), _rec('00000021', 'Chill', **{'Effect[0].EFID': 'Ice'})])
    mod = _plugin(tmp_path, MOD, [GAME], MGEF=[_rec('00000010', 'Fire', Speed='2'), _rec('00000011', 'Ice', RecordFlags='8')])
    edits = Edits(mod)
    assert list(edits.changed['MGEF']) == [0x10]
    assert {fid: sig for fid, (sig, _) in edits.carriers.items()} == {0x20: 'ENCH', 0x30: 'WEAP'}


def test_an_enchantment_exported_without_its_effects_name_is_no_edit(tmp_path):
    """An old export's blank effect leaves the gun as its master has it; the same change with the name reaches it."""
    name = 'Effect[0].EFID'
    _plugin(tmp_path, GAME, [], WEAP=[_rec('00000030', 'Burner', EITM='00000020')], MGEF=[_rec('00000010', 'Fire')],
            ENCH=[_rec('00000020', 'Burn', **{name: 'Fire', 'Effect[0].Magnitude': '5'})])
    for mod, effect, found in (('Old.esp', '', []), ('New.esp', 'Fire', [0x30])):
        ench = _rec('00000020', 'Burn', **{name: effect, 'Effect[0].Magnitude': '9'})
        assert list(Edits(_plugin(tmp_path, mod, [GAME], ENCH=[ench])).carriers) == found


def test_a_changed_projectile_makes_the_guns_firing_it_again(tmp_path):
    """By the gun's own projectile, and by its round's; the guns are made, not taken as the mod's edit."""
    _plugin(tmp_path, GAME, [], PROJ=[_rec('00000040', 'Shot', Speed='1')],
            AMMO=[_rec('00000050', 'Round', **{'DAT2.Projectile': '00000040'})],
            WEAP=[_rec('00000030', 'A', **{'DNAM.Projectile': '00000040'}), _rec('00000031', 'B', NAM0='00000050'),
                  _rec('00000032', 'C')])
    edits = Edits(_plugin(tmp_path, MOD, [GAME], PROJ=[_rec('00000040', 'Shot', Speed='2')]))
    assert edits.shooters == {0x30, 0x31} and not edits.carriers


def test_a_mod_editing_only_a_water_type_makes_it_again_as_its_master_did(tmp_path):
    """The master made it for outdoor water: made so again, no pool's; a type no master made is left (#286)."""
    waters = [_rec('00000060', 'Lake', Look='1'), _rec('00000061', 'Unused', Look='1')]
    _plugin(tmp_path, GAME, [], WATR=waters)
    mod = _plugin(tmp_path, MOD, [GAME], WATR=[{**rec, 'Look': '2'} for rec in waters])
    made = []
    builder = SimpleNamespace(
        counts=Counter(), placeable_water=SimpleNamespace(of=lambda fid, out: made.append((fid, out)) or 1),
        writer=SimpleNamespace(from_master=lambda site, key: 1 if (site, key) == (OPEN_SITE, '00000060') else None))
    remake(builder, Edits(mod))
    assert made == [(0x60, True)] and builder.counts['edits remade (WATR)'] == 1


def test_a_line_the_mod_records_again_goes_under_its_masters_voice_folder(tmp_path):
    """Both INFOs of the game's line, held or not, get the mod's recording under FalloutNV.esm; a game built into the
    same Data folder keeps its own."""
    line = {'FormID': '00000101', 'ResponseCount': '1', 'Response[0].ResponseText': 'Hi.'}
    game, mod = _plugin(tmp_path, GAME, []), _plugin(tmp_path, MOD, [GAME])
    for folder in (game, mod):
        kind = folder / 'sound' / 'voice' / 'falloutnv.esm' / 'maleadult01'
        kind.mkdir(parents=True)
        (kind / 'q_t_00000101_1.ogg').write_bytes(folder.name.encode())
    assert [path.read_bytes() for path in voice.index_recordings(voice.fnv_folders(mod, 'MaleAdult01')).values()] == [
        MOD.encode()]
    keys = {"'INFO 00000101 1 at answer'": 0x900, "'INFO 00000101 1 at bark'": 0x901, "'INFO 00000102 1 at bark'": 0x902}
    ledgers = SimpleNamespace(ledgers={1: SimpleNamespace(sites={('id', MADE_SITE): keys})},
                              given=lambda index, key: key)
    writer = SimpleNamespace(master_ledgers=ledgers, masters=['Fallout4.esm', GAME])
    builder = SimpleNamespace(writer=writer, in_masters={0x01000900, 0x01000901, 0x01000902},
                              say=SimpleNamespace(outside=[line], lines={}))
    kinds = {0x10: ('MaleAdult01', 0)}
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(rerecorded, 'fnv_voice_types', lambda: kinds)
        found = rerecorded.jobs(builder, mod, tmp_path / 'data', tmp_path)
        (tmp_path / 'data').mkdir()
        (tmp_path / 'data' / GAME).write_bytes(b'')
        assert not rerecorded.jobs(builder, mod, tmp_path / 'data', tmp_path)
    assert [(job[0].parts[-6], job[1].relative_to(tmp_path).as_posix()) for job in found[GAME]] == [
        (MOD, f'Sound/Voice/{GAME}/FNV_MaleAdult01/{name}_1.fuz') for name in ('00000900', '00000901')]
