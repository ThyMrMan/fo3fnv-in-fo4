// F3NV: FNV casino chips and Caravan money skip the Barter skill price factor (docs/reference/fallout_barter.md,
// issue #22).
//
// FalloutNV.exe (0x72ED00, bartermenu.cpp:1742, 1761) keeps the skill factor at 1.0 when buying or selling a CHIP
// (0x6C) or CMNY (0x74) item. Our converter writes every CHIP and CMNY as a MISC carrying the keyword F3NV_CasinoChip
// or F3NV_CaravanMoney (fo4_import/spike/items.py).
//
// Fallout4.exe 1.11.240. An item's barter value (0x34C790: TESBoundObject *item in rcx, saved in r14 at 0x34C7B2)
// computes base value (0x321B90) and calls ApplyBarterAndCondition (0x6CEB20: float baseValue in xmm0, float health
// in xmm1) at 0x34C7ED. That call goes through a stub adding r14 in r8: for a MISC carrying either currency keyword,
// baseValue is returned directly so buying and selling trade at 1.0x base value regardless of Barter skill.
#include "condition.h"

#include "f4se/GameForms.h"
#include "f4se/GameObjects.h"
#include "f4se_common/BranchTrampoline.h"

#include <cstring>

namespace condition {

namespace {

using BarterValueFn = float (*)(float baseValue, float health);
RelocAddr<BarterValueFn> BarterValue(0x6CEB20);
RelocAddr<uintptr_t> BARTER_VALUE_CALL(0x34C7ED);
// Stub load: `mov r8, r14` (TESBoundObject *item saved in r14 at 0x34C7B2).
const UInt8 ITEM_ARG[] = {0x4D, 0x89, 0xF0};

const char *CHIP_KEYWORD = "F3NV_CasinoChip";
const char *MONEY_KEYWORD = "F3NV_CaravanMoney";

// Whether `item` is a converted FNV casino chip or Caravan money MISC record.
bool IsCurrency(const TESForm *item) {
    if (!item || item->formType != kFormType_MISC) return false;
    const auto &list = static_cast<const TESObjectMISC *>(item)->keywordForm;
    for (UInt32 i = 0; list.keywords && i < list.numKeywords; ++i) {
        const BGSKeyword *kw = list.keywords[i];
        const char *name = kw ? kw->keyword.c_str() : nullptr;
        if (name && (!std::strcmp(name, CHIP_KEYWORD) || !std::strcmp(name, MONEY_KEYWORD))) return true;
    }
    return false;
}

// FO4's barter-and-condition price call: currency trades at 1.0x base value; everything else uses FO4's call.
float CurrencyBarterPrice(float baseValue, float health, TESForm *item) {
    return IsCurrency(item) ? baseValue : BarterValue(baseValue, health);
}

}  // namespace

bool HookCurrencyBarter() {
    uintptr_t site = BARTER_VALUE_CALL.GetUIntPtr();
    bool found = CallsTarget(site, BarterValue.GetUIntPtr());
    uintptr_t stub = found ? LoadStub(ITEM_ARG, sizeof(ITEM_ARG), uintptr_t(CurrencyBarterPrice)) : 0;
    bool hooked = stub && g_branchTrampoline.Write5Call(site, stub);
    _MESSAGE("currency barter exemption %s", hooked ? "hooked" : found ? "not hooked" : "not hooked (call not found)");
    return hooked;
}

}  // namespace condition
