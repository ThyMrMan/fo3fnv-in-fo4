// The player's perk list stays out of sight while the game frees or refills it
// (docs/reference/fallout_chems_radiation.md#perk-list-race).
//
// Fallout4.exe 1.11.240. The HUD's health meter tests the conditions of the player's effects on a job thread, also
// while a save loads, and HasPerk (0x5A3D40) walks the player's perk list (+0x420) under its lock (+0x434). Every
// perk added or removed takes that lock, but Actor::Revert (0xC8CC70) frees the list, and Actor::LoadGame (0xC8ABD0)
// fills a new one it has already stored, without it, so HasPerk can read freed or unwritten memory. The one call in
// each (0xC8D410: 0x986330 frees; 0xC8B4E4: 0x986B40 fills) is redirected: the player's list pointer is emptied under
// the lock first, so a reader finds no perks, and the filled list is stored again under it. Revert clears the pointer
// itself. Other actors' lists keep the game's calls.
#include "condition.h"

#include "f4se/GameReferences.h"
#include "f4se_common/BranchTrampoline.h"

namespace condition {

namespace {

using FreeFn = void (*)(void *list);
using FillFn = void (*)(void *list, void *save);
using LockFn = void (*)(void *lock);
RelocAddr<FreeFn> FreePerks(0x986330);
RelocAddr<FillFn> FillPerks(0x986B40);
RelocAddr<LockFn> LockWrite(0x1659480);
RelocAddr<LockFn> UnlockWrite(0x16596E0);
RelocAddr<uintptr_t> REVERT_FREE_CALL(0xC8D410);
RelocAddr<uintptr_t> LOAD_FILL_CALL(0xC8B4E4);
const size_t PERK_LIST = 0x420, PERK_LOCK = 0x434;

// Store `list` as the player's perk list, under its lock.
void StorePerks(UInt8 *player, void *list) {
    LockWrite(player + PERK_LOCK);
    *reinterpret_cast<void **>(player + PERK_LIST) = list;
    UnlockWrite(player + PERK_LOCK);
}

// The player when `list` is their perk list; else null.
UInt8 *PlayerOf(const void *list) {
    auto *player = reinterpret_cast<UInt8 *>(*g_player);
    return player && list && *reinterpret_cast<void **>(player + PERK_LIST) == list ? player : nullptr;
}

void FreeHidden(void *list) {
    if (UInt8 *player = PlayerOf(list)) StorePerks(player, nullptr);
    FreePerks(list);
}

void FillHidden(void *list, void *save) {
    UInt8 *player = PlayerOf(list);
    if (player) StorePerks(player, nullptr);
    FillPerks(list, save);
    if (player) StorePerks(player, list);
}

}  // namespace

bool HookPerkList() {
    uintptr_t revert = REVERT_FREE_CALL.GetUIntPtr(), load = LOAD_FILL_CALL.GetUIntPtr();
    bool found = CallsTarget(revert, FreePerks.GetUIntPtr()) && CallsTarget(load, FillPerks.GetUIntPtr());
    bool hooked = found && g_branchTrampoline.Write5Call(revert, uintptr_t(FreeHidden)) &&
                  g_branchTrampoline.Write5Call(load, uintptr_t(FillHidden));
    _MESSAGE("perk list hidden during a load: %s", hooked ? "hooked" : found ? "not hooked" : "not hooked (calls not found)");
    return hooked;
}

}  // namespace condition
