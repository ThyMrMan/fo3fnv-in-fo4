// A converted quest started again keeps what it did (docs/reference/fallout_quests.md#started-again).
//
// FO3/FNV's StartQuest, and a SetStage on a stopped quest, only set the quest's running bit. Fallout4.exe 1.11.240
// clears the quest first (0x66BB30): its done stages, current stage, objectives, said-once lines and the completed and
// failed marks. Three places call that: ResetQuest's native (0x1185E50), the console's (0x5D6540) and every start
// (0x7FF280). Only the last is changed, and only for a converted quest that ran before (+0x2B6, which the engine sets
// right after the first start and saves).
#include "condition.h"

#include "f4se/GameForms.h"
#include "f4se/PapyrusNativeFunctions.h"
#include "f4se_common/BranchTrampoline.h"

namespace condition {

namespace {

const char *EXTENDER_SCRIPT = "F3NV_Extender";
const size_t QUEST_FLAGS = 0xF4, RAN_BEFORE = 0x2B6;
const UInt16 RUNNING = 0x01, COMPLETED = 0x02, REPEATED_STAGES = 0x08;
RelocAddr<void (*)(TESForm *)> ClearQuest(0x66BB30);
RelocAddr<uintptr_t> START_CLEARS(0x7FF2D9);

void ClearNewQuest(TESForm *quest) {
    if (!HitField<UInt8>(quest, RAN_BEFORE) || !ConvertedPlugin(quest)) ClearQuest(quest);
}

// Whether a stage set on `quest` leaves it stopped, by FO3/FNV's rule: it is stopped, completed and repeats no stages.
bool QuestOver(StaticFunctionTag *, TESForm *quest) {
    return quest && quest->formType == kFormType_QUST &&
           (HitField<UInt16>(quest, QUEST_FLAGS) & (RUNNING | COMPLETED | REPEATED_STAGES)) == COMPLETED;
}

}  // namespace

bool HookQuestRestart() {
    uintptr_t site = START_CLEARS.GetUIntPtr();
    bool found = CallsTarget(site, ClearQuest.GetUIntPtr());
    bool hooked = found && g_branchTrampoline.Write5Call(site, uintptr_t(ClearNewQuest));
    _MESSAGE("quests started again %s", hooked ? "hooked" : found ? "not hooked" : "not hooked (call not found)");
    return hooked;
}

void RegisterQuestRestart(VirtualMachine *vm) {
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, bool, TESForm *>(
        "QuestOver", EXTENDER_SCRIPT, QuestOver, vm));
    AnyThread(vm, {"QuestOver"});
}

}  // namespace condition
