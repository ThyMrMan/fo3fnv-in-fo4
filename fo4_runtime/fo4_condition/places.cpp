// F3NV: commands Fallout 4 kept for its console alone (docs/fork/fo4_pipeline.md#place-commands, issues #917, #919).
//
// These do what Fallout4.exe 1.11.240's own handlers do for FO3/FNV's commands:
// - SetCellImageSpace (0x5D3F40): a cell's image space is in its extra data (type 0x56), which 0x28B980 sets. The game
//   does not save it, so what scripts set is in our co-save. Papyrus has no type for an image space: it goes by name.
// - SetZoneRespawns (0x5D6BA0): the Never Resets flag of an encounter zone, which the game saves once marked changed.
// - SetCellFullName (0x5D0640): a cell's name becomes a message's title, saved the same way.
// - Dispel (0x5C2FB0): ends an actor's effects from one magic item. Papyrus's DispelSpell takes a spell; the engine's
//   0xB89E90 as well a chem or an enchantment.
// - Reset3DState (0x5D1DB0): stops a reference's animations, puts the first at its start and drops what the game saved
//   of them. It keeps the model, so no OnLoad comes of it.
// - SetMinimalUse (0x5D84A0): the Minimal Use flag of a door, then the player's path to its quest targets again.
// - SetLastExtDoorActivated: Fallout 4's own sets something else (0x5C5D30, the door an actor is opening). Inside, its
//   world map shows the player where they last were outside: a worldspace and a position on its topmost parent's map.
#include "condition.h"

#include "f4se/GameData.h"
#include "f4se/GameExtraData.h"
#include "f4se/GameForms.h"
#include "f4se/GameObjects.h"
#include "f4se/GameReferences.h"
#include "f4se/GameRTTI.h"
#include "f4se/PapyrusArgs.h"
#include "f4se/PapyrusNativeFunctions.h"
#include "f4se/PluginAPI.h"

#include <mutex>
#include <unordered_map>

