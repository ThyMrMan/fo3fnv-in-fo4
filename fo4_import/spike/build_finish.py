"""The end of a build: the records written from everything made, the script compile, collision, voices and sounds,
then the plugin, its ledger, the stale files pruned and the archives.

See: docs/fork/fo4_plugin_layout.md#stage-times
"""

import collections
import shutil
import struct
from pathlib import Path

from fo4_import import cleanroom, crit_meter
from fo4_import import dialogue_menu as menu_links
from fo4_import import level_up as level_up_menu, pipboy_overlay
from fo4_import.base import plugin_ini, translations
from fo4_import.classic_look import CLASSIC_FOLDER
from fo4_import.base.ba2_pack import pack_main, pack_textures, prune_staging, sound_root, stage_loose_sounds
from fo4_import.base.bink import write_movies
from fo4_import.base.dangling_scripts import clear_dangling
from fo4_import.base.install import FALLOUT4_DIR, game_archives
from fo4_import.base.master_overrides import drop_unchanged
from fo4_import.base.source import plugin_stem
from fo4_import.base.ba2 import GAME_ARCHIVES
from fo4_import.base.build_files import moved_in
from fo4_import.havok import anim_text, anim_text_skip, gun_anim_text
from fo4_import.nif import weapon
from fo4_import.pipeline import elric_cache, master_copies, mesh_cache, replay_manifest, stale_files
from fo4_import.pipeline.build_inputs import MASTERS, aside, master_scripts
from fo4_import.pipeline.build_steps import master_scripts_dir
from fo4_import.pipeline.light_choice import finish_flag
from fo4_import.pipeline.ran_code import ARCHIVES, MESHES, SCRIPTS
from fo4_import.pipeline.stage_timer import timed
from fo4_import.spike.challenge_totals import heal_values
from fo4_import.spike import (ammo_casings, ammo_switch, companion_barks, facegen, item_sounds, level_up_icons, list_adds,
                              name_tables, rerecorded, script_runner, script_view, skeleton, voice, weathers)
from fo4_import.spike.combat_feel import write_settings
from fo4_import.spike.imagespace import LUT_FOLDER
from fo4_import.spike.karma_page import write_karma_page
from fo4_import.spike.music import music_of
from fo4_import.spike.stereo_files import CHANNELS, StereoFile, channels, convert_stereo
from fo4_import.spike.pipboy_tabs import remove_legacy_tabs
from fo4_import.spike.reputation import write_page
from fo4_import.spike.script import compile_into
from fo4_import.spike.script_packages import write_script_packages
from fo4_import.spike.sounds import FOLDER as SOUND_FOLDER
from fo4_import.spike.water_spells import spare_waders
from script_convert.constants import FALLOUT4_HELPER_PLUGIN

#: Voice recordings no built line uses, kept under the sound staging folder outside what is packed (voice-cache).
VOICE_CACHE = 'VoiceCache'
LIP_GENERATOR = FALLOUT4_DIR / 'Tools' / 'LipGen' / 'LipGenerator'
#: The record of voice jobs that failed (voice.convert_new), per plugin, under the sound staging root.
VOICE_FAILED = 'VoiceFailed'
#: The stamp of how a plugin's built lips were made (voice.relip_once), per plugin, under the sound staging root.
VOICE_LIPS = 'VoiceLips'
#: The kinds an entry playing clips of its own copies from its template: its offsets are written (entry_files).
TEMPLATE_KINDS = ('AnimationSpeedInfo', 'AnimationStanceData', 'DynamicIdleData')
#: The plugins only the game's own build writes: the helper plugin and Cleanroom UI's.
GAME_PLUGINS = (FALLOUT4_HELPER_PLUGIN, *cleanroom.PLUGIN_FILES)
#: The file list and input key the Creation Kit stage kept beside the plugin (older builds), now removed.
ANIM_INFO_LISTS = ('.animinfo.txt', '.animinfo.key')


