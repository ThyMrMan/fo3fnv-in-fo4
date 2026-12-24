// F3NV: FO3/FNV compass enemy detection range on Fallout 4 (issue #42; docs/reference/fallout_map_markers.md).
//
// Fallout4.exe 1.11.240. FO4's compass enemy tick range comes from 0x9D0460 (sole caller 0xDA19F0), which computes
// Perception x 256 + 1576 (0 in Survival) with no sneak or interior term.
// - FNV (hudmainmenu.cpp:9238): 1500 while sneaking, 3000 standing.
// - FO3 (Fallout3.exe 0x934740): 1500 in an interior cell, 3000 outside.
#include "condition.h"

#include "f4se/GameForms.h"
#include "f4se/GameReferences.h"
#include "f4se_common/BranchTrampoline.h"

namespace condition {

namespace {

using CompassRangeFn = float (*)();
using ActorTestFn = bool (*)(void *, UInt32, Actor *);
RelocAddr<CompassRangeFn> GetCompassRange(0x9D0460);
RelocAddr<ActorTestFn> IsSneaking(0x1107B20);
RelocAddr<uintptr_t> COMPASS_RANGE_CALL(0xDA19F0);

const float COMPASS_NORMAL = 3000.0f, COMPASS_REDUCED = 1500.0f;

float FalloutCompassRange() {
    Actor *player = *g_player;
    if (player && IsNewVegas()) return IsSneaking(nullptr, 0, player) ? COMPASS_REDUCED : COMPASS_NORMAL;
    if (player && IsFallout3()) {
        bool interior = player->parentCell && (player->parentCell->flags & TESObjectCELL::kFlag_IsInterior);
        return interior ? COMPASS_REDUCED : COMPASS_NORMAL;
    }
    return GetCompassRange();
}

}  // namespace

bool HookCompass() {
    uintptr_t site = COMPASS_RANGE_CALL.GetUIntPtr();
    bool found = CallsTarget(site, GetCompassRange.GetUIntPtr());
    bool hooked = found && g_branchTrampoline.Write5Call(site, uintptr_t(FalloutCompassRange));
    _MESSAGE("compass enemy range %s", hooked ? "hooked" : found ? "not hooked" : "not hooked (call not found)");
    return hooked;
}

}  // namespace condition
