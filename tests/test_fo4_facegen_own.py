"""The faces stage's own FaceGen: which NPCs get it, per-NPC failures, and the CK fallback for only those NPCs.

See: docs/fork/fo4_facegen_plan.md#own-stage
"""

import json
import struct
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from fo4_import.base.writer import FO4PluginWriter, pack_fo4_record
from fo4_import.face import facegeom, own_facegen
from fo4_import.face.facegeom import Rec
from fo4_import.pipeline import code_identity, file_access, ran_code, work_cache
from fo4_import.pipeline.build_steps import stamp_path
from fo4_import.spike import (face_steps, facegen, facegen_inherit, facegen_own, facegen_skin, facegen_skin_cache,
                              whole_faces)
from record_convert.base.writer import pack_subrecord


def _npc(template: bool, traits: bool) -> Rec:
    """An NPC record with or without a template, taking traits from it or not."""
    acbs = bytearray(20)
    struct.pack_into('<H', acbs, 14, 1 if traits else 0)
    return Rec('p.esp', b'NPC_', [(b'ACBS', bytes(acbs))] + ([(b'TPLT', b'\0' * 4)] if template else []))


def _race(flags: int) -> Rec:
    """A race whose DATA flags are `flags`."""
    data = bytearray(40)
    struct.pack_into('<I', data, 32, flags)
    return Rec('p.esp', b'RACE', [(b'DATA', bytes(data))])


def test_the_ck_exports_faces_of_facegen_races_not_taking_traits():
    """FaceGen Head race and no inherited traits: exported; a template alone does not stop it."""
    head, creature = _race(facegeom.FACEGEN_HEAD | 1), _race(1)
    assert facegeom.exported(_npc(False, False), head) and facegeom.exported(_npc(True, False), head)
    assert not facegeom.exported(_npc(True, True), head) and not facegeom.exported(_npc(False, False), creature)
    assert facegeom.exported(_npc(False, True), head)


def test_own_npcs_are_the_plugins_own_records(tmp_path):
    """NPC_ records the plugin adds count; its overrides of a master's do not."""
    w = FO4PluginWriter(masters=['Fallout4.esm'], is_esm=False, description='t')
    for fid in (0x01000802, 0x01000800, 0x00000123):
        w.add_record('NPC_', pack_fo4_record('NPC_', fid, 0, pack_subrecord('EDID', b'x\0')))
    w.next_object_id = 0x803
    w.write(str(tmp_path / 'p.esp'))
    assert facegen_own.own_npcs(tmp_path / 'p.esp') == [0x800, 0x802]


def test_a_converted_creature_is_no_fitted_face(tmp_path, monkeypatch):
    """Dead Money's Ghost People, NPCs here, have no NPC_ record or FaceGen in FNV to refit or skin to."""
    w = FO4PluginWriter(masters=['Fallout4.esm'], is_esm=False, description='t')
    for fid in (0x01000800, 0x01000802):
        subs = pack_subrecord('EDID', f'{own_facegen.FNV_PREFIX}Npc{fid & 0xFFF:X}\0'.encode())
        subs += pack_subrecord('ACBS', bytes(20)) + pack_subrecord('FMRI', b'\0' * 4)
        w.add_record('NPC_', pack_fo4_record('NPC_', fid, 0, subs))
    w.write(str(tmp_path / 'p.esp'))
    monkeypatch.setattr(facegen_skin, 'export_records', lambda _, sig: ({'EditorID': 'Npc800'}, {}) if sig == 'NPC_' else ())
    assert [f.form_id for f in facegen_skin.fitted_npcs(tmp_path / 'p.esp', tmp_path)] == [0x800]