@timed('voice')
def _voice(builder, export_dir: Path, data_dir: Path, plugin: str) -> None:
    """The built lines' FNV recordings as .fuz under each NPC's converted voice type (voice_types), and the masters'
    lines the plugin records again (rerecorded), staged for the voices BA2 (sound_root); any other staged is stale."""
    voices = [(voice.fnv_folders(export_dir, fnv), fo4) for fo4, fnv in sorted(builder.npcs.voices.made.items())]
    builder.counts['loose sound files staged'] = stage_loose_sounds(data_dir, (f'Voice/{plugin}', f'FX/{SOUND_FOLDER}'))
    root, own = sound_root(data_dir), len(builder.writer.masters)
    todo = voice.jobs(voice.own_lines(builder.say.voiced, own), voices, root, plugin)
    todo += voice.way_on_jobs(voice.own_lines(builder.say.ways_on, own), todo)
    todo += voice.silent_jobs(voice.own_lines(builder.say.silent, own), sorted({fo4 for _, fo4 in voices}), root,
                              plugin)
    again = rerecorded.jobs(builder, export_dir, data_dir, root) if builder.built else {}
    builder.counts["masters' lines recorded again (voice files)"] = sum(map(len, again.values()))
    for home in (plugin, *(m for m in builder.writer.masters if builder.built and not (data_dir / m).exists())):
        ours, cache = root / 'Sound' / 'Voice' / home, root / VOICE_CACHE / home
        wanted = todo if home == plugin else again.get(home, [])
        builder.counts['voice files kept aside'] += voice.remove_stale(
            wanted, [p for p in ours.glob('*') if p.is_dir()], cache)
        builder.counts['voice files restored'] += voice.restore(wanted, cache)
    todo += [job for jobs in again.values() for job in jobs]
    builder.counts['voice lips redone'] = voice.relip_once(todo, root / VOICE_LIPS / f'{plugin}.txt')
    builder.counts['voice files written'] = voice.convert_new(todo, LIP_GENERATOR, root / VOICE_FAILED / f'{plugin}.json')


def _kept_wav(job: tuple) -> bool:
    """Copy a held sound's .wav (Sounds.held) as it is, dropping an older build's .xwm; whether `job` is one."""
    source, target = job[:2]
    if target.suffix != '.wav':
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    target.with_suffix('.xwm').unlink(missing_ok=True)
    return True


@timed('sounds')
def _sounds(builder, export_dir: Path, data_dir: Path, plugin: str) -> None:
    """Voices (_voice) and the sound records' files, staged for the plugin's Main BA2 (_main_archive), and the music;
    what plays in both ears keeps its two channels.
    See: docs/fork/fo4_pipeline.md#sound-archive
    """
    _voice(builder, export_dir, data_dir, plugin)
    masters = master_copies.master_dirs(builder)
    jobs = [job for job in dict.fromkeys(builder.sounds.jobs)
            if not master_copies.master_sound(job, export_dir, data_dir, masters)]
    builder.counts["sound files left to the master's archive"] = len(dict.fromkeys(builder.sounds.jobs)) - len(jobs)
    builder.counts['sound files kept as .wav'] = sum(map(_kept_wav, jobs))
    jobs = [job for job in jobs if job[1].suffix != '.wav']
    both = {job for job in jobs if job[1] in builder.sounds.stereo and channels(job[0]) == CHANNELS}
    todo = [job for job in jobs if job not in both and not job[1].exists()]
    builder.counts['sound files'] = voice.convert(todo, LIP_GENERATOR)
    builder.counts['stereo sound files'] = convert_stereo([StereoFile(*job[:2]) for job in jobs if job in both])
    builder.counts['music files'] = convert_stereo([
        job for job in dict.fromkeys(music_of(builder).jobs)
        if not master_copies.master_music(job, export_dir, data_dir, masters)])


@timed('main archive', ARCHIVES)
def _main_archive(builder, data_dir: Path, plugin: str) -> None:
    """The Main and voices BA2s (pack_main), after every writer and the stale prune.
    See: docs/fork/fo4_pipeline.md#main-archive
    """
    builder.counts['files packed into the Main and voices archives'] = pack_main(data_dir, plugin)


