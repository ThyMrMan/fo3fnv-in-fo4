// F3NV: why a random chat between two NPCs ends as it begins (issue #819; docs/fork/fo4_pipeline.md#chat-refused).
// Changes nothing: it only logs.
//
// Fallout4.exe 1.11.240. Two NPCs who can chat (0xCFF2D0, asked both ways by 0xD2BD40) raise the Actor Dialogue event,
// and the Story Manager starts a chat quest. Its scene asks the same function once more for its first actor as it is
// about to start (0x637D60, run by 0x636F20). A no there asks for the scene's end (0x100000 of its run flags) but does
// not keep it from starting, so the chat begins, says nothing and ends one frame later. The three calls are passed on
// as they are; a chat that starts and one that is refused each get a line, a refusal with every test it failed.
#include "condition.h"

#include "f4se/GameReferences.h"
#include "f4se_common/BranchTrampoline.h"

#include <cmath>
#include <unordered_map>

namespace condition {

namespace {

using CanChatFn = bool (*)(void *process, Actor *target, Actor *speaker, bool seen);
using SetUpFn = void (*)(TESForm *scene);
using ActorTestFn = bool (*)(Actor *);
using PackageTestFn = UInt8 (*)(Actor *, UInt32 flag);
using PackageTypeFn = bool (*)(void *package);
using DistanceFn = float (*)(TESObjectREFR *, TESObjectREFR *, bool, bool, bool);
using RefFn = void *(*)(void *);
RelocAddr<CanChatFn> CanChat(0xCFF2D0);
RelocAddr<SetUpFn> SetUpChat(0x637D60);
RelocAddr<ActorTestFn> InCombat(0xCD0290);
RelocAddr<ActorTestFn> PlayerInTalk(0xD70000);
RelocAddr<PackageTestFn> PackageBars(0xC5C120);
RelocAddr<PackageTypeFn> Interrupts(0x75D350);
RelocAddr<DistanceFn> DistanceSquared(0x517730);
RelocPtr<float> g_now(0x3300990);
RelocAddr<uintptr_t> SET_UP_CALL(0x636F42), START_CALL(0x637F37), EVENT_CALL(0xD2BE0D);

// Actor: its process, talk flags (may chat in bit 13), cell (indoors in bit 0 of its flags) and ActorState, whose
// function 0x120 gives the sit state (0 standing, 3 sitting, 7 asleep). Process: middle high data (who commands it),
// high data (a line being said, the wait for the player) and package. BGSScene: its run flags.
const size_t PROCESS = 0x300, TALK_FLAGS = 0x43C, CELL = 0xB8, CELL_FLAGS = 0x40, STATE = 0x128, SIT_STATE = 0x120;
const size_t MIDDLE_HIGH = 0x08, HIGH = 0x10, PACKAGE = 0x20, GET_3D = 0x460;
const size_t COMMANDER = 0x3B8, SAYING = 0x570, AWARE_TIMER = 0x3F8, RUN_FLAGS = 0x28;
const UInt32 MAY_CHAT = 1 << 13, END_ASKED = 0x100000, CHATS = 1;
const float PLAYER_RANGE = 3000.0f, FLOOR_HEIGHT = 90.0f;

std::mutex g_askLock;
// When each NPC was last found able to answer a chat; the chat under way in SetUpChat, and whether it got to asking.
std::unordered_map<UInt32, float> g_asked;
TESForm *g_scene = nullptr;
bool g_reached = false;

void *At(void *base, size_t offset) {
    return base ? HitField<void *>(base, offset) : nullptr;
}

int SitState(Actor *actor) {
    void *state = reinterpret_cast<UInt8 *>(actor) + STATE;
    return HitField<int (*)(void *)>(HitField<void *>(state, 0), SIT_STATE)(state);
}

// The tests of 0xCFF2D0 and of its 0xC72850 that `speaker` and `target` fail now, in the order they are made.
std::string Failed(Actor *target, Actor *speaker) {
    void *process = At(speaker, PROCESS), *high = At(process, HIGH), *package = At(process, PACKAGE);
    void *cell = At(speaker, CELL);
    int sit = SitState(speaker);
    bool indoors = cell && (HitField<UInt32>(cell, CELL_FLAGS) & 1);
    const std::pair<bool, const char *> tests[] = {
        {!(HitField<UInt32>(target, TALK_FLAGS) & MAY_CHAT), "listener may not chat"},
        {!(HitField<UInt32>(speaker, TALK_FLAGS) & MAY_CHAT), "speaker may not chat"},
        {InCombat(target), "listener fights"},
        {InCombat(speaker), "speaker fights"},
        {PackageBars(target, CHATS) != 0, "listener's package bars chats"},
        {PlayerInTalk(*g_player), "the player talks"},
        {SitState(target) == 7, "listener sleeps"},
        {!HitField<RefFn>(HitField<void *>(speaker, 0), GET_3D)(speaker), "speaker not drawn"},
        {!high || HitField<UInt8>(high, SAYING) != 0, "speaker is saying a line"},
        {indoors && std::fabs(speaker->pos.z - target->pos.z) >= FLOOR_HEIGHT, "on two floors"},
        {!package, "speaker has no package"},
        {PackageBars(speaker, CHATS) != 0, "speaker's package bars chats"},
        {sit != 0 && sit != 3, "speaker is sitting down or getting up"},
        {package && Interrupts(package), "speaker's package interrupts"},
        {high && HitField<float>(high, AWARE_TIMER) > 0.0f, "speaker waits for the player"},
        {DistanceSquared(*g_player, speaker, false, false, true) > PLAYER_RANGE * PLAYER_RANGE, "far from the player"},
        {At(process, MIDDLE_HIGH) && HitField<UInt32>(At(process, MIDDLE_HIGH), COMMANDER) != 0, "speaker is commanded"},
    };
    std::string out;
    for (auto &test : tests)
        if (test.first) out += (out.empty() ? "" : ", ") + std::string(test.second);
    return out.empty() ? "no test found" : out;
}

// The event's second question, whose speaker is the chat's listener: note when it was a yes.
bool AskForEvent(void *process, Actor *target, Actor *speaker, bool seen) {
    bool can = CanChat(process, target, speaker, seen);
    if (can) {
        std::lock_guard<std::mutex> hold(g_askLock);
        g_asked[target->formID] = *g_now;
    }
    return can;
}

// The scene's question as it starts.
bool AskForStart(void *process, Actor *target, Actor *speaker, bool seen) {
    bool can = CanChat(process, target, speaker, seen);
    float asked = -1.0f;
    {
        std::lock_guard<std::mutex> hold(g_askLock);
        auto found = g_asked.find(speaker->formID);
        if (found != g_asked.end()) asked = *g_now - found->second;
    }
    g_reached = true;
    _MESSAGE("chat %08X of %08X to %08X %s; asked for %.2f s before, %.0f apart", g_scene ? g_scene->formID : 0,
             speaker->formID, target->formID, can ? "starts" : ("refused: " + Failed(target, speaker)).c_str(), asked,
             std::sqrt(DistanceSquared(speaker, target, false, false, true)));
    return can;
}

// A scene about to start: when it is a random chat, the game's set-up of it.
void SetUp(TESForm *scene) {
    bool ended = HitField<UInt32>(scene, RUN_FLAGS) & END_ASKED;
    g_scene = scene, g_reached = false;
    SetUpChat(scene);
    g_scene = nullptr;
    if (!ended && !g_reached && (HitField<UInt32>(scene, RUN_FLAGS) & END_ASKED))
        _MESSAGE("chat %08X refused unasked: an actor is gone, not drawn or already in a talk", scene->formID);
}

}  // namespace

bool TraceChats() {
    uintptr_t setUp = SET_UP_CALL.GetUIntPtr(), start = START_CALL.GetUIntPtr(), event = EVENT_CALL.GetUIntPtr();
    bool found = CallsTarget(setUp, SetUpChat.GetUIntPtr()) && CallsTarget(start, CanChat.GetUIntPtr()) &&
                 CallsTarget(event, CanChat.GetUIntPtr());
    bool hooked = found && g_branchTrampoline.Write5Call(setUp, uintptr_t(SetUp)) &&
                  g_branchTrampoline.Write5Call(start, uintptr_t(AskForStart)) &&
                  g_branchTrampoline.Write5Call(event, uintptr_t(AskForEvent));
    _MESSAGE("random chat trace %s", hooked ? "hooked" : found ? "not hooked" : "not hooked (calls not found)");
    return hooked;
}

}  // namespace condition
