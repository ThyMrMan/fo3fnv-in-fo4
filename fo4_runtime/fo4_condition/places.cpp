// F3NV: what a script changes about a place (docs/fork/fo4_pipeline.md#place-commands, issue #917).
//
// Fallout4.exe 1.11.240 kept two of FO3/FNV's commands for its console alone, and these do what their handlers do:
// - SetCellImageSpace (0x5D3F40): a cell's image space is in its extra data (type 0x56), which 0x28B980 sets. The game
//   does not save it, so what scripts set is in our co-save. Papyrus has no type for an image space: it goes by name.
// - SetZoneRespawns (0x5D6BA0): the Never Resets flag of an encounter zone, which the game saves once marked changed.
#include "condition.h"

#include "f4se/GameData.h"
#include "f4se/GameExtraData.h"
#include "f4se/GameForms.h"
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
const UInt32 CHANGE_ZONE_FLAGS = 2;

using SetImageSpaceFn = void (*)(ExtraDataList *, TESForm *);
using AddChangeFn = void (*)(TESForm *, UInt32 flags);
RelocAddr<SetImageSpaceFn> SetImageSpace(0x28B980);

struct Given {
    UInt32 authored, now;  // Image spaces by FormID, 0 none.
};

std::mutex g_spaceLock;
std::unordered_map<UInt32, Given> g_spaces;  // By cell.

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
    (*reinterpret_cast<AddChangeFn **>(zone))[ADD_CHANGE_SLOT](zone, CHANGE_ZONE_FLAGS);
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
}

}  // namespace condition