@timed('plugin write')
def _write_plugin(builder, out: Path, data_dir: Path) -> None:
    """Save the ledger, then write the plugin to `out` (a dependent build's master records only where they change
    the master's: master_overrides; light or full: light_choice.finish_flag), clear script properties naming no
    written record, then write the animation data the written races need (_anim_text)."""
    builder.writer.next_object_id = builder.top
    if builder.built:
        adds, edited = {}, builder.writer.edited | builder.line_edits.apply()
        builder.counts.update(drop_unchanged(builder.writer, builder.built, builder.held | edited, adds))
        builder.counts['master form list entries added at run time'] = list_adds.write(builder, adds)
    builder.counts[f'plugin written {finish_flag(builder.writer)}'] = 1
    out.parent.mkdir(parents=True, exist_ok=True)
    builder.writer.ledger.save()
    builder.writer.write(str(out))
    for key, count in clear_dangling(out, len(builder.writer.masters)).items():
        builder.counts[f'script properties naming no written record ({key})'] = count
    _anim_text(builder, [r for r in builder.writer.top_records() if r[:4] in (b'RACE', b'BPTD')], data_dir, out)


@timed('animation data')
def _anim_text(builder, records: list, data_dir: Path, plugin: Path) -> None:
    """Every AnimTextData file the written races (in packed `records`, with the body part data) need, in place of
    the Creation Kit (_made), or the last run's files touched when nothing it read changed (anim_text_skip); then
    stale files pruned, the persistent list merged and the Creation Kit stage's old lists beside the plugin
    removed; counted.
    See: docs/fork/research/anim_text_data.md#ours
    See: docs/fork/research/anim_text_data.md#skip
    """
    races = [r for r in records if r[:4] == b'RACE']
    vanilla, dirs = gun_anim_text.load_vanilla(FALLOUT4_DIR / 'Data'), [data_dir, *master_copies.master_dirs(builder)]
    copies = gun_anim_text.copied_entries(races, data_dir, vanilla)
    stamps = vanilla.stamp, anim_text_skip.archive_stamps(FALLOUT4_DIR / 'Data', GAME_ARCHIVES)
    key = anim_text_skip.inputs(plugin, records, stamps, dirs, copies)
    run = anim_text_skip.kept(key, dirs, data_dir)
    builder.counts['animation data runs skipped (nothing read changed)'] = int(run is not None)
    if run is None:
        run = anim_text_skip.live(key, dirs, lambda logs: _made(logs, records, dirs, plugin, vanilla, copies))
    written = [data_dir / rel for rel in run['files']]
    builder.counts['animation data files written'] = len(written)
    builder.counts['stale animation data files removed'] = anim_text.prune(data_dir, written)
    builder.counts['ids added to the persistent subgraph list'] = gun_anim_text.merge_persistent(
        data_dir, {**copies, **run['templates']}, vanilla, dirs[1:])
    for suffix in ANIM_INFO_LISTS:
        moved_in(plugin.with_name(plugin.name + suffix)).unlink(missing_ok=True)
        plugin.with_name(plugin.name + suffix).unlink(missing_ok=True)


def _made(logs: list, records: list, dirs: list, plugin: Path, vanilla, copies: dict) -> tuple:
    """([written paths], {entry: template}) in the plugin's data folder (dirs[0]; its masters' follow): gun
    entries playing only vanilla clips (`copies`) copied from vanilla, own-rig creature projects' and entries'
    (read from the data folder only), other entries' offsets with their template's other files, and the sync data;
    each reader's reads logged in `logs` (anim_text_skip.live)."""
    races, data_dir, known = [r for r in records if r[:4] == b'RACE'], dirs[0], anim_text.known(vanilla)
    made = anim_text.creatures(races, anim_text_skip.logged_reader(logs, data_dir), known,
                               anim_text.body_parts([r for r in records if r[:4] == b'BPTD']))
    own = {entry: v for entry, v in anim_text.own_clips(races, vanilla, copies).items()
           if f'AnimationOffsets\\{entry}.txt' not in made}
    templates = {entry: template for entry, (_, template) in own.items() if template is not None}
    read = anim_text_skip.logged_reader(logs, *dirs, game_archives())
    files = {**made, **anim_text.entry_files(own, read, known), **anim_text.sync_data(plugin.name)}
    anim_text.save(known)
    written = (gun_anim_text.write(data_dir, copies, vanilla) + anim_text.write(data_dir, files)
               + gun_anim_text.write(data_dir, templates, vanilla, TEMPLATE_KINDS))
    return written, templates


