// What a converted poll asks before its body: is a menu open, is the player talking, is its reference live. Answered on
// the script's own thread (docs/reference/fallout_script_timing.md#busy, issues #325 and #48).
//
// Fallout4.exe 1.11.240, all plain reads:
// - Utility.IsInMenuMode (0x118F700): Main (0x32DD130) +0x1D0. UI.IsMenuOpen: UI's own lookup (0x1A80320), under its lock.
// - A line that starts another scene as it ends (TESTopicInfo, 0x69F9E0) sets MenuTopicManager's bLeaveMenuOpen (+0x52)
//   when both scenes have player dialogue. The old scene then ends and takes itself from the player and the speaker
//   (0x639BF0); the new one gives itself to both in its first update, and clears the flag next (0x6367A1). So a talk
//   between two scenes is bMenuOpen (+0x4C) with bLeaveMenuOpen, and nobody has a scene then.
// - ObjectReference.GetParentCell (0x11814C0): +0xB8. Cell.IsAttached (0x114CA50): +0x44 is 8. Is3DLoaded (0x1158290):
//   the reference's virtual 140.
#include "condition.h"

#include "f4se/GameForms.h"
#include "f4se/GameHandle.h"
#include "f4se/GameMenus.h"
#include "f4se/GameReferences.h"
#include "f4se/PapyrusNativeFunctions.h"

#include <atomic>

namespace condition {

namespace {

const char *BUSY_SCRIPT = "F3NV_Busy";

RelocPtr<UInt8 *> GameMain(0x32DD130);
RelocPtr<UInt8 *> TopicManager(0x30E6E50);
const size_t MAIN_MENU_MODE = 0x1D0, MANAGER_MENU_OPEN = 0x4C, MANAGER_LEAVE_OPEN = 0x52, CELL_STATE = 0x44;
const UInt8 CELL_ATTACHED = 8;

// Now's answer: a menu is open, the player talks, or neither is sure and the rest is a ticket for Quiet.
const UInt32 MENU = 1, TALKS = 2, TICKET = 4, TICKETS = 0x0FFFFFFF;

// The speaker of the talk's last line (a reference handle), and the ticket under which scripts still have to say
// whether its talk is over; 0 once they said so.
std::atomic<UInt32> g_talker{0}, g_ticket{1}, g_lastTicket{1};

void Ask() {
    g_ticket = g_lastTicket.fetch_add(1) % TICKETS + 1;
}

// Whether the talk is between two of its scenes.
bool ChangingScene() {
    UInt8 *manager = *TopicManager;
    return manager && manager[MANAGER_MENU_OPEN] && manager[MANAGER_LEAVE_OPEN];
}

// Whether the player and the talk's speaker are in the same scene.
bool SharedScene() {
    PlayerCharacter *player = *g_player;
    BGSScene *scene = player ? player->GetCurrentScene() : nullptr;
    UInt32 handle = g_talker;
    if (!scene || !handle) return false;
    NiPointer<TESObjectREFR> speaker;
    return LookupREFRByHandle(handle, speaker) && speaker && speaker->GetCurrentScene() == scene;
}

// Papyrus: MENU and TALKS, or MENU and a ticket when only the scripts know whether the talk is over (its speaker is in
// no scene with the player, or a save was loaded). The flag is read again last, as a change may begin meanwhile.
SInt32 Now(StaticFunctionTag *) {
    UInt32 menu = AnyMenuOpen() ? MENU : 0, ticket = g_ticket;
    if (!ticket) return menu;
    return menu | (ChangingScene() || SharedScene() || ChangingScene() ? TALKS : ticket * TICKET);
}

// Papyrus: a line in the player's dialogue began, said by `speaker`.
void Talk(StaticFunctionTag *, TESObjectREFR *speaker) {
    UInt32 handle = 0;
    if (speaker) CreateHandleByREFR(handle, speaker);
    g_talker = handle;
    Ask();
}

// Papyrus: no speaker is remembered since `now`, an answer of Now; nothing when a line began after it.
void Quiet(StaticFunctionTag *, SInt32 now) {
    UInt32 ticket = UInt32(now) / TICKET;
    if (ticket) g_ticket.compare_exchange_strong(ticket, 0);
}

// Papyrus: TES4Polyfill.SafeGameModeGate, whether `ref` is in the world, in an attached cell or with its 3D loaded.
bool Live(StaticFunctionTag *, TESObjectREFR *ref) {
    auto *cell = ref ? reinterpret_cast<UInt8 *>(ref->parentCell) : nullptr;
    return cell && (cell[CELL_STATE] == CELL_ATTACHED || ref->GetObjectRootNode());
}

}  // namespace

// TES4Polyfill.InMenuMode: a pausing menu, or one of those FO4 does not count as one.
bool AnyMenuOpen() {
    static BSFixedString menus[] = {"SleepWaitMenu", "SPECIALMenu", "LevelUpMenu", "LooksMenu"};
    UInt8 *main = *GameMain;
    if (main && main[MAIN_MENU_MODE]) return true;
    UI *ui = *g_ui;
    for (BSFixedString &menu : menus)
        if (ui && ui->IsMenuOpen(menu)) return true;
    return false;
}

void ResetBusy() {
    g_talker = 0;
    Ask();
}

void RegisterBusy(VirtualMachine *vm) {
    vm->RegisterFunction(new NativeFunction0<StaticFunctionTag, SInt32>("Now", BUSY_SCRIPT, Now, vm));
    vm->RegisterFunction(
        new NativeFunction1<StaticFunctionTag, void, TESObjectREFR *>("Talk", BUSY_SCRIPT, Talk, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, void, SInt32>("Quiet", BUSY_SCRIPT, Quiet, vm));
    vm->RegisterFunction(
        new NativeFunction1<StaticFunctionTag, bool, TESObjectREFR *>("Live", BUSY_SCRIPT, Live, vm));
    for (const char *name : {"Now", "Talk", "Quiet", "Live"})
        vm->SetFunctionFlags(BUSY_SCRIPT, name, IFunction::kFunctionFlag_NoWait);
}

}  // namespace condition
