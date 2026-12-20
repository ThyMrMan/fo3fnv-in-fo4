"""Compare two screenshot runs offline and write a contact sheet, diff strips, HTML viewer and metrics JSON.

Usage:
    py -3.14 -m tools.lod.lod_compare BEFORE_DIR AFTER_DIR --out OUT_DIR
        [--labels Before After] [--gain 4.0] [--threshold 8] [--panel-width 640]

Accepts either direct screenshot folders (`game_1/`) or parent evidence run folders (`evidence/<run>/`),
matching `*.png` shots by filename stem (skipping failure `shot.png` unless present in both).

See: docs/fork/fo4_terrain_lod_plan.md#checks
"""
import argparse
import html
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

#: Rec. 709 luma weights on 8-bit display RGB values.
LUMA = np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
#: Luma below this (0..255) counts as near-black (catches black mip bleed or missing terrain tiles).
DARK_LUMA = 10.0
#: Header bar height (pixels) above each triptych row.
BAR_HEIGHT = 28
#: Background and text colors for sheets and strips.
BG_COLOR = (22, 24, 28)
BAR_COLOR = (34, 38, 46)
TEXT_COLOR = (235, 238, 244)
FLAG_COLOR = (255, 110, 96)
OK_COLOR = (120, 215, 150)
#: Thresholds that raise automatic issue flags on a compared shot.
LUMA_FLAG = 8.0
DARK_SPIKE_FLAG = 1.5
LOCAL_P99_FLAG = 48.0
LOCAL_MAE_CEIL = 8.0
#: Heatmap anchor points (0..1 -> RGB) for amplified pixel differences.
HEAT_STOPS = np.array([
    [10, 12, 22],
    [60, 28, 120],
    [195, 50, 95],
    [250, 155, 35],
    [255, 252, 210],
], dtype=np.float32)


# ---------------------------------------------------------------------------
#  Discovery and loading
# ---------------------------------------------------------------------------

def collect_shots(folder: Path) -> dict:
    """Maps shot stem -> PNG path inside `folder` (its root or `game_*` subfolders); skips failure `shot.png`."""
    if not folder.is_dir():
        raise FileNotFoundError('screenshot folder not found: %s' % folder)
    dirs = [folder] + sorted(p for p in folder.iterdir() if p.is_dir() and p.name.startswith('game_'))
    found = {}
    for sub in dirs:
        for png in sorted(sub.glob('*.png')):
            if png.stem.lower() == 'shot':
                continue
            found.setdefault(png.stem, png)
    return found


def load_rgb(path: Path) -> np.ndarray:
    """`path` as an HxWx3 uint8 RGB array."""
    with Image.open(path) as im:
        return np.asarray(im.convert('RGB'), dtype=np.uint8)


def align_pair(before: np.ndarray, after: np.ndarray) -> tuple:
    """Returns `(before, aligned_after, size_mismatch)` resized to `before`'s dimensions if resolutions differ."""
    if before.shape[:2] == after.shape[:2]:
        return before, after, False
    h, w = before.shape[:2]
    resized = Image.fromarray(after).resize((w, h), Image.Resampling.BILINEAR)
    return before, np.asarray(resized, dtype=np.uint8), True


# ---------------------------------------------------------------------------
#  Metrics and issue flags
# ---------------------------------------------------------------------------

def pearson_corr(a: np.ndarray, b: np.ndarray) -> float:
    """Pearson correlation of two 2D float arrays; 1.0 when both are constant and equal, 0.0 when one is flat."""
    da = a - float(a.mean())
    db = b - float(b.mean())
    denom = float(np.sqrt((da * da).sum() * (db * db).sum()))
    if denom == 0.0:
        return 1.0 if float(np.abs(a - b).max()) == 0.0 else 0.0
    return float((da * db).sum() / denom)


