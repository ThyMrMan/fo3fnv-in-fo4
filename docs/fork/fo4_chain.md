# The build chain (`tools/release/fo4_chain.py`)

The whole FO4 build in one command, watched. It replaces the scratch scripts
`temp/full_chain.py`, `temp/after_chain.py` and the CK watchdog
(`ck_watch.py`) the overnight builds ran with, keeping their order and
arguments.

```bash
py -3.14 -m tools.release.fo4_chain --check     # startup checks only, seconds
py -3.14 -m tools.release.fo4_chain --notify    # run, resuming after the last finished step
py -3.14 -m tools.release.fo4_chain --fresh --kit <file.esl> --kit-mod "<MO2 mods>\F3NV - Child Race Test"
```

## <a id="why"></a>What went wrong without it (2026-11-12 and 13)

- The Steam games moved to `D:\SteamLibrary`; the source registry still
  named the old folders and the base build broke after 136 s.
- The CK hung before writing its first file, and stalled mid-export
  (handled by `CK_FIRST` and `CK_QUIET` until 2026-11-24, when the faces
  stage stopped running the CK).
- `build_plan --run` replayed a scratch build's stamp command and rebuilt
  Caravan Pack into `temp/` in a loop.
- A base rebuild inside `build_plan --run` silently reset the faces.
- Runs took far longer than usual with no one noticing until morning: base
  3,176 s against 525 to 852 s, CK faces 15,431 s against 869 to 1,170 s for
  our own FaceGen.

## <a id="steps"></a>Steps

In order, as the scratch chain ran them:

