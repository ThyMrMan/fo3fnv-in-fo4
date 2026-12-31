// F3NV: the references of the loaded cells: xNVSE's GetRefs and GetRefsInCell
// (docs/fork/nvse_script_language.md#get-refs).
//
// Fallout4.exe 1.11.240, after the game's own walk (0x2DAA30): TES (0x32DD158) holds the interior cell at +0x58, the
// exterior grid at +0x18 (width +0x10, cells +0x18) and the worldspace at +0xD8, whose persistent cell 0x577A60 gives.
// A cell is attached while its byte +0x44 is 8; the lock of its reference list is at +0xC0. 0x4C6E80 gives
// an exterior cell's corner. Projectiles in flight are in their manager (0x30EB2F8): two arrays of pointers at +8 and
// +0x20, under the lock at +0x50.
#include "condition.h"

#include "f4se/GameForms.h"
#include "f4se/GameReferences.h"
#include "f4se/GameTypes.h"
#include "f4se/PapyrusArgs.h"
#include "f4se/PapyrusNativeFunctions.h"

#include <algorithm>
#include <cmath>
#include <set>
#include <unordered_set>
#include <utility>
#include <vector>

namespace condition {

namespace {

const char *EXTENDER_SCRIPT = "F3NV_Extender";
const float CELL_SIZE = 4096.0f, PI = 3.14159265f;
const UInt32 FLAG_DELETED = 0x20;
// A Papyrus array holds 128 values at most, and the converted scripts' own arrays 120.
const size_t MOST_REFS = 120;
// xNVSE's GetRefs codes past the record types: any actor, any item one can carry.
const SInt32 ANY_ACTOR = 200, ANY_ITEM = 201, FNV_PROJECTILE = 51;

using CellCornerFn = void (*)(TESObjectCELL *cell, float *x, float *y);
using PersistentCellFn = TESObjectCELL *(*)(void *worldSpace);

RelocPtr<UInt8 *> g_tes(0x32DD158);
RelocPtr<UInt8 *> g_projectiles(0x30EB2F8);
RelocAddr<CellCornerFn> CellCorner(0x4C6E80);
RelocAddr<PersistentCellFn> PersistentCell(0x577A60);

template <class T>
T At(void *base, size_t offset) {
    return *reinterpret_cast<T *>(static_cast<UInt8 *>(base) + offset);
}

bool Attached(TESObjectCELL *cell) {
    return cell && At<UInt8>(cell, 0x44) == 8;
}

float DistanceSquared(TESObjectREFR *a, TESObjectREFR *b) {
    float dx = a->pos.x - b->pos.x, dy = a->pos.y - b->pos.y, dz = a->pos.z - b->pos.z;
    return dx * dx + dy * dy + dz * dz;
}

// What GetRefs asks of a reference.
struct RefFilter {
    SInt32 type;
    float distance, angle;
    TESForm *base;
    TESObjectREFR *from;

    bool TypeFits(TESForm *refBase) const {
        if (type <= 0) return true;
        if (type == ANY_ACTOR) return refBase->formType == kFormType_NPC_;
        if (type == ANY_ITEM) {
            switch (refBase->formType) {
            case kFormType_ARMO: case kFormType_BOOK: case kFormType_INGR: case kFormType_MISC: case kFormType_WEAP:
            case kFormType_AMMO: case kFormType_KEYM: case kFormType_ALCH: case kFormType_NOTE: return true;
            default: return false;
            }
        }
        return FnvFormType(refBase) == type;
    }

    bool Near(TESObjectREFR *ref) const {
        if (!from) return true;
        if (distance > 0.0f && DistanceSquared(ref, from) > distance * distance) return false;
        if (angle < 0.0f) return true;
        float bearing = std::atan2(ref->pos.x - from->pos.x, ref->pos.y - from->pos.y);
        return std::fabs(std::remainder(bearing - from->rot.z, 2.0f * PI)) * 180.0f / PI <= angle;
    }

