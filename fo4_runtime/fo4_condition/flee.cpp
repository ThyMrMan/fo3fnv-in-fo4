// FO3/FNV's flee rule on Fallout 4 (docs/fork/fo4_combat_feel.md#flee-rule; docs/reference/fallout_morale.md#fnv-flee-rule).
//
// Both games keep, per fight, a combat object (built at 0xED6F80): the confidence tier (byte +0x6F, the Confidence
// actor value at combat start, 0xED7200), the strength ratio (+0x70, 100 until the actor is hit; the threat update
// 0xED9500 refreshes it every fCombatThreatRatioUpdateTime) and a modifier m drawn between fCombatConfidenceModifierMin
// and Max (+0x74). FNV (0x9A1380) and FO3 flee while ratio < T(tier) - m, m taken off only when T > 0. FO4's Flee Link
// (0xED96D0) instead looks up its threshold table at tier + m, blended between tiers (0x30C430, called at 0xED97EF),
// and flees while that is above the ratio. That call goes to a stub adding the combat object (rbx) and jumping to
// FleeLookup, which answers T(tier) - m (0x30C400 reads FO4's table: fConfidenceCowardly ... Foolhardy).
//
// FNV also steps a fleeing actor one tier up (0x9A1280; FO4's 0xED94C0 is the same rule: only below Foolhardy and
// while T < 100) when it is hit (0x99A6B0) and when a threat update finds an enemy within
// fCombatFleeBoostConfidenceTargetRadius (0x9A1060). FO4 steps up only from its flee tree's Boost Confidence nodes.
// The two calls to the threat update (0xED74BD, 0xED7692) and the two calls recording a hit on the target's combat
// controller (0xC634F6, 0xCD4F84 to 0x87A5A0) are redirected to add those steps; the radius is measured to the actor's
// own combat target. Off until F3NV_Combat.SetFleeRules gives the radius; it lasts this session only.
//
// The script command ForceFlee (opcode 0x10F5) is console-only on FO4 (0x5CF870) and does what FO3's does (0x792C50):
// outside combat, Actor::InitiateFlee with no one named, in combat mode, to the cell and reference given, distances -1.
#include "condition.h"

#include "f4se/GameReferences.h"
#include "f4se/PapyrusArgs.h"
#include "f4se/PapyrusNativeFunctions.h"
#include "f4se_common/BranchTrampoline.h"

#include <atomic>