def classify_flags(metrics: dict) -> list:
    """Automatic defect tags inferred from one shot's metrics."""
    flags = []
    if metrics['size_mismatch']:
        flags.append('SIZE_MISMATCH')
    if metrics['mae'] == 0.0:
        flags.append('IDENTICAL')
    if abs(metrics['luma_shift']) >= LUMA_FLAG:
        flags.append('LUMA_SHIFT')
    if metrics['dark_after'] - metrics['dark_before'] >= DARK_SPIKE_FLAG:
        flags.append('DARK_SPIKE')
    if metrics['p99'] >= LOCAL_P99_FLAG and metrics['mae'] < LOCAL_MAE_CEIL:
        flags.append('LOCAL_SPIKE')
    return flags


def measure_pair(name: str, before: np.ndarray, after: np.ndarray, threshold: int) -> tuple:
    """Computes comparison metrics and raw per-pixel max-channel diff array for one matched shot."""
    size_before = '%dx%d' % (before.shape[1], before.shape[0])
    size_after = '%dx%d' % (after.shape[1], after.shape[0])
    a, b, mismatch = align_pair(before, after)
    fa, fb = a.astype(np.float32), b.astype(np.float32)
    diff = np.abs(fb - fa)
    max_diff = diff.max(axis=2)
    luma_a = fa @ LUMA
    luma_b = fb @ LUMA
    rgb_shift = [round(float(v), 2) for v in (fb.mean(axis=(0, 1)) - fa.mean(axis=(0, 1)))]
    metrics = {
        'name': name,
        'size_before': size_before,
        'size_after': size_after,
        'size_mismatch': mismatch,
        'mae': round(float(diff.mean()), 3),
        'rmse': round(float(np.sqrt((diff * diff).mean())), 3),
        'p99': round(float(np.percentile(max_diff, 99)), 2),
        'pct_changed': round(float((max_diff > threshold).mean() * 100.0), 2),
        'luma_before': round(float(luma_a.mean()), 2),
        'luma_after': round(float(luma_b.mean()), 2),
        'luma_shift': round(float(luma_b.mean() - luma_a.mean()), 2),
        'rgb_shift': rgb_shift,
        'dark_before': round(float((luma_a < DARK_LUMA).mean() * 100.0), 2),
        'dark_after': round(float((luma_b < DARK_LUMA).mean() * 100.0), 2),
        'corr': round(pearson_corr(luma_a, luma_b), 4),
    }
    metrics['flags'] = classify_flags(metrics)
    return metrics, max_diff


# ---------------------------------------------------------------------------
#  Diff visualization and contact sheets
# ---------------------------------------------------------------------------

def render_heatmap(max_diff: np.ndarray, gain: float) -> Image.Image:
    """Amplified `max_diff` (0..255) mapped through `HEAT_STOPS` so subtle seams and shifts stand out."""
    scaled = np.clip((max_diff * gain) / 255.0, 0.0, 1.0) * (len(HEAT_STOPS) - 1)
    lo = np.floor(scaled).astype(np.int32)
    hi = np.minimum(lo + 1, len(HEAT_STOPS) - 1)
    frac = (scaled - lo)[..., None]
    rgb = HEAT_STOPS[lo] * (1.0 - frac) + HEAT_STOPS[hi] * frac
    return Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), mode='RGB')


def scale_panel(image: Image.Image, width: int) -> Image.Image:
    """Resizes `image` to `width` pixels wide preserving aspect ratio."""
    if image.width == width:
        return image
    height = max(1, round(image.height * width / image.width))
    return image.resize((width, height), Image.Resampling.LANCZOS)


