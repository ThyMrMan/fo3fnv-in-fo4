// F3NV: what is under the crosshair: xNVSE's GetCrosshairRef and the GECK's ObjectUnderReticle
// (docs/fork/nvse_script_language.md#crosshair).
//
// Fallout4.exe 1.11.240. GetCrosshairRef is the reference FO4's own crosshair picked, the one the HUD names and E
// activates; its getter (0x9942B0) takes CrosshairPickData's lock. ObjectUnderReticle casts a ray as the game's grab
// does (0xD6B8DA): bhkPickData's ray constructor (0x521CF0), the player's collision group on the item picker layer
// (40: people, bodies, items, doors, statics and ground; no triggers, no water), TESObjectCELL's pick (0x4CAB60), then
// the reference of the object hit (0x510490). It starts at the camera DoPick reads, 0x32DD338's.
#include "condition.h"

#include "f4se/GameReferences.h"
#include "f4se/NiObjects.h"
#include "f4se/PapyrusNativeFunctions.h"

#include <algorithm>

namespace condition {

namespace {

const char *EXTENDER_SCRIPT = "F3NV_Extender";
const UInt32 ITEM_PICKER = 40;
const size_t ROOT_CAMERA = 0x140, PICK_SIZE = 0xE0, PICK_WORLD = 0xC0;

using GetPickRefFn = UInt32 *(*)(void *pickData, UInt32 *outHandle);
using RayFn = void *(*)(void *pick, UInt32 filter, const NiPoint3 *start, const NiPoint3 *facing, float length);
using CellPickFn = NiAVObject *(*)(TESObjectCELL *cell, void *pick);
using RefOfObjectFn = TESObjectREFR *(*)(NiAVObject *object);
using GroupFn = UInt32 *(*)(const Actor *actor, UInt32 *filter);

RelocAddr<GetPickRefFn> GetPickRef(0x9942B0);
RelocAddr<RayFn> MakeRay(0x521CF0);
RelocAddr<CellPickFn> CellPick(0x4CAB60);
RelocAddr<RefOfObjectFn> RefOfObject(0x510490);
RelocAddr<GroupFn> CollisionGroup(0xC81140);
RelocPtr<void *> g_crosshairPickData(0x30F9FF8);
RelocPtr<UInt8 *> g_worldRoot(0x32DD338);

// Let go of the physics world a pick holds: its reference count is the low half of the word at +8.
void ReleaseWorld(void *world) {
    if (!world || !*reinterpret_cast<SInt16 *>(static_cast<UInt8 *>(world) + 10)) return;
    auto *count = reinterpret_cast<volatile LONG *>(static_cast<UInt8 *>(world) + 8);
    for (LONG was = *count;;) {
        LONG now = LONG((UInt32(was) & 0xFFFF0000) | ((UInt32(was) - 1) & 0xFFFF));
        LONG seen = InterlockedCompareExchange(count, now, was);
        if (seen == was) return;
        was = seen;
    }
}

// The first reference on the crosshair's line from `from` to `to` units ahead of the player; null for none.
TESObjectREFR *RefAhead(float from, float to) {
    PlayerCharacter *player = *g_player;
    UInt8 *root = *g_worldRoot;
    auto *camera = root ? *reinterpret_cast<NiAVObject **>(root + ROOT_CAMERA) : nullptr;
    if (!player || !player->parentCell || !camera || !(to > from)) return nullptr;
    NiPoint3 start = camera->m_worldTransform.pos;
    const float *row = &camera->m_worldTransform.rot.data[0][0];
    NiPoint3 facing(row[0], row[1], row[2]);
    // In third person the camera is behind the player, and the distances are the player's.
    float behind = (player->pos.x - start.x) * facing.x + (player->pos.y - start.y) * facing.y;
    float skip = std::max(behind, 0.0f) + std::max(from, 0.0f);
    start.x += facing.x * skip;
    start.y += facing.y * skip;
    start.z += facing.z * skip;
    UInt32 filter = 0;
    CollisionGroup(player, &filter);
    alignas(16) UInt8 pick[PICK_SIZE];
    MakeRay(pick, (filter & 0xFFFF0000) | ITEM_PICKER, &start, &facing, to - std::max(from, 0.0f));
    NiAVObject *hit = CellPick(player->parentCell, pick);
    TESObjectREFR *ref = hit ? RefOfObject(hit) : nullptr;
    ReleaseWorld(*reinterpret_cast<void **>(pick + PICK_WORLD));
    return ref == player ? nullptr : ref;
}

// ---- Natives ----

TESObjectREFR *CrosshairRef(StaticFunctionTag *) {
    NiPointer<TESObjectREFR> ref;
    if (UInt32 handle = CrosshairHandle()) LookupREFRByHandle(handle, ref);
    return ref;
}

TESObjectREFR *RefInSight(StaticFunctionTag *, float from, float to) {
    return RefAhead(from, to);
}

}  // namespace

UInt32 CrosshairHandle() {
    void *pick = *g_crosshairPickData;
    UInt32 handle = 0;
    if (pick) GetPickRef(pick, &handle);
    return handle;
}

void RegisterCrosshair(VirtualMachine *vm) {
    vm->RegisterFunction(new NativeFunction0<StaticFunctionTag, TESObjectREFR *>(
        "CrosshairRef", EXTENDER_SCRIPT, CrosshairRef, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, TESObjectREFR *, float, float>(
        "RefInSight", EXTENDER_SCRIPT, RefInSight, vm));
    AnyThread(vm, {"CrosshairRef"});
}

}  // namespace condition
