// F3NV: FO3/FNV SetForceSneak and GetForceSneak (docs/fork/script_markers.md#setforcesneak, issue #945).
//
// Fallout4.exe 1.11.240. Each update outside combat (0xC648A0) the game makes an actor sneak or stand as it should: it
// sneaks for a flag of its own (Actor +0x130 bit 30), for a sneaking package, or after a sneaking player it follows.
// The game's script commands SetForceSneak (0x5CE250) and GetForceSneak (0x5CE1B0) set and read that flag and nothing
// else; Papyrus has only StartSneaking, which the next update undoes.
#include "condition.h"

#include "f4se/GameReferences.h"
#include "f4se/PapyrusNativeFunctions.h"

namespace condition {

namespace {

const char *EXTENDER_SCRIPT = "F3NV_Extender";
const UInt32 FORCE_SNEAK = 1u << 30;

UInt32 &MoveFlags(Actor *actor) { return *reinterpret_cast<UInt32 *>(reinterpret_cast<char *>(actor) + 0x130); }

void ForceSneak(StaticFunctionTag *, Actor *actor, bool sneak) {
    if (actor) MoveFlags(actor) = sneak ? MoveFlags(actor) | FORCE_SNEAK : MoveFlags(actor) & ~FORCE_SNEAK;
}

bool SneakForced(StaticFunctionTag *, Actor *actor) { return actor && (MoveFlags(actor) & FORCE_SNEAK) != 0; }

}  // namespace

void RegisterSneak(VirtualMachine *vm) {
    vm->RegisterFunction(
        new NativeFunction2<StaticFunctionTag, void, Actor *, bool>("ForceSneak", EXTENDER_SCRIPT, ForceSneak, vm));
    vm->RegisterFunction(
        new NativeFunction1<StaticFunctionTag, bool, Actor *>("SneakForced", EXTENDER_SCRIPT, SneakForced, vm));
}

}  // namespace condition
