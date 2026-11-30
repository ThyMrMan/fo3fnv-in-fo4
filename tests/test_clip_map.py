"""The clip map tool: which of an entry's clips a converter's rows fill, and what is left under which kind."""

from types import SimpleNamespace

from fo4_import.havok.gun_anim_text import entry_id
from fo4_import.havok.gun_clips import ADDITIVE, NORMAL
from tools.audit import clip_map


def _census(hints: dict):
    """A Census whose clips' blend hints are `hints` ({path: hint or None})."""
    census = clip_map.Census.__new__(clip_map.Census)
    census.clips = SimpleNamespace(header=lambda path: None if hints.get(path) is None
                                   else SimpleNamespace(blend_hint=hints[path]))
    return census


def test_a_row_fills_a_clip_the_entry_has_from_a_file_fnv_ships(tmp_path):
    """A row counts when the entry has its clip and FNV its .kf; an automatic's loops count for automatic guns only."""
    for stem in ('1hpaim', '1hpequip', '1hpattackloop'):
        (tmp_path / f'{stem}.kf').write_bytes(b'kf')
    resolved = {n: n for n in ('wpnidleready', 'wpnequip', 'wpnreload', 'wpnfireautoreadyforward')}
    names = {'attack': 'attackleft', 'letter': 'a', 'auto': False, 'sights': True}
    rows = clip_map.gun_rows(tmp_path, '1hp', names, 1, resolved)
    assert rows == {'wpnidleready': ('1hpaim', None), 'wpnequip': ('1hpequip', None)}
    loops = clip_map.gun_rows(tmp_path, '1hp', {**names, 'auto': True}, 1, resolved)
    assert loops['wpnfireautoreadyforward'] == ('1hpattackloop', 'loop')


def test_an_unfilled_clip_is_listed_under_its_kind():
    """A whole pose, an additive layer, a paired clip (whatever its hint) and one the header can't read; a filled one is out."""
    paths = {n: f'A\\{n}.hkx' for n in ('sprint', 'recoil', 'lossless', 'idle')}
    paths['kill'] = 'A\\Paired\\kill.hkx'
    census = _census({paths['sprint']: NORMAL, paths['recoil']: ADDITIVE, paths['kill']: NORMAL})
    found = clip_map.gaps(census, paths, {'idle'})
    assert found == {clip_map.POSE: ['sprint'], clip_map.LAYER: ['recoil'], clip_map.PAIR: ['kill'],
                     clip_map.UNREAD: ['lossless']}
    assert clip_map.gap_lines(found, True) == ['    additive layer 1, paired 1, unread 1, whole pose 1']


def test_an_entrys_clips_leave_out_the_graphs_its_file_data_names():
    """played() reads the entry's own file data, the graphs beside the clips left out; {} without file data."""
    entry = {'paths': ['Actors\\A'], 'graph': 'Actors\\A\\Behaviors\\G.hkx'}
    lines = ['3', '1', '5', '2', 'Actors\\A\\Animations\\WPNIdle.hkx', 'Actors\\A\\Behaviors\\G.hkx']
    census = clip_map.Census.__new__(clip_map.Census)
    text = {entry_id(entry['paths'], entry['graph']): 'file'}
    census.clips = SimpleNamespace(
        anim_text=text, clip_paths=clip_map.GunClips.clip_paths,
        archives=SimpleNamespace(read=lambda name: '\r\n'.join(lines).encode()))
    assert census.played(entry) == {'wpnidle': 'Actors\\A\\Animations\\WPNIdle.hkx'}
    text.clear()
    assert census.played(entry) == {}
