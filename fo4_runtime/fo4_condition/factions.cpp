// An actor's factions among a list's, asked in one call (docs/fork/fo4_pipeline.md#crime-factions-at-once, issue #448).
//
// Papyrus runs a native once a frame, so a script walking FNV's 188 crime-tracking factions (FormList.GetAt, then
// Actor.IsInFaction) took 376 frames, over 6 s. Fallout4.exe 1.11.240 answers Papyrus's IsInFaction (0x1107a70) with
// the actor's virtual 266 (+0x850): its base's factions, those scripts added or took, and its crime faction.
#include "condition.h"

#include "f4se/GameForms.h"
#include "f4se/GameReferences.h"
#include "f4se/PapyrusNativeFunctions.h"

namespace condition {

namespace {

using IsInFactionFn = bool (*)(const Actor *, const TESForm *);
const size_t IS_IN_FACTION_SLOT = 266;
const char *FACTIONS_SCRIPT = "F3NV_Factions";

// The factions of `list` that `actor` is in, in the list's order; none without either.
VMArray<TESForm *> Among(StaticFunctionTag *, Actor *actor, BGSListForm *list) {
    VMArray<TESForm *> out;
    if (!actor || !list) return out;
    auto inFaction = (*reinterpret_cast<const IsInFactionFn *const *>(actor))[IS_IN_FACTION_SLOT];
    for (UInt32 i = 0; i < list->forms.count; ++i) {
        TESForm *form = list->forms.entries[i];
        if (form && form->formType == kFormType_FACT && inFaction(actor, form)) out.Push(&form);
    }
    return out;
}

}  // namespace

void RegisterFactions(VirtualMachine *vm) {
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, VMArray<TESForm *>, Actor *, BGSListForm *>(
        "Among", FACTIONS_SCRIPT, Among, vm));
}

}  // namespace condition
