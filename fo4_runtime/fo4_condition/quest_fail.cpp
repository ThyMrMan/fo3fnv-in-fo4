// JIP LN's FailQuest and the extenders' GetQuestFailed (docs/fork/nvse_script_language.md#quest-failed).
//
// Papyrus can neither fail a quest nor ask whether one failed. Fallout4.exe 1.11.240 keeps both answers in TESQuest's
// flags (+0xF4): 0x02 completed, 0x40 failed. Its own Fail Quest (0x66A9F0, a stage's flag) sets the two together,
// as FNV's does, and does nothing to a quest already completed or failed.
#include "condition.h"

#include "f4se/GameForms.h"
#include "f4se/PapyrusNativeFunctions.h"

namespace condition {

namespace {

const char *EXTENDER_SCRIPT = "F3NV_Extender";
const size_t QUEST_FLAGS = 0xF4;
const UInt16 FAILED = 0x40;
RelocAddr<void (*)(TESForm *, bool)> SetFailed(0x66A9F0);

bool IsQuest(const TESForm *form) {
    return form && form->formType == kFormType_QUST;
}

bool QuestFailed(StaticFunctionTag *, TESForm *quest) {
    return IsQuest(quest) && (*reinterpret_cast<const UInt16 *>(reinterpret_cast<const UInt8 *>(quest) + QUEST_FLAGS) & FAILED);
}

void FailQuest(StaticFunctionTag *, TESForm *quest) {
    if (IsQuest(quest)) SetFailed(quest, true);
}

}  // namespace

void RegisterQuestFail(VirtualMachine *vm) {
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, bool, TESForm *>(
        "QuestFailed", EXTENDER_SCRIPT, QuestFailed, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, void, TESForm *>(
        "FailQuest", EXTENDER_SCRIPT, FailQuest, vm));
    AnyThread(vm, {"QuestFailed"});
}

}  // namespace condition
