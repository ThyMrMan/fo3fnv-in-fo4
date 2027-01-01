// F3NV: how hard a killing hit pushes the body, New Vegas's Kill Impulse (issue #502;
// docs/reference/fallout_hit_reactions.md#kill-push).
//
// Fallout4.exe 1.11.240. A killing hit (0xCD92F0) gives each bone of the body a speed (0xCD94E0): the push its damage
// makes (0x6CC1A0, the fDeathForce settings) x a multiplier, here always 1, over fDeathForceMassBase + the body's Mass
// x fDeathForceMassMult. New Vegas's own (0x8AE000) reads the damage only for a hit without a weapon: a weapon's push is
// its Kill Impulse x 2.5, whatever the damage, and none at 0. Its physics unit is a tenth of Fallout 4's.
//
// The converter gives each New Vegas weapon a keyword FNV_KillImpulse_<n>, 0 included (fo4_import/spike/type_tests.py),
// and sets the two mass settings to divide by 1. The call gets the multiplier that turns the damage's push into <n>'s.
// A weapon without the keyword (Fallout 3's, Fallout 4's, bare hands) pushes by its damage.
#include "condition.h"

#include "f4se/GameForms.h"
#include "f4se/GameReferences.h"
#include "f4se_common/BranchTrampoline.h"

#include <cstdlib>
#include <cstring>

namespace condition {

namespace {

using DamagePushFn = float (*)(float damage, bool shot);
using PushBodyFn = void (*)(Actor *, TESObjectREFR *, float, float, const void *, const void *, bool, void *);
RelocAddr<DamagePushFn> DamagePush(0x6CC1A0);
RelocAddr<PushBodyFn> PushBody(0xCD94E0);
RelocAddr<uintptr_t> KILL_PUSH_CALL(0xCD943A);
const char *KILL_IMPULSE = "FNV_KillImpulse_";
const float IMPULSE_PUSH = 2.5f * 0.1f;

void PushKilled(Actor *body, TESObjectREFR *killer, float damage, float mult, const void *from, const void *at,
                bool shot, void *hit) {
    const TESObjectWEAP *weapon = HitWeapon(hit);
    const char *mark = weapon ? WeaponKeyword(weapon, KILL_IMPULSE, true) : nullptr;
    if (mark) {
        float push = static_cast<float>(std::atof(mark + std::strlen(KILL_IMPULSE))) * IMPULSE_PUSH;
        float usual = DamagePush(damage, shot);
        mult = usual > 0.0f ? push / usual : 0.0f;
    }
    PushBody(body, killer, damage, mult, from, at, shot, hit);
}

}  // namespace

bool HookKillPush() {
    uintptr_t site = KILL_PUSH_CALL.GetUIntPtr();
    bool hooked = CallsTarget(site, PushBody.GetUIntPtr()) &&
                  g_branchTrampoline.Write5Call(site, uintptr_t(PushKilled));
    _MESSAGE("kill impulse %s", hooked ? "hooked" : "not hooked");
    return hooked;
}

}  // namespace condition