def _finished(builder, data_dir: Path) -> tuple:
    """([every written mesh], [those nothing changes or reads after their physics: not weapons (dressed) or object LOD])."""
    paths = [data_dir / 'Meshes' / model for model, _ in builder.meshes.values()]
    later = {data_dir / 'Meshes' / m for m in builder.weapons}
    later |= {data_dir / 'Meshes' / made[0] for key, made in builder.meshes.items() if key.endswith('#lod')}
    return paths, [p for p in paths if p not in later]


@timed('collision', MESHES)
def _collision(builder, data_dir: Path) -> None:
    """Elric's collision for every written mesh but those a master ships finished alike (master_copies.theirs),
    then the weapon meshes dressed; counted."""
    paths, alone = _finished(builder, data_dir)
    builder.finished_alike = master_copies.theirs(builder, alone)
    failed = finish_meshes(data_dir, paths, builder.finished_alike, sorted(builder.weapons))
    builder.counts['meshes without collision (our writer does not cover them)'] = len(failed)
    builder.counts["meshes left to the master's archive (finished alike)"] = len(elric_cache.LEFT)
    builder.counts['mesh vertices with a UV clamped to the half-float range'] = sum(mesh_cache.CLAMPED.values())
    builder.counts['weapon meshes'] = len(builder.weapons)


def finish_meshes(data_dir: Path, paths: list, theirs: dict, weapons: list) -> list:
    """elric_cache.finish() of `paths` (`theirs`: a master's finished-alike marks), then `weapons` (models under
    Meshes) dressed; the paths left without collision."""
    failed = elric_cache.finish(paths, theirs)
    for model in weapons:
        weapon.dress_file(data_dir / 'Meshes' / model)
    return failed


def drop_legacy_lod(data_dir: Path) -> int:
    """Remove per-plugin Meshes/Terrain and LODSettings left by pre-Phase-5 builds (lod_bake now ships LOD in
    F3NV - LOD); count of files removed.
    See: docs/fork/fo4_terrain_lod_plan.md#p5
    """
    removed = 0
    for rel in ('Meshes/Terrain', 'LODSettings'):
        folder = Path(data_dir) / rel
        if folder.is_dir():
            removed += sum(1 for p in folder.rglob('*') if p.is_file())
            shutil.rmtree(folder)
    return removed


@timed('assets')
def _assets(builder, export_dir: Path, data_dir: Path, out: Path) -> None:
    """Lowered skeletons, voices, sounds, movies and the level-up icons; counted."""
    builder.counts['human skeletons lowered'] = skeleton.write(data_dir)
    _sounds(builder, export_dir, data_dir, out.name)
    builder.counts['movies written'] = write_movies(export_dir, data_dir)
    level_up_icons.stage(builder, export_dir, data_dir)


@timed('FaceGen and texture archive', ARCHIVES)
def _faces(builder, data_dir: Path, out: Path) -> None:
    """After the plugin is written: faces_and_textures() for its NPC_ records; counted."""
    npcs = [struct.unpack_from('<I', rec, 12)[0] for rec in builder.writer.top_records() if rec[:4] == b'NPC_']
    builder.counts.update(faces_and_textures(data_dir, out, master_copies.master_dirs(builder), npcs))


def faces_and_textures(data_dir: Path, out: Path, masters: list, npcs: list, prune: bool = True) -> dict:
    """Drop FaceGen naming none of `npcs` (the plugin's NPC_ FormIDs) or drawing parts it no longer has
    (facegen.outdated against `masters`' folders; the game draws those NPCs from the record), then pack the
    texture BA2 (`prune`: pack_textures', off for a run that staged no texture); the counts."""
    stale = facegen.outdated(out, data_dir, masters)
    for path in stale:
        path.unlink()
    return {'FaceGeom NIFs older than their NPC head parts removed (run the faces stage)': len(stale),
            'stale FaceGen files removed': facegen.prune(out.name, data_dir, npcs),
            'textures packed': pack_textures(data_dir, out.name, (LUT_FOLDER, CLASSIC_FOLDER), prune)}


