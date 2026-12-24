# asset_convert/audio/audio_converter.py - sound and music

> **Inherited from the Skyrim converter.** This explains shared code the Fallout 4 build (`fo4_import/`) still uses. It was written for the Oblivion to Skyrim converter this repo was copied from, so its examples and some modules it names are gone (tag `skyrim-pipeline-last`).

**Code:** `asset_convert/audio/audio_converter.py`, `asset_convert/audio/music_convert.py`, `asset_convert/audio/door_sounds.py`, `asset_convert/audio/morrowind_voice.py`

## Non-voice sounds stay PCM .wav
<a id="non-voice-sounds-stay-pcm"></a>

**Code:** `convert_non_voice()`, `non_voice_jobs()`.

Actor and effect sounds are PCM `.wav` in both games, so they copy with their
extension unchanged. An earlier version encoded them to xWMA, on the theory that
SSE plays only xWMA and substitutes the extension. Both halves are wrong, and
together they made every creature silent:

- Vanilla ships real PCM `.wav`: `sound/fx/npc/bear/npc_bear_idlerooting_01.wav`
  is RIFF/WAVE with wFormatTag=0x1 (PCM, 32 kHz mono).
- No extension substitution exists. The only exe code touching the
  `.wav`/`.xwm`/`.fuz` strings (0x140512485, GOG build) is the `sound\` path
  prefix helper. Nothing rewrites a `.wav` reference into `.xwm`, so the renamed
  files left all ~2,000 SNDR ANAMs pointing at nothing.

Only `.mp3` is transcoded (to 16-bit PCM `.wav`), since the SSE exe has no
`.mp3` string at all.

**An `.mp3` beats its `.wav` twin.** Fallout 3 ships 26 radio songs as both
`x_mono.mp3` (44.1 kHz) and `x_mono.wav` (22 kHz) in the same folder, and its
SOUN records name the `.mp3`. Both map to the same output `x_mono.wav`. When both
were queued, a copy and a transcode raced on one file: two jobs failed on the
locked file each run, and which version survived depended on thread timing. The
`.wav` twin is now skipped, so the authored `.mp3` always wins.

## Silent voice sources
<a id="silent-voice-sources"></a>

**Code:** `SilentSource`, `has_samples()`, `_tally()`.

Some shipped voice files hold no audio. Fallout 3's
`maleuniquethreedog/radiogalax_radiognrnewssto_00098716_1.ogg` (3,252 bytes)
decodes to a WAV with zero frames, and xWMAEncode rejects that with
`PCM file has no data` (E_INVALIDARG). There is nothing to encode, so the line
is left without a voice file, the nearest match to the source's empty clip. The
run lists these lines as silent instead of counting them as errors.

## VNAM: which race's actors voice a race
<a id="vnam-voice-routing"></a>

Oblivion does not record one take per RACE. It records one take per **voice**,
and the TES4 RACE record says which voice a race uses: `VNAM` is a per-gender
pair of RACE FormIDs (xEdit `wbDefinitionsTES4.pas`, `wbStruct(VNAM, 'Voice')`).
A null/absent VNAM means the race is voiced by its own actors.

Measured on Oblivion.esm — 15 RACE records, 10 carrying VNAM:

| Race | Male voice | Female voice |
|---|---|---|
| Orc | Nord | Nord |
| Khajiit | Argonian | Argonian |
| DarkElf | HighElf | HighElf |
| WoodElf | HighElf | HighElf |
| Breton | Breton (own) | Imperial |

That is exactly why only **17 voice folders** exist on disk for 15 races, why
there is no `breton/f`, and why no folder exists for Orc, Khajiit, DarkElf or
WoodElf. It is also why an Orc legitimately speaks with a Nord-family voice —
authored, not a conversion artifact.

`build_npc_to_vtyp_map` (`record_convert/dialogue/converter.py`) resolves NPC voice
types through VNAM, so the voicemap's per-INFO VTYP list already reflects it.

The audio stage therefore needs no VNAM lookup of its own: a source folder maps
to exactly one VTYP (`_resolve_voice_type`), and `_voice_destination` emits a
take only into the targets equal to that VTYP — all of them when none matches,
which preserves the relocation case where a line is recorded under a different
race than the speaker's.

**The defect this fixes:** the destination name is `(prefix, InfoFormID, resp)`,
with no voice component, and it was fanned into *every* target VTYP. Whichever
race `os.walk` reached first won, and `dst_path.exists()` discarded the rest.
Measured on Oblivion.esm: 24,017 source keys, 5,793 present in more than one
voice folder, of which **5,782 hold genuinely different takes** (11 byte-
identical). `000363B1`/`000363B2` — eligible to Ruslan (Redguard) and Luronk
(Orc→Nord) — emitted one 27,831-byte file into both folders from sources of
29,885 and 24,660 bytes.

**FormID constraint:** `RaceVoices.keys` and `by_race_edid` drive VTYP FormID
allocation in `owned_records._emit_race_vtyps`, so neither may change — moving a
VTYP FormID breaks saves.

## <a id="which-ffmpeg-a-run-uses"></a>Which ffmpeg a run uses

**Code:** `asset_convert/audio/audio_converter.py` (`find_ffmpeg`)

An explicit `ffmpeg_path` (anything but the bare default `ffmpeg`) is used
ALONE: a caller naming a specific binary -- from config, or a test -- gets that
binary or None. Silently falling back to the bundled copy would turn a typo'd
config path into a run that looks fine while ignoring what the user asked for.

Otherwise the search order is the bundled `external/ffmpeg/` build first (see
`external/ffmpeg/BUILD.md`), then PATH. Bundled wins so a run is reproducible:
it is a known build with a known codec set, whereas whatever ffmpeg a user
already has could be any version with any codecs compiled out.

`need_decoder` skips a candidate that cannot decode that codec. The bundled
build is deliberately minimal (`--disable-everything`), so one predating a
source format decodes nothing rather than falling back -- FO3/FNV voice is Ogg
Vorbis where Oblivion's is MP3, and without this every one of FalloutNV.esm's
52,896 `.ogg` lines failed with "Invalid data found when processing input".
The codec check lets such a run fall through to a PATH ffmpeg that can read it.
