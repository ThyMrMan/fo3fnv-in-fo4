// F3NV: FNV Pack Rat (entry 55) and Heavyweight (entry 73) player inventory item weight modifiers (issue #40).
//
// Fallout4.exe 1.11.240. FO4 entry point 31 (Mod Secondary Value Weight) applies only to active magic effects
// (0xB7E0D7), and entry point 32 (Mod Armor Weight) applies only to worn armor (0xC79383, 0xCB29EB). Neither can
// scale general light items (Pack Rat: weight <= 2 -> x0.5) or heavy weapons (Heavyweight: WEAP weight >= 10 -> x0.5).
//
// PlayerCharacter's vtable slot 0x79 (0x256CD00, Actor::AdjustItemWeight 0xC792C0) adjusts every inventory item's
// weight for carry weight and UI menus. Patching that slot applies active weight rules registered by perk abilities
// (F3NV_WeightMod via F3NV_Combat.SetWeightRule / ClearWeightRule) and invalidates cachedWeight (+0x70).
// A quest item weighs nothing, as in FO3/FNV (quest_items.cpp).
#include "condition.h"

#include "f4se/GameForms.h"
#include "f4se/GameReferences.h"
#include "f4se/PapyrusArgs.h"
#include "f4se/PapyrusNativeFunctions.h"
#include "f4se_common/SafeWrite.h"

#include <mutex>
#include <unordered_map>

namespace condition {

namespace {

using AdjustWeightFn = float (*)(Actor *, TESForm *, void *, float, UInt8 *);
using InvWeightFn = float (*)(TESObjectREFR *);
RelocAddr<uintptr_t> PLAYER_ADJUST_WEIGHT_SLOT(0x256CD00);
RelocAddr<AdjustWeightFn> AdjustWeightOrig(0xC792C0);
RelocAddr<InvWeightFn> GetInventoryWeight(0x507DA0);
const char *COMBAT_SCRIPT = "F3NV_Combat";
const size_t INV_LIST_OFFSET = 0xF8, INV_CACHED_WEIGHT = 0x70;

struct WeightRule {
    float minWeight;
    float maxWeight;
    float mult;
    bool weaponsOnly;
};

std::mutex g_weightLock;
std::unordered_map<UInt32, WeightRule> g_weightRules;

float AdjustPlayerItemWeight(Actor *actor, TESForm *item, void *stack, float weight, UInt8 *allInStack) {
    float w = AdjustWeightOrig(actor, item, stack, weight, allInStack);
    if (w <= 0.0f || !item) return w;
    if (IsQuestItem(item)) {
        if (allInStack) *allInStack = 1;
        return 0.0f;
    }
    bool scaled = false;
    {
        std::lock_guard<std::mutex> hold(g_weightLock);
        for (const auto &kv : g_weightRules) {
            const WeightRule &r = kv.second;
            if (r.weaponsOnly && item->formType != kFormType_WEAP) continue;
            if (r.minWeight > 0.0f && w < r.minWeight) continue;
            if (r.maxWeight > 0.0f && w > r.maxWeight) continue;
            w *= r.mult;
            scaled = true;
        }
    }
    if (scaled && allInStack) *allInStack = 1;
    return w;
}

void SetWeightRule(StaticFunctionTag *, TESForm *key, float minWeight, float maxWeight, float mult, bool weaponsOnly) {
    if (!key) return;
    {
        std::lock_guard<std::mutex> hold(g_weightLock);
        g_weightRules[key->formID] = {minWeight, maxWeight, mult, weaponsOnly};
    }
    RefreshPlayerWeight();
}

void ClearWeightRule(StaticFunctionTag *, TESForm *key) {
    if (!key) return;
    {
        std::lock_guard<std::mutex> hold(g_weightLock);
        g_weightRules.erase(key->formID);
    }
    RefreshPlayerWeight();
}

}  // namespace

void RefreshPlayerWeight() {
    Actor *player = *g_player;
    if (!player) return;
    auto *inv = *reinterpret_cast<UInt8 **>(reinterpret_cast<UInt8 *>(player) + INV_LIST_OFFSET);
    if (inv) *reinterpret_cast<float *>(inv + INV_CACHED_WEIGHT) = -1.0f;
    GetInventoryWeight(player);
}

bool HookItemWeight() {
    uintptr_t slot = PLAYER_ADJUST_WEIGHT_SLOT.GetUIntPtr();
    bool found = *reinterpret_cast<uintptr_t *>(slot) == AdjustWeightOrig.GetUIntPtr();
    if (found) SafeWrite64(slot, uintptr_t(AdjustPlayerItemWeight));
    _MESSAGE("perk item weight rules %s", found ? "hooked" : "not hooked (slot not found)");
    return found;
}

void RegisterWeight(VirtualMachine *vm) {
    vm->RegisterFunction(new NativeFunction5<StaticFunctionTag, void, TESForm *, float, float, float, bool>(
        "SetWeightRule", COMBAT_SCRIPT, SetWeightRule, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, void, TESForm *>(
        "ClearWeightRule", COMBAT_SCRIPT, ClearWeightRule, vm));
}

}  // namespace condition
