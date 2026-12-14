// SourceRecorder's shared pieces: guarded reads, the timeline writer and the
// game calls (recorder.cpp), New Vegas's events and spoken-line hook
// (events.cpp), the case driver and dialogue topics (case.cpp).
//
// See: docs/fork/fo4_source_recording_plan.md#gaps

#pragma once

#include <cstddef>
#include <cstdint>

namespace rec {

// The timeline's schema version, written in its first lines.
constexpr int kSchema = 4;

bool ReadBytes(std::uintptr_t addr, void* out, std::size_t size);
std::uintptr_t Ptr(std::uintptr_t addr);
std::uint32_t IdOf(std::uintptr_t form);

// Writes one `ms|...` timeline line; safe from any thread.
void Emit(const char* format, ...);

// New Vegas: registers a handler for each game event through xNVSE's event manager.
void ListenToEvents(void* eventManager);
// New Vegas: the hits reference `ref` (runtime ID) has taken this run, counted from its `onhit` events.
int HitsOn(std::uint32_t ref);

// New Vegas: writes a `line` for each topic info run, begun or ended, through the result-script seam.
void HookLines();

// ---------------------------------------------------------------------------
// Game calls the case driver uses (recorder.cpp)
// ---------------------------------------------------------------------------

std::uintptr_t Player();
bool InCell();
bool IsNewVegas();
// Runs one console line, on `ref` when given (New Vegas); false when it failed or the game has no console path.
bool RunLine(const char* line, std::uintptr_t ref = 0);
// Whether menu `id` is open, and whether any is (New Vegas; Fallout 3 has no menu reading: always false).
bool MenuOpen(std::uint32_t id);
bool AnyMenuOpen();
// No menu open for the last 5 s (always true where menus aren't read).
bool MenusQuiet();
// `ref`'s position and heading in degrees; false when it can't be read.
bool Place(std::uintptr_t ref, float out[4]);
// Where the player's crosshair ray starts (the camera point); false when the game's layout lacks it.
bool Eye(float out[3]);
// The form with runtime ID `id`, or 0.
std::uintptr_t LookupForm(std::uint32_t id);
// Condition function `name` on `ref` with two arguments (a form pointer or an integer each); false when the game
// has no such function or it faulted.
bool Condition(const char* name, std::uintptr_t ref, std::uintptr_t arg1, std::uintptr_t arg2, double* out);
// Plugin `name`'s load-order index, or -1 (before the load order is read, too).
int ModIndex(const char* name);

// ---------------------------------------------------------------------------
// The case driver and dialogue topics (case.cpp)
// ---------------------------------------------------------------------------

// Reads SOURCE_RECORD_CASE's steps; false when it names a file that can't be read.
bool LoadCases(const char* path);
bool HasCases();
// Runs the current step; from the tick, once the game reached its main menu.
void CaseTick();
// Whether the current or next step answers message boxes itself (the automatic answer holds off).
bool CaseAnswers();
// A line begun or ended, for `line` steps; safe from any thread.
void CaseHeard(std::uint32_t info, bool end);
// New Vegas: the dialogue menu's topics, as `topics` lines on change.
void SampleTopics();

}  // namespace rec
