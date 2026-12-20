// F3NV: the player's activation cuts an NPC's passing hello and opens the talk, as in FO3/FNV
// (docs/fork/fo4_pipeline.md#hello-cut).
//
// Fallout4.exe 1.11.240. The player activating an NPC (0x655D60) first asks whether the NPC can talk (0xC81000, one
// call at 0x655DFE), which is no while the NPC speaks with its in-talk flag up (bit 0 of +0x440). That flag is for a
// talk under way, but the function starting any line to the player (0xC67F20) sets it for a passing hello too, so a
// press during the hello did nothing. The same activation already cuts a line said without the flag (a script's Say)
// and talks. So while the line spoken is of subtype Hello, the flag is dropped and the engine asked again: its other
// refusals stay, and a yes goes on to stop the line and pick the greeting. A greeting under way (subtype Greeting)
// keeps the flag, so a second press does not start it over. The activation still refuses an NPC sitting down or
// standing up (sit states other than 0, 3 and 7), silent or not; the hello then plays on.
#include "condition.h"

#include "f4se/GameForms.h"
#include "f4se/GameReferences.h"
#include "f4se_common/BranchTrampoline.h"

namespace condition {

namespace {

using CanTalkFn = bool (*)(Actor *);
using PkgFlagFn = UInt8 (*)(Actor *, UInt32);
using ActorTestFn = bool (*)(void *, UInt32, Actor *);
RelocAddr<CanTalkFn> CanTalk(0xC81000);
RelocAddr<PkgFlagFn> PackageFlagBlocked(0xC5C120);
RelocAddr<ActorTestFn> IsSneaking(0x1107B20);
RelocAddr<uintptr_t> CAN_TALK_CALL(0x655DFE);
// Passing-greeting driver (0xD11170): call to PackageFlagBlocked(actor, 0) at 0xD116BD. Returning 1 jumps to
// 0xD11808, skipping both HELLO (0xC67F20/0xC683F0) and the fall-through to IdleChatter (0xDABB60) while the player
// is sneaking (issue #56, D55).
RelocAddr<uintptr_t> GREETING_FLAG_CALL(0xD116BD);

// Actor: its AI process and talk flags. The process's high data; that one's line being spoken; the line's topic; the
// topic's subtype, Hello 0x58 as the engine looks it up (0x4F4F60).
const size_t ACTOR_PROCESS = 0x300, ACTOR_TALK_FLAGS = 0x440, PROCESS_HIGH = 0x10, HIGH_LINE = 0x438, LINE_TOPIC = 0x20,
             TOPIC_SUBTYPE = 0x32;
const UInt32 IN_TALK = 1;
const UInt16 HELLO = 0x58;

template <class T>
T &Field(void *base, size_t offset) {
    return *reinterpret_cast<T *>(static_cast<UInt8 *>(base) + offset);
}

// Whether the line `actor` is saying is a passing hello.
bool SayingHello(Actor *actor) {
    void *at = actor;
    for (size_t offset : {ACTOR_PROCESS, PROCESS_HIGH, HIGH_LINE, LINE_TOPIC}) {
        at = Field<void *>(at, offset);
        if (!at) return false;
    }
    return Field<UInt16>(at, TOPIC_SUBTYPE) == HELLO;
}

// The activation's test: a refusal while `actor` says a passing hello is asked again without the in-talk flag, which
// stays down when the answer is yes.
bool CanTalkOverHello(Actor *actor) {
    if (CanTalk(actor)) return true;
    UInt32 &flags = Field<UInt32>(actor, ACTOR_TALK_FLAGS);
    if (!(flags & IN_TALK) || !SayingHello(actor)) return false;
    flags &= ~IN_TALK;
    bool talks = CanTalk(actor);
    if (!talks) flags |= IN_TALK;
    _MESSAGE("hello of %08X: %s", actor->formID, talks ? "the player may talk over it" : "the NPC can't talk now");
    return talks;
}

UInt8 GreetingBlocked(Actor *actor, UInt32 flag) {
    if (actor && ConvertedActor(actor)) {
        auto *player = *g_player;
        if (player && IsSneaking(nullptr, 0, player)) return 1;
    }
    return PackageFlagBlocked(actor, flag);
}

}  // namespace

bool HookHello() {
    uintptr_t site = CAN_TALK_CALL.GetUIntPtr();
    bool found = CallsTarget(site, CanTalk.GetUIntPtr());
    bool hooked = found && g_branchTrampoline.Write5Call(site, uintptr_t(CanTalkOverHello));
    uintptr_t greetSite = GREETING_FLAG_CALL.GetUIntPtr();
    bool greetFound = CallsTarget(greetSite, PackageFlagBlocked.GetUIntPtr());
    bool greetHooked = greetFound && g_branchTrampoline.Write5Call(greetSite, uintptr_t(GreetingBlocked));
    _MESSAGE("hello cut by a talk %s, sneak greeting suppression %s",
             hooked ? "hooked" : found ? "not hooked" : "not hooked (call not found)",
             greetHooked ? "hooked" : greetFound ? "not hooked" : "not hooked (call not found)");
    return hooked && greetHooked;
}

}  // namespace condition
