# Plan sketch: the build without the Creation Kit (2026-11-11)

Status (2026-11-24): 1 [built](#ba2), 2 [built](#caprica), 3
[built](#anim-text) and in every build, 6 [built](#xwma-spike), 7
[built](#lips); 4 and 5 built and the only route: the CK FaceGen fallback
and Elric were dropped
([audit](../audits/fo4_redo_audit_2026-11-23.md#elric)); 8 not started. No
build step runs the Creation Kit; its script sources must still be
installed. Status lives in
[ROADMAP.md](ROADMAP.md). Built on the [open-tools survey](research/fo4_open_landscape.md#tools)
and the build's own docs; costs quoted are the docs' measurements.

**Why.** The FO4 build ran Bethesda's and Microsoft's Windows-only tools as
stages: the Creation Kit (FaceGen, AnimTextData), Elric, Archive2,
LipGenerator, xWMAEncode and FO4's Papyrus compiler
(`fo4_import/app/stages.py`, `WINDOWS_TOOLS`). LipGenerator and FO4's
compiler remain, each as a fallback ([the table](#today)). Each one blocks the
[cross-platform app](fo4_gui.md), and several cost time, determinism or
reliability on Windows too.

## <a id="today"></a>Where each step stands

| Step | Bethesda or Microsoft tool still used | Ours | Left |
|---|---|---|---|
| Navmesh | none | Converted from FNV ([navmesh](fo4_pipeline.md#exterior-navmesh)) | — |
| Terrain and object LOD | none | Written from FNV's tiles and LOD meshes ([terrain](fo4_pipeline.md#terrain-lod), [objects](fo4_pipeline.md#object-lod)) | — |
| BA2 packing (1) | none | Main, texture and voice archives written by us (`base/ba2_write.py`, `base/ba2_textures.py`; [texture BA2](#ba2)) | Play test |
| Papyrus (2) | FO4's compiler, only as the fallback for mods' scripts | Every FalloutNV.esm script in our Caprica build ([Caprica](#caprica)) | Play test |
| AnimTextData (3) | none | Every file, in every build since 2026-11-12 ([ours](research/anim_text_data.md#ours)) | — |
| FaceGen (4) | none since 2026-11-24: an NPC ours fails on is listed and has no FaceGen, as the CK fallback left the only 5 it ever got ([audit](../audits/fo4_redo_audit_2026-11-23.md#faces)) | FaceGeom heads and `_d`/`_msn`/`_s`, 0.29 s a face ([own stage](fo4_facegen_plan.md#own-stage)); textures through our encoder ([encoder](fo4_facegen_plan.md#own-dds-encoder)) | Play test; hair up to 0.29 units off, cause unknown |
| Collision and ragdolls (5) | none since 2026-11-24: a mesh ours does not cover has no collision (0 in FalloutNV.esm, Fallout3.esm and NVWillow) ([seam](fo4_hknp_writer.md#seam)) | Convex shapes, point shapes, triangle meshes on still, keyframed or moving bodies, spheres, capsules, lists, ragdoll and hinge constraints, creature ragdolls ([steps](fo4_hknp_writer.md#steps)) | Play test; other constraint kinds |
| Lip files (7) | LipGenerator, when installed and it works | FNV's lips converted ([lips](research/lip_format.md#built)); the recording's loudness otherwise ([lips](#lips)) | Play test; decide whether to stop calling LipGenerator |
| Voice audio (6) | none | The `.fuz` and its audio: our encoder `native/dist/xwma_enc.exe` (Xwma-Codec, changed) since 2026-11-24 ([encoder](#xwma-spike)) | Linux/macOS builds of the encoder, and skipping `to_wine_path()` for native binaries |
| Script headers (`Base.zip`) | CK `Data/Scripts/Source/*/*.zip` (files only; CK never runs) | Not built | Checked 2026-12-19: all 7,854 `.psc` in `Base.zip` have compiled `.pex` in `Fallout4 - Misc.ba2` (7,875 `.pex`, 0 missing), and our scripts reference ~39 types (native classes + 5 vanilla scripts), but `.pex` omits default parameter values (`Actor` 53/220, `ObjectReference` 82/238, `Game` 16/115, `Quest` 5/34, `Utility` 2/30); dropping the CK needs `.pex`-derived stubs + a clean-room defaults table and `Institute_Papyrus_Flags.flg` |
| Precombines and previs (8) | none yet (CK planned, [before](fo4_pipeline.md#before)) | Not built | Not started: the CK route first |

## <a id="options"></a>What we could build, by payoff for the work

| # | Replace | Size | What it gains |
|---|---|---|---|
| 1 | **Archive2 → our own BA2 writer** (GNRL and DX10 chunks) | Small. Open references: `Ryan-rsm-McKenzie/bsa` (MIT), `northaxosky` `btdx` (Apache-2.0) | No CK Tools install for packing; runs on any OS; packing in our process pool |
| 2 | **FO4's compiler → Caprica only** | Small to medium: fix Caprica's own failures upstream (MIT), the [error table](fo4_pipeline.md#caprica-errors) lists them | Scripts build on any OS; no 25–30 min fallback path on a first build |
| 3 | **CK AnimTextData → our writer for everything** | Medium: format decoded ([AnimTextData](research/anim_text_data.md)), name hash known, gun entries written | Removes a CK run (233 s when it ran every build), the MO2 round trip and the CK editing deployed files in place ([why](fo4_own_rig.md#anim-info)) |
| 4 | **CK FaceGen → our own heads and tint textures** | Large; already [planned](fo4_facegen_plan.md#direct) | FNV's full face shape (sliders reach 70–91%); no CK stage (0.43 s per NPC on a small plugin, but 5.7 s per face and 3.8 hours for FalloutNV.esm on 2026-11-12, then a [hang on exit](fo4_facegen_plan.md#ck-exit-hang)); mod builds stop needing the CK for new NPCs. A community first: no open FO4 FaceGen baker exists |
| 5 | **Elric → our own hknp collision writer** ([plan](fo4_hknp_writer.md)) | Large. Starting points: `Kalmarv/havok-formats` (GPL-3.0, builds hknp compressed meshes, reads hk_2014 packfiles), NifSkope Wild Wasteland Edition's FO4 hknp writer (BSD-3, [found 2026-11-11](research/fo4_open_landscape.md#hknp-writer)), BGS's class layouts (MIT), our NIF writer | Byte-reproducible output (Elric writes uninitialized bytes: 162 of 946 files differed); parallel (Elric deadlocks above one instance); no crash cases (the TLD_Travelers `graft` failure); 23–183 s off each mod build; a fixed ragdoll order for own rigs ([random today](fo4_own_rig.md)). No longer a first: one NifSkope fork now writes it |
| 6 | **xWMAEncode → something open** (done) | Small: `595554963github/Xwma-Codec` (GPL-3.0, C) works with four changes ([encoder](#xwma-spike)) | Voice builds on any OS |
| 7 | **LipGenerator → nothing** | Small: only lines with no FNV `.lip` (Voices1: 315 of 52,896) need it; make those from the audio's loudness, or leave them silent | The last LipGenerator run gone; deterministic lips (LipGenerator gave 1,758 and 1,746 bytes for one line) |
| 8 | **Precombines and previs, our own** | Very large. Precombining is mesh merging plus records; previs is a visibility bake. Nothing open exists | Frame rate in dense areas without the CK, and per-mod rebuilds. Do the CK route first; revisit once it works |

## <a id="gains"></a>What the whole set buys

- **The app on Linux and the Steam Deck.** Four app stages were
  Windows-only; today only FO4Edit's optional check is (`WINDOWS_TOOLS`),
  with LipGenerator and FO4's compiler as fallbacks inside stages. Items 1–7
  make every stage but precombines portable.
- **No Creation Kit install for users.** Users would need only the game and
  their mod manager, not the CK, CKPE and Tools.
- **Mod-manager neutral for real.** The CK steps ran through MO2 so the CK
  saw the profile's plugins; none is left. Our FaceGen still reads an MO2
  profile's mod order (`pipeline/creation_kit.py`), and
  [the app's design](fo4_gui.md) promises any mod manager.
- **Faster, repeatable builds.** No serial CK or Elric runs, everything in
  the process pool, the same bytes every build (FaceGen and lips included),
  so caches hold and mod builds stay small ([build speed](fo4_build_speed.md)).
- **Tools other modders don't have.** An open FaceGen baker and an open FO4
  collision writer would each be firsts
  ([survey](research/fo4_open_landscape.md#tools)), and both fit
  [the spin-off strategy](spin_offs.md#strategy).

## <a id="xwma-spike"></a>6. An open xWMA encoder (spiked 2026-11-23, played 2026-11-24)

`595554963github/Xwma-Codec` is a C WMA v2 encoder (tables from ffmpeg) that
writes RIFF `XWMA` with `fmt ` (0x161, no extra data), `dpds` and bit-reservoir
packets, the layout xWMA uses. Built with MSVC (needs `_USE_MATH_DEFINES` and a
`__builtin_clz`), as-is its files fail: Microsoft's decoder
(`xWMAEncode in.xwm out.wav`) stops after one packet. Four changes make
it pass, measured on 6 FNV lines at 48 kbps mono 44.1 kHz:

- **Packet size 2230**, xWMAEncode's for 48 kbps (it wrote 278). XAudio2
  accepts only a fixed list of packet sizes.
- **Frame budget from the bitrate, not the packet size**, scaled 130%: files
  then come out about xWMAEncode's size (6,756–71,542 bytes against
  6,756–64,840) and score 20.7–32.1 dB SNR against the source, against
  21.9–27.7 dB for xWMAEncode (better on 4 of 6; the two short lines trail by
  2–4 dB).
- **No leading pad**: it added 2,048 samples (46 ms) of delay, which would
  shift lip sync; now 0, like xWMAEncode.
- **`dpds` counts every decoded frame**: it stopped one frame short of what
  the decoder outputs; now its last entry equals the decoded bytes.

All 382 matched Doc Mitchell lines re-encoded this way decode to full length
in Microsoft's decoder. Encoding takes about as long as xWMAEncode
(0.02–0.08 s a line). Our decoded lines run 0.05–0.14 s longer than
xWMAEncode's (trailing silence).

**Played (2026-11-24):** the user played the FNV opening with those 382 lines
as loose files and heard no problems.

**Built in (2026-11-24).** The encoder lives in `native/src/xwma/`
(`xwma_encoder.c` with the four changes written in, upstream's
`wma_tables.h`, and `main.c` taking xWMAEncode's `-b <rate> in out`, or
several `in out` pairs encoded in one launch, each file's memory freed after
it: [voice batches](fo4_build_speed.md#voice-batches)).
`python -m tools.generators.gen_native_c xwma_enc` builds the committed
`native/dist/xwma_enc.exe`, and `voice.convert` runs it for every voice
line and sound file. Those always come in as mono 44.1 kHz 16-bit
(`WAV_FORMAT`) at 48 kbps. The packet size is a table of the setups
measured against xWMAEncode, only that one so far, and the encoder refuses
any other setup rather than guess a size XAudio2 may reject.

- **Same bytes as the build the user played:** on all 6 spike lines.
- **Through the real stage:** 24 Doc Mitchell lines and a silent line
  (`voice.convert` into a scratch folder). Microsoft's decoder reads every
  one to full length, 0.10 to 0.13 s past the recording.
- **What it changed:** `VOICE_VERSION` went to 2, so the voice cache does not
  hand back xWMAEncode's files. Lines already staged keep them (both play);
  a line is encoded again only when its file is missing.
- **No SDK download:** the launcher no longer offers Microsoft's DirectX SDK
  to Fallout 4 users. That copy of xWMAEncode was never used on the Fallout 4
  path (the stage ran the CK's copy).
- **Bug found on the way:** two lines with the same recording and transcript
  are one cache entry. Two threads storing it at once collided on one
  temporary file name and crashed the stage. `work_cache.replace_with` now
  gives each thread its own name and keeps the other writer's copy
  (`tests/test_fo4_work_cache.py`).

<a id="xwma-stereo"></a>**Stereo music (2026-12-31).** A second setup: 48 kHz stereo at 48
kbps, in packets of 1,008 bytes, xWMAEncode's for it and the only one
Fallout 4's own 48 kHz stereo music has. On FNV songs ours scores 24.0 dB SNR against
xWMAEncode's 19.1, with no delay.

<a id="xwma-packet-edge"></a>**A blank frame at a packet's edge (found and fixed 2026-12-31, not
played).** Two faults, in the mono files too:

- **A frame that ended exactly at the end of a packet** made Microsoft's
  decoder put out an empty frame after it, about 46 ms, so everything
  later came that much late. Such a frame is now written at another length,
  so none ends there.
- **More than 14 quiet frames in one packet** are more than the packet's
  header can count, so `dpds` said the file was shorter than it is. A frame now has a
  smallest size that keeps a packet to 14.

On FNV's own recordings, the old encoder put a blank frame in 3 of 700 voice
lines, 22 of 48 songs and 5 of 150 ambience sounds, and gave too short a
length for none, 34 and 21 of them. The new one does neither, and its files are about 1% larger.
Checked by decoding with Microsoft's decoder and comparing with
the source frame by frame. `VOICE_VERSION` went to 3, so new files come from the
new encoder; ones already staged stay until they are made again.

## <a id="ba2"></a>1. The texture BA2 is ours (built 2026-11-11, in every build since)

`base/ba2_textures.write_textures` replaced Archive2 in
`ba2_pack.pack_textures`, beside our general writer (`ba2_write`). Layout
read off Archive2's own archives: version 8 `DX10`, one chunk per texture,
24-byte record (both name hashes, `dds`, size, mip count, DXGI format, cube
flag, tile mode 8) and 24-byte chunk (offset, zlib size, size, first and
last mip, `0xBAADF00D`), the DDS bodies zlib level 6 back to back, then the
names. Textures unchanged since the last pack are copied out of the old
archive still compressed. The bodies go through our
[pinned zlib](fo4_pipeline.md#pinned-zlib), which gives Archive2's bytes on
any Python; Python 3.14's own zlib (zlib-ng) does not.

**Checked against Archive2 (2026-11-11):**
- AutumnLeaves: all 174 textures Archive2 packed have the same record and
  the same compressed bytes (0.4 s).
- FalloutNV.esm: 13,181 of 13,189 shared textures identical (99 s for
  1.6 GB). The 8 others are object-LOD textures whose lower mips changed
  after the deployed archive was packed: same top mip, both zlib 6.
- Formats in every staging folder (census): DXT1, DXT3, DXT5, ATI2/BC5U,
  32-bit BGRA, cube maps, and 24-bit BGR.

**Archive2 dropped textures without a word.** 24-bit BGR has no DXGI
format, and Archive2 left every such texture out and still exited 0:
AutumnLeaves' ending slide `alendslides/alintro1.dds`, 10 + 2 textures in
Weapons of the New Millenia, and the Classic Look's 54 LUTs. Our writer
stores 24-bit as opaque B8G8R8A8 (`expand_bgr`), and a format it cannot
name stops the pack with the file's path.

**The Classic Look's LUTs stay loose.** `build_finish` kept only
`Effects\LUTs\FNV` out of the archive, so `Effects\LUTs\FNVClassic` was
staged and then dropped by Archive2. Both folders now stay loose like
vanilla's LUTs, and `ba2_pack._unstage` moves LUTs an older build staged
back into the Data folder.

## <a id="caprica"></a>2. Caprica only: every script, with our Caprica build (2026-11-11, in every build since)

**Done.** We now bundle our own Caprica build ([what changed](fo4_pipeline.md#caprica-ours)):
relational operators on strings, and a fix for Caprica's temp reuse, which
had silently miscompiled 59 FalloutNV scripts (Victor's game start among
them). `List` lost its `= None` defaults and `nvse_falloutnv._array_call`
passes all 20 (`LIST_SLOTS`). FalloutNV.esm's 17,507 scripts: 17,490
compile in Caprica, the 16 own errors fail in FO4's compiler too, and the
last is `F3NV_Array`, which the probe met in its old form (the defaults);
the new one compiles, so 17,491 do and none is left for FO4's compiler. FO4's compiler stays the fallback for
mods' scripts; `caprica.SAME_ERRORS` needs no change, since Caprica now
gives its operator message only where FO4's compiler fails too.
`F3NV_Array` became Cleanroom UI's `CRUI_Array` on 2026-11-12 (`25fe7c4e`).

What follows is the measurement that led here.

A probe compiled every script of a converted folder with Caprica the way
the build does (`caprica.compile_files`) and listed what it left to FO4's
compiler:

| Folder | Scripts | Caprica | Own errors | Left to FO4's compiler |
|---|---|---|---|---|
| FalloutNV.esm | 17,507 | 17,490 | 16 | 1: `F3NV_Array` |
| AguaFria.esm (masters imported) | 45 | 42 | 3 | 0 |

`F3NV_Array` (`script_convert/static_scripts/fallout4/`) has two things
Caprica refuses:
1. `List`'s 20 `Var a = None` defaults ([known](fo4_pipeline.md#caprica-errors)).
   Dropping them and having `nvse_falloutnv._array_call` pass all 20 compiles
   in both (tried, then reverted: alone it gains nothing).
2. `KeyBefore`'s `(akA as String) < (akB as String)`, the StringMap key order
   xNVSE iterates in. FO4's compiler compiles `<` on strings; Caprica allows
   it only on Int and Float, and on `Var` neither compiler does. FO4 Papyrus
   has no string or array-sort function to order strings another way, and
   F4SE adds none.

Ways past 2, none built:
- **Patch Caprica** (MIT) to allow the relational operators on strings for
  `-g fallout4`, as FO4's compiler does, and offer it upstream. The bundled
  `external/caprica` release would become our build until upstream ships it.
- **Papyrus assembly**: Caprica assembles a hand-written `.pas` (tried: a
  `COMPARELT` on two strings assembles), so the comparison could live in a
  tiny `F3NV_StringOrder.pas`. Needs the static-script copy
  (`context_setup`, shared with the Skyrim converter), the build's staging
  and the compile driver to carry `.pas` files.
- **A native in F3NV.dll**: makes the array script need the DLL.

Also found: `caprica.SAME_ERRORS` counts Caprica's operator message as an
error FO4's compiler gives too. That holds for numbers misused on forms but
not for strings, so a converted script ordering strings would be recorded as
failing instead of falling back. None of the 32 built `compile_state.json`
files records that message today.

## <a id="anim-text"></a>3. AnimTextData is ours (built 2026-11-11, in every build since 2026-11-12)

The `-GenerateAnimInfo` stage is gone; `build_finish._anim_text` writes every
AnimTextData file the plugin needs (`havok/anim_text.py`,
`havok/gun_anim_text.py`): rules and checks in
[ours](research/anim_text_data.md#ours). Offsets root keys are bit for bit
the CK's; speed samples, stance torsos and fire transforms are close, not
exact, and the game reads little of them
([game use](research/anim_text_data.md#game-use)). Clip records are kept in
the work cache: about 5 minutes on the first build (19,149 clips in a
process pool), seconds after, against the CK's 1,231 s every build. In every
game build since 2026-11-12.

## <a id="lips"></a>7. Lips from loudness when LipGenerator can't (built 2026-11-11, in every build since)

A line with no `.lip` of its own still goes to LipGenerator when it is
installed. When it is missing or fails, `voice._convert_one` used to leave
a bare `.xwm` (sound, no mouth). It now packs the `.fuz` with a lip made
from the recording's loudness (`voice.loudness_lip`, `lip.from_loudness`):
ffmpeg decodes it mono at 16 kHz, each 1/30 s frame's RMS over the line's
95th percentile opens Aah to at most 0.8, frames under 15% stay shut, three
frames averaged; every other target and modifier is zero. Failed-job keys
carry `LIP_FALLBACK`, so lines an older build left lipless are tried once
more. Not looked at in game: how a loudness lip reads next to LipGenerator's.

## <a id="order"></a>Suggested order

1 to 7 are built, and 4 and 5 are the only route (see [the table](#today)
for what each has left). Next: play-test them together. 8 waits for the CK
route.
