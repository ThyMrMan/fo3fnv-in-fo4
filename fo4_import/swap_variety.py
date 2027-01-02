"""Build a variety add-on: the other looks New Vegas Base Object Swapper mods give a placed object, as copies of the built
record with the mod's model, and the swap list (`<name>_SWAP.ini`) Fallout 4's Base Object Swapper reads.

    py -3.14 -m fo4_import.swap_variety --out <folder> --name F3NVVariety --export export/FalloutNV.esm
        --built <built FalloutNV.esm> --mods <mod folders> --only MilkCrate01 NVBedrollR --without "P6*NukaCola*"

See: docs/fork/fo4_swap_variety.md
"""
import argparse
import collections
import os
import struct
import time
from dataclasses import dataclass
from fnmatch import fnmatch
from pathlib import Path

from core.heavy_lock import hold_heavy_lock
from core.process_job import create_pool_job
from core.subprocess_flags import configure_multiprocessing
from fo4_import.app.compare.library import SWAP_DIR, asset_roots, form_name, plugin_models, swaps
from fo4_import.base.ba2_pack import drop_packed, pack_main, pack_textures
from fo4_import.base.install import masters_of
from fo4_import.base.ledger import Ledger, LedgerWriter, ledger_path
from fo4_import.base.writer import pack_fo4_record
from fo4_import.pipeline.elric_cache import finish
from fo4_import.pipeline.export_index import OVERLAY_ENV, export_file
from fo4_import.pipeline.mesh_cache import warm
from fo4_import.pipeline.overlay import shipped
from fo4_import.pipeline.stale_files import made as files_made, prune
from fo4_import.spike.statics import write_assets
from record_convert.base.plugin_reader import subrecords, walk
from record_convert.base.writer import pack_subrecord

#: derive_formid site of a variant (key: its record type and the EditorID its mod gives it).
SITE = 'FNV swap variant'
#: The record types a variant may copy, and the record flag for a compressed body.
SIGS, COMPRESSED = (b'STAT', b'MSTT', b'MISC', b'FURN', b'ACTI'), 0x40000
#: What a build puts before a source EditorID.
PREFIX = 'FNV_'
#: The subrecords of a copied record that describe its old model.
OF_MODEL = (b'MODT', b'MODC', b'MODS', b'MODF')


# ---------------------------------------------------------------------------
# What the mods ask for
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Base:
    """A built record: its type, FormID, flags and uncompressed body."""
    sig: str
    form_id: int
    flags: int
    body: bytes


@dataclass(frozen=True)
class Swap:
    """Placed `base` takes one of `others` at random, or stays as it is when `stays`."""
    base: Base
    others: tuple
    stays: bool


def built_bases(data: bytes) -> dict:
    """{lowercase source EditorID: Base} of built plugin `data`'s SIGS records."""
    found = {}
    for rec, _ in walk(data, *SIGS):
        name = dict(subrecords(rec.body)).get(b'EDID', b'').rstrip(b'\0').decode('latin1')
        found[name.removeprefix(PREFIX).lower()] = Base(rec.sig.decode(), rec.form_id, rec.flags & ~COMPRESSED,
                                                        bytes(rec.body))
    return found


def swap_lists(mods: list) -> list:
    """library.swaps() of every swap list in folders `mods`."""
    paths = sorted(p for mod in mods for p in Path(mod).rglob('*.ini') if p.parent.name.lower() == SWAP_DIR)
    return [swap for p in paths for swap in swaps(p.read_text(encoding='utf-8', errors='replace'))]


def named(name: str, patterns: list) -> bool:
    """Whether `name` matches one of `patterns`."""
    return any(fnmatch(name.lower(), pattern.lower()) for pattern in patterns)


def chosen(lists: list, bases: dict, only: list, without: list) -> list:
    """The Swaps of `lists` whose base is in `bases` and matches one of the `only` patterns (none: all), less the
    objects that match one of `without`; a base left with no other look is dropped."""
    found = []
    for base, others in lists:
        mine = form_name(base)
        names = [o for o in dict.fromkeys(others) if form_name(o) != mine and not named(o, without)]
        if mine in bases and names and (not only or named(base, only)):
            found.append(Swap(bases[mine], tuple(names), mine in map(form_name, others)))
    return found


# ---------------------------------------------------------------------------
# What the add-on holds
# ---------------------------------------------------------------------------

def copied(base: Base, fid: int, name: str, model: str, bounds: tuple) -> bytes:
    """`base`'s record as `fid` named `name`, with converted `model` and its `bounds`; the rest as it is."""
    new = {b'EDID': f'{PREFIX}{name}'.encode('latin1') + b'\0', b'MODL': model.encode('latin1') + b'\0',
           b'OBND': struct.pack('<6h', *bounds)}
    subs = b''.join(pack_subrecord(tag.decode('latin1'), new.get(tag, body))
                    for tag, body in subrecords(base.body) if tag not in OF_MODEL)
    return pack_fo4_record(base.sig, fid, base.flags, subs)


def swap_line(base: str, others: list, stays: bool) -> str:
    """The FO4 list's line for `base`.
    See: docs/fork/fo4_swap_variety.md#lists
    """
    chance = f'|NONE|chanceS({round(100 * len(others) / (len(others) + 1))})' if stays else ''
    return f'{base}|{",".join(others)}{chance}'