    bool Fits(TESObjectREFR *ref) const {
        if (!ref->baseForm || (ref->flags & FLAG_DELETED) || ref == *g_player) return false;
        return (!base || ref->baseForm == base) && Near(ref) && TypeFits(ref->baseForm);
    }
};

// Visit the projectiles in flight in attached cells.
void EachProjectile(const std::function<void(TESObjectREFR *)> &visit) {
    UInt8 *manager = *g_projectiles;
    if (!manager) return;
    SimpleLocker guard(reinterpret_cast<SimpleLock *>(manager + 0x50));
    for (size_t offset : {size_t(0x8), size_t(0x20)}) {
        auto &list = *reinterpret_cast<tArray<TESObjectREFR *> *>(manager + offset);
        for (UInt32 i = 0; list.entries && i < list.count; ++i) {
            TESObjectREFR *ref = list.entries[i];
            if (ref && Attached(ref->parentCell)) visit(ref);
        }
    }
}

// Which exterior cell a coordinate is in.
SInt32 CellIndex(float at) {
    return static_cast<SInt32>(std::floor(at / CELL_SIZE));
}

// The references `filter` lets through, of the loaded cells no more than `depth` cells (below 0: all) from exterior
// cell `middle`, or from the player's when null. An interior, or a `middle` at depth 0, is that one cell. The persistent
// cell holds its whole worldspace's references: at a depth below 0, one counts only where it stands in a loaded cell.
std::vector<TESObjectREFR *> Collect(const RefFilter &filter, SInt32 depth, TESObjectCELL *middle) {
    std::vector<TESObjectREFR *> found;
    std::unordered_set<TESObjectREFR *> seen;
    UInt8 *tes = *g_tes;
    PlayerCharacter *player = *g_player;
    if (!tes || !player) return found;
    bool interior = At<void *>(tes, 0x58) != nullptr;
    bool alone = middle && (depth == 0 || (middle->flags & TESObjectCELL::kFlag_IsInterior));
    TESObjectCELL *cell = alone ? middle : nullptr;
    float atX = player->pos.x, atY = player->pos.y;
    if (middle && !cell) CellCorner(middle, &atX, &atY);
    SInt32 x = CellIndex(atX), y = CellIndex(atY);
    auto inSquare = [&](TESObjectREFR *ref) {
        if (cell || interior || depth < 0) return true;
        return std::abs(CellIndex(ref->pos.x) - x) <= depth && std::abs(CellIndex(ref->pos.y) - y) <= depth;
    };
    auto take = [&](TESObjectREFR *ref) {
        if (inSquare(ref) && filter.Fits(ref) && seen.insert(ref).second) found.push_back(ref);
        return false;
    };
    if (cell) {
        EachCellRef(cell, take);
    } else {
        std::set<std::pair<SInt32, SInt32>> squares;
        EachLoadedCell([&](TESObjectCELL *loaded) {
            if (!interior) {
                float cornerX = 0.0f, cornerY = 0.0f;
                CellCorner(loaded, &cornerX, &cornerY);
                squares.emplace(CellIndex(cornerX), CellIndex(cornerY));
            }
            return EachCellRef(loaded, take);
        });
        void *world = interior ? nullptr : At<void *>(tes, 0xD8);
        if (world) {
            EachCellRef(PersistentCell(world), [&](TESObjectREFR *ref) {
                bool loaded = squares.count({CellIndex(ref->pos.x), CellIndex(ref->pos.y)}) != 0;
                return (loaded || depth >= 0) && take(ref);
            });
        }
    }
    if (filter.type <= 0 || filter.type == FNV_PROJECTILE) {
        EachProjectile([&](TESObjectREFR *ref) {
            if (!cell || ref->parentCell == cell) take(ref);
        });
    }
    return found;
}

// Keep the MOST_REFS of `found` nearest to `from`, nearest first, when there are more.
void KeepNearest(std::vector<TESObjectREFR *> &found, TESObjectREFR *from) {
    if (found.size() <= MOST_REFS || !from) return;
    std::partial_sort(found.begin(), found.begin() + MOST_REFS, found.end(), [&](TESObjectREFR *a, TESObjectREFR *b) {
        return DistanceSquared(a, from) < DistanceSquared(b, from);
    });
    found.resize(MOST_REFS);
}

VMArray<TESObjectREFR *> RefsInArea(StaticFunctionTag *, SInt32 type, SInt32 depth, TESObjectCELL *cell, float distance,
                                    float angle, TESForm *base, TESObjectREFR *from) {
    std::vector<TESObjectREFR *> found = Collect({type, distance, angle, base, from}, depth, cell);
    KeepNearest(found, from ? from : *g_player);
    VMArray<TESObjectREFR *> out;
    for (TESObjectREFR *ref : found) out.Push(&ref);
    return out;
}

}  // namespace

bool EachCellRef(TESObjectCELL *cell, const std::function<bool(TESObjectREFR *)> &visit) {
    if (!cell) return false;
    SimpleLocker guard(reinterpret_cast<SimpleLock *>(reinterpret_cast<UInt8 *>(cell) + 0xC0));
    for (UInt32 i = 0; i < cell->objectList.count; ++i) {
        TESObjectREFR *ref = nullptr;
        if (cell->objectList.GetNthItem(i, ref) && ref && visit(ref)) return true;
    }
    return false;
}

bool EachLoadedCell(const std::function<bool(TESObjectCELL *)> &visit) {
    UInt8 *tes = *g_tes;
    if (!tes) return false;
    if (auto *interior = At<TESObjectCELL *>(tes, 0x58)) return Attached(interior) && visit(interior);
    void *grid = At<void *>(tes, 0x18);
    if (!grid) return false;
    UInt32 dim = At<UInt32>(grid, 0x10);
    auto **cells = At<TESObjectCELL **>(grid, 0x18);
    if (!cells || dim > 32) return false;
    for (UInt32 i = 0; i < dim * dim; ++i) {
        if (Attached(cells[i]) && visit(cells[i])) return true;
    }
    return false;
}

bool InLoadedCell(const NiPoint3 &at) {
    return EachLoadedCell([&](TESObjectCELL *cell) {
        if (cell->flags & TESObjectCELL::kFlag_IsInterior) return true;
        float x = 0.0f, y = 0.0f;
        CellCorner(cell, &x, &y);
        return CellIndex(x) == CellIndex(at.x) && CellIndex(y) == CellIndex(at.y);
    });
}

void RegisterCellRefs(VirtualMachine *vm) {
    vm->RegisterFunction(new NativeFunction7<StaticFunctionTag, VMArray<TESObjectREFR *>, SInt32, SInt32,
                                             TESObjectCELL *, float, float, TESForm *, TESObjectREFR *>(
        "RefsInArea", EXTENDER_SCRIPT, RefsInArea, vm));
}

}  // namespace condition