def test_only_a_face_set_of_the_plugins_own_marks_an_own_skin(tmp_path, monkeypatch):
    """An NPC naming Fallout4.esm's old face set (an old race) keeps the base skin; one naming the plugin's own set
    is an own face set."""
    w = FO4PluginWriter(masters=['Fallout4.esm'], is_esm=False, description='t')
    for fid, ftst in ((0x01000800, 0x00128C59), (0x01000801, 0x01000900)):
        subs = pack_subrecord('EDID', f'{own_facegen.FNV_PREFIX}Npc{fid & 0xFFF:X}\0'.encode())
        subs += pack_subrecord('ACBS', bytes(20)) + pack_subrecord('FMRI', b'\0' * 4)
        subs += pack_subrecord('FTST', struct.pack('<I', ftst))
        w.add_record('NPC_', pack_fo4_record('NPC_', fid, 0, subs))
    w.write(str(tmp_path / 'p.esp'))
    npcs = ({'EditorID': 'Npc800'}, {'EditorID': 'Npc801'})
    monkeypatch.setattr(facegen_skin, 'export_records', lambda export_dir, sig: npcs if sig == 'NPC_' else ())
    assert [f.own for f in facegen_skin.fitted_npcs(tmp_path / 'p.esp', tmp_path)] == [False, True]


def _npc_plugin(path: Path, masters: list, form_id: int, edid: str) -> None:
    """Write a plugin of one NPC_ to `path`."""
    writer = FO4PluginWriter(masters=masters, is_esm=True)
    writer.add_record('NPC_', pack_fo4_record('NPC_', form_id, 0, pack_subrecord('EDID', edid.encode() + b'\0')))
    path.parent.mkdir(exist_ok=True)
    writer.write(str(path))


def test_a_face_is_read_from_its_plugin_not_a_dlc_of_it(tmp_path, monkeypatch):
    """With a DLC overriding the person enabled in the profile, the game's faces read the game's record and the DLC's
    the DLC's.
    See: docs/fork/fo4_facegen_plan.md#own-records
    """
    game, dlc = tmp_path / 'game', tmp_path / 'dlc'
    _npc_plugin(game / 'Game.esm', [], 0x800, 'silver')
    _npc_plugin(dlc / 'DLC.esm', ['Game.esm'], 0x800, 'black')
    monkeypatch.setattr(facegen_skin.own_facegen, 'profile_order',
                        lambda *_: ([game, dlc], ['Game.esm', 'DLC.esm']))

    def seen(folder: Path, name: str) -> str:
        """The EditorID of the person's record as that plugin's faces read it."""
        rec = facegen_skin.sources(folder / name, folder).record('game.esm', 0x800)
        return facegen_skin.facegeom.zstr(rec.first(b'EDID'))
    assert (seen(game, 'Game.esm'), seen(dlc, 'DLC.esm')) == ('silver', 'black')


def _stamped(plugin: Path, dirs: list) -> None:
    """A build stamp for `plugin` that names `dirs` as --plugin-dirs."""
    stamp = stamp_path(plugin)
    stamp.parent.mkdir(parents=True, exist_ok=True)
    stamp.write_text(json.dumps({'argv': ['--out', 'x', '--plugin-dirs', *map(str, dirs), '--resources', 'y']}))


def test_masters_are_found_where_the_plugins_build_found_them(tmp_path, monkeypatch):
    """The folders a plugin's build stamp names as --plugin-dirs come before the profile's mod folders, so a game
    the selected MO2 profile does not enable still gives its master (f3nv-0.14's failed Dead Money faces)."""
    mod, game, other = tmp_path / 'mod', tmp_path / 'game', tmp_path / 'other'
    mod.mkdir()
    game.mkdir()
    (mod / 'DLC.esm').write_bytes(b'')
    _stamped(mod / 'DLC.esm', [game])
    monkeypatch.setattr(facegen_skin.own_facegen, 'profile_order', lambda *_: ([other], ['DLC.esm']))
    monkeypatch.setattr(facegen_skin, 'without_tests', lambda dirs, order: dirs)
    assert facegen_skin.profile_dirs(mod) == [game, other]