namespace condition {

namespace {

const char *EXTENDER_SCRIPT = "F3NV_Extender";
const size_t EXTRA_FORM = 0x18, ZONE_FLAGS = 0x32, ADD_CHANGE_SLOT = 0x68 / sizeof(void *);
const UInt8 NEVER_RESETS = 1;
const UInt32 CHANGE_ZONE_FLAGS = 2, CHANGE_CELL_NAME = 4;
const size_t ACTOR_MAGIC_TARGET = 0x110;
const size_t DOOR_FLAGS = 0x130, OUTSIDE_WORLD = 0x8B0, OUTSIDE_AT = 0x8B8;
const UInt8 MINIMAL_USE = 8;

using SetImageSpaceFn = void (*)(ExtraDataList *, TESForm *);
using AddChangeFn = void (*)(TESForm *, UInt32 flags);
using SetNameFn = void (*)(TESFullName *, const char *);
using DispelFn = bool (*)(void *target, MagicItem *, const UInt32 *casterHandle, void *effect);
using ResetFn = bool (*)(void *, void *, TESObjectREFR *);
using RepathFn = void (*)(PlayerCharacter *, PlayerCharacter *);
using WorldOfFn = TESWorldSpace *(*)(TESObjectREFR *);
using ToParentMapFn = void (*)(TESWorldSpace *, NiPoint3 *, bool back);
using ForgetMarkersFn = void (*)(PlayerCharacter *);
RelocAddr<SetImageSpaceFn> SetImageSpace(0x28B980);
RelocAddr<ResetFn> ResetAnimations(0x5D1DB0);
RelocAddr<RepathFn> RepathQuestTargets(0xD60DA0);
RelocAddr<WorldOfFn> WorldOf(0x5172E0);
RelocAddr<ToParentMapFn> ToParentMap(0x574500);
RelocAddr<ForgetMarkersFn> ForgetMapMarkers(0xD74B40);
RelocAddr<SetNameFn> SetName(0x5E34B0);
RelocAddr<DispelFn> DispelEffects(0xB89E90);
RelocPtr<UInt32> g_anyCaster(0x30E5280);

struct Given {
    UInt32 authored, now;  // Image spaces by FormID, 0 none.
};

std::mutex g_spaceLock;
std::unordered_map<UInt32, Given> g_spaces;  // By cell.

// Tells the game's save that `form` differs from its plugin in `what`.
void MarkChanged(TESForm *form, UInt32 what) {
    (*reinterpret_cast<AddChangeFn **>(form))[ADD_CHANGE_SLOT](form, what);
}

TESForm *SpaceByID(UInt32 id) {
    TESForm *form = id ? LookupFormByID(id) : nullptr;
    return form && form->formType == kFormType_IMGS ? form : nullptr;
}

void GiveSpace(TESObjectCELL *cell, TESForm *space) {
    BSExtraData *extra = cell->extraDataList->GetByType(kExtraData_CellImageSpace);
    TESForm *had = extra ? *reinterpret_cast<TESForm **>(reinterpret_cast<UInt8 *>(extra) + EXTRA_FORM) : nullptr;
    std::lock_guard<std::mutex> hold(g_spaceLock);
    g_spaces.try_emplace(cell->formID, Given{had ? had->formID : 0, 0}).first->second.now = space->formID;
    SetImageSpace(cell->extraDataList, space);
}

TESObjectCELL *CellByID(UInt32 id) {
    TESForm *form = LookupFormByID(id);
    auto *cell = form && form->formType == kFormType_CELL ? static_cast<TESObjectCELL *>(form) : nullptr;
    return cell && cell->extraDataList ? cell : nullptr;
}

// The image space is the one of that name in the cell's own plugin, its masters, or any other loaded one.
void SetCellImageSpace(StaticFunctionTag *, TESObjectCELL *cell, BSFixedString name) {
    ModInfo *plugin = cell && cell->extraDataList ? ConvertedPlugin(cell) : nullptr;
    TESForm *space = plugin && name.c_str() ? FormByName(name.c_str(), plugin->name) : nullptr;
    if (space && space->formType == kFormType_IMGS)
        GiveSpace(cell, space);
    else if (cell)
        _MESSAGE("no image space %s for cell %08X", name.c_str() ? name.c_str() : "", cell->formID);
}

void SetZoneRespawns(StaticFunctionTag *, BGSEncounterZone *zone, bool respawns) {
    if (!zone) return;
    UInt8 &flags = reinterpret_cast<UInt8 *>(zone)[ZONE_FLAGS];
    flags = respawns ? flags & ~NEVER_RESETS : flags | NEVER_RESETS;
    MarkChanged(zone, CHANGE_ZONE_FLAGS);
}

void SetCellName(StaticFunctionTag *, TESObjectCELL *cell, TESForm *named) {
    auto *from = named ? DYNAMIC_CAST(named, TESForm, TESFullName) : nullptr;
    if (!cell || !from || !from->name.c_str()) return;
    SetName(&cell->fullName, from->name.c_str());
    MarkChanged(cell, CHANGE_CELL_NAME);
}

bool DispelItem(StaticFunctionTag *, Actor *actor, TESForm *form) {
    auto *item = form ? DYNAMIC_CAST(form, TESForm, MagicItem) : nullptr;
    return actor && item &&
           DispelEffects(reinterpret_cast<UInt8 *>(actor) + ACTOR_MAGIC_TARGET, item, g_anyCaster, nullptr);
}

void Reset3DState(StaticFunctionTag *, TESObjectREFR *ref) {
    if (ref) ResetAnimations(nullptr, nullptr, ref);
}

void SetMinimalUse(StaticFunctionTag *, TESObjectREFR *door, bool minimal) {
    if (!door || !door->baseForm || door->baseForm->formType != kFormType_DOOR) return;
    UInt8 &flags = reinterpret_cast<UInt8 *>(door->baseForm)[DOOR_FLAGS];
    flags = minimal ? flags | MINIMAL_USE : flags & ~MINIMAL_USE;
    RepathQuestTargets(*g_player, *g_player);
}

// The player's map markers are listed again for the new worldspace on the player's next update.
void SetLastExteriorDoor(StaticFunctionTag *, TESObjectREFR *door) {
    TESWorldSpace *world = door ? WorldOf(door) : nullptr;
    if (!world) return;
    auto *player = reinterpret_cast<UInt8 *>(*g_player);
    auto &at = *reinterpret_cast<NiPoint3 *>(player + OUTSIDE_AT);
    at = door->pos;
    ToParentMap(world, &at, false);
    *reinterpret_cast<TESWorldSpace **>(player + OUTSIDE_WORLD) = world;
    ForgetMapMarkers(*g_player);
}

}  // namespace

// ---- Co-save (through auxvar.cpp's callbacks) ----

void RevertImageSpaces() {
    std::lock_guard<std::mutex> hold(g_spaceLock);
    for (const auto &given : g_spaces)
        if (TESObjectCELL *cell = CellByID(given.first)) SetImageSpace(cell->extraDataList, SpaceByID(given.second.authored));
    g_spaces.clear();
}

void SaveImageSpaces(const F4SESerializationInterface *ser, UInt32 chunk, UInt32 version) {
    std::lock_guard<std::mutex> hold(g_spaceLock);
    if (g_spaces.empty() || !ser->OpenRecord(chunk, version)) return;
    for (const auto &given : g_spaces) {
        UInt32 pair[] = {given.first, given.second.now};
        ser->WriteRecordData(pair, sizeof(pair));
    }
}

void LoadImageSpaces(const F4SESerializationInterface *ser, UInt32 length) {
    UInt32 pair[2] = {}, cell = 0, space = 0;
    for (; length >= sizeof(pair) && ser->ReadRecordData(pair, sizeof(pair)) == sizeof(pair); length -= sizeof(pair)) {
        if (!ser->ResolveFormId(pair[0], &cell) || !ser->ResolveFormId(pair[1], &space)) continue;
        TESObjectCELL *place = CellByID(cell);
        TESForm *given = SpaceByID(space);
        if (place && given) GiveSpace(place, given);
    }
}

void RegisterPlaces(VirtualMachine *vm) {
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, void, TESObjectCELL *, BSFixedString>(
        "SetCellImageSpace", EXTENDER_SCRIPT, SetCellImageSpace, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, void, BGSEncounterZone *, bool>(
        "SetZoneRespawns", EXTENDER_SCRIPT, SetZoneRespawns, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, void, TESObjectCELL *, TESForm *>(
        "SetCellName", EXTENDER_SCRIPT, SetCellName, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, bool, Actor *, TESForm *>(
        "DispelItem", EXTENDER_SCRIPT, DispelItem, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, void, TESObjectREFR *>(
        "Reset3DState", EXTENDER_SCRIPT, Reset3DState, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, void, TESObjectREFR *, bool>(
        "SetMinimalUse", EXTENDER_SCRIPT, SetMinimalUse, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, void, TESObjectREFR *>(
        "SetLastExteriorDoor", EXTENDER_SCRIPT, SetLastExteriorDoor, vm));
}

}  // namespace condition
