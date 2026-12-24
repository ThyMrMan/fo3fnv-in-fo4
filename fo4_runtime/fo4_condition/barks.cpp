// F3NV: FO3/FNV's shared 2.0-4.0 s hit-bark cooldown (issue #71, D71).
//
// Fallout4.exe 1.11.240. Actor::DoDamage (0xCD2CA0) rolls fCombatSpeakHitThreshold and fCombatSpeakHitChance, then
// calls CombatManager::SpeakCombatDialogue (0xE8F060, subtype 0x1C = Hit) at 0xCD4FC5 with no shared cooldown across
// fighters. FO3/FNV's Actor::DoDamage gates all hit barks on a single global cooldown (fDialogHitSoundCooldownMin 2 s,
// fDialogHitSoundCooldownMax 4 s). With that timer in place, combat_feel.CARRIED carries FO3/FNV's own
// fCombatSpeakHitChance (0.01) and fCombatSpeakHitThreshold (0.01) safely without hit-bark spam.
#include "condition.h"

#include "f4se/GameReferences.h"
#include "f4se_common/BranchTrampoline.h"

#include <atomic>
#include <windows.h>

namespace condition {

namespace {

using SpeakCombatFn = bool (*)(void *, TESObjectREFR *, TESObjectREFR *, UInt32, UInt32, UInt8, float);
RelocAddr<SpeakCombatFn> SpeakCombat(0xE8F060);
RelocAddr<uintptr_t> HIT_BARK_CALL(0xCD4FC5);

// Shared cooldown across all fighters: 2000-4000 ms (fDialogHitSoundCooldownMin..Max).
const ULONGLONG COOLDOWN_MIN_MS = 2000, COOLDOWN_SPAN_MS = 2001;
std::atomic<ULONGLONG> g_nextHitBark{0};
std::atomic<UInt32> g_barkSeed{0x9E3779B9U};

ULONGLONG NextCooldownMs() {
    UInt32 s = g_barkSeed.load(std::memory_order_relaxed);
    s ^= s << 13;
    s ^= s >> 17;
    s ^= s << 5;
    g_barkSeed.store(s, std::memory_order_relaxed);
    return COOLDOWN_MIN_MS + (s % COOLDOWN_SPAN_MS);
}

bool SpeakHitBark(void *mgr, TESObjectREFR *speaker, TESObjectREFR *target, UInt32 kind, UInt32 subtype, UInt8 flag,
                  float val) {
    ULONGLONG now = GetTickCount64();
    ULONGLONG next = g_nextHitBark.load(std::memory_order_relaxed);
    if (now < next) return false;
    if (!g_nextHitBark.compare_exchange_strong(next, now + NextCooldownMs(), std::memory_order_relaxed)) return false;
    return SpeakCombat(mgr, speaker, target, kind, subtype, flag, val);
}

}  // namespace

bool HookHitBarks() {
    uintptr_t site = HIT_BARK_CALL.GetUIntPtr();
    bool found = CallsTarget(site, SpeakCombat.GetUIntPtr());
    bool hooked = found && g_branchTrampoline.Write5Call(site, uintptr_t(SpeakHitBark));
    _MESSAGE("hit-bark shared cooldown %s", hooked ? "hooked" : found ? "not hooked" : "not hooked (call not found)");
    return hooked;
}

}  // namespace condition
