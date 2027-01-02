"""Unit tests for the --size resolution override and tools.lod.lod_compare."""
import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from tools.live import fo4_story_cases as SC
from tools.live import fo4_test_instance as TI
from tools.lod import lod_compare as LC


def _save(path: Path, arr: np.ndarray) -> None:
    """Writes RGB array `arr` as PNG at `path`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(arr.astype(np.uint8), mode='RGB').save(path)


def test_parse_size_and_prefs_override(tmp_path):
    """`--size` parses WxH, overrides `iSize W`/`iSize H`, and defaults back to 640x360 when omitted."""
    assert TI.parse_size('1920x1080') == (1920, 1080)
    assert TI.parse_size('1280X720') == (1280, 720)
    for bad in ('1920', '0x1080', '100x100', 'wide x tall'):
        with pytest.raises(ValueError):
            TI.parse_size(bad)
    default_inst = TI.Instance(1, fallout4=tmp_path)
    hd_inst = TI.Instance(1, fallout4=tmp_path, size=(1920, 1080))
    default_ini = TI.set_ini('', TI.prefs_for(default_inst))
    hd_ini = TI.set_ini(default_ini, TI.prefs_for(hd_inst))
    reset_ini = TI.set_ini(hd_ini, TI.prefs_for(default_inst))
    assert 'iSize W=640' in default_ini and 'iSize H=360' in default_ini
    assert 'iSize W=1920' in hd_ini and 'iSize H=1080' in hd_ini
    assert 'iSize W=640' in reset_ini and 'iSize H=360' in reset_ini


def test_story_cases_cli_accepts_size():
    """`fo4_story_cases.parse_args` parses `--size` and `--uncap` and defaults to None / False."""
    plain = SC.parse_args(['tests/story/zz_lod/01_fnv_lod.f4test'])
    hd = SC.parse_args(['--size', '1920x1080', '--uncap', 'tests/story/zz_perf/01_fnv_fps.f4test'])
    assert plain.size is None and not plain.uncap
    assert hd.size == (1920, 1080) and hd.uncap


def test_uncap_toggles_present_interval(tmp_path):
    """`--uncap` writes `iPresentInterval=0` and omitting it resets back to `1`."""
    capped = TI.Instance(1, fallout4=tmp_path)
    uncapped = TI.Instance(1, fallout4=tmp_path, uncap=True)
    ini_uncapped = TI.set_ini('', TI.prefs_for(uncapped))
    ini_reset = TI.set_ini(ini_uncapped, TI.prefs_for(capped))
    assert 'iPresentInterval=0' in ini_uncapped
    assert 'iPresentInterval=1' in ini_reset


def test_fps_record_pan_and_errors(monkeypatch, capsys):
    """`fps <label> <sec> pan` sweeps 4 headings, prints metrics, and fails on 0 frames or unhooked Present."""
    monkeypatch.setattr(SC.time, 'sleep', lambda s: None)

    class FakeBridge:
        """Records `fps` and console calls for `fps_record`."""

        def __init__(self, hooked=True, frames=480):
            """Configures hook status and reported frame count."""
            self.hooked, self.frames, self.calls = hooked, frames, []

        def request(self, cmd, text=''):
            """Handles `fps start` and `fps stop`."""
            self.calls.append((cmd, text))
            if text.startswith('start '):
                return {'status': 'recording', 'hooked': self.hooked}
            return {'frames': self.frames, 'avg_fps': 52.4, 'low_1pct_fps': 31.2,
                    'median_ms': 18.8, 'p99_ms': 32.5, 'over_33ms': 4, 'over_50ms': 1, 'over_100ms': 0,
                    'work_avg_ms': 9.1, 'gpu_avg_ms': 14.2}

        def console(self, line):
            """Records pan angle commands."""
            self.calls.append(('console', line))
            return ''

    bridge = FakeBridge()
    stats = SC.fps_record(bridge, 'nv_freeside_south 16 pan')
    assert stats['frames'] == 480
    assert bridge.calls == [
        ('fps', 'start nv_freeside_south'),
        ('console', 'player.setangle z 0'),
        ('console', 'player.setangle z 90'),
        ('console', 'player.setangle z 180'),
        ('console', 'player.setangle z 270'),
        ('fps', 'stop'),
    ]
    printed = capsys.readouterr().out
    assert 'fps nv_freeside_south: avg 52.4 | 1% low 31.2' in printed and 'work 9.1 ms | card 14.2 ms' in printed
    with pytest.raises(SC.CaseFailed, match='Present hook'):
        SC.fps_record(FakeBridge(hooked=False), 'spot 4')
    with pytest.raises(SC.CaseFailed, match='0 frames'):
        SC.fps_record(FakeBridge(frames=0), 'spot 4')
    with pytest.raises(SC.CaseFailed, match='fps wants'):
        SC.fps_record(bridge, 'bad')


def test_measure_pair_flags_defects():
    """Identical, shifted, dark-band, localized-seam and resized pairs produce the expected flags."""
    base = np.full((64, 96, 3), 100, dtype=np.uint8)
    m_same, _ = LC.measure_pair('same', base, base.copy(), threshold=8)
    assert 'IDENTICAL' in m_same['flags'] and m_same['mae'] == 0.0 and m_same['corr'] == 1.0

    bright = np.full((64, 96, 3), 120, dtype=np.uint8)
    m_luma, _ = LC.measure_pair('luma', base, bright, threshold=8)
    assert 'LUMA_SHIFT' in m_luma['flags'] and m_luma['luma_shift'] == pytest.approx(20.0, abs=0.2)

    dark_band = base.copy()
    dark_band[:6, :, :] = 0
    m_dark, _ = LC.measure_pair('dark', base, dark_band, threshold=8)
    assert 'DARK_SPIKE' in m_dark['flags'] and m_dark['dark_after'] > m_dark['dark_before']

    seam = base.copy()
    seam[30:32, :, :] = 220
    m_local, _ = LC.measure_pair('seam', base, seam, threshold=8)
    assert 'LOCAL_SPIKE' in m_local['flags'] and m_local['p99'] >= 100

    small = np.full((32, 48, 3), 100, dtype=np.uint8)
    m_size, _ = LC.measure_pair('size', base, small, threshold=8)
    assert 'SIZE_MISMATCH' in m_size['flags']


def test_compare_runs_writes_sheet_html_and_metrics(tmp_path):
    """End-to-end compare discovers `game_*` PNGs, skips failure `shot.png`, and writes all outputs."""
    before = tmp_path / 'run_a'
    after = tmp_path / 'run_b'
    out = tmp_path / 'report'
    grad = np.tile(np.linspace(40, 200, 160, dtype=np.uint8), (90, 1))
    img_a = np.stack([grad, grad, grad], axis=2)
    img_b = np.clip(img_a.astype(np.int16) + 12, 0, 255).astype(np.uint8)
    _save(before / 'game_1' / 'nv_ridge.png', img_a)
    _save(before / 'game_1' / 'shot.png', img_a)
    _save(before / 'game_1' / 'only_old.png', img_a)
    _save(after / 'game_1' / 'nv_ridge.png', img_b)
    _save(after / 'game_1' / 'only_new.png', img_b)

    rc = LC.main([str(before), str(after), '--out', str(out), '--labels', 'Phase0', 'Phase3', '--panel-width', '160'])
    assert rc == 0
    assert (out / 'contact_sheet.png').is_file()
    assert (out / 'shots' / 'nv_ridge_compare.png').is_file()
    assert (out / 'index.html').is_file()
    data = json.loads((out / 'metrics.json').read_text(encoding='utf-8'))
    assert [s['name'] for s in data['shots']] == ['nv_ridge']
    assert data['only_before'] == ['only_old']
    assert data['only_after'] == ['only_new']
    assert 'Phase0' in (out / 'index.html').read_text(encoding='utf-8')
