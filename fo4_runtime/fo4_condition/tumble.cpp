// FO3/FNV's turning missiles: a thrown knife, hatchet or axe tumbles, a rolling round rolls
// (docs/fork/fo4_thrown_weapons.md#tumble).
//
// FNV's missile update (0x9B8030) lines the model up with its path each frame, then turns it about one of its own axes
// by PROJ DATA's rotation (radians per second). Fallout4.exe 1.11.240's update (0xE3B960, arrows' too) is the same but
// for the turn. Its aligning call in flight (0xE3C7AB to 0xE4F9F0; a stuck one gets none) is redirected, and the model
// turned after it. The turn comes in the record's cone spread, which only cones and flames read: negative, its size
// TURN_AXIS times the axis (0 X, 1 Y, 2 Z) plus the speed (projectile_copies.turned).
#include "condition.h"

#include "f4se/GameForms.h"
#include "f4se/GameReferences.h"
#include "f4se/NiNodes.h"
#include "f4se_common/BranchTrampoline.h"

#include <algorithm>
#include <cmath>

namespace condition {

namespace {

using AlignFn = void (*)(TESObjectREFR *missile, bool toAngles, bool toPath, NiAVObject *node);
RelocAddr<AlignFn> AlignModel(0xE4F9F0);
RelocAddr<uintptr_t> ALIGN_CALL(0xE3C7AB);
// A projectile base's cone spread, and a projectile's age in seconds.
const size_t CONE_AT = 0x120, AGE_AT = 0x224;
const float TURN_AXIS = 1000.0f;

// The turn base `form` carries, as written; 0 for none.
float TurnOf(TESForm *form) {
    if (!form || form->formType != kFormType_PROJ) return 0.0f;
    return std::max(-*reinterpret_cast<float *>(reinterpret_cast<UInt8 *>(form) + CONE_AT), 0.0f);
}

// Turn `rows` (each row one of the model's axes) by `angle` about axis `axis`, as FNV's matrices do: about X the front
// goes down.
void Turn(NiMatrix43 &rows, int axis, float angle) {
    float *one = rows.data[(axis + 1) % 3], *two = rows.data[(axis + 2) % 3];
    const float cosine = std::cos(angle), sine = std::sin(angle);
    for (int i = 0; i < 3; i++) {
        const float a = one[i], b = two[i];
        one[i] = cosine * a - sine * b;
        two[i] = sine * a + cosine * b;
    }
}

void AlignThenTurn(TESObjectREFR *missile, bool toAngles, bool toPath, NiAVObject *node) {
    const float turn = TurnOf(missile->baseForm);
    AlignModel(missile, toAngles || turn > 0.0f, toPath, node);
    NiNode *model = turn > 0.0f ? missile->GetObjectRootNode() : nullptr;
    if (!model) return;
    const float age = *reinterpret_cast<float *>(reinterpret_cast<UInt8 *>(missile) + AGE_AT);
    Turn(model->m_localTransform.rot, std::min(int(turn / TURN_AXIS), 2), std::fmod(turn, TURN_AXIS) * age);
}

}  // namespace

bool HookTumble() {
    uintptr_t site = ALIGN_CALL.GetUIntPtr();
    bool found = CallsTarget(site, AlignModel.GetUIntPtr());
    bool hooked = found && g_branchTrampoline.Write5Call(site, uintptr_t(AlignThenTurn));
    _MESSAGE("turning missiles: %s", hooked ? "hooked" : found ? "not hooked" : "not hooked (call not found)");
    return hooked;
}

}  // namespace condition
