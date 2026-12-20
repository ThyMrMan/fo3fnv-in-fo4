// F3NV: FO3/FNV visual sneak light scaling and unconditional Sneak skill deduction (issues #58 & #70, D57/D70).
//
// Fallout4.exe 1.11.240. FO4's detection score (0x6C8770, called at 0xC98974, 0xC98F83, 0xC99065, 0xC99121) reads the
// target's renderer light level (+0x18, 0..300 scale — 114-129 even in dimly lit converted interiors) and attenuates
// the sneaker's skill deduction (+0x48 * fSneakSkillMult 0.5) by max(0, (iLightLevelMax - light) / iLightLevelMax).
// With FNV's GMSTs (iLightLevelMax 100, fSneakLightMult 1.4), any interior light >= 100 clamps the Sneak skill bonus
// to 0 and triples the light penalty. For converted actors (or converted targets detected by the player), scale FO4's
// 0..300 light into FNV's 0..100 range (* 0.33, capped at 100) before 0x6C8770, then restore the light-attenuated
// portion of FNV's unconditional -0.5 * S deduction on visualScore (+0x5C) when the target has visual LOS and sneaks.
#include "condition.h"

#include "f4se/GameReferences.h"
#include "f4se_common/BranchTrampoline.h"

#include <algorithm>

namespace condition {

namespace {

using DetectScoreFn = void (*)(Actor *, Actor *, void *);
RelocAddr<DetectScoreFn> DetectScore(0x6C8770);
RelocAddr<float *> g_sneakSkillMult(0x2F0C258);  // fSneakSkillMult (0.5).

const uintptr_t SCORE_CALLS[] = {0xC98974, 0xC98F83, 0xC99065, 0xC99121};

// DetectionData fields read/written by 0x6C8770.
const size_t DATA_LIGHT = 0x18;
const size_t DATA_SNEAK_SKILL = 0x48;
const size_t DATA_APPLIED_SKILL = 0x54;
const size_t DATA_VISUAL_SCORE = 0x5C;
const size_t DATA_HAS_VISUAL_LOS = 0x64;
const size_t DATA_IS_SLEEPING = 0x68;
const size_t DATA_IS_SNEAKING = 0x6C;

const float FO4_TO_FNV_LIGHT = 0.33f;
const float FNV_LIGHT_CAP = 100.0f;

template <class T>
T &DataField(void *data, size_t offset) {
    return *reinterpret_cast<T *>(static_cast<UInt8 *>(data) + offset);
}

void FalloutDetection(Actor *detector, Actor *target, void *data) {
    bool converted = data && ((detector && ConvertedActor(detector)) || (target && ConvertedActor(target)));
    if (converted) {
        float &light = DataField<float>(data, DATA_LIGHT);
        if (light > 0.0f) light = std::min(FNV_LIGHT_CAP, light * FO4_TO_FNV_LIGHT);
    }
    DetectScore(detector, target, data);
    if (!converted) return;
    if (DataField<UInt8>(data, DATA_HAS_VISUAL_LOS) == 0 || DataField<UInt8>(data, DATA_IS_SLEEPING) != 0 ||
        DataField<UInt8>(data, DATA_IS_SNEAKING) == 0) {
        return;
    }
    float skill = DataField<float>(data, DATA_SNEAK_SKILL);
    if (skill <= 0.0f) return;
    float fullDeduction = skill * *g_sneakSkillMult;
    float &applied = DataField<float>(data, DATA_APPLIED_SKILL);
    float missing = fullDeduction - applied;
    if (missing > 0.0f) {
        DataField<float>(data, DATA_VISUAL_SCORE) -= missing;
        applied = fullDeduction;
    }
}

}  // namespace

bool HookDetection() {
    uintptr_t target = DetectScore.GetUIntPtr();
    bool all = true;
    int hooked = 0;
    for (uintptr_t rva : SCORE_CALLS) {
        uintptr_t site = RelocAddr<uintptr_t>(rva).GetUIntPtr();
        bool ok = CallsTarget(site, target) && g_branchTrampoline.Write5Call(site, uintptr_t(FalloutDetection));
        if (ok) ++hooked;
        all = all && ok;
    }
    _MESSAGE("detection light & sneak skill: %d/4 sites hooked", hooked);
    return all;
}

}  // namespace condition