@timed('script compile', SCRIPTS)
def _compile(builder, data_dir: Path, scripts_dir) -> None:
    """compile_scripts() of the build's scripts (none without `scripts_dir`), then the script views
    (script_view.digests of its own and its masters' converted scripts) for a scripts replay. Of the masters'
    scripts only those compiled against are inputs (compile_scripts logs them)."""
    builder.script_views = {}
    if scripts_dir is not None:
        built = [str(p) for p in builder.built]
        folders = script_folders(Path(scripts_dir).resolve(), built)
        with aside(folders[1:]):
            compile_scripts(Path(scripts_dir), data_dir, builder.scripts.used, built)
            builder.script_views = script_view.digests(folders)


def script_folders(scripts_dir: Path, built: list) -> list:
    """`scripts_dir`, then each master's of `built`, the last loaded first."""
    return [scripts_dir, *(master_scripts_dir(scripts_dir, p) for p in reversed(built))]


def compile_scripts(scripts_dir: Path, data_dir: Path, used: list, built: list) -> None:
    """Compile `used` (converted scripts in `scripts_dir`) into `data_dir`'s Scripts against the built masters
    `built`; the masters' scripts they name logged (build_inputs.master_scripts)."""
    if not used:
        return
    masters = tuple(script_folders(scripts_dir, built)[1:])
    print(compile_into(scripts_dir, data_dir, used, masters, tuple(Path(p).parent for p in built)))
    for path in master_scripts([scripts_dir / f'{name}.psc' for name in used], masters) if masters else ():
        MASTERS.script(path)


@timed('closing records')
def _closing_records(builder, export_dir: Path, data_dir: Path, out: Path, helper: int) -> None:
    """The records written from everything made: script packages, ammo, condition (helper plugin index
    `helper`), the Pip-Boy pages, challenges, Hardcore mode, the casino, the dialogue menu links; the masterless
    build also installs our Pip-Boy movie."""
    builder.counts['script packages'] = write_script_packages(builder)
    ammo_casings.write(builder, builder.equipment.ammo_mods.loaded)
    ammo_switch.write(builder, builder.equipment.ammo_mods)
    builder.equipment.condition.write(builder.equipment.ammo_mods, data_dir, helper)
    write_karma_page(builder, export_dir, builder.reputation_slots)
    write_page(builder)
    builder.challenges.heals = heal_values(builder, export_dir)
    builder.challenges.write()
    builder.imposter_gate.write()
    builder.load_screens.write(data_dir, helper)
    builder.region_watch.write()
    music_of(builder).switches.write()
    music_of(builder).battles.write()
    builder.hardcore.write(builder.consumables.effects)
    builder.casino.write(data_dir)
    companion_barks.write(builder)
    builder.counts['Pip-Boy Tabs files removed'] = len(remove_legacy_tabs(data_dir, out.name))
    menu_links.write(builder, data_dir, out.name)
    builder.counts['JIP ScriptRunner bootstrap quests'] = script_runner.write(builder, data_dir)
    builder.counts['EditorID tables written'] = name_tables.write(builder, data_dir)
    if builder.built:
        builder.scripts.used += [list_adds.SCRIPT]
        builder.counts['game plugins an older build left here, removed'] = len(drop_game_copies(data_dir,
                                                                                                 builder.built))
    else:
        builder.counts['Pip-Boy movies installed'] = pipboy_overlay.install(data_dir)
        builder.counts['critical meter files installed (hidden)'] = crit_meter.install(data_dir)
        builder.counts['level-up menu files installed (Cleanroom UI)'] = level_up_menu.install(data_dir)
        builder.counts['menu translation files installed'] = translations.install(data_dir)
        builder.counts['engine settings installed (INI)'] = plugin_ini.install(data_dir)
        builder.counts['HUD host files installed (Cleanroom UI)'] = len(cleanroom.install(data_dir,
                                                                                            cleanroom.HUD_FILES))


@timed('closing records')
def _lists(builder, data_dir: Path) -> None:
    """Weapon, item and package type lists, the gun race, ammo, poisons, idles (talking machines' too), furniture
    poses, combat settings."""
    builder.equipment.write_anim_lists()
    builder.items.write_type_lists()
    builder.package_types.write()
    builder.consumables.write_ammo()
    builder.consumables.write_default_objects()
    builder.consumables.poisons.write()
    builder.idles.write(data_dir)
    builder.npcs.creatures.talking.write()
    builder.furniture_poses.write(data_dir)
    builder.combat.write()
    builder.counts["items given the source's pick-up and drop sounds"] = item_sounds.write(builder)
    write_settings(builder, builder.combat.settings)
    spare_waders(builder)


