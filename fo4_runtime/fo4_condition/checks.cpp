// F3NV: condition functions asked from a script (docs/fork/fo4_pipeline.md#engine-checks, issue #911).
//
// In FO3/FNV a condition function is a script command too. Fallout 4 kept many of them for conditions alone: Papyrus
// has no GetInZone, GetKillingBlowLimb or IsInCriticalStage. The game's own command table has each one's name and the
// function a condition runs (`eval`), which takes the condition's parameters: 0x68 bytes, the subject first.
#include "condition.h"

#include "f4se/GameForms.h"
#include "f4se/GameReferences.h"
#include "f4se/ObScript.h"
#include "f4se/PapyrusArgs.h"
#include "f4se/PapyrusNativeFunctions.h"

#include <cstring>

namespace condition {

namespace {

const char *EXTENDER_SCRIPT = "F3NV_Extender";

struct CheckParams {
    TESObjectREFR *subject;
    void *rest[12];
};
static_assert(sizeof(CheckParams) == 0x68, "the size of a condition's parameters");

using CheckFn = bool (*)(CheckParams *, void *, void *, float *);

const ObScriptCommand *CheckNamed(const char *name) {
    const ObScriptCommand *commands = g_firstObScriptCommand;
    for (int i = 0; i < kObScript_NumObScriptCommands; ++i)
        if (commands[i].longName && !_stricmp(commands[i].longName, name)) return commands[i].eval ? &commands[i] : nullptr;
    return nullptr;
}

// What condition function `check` answers about `ref`, its first parameter `form` or else `value`. Empty when it cannot
// be asked: no such function, or no subject for one that needs it.
VMArray<float> Ask(StaticFunctionTag *, BSFixedString check, TESObjectREFR *ref, TESForm *form, SInt32 value) {
    VMArray<float> out;
    const ObScriptCommand *found = check.c_str() ? CheckNamed(check.c_str()) : nullptr;
    if (!found || (found->needsParent && !ref)) return out;
    CheckParams params = {ref};
    void *first = form ? static_cast<void *>(form) : reinterpret_cast<void *>(static_cast<SInt64>(value));
    float answer = 0;
    reinterpret_cast<CheckFn>(found->eval)(&params, first, nullptr, &answer);
    out.Push(&answer);
    return out;
}

}  // namespace

void RegisterChecks(VirtualMachine *vm) {
    vm->RegisterFunction(
        new NativeFunction4<StaticFunctionTag, VMArray<float>, BSFixedString, TESObjectREFR *, TESForm *, SInt32>(
            "Ask", EXTENDER_SCRIPT, Ask, vm));
}

}  // namespace condition