def make_strip(before: Image.Image, after: Image.Image, diff_img: Image.Image,
               metrics: dict, labels: tuple, panel_width: int, gain: float) -> Image.Image:
    """Three-panel horizontal strip (Before | After | Amplified Diff) with a metrics header bar."""
    panels = [scale_panel(im, panel_width) for im in (before, after, diff_img)]
    pw, ph = panels[0].size
    strip = Image.new('RGB', (pw * 3, ph + BAR_HEIGHT), BG_COLOR)
    draw = ImageDraw.Draw(strip)
    draw.rectangle((0, 0, pw * 3, BAR_HEIGHT), fill=BAR_COLOR)
    flags = ', '.join(metrics['flags']) if metrics['flags'] else 'OK'
    header = '%s  |  MAE %.2f  RMSE %.2f  p99 %.0f  >thr %.1f%%  dLuma %+.1f  corr %.4f  [%s]' % (
        metrics['name'], metrics['mae'], metrics['rmse'], metrics['p99'],
        metrics['pct_changed'], metrics['luma_shift'], metrics['corr'], flags,
    )
    color = FLAG_COLOR if metrics['flags'] and metrics['flags'] != ['IDENTICAL'] else OK_COLOR
    draw.text((8, 7), header, fill=color)
    titles = (labels[0], labels[1], 'Diff x%.1f' % gain)
    for idx, (panel, title) in enumerate(zip(panels, titles)):
        x0 = idx * pw
        strip.paste(panel, (x0, BAR_HEIGHT))
        draw.rectangle((x0 + 6, BAR_HEIGHT + 6, x0 + 6 + len(title) * 7 + 10, BAR_HEIGHT + 24), fill=(0, 0, 0))
        draw.text((x0 + 11, BAR_HEIGHT + 9), title, fill=TEXT_COLOR)
    return strip


def make_contact_sheet(strips: list) -> Image.Image:
    """Stacks every shot strip vertically into one scannable contact sheet."""
    if not strips:
        return Image.new('RGB', (640, 64), BG_COLOR)
    width = max(im.width for im in strips)
    height = sum(im.height for im in strips)
    sheet = Image.new('RGB', (width, height), BG_COLOR)
    y = 0
    for im in strips:
        sheet.paste(im, (0, y))
        y += im.height
    return sheet


# ---------------------------------------------------------------------------
#  HTML viewer
# ---------------------------------------------------------------------------

HTML_STYLE = """
body{margin:0;background:#14161a;color:#e6e9ef;font:14px/1.45 system-ui,sans-serif;padding:20px}
h1,h2{margin:0 0 12px}
.meta{color:#9aa4b2;margin-bottom:18px}
table{border-collapse:collapse;width:100%;margin-bottom:24px;background:#1c2026}
th,td{padding:7px 10px;border-bottom:1px solid #2b313c;text-align:right;font-variant-numeric:tabular-nums}
th:first-child,td:first-child,th:last-child,td:last-child{text-align:left}
a{color:#7cc4ff;text-decoration:none}
.flag{display:inline-block;padding:1px 6px;border-radius:4px;background:#6b2626;color:#ffd5d2;font-size:12px}
.ok{color:#7cd992}
.card{background:#1c2026;border:1px solid #2b313c;border-radius:8px;padding:14px;margin-bottom:22px}
.card-head{display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;gap:12px;flex-wrap:wrap}
.controls{display:flex;align-items:center;gap:10px}
.slider-wrap{position:relative;overflow:hidden;border-radius:4px;background:#000;max-width:1280px}
.slider-wrap img{display:block;width:100%;height:auto;user-select:none}
.slider-wrap .overlay{position:absolute;inset:0;width:50%;overflow:hidden;border-right:2px solid #7cc4ff}
.slider-wrap .overlay img{width:auto;max-width:none;height:100%}
.diff-img{display:none;max-width:1280px;width:100%;border-radius:4px}
"""

HTML_SCRIPT = """
document.querySelectorAll('.card').forEach(card => {
  const range = card.querySelector('input[type=range]');
  const overlay = card.querySelector('.overlay');
  const overImg = overlay.querySelector('img');
  const baseImg = card.querySelector('.base');
  const sync = () => {
    overlay.style.width = range.value + '%';
    overImg.style.width = baseImg.clientWidth + 'px';
  };
  range.addEventListener('input', sync);
  window.addEventListener('resize', sync);
  baseImg.addEventListener('load', sync);
  sync();
  const btn = card.querySelector('.toggle-diff');
  const wrap = card.querySelector('.slider-wrap');
  const diff = card.querySelector('.diff-img');
  btn.addEventListener('click', () => {
    const showDiff = diff.style.display !== 'block';
    diff.style.display = showDiff ? 'block' : 'none';
    wrap.style.display = showDiff ? 'none' : 'block';
    btn.textContent = showDiff ? 'Show slider' : 'Show diff';
  });
});
"""