def test_old_faces_are_found_in_a_mod_built_on_another_mod(tmp_path):
    """A master's own master, in a folder only that master's build names, is found, and the face of a person the
    plugin no longer has is listed (BLTC on the Unofficial Patch on the DLC, 2026-12-28).
    See: docs/fork/fo4_facegen_plan.md#mod-chain
    """
    dlc, patch, mod = (tmp_path / name for name in ('dlc', 'patch', 'mod'))
    _npc_plugin(dlc / 'DLC.esm', [], 0x800, 'silver')
    _npc_plugin(patch / 'Patch.esm', ['DLC.esm'], 0x01000801, 'black')
    _npc_plugin(mod / 'Mod.esp', ['Patch.esm'], 0x01000802, 'red')
    _stamped(patch / 'Patch.esm', [dlc])
    _stamped(mod / 'Mod.esp', [patch])
    face = mod / facegen.FACEGEN_DIRS[0] / 'Mod.esp' / '00000900.nif'
    face.parent.mkdir(parents=True)
    face.write_bytes(b'')
    assert facegen_skin.mod_chain([mod, patch]) == [mod, patch, dlc]
    assert facegen.outdated(mod / 'Mod.esp', mod, [patch]) == [face]


class _Src(facegeom.Sources):
    """Sources over in-memory records and files."""

    def __init__(self, files: dict, records: dict):
        """Hold `files` {path: bytes} and `records` {(owner, local id): Rec}."""
        self.files, self.records, self.masters, self.seen = files, records, {'p.esp': []}, set()
        self.dirs = []

    def stored(self, rel: str) -> bytes:
        """The held file."""
        return self.files[rel]


def _kept_face(tmp_path, monkeypatch) -> tuple:
    """(run, made): run(npc ACBS, race DATA, texture) writes face 800 through the work cache in tmp_path, giving
    (status, written bytes); made lists each face made, not kept."""
    monkeypatch.setattr(work_cache, 'CACHE', tmp_path / 'cache')
    made = []

    def make(src, plugin, form_id, kinds, brows):
        """Face files from the NPC's race and one texture; none for a texture b''."""
        made.append(form_id)
        src.get(src.record('p.esp', form_id), struct.pack('<I', 0x900))
        texture = src.read('textures/x.dds')
        return {'meshes/x.nif': texture} if texture else None
    monkeypatch.setattr(facegen_own, 'face_files', make)

    def run(acbs: bytes, race: bytes, texture: bytes, other: bytes = b'o', misses: list = None,
            loaded: dict = None) -> tuple:
        """One build's write of head 801 (ACBS `other`), then head 800 (its cache miss, if any, added to
        `misses`), with the other plugins `loaded` {name: masters} in the load order; head 800's."""
        records = {('p.esp', 0x800): Rec('p.esp', b'NPC_', [(b'ACBS', acbs)]),
                   ('p.esp', 0x801): Rec('p.esp', b'NPC_', [(b'ACBS', other)]),
                   ('p.esp', 0x900): Rec('p.esp', b'RACE', [(b'DATA', race)])}
        src, out = _Src({'textures\\x.dds': texture}, records), tmp_path / f'mod{len(made)}'
        src.masters.update(loaded or {})
        facegen_own.cached_files(src, 'p.esp', 0x801)
        head = facegen_own.cached_files(src, 'p.esp', 0x800)
        if misses is not None and head.why:
            misses.append(head.why)
        face_steps.write_files(out, head.files)
        status = 'skipped' if head.files is None else 'written' if head.why else 'kept'
        return status, (out / 'meshes/x.nif').read_bytes() if (out / 'meshes/x.nif').exists() else None
    return run, made


