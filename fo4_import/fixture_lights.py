"""The Fixture Lights plugin: a small shadowless light at each lit lamp or sign the game left without one.

    py -3.14 -m fo4_import.fixture_lights --export export/<plugin> --plugin <built plugin> --out <folder>

Which fixtures, and which light, is spike.fixture_rule's. The plugin is light (.esl), its masters are the built
plugin's then the plugin, and it holds copies of the cells it adds to and the new lights, nothing else, so it is
ticked on or off without touching a build. Load it right after the built plugin, before its DLC and mods, so
their edits of those cells win. A light keeps its fixture's enable parent, emittance and persistence. Once it
is in a mod folder, each build of the plugin makes it again there (build_steps.remake_lights).

See: docs/fork/fo4_look.md#fixture-lights
"""
import argparse
import collections
import struct
from pathlib import Path

from fo4_import.base.install import masters_of
from fo4_import.base.ledger import Ledger, LedgerWriter, ledger_path
from fo4_import.base.source_ids import SourceIds, is_light
from fo4_import.pipeline.build_steps import LIGHTS_PLUGIN
from fo4_import.pipeline.export_index import master_names, unlisted_masters
from fo4_import.spike import records as R
from fo4_import.spike.fixture_rule import DISABLED, FixtureLights
from record_convert.base.plugin_reader import FLAG_DELETED, GRP_WORLD_CHILDREN, REC_HDR, decompress, subrecords, walk
from record_convert.base.writer import pack_group, pack_subrecord

#: derive_formid site of an added light (key: its fixture reference's FormID in the source plugin).
SITE = 'FNV fixture light'
#: The GRUP type of a cell's children, which follow its record.
CELL_CHILDREN = 6
#: Record flag Persistent.
PERSISTENT = 0x400


def plugin_name(built: str) -> str:
    """The Fixture Lights plugin's file name for built plugin `built`."""
    return LIGHTS_PLUGIN.format(Path(built).stem)


class Built:
    """The built plugin's raw cells and worldspaces, its lights' FormIDs, and where each of `wanted` stands."""

    def __init__(self, data, wanted: set):
        """Walk `data` once; `refs`: {FormID: (flags, subrecords, group path)} in file order."""
        self.owners, self.lights, self.refs = {}, set(), {}
        for rec, stack in walk(data, b'LIGH', b'CELL', b'WRLD', b'REFR', bodies=()):
            if rec.sig == b'LIGH':
                self.lights.add(rec.form_id)
            elif rec.sig != b'REFR':
                self.owners[rec.form_id] = (rec.offset, rec.end)
            elif rec.form_id in wanted:
                body = decompress(bytes(data[rec.offset + REC_HDR:rec.end]), rec.flags)
                self.refs[rec.form_id] = rec.flags, dict(subrecords(body)), stack.path()


def nested(tree: dict, data, owners: dict) -> bytes:
    """`tree` ({(GRUP type, label): subtree or records}) packed, a worldspace's or cell's record (its place in `data`
    from `owners`) before its children."""
    out = b''
    for (kind, label), inside in tree.items():
        if kind in (GRP_WORLD_CHILDREN, CELL_CHILDREN):
            start, end = owners[struct.unpack('<I', label)[0]]
            out += bytes(data[start:end])
        out += pack_group(kind, label, inside if isinstance(inside, bytes) else nested(inside, data, owners))
    return out


def _light(fid: int, light, forms: tuple, base_radius: float, fixture: tuple) -> bytes:
    """The REFR of rule light `light` on `fid`: `forms` (its LIGH, its emittance or 0), its radius as an offset from
    the LIGH's `base_radius` (XRDS), and the built `fixture`'s enable parent and persistence."""
    flags, subs, _ = fixture
    base, emittance = forms
    kept = pack_subrecord('XESP', subs[b'XESP']) if b'XESP' in subs else b''
    kept += pack_subrecord('XEMI', struct.pack('<I', emittance)) if emittance else b''
    return R.pack_refr(fid, base, light.pos, (0.0, 0.0, 0.0), radius=light.radius - base_radius,
                       persistent=bool(flags & PERSISTENT), placement=kept)


def placed(rule: FixtureLights, lights: dict, built: Built, ids: SourceIds, writer: LedgerWriter) -> dict:
    """nested()'s tree of the references of `lights` ({built fixture: rule light}), each in its fixture's own group;
    `rule.counts` says which are left out."""
    tree, counts = {}, rule.counts
    for ref, fixture in built.refs.items():
        light = lights[ref]
        forms = tuple(ids.fo4(int(f, 16)) if f else 0 for f in (light.light, light.emittance))
        if any(f >> 24 == ids.own_index and f not in built.lights for f in forms if f):
            counts['left out: its light is not built'] += 1
            continue
        if fixture[0] & (DISABLED | FLAG_DELETED):
            counts['left out: built disabled'] += 1
            continue
        at, (*above, last) = tree, fixture[2]
        for step in above:
            at = at.setdefault(step, {})
        fid = writer.derive_formid(SITE, light.fixture)
        at[last] = at.get(last, b'') + _light(fid, light, forms, float(rule.lights[light.light]['DATA.Radius']), fixture)
        counts['lights'] += 1
    counts['left out: its fixture is not built'] = len(lights) - len(built.refs)
    return tree


def build(export_dir: Path, plugin: Path, out: Path) -> collections.Counter:
    """Write the Fixture Lights plugin of built `plugin` (made from `export_dir`) into folder `out`; what became of
    each fixture, by count."""
    if is_light(plugin):
        raise SystemExit(f"{plugin.name} is a light plugin: its references' FormIDs are not the source's")
    data, target = plugin.read_bytes(), out / plugin_name(plugin.name)
    masters = [*masters_of(data), plugin.name]
    ids = SourceIds(list(master_names(str(export_dir))), masters, len(masters) - 1, unlisted_masters(export_dir))
    rule = FixtureLights(export_dir)
    lights = {ids.fo4(int(light.fixture, 16)): light for light in rule.added(lambda ref: ids.is_own(int(ref['FormID'], 16)))}
    built, writer = Built(data, set(lights)), LedgerWriter(masters=masters, is_esm=False, description='F3NV Fixture Lights')
    writer.make_light()
    writer.use_ledger(Ledger(ledger_path(target)))
    for (_, sig), inside in placed(rule, lights, built, ids, writer).items():
        writer.add_raw_group(sig.decode(), nested(inside, data, built.owners))
    out.mkdir(parents=True, exist_ok=True)
    writer.write(str(target))
    writer.ledger.save()
    return rule.counts


def main() -> None:
    """Command line: build the Fixture Lights plugin."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--export', required=True, type=Path, help="the plugin's export (export/FalloutNV.esm)")
    ap.add_argument('--plugin', required=True, type=Path, help='the finished built plugin (FalloutNV.esm)')
    ap.add_argument('--out', required=True, type=Path, help='folder to write the Fixture Lights plugin into')
    args = ap.parse_args()
    counts = build(args.export, args.plugin, args.out)
    for name, n in sorted(counts.items()):
        print(f'{n:6d} {name}')
    print(args.out / plugin_name(args.plugin.name))


if __name__ == '__main__':
    main()
