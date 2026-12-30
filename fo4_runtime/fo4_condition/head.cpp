// A crippled head costs the Perception FO3/FNV take, not all of it (docs/reference/fallout_injury.md#head-perception).
//
// As a head's PerceptionCondition reaches 0, Fallout4.exe 1.11.240 (0xCCB130) damages the actor's Perception by its
// whole permanent value (0xCCB2BE to 0xCCB2DC) and blurs the player's view. FO3's handler (f3_decomp 0x717DC0) takes
// none: the source's own spell takes 4 (GenericScript's PlayerConcussed, converted). A jump over the damage leaves
// only that. The blur stays, and so does the heal, which gives back what an older save has lost.
#include "condition.h"

#include "f4se_common/SafeWrite.h"

#include <cstring>

namespace condition {

namespace {

RelocAddr<uintptr_t> HEAD_DAMAGE(0xCCB2BE);
// mov rdx, rdi / call [rbx+10h] (the permanent Perception), and the last call of the damage, [rbx+30h].
const UInt8 DAMAGE_START[] = {0x48, 0x8B, 0xD7, 0xFF, 0x53, 0x10}, DAMAGE_END[] = {0xFF, 0x53, 0x30};
const size_t END_AT = 0x1C;
// jmp short, past the last call.
UInt8 SKIP[] = {0xEB, UInt8(END_AT + sizeof(DAMAGE_END) - 2)};

}  // namespace

bool HookHead() {
    uintptr_t site = HEAD_DAMAGE.GetUIntPtr();
    auto *code = reinterpret_cast<const UInt8 *>(site);
    bool found = !std::memcmp(code, DAMAGE_START, sizeof(DAMAGE_START)) &&
                 !std::memcmp(code + END_AT, DAMAGE_END, sizeof(DAMAGE_END));
    if (found) SafeWriteBuf(site, SKIP, sizeof(SKIP));
    _MESSAGE("crippled head keeps its Perception: %s", found ? "patched" : "not patched (code not found)");
    return found;
}

}  // namespace condition
