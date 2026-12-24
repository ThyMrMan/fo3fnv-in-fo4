// Guard PipboyStatsMenu::UpdateData against an empty stats map during save loads (issue #228).
//
// Fallout4.exe 1.11.240. PipboyStatsMenu::UpdateData (0xAEC240, single vtable slot 0x253DB18) reads ten fixed
// keys (StimpakCount, RadawayCount, six limb conditions, HeadFlags, BodyFlags) from PipboyDataManager's statsData
// hash map (+0x168) and dereferences each entry's +0x18 without checking for null. When the Pip-Boy opens while a
// save load is reverting PipboyDataManager, the lookup returns null and crashes at 0xAEC2CF. Patching the vtable
// slot to skip the update until StimpakCount and BodyFlags are present in the map avoids the crash cleanly.
#include "condition.h"

#include "f4se_common/SafeWrite.h"

#include <atomic>

namespace condition {

namespace {

using UpdateFn = void (*)(void *menu);
using HashFn = void (*)(UInt32 *out, UInt64 key, UInt32 seed);
RelocAddr<uintptr_t> STATS_UPDATE_SLOT(0x253DB18);
RelocAddr<UpdateFn> StatsUpdateOrig(0xAEC240);
RelocPtr<UInt8 *> g_pipboyDataManager(0x30E8AF8);
RelocPtr<UInt64> KEY_STIMPAK(0x3290658);
RelocPtr<UInt64> KEY_BODY_FLAGS(0x3290648);
RelocAddr<HashFn> HashKey(0x1659300);

std::atomic<bool> g_loggedSkip{false};

// Whether `map` (PipboyDataManager->statsData BSTHashMap<BSFixedString, PipboyValue*>) holds a non-null value for `key`.
bool HasEntry(UInt8 *map, UInt64 key) {
    UInt8 *buckets = *reinterpret_cast<UInt8 **>(map + 0x40);
    UInt32 capacity = *reinterpret_cast<UInt32 *>(map + 0x24);
    void *sentinel = *reinterpret_cast<void **>(map + 0x30);
    if (!buckets || !capacity) return false;
    UInt32 hash = 0;
    HashKey(&hash, key, 0);
    auto *node = reinterpret_cast<UInt64 *>(buckets + static_cast<size_t>((capacity - 1U) & hash) * 0x18);
    if (!node || !node[2]) return false;
    while (node[0] != key) {
        node = reinterpret_cast<UInt64 *>(node[2]);
        if (!node || node == sentinel) return false;
    }
    return node[1] != 0;
}

void SafeStatsUpdate(void *menu) {
    UInt8 *mgr = *g_pipboyDataManager;
    UInt8 *stats = mgr ? *reinterpret_cast<UInt8 **>(mgr + 0x168) : nullptr;
    if (!stats || !HasEntry(stats, *KEY_STIMPAK) || !HasEntry(stats, *KEY_BODY_FLAGS)) {
        if (!g_loggedSkip.exchange(true))
            _MESSAGE("PipboyStatsMenu::UpdateData skipped while statsData map is empty (save-load guard)");
        return;
    }
    StatsUpdateOrig(menu);
}

}  // namespace

bool HookPipboyStats() {
    uintptr_t slot = STATS_UPDATE_SLOT.GetUIntPtr();
    bool found = *reinterpret_cast<uintptr_t *>(slot) == StatsUpdateOrig.GetUIntPtr();
    if (found) SafeWrite64(slot, uintptr_t(SafeStatsUpdate));
    _MESSAGE("PipboyStatsMenu::UpdateData null guard: %s", found ? "hooked" : "not hooked (slot mismatch)");
    return found;
}

}  // namespace condition
