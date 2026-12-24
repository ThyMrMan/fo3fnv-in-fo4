// F3NV: FO3/FNV per-actor ACBS No Knockdowns (bit 26) on Fallout 4 (issue #54; docs/reference/fallout_hit_reactions.md).
//
// Fallout4.exe 1.11.240. FO4 stores No Knockdowns only on RACE (+0x1A0 bit 22), checked by CanBeKnockedDown
// (0xC73EC0, 5 callers). The converter stamps keyword FNV_NoKnockdowns on any NPC or creature whose ACBS sets bit 26;
// redirecting all 5 callers returns 0 for actors carrying that keyword.
#include "condition.h"

#include "f4se/GameObjects.h"
#include "f4se/GameReferences.h"
#include "f4se_common/BranchTrampoline.h"

#include <cstring>

namespace condition {

namespace {

using CanKnockFn = UInt32 (*)(Actor *, char);
RelocAddr<CanKnockFn> CanBeKnockedDown(0xC73EC0);
RelocAddr<uintptr_t> KNOCKDOWN_CALLS[] = {0xB92B7C, 0xC4DB65, 0xD46AE6, 0xE014D5, 0xE0168F};
const char *NO_KNOCKDOWNS_KEYWORD = "FNV_NoKnockdowns";

bool HasNoKnockdowns(Actor *actor) {
    if (!actor || !actor->baseForm || actor->baseForm->formType != TESNPC::kTypeID) return false;
    auto *base = static_cast<TESNPC *>(actor->baseForm);
    BGSKeywordForm &list = base->keywords;
    for (UInt32 i = 0; list.keywords && i < list.numKeywords; ++i) {
        const BGSKeyword *kw = list.keywords[i];
        const char *name = kw ? kw->keyword.c_str() : nullptr;
        if (name && std::strcmp(name, NO_KNOCKDOWNS_KEYWORD) == 0) return true;
    }
    return false;
}

UInt32 CanBeKnockedDownHook(Actor *actor, char allowDead) {
    if (HasNoKnockdowns(actor)) return 0;
    return CanBeKnockedDown(actor, allowDead);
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

}  // namespace condition
