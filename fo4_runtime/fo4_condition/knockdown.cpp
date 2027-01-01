// F3NV: FO3/FNV per-actor ACBS No Knockdowns and Not Pushable (bits 26, 27) on Fallout 4, and the push of a hit
// (issues #54, #929; docs/reference/fallout_hit_reactions.md#hit-push).
//
// Fallout4.exe 1.11.240. FO4 stores No Knockdowns only on RACE (+0x1A0 bit 22), checked by CanBeKnockedDown
// (0xC73EC0, 5 callers). The converter stamps keyword FNV_NoKnockdowns on any NPC or creature whose ACBS sets bit 26;
// redirecting all 5 callers returns 0 for actors carrying that keyword.
//
// A hit pushes its victim back (0xCD4234) by 0x6CBF80, its one caller: (fKnockbackAgilBase + fKnockbackAgilMult x 50) x
// (fKnockbackDamageBase + fKnockbackDamageMult x damage). The source games have 10 x the victim's Agility for the 50, and
// no push for an actor marked Not Pushable, a race's flag here. An actor with no Agility of its own keeps the 50.
#include "condition.h"

#include "f4se/GameObjects.h"
#include "f4se/GameReferences.h"
#include "f4se_common/BranchTrampoline.h"

#include <algorithm>
#include <cstddef>

namespace condition {

namespace {

using CanKnockFn = UInt32 (*)(Actor *, char);
RelocAddr<CanKnockFn> CanBeKnockedDown(0xC73EC0);
RelocAddr<uintptr_t> KNOCKDOWN_CALLS[] = {0xB92B7C, 0xC4DB65, 0xD46AE6, 0xE014D5, 0xE0168F};
using HitPushFn = float (*)(ActorValueOwner *, int);
RelocAddr<HitPushFn> HitPush(0x6CBF80);
RelocAddr<uintptr_t> HIT_PUSH_CALL(0xCD4421);
const UInt32 AV_AGILITY = 0x2C7;
// fKnockbackAgilMult x 10, which no plugin sets; and the share of a push the program's 50 leaves.
const float AGILITY_STEP = 0.08f, ASSUMED_SHARE = 1.0f - 5.0f * AGILITY_STEP;

bool IsMarked(Actor *actor, const char *keyword) {
    if (!actor || !actor->baseForm || actor->baseForm->formType != TESNPC::kTypeID) return false;
    return KeywordNamed(&static_cast<TESNPC *>(actor->baseForm)->keywords, keyword) != nullptr;
}

UInt32 CanBeKnockedDownHook(Actor *actor, char allowDead) {
    if (IsMarked(actor, "FNV_NoKnockdowns")) return 0;
    return CanBeKnockedDown(actor, allowDead);
}

float HitPushHook(ActorValueOwner *values, int damage) {
    auto *victim = reinterpret_cast<Actor *>(reinterpret_cast<char *>(values) - offsetof(Actor, actorValueOwner));
    if (IsMarked(victim, "FNV_NotPushable")) return 0.0f;
    float push = HitPush(values, damage);
    auto *av = static_cast<ActorValueInfo *>(LookupFormByID(AV_AGILITY));
    float agility = av ? values->GetValue(av) : 0.0f;
    return agility > 0.0f ? push * std::max(0.0f, 1.0f - AGILITY_STEP * agility) / ASSUMED_SHARE : push;
}

}  // namespace

bool HookKnockdowns() {
    bool all = true;
    for (auto &call : KNOCKDOWN_CALLS) {
        uintptr_t site = call.GetUIntPtr();
        bool ok = CallsTarget(site, CanBeKnockedDown.GetUIntPtr()) &&
                  g_branchTrampoline.Write5Call(site, uintptr_t(CanBeKnockedDownHook));
        all = all && ok;
    }
    _MESSAGE("no-knockdowns actor flag %s", all ? "hooked" : "not hooked");
    return all;
}

bool HookHitPush() {
    uintptr_t site = HIT_PUSH_CALL.GetUIntPtr();
    bool hooked = CallsTarget(site, HitPush.GetUIntPtr()) &&
                  g_branchTrampoline.Write5Call(site, uintptr_t(HitPushHook));
    _MESSAGE("push of a hit %s", hooked ? "hooked" : "not hooked");
    return hooked;
}

}  // namespace condition