0. **base replay**: `fo4_import.pipeline.part_replay` on FalloutNV.esm.
   When only code its meshes, archives or scripts parts ran changed
   (`build_plan.REPLAYABLE`), it runs those
   parts again and the base is then current, so **base** is skipped;
   otherwise it does nothing
   ([build-parts](fo4_plugin_layout.md#build-parts)).
1. **base**: `fo4_import.pipeline.run` builds FalloutNV.esm whole into its
   mod folder (the folder `fo4_app.json` names for `falloutnv`), with
   `F3NV_PROFILE_STAGES=worlds,item WEAP` (`--profile-stages ''` turns it
   off). It ends, as every plugin's build does, by making its installed
   [Fixture Lights](fo4_look.md#fixture-lights-again) plugin again.
2. **faces**: `fo4_import.spike.facegen` (our own FaceGen only).
3. **helpers**: `FalloutHelpers.esl`.
4. **dll**: F3NV.dll into `F4SE/Plugins`.
5. **plan**, then **others**: `build_plan` over the base and every built
   plugin in the mod folders beside it (The Frontier and `F3NV - LOD.esp`
   left out), then the same with `--run`, plugins that don't read each other
   [side by side](fo4_build_resources.md#side-by-side).
6. **lod**: `fo4_import.pipeline.lod_bake` bakes merged terrain and object
   LOD for the built load order into `F3NV - LOD` (`F3NV - LOD.esp` +
   `Main.ba2` + `Textures.ba2` + loose `LODSettings`) at `--lod-quality`
   (`vanilla`, `high` default, or `ultra`), with
   [terrain shadow maps](fo4_terrain_lod_plan.md#shadow-maps) when
   `--lod-terrain-shadows` is given.
7. **faces check**: the base plugin's faces stamp names the build on disk
   ([faces-stamp](fo4_facegen_plan.md#faces-stamp)); stops with
   `FACES_NOT_FROM_BASE_BUILD` otherwise.
8. **preflight** on FalloutNV.esm (its exit code is reported, it does not
   stop the chain), then **test plugin**: with `--kit` and `--kit-mod`, the
   kit is copied into its own mod folder, left unticked.

Each step's output goes to the console and to `temp/fo4_chain/chain.log`,
between `===== <step>: ...` and `===== <step>: exit N after S s` lines.

## <a id="startup"></a>Startup checks

Before any step, in seconds, each failure a line and exit 2
(`STARTUP_CHECK`); `--check` stops after them:

- a configured path is missing: `export/sources.json`'s directories and
  homes, `%APPDATA%\F3NV\fo4_app.json` with its game installs and enabled
  mod sources, the FalloutNV.esm export and mod folder, the Fallout 4
  install, MO2 (`creation_kit.MO2`), and the tools (the CK, the Papyrus
  compiler, `ModOrganizer.exe`, the committed F3NV.dll);
- Fallout 4 (or its F4SE loader), MO2 or the CK is running;
- the mod folder's or the checkout's drive has under 40 GB free
  (`--min-free-gb`);
- a plugin outside `temp/` would read a master from a scratch copy in it
  (`build_plan.scratch_masters`, [plan-guards](fo4_plugin_layout.md#plan-guards));
- a plugin other than the base whose last build cannot be repeated
  (`build_plan.unrepeatable`): `others` would refuse it, after the base and
  its faces had run.

## <a id="watchdog"></a>Watchdog

Each step's process is watched every 5 s:

- **No output** for 45 min (`--no-output-minutes`): `STALL_NO_OUTPUT`.
- **No new file** for 45 min (`--no-file-minutes`) in the folders the step
  writes to, looked at every minute: `STALL_NO_NEW_FILE`. Every step
  watches the mod folder (`others` its parent, holding every mod folder),
  the build steps also `temp/fo4_scripts`. The base replay, the plan and the
  preflight are not watched for files.

A stalled step is ended with its children (`kill_tree`), and the chain
exits 124. No step runs the CK since 2026-11-24 (`b98daa56`).

**Slow steps.** A step past twice its estimate prints a `SLOW:` line once
(and a notification with `--notify`). The base build's estimate is
`eta.planned` on its last finished build (the same model the build prints);
`others` sums it over the plugins the plan would build (as if one after the
other, so it is high); any other step uses
its last passing run's time. After a slow base build, `eta.overran` compares
the new build's stage times with the plan and names the slowest stage of the
groups that overran most, to pass to `--profile-stages` next time.

**Notifications.** `--notify` shows a Windows toast (PowerShell's own app
id, no module needed) when the chain stops, finishes, or a step runs slow.

**Errors of its own.** Anything else that stops the watch (an error in the
chain's own code, a closed console) also ends the step's processes, sends the
notification, and exits 70 (`EXIT_CHAIN`).

## <a id="output"></a>Output

`utf8_output` (`core/subprocess_flags.py`) makes the chain, `build_plan`,
`pipeline.run`, the exporter and the laptop queue write UTF-8 with what it
cannot hold replaced, and passes that on to every Python child
(`PYTHONIOENCODING`), as the app does. Python writes a redirected output in the
old Windows encoding otherwise: a chain of 24 plugins died after two hours on
one `U+FFFD` a build printed, with its build still running
([#254](https://github.com/ThyMrMan/fo3fnv-in-fo4/issues/254)).

## <a id="resume"></a>Resume

Two steps ask the disk alone, so it does not matter whether the chain, the
GUI or `build_plan --run` built it, or how the chain last ended:

- **base** is skipped when `build_plan` finds it current;
- **faces** is skipped when the finished faces stamp names the base build on
  disk.

The others go by `temp/fo4_chain/state.json`, which keeps each step's result
(passed, failed, stalled), its time and a key saying what it produced. A
restart skips a passed step whose key still matches:

- **helpers**: the checkout's commit and uncommitted changes, and the
  plugin's size and time;
- **dll**: the committed DLL's and the installed copy's size and time.

The plan, `others` (build_plan is incremental itself), the faces check, the
preflight and the kit copy always run. `--fresh` runs every step.

A step that runs prints why (`===== base: runs, because: …`). When a check
itself fails, the chain stops with its error before building anything. Until
2026-12-24 a failed check counted as "not current" and said nothing: one
round rebuilt a base the planner called current a minute later, and nothing
on disk could tell why.

## <a id="tests"></a>Tests

`tests/test_fo4_chain.py`, with fake processes, folders and clocks; no game
build, no MO2 folder written.