def test_a_face_is_kept_until_what_it_read_changes(tmp_path, monkeypatch):
    """A second build writes the kept face unmade; a changed texture, race or NPC record makes it again."""
    run, made = _kept_face(tmp_path, monkeypatch)
    assert run(b'a', b'r', b'tex') == ('written', b'tex') and run(b'a', b'r', b'tex') == ('kept', b'tex')
    assert run(b'a', b'r', b'new') == ('written', b'new') and run(b'a', b'r2', b'new') == ('written', b'new')
    assert run(b'b', b'r2', b'new') == ('written', b'new') and run(b'a', b'r2', b'new') == ('kept', b'new')
    assert made.count(0x800) == 4


def test_a_cache_miss_says_why(tmp_path, monkeypatch):
    """A face made again names the cause: no entry for a new NPC record, else the record or file that changed."""
    run, _ = _kept_face(tmp_path, monkeypatch)
    misses = []
    for build in ((b'a', b'r', b'tex'), (b'a', b'r', b'tex'), (b'a', b'r2', b'tex'), (b'a', b'r2', b'new'),
                  (b'b', b'r2', b'new')):
        run(*build, misses=misses)
    assert misses == [NONE, 'read RACE record changed', 'read file changed (textures\\x.dds)', NONE]


#: Why a face or skin with no entry is made.
NONE = 'no entry (NPC record, masters or head files)'


def _skin_runs(tmp_path, monkeypatch):
    """run(*faces): why each of `faces`' skins was drawn ('': kept), in this process through the work cache in
    tmp_path; each draw reads the export's head.egt and sources.json, and one with its own face set runs _shine()."""
    export, data = tmp_path / 'export', tmp_path / 'mod'
    export.mkdir()
    monkeypatch.setattr(work_cache, 'CACHE', tmp_path / 'cache')
    monkeypatch.setattr(face_steps.tempfile, 'gettempdir', lambda: str(tmp_path / 'temp'))
    monkeypatch.setattr(facegen_skin, 'skin_face', _draw)

    def run(*faces) -> list:
        """One build's skins, in a new worker: heads written, nothing read or run yet."""
        records = {('p.esp', f.form_id): Rec('p.esp', b'NPC_', []) for f in faces}
        src = _Src({}, records)
        src.dirs = [data]
        monkeypatch.setattr(facegen_skin, '_worker', {'src': src, 'plugin': 'p.esp', 'data': data, 'templates': {},
                                                      'export': export})
        monkeypatch.setitem(file_access._STATE, 'reads', set())
        file_access.digest.cache_clear()
        ran_code.SITES.clear()
        for face in faces:
            facegen_skin.nif_path(face).parent.mkdir(parents=True, exist_ok=True)
            facegen_skin.nif_path(face).write_bytes(b'head')
        return [facegen_skin_cache.skin_face(face).why for face in faces]
    return run


def _draw(face) -> tuple:
    """One face's skin."""
    export = facegen_skin.shared()['export']
    (export / 'sources.json').read_text(encoding='utf-8')
    facegen_skin.nif_path(face).write_bytes((export / 'head.egt').read_bytes() + (_shine() if face.own else b''))
    return face.form_id, np.ones(3), [], {}


def _shine() -> bytes:
    """What only a face with its own face set runs."""
    return b' shine'


def test_a_mod_added_to_the_source_registry_keeps_the_skins(tmp_path, monkeypatch):
    """sources.json changing leaves a skin kept, a head file it read changing draws it again and is named; an entry
    listing sources.json (kept before this rule) still serves.

    See: docs/fork/fo4_facegen_plan.md#skin-misses
    """
    run, export = _skin_runs(tmp_path, monkeypatch), tmp_path / 'export'
    face = facegen_skin.Face(0x800, 'a', False, False)
    (export / 'sources.json').write_text('{}', encoding='utf-8')
    (export / 'head.egt').write_bytes(b'one')
    with monkeypatch.context() as before:
        before.setattr(face_steps, 'NO_INPUT', ('.py', '.pyc'))
        assert run(face) == [NONE]
    (export / 'sources.json').write_text('{"mod": 1}', encoding='utf-8')
    assert run(face) == ['']
    (export / 'head.egt').write_bytes(b'two')
    assert 'head.egt)' in run(face)[0]


