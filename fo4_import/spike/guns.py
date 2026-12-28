"""FNV guns on FNV's own meshes over a Fallout 4 gun's parts, for the cell spike.

A FO4 gun is a dummy receiver mesh plus object mods (OMOD) the record's
default object template combination attaches: receiver, grip, barrel,
magazine, sights, muzzle. A converted FNV gun is built on the FO4 gun
spike.gun_choice picks (held and fired alike, laid out nearest), keeping
that combination, with the receiver and grip it chose, as copies. The
receiver's copy shows the FNV gun built on that receiver's skeleton
(nif.gun) and moves the aiming camera by how much higher FNV's eye point
(##SightingNode) sits above the trigger than the template's sights (its
P-Scope point plus the top of the sights part there); the other parts with a model keep
their stats and drop the model, as FNV's mesh has those parts; parts
without a model stay vanilla's. The record's other combinations go.
Vanilla's mods are untouched. A copy's FormID is hashed from the FNV gun
and the attach point (no combination holds two parts with a model at one),
so another vanilla part chosen there keeps it. Choosing reads the FNV
mesh's conversion only; its mesh, materials and textures are written for a
gun built on it (templates).

When the FO4 gun's graph takes FNV's own clips (havok.gun_clips: a
table entry naming the gun, a keyword-only subgraph entry, FNV clips for
the class), the mesh keeps FNV's placement in the hand instead of the
trigger match, the camera lift puts FNV's eye point on the camera, and the
record trades the template's Anims keyword for its own (anim_keywords),
which an additive race maps to the clips (write_subgraphs).

See: docs/fork/fo4_spikes.md#spike-4-guns
See: docs/fork/fo4_spikes.md#spike-4-gun-clips
"""

import struct
from dataclasses import replace

import numpy as np

from fo4_import.base.install import game_archives
from fo4_import.base.source import plugin_stem
from fo4_import.base.source_fault import SourceFault, count, without_fault
from fo4_import.base.strings import as_text
from fo4_import.base.writer import pack_fo4_record
from fo4_import.havok.gun_clip_pool import warm
from fo4_import.havok.gun_clips import GunClips, kept_clip
from fo4_import.nif import gun
from fo4_import.pipeline.elric_cache import write_new
from fo4_import.pipeline.master_copies import left
from fo4_import.pipeline.mesh_cache import files_of
from fo4_import.spike.gun_choice import (GUN_TYPES, INCLUDE_SIZE, OBTS_DEFAULT, PROPERTY_SIZE, Choice, GunChoices,
                                         built_in_scope, includes, includes_at, properties, traded, weapon_model)
from fo4_import.spike.records import pack_kywd, pack_u32
from fo4_import.spike.scol import angles, rotation
from fo4_import.spike.weapon_mods import (FNV_NIGHT_VISION, ZOOM_Z, scope_preset, scope_properties, with_properties,
                                          zoom_presets)
from fo4_import.spike.statics import write_assets
from fo4_import.pipeline.export_index import asset_root, export_file, own_records
from record_convert.base.plugin_reader import first_sub, subrecords, walk
from record_convert.base.writer import pack_subrecord

#: How a built gun's file ends (gun_mesh), beside the plain conversion FNV's statics and misc items may share.
GUN_SUFFIX = '_gun.nif'
#: derive_formid site of a copied mod (key: the FNV gun's FormID and its attach point's EditorID, one part each).
SITE = 'FNV OMOD'
#: The loose mod item, dropped from a copied mod (with its model data, and a non-receiver's model).
LOOSE = b'LNAM'
LOCALIZED = (b'FULL', b'DESC')
#: The receiver copy's added property: float, ADD, ZoomDataCameraOffsetZ (xEdit's wbWeaponPropertyEnum 72).
CAMERA_Z = struct.Struct('<B3xB3xH2xfIf')
FLOAT, ADD, PROP_CAMERA_Z = 1, 2, 72
#: OMOD property OverrideProjectile (xEdit's wbWeaponPropertyEnum 80); a property's kind is at 8.
PROP_OVERRIDE_PROJECTILE = 80
#: Part properties setting a gun's ammo and its NPC Add Ammo List (xEdit's Ammo, NPCAmmoList).
AMMO_PROPERTIES = frozenset({61, 75})
#: Part properties rescaling FNV's cone or sway: min, max, increase, sneak and sights mults, base stability.
CONE_PROPERTIES = frozenset({33, 34, 35, 38, 47, 66})
#: Part properties a copied part drops: the cone's, the ammo's, OutOfRangeDamageMult (FNV's guns have no falloff).
DROPPED_PROPERTIES = CONE_PROPERTIES | AMMO_PROPERTIES | {6}
#: derive_formid sites of a gun's own Anims keyword (key: its FNV FormID) and of the one additive subgraph race.
KEYWORD_SITE, RACE_SITE = 'FNV gun anims KYWD', 'FNV gun anims RACE'
RACE_EDID = 'FNV_HumanRaceSubGraphDataAdditive'
#: FNV WEAP sound fields -> FO4 WEAP DNAM offsets (xEdit): attack fail (dry fire), idle, equip, unequip.
DNAM_SOUNDS = {'TNAM': 85, 'UNAM': 89, 'NAM9': 93, 'NAM8': 97}
#: KYWD TNAM type Sound; Fallout4.esm's sound keywords a shot's KSSM adds for the player and a silencer.
SOUND_TYPE, PLAYER_SOUND, SILENCED_SOUND = 6, 's_10_Player', 's_20_Silenced'
#: derive_formid sites of a gun's own sound keyword (key: its FNV FormID) and KSSMs (key: FormID and variant).
SOUND_KEYWORD_SITE, KSSM_SITE = 'FNV gun sound KYWD', 'FNV gun KSSM'