def drop_game_copies(data_dir: Path, built: list) -> list:
    """Delete the game's plugins (GAME_PLUGINS) from a DLC or mod build's `data_dir` where a built master's own
    folder holds them too: copies an older deploy left, which can shadow the game's newer ones. The paths removed.
    See: docs/fork/fo4_pipeline.md#game-plugin-copies
    """
    here = Path(data_dir).resolve()
    theirs = {Path(p).parent.resolve() for p in built} - {here}
    gone = [here / name for name in GAME_PLUGINS
            if (here / name).is_file() and any((folder / name).is_file() for folder in theirs)]
    for path in gone:
        path.unlink()
    return gone


def _scripts_manifest(builder, export_dir: Path, scripts_dir, links: dict) -> 'dict | None':
    """What a scripts replay takes from the build: the export, the converted scripts' folder, the scripts
    compiled, the built masters, the views and the `links` its changed master scripts look up; None without scripts.
    See: docs/fork/fo4_plugin_layout.md#scripts-replay
    """
    if scripts_dir is None:
        return None
    return {'export': str(Path(export_dir).resolve()), 'dir': str(Path(scripts_dir).resolve()),
            'used': list(builder.scripts.used),
            'built': [str(p) for p in builder.built], 'views': builder.script_views,
            'links': links}


@timed('ledger and cleanup')
def finish(builder, export_dir: Path, data_dir: Path, out: Path, scripts_dir, helper: int) -> collections.Counter:
    """The records written from everything made, scripts, then the meshes' and sounds' files, the plugin, its ledger
    and the stale files pruned; `builder`'s counts (`helper`: the helper plugin's master index).
    See: docs/fork/fo4_plugin_layout.md#files-after-records
    """
    builder.counts['creature gear written for scripts'] = builder.equipment.gear.write(builder)
    builder.counts["records a mod's config files name"] = script_runner.make_named(builder)
    _closing_records(builder, export_dir, data_dir, out, helper)
    links = builder.scripts.links.write()
    weathers.write_queued(builder)
    _compile(builder, data_dir, scripts_dir)
    _lists(builder, data_dir)
    builder.counts["sounds the meshes' own animations play"] = builder.sounds.named_by_meshes(mesh_cache.SOUNDS)
    builder.counts['weapons in the route report'] = builder.equipment.routes.write(out)
    _collision(builder, data_dir)
    _assets(builder, export_dir, data_dir, out)
    _write_plugin(builder, out, data_dir)
    _faces(builder, data_dir, out)
    builder.counts['legacy per-plugin LOD files removed'] = drop_legacy_lod(data_dir)
    builder.counts["files left to the master's folder"] = master_copies.drop_loose(data_dir,
                                                                                    master_copies.master_dirs(builder))
    made = stale_files.made(data_dir, plugin_stem(export_dir), builder.started, bool(builder.built))
    builder.counts['stale meshes, materials and clips removed'] = len(stale_files.prune(out, data_dir, made))
    finished = _finished(builder, data_dir)[1]
    builder.counts['finished meshes recorded for dependent builds'] = master_copies.write_meshes(
        out, data_dir, finished, elric_cache.MARKS)
    replay_manifest.write(out, {'pre_elric': elric_cache.INPUTS, 'theirs': builder.finished_alike,
                                'weapons': sorted(builder.weapons),
                                'finished': [str(p) for p in finished], 'export': str(export_dir),
                                'scripts': _scripts_manifest(builder, export_dir, scripts_dir, links)})
    _main_archive(builder, data_dir, out.name)
    builder.counts['cache entries pruned (unused 14 days)'] = elric_cache.prune_caches(days=14)
    builder.counts['archive staging folders pruned (unused 14 days or Data folder gone)'] = prune_staging(14)
    print(f'readiness entries: {builder.readiness.write(out.name)}')
    return builder.counts