def _next_build(cache: Path, count: int) -> None:
    """Build `count` rewrote `cache`'s identity file; no worker read it yet."""
    (cache / code_identity.MEMO).write_text(f'build {count}', encoding='utf-8')
    code_identity.identity.cache_clear()
    code_identity._memo.cache_clear()


def test_the_builds_own_cache_files_are_no_input_of_a_skin(tmp_path, monkeypatch):
    """A skin is kept when a build rewrites code_identity.json, which recording its code read, also by an entry
    listing that file (kept before this rule); a base it read in the same folder changing draws it again.

    See: docs/fork/fo4_facegen_plan.md#skin-misses
    """
    run, cache = _skin_runs(tmp_path, monkeypatch), tmp_path / 'fo4_cache'
    cache.mkdir()
    base, face = cache / 'sculpt_basis_male.npz', facegen_skin.Face(0x800, 'a', False, False)
    base.write_bytes(b'one')
    (tmp_path / 'export' / 'sources.json').write_text('{}', encoding='utf-8')
    (tmp_path / 'export' / 'head.egt').write_bytes(b'one')
    monkeypatch.setattr(code_identity.data_paths, 'FO4_CACHE', cache)
    monkeypatch.setattr(face_steps.calibration, 'base_paths', lambda: [base])
    monkeypatch.setattr(facegen_skin, 'skin_face', lambda face: (base.read_bytes(), _draw(face))[1])
    with monkeypatch.context() as before:
        before.setattr(face_steps, 'read_inputs', sorted)
        _next_build(cache, 1)
        assert run(face) == [NONE]
        _next_build(cache, 2)
        assert f'{code_identity.MEMO})' in run(face)[0]
    _next_build(cache, 3)
    assert run(face) == ['']
    base.write_bytes(b'two')
    assert f'{base.name})' in run(face)[0]
    _next_build(cache, 4)
    assert run(face) == ['']


def test_code_only_a_face_set_runs_leaves_the_other_skins(tmp_path, monkeypatch):
    """The face with its own face set is drawn after the others (whole_faces.drawn), so when the code only it runs
    changes, only it is drawn again, and the reason names the function."""
    run, export = _skin_runs(tmp_path, monkeypatch), tmp_path / 'export'
    (export / 'sources.json').write_text('{}', encoding='utf-8')
    (export / 'head.egt').write_bytes(b'one')
    faces = [facegen_skin.Face(0x801, 'b', False, False), facegen_skin.Face(0x800, 'a', False, True)]
    assert run(*faces) == [NONE, NONE]
    monkeypatch.setattr(work_cache, 'changed', lambda ran: next((k for k in ran if k.endswith('_shine')), None))
    assert run(*faces) == ['', 'code changed (tests/test_fo4_facegen_own.py::_shine)']


def test_normal_maps_faces_share_are_written_once_a_run(tmp_path, monkeypatch):
    """Two faces naming one shared normal map have it written once, after them.

    See: docs/fork/fo4_facegen_plan.md#rear-relief
    """
    wrote, shared = [], {'face\\rear_1_n.dds': ('body_n.dds', ((0.0, 0.0), (0.5, 0.5)))}
    monkeypatch.setattr(facegen_skin, '_worker', {'src': 'src', 'data': tmp_path})
    monkeypatch.setattr(facegen_skin, 'pool', _here)
    monkeypatch.setattr(facegen_skin, 'write_normals', lambda *args: wrote.append(args))
    monkeypatch.setattr(whole_faces, 'finished', lambda order: whole_faces.Done(order, True, None, (None, [], shared)))
    whole_faces.drawn(None, [whole_faces.Order('p.esp', n, None) for n in (0x800, 0x801)])
    assert wrote == [('src', tmp_path, shared)]