namespace condition {

namespace {

const char *COMBAT_SCRIPT = "F3NV_Combat";
// The combat object: its controller, last hit time, tier, ratio and modifier; the controller's actor and target
// handles and its combat object.
const size_t CONTROLLER = 0x18, LAST_HIT = 0x5C, TIER = 0x6F, RATIO = 0x70, MODIFIER = 0x74;
const size_t ACTOR_HANDLE = 0x68, TARGET_HANDLE = 0x6C, COMBAT = 0x48;
// How long a hit keeps the threat update live, in both exes (FO4 0xED9500, FNV 0x9A1060).
const float HIT_MEMORY = 120.0f;

using BlendFn = float (*)(float);
using TierFn = float (*)(UInt8);
using StepFn = bool (*)(void *);
using UpdateFn = void (*)(void *);
using HitFn = void (*)(void *, void *, float);
RelocAddr<BlendFn> Blended(0x30C430);
RelocAddr<TierFn> TierValue(0x30C400);
RelocAddr<StepFn> StepUp(0xED94C0);
RelocAddr<UpdateFn> UpdateRatio(0xED9500);
RelocAddr<HitFn> RecordHit(0x87A5A0);
RelocPtr<float> g_now(0x3300990);
using ActorTestFn = bool (*)(Actor *);
using InitiateFleeFn = void (*)(Actor *, TESObjectREFR *from, bool runOnce, bool knows, bool combatMode,
                                TESObjectCELL *cell, TESObjectREFR *to, float fromDistance, float toDistance);
// Actor's virtual functions, and its AI process.
const size_t INITIATE_FLEE = 0x7C0, IN_COMBAT = 0x7F0, AI_PROCESS = 0x300;
RelocAddr<uintptr_t> LOOKUP_CALL(0xED97EF);
RelocAddr<uintptr_t> UPDATE_CALLS[] = {0xED74BD, 0xED7692};
RelocAddr<uintptr_t> HIT_CALLS[] = {0xC634F6, 0xCD4F84};
// The lookup stub's load: `mov rdx, rbx`, the combat object as FleeLookup's second argument.
const UInt8 COMBAT_LOAD[] = {0x48, 0x89, 0xDA};

// SetFleeRules' radius; below 0 while FO4's rule applies.
std::atomic<float> g_radius{-1.0f};

// FNV's flee threshold of `combat`: its tier's value, less the fight's modifier when positive.
float Threshold(void *combat) {
    float value = TierValue(HitField<UInt8>(combat, TIER));
    return value > 0.0f ? value - HitField<float>(combat, MODIFIER) : value;
}

bool Fleeing(void *combat) {
    return Threshold(combat) > HitField<float>(combat, RATIO);
}

// The Flee Link's threshold lookup (0x30C430 at tier + m): FNV's threshold once SetFleeRules was called.
float FleeLookup(float shifted, void *combat) {
    return g_radius.load() < 0.0f ? Blended(shifted) : Threshold(combat);
}

// Whether the combat target of `controller` is within `radius` of its actor.
bool TargetWithin(void *controller, float radius) {
    NiPointer<TESObjectREFR> heldActor, heldTarget;
    TESObjectREFR *actor = HitRef(controller, ACTOR_HANDLE, heldActor);
    TESObjectREFR *target = HitRef(controller, TARGET_HANDLE, heldTarget);
    if (!actor || !target) return false;
    float dx = actor->pos.x - target->pos.x, dy = actor->pos.y - target->pos.y, dz = actor->pos.z - target->pos.z;
    return dx * dx + dy * dy + dz * dz < radius * radius;
}

// A threat update; then a fleeing actor hit in the last 120 s steps a tier up when its target is within the radius.
void ThreatUpdate(void *combat) {
    UpdateRatio(combat);
    float radius = g_radius.load();
    if (radius < 0.0f || *g_now - HitField<float>(combat, LAST_HIT) >= HIT_MEMORY || !Fleeing(combat)) return;
    if (TargetWithin(HitField<void *>(combat, CONTROLLER), radius)) StepUp(combat);
}

// A hit recorded on the target's combat `controller`; a fleeing actor steps a tier up first.
void Hit(void *controller, void *attacker, float damage) {
    void *combat = HitField<void *>(controller, COMBAT);
    if (g_radius.load() >= 0.0f && combat && Fleeing(combat)) StepUp(combat);
    RecordHit(controller, attacker, damage);
}

// Whether every call in `sites` still calls `target`.
template <size_t N>
bool AllCall(RelocAddr<uintptr_t> (&sites)[N], uintptr_t target) {
    for (auto &site : sites)
        if (!CallsTarget(site.GetUIntPtr(), target)) return false;
    return true;
}

// Point every call in `sites` to `hook`.
template <size_t N>
bool CallAll(RelocAddr<uintptr_t> (&sites)[N], uintptr_t hook) {
    bool all = true;
    for (auto &site : sites) all = g_branchTrampoline.Write5Call(site.GetUIntPtr(), hook) && all;
    return all;
}

void SetFleeRules(StaticFunctionTag *, float radius) {
    g_radius.store(radius < 0.0f ? 0.0f : radius);
    _MESSAGE("flee rule: FO3/FNV's, boost radius %.0f", radius);
}

void ForceFlee(StaticFunctionTag *, Actor *actor, TESObjectCELL *cell, TESObjectREFR *to) {
    if (!actor || !HitField<void *>(actor, AI_PROCESS)) return;
    void *table = HitField<void *>(actor, 0);
    if (HitField<ActorTestFn>(table, IN_COMBAT)(actor)) return;
    HitField<InitiateFleeFn>(table, INITIATE_FLEE)(actor, nullptr, false, false, true, cell, to, -1.0f, -1.0f);
}

}  // namespace

bool HookFlee() {
    uintptr_t lookup = LOOKUP_CALL.GetUIntPtr();
    bool found = CallsTarget(lookup, Blended.GetUIntPtr()) && AllCall(UPDATE_CALLS, UpdateRatio.GetUIntPtr()) &&
                 AllCall(HIT_CALLS, RecordHit.GetUIntPtr());
    uintptr_t stub = found ? LoadStub(COMBAT_LOAD, sizeof(COMBAT_LOAD), uintptr_t(FleeLookup)) : 0;
    bool hooked = stub && g_branchTrampoline.Write5Call(lookup, stub) && CallAll(UPDATE_CALLS, uintptr_t(ThreatUpdate)) &&
                  CallAll(HIT_CALLS, uintptr_t(Hit));
    _MESSAGE("flee rule %s", hooked ? "hooked" : found ? "not hooked" : "not hooked (calls not found)");
    return hooked;
}

void RegisterFlee(VirtualMachine *vm) {
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, void, float>("SetFleeRules", COMBAT_SCRIPT, SetFleeRules, vm));
    vm->RegisterFunction(new NativeFunction3<StaticFunctionTag, void, Actor *, TESObjectCELL *, TESObjectREFR *>(
        "ForceFlee", COMBAT_SCRIPT, ForceFlee, vm));
}

}  // namespace condition
