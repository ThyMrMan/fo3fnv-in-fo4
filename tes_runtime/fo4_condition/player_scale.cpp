// The player's collision takes the player's scale, as in FO3 (row d79 of docs/fork/fo4_found_differences.md).
//
// Fallout4.exe 1.11.240. Building an actor's character controller (Actor::InitHavok 0xC5F600, ID 2229704) fills its
// setup in 0xCBFDB0 (ID 2230823), whose scale (setup +0x4C) sizes the capsule and every collision shape (0x1892DE0).
// An adult with the ActorTypeNPC keyword gets a fixed 1.0 there (0xCBFF05, the constant at 0x2929458); everyone
// else gets the reference's scale (0x4FF850, ID 2200892: ref scale x the NPC's height). Fallout3.exe gives every
// actor the reference's scale, so FO3's toddler (player.setscale 0.4) is small enough for Dad to walk past.
// That 1.0 load is redirected: the player answers the reference's scale while it is not 100%; everyone else, and the
// player at 100%, keep the 1.0.
//
// No rebuild is needed: TESObjectREFR::SetScale (0x4FF8C0, ID 2200893) already calls Actor::ResetHavokPhysics
// (vtable 0x121) when an actor's scale changes, which drops the controller (0xC5EF00) and builds it again through
// InitHavok, so a mid-game SetScale on the player re-runs the setup above.
#include "condition.h"

#include "f4se/GameReferences.h"
#include "f4se_common/BranchTrampoline.h"
#include "f4se_common/SafeWrite.h"

#include <cstring>

namespace condition {

namespace {

using ScaleFn = float (*)(TESObjectREFR *);
RelocAddr<ScaleFn> RefScale(0x4FF850);
RelocAddr<uintptr_t> ADULT_SCALE_LOAD(0xCBFF05);
// `movss xmm0, [1.0]` then `jmp` past the scale call; the load becomes `mov rcx, rsi` (the actor) and a call.
const UInt8 ADULT_SCALE_BYTES[] = {0xF3, 0x0F, 0x10, 0x05, 0x4B, 0x95, 0xC6, 0x01, 0xEB, 0x08};
UInt8 ACTOR_ARGUMENT[] = {0x48, 0x89, 0xF1};
// The reference's own scale, in percent (what SetScale stores and 0x4FF850 reads).
const size_t REF_SCALE_PERCENT = 0x108;
const UInt16 FULL_SCALE = 100;

// The controller scale of an adult human: the player's reference scale while it is not 100%, else FO4's 1.
float AdultControllerScale(TESObjectREFR *actor) {
    UInt16 percent = *reinterpret_cast<UInt16 *>(reinterpret_cast<UInt8 *>(actor) + REF_SCALE_PERCENT);
    if (actor != *g_player || percent == FULL_SCALE) return 1.0f;
    float scale = RefScale(actor);
    _MESSAGE("player collision scale %.2f", scale);
    return scale;
}

}  // namespace

bool HookPlayerScale() {
    uintptr_t site = ADULT_SCALE_LOAD.GetUIntPtr();
    bool found = !std::memcmp(reinterpret_cast<const void *>(site), ADULT_SCALE_BYTES, sizeof(ADULT_SCALE_BYTES));
    bool hooked = found && g_branchTrampoline.Write5Call(site + sizeof(ACTOR_ARGUMENT), uintptr_t(AdultControllerScale));
    if (hooked) SafeWriteBuf(site, ACTOR_ARGUMENT, sizeof(ACTOR_ARGUMENT));
    _MESSAGE("player collision scale %s", hooked ? "hooked" : found ? "not hooked" : "not hooked (load not found)");
    return hooked;
}

}  // namespace condition