def html_row(m: dict) -> str:
    """One summary table row for shot metrics `m`."""
    name = html.escape(m['name'])
    flags = ' '.join('<span class="flag">%s</span>' % html.escape(f) for f in m['flags'])
    badge = flags or '<span class="ok">OK</span>'
    return (
        '<tr><td><a href="#shot-%s">%s</a></td><td>%.2f</td><td>%.2f</td><td>%.0f</td>'
        '<td>%.1f%%</td><td>%+.1f</td><td>%.4f</td><td>%s</td></tr>'
    ) % (name, name, m['mae'], m['rmse'], m['p99'], m['pct_changed'], m['luma_shift'], m['corr'], badge)


def html_card(m: dict, labels: tuple) -> str:
    """Interactive before/after swipe card with diff toggle for shot `m`."""
    name = html.escape(m['name'])
    la, lb = html.escape(labels[0]), html.escape(labels[1])
    flags = ' '.join('<span class="flag">%s</span>' % html.escape(f) for f in m['flags']) or '<span class="ok">OK</span>'
    return (
        '<div class="card" id="shot-%s">'
        '<div class="card-head"><div><strong>%s</strong> %s '
        '<span class="meta">(%s -> %s | MAE %.2f | p99 %.0f | dLuma %+.1f | dRGB %s)</span></div>'
        '<div class="controls"><span>%s</span><input type="range" min="0" max="100" value="50"><span>%s</span>'
        '<button type="button" class="toggle-diff">Show diff</button>'
        '<a href="shots/%s_compare.png">Full strip</a></div></div>'
        '<div class="slider-wrap"><img class="base" src="shots/%s_after.jpg" alt="%s">'
        '<div class="overlay"><img src="shots/%s_before.jpg" alt="%s"></div></div>'
        '<img class="diff-img" src="shots/%s_diff.jpg" alt="diff"></div>'
    ) % (
        name, name, flags, m['size_before'], m['size_after'], m['mae'], m['p99'], m['luma_shift'],
        m['rgb_shift'], la, lb, name, name, lb, name, la, name,
    )


def write_html(out_dir: Path, summary: dict, labels: tuple) -> None:
    """Writes a self-contained `index.html` comparison report into `out_dir`."""
    rows = '\n'.join(html_row(m) for m in summary['shots'])
    cards = '\n'.join(html_card(m, labels) for m in summary['shots'])
    la, lb = html.escape(labels[0]), html.escape(labels[1])
    doc = (
        '<!doctype html><meta charset="utf-8"><title>LOD Compare: %s vs %s</title>'
        '<style>%s</style><h1>LOD Compare: %s vs %s</h1>'
        '<div class="meta">Matched: %d | Only in %s: %d | Only in %s: %d | '
        '<a href="contact_sheet.png">Contact sheet</a> | <a href="metrics.json">metrics.json</a></div>'
        '<table><thead><tr><th>Shot</th><th>MAE</th><th>RMSE</th><th>p99</th>'
        '<th>&gt;thr</th><th>dLuma</th><th>Corr</th><th>Flags</th></tr></thead>'
        '<tbody>%s</tbody></table>%s<script>%s</script>'
    ) % (
        la, lb, HTML_STYLE, la, lb, len(summary['shots']),
        la, len(summary['only_before']), lb, len(summary['only_after']),
        rows, cards, HTML_SCRIPT,
    )
    (out_dir / 'index.html').write_text(doc, encoding='utf-8')


# ---------------------------------------------------------------------------
#  Driver and CLI
# ---------------------------------------------------------------------------

