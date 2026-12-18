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
RelocAddr<CanTalkFn> CanTalk(0xC81000);
RelocAddr<uintptr_t> CAN_TALK_CALL(0x655DFE);

// Issue #147 diagnostic: log why PlayerCharacter::ActivatePickRef (0xD69B80, called at 0xD69A3A from
// PlayerCharacter::Activate 0xD698A0) returned false on an Actor, without changing its behavior.
using ActivatePickFn = bool (*)(Actor *, TESObjectREFR **);
using ExtraFlagFn = bool (*)(void *, UInt32);
using OpenCloseFn = UInt32 *(*)(void *, UInt32 *);
using CamStateFn = bool (*)(void *, UInt32);
RelocAddr<ActivatePickFn> ActivatePickRef(0xD69B80);
RelocAddr<uintptr_t> ACTIVATE_PICK_CALL(0xD69A3A);
RelocAddr<ExtraFlagFn> HasExtraFlag(0x28EE30);
RelocAddr<OpenCloseFn> OpenCloseRef(0x284B00);
RelocAddr<CamStateFn> IsInCameraState(0x102B5C0);
RelocPtr<void *> PLAYER_CONTROLS(0x31F0B80);
RelocPtr<void *> PLAYER_CAMERA(0x30E6E58);
const size_t PLAYER_CMD_ACTOR = 0xB1C, PLAYER_FLAGS_DFE = 0xDFE, CONTROLS_TOGGLE_POV = 0x8A, REF_EXTRA_LIST = 0x100;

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

// Diagnostic wrapper for ActivatePickRef: passes through unchanged; when an Actor activation returns false, logs the
// early-exit gates in ActivatePickRef (0xD69B80) and ActivateRef (0x5144B0) for issue #147.
bool TraceActivatePick(Actor *player, TESObjectREFR **targetPtr) {
    TESObjectREFR *target = targetPtr ? *targetPtr : nullptr;
    bool ok = ActivatePickRef(player, targetPtr);
    if (!ok && player && target && target->formType == Actor::kTypeID) {
        UInt32 aiPkg = (Field<UInt8>(player, PLAYER_FLAGS_DFE) >> 1) & 1;
        void *controls = *PLAYER_CONTROLS;
        UInt32 togglePOV = controls ? Field<UInt8>(controls, CONTROLS_TOGGLE_POV) : 0;
        void *camera = *PLAYER_CAMERA;
        UInt32 cam5 = camera && IsInCameraState(camera, 5) ? 1 : 0;
        UInt32 cmd = Field<UInt32>(player, PLAYER_CMD_ACTOR);
        void *extra = Field<void *>(target, REF_EXTRA_LIST);
        UInt32 f1 = extra && HasExtraFlag(extra, 1) ? 1 : 0;
        UInt32 f2 = extra && HasExtraFlag(extra, 2) ? 1 : 0;
        UInt32 f8 = extra && HasExtraFlag(extra, 8) ? 1 : 0;
        UInt32 openClose = 0;
        if (extra) OpenCloseRef(extra, &openClose);
        _MESSAGE("activate refused on %08X: aiPkg=%u togglePOV=%u cam5=%u cmd=%08X flags(1/2/8)=%u/%u/%u openClose=%08X",
                 target->formID, aiPkg, togglePOV, cam5, cmd, f1, f2, f8, openClose);
    }
    return ok;
}

}  // namespace

bool HookHello() {
    uintptr_t site = CAN_TALK_CALL.GetUIntPtr();
    bool found = CallsTarget(site, CanTalk.GetUIntPtr());
    bool hooked = found && g_branchTrampoline.Write5Call(site, uintptr_t(CanTalkOverHello));
    _MESSAGE("hello cut by a talk %s", hooked ? "hooked" : found ? "not hooked" : "not hooked (call not found)");
    uintptr_t pick = ACTIVATE_PICK_CALL.GetUIntPtr();
    bool pickFound = CallsTarget(pick, ActivatePickRef.GetUIntPtr());
    bool pickHooked = pickFound && g_branchTrampoline.Write5Call(pick, uintptr_t(TraceActivatePick));
    _MESSAGE("activate refusal trace %s",
             pickHooked ? "hooked" : pickFound ? "not hooked" : "not hooked (call not found)");
    return hooked;
}

}  // namespace condition
