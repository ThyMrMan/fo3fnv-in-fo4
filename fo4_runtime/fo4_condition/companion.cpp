// New Vegas companions' two engine rules (docs/reference/fallout_followers.md#companion-rules).
//
// Fallout4.exe 1.11.240 against FalloutNV.exe. FO3 has neither rule, so both are for companions from New Vegas plugins.
// - Hidden: FNV's detection score (0x8A0D10) is -100 for a teammate while the player sneaks and neither is in combat.
//   FO4's pass over a detector and a target (0xDF21E0) calls its score (0xC98900) at 0xDF2486 only when detection is
//   allowed, on a result already set to "not detected". The call is redirected: for a hidden companion it is left out.
// - Stronger: FNV multiplies a teammate's weapon damage (0x644CE0), DR and DT (0x9B5A30) by 1 + 0.05 x the player's
//   Charisma; damage.cpp applies it.
#include "condition.h"

#include "f4se/GameReferences.h"
#include "f4se_common/BranchTrampoline.h"

#include <algorithm>

namespace condition {

namespace {

using ScoreFn = void (*)(Actor *detector, Actor *target, void *result);
// Papyrus's own Actor.IsInCombat and Actor.IsSneaking (they read only the actor).
using ActorTestFn = bool (*)(VirtualMachine *, UInt32 stack, Actor *);
RelocAddr<ScoreFn> DetectionScore(0xC98900);
RelocAddr<ActorTestFn> IsInCombat(0x1107A60), IsSneaking(0x1107B20);
RelocAddr<uintptr_t> SCORE_CALL(0xDF2486);
const UInt32 CHARISMA = 0x2C5;  // Fallout4.esm's actor value
const float CHARISMA_SHARE = 0.05f, MIN_SPECIAL = 1.0f, MAX_SPECIAL = 10.0f;

// Whether FNV hides `target` from everyone now.
bool Hidden(Actor *target) {
    Actor *player = *g_player;
    return Teammate(target) && player && IsSneaking(nullptr, 0, player) && !IsInCombat(nullptr, 0, player) &&
           !IsInCombat(nullptr, 0, target) && NewVegas(target);
}

// FO4's detection score of `target` to `detector` into `result`, left at "not detected" for a hidden companion.
void Score(Actor *detector, Actor *target, void *result) {
    if (!Hidden(target)) DetectionScore(detector, target, result);
}

}  // namespace

float CompanionBonus(TESObjectREFR *ref) {
    auto *actor = ref && ref->formType == Actor::kTypeID ? static_cast<Actor *>(ref) : nullptr;
    if (!Teammate(actor) || !*g_player || !NewVegas(actor)) return 1.0f;
    TESForm *form = LookupFormByID(CHARISMA);
    if (!form || form->formType != ActorValueInfo::kTypeID) return 1.0f;
    float charisma = (*g_player)->actorValueOwner.GetValue(static_cast<ActorValueInfo *>(form));
    return 1.0f + CHARISMA_SHARE * std::min(std::max(charisma, MIN_SPECIAL), MAX_SPECIAL);
}

bool HookCompanionHiding() {
    uintptr_t site = SCORE_CALL.GetUIntPtr();
    bool found = CallsTarget(site, DetectionScore.GetUIntPtr());
    bool hooked = found && g_branchTrampoline.Write5Call(site, uintptr_t(Score));
    _MESSAGE("companions hidden while sneaking: %s",
             hooked ? "hooked" : found ? "not hooked" : "not hooked (call not found)");
    return hooked;
}

}  // namespace condition