def compare_runs(before_dir: Path, after_dir: Path, out_dir: Path, labels: tuple = ('Before', 'After'),
                 gain: float = 4.0, threshold: int = 8, panel_width: int = 640) -> dict:
    """Compares matched screenshots in `before_dir` and `after_dir`; writes sheets, HTML and `metrics.json`."""
    before_map = collect_shots(before_dir)
    after_map = collect_shots(after_dir)
    common = sorted(set(before_map) & set(after_map))
    shots_dir = out_dir / 'shots'
    shots_dir.mkdir(parents=True, exist_ok=True)
    records, sheet_strips = [], []
    for name in common:
        a_arr = load_rgb(before_map[name])
        b_arr = load_rgb(after_map[name])
        metrics, max_diff = measure_pair(name, a_arr, b_arr, threshold)
        records.append(metrics)
        a_img, b_img = Image.fromarray(a_arr), Image.fromarray(b_arr)
        diff_img = render_heatmap(max_diff, gain)
        strip = make_strip(a_img, b_img, diff_img, metrics, labels, panel_width, gain)
        strip.save(shots_dir / ('%s_compare.png' % name))
        sheet_strips.append(make_strip(a_img, b_img, diff_img, metrics, labels, min(panel_width, 480), gain))
        a_img.save(shots_dir / ('%s_before.jpg' % name), quality=92)
        b_img.save(shots_dir / ('%s_after.jpg' % name), quality=92)
        diff_img.save(shots_dir / ('%s_diff.jpg' % name), quality=92)
    make_contact_sheet(sheet_strips).save(out_dir / 'contact_sheet.png')
    summary = {
        'before_dir': str(before_dir),
        'after_dir': str(after_dir),
        'labels': list(labels),
        'gain': gain,
        'threshold': threshold,
        'only_before': sorted(set(before_map) - set(after_map)),
        'only_after': sorted(set(after_map) - set(before_map)),
        'shots': records,
    }
    (out_dir / 'metrics.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    write_html(out_dir, summary, labels)
    return summary


def format_table(summary: dict) -> str:
    """Plain-text per-shot metrics summary for stdout."""
    lines = ['%-26s %6s %6s %5s %6s %7s %7s  %s' % ('shot', 'MAE', 'RMSE', 'p99', '>thr%', 'dLuma', 'corr', 'flags')]
    for m in summary['shots']:
        flags = ','.join(m['flags']) if m['flags'] else 'OK'
        lines.append('%-26s %6.2f %6.2f %5.0f %5.1f%% %+7.1f %7.4f  %s' % (
            m['name'][:26], m['mae'], m['rmse'], m['p99'], m['pct_changed'], m['luma_shift'], m['corr'], flags))
    if summary['only_before']:
        lines.append('only in %s: %s' % (summary['labels'][0], ', '.join(summary['only_before'])))
    if summary['only_after']:
        lines.append('only in %s: %s' % (summary['labels'][1], ', '.join(summary['only_after'])))
    return '\n'.join(lines)


def parse_args(argv=None):
    """The command line."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('before', type=Path, help='baseline screenshot or evidence run folder')
    ap.add_argument('after', type=Path, help='new screenshot or evidence run folder')
    ap.add_argument('--out', type=Path, required=True, help='output folder for sheets, HTML viewer and metrics.json')
    ap.add_argument('--labels', nargs=2, default=['Before', 'After'], metavar=('A', 'B'),
                    help='display labels for before and after')
    ap.add_argument('--gain', type=float, default=4.0, help='diff heatmap amplification factor (default 4.0)')
    ap.add_argument('--threshold', type=int, default=8, help='per-pixel channel diff threshold (0..255, default 8)')
    ap.add_argument('--panel-width', type=int, default=640, help='per-panel width in each *_compare.png strip')
    return ap.parse_args(argv)


def main(argv=None) -> int:
    """Runs the comparison and prints the metrics table; exits 1 when no shots matched."""
    args = parse_args(argv)
    summary = compare_runs(args.before, args.after, args.out, labels=tuple(args.labels),
                           gain=args.gain, threshold=args.threshold, panel_width=args.panel_width)
    print(format_table(summary))
    print('wrote %s (contact_sheet.png, index.html, metrics.json)' % args.out)
    return 0 if summary['shots'] else 1


if __name__ == '__main__':
    sys.exit(main())
