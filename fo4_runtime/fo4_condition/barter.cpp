// F3NV: FNV barter rules on Fallout 4:
// - Currency exemption (docs/reference/fallout_barter.md, issue #22): CHIP and CMNY skip the Barter skill price factor.
// - Weekday vendor restock (docs/reference/fallout_vendors.md#restock, issue #53): FO3/FNV vendors restock on fixed
//   weekdays Sunday (0) and Wednesday (3) (iMerchantRespawnDay1/2) rather than FO4's 2-day rolling interval.
// - SetMerchantContainer (docs/fork/fo4_pipeline.md#merchant-chests, issue #914): a script gives a vendor another chest.
//   FO3/FNV keep the chest on the vendor's reference. Fallout 4 keeps it on the vendor faction, which every converted
//   vendor base has its own of, and never changes or saves it: the chests scripts gave are in our co-save.
//
// Fallout4.exe 1.11.240:
// - 0x34C7ED calls ApplyBarterAndCondition (0x6CEB20); stub passes r14 (TESBoundObject *item) in r8.
// - 0x2EBB58 (the sole caller of TESFaction::CheckVendorReset 0x6470E0) checks vendor restock when barter opens.
#include "condition.h"

#include "f4se/GameForms.h"
#include "f4se/GameObjects.h"
#include "f4se/GameReferences.h"
#include "f4se/PapyrusArgs.h"
#include "f4se/PapyrusNativeFunctions.h"
#include "f4se/PluginAPI.h"
#include "f4se_common/BranchTrampoline.h"

#include <algorithm>
#include <cstring>
#include <mutex>
#include <unordered_map>
#include <vector>

