// F3NV: JIP LN's StopSound and IsSoundPlaying on Fallout 4 (issue #573).
//
// Fallout4.exe 1.11.240. Papyrus Sound.Play (0x1188E60) returns the id of what it started, which a script of ours drops:
// FNV's PlaySound gives none, and its StopSound names the sound. So its one call that starts the sound (0x1188F39 ->
// BSSoundHandle::Play 0x162DD50; the Sound in rbp, the reference it plays from in rbx) also notes the id here.
// BSSoundHandle::Stop (0x162DE20) and IsPlaying (0x162DE60) take a handle of the id alone. IsPlaying turns true once the
// audio thread has started the sound, so one counts as playing for its first half second.
//
// A sound marker with REPT starts its sound each time its wait runs out, however far the player is (0xBA6F70), though
// the game starts an ordinary marker's only within 1.1 times the sound's reach (0x51AF80). New Vegas's trees and fences
// put hundreds round the player, so the start (0xBA70F3 -> BSAudioManager 0x1630310) keeps that limit too (issue #1067).
//
// See: docs/fork/nvse_script_language.md#stop-sound, docs/fork/fo4_pipeline.md#random-sounds
#include "condition.h"

#include "f4se/GameReferences.h"
#include "f4se/PapyrusNativeFunctions.h"
#include "f4se_common/BranchTrampoline.h"

#include <algorithm>
#include <mutex>
#include <unordered_map>
#include <vector>

namespace condition {

namespace {

const char *EXTENDER_SCRIPT = "F3NV_Extender";
const ULONGLONG STARTING_MS = 500;

struct SoundHandle {
    UInt32 id;
    UInt8 known, state;  // known 0: IsPlaying asks the audio manager
};

struct Played {
    UInt32 id, ref;
    ULONGLONG at;
};

using HandleFn = bool (*)(SoundHandle *);

RelocAddr<HandleFn> PlayHandle(0x162DD50);
RelocAddr<HandleFn> StopHandle(0x162DE20);
RelocAddr<HandleFn> HandlePlaying(0x162DE60);
RelocAddr<uintptr_t> PLAY_CALL(0x1188F39);

// Make the sound of a descriptor's sound part (its form + 0x20) at `distance` from the listener; false, and a handle of
// no sound, when its conditions fail.
using BuildFn = bool (*)(void *audio, SoundHandle *handle, UInt8 *descriptor, float distance, UInt32 flags, void *more);
RelocAddr<BuildFn> BuildSound(0x1630310);
RelocAddr<float (*)(UInt8 *descriptor)> ReachOf(0x594100);
RelocAddr<uintptr_t> REPEAT_CALL(0xBA70F3);
const size_t SOUND_PART = 0x20;
const float MARGIN = 1.1f;

// Stub load at 0x1188F39: `mov rdx, rbp; mov r8, rbx` passes the Sound and the reference beside the handle (rcx).
const UInt8 PLAY_ARGS[] = {0x48, 0x89, 0xEA, 0x49, 0x89, 0xD8};

std::mutex g_lock;
std::unordered_map<UInt32, std::vector<Played>> g_played;  // by the Sound's FormID

bool Playing(const Played &one) {
    SoundHandle handle = {one.id, 0, 0};
    return GetTickCount64() - one.at < STARTING_MS || HandlePlaying(&handle);
}

// The playing ones of `sound`, forgetting the rest. Call under g_lock.
std::vector<Played> &PlayingOf(UInt32 sound) {
    std::vector<Played> &all = g_played[sound];
    all.erase(std::remove_if(all.begin(), all.end(), [](const Played &one) { return !Playing(one); }), all.end());
    return all;
}

bool OnPlay(SoundHandle *handle, TESForm *sound, TESObjectREFR *ref) {
    bool started = PlayHandle(handle);
    if (!started || !sound || !ref) return started;
    std::lock_guard<std::mutex> hold(g_lock);
    PlayingOf(sound->formID).push_back({handle->id, ref->formID, GetTickCount64()});
    return started;
}

bool OnRepeat(void *audio, SoundHandle *handle, UInt8 *descriptor, float distance, UInt32 flags, void *more) {
    float reach = ReachOf(descriptor - SOUND_PART);
    if (reach <= 0 || distance <= reach * MARGIN) return BuildSound(audio, handle, descriptor, distance, flags, more);
    *handle = {UInt32(-1), 0, 0};
    return false;
}

// Stop `sound` where a script plays it: from `ref`, or from anywhere without one.
void StopSound(StaticFunctionTag *, TESForm *sound, TESObjectREFR *ref) {
    if (!sound) return;
    std::lock_guard<std::mutex> hold(g_lock);
    std::vector<Played> &all = PlayingOf(sound->formID);
    all.erase(std::remove_if(all.begin(), all.end(), [ref](const Played &one) {
        SoundHandle handle = {one.id, 0, 0};
        return (!ref || one.ref == ref->formID) && StopHandle(&handle);
    }), all.end());
}

// Whether a script's `sound` is still playing from `ref`, or from anywhere without one.
bool IsSoundPlaying(StaticFunctionTag *, TESForm *sound, TESObjectREFR *ref) {
    if (!sound) return false;
    std::lock_guard<std::mutex> hold(g_lock);
    const std::vector<Played> &all = PlayingOf(sound->formID);
    return std::any_of(all.begin(), all.end(), [ref](const Played &one) { return !ref || one.ref == ref->formID; });
}

}  // namespace

void RegisterSounds(VirtualMachine *vm) {
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, void, TESForm *, TESObjectREFR *>(
        "StopSound", EXTENDER_SCRIPT, StopSound, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, bool, TESForm *, TESObjectREFR *>(
        "IsSoundPlaying", EXTENDER_SCRIPT, IsSoundPlaying, vm));
}

bool HookSounds() {
    uintptr_t site = PLAY_CALL.GetUIntPtr();
    uintptr_t stub = CallsTarget(site, PlayHandle.GetUIntPtr())
                         ? LoadStub(PLAY_ARGS, sizeof(PLAY_ARGS), uintptr_t(OnPlay)) : 0;
    bool hooked = stub && g_branchTrampoline.Write5Call(site, stub);
    _MESSAGE("stopping a script's sounds %s", hooked ? "hooked" : "not hooked");
    site = REPEAT_CALL.GetUIntPtr();
    bool near_only = CallsTarget(site, BuildSound.GetUIntPtr()) && g_branchTrampoline.Write5Call(site, uintptr_t(OnRepeat));
    _MESSAGE("repeating sound markers out of reach %s", near_only ? "kept quiet" : "not hooked");
    return hooked && near_only;
}

}  // namespace condition
