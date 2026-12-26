// F3NV: FO3/FNV's quest items (issue #314; docs/fork/fo4_pipeline.md#quest-items).
//
// FO3 and FNV mark an item itself (record flag 0x400): the player cannot drop, sell or store it, it weighs nothing and
// RemoveAllItems leaves it with the player. Fallout4.exe 1.11.240 has the same rules for a quest object, an item a
// quest alias holds, and asks BGSInventoryItem::IsQuestObject (0x34A020). The converter writes FNV's flag on our item
// records, which the game loads into TESForm::flags and never reads for an item, and four of that test's calls are
// redirected here so a flagged item answers yes too:
//   0x347F28  the Pip-Boy: dropping, and its sorting (quest items first)
//   0xA4F2C1  the barter menu's list of the player's items
//   0x103E211 the container menu, putting an item in ("You cannot remove Quest Items from your inventory")
//   0x505F44  RemoveAllItems on the player, into a container
// RemoveAllItems with no container (0x505E40) asks nothing: it clears the whole inventory (0x34DB50). That call, 0x505EBA,
// is redirected too, and a player holding a flagged item loses the rest item by item instead.
// The test's other calls are left alone. One of them (0x34D87A) keeps a used chem in the inventory, while FNV uses up a quest
// chem like any other. No item weighs anything for the player while flagged (weight.cpp).
//
// The game's save drops the flag (its mask for an item's flags, 0x10860, lacks it), so what SetQuestObject changed is in
// our co-save.
#include "condition.h"

#include "f4se/GameForms.h"
#include "f4se/GameFormComponents.h"
#include "f4se/GameReferences.h"
#include "f4se/PapyrusArgs.h"
#include "f4se/PapyrusNativeFunctions.h"
#include "f4se/PluginAPI.h"
#include "f4se_common/BranchTrampoline.h"

#include <mutex>
#include <unordered_map>
#include <vector>