namespace condition {

namespace {

using BarterValueFn = float (*)(float baseValue, float health);
using VendorResetFn = UInt8 (*)(TESForm *faction);
using DaysPassedFn = SInt32 (*)(void *calendar);
using HasRespawnsFn = UInt8 (*)(TESObjectREFR *container);
using AddChangeFn = void (*)(TESForm *form, UInt32 flags);
using ResetInvFn = void (*)(TESObjectREFR *container, bool leveledOnly);

RelocAddr<BarterValueFn> BarterValue(0x6CEB20);
RelocAddr<uintptr_t> BARTER_VALUE_CALL(0x34C7ED);
RelocAddr<VendorResetFn> CheckVendorReset(0x6470E0);
RelocAddr<uintptr_t> VENDOR_RESET_CALL(0x2EBB58);
RelocAddr<DaysPassedFn> GetDaysPassed(0xC1F680);
RelocAddr<HasRespawnsFn> HasRespawnsFlag(0x516CA0);
RelocPtr<UInt8 *> g_calendar(0x30E8B28);

// Stub load: `mov r8, r14` (TESBoundObject *item saved in r14 at 0x34C7B2).
const UInt8 ITEM_ARG[] = {0x4D, 0x89, 0xF0};

const char *CHIP_KEYWORD = "F3NV_CasinoChip";
const char *MONEY_KEYWORD = "F3NV_CaravanMoney";
const char *EXTENDER_SCRIPT = "F3NV_Extender";
const size_t BASE_FACTIONS = 0x50;  // TESActorBaseData: tArray<FactionRank>.
const size_t FACT_FLAGS = 0x58, FACT_CONTAINER = 0xD0, FACT_LAST_RESET = 0xD8;
const UInt32 FACT_VENDOR = 0x4000;
const size_t ADD_CHANGE_SLOT = 0x68 / sizeof(void *), RESET_INV_SLOT = 0x588 / sizeof(void *);
const UInt32 CHANGE_VENDOR_RESET = 0x40000000;
const int RESTOCK_DAY_1 = 0, RESTOCK_DAY_2 = 3;  // Sunday, Wednesday (iMerchantRespawnDay1/2).

struct FactionRank {
    TESForm *faction;
    UInt64 rank;
};

std::mutex g_chestLock;
// The chests scripts gave each vendor faction, by FormID: the plugin's own first (0 when it has none), the one in use last.
std::unordered_map<UInt32, std::vector<UInt32>> g_chests;

TESObjectREFR *&ChestOf(TESForm *faction) {
    return *reinterpret_cast<TESObjectREFR **>(reinterpret_cast<UInt8 *>(faction) + FACT_CONTAINER);
}

TESObjectREFR *ChestByID(UInt32 id) {
    TESForm *form = id ? LookupFormByID(id) : nullptr;
    return form && form->formType == kFormType_REFR ? static_cast<TESObjectREFR *>(form) : nullptr;
}

// `vendor`'s converted vendor faction, from its base.
TESForm *VendorFactionOf(Actor *vendor) {
    TESForm *base = vendor ? vendor->baseForm : nullptr;
    if (!base || base->formType != kFormType_NPC_) return nullptr;
    auto *data = reinterpret_cast<UInt8 *>(&static_cast<TESNPC *>(base)->actorData);
    const auto &ranks = *reinterpret_cast<tArray<FactionRank> *>(data + BASE_FACTIONS);
    for (UInt32 i = 0; i < ranks.count; ++i) {
        TESForm *faction = ranks.entries[i].faction;
        if (!faction || !ConvertedPlugin(faction)) continue;
        if (*reinterpret_cast<UInt32 *>(reinterpret_cast<UInt8 *>(faction) + FACT_FLAGS) & FACT_VENDOR) return faction;
    }
    return nullptr;
}

void GiveChest(TESForm *faction, TESObjectREFR *chest) {
    std::lock_guard<std::mutex> hold(g_chestLock);
    auto &chests = g_chests[faction->formID];
    if (chests.empty()) chests.push_back(ChestOf(faction) ? ChestOf(faction)->formID : 0);
    chests.erase(std::remove(chests.begin() + 1, chests.end(), chest->formID), chests.end());
    chests.push_back(chest->formID);
    ChestOf(faction) = chest;
}

void SetMerchantChest(StaticFunctionTag *, Actor *vendor, TESObjectREFR *chest) {
    TESForm *faction = VendorFactionOf(vendor);
    if (faction && chest) GiveChest(faction, chest);
}

// Every chest `faction` has sold from.
std::vector<TESObjectREFR *> ChestsUsed(TESForm *faction) {
    std::lock_guard<std::mutex> hold(g_chestLock);
    std::vector<TESObjectREFR *> out;
    auto add = [&](TESObjectREFR *chest) {
        if (chest && std::find(out.begin(), out.end(), chest) == out.end()) out.push_back(chest);
    };
    add(ChestOf(faction));
    auto given = g_chests.find(faction->formID);
    if (given != g_chests.end())
        for (UInt32 id : given->second) add(ChestByID(id));
    return out;
}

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

// Current weekday (0 = Sunday .. 6 = Saturday) from FO4's Calendar globals (Sakamoto's formula).
int CurrentWeekday(UInt8 *cal) {
    auto *gYear = *reinterpret_cast<TESGlobal **>(cal + 0x08);
    auto *gMonth = *reinterpret_cast<TESGlobal **>(cal + 0x10);
    auto *gDay = *reinterpret_cast<TESGlobal **>(cal + 0x18);
    if (!gYear || !gMonth || !gDay) return -1;
    int y = static_cast<int>(gYear->value);
    int m = static_cast<int>(gMonth->value) + 1;  // Calendar::Months is 0-based (kJanuary = 0).
    int d = static_cast<int>(gDay->value);
    if (m < 1 || m > 12 || d < 1 || d > 31) return -1;
    static const int t[12] = {0, 3, 2, 5, 0, 3, 5, 1, 4, 6, 2, 4};
    if (m < 3) y -= 1;
    return (y + y / 4 - y / 100 + y / 400 + t[m - 1] + d) % 7;
}

// Whether a converted vendor faction should restock today: first open, or any Sunday/Wednesday passed since lastDay.
bool ShouldRestock(SInt32 lastDay, SInt32 today, int weekdayToday) {
    if (lastDay < 0 || today < lastDay) return true;
    SInt32 span = today - lastDay;
    if (span == 0) return false;
    if (span >= 4 || weekdayToday < 0) return true;
    for (SInt32 back = 0; back < span; ++back) {
        int wd = ((weekdayToday - back) % 7 + 7) % 7;
        if (wd == RESTOCK_DAY_1 || wd == RESTOCK_DAY_2) return true;
    }
    return false;
}

UInt8 WeekdayVendorReset(TESForm *faction) {
    if (!faction || !ConvertedPlugin(faction)) return CheckVendorReset(faction);
    UInt8 *cal = *g_calendar;
    if (!cal) return CheckVendorReset(faction);
    SInt32 today = GetDaysPassed(cal);
    int wd = CurrentWeekday(cal);
    auto *lastDayPtr = reinterpret_cast<SInt32 *>(reinterpret_cast<UInt8 *>(faction) + FACT_LAST_RESET);
    if (!ShouldRestock(*lastDayPtr, today, wd)) return 0;
    *lastDayPtr = today;
    (*reinterpret_cast<AddChangeFn **>(faction))[ADD_CHANGE_SLOT](faction, CHANGE_VENDOR_RESET);
    for (TESObjectREFR *chest : ChestsUsed(faction)) {
        bool respawns = HasRespawnsFlag(chest) != 0;
        (*reinterpret_cast<ResetInvFn **>(chest))[RESET_INV_SLOT](chest, !respawns);
    }
    return 1;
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

bool HookVendorRestock() {
    uintptr_t site = VENDOR_RESET_CALL.GetUIntPtr();
    bool found = CallsTarget(site, CheckVendorReset.GetUIntPtr());
    bool hooked = found && g_branchTrampoline.Write5Call(site, uintptr_t(WeekdayVendorReset));
    _MESSAGE("vendor weekday restock %s", hooked ? "hooked" : found ? "not hooked" : "not hooked (call not found)");
    return hooked;
}

// ---- Co-save (through auxvar.cpp's callbacks) ----

void RevertMerchantChests() {
    std::lock_guard<std::mutex> hold(g_chestLock);
    for (const auto &vendor : g_chests)
        if (TESForm *faction = LookupFormByID(vendor.first)) ChestOf(faction) = ChestByID(vendor.second.front());
    g_chests.clear();
}

void SaveMerchantChests(const F4SESerializationInterface *ser, UInt32 chunk, UInt32 version) {
    std::lock_guard<std::mutex> hold(g_chestLock);
    if (g_chests.empty() || !ser->OpenRecord(chunk, version)) return;
    for (const auto &vendor : g_chests)
        for (size_t i = 1; i < vendor.second.size(); ++i) {
            UInt32 pair[] = {vendor.first, vendor.second[i]};
            ser->WriteRecordData(pair, sizeof(pair));
        }
}

void LoadMerchantChests(const F4SESerializationInterface *ser, UInt32 length) {
    UInt32 pair[2] = {}, faction = 0, chest = 0;
    for (; length >= sizeof(pair) && ser->ReadRecordData(pair, sizeof(pair)) == sizeof(pair); length -= sizeof(pair)) {
        if (!ser->ResolveFormId(pair[0], &faction) || !ser->ResolveFormId(pair[1], &chest)) continue;
        TESForm *vendor = LookupFormByID(faction);
        TESObjectREFR *given = ChestByID(chest);
        if (vendor && vendor->formType == kFormType_FACT && given) GiveChest(vendor, given);
    }
}

void RegisterBarter(VirtualMachine *vm) {
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, void, Actor *, TESObjectREFR *>(
        "SetMerchantChest", EXTENDER_SCRIPT, SetMerchantChest, vm));
}

}  // namespace condition