class Variety:
    """The add-on being made: its plugin's `writer`, the variants converted so far, and what was left out (`counts`)."""

    def __init__(self, args: argparse.Namespace, data: bytes):
        """An add-on for built plugin `data` of `args.built`, its ids kept from the last run."""
        self.args, self.counts = args, collections.Counter()
        self.esl = args.out / f'{args.name}.esl'
        self.writer = LedgerWriter(masters=[*masters_of(data), args.built.name], is_esm=False,
                                   description=f'F3NV variety: {args.name}')
        self.writer.make_light()
        self.writer.use_ledger(Ledger(ledger_path(self.esl)))
        self.bases, self.made, self.meshes = built_bases(data), {}, []
        self.models = {k: v for mod in args.mods for p in sorted(Path(mod).rglob('*.es[pm]'))
                       for k, v in plugin_models(p).items()}

    def reference(self, fid: int) -> str:
        """`fid` as a swap list names it."""
        index, own = fid >> 24, self.writer.own_index
        return f'0x{fid & 0xFFFFFF:X}~{self.esl.name if index == own else self.writer.masters[index]}'

    def mesh(self, name: str) -> 'Path | None':
        """The source mesh of variant `name`; None without one."""
        model = self.models.get(form_name(name))
        path = model and export_file(self.args.export, 'meshes', model)
        return path if path and path.is_file() else None

    def variant(self, base: Base, name: str) -> 'int | None':
        """The FormID of object `name` in place of `base`: the game's own record, or a copy of `base` made once per
        type; None (counted) when its mod ships no mesh for it or the types differ."""
        own = self.bases.get(form_name(name))
        if own or not self.mesh(name):
            fits = bool(own) and own.sig == base.sig
            self.counts['left out: no mesh, or another kind of object'] += not fits
            return own.form_id if fits else None
        key = f'{base.sig} {name.lower()}'
        if key not in self.made:
            model, bounds = write_assets(self.args.export, self.models[form_name(name)], self.args.out)
            self.made[key] = self.writer.own_formid(SITE, key)
            self.writer.add_record(base.sig, copied(base, self.made[key], name, model, bounds))
            self.meshes.append(self.args.out / 'Meshes' / model)
        return self.made[key]

    def lines(self, wanted: list) -> list:
        """The swap list's lines for Swaps `wanted`, each variant converted."""
        warm(sorted({path for swap in wanted for o in swap.others if (path := self.mesh(o))}), self.args.export,
             self.args.workers)
        out = []
        for swap in wanted:
            others = [fid for o in swap.others if (fid := self.variant(swap.base, o)) is not None]
            if others:
                out.append(swap_line(self.reference(swap.base.form_id), list(map(self.reference, others)), swap.stays))
        return out


def drop_shipped(out: Path, ships: set) -> int:
    """Delete the textures and materials in `out` that the built game ships under the same path; how many."""
    same = [p for kind in ('Textures', 'Materials') for p in (out / kind).rglob('*')
            if p.is_file() and p.relative_to(out).as_posix().lower() in ships]
    for path in same:
        path.unlink()
    return len(same)


def build(args: argparse.Namespace) -> collections.Counter:
    """Write the add-on into `args.out`: its plugin, archives and swap list; counts."""
    started = time.time()
    variety = Variety(args, args.built.read_bytes())
    os.environ[OVERLAY_ENV] = os.pathsep.join(str(root) for mod in args.mods for root in asset_roots(Path(mod)))
    wanted = chosen(swap_lists(args.mods), variety.bases, args.only, args.without)
    lines, counts = variety.lines(wanted), variety.counts
    counts['objects swapped'], counts['variants made'] = len(lines), len(variety.made)
    counts['meshes left without collision'] = len(finish(variety.meshes))
    counts['files left to the game'] = drop_shipped(args.out, shipped(args.built))
    prune(variety.esl, args.out, files_made(args.out, '', started))
    variety.writer.write(str(variety.esl))
    variety.writer.ledger.save()
    (args.out / f'{args.name}_SWAP.ini').write_text('\n'.join(['[Forms]', *lines, '']), encoding='utf-8')
    counts['textures packed'] = pack_textures(args.out, variety.esl.name)
    counts['files packed into the Main archive'] = pack_main(args.out, variety.esl.name)
    counts['loose files the archives hold, removed'] = drop_packed(args.out, variety.esl.name)
    return counts


def arguments() -> argparse.Namespace:
    """The command line (the module notes)."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--out', required=True, type=Path, help='The mod folder to write')
    ap.add_argument('--name', required=True, help='The plugin, archive and swap list name')
    ap.add_argument('--export', required=True, type=Path, help="The game's export (export/FalloutNV.esm)")
    ap.add_argument('--built', required=True, type=Path, help='The finished built plugin (FalloutNV.esm)')
    ap.add_argument('--mods', required=True, nargs='+', type=Path,
                    help='Unpacked swapper mods, and the mod whose plugin holds their objects')
    ap.add_argument('--only', nargs='+', default=[], help='Patterns of the objects to swap (default: all)')
    ap.add_argument('--without', nargs='+', default=[], help='Patterns of the looks to leave out')
    ap.add_argument('--workers', type=int, default=4, help='Converting processes')
    args = ap.parse_args()
    if ' - ' in args.name:
        ap.error("the swapper reads ' - ' in a name as a separator")
    return args


def main() -> None:
    """Build the add-on once any other heavy job has finished."""
    args = arguments()
    hold_heavy_lock(f'fo4_import.swap_variety {args.name}')
    configure_multiprocessing()
    create_pool_job()
    args.out.mkdir(parents=True, exist_ok=True)
    for name, n in sorted(build(args).items()):
        print(f'{n:6d} {name}')


if __name__ == '__main__':
    main()
