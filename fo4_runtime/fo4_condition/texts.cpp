// F3NV: JIP LN's changes to the game's texts: a form's description, a message that shows nothing and an objective's
// text (docs/fork/nvse_script_language.md#texts).
//
// Fallout4.exe 1.11.240. A description is not kept in memory: TESDescription::Get (0x30EA10) reads it from the plugin
// file each time, for the menus, F4SE's Form.GetDescription and Message.Show (0x1114F30) alike. Its entry is hooked:
// a description in g_texts is answered from there, the rest as before. A message that is not a box (flag 1 of +0x78)
// shows nothing when its text is empty, so disabling one clears that flag and empties the text. As in JIP, neither
// outlives the game, and the mods set them again at each load.
#include "condition.h"

#include "f4se/GameForms.h"
#include "f4se/GameFormComponents.h"
#include "f4se/GameRTTI.h"
#include "f4se/PapyrusArgs.h"
#include "f4se/PapyrusNativeFunctions.h"
#include "f4se_common/BranchTrampoline.h"

#include <atomic>
#include <cstring>
#include <mutex>
#include <string>
#include <unordered_map>

namespace condition {

namespace {

const char *EXTENDER_SCRIPT = "F3NV_Extender";

using GetTextFn = void (*)(TESDescription *, BSString *, TESForm *);
using SetTextFn = bool (*)(BSString *, const char *, UInt32);
RelocAddr<uintptr_t> GET_DESCRIPTION(0x30EA10);
RelocAddr<SetTextFn> SetText(0x1E64F0);
// push rsi / push rdi / push r15 / sub rsp, 40h: whole instructions, and room for a branch.
const UInt8 GET_ENTRY[] = {0x40, 0x56, 0x57, 0x41, 0x57, 0x48, 0x83, 0xEC, 0x40};
const size_t MESSAGE_FLAGS = 0x78;
const UInt32 MESSAGE_BOX = 1;
// TESQuest's objectives; an objective's display text, its index, and the length of a localized text's "<ID=xxxxxxxx>".
const size_t QUEST_OBJECTIVES = 0x118, OBJECTIVE_INDEX = 0x1C, TEXT_ID = 13;

struct Text {
    std::string text;
    bool set = false, disabled = false, box = false;
};

std::mutex g_textLock;
std::unordered_map<const TESDescription *, Text> g_texts;
std::atomic<bool> g_anyText{false};
GetTextFn g_getText = nullptr;

// ---- Descriptions ----

void DescriptionText(TESDescription *description, BSString *out, TESForm *parent) {
    if (g_anyText) {
        std::lock_guard<std::mutex> hold(g_textLock);
        auto found = g_texts.find(description);
        if (found != g_texts.end() && (found->second.set || found->second.disabled)) {
            SetText(out, found->second.disabled ? "" : found->second.text.c_str(), 0);
            return;
        }
    }
    g_getText(description, out, parent);
}

bool SetFormDescription(StaticFunctionTag *, TESForm *form, BSFixedString text) {
    auto *description = form ? DYNAMIC_CAST(form, TESForm, TESDescription) : nullptr;
    if (!description || !g_getText) return false;
    std::lock_guard<std::mutex> hold(g_textLock);
    Text &kept = g_texts[description];
    kept.text = text.c_str() ? text.c_str() : "";
    kept.set = g_anyText = true;
    return true;
}

// ---- Messages ----

TESDescription *MessageText(TESForm *form) {
    return form && form->formType == kFormType_MESG ? DYNAMIC_CAST(form, TESForm, TESDescription) : nullptr;
}

void DisableMessage(TESForm *form, bool disabled) {
    TESDescription *description = MessageText(form);
    if (!description || !g_getText) return;
    auto &flags = *reinterpret_cast<UInt32 *>(reinterpret_cast<UInt8 *>(form) + MESSAGE_FLAGS);
    std::lock_guard<std::mutex> hold(g_textLock);
    Text &kept = g_texts[description];
    if (kept.disabled == disabled) return;
    kept.disabled = disabled;
    g_anyText = true;
    if (disabled) kept.box = flags & MESSAGE_BOX;
    flags = (flags & ~MESSAGE_BOX) | (!disabled && kept.box ? MESSAGE_BOX : 0);
}

// `form` is a message, or a list of them.
void SetMessageDisabled(StaticFunctionTag *, TESForm *form, bool disabled) {
    auto *list = form ? DYNAMIC_CAST(form, TESForm, BGSListForm) : nullptr;
    for (UInt32 i = 0; list && i < list->forms.count; ++i) DisableMessage(list->forms.entries[i], disabled);
    if (!list) DisableMessage(form, disabled);
}

bool GetMessageDisabled(StaticFunctionTag *, TESForm *form) {
    std::lock_guard<std::mutex> hold(g_textLock);
    auto found = g_texts.find(MessageText(form));
    return found != g_texts.end() && found->second.disabled;
}

// ---- Objectives ----

// The text's string ID stays in front: the game drops that much of a localized text before showing it.
bool SetObjectiveText(StaticFunctionTag *, TESForm *quest, SInt32 index, BSFixedString text) {
    if (!quest || quest->formType != kFormType_QUST) return false;
    auto &objectives = *reinterpret_cast<tArray<UInt8 *> *>(reinterpret_cast<UInt8 *>(quest) + QUEST_OBJECTIVES);
    for (UInt32 i = 0; i < objectives.count; ++i) {
        UInt8 *objective = objectives.entries[i];
        if (!objective || *reinterpret_cast<UInt16 *>(objective + OBJECTIVE_INDEX) != index) continue;
        auto *shown = reinterpret_cast<BSFixedString *>(objective);
        std::string old = shown->c_str() ? shown->c_str() : "";
        std::string made = old.compare(0, 4, "<ID=") ? "" : old.substr(0, TEXT_ID);
        CALL_MEMBER_FN(shown, Set)((made + (text.c_str() ? text.c_str() : "")).c_str());
        return true;
    }
    return false;
}

}  // namespace

bool HookDescriptions() {
    uintptr_t entry = GET_DESCRIPTION.GetUIntPtr();
    bool found = !std::memcmp(reinterpret_cast<const void *>(entry), GET_ENTRY, sizeof(GET_ENTRY));
    uintptr_t original = found ? LoadStub(GET_ENTRY, sizeof(GET_ENTRY), entry + sizeof(GET_ENTRY)) : 0;
    g_getText = reinterpret_cast<GetTextFn>(original);
    if (original && !g_branchTrampoline.Write5Branch(entry, uintptr_t(DescriptionText))) g_getText = nullptr;
    _MESSAGE("form descriptions %s", g_getText ? "hooked" : "not hooked");
    return g_getText != nullptr;
}

void RegisterTexts(VirtualMachine *vm) {
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, bool, TESForm *, BSFixedString>(
        "SetFormDescription", EXTENDER_SCRIPT, SetFormDescription, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, void, TESForm *, bool>(
        "SetMessageDisabled", EXTENDER_SCRIPT, SetMessageDisabled, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, bool, TESForm *>(
        "GetMessageDisabled", EXTENDER_SCRIPT, GetMessageDisabled, vm));
    vm->RegisterFunction(new NativeFunction3<StaticFunctionTag, bool, TESForm *, SInt32, BSFixedString>(
        "SetObjectiveText", EXTENDER_SCRIPT, SetObjectiveText, vm));
    AnyThread(vm, {"SetFormDescription", "SetMessageDisabled", "GetMessageDisabled"});
}

}  // namespace condition