def _here(_job, _count) -> nullcontext:
    """A pool running in this process."""
    return nullcontext(SimpleNamespace(map=lambda work, items, chunksize=1: map(work, items)))


FACES = [facegen_skin.Face(0x801, 'a', False, False), facegen_skin.Face(0x802, 'b', False, True), None]


def _whole_runs(tmp_path, monkeypatch) -> tuple:
    """(run, asked): run(face, *subs) finishes face 801 (`subs` added to its record) in a new worker, its files in
    tmp_path/mod; asked lists the steps made: a head's texture kinds ('no brow' after them), 'refit' and 'skin'."""
    monkeypatch.setattr(work_cache, 'CACHE', tmp_path / 'cache')
    data, asked = tmp_path / 'mod', []

    def head(src, plugin, form_id, kinds, brows):
        """A head of its record's sliders."""
        asked.append(kinds if brows else (*kinds, 'no brow'))
        return {'h.nif': src.records[plugin, form_id].first(b'FMRS')}

    def skin(face):
        """A skin drawn over the head."""
        asked.append('skin')
        (data / 'h.nif').write_bytes((data / 'h.nif').read_bytes() + b' skin')
        return face.form_id, np.ones(3), ['a line'], {}
    monkeypatch.setattr(facegen_own, 'face_files', head)
    monkeypatch.setattr(facegen_skin, 'skin_face', skin)
    monkeypatch.setattr(facegen_skin, 'nif_path', lambda face: data / 'h.nif')
    monkeypatch.setattr(facegen_skin, 'refit_face', lambda face: asked.append('refit') or (0x801, {1: [0.0]}, [0.5], 0.1))
    monkeypatch.setattr(facegen_skin, 'slider_edit', lambda rows, weights: _refit)

    def run(face, *subs) -> whole_faces.Done:
        """One build's face."""
        del asked[:]
        rec = Rec('p.esp', b'NPC_', [(b'EDID', b'n\0'), (b'FMRS', b'old'), *subs])
        src = _Src({}, {('p.esp', 0x801): rec})
        src.dirs = [data]
        monkeypatch.setattr(facegen_skin, '_worker', {'src': src, 'data': data, 'plugin': '', 'templates': {}, 'export': None})
        monkeypatch.setitem(file_access._STATE, 'reads', set())
        return whole_faces.finished(whole_faces.Order('p.esp', 0x801, face))
    return run, asked


def _refit(raw: bytearray, subs: list) -> None:
    """Write new sliders of the old's size into a record."""
    at = raw.index(b'old')
    raw[at:at + 3] = b'new'


def test_a_face_is_finished_in_one_pass_and_kept_whole(tmp_path, monkeypatch):
    """A fitted face: its head without the _d the skin draws, the refit, the head again on the new sliders with no
    texture, and the skin. The next build writes it with no step made, also when its scripts or packages changed.

    See: docs/fork/fo4_facegen_plan.md#one-pool
    """
    run, asked = _whole_runs(tmp_path, monkeypatch)
    done = run(FACES[0])
    assert asked == [('msn', 's', 'no brow'), 'refit', (), 'skin'] and done.exported and done.why == NONE
    assert (done.sliders[1], done.skin[1]) == ([0.5], ['a line'])
    (tmp_path / 'mod' / 'h.nif').write_bytes(b'')
    again = run(FACES[0], (b'VMAD', b'script'), (b'PKID', b'pack'))
    assert asked == [] and again.why == '' and (tmp_path / 'mod' / 'h.nif').read_bytes() == b'new skin'
    assert (again.sliders, again.skin[1]) == (done.sliders, done.skin[1])
    assert run(FACES[0], (b'HCLF', b'hair')).why == NONE and asked


