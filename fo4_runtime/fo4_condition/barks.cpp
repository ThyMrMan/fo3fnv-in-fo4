// F3NV: FO3/FNV's shared 2.0-4.0 s hit-bark cooldown (issue #71, D71), and Attack lines from people with guns (#509).
//
// Fallout4.exe 1.11.240. Actor::DoDamage (0xCD2CA0) rolls fCombatSpeakHitThreshold and fCombatSpeakHitChance, then
// calls CombatManager::SpeakCombatDialogue (0xE8F060, subtype 0x1C = Hit) at 0xCD4FC5 with no shared cooldown across
// fighters. FO3/FNV's Actor::DoDamage gates all hit barks on a single global cooldown (fDialogHitSoundCooldownMin 2 s,
// fDialogHitSoundCooldownMax 4 s). With that timer in place, combat_feel.CARRIED carries FO3/FNV's own
// fCombatSpeakHitChance (0.01) and fCombatSpeakHitThreshold (0.01) safely without hit-bark spam.
//
// FO3 asks for an Attack line on every pass of a gun fight (0x81F6F0, 0x821790, 0x8240F0). FO4 asks for one from a
// swing (0xF7DA50) and from its bow code only (0xF9700D, which waits for attack state 10, a drawn bow; a gun's states
// are 15 to 17), so nobody with a gun speaks one. Each shot (TESObjectWEAP::Fire, 0x4799B0, all three calls) a
// converted fighter fires now makes the swing's request (0xE8EE20); it applies the wait between Attack lines itself.
// See docs/fork/fo4_combat_feel.md#gun-attack-lines.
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

// The combat line request of a combat controller: kind, subtype, whether it interrupts, and its wait (-1: the settings').
using RequestLineFn = bool (*)(void *manager, void *controller, UInt32 kind, UInt32 subtype, UInt8 force, float wait);
using FireFn = void (*)(void *weapon, TESObjectREFR *shooter, UInt32 equipIndex, void *ammo, void *poison);
RelocAddr<RequestLineFn> RequestLine(0xE8EE20);
RelocPtr<void *> g_combatManager(0x3271020);
RelocAddr<FireFn> Fire(0x4799B0);
RelocAddr<uintptr_t> FIRE_CALLS[] = {0x98879A, 0xC4D43E, 0xDFFCFD};
const size_t COMBAT_CONTROLLER = 0x328;
const UInt32 COMBAT_TOPIC = 3, ATTACK_SUBTYPE = 0x19;

// A shot; then the Attack line of a converted fighter who fired it.
void FireAndSpeak(void *weapon, TESObjectREFR *shooter, UInt32 equipIndex, void *ammo, void *poison) {
    Fire(weapon, shooter, equipIndex, ammo, poison);
    if (!shooter || shooter->formType != kFormType_ACHR || shooter == *g_player) return;
    void *controller = HitField<void *>(shooter, COMBAT_CONTROLLER);
    if (controller && *g_combatManager && ConvertedActor(static_cast<Actor *>(shooter)))
        RequestLine(*g_combatManager, controller, COMBAT_TOPIC, ATTACK_SUBTYPE, 0, -1.0f);
}

}  // namespace

bool HookGunLines() {
    bool found = true, hooked = true;
    for (auto &site : FIRE_CALLS) found = CallsTarget(site.GetUIntPtr(), Fire.GetUIntPtr()) && found;
    for (auto &site : FIRE_CALLS)
        hooked = found && g_branchTrampoline.Write5Call(site.GetUIntPtr(), uintptr_t(FireAndSpeak)) && hooked;
    _MESSAGE("gun attack lines %s", hooked ? "hooked" : found ? "not hooked" : "not hooked (calls not found)");
    return hooked;
}

bool HookHitBarks() {
    uintptr_t site = HIT_BARK_CALL.GetUIntPtr();
    bool found = CallsTarget(site, SpeakCombat.GetUIntPtr());
    bool hooked = found && g_branchTrampoline.Write5Call(site, uintptr_t(SpeakHitBark));
    _MESSAGE("hit-bark shared cooldown %s", hooked ? "hooked" : found ? "not hooked" : "not hooked (call not found)");
    return hooked;
}

}  // namespace condition
