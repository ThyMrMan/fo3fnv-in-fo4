// A world item's owner as the player picks it up, for the steal karma (docs/fork/fo4_pipeline.md#steal-karma).
//
// Fallout4.exe 1.11.240. Papyrus' OnItemAdded names no reference for a world item that is not persistent (the
// reference is gone by then), so its own owner can't be read there. The player picks every world item up through
// PlayerCharacter's PickUpObject (vtable 0x256C938 slot 0xEC, 0xD62E60: the reference, the count, whether to play the
// sounds; it plays PlayPickUpSound, slot 0xC6, with the reference's base). That slot is replaced: before the game
// takes the item, its owner is noted by base form as FO3/FNV's GetOwner (FalloutNV.exe 0x567790) finds it: the
// reference's own (TESObjectREFR::GetOwner 0x561E20, ID 2202616: its ownership extra data), else its cell's
// (TESObjectCELL::GetOwner 0x4C9280, ID 2200236). F3NV_Theft.PickedUpOwner hands the note to the standings script
// once.
#include "condition.h"

#include "f4se/GameForms.h"
#include "f4se/GameReferences.h"
#include "f4se/PapyrusArgs.h"
#include "f4se/PapyrusNativeFunctions.h"
#include "f4se_common/SafeWrite.h"

#include <unordered_map>

namespace condition {

namespace {

using PickUpFn = void (*)(TESObjectREFR *, TESObjectREFR *, SInt32, bool);
using RefOwnerFn = TESForm *(*)(TESObjectREFR *);
using CellOwnerFn = TESForm *(*)(TESObjectCELL *);
RelocAddr<PickUpFn> PickUpObject(0xD62E60);
RelocAddr<RefOwnerFn> RefOwner(0x561E20);
RelocAddr<CellOwnerFn> CellOwner(0x4C9280);
RelocAddr<uintptr_t> PLAYER_VTABLE(0x256C938);
const size_t PICK_UP_SLOT = 0xEC;
const char *THEFT_SCRIPT = "F3NV_Theft";

std::mutex g_pickLock;
// Each base form the player picked up from the world and not yet asked about: its owner's form ID (0: none).
std::unordered_map<UInt32, UInt32> g_picked;

// The owner of world item `ref`: its own, else its cell's; null when neither has one.
TESForm *WorldOwner(TESObjectREFR *ref) {
    TESForm *owner = RefOwner(ref);
    return owner || !ref->parentCell ? owner : CellOwner(ref->parentCell);
}

// PlayerCharacter's PickUpObject: note the item's owner by its base, then the game's own pickup.
void PickUp(TESObjectREFR *player, TESObjectREFR *ref, SInt32 count, bool sounds) {
    if (ref && ref->baseForm) {
        TESForm *owner = WorldOwner(ref);
        std::lock_guard<std::mutex> hold(g_pickLock);
        g_picked[ref->baseForm->formID] = owner ? owner->formID : 0;
    }
    PickUpObject(player, ref, count, sounds);
}

// The owner of the world item of base `base` the player last picked up, once; None when unowned or not picked up.
TESForm *PickedUpOwner(StaticFunctionTag *, TESForm *base) {
    if (!base) return nullptr;
    UInt32 owner = 0;
    {
        std::lock_guard<std::mutex> hold(g_pickLock);
        auto found = g_picked.find(base->formID);
        if (found == g_picked.end()) return nullptr;
        owner = found->second;
        g_picked.erase(found);
    }
    return owner ? LookupFormByID(owner) : nullptr;
}

}  // namespace

bool HookPickUp() {
    uintptr_t slot = PLAYER_VTABLE.GetUIntPtr() + PICK_UP_SLOT * sizeof(void *);
    bool found = *reinterpret_cast<uintptr_t *>(slot) == PickUpObject.GetUIntPtr();
    if (found) SafeWrite64(slot, uintptr_t(PickUp));
    _MESSAGE("player pickup owner %s", found ? "hooked" : "not hooked (slot not found)");
    return found;
}

void RegisterPickUp(VirtualMachine *vm) {
    vm->RegisterFunction(
        new NativeFunction1<StaticFunctionTag, TESForm *, TESForm *>("PickedUpOwner", THEFT_SCRIPT, PickedUpOwner, vm));
}

}  // namespace condition