def test_only_a_fitted_face_is_refitted_and_a_face_set_of_its_own_keeps_its_diffuse(tmp_path, monkeypatch):
    """One not fitted is its head alone, all textures, FO4's brow in them; a face with its own face set draws its _d
    with the head too, without that brow."""
    run, asked = _whole_runs(tmp_path, monkeypatch)
    done = run(FACES[2])
    assert done.exported and done.skin is None and asked == [('d', 'msn', 's')]
    assert run(FACES[1]).skin and asked == [('d', 'msn', 's', 'no brow'), 'refit', (), 'skin']


def test_a_head_that_fails_is_listed_and_a_face_not_exported_counted(tmp_path, monkeypatch):
    """finished() gives a failing head's error; the report counts exported, skipped and failed faces apart."""
    run, _ = _whole_runs(tmp_path, monkeypatch)

    def files(src, plugin, form_id, kinds, brows):
        """No face for a fitted order, an error for the other."""
        raise ValueError('bad head part')
    monkeypatch.setattr(facegen_own, 'face_files', files)
    failed = run(None)
    monkeypatch.setattr(facegen_own, 'face_files', lambda *a: None)
    skipped = run(FACES[0])
    assert (failed.error, failed.exported, skipped.error, skipped.exported) == ('ValueError: bad head part', False, '', False)
    lines = whole_faces.summary('p.esp', [failed, skipped])
    assert lines == ['p.esp faces: 0 (0 from the work cache), not exported (as the CK): 1, failed: 1',
                     '  00000801 ValueError: bad head part']


def test_another_plugin_in_the_load_order_keeps_the_face(tmp_path, monkeypatch):
    """A plugin added to the load order (a test ESL, another mod) leaves the face kept: only its own plugin's
    masters key it."""
    run, made = _kept_face(tmp_path, monkeypatch)
    assert run(b'a', b'r', b'tex') == ('written', b'tex')
    assert run(b'a', b'r', b'tex', loaded={'test.esl': [], 'mod.esp': ['p.esp']}) == ('kept', b'tex')
    assert made.count(0x800) == 1


def test_a_face_not_exported_is_kept_too(tmp_path, monkeypatch):
    """An NPC the CK exports nothing for is skipped again without being made."""
    run, made = _kept_face(tmp_path, monkeypatch)
    assert run(b'a', b'r', b'') == ('skipped', None) and run(b'a', b'r', b'') == ('skipped', None)
    assert made.count(0x800) == 1


def test_another_npcs_record_does_not_remake_a_face(tmp_path, monkeypatch):
    """Face 800, made after 801 in one worker, is kept when only 801's record changes."""
    run, made = _kept_face(tmp_path, monkeypatch)
    assert run(b'a', b'r', b'tex') == ('written', b'tex') and run(b'a', b'r', b'tex', b'o2') == ('kept', b'tex')
    assert made == [0x801, 0x800, 0x801]


def test_a_mesh_only_face_keeps_its_own_entry(tmp_path, monkeypatch):
    """With and without textures, one NPC's faces are kept apart: neither pass takes the other's files."""
    monkeypatch.setattr(work_cache, 'CACHE', tmp_path / 'cache')
    monkeypatch.setattr(facegen_own, 'face_files', lambda src, plugin, form_id, kinds, brows: {'f': bytes([len(kinds)])})
    src = _Src({}, {('p.esp', 0x800): Rec('p.esp', b'NPC_', [(b'ACBS', b'a')])})
    for _ in range(2):
        assert facegen_own.cached_files(src, 'p.esp', 0x800, ('d', 'msn', 's')).files == {'f': bytes([3])}
        assert facegen_own.cached_files(src, 'p.esp', 0x800, ()).files == {'f': bytes([0])}


