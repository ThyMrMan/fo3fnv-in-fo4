// A converted chem's doses add up, as in FO3/FNV (docs/reference/fallout_chems_radiation.md#monitor-no-sum).
//
// A chem's usage monitor is an effect whose magnitude is the chem's addiction sum. A dose taken while the monitor runs
// starts no second one: the running one's time starts over and its magnitude is rewritten. FNV (0x823210) and FO3
// (0x99F5F0) write old + new. Fallout4.exe 1.11.240 (MagicTarget's add, 0xB8C940) writes the old one back, so a chem
// whose monitor is at or under the addiction threshold never addicts. The value written there comes from the one call
// at 0xB8CB27 (0xB740D0: the running effect's magnitude), only for a monitor; a stub passes it the new dose's data
// (rsi), and for a chem from a converted plugin the dose is added. Vanilla's one monitor (Nuka-Cola Quantum) keeps
// FO4's rule.
#include "condition.h"

#include "f4se_common/BranchTrampoline.h"

namespace condition {

namespace {

// The add's data (0xB8C940's second argument), as far as it is read: the chem, and the dose's effect.
struct Dose {
    void *caster;       // 00
    TESForm *item;      // 08
    const float *effect;  // 10, an EffectItem, whose first member is its magnitude
};

using MagnitudeFn = float (*)(void *effect);
RelocAddr<MagnitudeFn> EffectMagnitude(0xB740D0);
RelocAddr<uintptr_t> MONITOR_CALL(0xB8CB27);
// The stub's load: `mov rdx, rsi`, the add's data as Summed's second argument.
const UInt8 DOSE_LOAD[] = {0x48, 0x89, 0xF2};

// The running monitor's new magnitude: its own, and the new dose's for a converted chem.
float Summed(void *running, const Dose *dose) {
    float sum = EffectMagnitude(running);
    return dose->effect && ConvertedPlugin(dose->item) ? sum + *dose->effect : sum;
}

}  // namespace

bool HookAddiction() {
    uintptr_t site = MONITOR_CALL.GetUIntPtr();
    bool found = CallsTarget(site, EffectMagnitude.GetUIntPtr());
    uintptr_t stub = found ? LoadStub(DOSE_LOAD, sizeof(DOSE_LOAD), uintptr_t(Summed)) : 0;
    bool hooked = stub && g_branchTrampoline.Write5Call(site, stub);
    _MESSAGE("chem doses add up: %s", hooked ? "hooked" : found ? "not hooked" : "not hooked (call not found)");
    return hooked;
}

}  // namespace condition
