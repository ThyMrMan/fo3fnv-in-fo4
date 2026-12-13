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

#include "f4se/GameData.h"
#include "f4se/GameReferences.h"
#include "f4se_common/BranchTrampoline.h"

#include <cstring>

namespace condition {

namespace {

using HostileFn = bool (*)(Actor *, Actor *, char);
using CrimeFactionFn = TESForm *(*)(Actor *);
RelocAddr<HostileFn> Hostile(0xC7B260);
RelocAddr<CrimeFactionFn> CrimeFaction(0xC688C0);
RelocAddr<uintptr_t> ASSAULT_HOSTILE_CALL(0xC6DB4F);
// The author every converted plugin's header names (fo4_import/base/writer.py's FO4PluginWriter).
const char *CONVERTER = "fo3fnv-in-fo4";

// Whether `formID` belongs to a plugin of `mods` the converter wrote.
bool OwnedByConverter(tArray<ModInfo *> &mods, UInt32 formID) {
    for (UInt32 i = 0; i < mods.count; ++i) {
        if (!mods[i]->IsFormInMod(formID)) continue;
        const char *author = mods[i]->author.Get();
        return author && !std::strcmp(author, CONVERTER);
    }
    return false;
}

// Whether `form` is a converted plugin's.
bool Converted(const TESForm *form) {
    if (!form || !*g_dataHandler) return false;
    ModList &mods = (*g_dataHandler)->modList;
    return OwnedByConverter(mods.loadedMods, form->formID) || OwnedByConverter(mods.lightMods, form->formID);
}

// The assault's hostility test: true (no crime) too for anyone but the player attacking a converted person.
bool NoCrime(Actor *victim, Actor *attacker, char mode) {
    return Hostile(victim, attacker, mode) || (attacker != *g_player && Converted(CrimeFaction(victim)));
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
