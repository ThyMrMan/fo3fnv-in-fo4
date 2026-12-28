// JIP LN's FailQuest and the extenders' GetQuestFailed (docs/fork/nvse_script_language.md#quest-failed).
//
// Papyrus can neither fail a quest nor ask whether one failed. Fallout4.exe 1.11.240 keeps both answers in TESQuest's
// flags (+0xF4): 0x02 completed, 0x40 failed. Its own Fail Quest (0x66A9F0, a stage's flag) sets the two together,
// as FNV's does, and does nothing to a quest already completed or failed.
//
// A condition cannot ask either: FO4's GetStageDone (its command table entry at 0x2EEB390, the function a condition
// calls at +0x40, 0x59CBC0) also answers for stage 0xFFFF, which no quest has: 1 when the quest failed.
#include "condition.h"

#include "f4se/GameForms.h"
#include "f4se/PapyrusNativeFunctions.h"
#include "f4se_common/SafeWrite.h"

namespace condition {

namespace {

const char *EXTENDER_SCRIPT = "F3NV_Extender";
const size_t QUEST_FLAGS = 0xF4;
const UInt16 FAILED = 0x40;
const UInt16 FAILED_STAGE = 0xFFFF;
typedef bool (*Condition)(void *subject, void *param1, void *param2, float *result);
RelocAddr<void (*)(TESForm *, bool)> SetFailed(0x66A9F0);
RelocAddr<Condition> GetStageDone(0x59CBC0);
RelocPtr<uintptr_t> STAGE_DONE_CONDITION(0x2EEB3D0);

bool IsQuest(const TESForm *form) {
    return form && form->formType == kFormType_QUST;
}

bool Failed(const TESForm *quest) {
    return IsQuest(quest) && (*reinterpret_cast<const UInt16 *>(reinterpret_cast<const UInt8 *>(quest) + QUEST_FLAGS) & FAILED);
}

bool QuestFailed(StaticFunctionTag *, TESForm *quest) {
    return Failed(quest);
}

bool StageDoneOrFailed(void *subject, void *quest, void *stage, float *result) {
    if (UInt16(uintptr_t(stage)) != FAILED_STAGE) return GetStageDone(subject, quest, stage, result);
    *result = Failed(static_cast<TESForm *>(quest)) ? 1.0f : 0.0f;
    return true;
}

void FailQuest(StaticFunctionTag *, TESForm *quest) {
    if (IsQuest(quest)) SetFailed(quest, true);
}

}  // namespace

bool HookStageDone() {
    uintptr_t *slot = STAGE_DONE_CONDITION.GetPtr();
    bool found = *slot == GetStageDone.GetUIntPtr();
    if (found) SafeWrite64(uintptr_t(slot), uintptr_t(StageDoneOrFailed));
    _MESSAGE("failed quest conditions %s", found ? "hooked" : "not hooked (condition not found)");
    return found;
}

void RegisterQuestFail(VirtualMachine *vm) {
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, bool, TESForm *>(
        "QuestFailed", EXTENDER_SCRIPT, QuestFailed, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, void, TESForm *>(
        "FailQuest", EXTENDER_SCRIPT, FailQuest, vm));
    AnyThread(vm, {"QuestFailed"});
}

}  // namespace condition