def _fnv_path(export_dir, rec: dict):
    """FNV gun `rec`'s mesh file in the export."""
    return export_file(export_dir, 'meshes', rec['Model.MODL'].replace('\\', '/').lower())


def gun_mesh(model: str, edid: str) -> str:
    """Gun `edid`'s built mesh beside its plain conversion `model`, one per gun.
    See: docs/fork/fo4_spikes.md#gun-mesh-per-gun
    """
    return f'{model[:-len(".nif")]}_{edid.lower()}{GUN_SUFFIX}'


def turned(position: tuple, angle: tuple, scale: float, matrix: np.ndarray) -> tuple:
    """(position, angles) of a placed gun whose mesh `matrix` (Guns.turn) moved off FNV's model, so it lies as
    FNV's did at `position`, `angle` and `scale`.
    See: docs/fork/fo4_spikes.md#placed-guns
    """
    turn = rotation(angle) @ matrix[:3, :3]
    at = np.array(position) - scale * turn @ matrix[3, :3]
    return tuple(at.tolist()), angles(turn)


class Guns:
    """FO4 object template subrecords that put FNV guns on their own meshes, each part copy written once."""

    def __init__(self, builder, strings: dict):
        """Index Fallout4.esm's mods and guns; `strings` resolves their localized names."""
        self.builder, self.strings, self.receivers = builder, strings, {}
        self.mods = {rec.form_id: list(subrecords(rec.body)) for rec, _ in walk(builder.fo4, b'OMOD')}
        self.choices = GunChoices(builder.fo4, self.mods, builder.keywords, self._receiver_layout)
        self.edids = {dict(subs).get(b'EDID', b'').rstrip(b'\0').decode('cp1252'): fid for fid, subs in self.mods.items()}
        self.clips, self.converted, self.bodies, self.zooms = None, {}, {}, zoom_presets(builder.fo4)
        self.turns, self.warmed, self.guesses, self.taken = {}, False, {}, {}
        self.sound_kinds = {r.form_id for r, _ in walk(builder.fo4, b'KYWD')
                            if first_sub(r.body, b'TNAM') == struct.pack('<I', SOUND_TYPE)}
        #: {FNV FormID: the gun's own sound keyword} (sounded).
        self.sound_keywords = {}

    def turn(self, fnv: int) -> np.ndarray:
        """The row-vector 4x4 FNV gun `fnv`'s mesh was put in FO4's frame by (gun.placement); FO4's axes
        (gun.AXES) for a gun shown on an FO4 model.
        See: docs/fork/fo4_spikes.md#placed-guns
        """
        out = np.eye(4)
        out[:3, :3] = gun.AXES
        return self.turns.get(fnv, out)

    def _read(self, model: str) -> bytes:
        """A vanilla mesh from the game's archives."""
        return game_archives().read('meshes\\' + model.lower())

    def _receiver_layout(self, model: str) -> dict:
        """A vanilla receiver mesh's layout (nif.gun.receiver_layout), read once."""
        if model not in self.receivers:
            self.receivers[model] = gun.receiver_layout(self._read(model))
        return self.receivers[model]

    def choose(self, rec: dict, only: 'str | None' = None, mods: tuple = ()) -> 'tuple | None':
        """(the FO4 gun to build FNV gun `rec` on (FO4 EditorID `only` when given, with the table's `mods` in
        its default combination: modded), its record subrecords, the FNV mesh's model, path, converted NIF (not
        written) and layout); None when no FO4 gun matches or the FNV mesh has a source fault (counted). A gun
        and table entry warm_clips guessed is taken as it chose (and built) it, once."""
        held = self.guesses.pop((rec.get('FormID'), only, tuple(mods)), None)
        if held is not None and held[0] == rec:
            return self._guessed(*held[1:])
        fnv_path = _fnv_path(self.builder.export_dir, rec)
        files = without_fault(files_of, fnv_path, self.builder.export_dir, None, False)
        if files is None:
            self.builder.counts['guns not on their FNV mesh (a source fault)'] += 1
            return None
        return self._choice(rec, only, mods, fnv_path, files.nif)

    def _guessed(self, chosen, made: tuple) -> 'tuple | None':
        """choose()'s answer from warm_clips' `chosen` (its SourceFault counted now), with `made` (built(), and
        (clip_args, key)) kept for templates()."""
        if isinstance(chosen, SourceFault):
            count(chosen)
            self.builder.counts['guns not on their FNV mesh (a source fault)'] += 1
            return None
        if chosen is not None:
            self.taken[id(chosen[2])] = (chosen[2], chosen[0], *made)
        return chosen

    def _choice(self, rec: dict, only: 'str | None', mods: tuple, fnv_path, static: bytes) -> 'tuple | None':
        """choose() of FNV gun `rec` whose mesh at `fnv_path` converted as NIF `static`."""
        model = rec['Model.MODL']
        static = gun.in_hand(static, fnv_path, rec)
        nodes = gun.fnv_nodes(fnv_path)
        layout = gun.kept_layout(static, nodes)
        if layout is None:
            count(SourceFault(fnv_path, 'gun mesh has no shapes'))
            self.builder.counts['guns not on their FNV mesh (a source fault)'] += 1
            return None
        choice = self.choices.choose(rec, layout, only)
        return self._parted(rec, choice, mods, (model, fnv_path, static, nodes, layout)) if choice else None

    def fallback(self, rec: dict, chosen: tuple) -> 'tuple | None':
        """choose()'s answer `chosen` for FNV rifle `rec` with its mesh on GunChoices.fallback()'s gun; None when it
        is on that gun already or that gun does not fire like it."""
        choice = self.choices.fallback(rec, chosen[2][4])
        if choice is None or choice.weapon == chosen[0].weapon:
            return None
        return self._parted(rec, choice, (), chosen[2])

    def _parted(self, rec: dict, choice: Choice, mods: tuple, fnv_mesh: tuple) -> tuple:
        """choose()'s answer for FNV gun `rec` on `choice`: the table's `mods` and its own scope among the parts, a
        launcher's body for a receiver."""
        subs = self.choices.weapons[choice.weapon][1]
        choice = self._modded_choice(choice, subs, mods) if mods else choice
        if built_in_scope(rec):
            choice = replace(choice, includes=self.choices.scoped(subs, choice.includes,
                                                                    float(rec.get('DNAM.SightFOV', 0.0))))
        body = weapon_model(subs)
        if choice.receiver is not None and body and gun.draws(self._read(body)):
            choice = replace(choice, receiver=None, model=body, layout=self._receiver_layout(body))
        return choice, subs, fnv_mesh

    def templates(self, fnv: int, rec: dict, choice: Choice, template: list, fnv_mesh: tuple, own: bool) -> list:
        """The object template subrecords for FNV gun `rec` (FormID `fnv`) on `choice`, `template` its record's
        subrecords, `fnv_mesh` choose()'s converted mesh, whose assets are written now, as only this uses them;
        `own`: the copies drop their OverrideProjectile (the gun flies its own)."""
        name, obts = _default(template)
        model, fnv_path, static, nodes, layout = fnv_mesh
        path, _ = write_assets(self.builder.export_dir, model, self.builder.data_dir, animated=False)
        out_path = gun_mesh(path, rec['EditorID'])
        held = self.taken.pop(id(fnv_mesh), None)
        held = held[2:] if held is not None and held[0] is fnv_mesh and held[1] is choice else (None, None)
        receiver, matrix, made = held[0] or self.built(choice, fnv_mesh)
        self.turns[fnv] = matrix
        clips = self._clips(fnv, rec, (template, choice.includes), fnv_path, receiver, (made, matrix), held[1])
        write_new(self.builder.data_dir / 'Meshes' / out_path, made)
        if choice.receiver is None:
            self.bodies[fnv] = out_path
        out, start = bytearray(obts), includes_at(obts)
        scope, props, camera_z = self.fnv_scope(rec, choice.includes)
        lift = self._lift(layout, choice) if clips is None else self.clip_lift(clips.lift, template, choice.includes, camera_z)
        for i, fid in enumerate(choice.includes):
            made = self._part(fnv, rec, fid, (out_path if fid == choice.receiver else None, lift, own),
                              props if fid == scope else ())
            struct.pack_into('<I', out, start + INCLUDE_SIZE * i, made)
        return self._block(name, bytes(out))

    def preview(self, rec: dict, chosen: tuple, clip: str) -> 'tuple | None':
        """(*gun_clips.kept_clip(`clip`), the gun's FO4 mesh) of gun `rec` on choose()'s `chosen`, its clips made in
        the pool first when not kept, None without them; nothing written to the data folder. What it built is kept
        for templates().
        See: docs/fork/fo4_weapon_routes_plan.md#checks
        """
        self.warm_clips()
        built, (args, key) = self._held(rec, chosen)
        warm([(key, args)], self.gun_clips().export_meshes)
        kept = kept_clip(key, clip)
        return None if kept is None else (*kept, built[2])

    def unlisted(self) -> list:
        """[(record, choose()'s answer)] of warm_clips' guesses with no table entry."""
        return [(rec, chosen) for (_, only, _), (rec, chosen, _) in self.guesses.items()
                if only is None and isinstance(chosen, tuple)]

    def warm_on(self, pairs: list) -> None:
        """Make the clips of `pairs` [(record, choose()'s answer)] in the pool."""
        jobs = [self._held(rec, chosen)[1] for rec, chosen in pairs]
        self.builder.counts['guns whose clips were made in the pool'] += warm(
            [(key, args) for args, key in jobs], self.gun_clips().export_meshes)

    def _held(self, rec: dict, chosen: tuple) -> tuple:
        """(built(), (clip_args, its key)) of gun `rec` on choose()'s `chosen`, kept in `taken` for templates()."""
        choice, subs, fnv_mesh = chosen
        held = self.taken.get(id(fnv_mesh))
        if held is None or held[0] is not fnv_mesh or held[1] is not choice:
            receiver, matrix, made = self.built(choice, fnv_mesh)
            args = self.clip_args(rec, (subs, choice.includes), fnv_mesh[1], receiver, (made, matrix))
            held = (fnv_mesh, choice, (receiver, matrix, made), (args, self.gun_clips().key(*args)))
            self.taken[id(fnv_mesh)] = held
        return held[2:]

    def gun_clips(self) -> GunClips:
        """The clip converter, made on first use."""
        if self.clips is None:
            self.clips = GunClips(self.builder.fo4, asset_root(self.builder.export_dir, 'meshes'), self.builder.data_dir,
                                  left(self.builder))
        return self.clips

    def built(self, choice: Choice, fnv_mesh: tuple) -> tuple:
        """(receiver bytes, *nif.gun.built()) of `fnv_mesh` on `choice`'s receiver."""
        receiver = self._read(choice.model)
        return receiver, *gun.built(fnv_mesh[2], fnv_mesh[3], receiver)

    def clip_args(self, rec: dict, template: tuple, fnv_path, receiver: bytes, mesh: tuple) -> tuple:
        """GunClips.key's args for gun `rec` (`mesh`: FO4 mesh, placement) on `template`."""
        subs, combo = template
        return (rec, self.choices.clip_keywords(subs, combo), fnv_path, gun.receiver_bones(receiver), mesh[1],
                (gun.kept_pieces(mesh[0]), gun.kept_pieces(receiver)))

    def predicted(self) -> list:
        """[(FNV FormID, WEAP record, FO4 EditorID or None, mods)] of the plugin's own guns not built yet that a build
        puts on their FNV mesh: a gun type with a model whose table entry, if any, says `fnv`. A guess: one it
        misses converts in its turn; one it adds costs its guess and pool time only."""
        out = []
        for rec in own_records(self.builder.export_dir, 'WEAP'):
            entry, fnv = self.builder.table.get(rec.get('EditorID')), int(rec['FormID'], 16)
            if int(rec.get('DNAM.FalloutAnimType', -1)) in GUN_TYPES and 'Model.MODL' in rec \
                    and fnv not in self.turns and (entry is None or entry.mode == 'fnv'):
                out.append((fnv, rec, entry.edid if entry else None, entry.mods if entry else ()))
        return out

    def warm_clips(self) -> None:
        """Once a build: make the clips of every predicted() gun not kept yet in worker processes (gun_clip_pool), each
        gun chosen and built as templates() will, quietly: no fault or FormID, each kept in `guesses` for choose().
        See: docs/fork/fo4_build_speed.md#keys
        """
        if self.warmed:
            return
        self.warmed, jobs = True, []
        for _, rec, only, mods in self.predicted():
            guess = self._guess(rec, only, mods)
            if guess is not None:
                self.guesses[(rec.get('FormID'), only, tuple(mods))] = (rec, *guess)
            if guess is not None and guess[1] is not None:
                args, key = guess[1][1]
                jobs.append((key, args))
        self.builder.counts['guns whose clips were made in the pool'] += warm(jobs, self.gun_clips().export_meshes)

    def _guess(self, rec: dict, only: 'str | None', mods: tuple) -> 'tuple | None':
        """(choose()'s answer for gun `rec` or its mesh's SourceFault, (built(), (clip_args, key)) or None), quietly;
        None when choosing faults past the mesh."""
        fnv_path = _fnv_path(self.builder.export_dir, rec)
        try:
            files = files_of(fnv_path, self.builder.export_dir, None, False)
        except SourceFault as fault:
            return fault, None
        try:
            chosen = self._choice(rec, only, mods, fnv_path, files.nif)
        except SourceFault:
            return None
        if chosen is None:
            return None, None
        choice, subs, fnv_mesh = chosen
        receiver, matrix, made = self.built(choice, fnv_mesh)
        args = self.clip_args(rec, (subs, choice.includes), fnv_path, receiver, (made, matrix))
        return chosen, ((receiver, matrix, made), (args, self.gun_clips().key(*args)))

    def _clips(self, fnv: int, rec: dict, template: tuple, fnv_path, receiver: bytes, mesh: tuple, guessed=None):
        """FNV gun `rec`'s clips (clip_args, or the (clip_args, key) `guessed` for it) written on `template`'s graph
        and its own Anims keyword records (gun_clips), or None when they do not convert. The first gun to get here
        makes every predicted gun's clips in the pool first (warm_clips)."""
        self.warm_clips()
        own = lambda old: self.builder.writer.derive_formid(KEYWORD_SITE, f'{fnv:08X} {old:08X}')
        args, key = guessed or (self.clip_args(rec, template, fnv_path, receiver, mesh), None)
        made = self.gun_clips().convert(args[0], args[1], own, *args[2:], inputs=key)
        if made is None:
            return None
        olds = {r.form_id: r for r, _ in walk(self.builder.fo4, b'KYWD') if r.form_id in made.replaces}
        for old, keyword in made.replaces.items():
            name = first_sub(olds[old].body, b'EDID').rstrip(b'\0').decode('cp1252')
            self.builder.writer.add_record('KYWD', pack_kywd(keyword, f'FNV_{name}_{rec["EditorID"]}', struct.unpack(
                '<I', first_sub(olds[old].body, b'TNAM'))[0]))
        self.builder.counts['guns on FNV clips'] += 1
        for sound in made.sounds:
            self.builder.counts['gun clip sounds' if self.builder.sounds.named(sound[len('FNV_'):])
                                else 'gun clip sound with no FNV SOUN'] += 1
        self.converted[fnv] = made
        return made

    def fnv_scope(self, rec: dict, combo: tuple) -> tuple:
        """(the scope part in `combo`, the properties zooming it as FNV gun `rec`'s own scope does, that zoom's
        camera offset z) for a gun with a built-in scope (built_in_scope) and a sight FOV; (None, (), None) else.
        See: docs/fork/fo4_build_next.md#scope-zoom
        """
        fov, night = float(rec.get('DNAM.SightFOV', 0) or 0), bool(int(rec.get('DNAM.Flags2', 0)) & FNV_NIGHT_VISION)
        scope = self.choices.magnified_scope(combo) if built_in_scope(rec) and fov > 0 else None
        if scope is None:
            return None, (), None
        return scope, scope_properties(self.zooms, self.builder.keywords, fov, night), scope_preset(
            self.zooms, fov, night)[2]

    def parts_lift(self, combo: tuple) -> float:
        """What the mods of `combo` add to the sighted camera's height."""
        rows = [row for fid in combo for row in properties(dict(self.mods.get(fid, [])).get(b'DATA', bytes(8)))]
        return sum(struct.unpack('<f', value)[0] for _, how, prop, value in rows if (how, prop) == (ADD, PROP_CAMERA_Z))

    def clip_lift(self, eye: 'float | None', template: list, combo: tuple = (),
                  camera_z: 'float | None' = None) -> float:
        """The camera lift putting FNV's eye point (`eye`, its height over the camera in the sighted clip) on the
        camera, less what `combo`'s mods and the zoom data already move it: `camera_z` (a scope's zoom) when given,
        else the template's; 0 without one."""
        if eye is None:
            return 0.0
        eye -= self.parts_lift(combo)
        if camera_z is not None:
            return eye - camera_z
        zoom = dict(template).get(b'WZMD')
        gnam = next((first_sub(r.body, b'GNAM') for r, _ in walk(self.builder.fo4, b'ZOOM')
                     if zoom and r.form_id == struct.unpack('<I', zoom)[0]), None)
        return eye - (struct.unpack_from('<f', gnam, ZOOM_Z)[0] if gnam else 0.0)

    def body(self, fnv: int) -> dict:
        """MODL and MOD4 as gun `fnv`'s mesh when it is its FO4 gun's body, else {}."""
        path = (self.bodies[fnv] + '\0').encode() if fnv in self.bodies else None
        return {b'MODL': path, b'MOD4': path} if path else {}

    def anim_keywords(self, fnv: int, template: list) -> dict:
        """{b'KWDA': `template`'s keywords with each Anims keyword its clips replace traded for FNV gun `fnv`'s own,
        and its sound keywords for the gun's own (sounded)} when either is made, else {}."""
        made, own = self.converted.get(fnv), self.sound_keywords.get(fnv)
        if made is None and own is None:
            return {}
        kwda = dict(template)[b'KWDA']
        ids = [made.replaces.get(k, k) if made else k for k in struct.unpack(f'<{len(kwda) // 4}I', kwda)]
        ids = [k for k in ids if k not in self.sound_kinds] + [own] if own else ids
        return {b'KWDA': struct.pack(f'<{len(ids)}I', *ids)}

    def sounded(self, fnv: int, rec: dict, dnam: bytearray, silenced: tuple = ()) -> None:
        """Give gun `rec` (FormID `fnv`) FNV's own sounds when FNV names its shot (SNAM): dry fire, idle, equip
        and unequip into `dnam`; its shot through KSSMs on a sound keyword of its own (anim_keywords puts it in
        place of the template's), as vanilla plays every shot: the 2D one (XNAM) for the player, `silenced` (3D,
        2D descriptors) under s_20_Silenced.
        See: docs/fork/fo4_spikes.md#gun-sounds
        """
        sounds = self.builder.sounds
        shot = sounds.field(rec, 'SNAM')
        if not shot:
            return
        for key, at in DNAM_SOUNDS.items():
            struct.pack_into('<I', dnam, at, sounds.field(rec, key) or struct.unpack_from('<I', dnam, at)[0])
        own = self.builder.writer.derive_formid(SOUND_KEYWORD_SITE, f'{fnv:08X}')
        self.builder.writer.add_record('KYWD', pack_kywd(own, f's_40_FNV_{rec["EditorID"]}', SOUND_TYPE))
        self.sound_keywords[fnv] = own
        player, quiet = self.builder.keywords[PLAYER_SOUND], self.builder.keywords[SILENCED_SOUND]
        shots = [('NPC', shot, ()), ('Player', sounds.field(rec, 'XNAM') or shot, (player,))]
        shots += [('SilencedNPC', silenced[0], (quiet,)), ('SilencedPlayer', silenced[-1], (quiet, player))] \
            if silenced else []
        for kind, sound, more in shots:
            fid = self.builder.writer.derive_formid(KSSM_SITE, f'{fnv:08X} {kind}')
            body = pack_subrecord('EDID', f'FNV_{rec["EditorID"]}{kind}\0'.encode('cp1252')) + pack_u32('DNAM', sound)
            self.builder.writer.add_record('KSSM', pack_fo4_record('KSSM', fid, 0, body + b''.join(
                pack_u32('KNAM', k) for k in (own, *more))))
            self.builder.counts['KSSM (FNV gun shots)'] += 1

    def write_subgraphs(self) -> None:
        """The additive race mapping every converted gun's keyword to its clips (none when no gun converted). A
        DLC's race is its own, beside the game's, mapping only its own keywords: the engine adds every SADD race.
        See: docs/fork/fo4_plugin_layout.md#dlc-build"""
        writer, built = self.builder.writer, self.builder.built
        edid = f'{RACE_EDID}_{plugin_stem(self.builder.export_dir)}' if built else RACE_EDID
        own = (lambda kw: kw >> 24 == writer.own_index) if built else None
        subs = self.clips.race(edid, own) if self.clips else None
        if self.clips:
            self.clips.save_stamps()
        if subs:
            fid = writer.derive_formid(RACE_SITE, edid)
            self.builder.writer.add_record('RACE', pack_fo4_record('RACE', fid, 0, b''.join(
                pack_subrecord(s.decode(), as_text(s, b)) for s, b in subs)))

    def own_parts(self, fnv: int, rec: dict, block: list, dropped: frozenset) -> list:
        """Object template `block` of FNV gun `rec` with each vanilla part setting one of the `dropped` properties a copy
        without them, so the gun's own projectile (FNAM override) and ammo stay.
        See: docs/fork/fo4_weapon_routes_plan.md#template-leaks
        """
        out = []
        for sig, body in block:
            if sig == b'OBTS':
                obts, start = bytearray(body), includes_at(body)
                for i, fid in enumerate(includes(body)):
                    if fid in self.mods and sets(dict(self.mods[fid]).get(b'DATA', bytes(8)), dropped):
                        subs = [(s, b if s in (b'MODL', b'MODT') else self._part_sub(s, b, rec, None, 0.0, PROP_OVERRIDE_PROJECTILE in dropped))
                                for s, b in self.mods[fid] if s != LOOSE]
                        struct.pack_into('<I', obts, start + INCLUDE_SIZE * i, self._add_copy(fnv, fid, subs))
                body = bytes(obts)
            out.append((sig, body))
        return out

    def modded(self, template: list, mods: tuple) -> list:
        """`template`'s default combination's parts with `mods` (OMOD EditorIDs) in place of those at their
        attach points."""
        combo = includes(_default(template)[1])
        for mod in mods:
            if mod not in self.edids:
                raise ValueError(f'no object mod {mod} in Fallout4.esm')
            new = self.edids[mod]
            combo = [new if self.choices.attach(f) == self.choices.attach(new) else f for f in combo]
        return combo

    def _modded_choice(self, choice: Choice, template: list, mods: tuple) -> Choice:
        """`choice` with the table's `mods` in its parts, a swapped receiver's model and layout taken."""
        combo = tuple(self.modded(template, mods))
        if choice.receiver is None or choice.receiver in combo:
            return replace(choice, includes=combo)
        point = self.choices.attach(choice.receiver)
        receiver = next(f for f in combo if self.choices.attach(f) == point)
        model = self.choices.model(receiver)
        return replace(choice, includes=combo, receiver=receiver, model=model, layout=self._receiver_layout(model))

    def with_mods(self, template: list, mods: tuple) -> list:
        """`template`'s object template: its default combination, `mods` in."""
        return self.combination(template, self.modded(template, mods))

    def combination(self, template: list, parts: list) -> list:
        """The object template subrecords of `template`'s default combination with its parts set to `parts`."""
        name, obts = _default(template)
        out, start = bytearray(obts), includes_at(obts)
        for i, fid in enumerate(parts):
            struct.pack_into('<I', out, start + INCLUDE_SIZE * i, fid)
        return self._block(name, bytes(out))

    def default_only(self, template: list) -> 'list | None':
        """`template`'s object template cut to its default combination; None for a record without one.
        See: docs/fork/fo4_spikes.md#spike-4-equipment
        """
        if not any(sig == b'OBTS' for sig, _ in template):
            return None
        return self._block(*_default(template))

    def _block(self, name: bytes, obts: bytes) -> list:
        """An object template of one combination: its name (a string ID resolved) and OBTS."""
        name = self.strings.get(struct.unpack('<I', name)[0], b'') + b'\0' if len(name) == 4 else name
        return [(b'OBTE', struct.pack('<I', 1)), (b'OBTF', b''), (b'FULL', name), (b'OBTS', obts), (b'STOP', b'')]

    def _lift(self, ours: dict, choice: Choice) -> float:
        """How much higher FNV's eye point sits above its trigger than the template's sights; 0 without both."""
        theirs, scope = choice.layout, self.choices.scope(choice.includes)
        if ours['sight'] is None or theirs['scope'] is None or theirs['trigger'] is None:
            return 0.0
        sight = float(theirs['scope'][2]) + (gun.mesh_top(self._read(self.choices.model(scope))) if scope else 0.0)
        trigger_ours = ours['trigger'][2] if ours['trigger'] is not None else 0.0
        return float(ours['sight'][2] - trigger_ours) - (sight - float(theirs['trigger'][2]))

    def _part_sub(self, sig: bytes, body: bytes, rec: dict, path: 'str | None', lift: float, own: bool) -> bytes:
        """A copied mod's subrecord: EditorID with FNV's gun, model `path`, strings as text; DATA loses
        DROPPED_PROPERTIES, its OverrideProjectile when `own`, and the receiver's (`path`) gains the lift."""
        if sig == b'EDID':
            return b'FNV_' + body.rstrip(b'\0') + f'_{rec["EditorID"]}\0'.encode()
        if sig == b'MODL':
            return (path + '\0').encode()
        if sig in LOCALIZED and len(body) == 4:
            return self.strings.get(struct.unpack('<I', body)[0], b'') + b'\0'
        body = without_override(body, DROPPED_PROPERTIES | ({PROP_OVERRIDE_PROJECTILE} if own else set())) \
            if sig == b'DATA' else body
        if sig == b'DATA' and path:
            data = bytearray(body)
            struct.pack_into('<I', data, 4, struct.unpack_from('<I', data, 4)[0] + 1)
            return bytes(data) + CAMERA_Z.pack(FLOAT, ADD, PROP_CAMERA_Z, float(np.float32(lift)), 0, 0.0)
        return body

    def _part(self, fnv: int, rec: dict, fid: int, placed: tuple, props: tuple = ()) -> int:
        """The mod the converted gun includes for vanilla mod `fid` (`placed`: _part_sub's path, lift and own): a
        copy (the receiver's, path given, showing it), another with a model losing it, one adding an Anims keyword
        the gun's clips replace taking the gun's own (gun_choice.traded), one taking `props` (the scope's FNV
        zoom: with_properties), or `fid` itself for any other mod without a model."""
        made = self.converted.get(fnv)
        trades = made.replaces if made else {}
        if not props and not self.choices.model(fid) and not self.choices.keywords([], (fid,)) & set(trades):
            return fid
        path = placed[0]
        out = [(sig, self._part_sub(sig, body, rec, *placed)) for sig, body in self.mods.get(fid, [])
               if sig not in (LOOSE, b'MODT') and (sig != b'MODL' or path)]
        data = lambda body: with_properties(traded(body, trades), list(props)) if props else traded(body, trades)
        return self._add_copy(fnv, fid, [(sig, data(body) if sig == b'DATA' else body) for sig, body in out])

    def _add_copy(self, fnv: int, fid: int, out: list) -> int:
        """Write `out` as FNV gun `fnv`'s copy of vanilla mod `fid` (one per attach point); its FormID."""
        point = self.choices.names[self.choices.attach(fid)]
        copy = self.builder.writer.derive_formid(SITE, f'{fnv:08X} {point}')
        self.builder.writer.add_record('OMOD', pack_fo4_record('OMOD', copy, 0, b''.join(
            pack_subrecord(s.decode(), b) for s, b in out)))
        self.mods[copy] = out
        self.builder.counts['OMOD'] += 1
        return copy


def _default(template: list) -> tuple:
    """(the default combination's FULL, its OBTS) of a record's object template."""
    name = b''
    for sig, body in template:
        if sig == b'FULL':
            name = body
        elif sig == b'OBTS' and body[OBTS_DEFAULT]:
            return name, body
    raise ValueError('no default object template combination')


def sets(data: bytes, wanted: frozenset) -> bool:
    """Whether an OMOD DATA sets one of the `wanted` properties."""
    return any(prop in wanted for _, _, prop, _ in properties(data))


def without_override(data: bytes, dropped: frozenset = frozenset({PROP_OVERRIDE_PROJECTILE})) -> bytes:
    """An OMOD DATA without its `dropped` properties (OverrideProjectile by default; properties end it)."""
    count = struct.unpack_from('<I', data, 4)[0]
    start = len(data) - PROPERTY_SIZE * count
    kept = [data[start + PROPERTY_SIZE * i:start + PROPERTY_SIZE * (i + 1)] for i in range(count)
            if struct.unpack_from('<H', data, start + PROPERTY_SIZE * i + 8)[0] not in dropped]
    head = bytearray(data[:start])
    struct.pack_into('<I', head, 4, len(kept))
    return bytes(head) + b''.join(kept)
