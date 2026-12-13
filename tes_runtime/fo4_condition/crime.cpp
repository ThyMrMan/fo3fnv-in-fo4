// Only the player assaults, as in FO3/FNV (docs/fork/fo4_pipeline.md#player-crimes).
//
// Fallout4.exe 1.11.240. An assault (0xC6DAB0: the victim, the attacker) is a crime whoever the attacker is: the
// victim's crime faction is alarmed and every member within iCrimeAlarmRecDistance fights the attacker, whatever its
// Assistance. FO3/FNV's attack alarm runs for the player only (FalloutNV.exe 0x8C0460). An assault is no crime when the
// victim is already hostile to the attacker, asked by the one call at 0xC6DB4F (0xC7B260: the actor, the other, the
// mode). That call is redirected: it also answers yes when the attacker is not the player and the victim's crime
// faction (0xC688C0) is a converted plugin's, so vanilla's people keep FO4's rule. The murder alarm (0xC6E170) asks for
// the player itself.
#include "condition.h"

#include "f4se/GameReferences.h"
#include "f4se_common/BranchTrampoline.h"

namespace condition {

namespace {

using HostileFn = bool (*)(Actor *, Actor *, char);
RelocAddr<HostileFn> Hostile(0xC7B260);
RelocAddr<uintptr_t> ASSAULT_HOSTILE_CALL(0xC6DB4F);

// The assault's hostility test: true (no crime) too for anyone but the player attacking a converted person.
bool NoCrime(Actor *victim, Actor *attacker, char mode) {
    return Hostile(victim, attacker, mode) || (attacker != *g_player && ConvertedPlugin(CrimeFaction(victim)));
}

}  // namespace

bool HookAssault() {
    uintptr_t site = ASSAULT_HOSTILE_CALL.GetUIntPtr();
    bool found = CallsTarget(site, Hostile.GetUIntPtr());
    bool hooked = found && g_branchTrampoline.Write5Call(site, uintptr_t(NoCrime));
    _MESSAGE("only the player assaults: %s", hooked ? "hooked" : found ? "not hooked" : "not hooked (call not found)");
    return hooked;
}

}  // namespace condition
