// F3NV: condition functions asked from a script (docs/fork/fo4_pipeline.md#engine-checks, issue #911).
//
// In FO3/FNV a condition function is a script command too. Fallout 4 kept many of them for conditions alone: Papyrus
// has no GetInZone, GetKillingBlowLimb or IsInCriticalStage. The game's own command table has each one's name and the
// function a condition runs (`eval`), which takes the condition's parameters: 0x68 bytes, the subject first.
//
// IsIdlePlaying is the exception: its function (0x59F9B0) was emptied and always answers 0. The game still keeps the
// state. Starting an idle (0xCFB0D0) clears "may pick a new idle" in the actor's high process (+0x571), and the
// graph's end of it sets it again (0xDFE5E0, 0xDFE7F0), which is what a package waits for before its next idle.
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

// Actor: its AI process; the process's high data; that one's "may pick a new idle".
const size_t ACTOR_PROCESS = 0x300, PROCESS_HIGH = 0x10, PICK_NEW_IDLE = 0x571;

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

bool IdlePlaying(StaticFunctionTag *, Actor *actor) {
    auto *at = reinterpret_cast<UInt8 *>(actor);
    for (size_t offset : {ACTOR_PROCESS, PROCESS_HIGH})
        if (at) at = *reinterpret_cast<UInt8 **>(at + offset);
    return at && !at[PICK_NEW_IDLE];
}

}  // namespace

void RegisterChecks(VirtualMachine *vm) {
    vm->RegisterFunction(
        new NativeFunction1<StaticFunctionTag, bool, Actor *>("IdlePlaying", EXTENDER_SCRIPT, IdlePlaying, vm));
    vm->RegisterFunction(
        new NativeFunction4<StaticFunctionTag, VMArray<float>, BSFixedString, TESObjectREFR *, TESForm *, SInt32>(
            "Ask", EXTENDER_SCRIPT, Ask, vm));
}

}  // namespace condition
