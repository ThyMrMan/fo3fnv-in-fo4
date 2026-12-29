// F3NV: a line a thing says (a loudspeaker, an intercom, a marker) plays to its end and runs its End fragment
// (docs/fork/fo4_pipeline.md#thing-lines, issue #686).
//
// Fallout4.exe 1.11.240. Papyrus Say and SayCustom jump (0x115CA8C, 0x115CB3E) to 0x1183550(speaker, topic, info,
// speak-as actor, target, in the player's head). For a speaker that is no actor it puts a DialogueItem (+0x20) into the
// speaker's extra data 0x71 and starts the first response (0x4F48A0: Begin fragment, voice, subtitle), once. What ends
// a response and starts the next, or runs the End fragment and takes the subtitle away, is the reference's dialogue
// update (virtual 0x288, 0x4F5120), called every frame. Only a scene's dialogue action (0x413AAF, 0x63ECDD) and the
// player's update for the reference the player is turned to (their process +0xBC, 0xD7F27F) call it for a thing, so a
// plain Say's line was left hanging. Here each thing saying a converted topic gets that call until its line is over.
//
// The End fragment is given the DialogueItem's speaker (+0x30): the speak-as actor, where the Begin fragment got the
// thing. It is set to the thing, so both run on it; each response has its voice file by then (0xBAD960).
#include "condition.h"

#include "f4se/GameReferences.h"
#include "f4se/PluginAPI.h"
#include "f4se/GameThreads.h"
#include "f4se_common/BranchTrampoline.h"

#include <algorithm>
#include <cstring>

namespace condition {

namespace {

using SayFn = void (*)(TESObjectREFR *speaker, TESForm *topic, TESForm *info, Actor *speakAs, TESObjectREFR *target,
                       bool inHead);
using ExtraDataFn = void *(*)(void *list, UInt8 type);
using UpdateDialogueFn = void (*)(TESObjectREFR *speaker, bool tellScene);

RelocAddr<SayFn> SayNative(0x1183550);
RelocAddr<ExtraDataFn> ExtraDataOf(0x2A0350);
RelocAddr<uintptr_t> SAY_JUMPS[] = {0x115CA8C, 0x115CB3E};
RelocPtr<UInt8 *> GameMain(0x32DD130);

const UInt8 DIALOGUE_EXTRA = 0x71;
const size_t EXTRA_LIST = 0x100, EXTRA_ITEM = 0x20, ITEM_SPEAKER = 0x30, UPDATE_DIALOGUE_SLOT = 0x288 / sizeof(void *),
             ACTOR_PROCESS = 0x300, PROCESS_TARGET = 0xBC, MAIN_MENU_MODE = 0x1D0;

std::mutex g_sayingLock;
std::vector<UInt32> g_saying;  // handles of the things whose line is not over

template <class T>
T &Field(void *base, size_t offset) {
    return *reinterpret_cast<T *>(static_cast<UInt8 *>(base) + offset);
}

// The dialogue data of `ref`'s line; null when none runs.
void *LineOf(TESObjectREFR *ref) {
    void *list = Field<void *>(ref, EXTRA_LIST);
    return list ? ExtraDataOf(list, DIALOGUE_EXTRA) : nullptr;
}

// Say, then remember a thing that said a converted topic.
void Say(TESObjectREFR *speaker, TESForm *topic, TESForm *info, Actor *speakAs, TESObjectREFR *target, bool inHead) {
    SayNative(speaker, topic, info, speakAs, target, inHead);
    if (!speaker || !topic || speaker->formType == Actor::kTypeID || !ConvertedPlugin(topic)) return;
    void *line = LineOf(speaker);
    if (!line) return;
    if (void *item = Field<void *>(line, EXTRA_ITEM)) Field<TESObjectREFR *>(item, ITEM_SPEAKER) = speaker;
    UInt32 handle = 0;
    CreateHandleByREFR(handle, speaker);
    std::lock_guard<std::mutex> hold(g_sayingLock);
    if (handle && std::find(g_saying.begin(), g_saying.end(), handle) == g_saying.end()) g_saying.push_back(handle);
}

// Whether the game updates the line of `handle`'s reference itself: the player is turned to it.
bool GameUpdates(UInt32 handle) {
    void *process = *g_player ? Field<void *>(*g_player, ACTOR_PROCESS) : nullptr;
    return process && Field<UInt32>(process, PROCESS_TARGET) == handle;
}

// One frame of every remembered line; the ones over are forgotten.
void UpdateLines() {
    std::vector<UInt32> saying;
    {
        std::lock_guard<std::mutex> hold(g_sayingLock);
        saying = g_saying;
    }
    UInt8 *main = *GameMain;
    if (saying.empty() || !main || main[MAIN_MENU_MODE]) return;
    for (UInt32 handle : saying) {
        UInt32 asked = handle;
        NiPointer<TESObjectREFR> speaker;
        if (LookupREFRByHandle(asked, speaker) && speaker && LineOf(speaker)) {
            TESObjectREFR *ref = speaker;
            if (!GameUpdates(handle)) (*reinterpret_cast<UpdateDialogueFn **>(ref))[UPDATE_DIALOGUE_SLOT](ref, false);
            continue;
        }
        std::lock_guard<std::mutex> hold(g_sayingLock);
        g_saying.erase(std::remove(g_saying.begin(), g_saying.end(), handle), g_saying.end());
    }
}

class LinesTask : public ITaskDelegate {
public:
    void Run() override { UpdateLines(); }
};

// Whether the jump instruction at `site` still goes to `target`.
bool JumpsTo(uintptr_t site, uintptr_t target) {
    auto *jump = reinterpret_cast<const UInt8 *>(site);
    SInt32 rel;
    std::memcpy(&rel, jump + 1, sizeof(rel));
    return jump[0] == 0xE9 && site + 5 + rel == target;
}

}  // namespace

bool HookThingLines(void *taskInterface) {
    static LinesTask task;
    auto *tasks = static_cast<F4SETaskInterface *>(taskInterface);
    bool hooked = tasks && tasks->interfaceVersion >= 2;
    for (auto &jump : SAY_JUMPS) {
        uintptr_t site = jump.GetUIntPtr();
        hooked = hooked && JumpsTo(site, SayNative.GetUIntPtr()) &&
                 g_branchTrampoline.Write5Branch(site, uintptr_t(Say));
    }
    if (hooked) tasks->AddTaskPermanent(&task);
    _MESSAGE("lines said by things %s", hooked ? "hooked" : "not hooked");
    return hooked;
}

void ResetThingLines() {
    std::lock_guard<std::mutex> hold(g_sayingLock);
    g_saying.clear();
}

}  // namespace condition