namespace condition {

namespace {

const char *EXTENDER_SCRIPT = "F3NV_Extender";

using IsQuestObjectFn = bool (*)(BGSInventoryItem *, UInt32);
RelocAddr<IsQuestObjectFn> IsQuestObject(0x34A020);
RelocAddr<uintptr_t> QUEST_OBJECT_CALLS[] = {0x347F28, 0xA4F2C1, 0x103E211, 0x505F44};
const UInt32 QUEST_ITEM = 0x400;

using ClearInventoryFn = void (*)(BGSInventoryList *);
RelocAddr<ClearInventoryFn> ClearInventory(0x34DB50);
RelocAddr<uintptr_t> CLEAR_INVENTORY_CALL(0x505EBA);

// What TESObjectREFR::RemoveItem takes, as RemoveAllItems (0x505E40) fills it: every stack of `item`, to nobody.
struct RemoveItemData {
    UInt32 stackFlags = 0x80000000;  // 00 - a BSTSmallArray<UInt32, 4> of stack numbers, empty and inline
    UInt32 pad04 = 0;
    UInt64 stacks[2] = {};       // 08
    UInt32 stackCount = 0;       // 18
    UInt32 pad1C = 0;
    TESForm *item = nullptr;     // 20
    SInt32 count = 0x7FFFFFFF;   // 28
    UInt32 reason = 0;           // 2C
    TESObjectREFR *to = nullptr; // 30
    void *dropAt = nullptr;      // 38
    void *dropTurned = nullptr;  // 40
};
STATIC_ASSERT(sizeof(RemoveItemData) == 0x48);
// Frees that array when it no longer is inline.
RelocAddr<void (*)(RemoveItemData *)> FreeStacks(0x165A840);

using PlayableFn = bool (*)(const TESForm *, const void *instance);
using RemoveItemFn = UInt32 *(*)(TESObjectREFR *, UInt32 *handleOut, RemoveItemData *);
const size_t PLAYABLE_SLOT = 0xE8, REMOVE_ITEM_SLOT = 0x368;

std::mutex g_questLock;
// Items SetQuestItem was called on in this game, by FormID: the state each had when the plugins loaded.
std::unordered_map<UInt32, bool> g_authored;

bool Flagged(const TESForm *form) {
    return form->flags & QUEST_ITEM;
}

void Flag(TESForm *form, bool quest) {
    form->flags = quest ? form->flags | QUEST_ITEM : form->flags & ~QUEST_ITEM;
}

bool QuestObject(BGSInventoryItem *item, UInt32 stack) {
    return IsQuestObject(item, stack) || IsQuestItem(item->form);
}

template <typename Fn>
Fn VirtualAt(const void *object, size_t offset) {
    return *reinterpret_cast<Fn *>(*static_cast<const uintptr_t *>(object) + offset);
}

bool HoldsQuestItem(BGSInventoryList *list) {
    bool held = false;
    list->inventoryLock.LockForRead();
    for (UInt32 i = 0; i < list->items.count && !held; ++i) held = IsQuestItem(list->items.entries[i].form);
    list->inventoryLock.UnlockRead();
    return held;
}

// The forms in `list` that RemoveAllItems takes from the player: not a quest item, nor, as in FO3/FNV, one that is not
// playable.
std::vector<TESForm *> TakenForms(BGSInventoryList *list) {
    std::vector<TESForm *> taken;
    list->inventoryLock.LockForRead();
    for (UInt32 i = 0; i < list->items.count; ++i) {
        TESForm *form = list->items.entries[i].form;
        if (form && !IsQuestItem(form) && VirtualAt<PlayableFn>(form, PLAYABLE_SLOT)(form, nullptr)) taken.push_back(form);
    }
    list->inventoryLock.UnlockRead();
    return taken;
}

// RemoveAllItems with no container: a player holding a quest item loses the rest item by item.
void ClearButQuestItems(BGSInventoryList *list) {
    TESObjectREFR *player = *g_player;
    if (!player || list != player->inventoryList || !HoldsQuestItem(list)) return ClearInventory(list);
    for (TESForm *form : TakenForms(list)) {
        RemoveItemData data;
        UInt32 handle = 0;
        data.item = form;
        VirtualAt<RemoveItemFn>(player, REMOVE_ITEM_SLOT)(player, &handle, &data);
        FreeStacks(&data);
    }
}

// `form`, or its base when it is a reference.
TESForm *BaseOf(TESForm *form) {
    bool placed = form && (form->formType == kFormType_REFR || form->formType == kFormType_ACHR);
    return placed ? static_cast<TESObjectREFR *>(form)->baseForm : form;
}

void Change(TESForm *form, bool quest) {
    std::lock_guard<std::mutex> hold(g_questLock);
    g_authored.emplace(form->formID, Flagged(form));
    Flag(form, quest);
}

// ---- Natives ----

bool GetQuestItem(StaticFunctionTag *, TESForm *form) {
    return IsQuestItem(BaseOf(form));
}

bool SetQuestItem(StaticFunctionTag *, TESForm *form, bool quest) {
    TESForm *base = BaseOf(form);
    if (!IsItem(base)) return false;
    bool same = Flagged(base) == quest;
    Change(base, quest);
    if (!same) RefreshPlayerWeight();
    return true;
}

// Release `form`, whose release a save made before SetQuestItem shows ran; not one SetQuestItem was called on, whose
// state the co-save has.
bool ReleaseQuestItem(StaticFunctionTag *, TESForm *form) {
    if (!IsQuestItem(form)) return false;
    {
        std::lock_guard<std::mutex> hold(g_questLock);
        if (g_authored.count(form->formID)) return false;
    }
    Change(form, false);
    _MESSAGE("quest items: %08X released, as this save's quests already had", form->formID);
    RefreshPlayerWeight();
    return true;
}

// The quest items the player holds; empty for anyone else, whose quest items move like any other.
VMArray<TESForm *> QuestItems(StaticFunctionTag *, TESObjectREFR *holder) {
    VMArray<TESForm *> out;
    BGSInventoryList *list = holder && holder == *g_player ? holder->inventoryList : nullptr;
    if (!list) return out;
    list->inventoryLock.LockForRead();
    for (UInt32 i = 0; i < list->items.count; ++i)
        if (IsQuestItem(list->items.entries[i].form)) out.Push(&list->items.entries[i].form);
    list->inventoryLock.UnlockRead();
    return out;
}

}  // namespace

bool IsItem(const TESForm *form) {
    if (!form) return false;
    switch (form->formType) {
        case kFormType_ARMO:
        case kFormType_BOOK:
        case kFormType_MISC:
        case kFormType_WEAP:
        case kFormType_AMMO:
        case kFormType_KEYM:
        case kFormType_ALCH:
        case kFormType_NOTE: return true;
        default: return false;
    }
}

bool IsQuestItem(const TESForm *form) {
    return IsItem(form) && Flagged(form);
}

bool HookQuestItems() {
    size_t hooked = 0;
    for (auto &call : QUEST_OBJECT_CALLS) {
        uintptr_t site = call.GetUIntPtr();
        hooked += CallsTarget(site, IsQuestObject.GetUIntPtr()) && g_branchTrampoline.Write5Call(site, uintptr_t(QuestObject));
    }
    uintptr_t clear = CLEAR_INVENTORY_CALL.GetUIntPtr();
    hooked += CallsTarget(clear, ClearInventory.GetUIntPtr()) &&
              g_branchTrampoline.Write5Call(clear, uintptr_t(ClearButQuestItems));
    const size_t count = sizeof(QUEST_OBJECT_CALLS) / sizeof(QUEST_OBJECT_CALLS[0]) + 1;
    _MESSAGE("quest items: %u of %u calls hooked", static_cast<UInt32>(hooked), static_cast<UInt32>(count));
    return hooked == count;
}

// ---- Co-save (through auxvar.cpp's callbacks) ----

void RevertQuestItems() {
    std::lock_guard<std::mutex> hold(g_questLock);
    for (const auto &item : g_authored)
        if (TESForm *form = LookupFormByID(item.first)) Flag(form, item.second);
    g_authored.clear();
}

void SaveQuestItems(const F4SESerializationInterface *ser, UInt32 chunk, UInt32 version) {
    std::lock_guard<std::mutex> hold(g_questLock);
    if (g_authored.empty() || !ser->OpenRecord(chunk, version)) return;
    UInt32 count = static_cast<UInt32>(g_authored.size());
    ser->WriteRecordData(&count, sizeof(count));
    for (const auto &item : g_authored) {
        TESForm *form = LookupFormByID(item.first);
        UInt8 quest = form && Flagged(form);
        ser->WriteRecordData(&item.first, sizeof(item.first));
        ser->WriteRecordData(&quest, sizeof(quest));
    }
}

void LoadQuestItems(const F4SESerializationInterface *ser) {
    UInt32 count = 0;
    if (ser->ReadRecordData(&count, sizeof(count)) != sizeof(count)) return;
    for (UInt32 i = 0; i < count; ++i) {
        UInt32 saved = 0, live = 0;
        UInt8 quest = 0;
        if (ser->ReadRecordData(&saved, sizeof(saved)) != sizeof(saved) ||
            ser->ReadRecordData(&quest, sizeof(quest)) != sizeof(quest))
            return;
        TESForm *form = ser->ResolveFormId(saved, &live) ? LookupFormByID(live) : nullptr;
        if (IsItem(form)) Change(form, quest != 0);
    }
}

void RegisterQuestItems(VirtualMachine *vm) {
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, bool, TESForm *>(
        "IsQuestItem", EXTENDER_SCRIPT, GetQuestItem, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, bool, TESForm *, bool>(
        "SetQuestItem", EXTENDER_SCRIPT, SetQuestItem, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, bool, TESForm *>(
        "ReleaseQuestItem", EXTENDER_SCRIPT, ReleaseQuestItem, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, VMArray<TESForm *>, TESObjectREFR *>(
        "QuestItems", EXTENDER_SCRIPT, QuestItems, vm));
    AnyThread(vm, {"IsQuestItem"});
}

}  // namespace condition
