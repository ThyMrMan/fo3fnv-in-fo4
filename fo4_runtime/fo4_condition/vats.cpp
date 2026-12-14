// FO3/FNV's V.A.T.S. cap and cloak term on Fallout 4 (docs/reference/fallout_vats.md#vats-ours; row D16 of
// docs/fork/fo4_found_differences.md).
//
// FNV's GetHitChance (0x646F70, combatformulas.cpp:2093-2107) multiplies a cloaked target's chance by
// fVATSStealthMult unless the player's perk entry 0x45 (Enhanced Sensors) is set, then caps it at fVATSMaxChance;
// its perk entry 8 comes after the cap (vatsmenu.cpp:5574). FO4's hit chance (0x6CC7D0) has neither. Its gun path
// applies Mod VATS Hit Chance (0x7B, our entry 8) at 0x6CCAC8 with the target in rbp; its melee path applies no
// chance perk. Its one caller (0xB18B9C) adds the part's perk bonus and clamps to 1. The 0x7B call goes through a stub
// passing rbp, so the cloak and cap come before that perk; the caller's call gives a melee chance the same. A cloak
// is the target's Invisibility (FO4 builds Chameleon and Invisibility on it alike); Enhanced Sensors raises our
// VatsSeesCloaked on the player. Off until F3NV_Combat.SetVatsRules; it lasts this session only.
#include "condition.h"

#include "f4se/GameReferences.h"
#include "f4se/PapyrusArgs.h"
#include "f4se/PapyrusNativeFunctions.h"
#include "f4se_common/BranchTrampoline.h"

#include <atomic>

namespace condition {

namespace {

const char *COMBAT_SCRIPT = "F3NV_Combat";

using ChanceFn = float (*)(TESObjectREFR *, void *, void *, float);
using PerkFn = void (*)(UInt32, TESObjectREFR *, float *);
RelocAddr<ChanceFn> HitChance(0x6CC7D0);
RelocAddr<PerkFn> ApplyPerk(0x618860);
RelocAddr<uintptr_t> CHANCE_CALL(0xB18B9C);
RelocAddr<uintptr_t> PERK_CALL(0x6CCAC8);
// The perk stub's load: `mov r9, rbp`, the hit chance's target as PerkChance's fourth argument.
const UInt8 TARGET_LOAD[] = {0x49, 0x89, 0xE9};

// SetVatsRules' cap (below 0 while FO4's rule applies), cloak multiplier and actor values.
std::atomic<float> g_cap{-1.0f}, g_stealth{1.0f};
std::atomic<ActorValueInfo *> g_cloak{nullptr}, g_sees{nullptr};
// Whether this thread's hit chance call passed PerkChance (its gun path), which applied the rule already.
thread_local bool g_ruled = false;

float Value(TESObjectREFR *ref, ActorValueInfo *av) {
    return ref && av ? ref->actorValueOwner.GetValue(av) : 0.0f;
}

// `chance` against `target` by FNV's rule: times the cloak multiplier while the target is cloaked and the player
// does not see cloaks, then capped; as is until SetVatsRules.
float Ruled(float chance, TESObjectREFR *target) {
    float cap = g_cap.load();
    if (cap < 0.0f) return chance;
    bool cloaked = target && target->formType == kFormType_ACHR && Value(target, g_cloak.load()) > 0.0f;
    if (cloaked && Value(*g_player, g_sees.load()) <= 0.0f) chance *= g_stealth.load();
    return chance < cap ? chance : cap;
}

// The gun path's Mod VATS Hit Chance: FNV's rule on `chance` first.
void PerkChance(UInt32 entry, TESObjectREFR *player, float *chance, TESObjectREFR *target) {
    *chance = Ruled(*chance, target);
    g_ruled = true;
    ApplyPerk(entry, player, chance);
}

// FO4's hit chance of a V.A.T.S. part; FNV's rule on a chance its gun path did not rule (melee).
float Chance(TESObjectREFR *target, void *instance, void *part, float visible) {
    g_ruled = false;
    float chance = HitChance(target, instance, part, visible);
    return g_ruled ? chance : Ruled(chance, target);
}

void SetVatsRules(StaticFunctionTag *, float maxChance, float stealthMult, ActorValueInfo *cloak, ActorValueInfo *sees) {
    g_stealth.store(stealthMult);
    g_cloak.store(cloak);
    g_sees.store(sees);
    g_cap.store(maxChance < 0.0f ? 0.0f : maxChance);
    _MESSAGE("V.A.T.S. rule: FO3/FNV's, cap %.2f, cloak x %.2f", maxChance, stealthMult);
}

}  // namespace

bool HookVats() {
    bool found = CallsTarget(CHANCE_CALL.GetUIntPtr(), HitChance.GetUIntPtr()) &&
                 CallsTarget(PERK_CALL.GetUIntPtr(), ApplyPerk.GetUIntPtr());
    uintptr_t stub = found ? LoadStub(TARGET_LOAD, sizeof(TARGET_LOAD), uintptr_t(PerkChance)) : 0;
    bool hooked = stub && g_branchTrampoline.Write5Call(PERK_CALL.GetUIntPtr(), stub) &&
                  g_branchTrampoline.Write5Call(CHANCE_CALL.GetUIntPtr(), uintptr_t(Chance));
    _MESSAGE("V.A.T.S. rule %s", hooked ? "hooked" : found ? "not hooked" : "not hooked (calls not found)");
    return hooked;
}

void RegisterVats(VirtualMachine *vm) {
    vm->RegisterFunction(new NativeFunction4<StaticFunctionTag, void, float, float, ActorValueInfo *, ActorValueInfo *>(
        "SetVatsRules", COMBAT_SCRIPT, SetVatsRules, vm));
}

}  // namespace condition