def _overriding_mod(tmp_path) -> None:
    """mod.esp on Fallout4.esm and FalloutNV.esm: its own fitted NPC 800 and its override of FNV's 123, whose
    face set is FNV's own."""
    w = FO4PluginWriter(masters=['Fallout4.esm', 'FalloutNV.esm'], is_esm=False, description='t')
    for fid, ftst in ((0x02000800, 0x02000900), (0x01000123, 0x01000456)):
        subs = pack_subrecord('EDID', f'{own_facegen.FNV_PREFIX}Npc{fid & 0xFFF:X}\0'.encode())
        subs += pack_subrecord('ACBS', bytes(20)) + pack_subrecord('FMRI', b'\0' * 4)
        subs += pack_subrecord('FTST', struct.pack('<I', ftst))
        w.add_record('NPC_', pack_fo4_record('NPC_', fid, 0, subs))
    w.write(str(tmp_path / 'mod.esp'))


def test_a_masters_faces_the_mod_overrides_are_read_from_the_mod(tmp_path, monkeypatch):
    """fitted_npcs takes the plugin's own NPCs, or with a master its overrides of that master's (FNV's face set an
    own one); their edits land on the override's full FormID.

    See: docs/fork/fo4_facegen_plan.md#override-faces
    """
    _overriding_mod(tmp_path)
    npcs = ({'EditorID': 'Npc800'}, {'EditorID': 'Npc123'})
    monkeypatch.setattr(facegen_skin, 'export_records', lambda export_dir, sig: npcs if sig == 'NPC_' else ())
    own = facegen_skin.fitted_npcs(tmp_path / 'mod.esp', tmp_path)
    fnv = facegen_skin.fitted_npcs(tmp_path / 'mod.esp', tmp_path, 'FalloutNV.esm')
    assert [(f.form_id, f.own) for f in own] == [(0x800, True)] and [(f.form_id, f.own) for f in fnv] == [(0x123, True)]
    done = [whole_faces.Done(whole_faces.Order(owner, face.form_id, face), True, ({}, [], 0.1), (np.ones(3), [], {}))
            for owner, face in (('FalloutNV.esm', fnv[0]), ('mod.esp', own[0]))]
    assert sorted(whole_faces.edits(tmp_path / 'mod.esp', 'mod.esp', frozenset(), done)) == [0x01000123, 0x02000800]
    assert facegen.geometry(tmp_path, 'mod.esp')[2] == 'meshes/actors/character/facegendata/facegeom/falloutnv.esm/'


def test_an_override_drawn_with_its_own_face_keeps_its_values(tmp_path, monkeypatch):
    """A changed face with FaceGen of its own under the master's name (loose, or packed for an overrides-only run)
    keeps its values; one without, and an unchanged one, take the master's.

    See: docs/fork/fo4_facegen_plan.md#override-faces
    """
    rows = [(0x01000123, 'FalloutNV.esm', [], 'A', True), (0x01000124, 'FalloutNV.esm', [], 'B', True),
            (0x01000125, 'FalloutNV.esm', [], 'C', False)]
    patched = {}
    monkeypatch.setattr(facegen_inherit, 'overridden', lambda *_: rows)
    monkeypatch.setattr(facegen_skin, 'patch', lambda path, edits: patched.update(edits))
    nif = tmp_path / facegen_inherit.geom_path('FalloutNV.esm', 0x01000123)
    nif.parent.mkdir(parents=True)
    nif.write_bytes(b'')
    lines = facegen_inherit.inherit(tmp_path, 'mod.esp', tmp_path)
    assert sorted(patched) == [0x01000124, 0x01000125] and lines[-1].endswith(': 1')
    nif.unlink()
    patched.clear()
    packed = {facegen_inherit.geom_path('FalloutNV.esm', 0x124).as_posix().lower()}
    monkeypatch.setattr(facegen_inherit, 'archived_names', lambda data_dir: packed)
    facegen_inherit.inherit(tmp_path, 'mod.esp', tmp_path, True)
    assert sorted(patched) == [0x01000123, 0x01000125]
