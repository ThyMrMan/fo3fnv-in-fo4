// F3NV: FO3/FNV compass enemy detection range on Fallout 4 (issue #42; docs/reference/fallout_map_markers.md), and
// what scripts ask of the compass and map (docs/fork/nvse_script_language.md#compass).
//
// Fallout4.exe 1.11.240. FO4's compass enemy tick range comes from 0x9D0460 (sole caller 0xDA19F0), which computes
// Perception x 256 + 1576 (0 in Survival) with no sneak or interior term.
// - FNV (hudmainmenu.cpp:9238): 1500 while sneaking, 3000 standing.
// - FO3 (Fallout3.exe 0x934740): 1500 in an interior cell, 3000 outside.
//
// An enemy is on FO4's compass (0xDA55C0) while it has its 3D, is not dead or unconscious (+0x130's life state 3) and is
// in combat with the player (0xCD0940) within that range; an actor with the value 0xBB1540 reads is at any range. The
// marker the player set on the map is the handle at the player's +0xBC4, as the map reads it (0xB57A5A).
#include "condition.h"

#include "f4se/GameForms.h"
#include "f4se/GameReferences.h"
#include "f4se/PapyrusNativeFunctions.h"
#include "f4se_common/BranchTrampoline.h"

namespace condition {

namespace {

using CompassRangeFn = float (*)();
using ActorTestFn = bool (*)(void *, UInt32, Actor *);
RelocAddr<CompassRangeFn> GetCompassRange(0x9D0460);
RelocAddr<ActorTestFn> IsSneaking(0x1107B20);
RelocAddr<uintptr_t> COMPASS_RANGE_CALL(0xDA19F0);

const char *EXTENDER_SCRIPT = "F3NV_Extender";
const size_t VT_GET_3D = 0x460, VT_IS_DEAD = 0x600, PLAYER_MARKER = 0xBC4;
const UInt32 LIFE_STATE = 0x1E0000, UNCONSCIOUS = 0x60000;

using InCombatWithFn = bool (*)(Actor *, Actor *);
using AlwaysShownFn = bool (*)(Actor *);
RelocAddr<InCombatWithFn> InCombatWith(0xCD0940);
RelocAddr<AlwaysShownFn> AlwaysShown(0xBB1540);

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

template <class Fn>
Fn Virtual(void *object, size_t offset) {
    return *reinterpret_cast<Fn *>(*static_cast<UInt8 **>(object) + offset);
}

// ---- Natives ----

bool CompassHostile(StaticFunctionTag *, TESObjectREFR *ref) {
    Actor *player = *g_player;
    if (!player || !ref || ref == player || ref->formType != kFormType_ACHR) return false;
    if (!Virtual<void *(*)(TESObjectREFR *)>(ref, VT_GET_3D)(ref)) return false;
    if (Virtual<bool (*)(TESObjectREFR *, bool)>(ref, VT_IS_DEAD)(ref, false)) return false;
    auto *actor = static_cast<Actor *>(ref);
    if (AlwaysShown(actor)) return true;
    if ((*reinterpret_cast<UInt32 *>(reinterpret_cast<UInt8 *>(ref) + 0x130) & LIFE_STATE) == UNCONSCIOUS) return false;
    float dx = ref->pos.x - player->pos.x, dy = ref->pos.y - player->pos.y, dz = ref->pos.z - player->pos.z;
    float range = FalloutCompassRange();
    return dx * dx + dy * dy + dz * dz < range * range && InCombatWith(actor, player);
}

TESObjectREFR *CustomMapMarker(StaticFunctionTag *) {
    NiPointer<TESObjectREFR> marker;
    UInt8 *player = reinterpret_cast<UInt8 *>(*g_player);
    UInt32 handle = player ? *reinterpret_cast<UInt32 *>(player + PLAYER_MARKER) : 0;
    if (handle) LookupREFRByHandle(handle, marker);
    return marker;
}

}  // namespace

void RegisterCompass(VirtualMachine *vm) {
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, bool, TESObjectREFR *>(
        "CompassHostile", EXTENDER_SCRIPT, CompassHostile, vm));
    vm->RegisterFunction(new NativeFunction0<StaticFunctionTag, TESObjectREFR *>(
        "CustomMapMarker", EXTENDER_SCRIPT, CustomMapMarker, vm));
}

bool HookCompass() {
    uintptr_t site = COMPASS_RANGE_CALL.GetUIntPtr();
    bool found = CallsTarget(site, GetCompassRange.GetUIntPtr());
    bool hooked = found && g_branchTrampoline.Write5Call(site, uintptr_t(FalloutCompassRange));
    _MESSAGE("compass enemy range %s", hooked ? "hooked" : found ? "not hooked" : "not hooked (call not found)");
    return hooked;
}

}  // namespace condition
