// F3NV: JIP LN AuxiliaryVariable and RefMap per-form storage with F4SE co-save serialization and form-delete cleanup
// (docs/fork/research/nvse_port.md#aux-storage). Prefix rules match JIP LN (jip_core.h): '*' = temporary (never
// saved), '_' (after optional '*') = public (shared across plugins), otherwise private to the calling plugin.
// Value types match JIP LN: 0 none, 1 float, 2 form, 4 string. Zero game exe offsets (F4SE interfaces only).
#include "condition.h"

#include "f4se/GameForms.h"
#include "f4se/GameReferences.h"
#include "f4se/GameRTTI.h"
#include "f4se/GameTypes.h"
#include "f4se/PapyrusArgs.h"
#include "f4se/PapyrusNativeFunctions.h"
#include "f4se/PluginAPI.h"

#include <cctype>
#include <cstring>
#include <map>
#include <mutex>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <vector>

namespace condition {

namespace {

const char *EXTENDER_SCRIPT = "F3NV_Extender";
const UInt32 SERIAL_UID = 'F3NV';
const UInt32 CHUNK_AUXVAR = 'JPAV';
const UInt32 CHUNK_REFMAP = 'JPRM';
const UInt32 CHUNK_QUEST_ITEMS = 'QITM';
const UInt32 CHUNK_STARTED = 'STRT';
const UInt32 CHUNK_CHESTS = 'MCHT';
const UInt32 CHUNK_SPACES = 'CIMS';
const UInt32 SERIAL_VERSION = 1;
const UInt32 PLAYER_FORM_ID = 0x14;
const char *PUBLIC_NS = "*";

struct AuxVal {
    UInt8 type = 0;  // 0 none, 1 float, 2 form, 4 string
    double num = 0.0;
    UInt32 refID = 0;
    std::string str;
};

using AuxArr = std::vector<AuxVal>;
using AuxVars = std::unordered_map<std::string, AuxArr>;
using AuxOwners = std::unordered_map<UInt32, AuxVars>;
using AuxMods = std::unordered_map<std::string, AuxOwners>;

using RefEntries = std::map<UInt32, AuxVal>;
using RefVars = std::unordered_map<std::string, RefEntries>;
using RefMods = std::unordered_map<std::string, RefVars>;

std::mutex g_auxLock;
AuxMods g_aux[2];     // 0 = persistent, 1 = temporary ('*')
RefMods g_refMap[2];  // 0 = persistent, 1 = temporary ('*')
std::unordered_map<std::string, UInt32> g_refIter;
std::unordered_map<std::string, std::unordered_set<UInt32>> g_keywords;

std::string Lower(const char *s) {
    std::string out;
    if (!s) return out;
    out.reserve(std::strlen(s));
    for (; *s; ++s) out.push_back(static_cast<char>(std::tolower(static_cast<unsigned char>(*s))));
    return out;
}

UInt32 SubjectID(TESForm *owner) {
    return owner ? owner->formID : PLAYER_FORM_ID;
}

struct Key {
    int temp = 0;
    std::string ns;
    std::string name;
};

bool MakeKey(const char *varName, const char *plugin, Key &out) {
    if (!varName || !*varName) return false;
    out.temp = (varName[0] == '*') ? 1 : 0;
    bool pub = varName[out.temp] == '_';
    out.ns = pub ? PUBLIC_NS : Lower(plugin);
    out.name = Lower(varName);
    return true;
}

std::string IterKey(const Key &k) {
    return std::to_string(k.temp) + "|" + k.ns + "|" + k.name;
}

AuxArr *FindAuxArr(const Key &k, UInt32 ownerID, bool create) {
    if (create) return &g_aux[k.temp][k.ns][ownerID][k.name];
    auto mIt = g_aux[k.temp].find(k.ns);
    if (mIt == g_aux[k.temp].end()) return nullptr;
    auto oIt = mIt->second.find(ownerID);
    if (oIt == mIt->second.end()) return nullptr;
    auto vIt = oIt->second.find(k.name);
    return vIt == oIt->second.end() ? nullptr : &vIt->second;
}

AuxVal *GetAuxSlot(const Key &k, UInt32 ownerID, SInt32 idx, bool addVal) {
    AuxArr *arr = FindAuxArr(k, ownerID, addVal && idx <= 0);
    if (!arr) return nullptr;
    SInt32 size = static_cast<SInt32>(arr->size());
    if (addVal && (idx < 0 || idx == size)) {
        arr->emplace_back();
        return &arr->back();
    }
    if (size > 0 && idx < size) {
        if (idx < 0) idx = size - 1;
        return &(*arr)[static_cast<size_t>(idx)];
    }
    return nullptr;
}

RefEntries *FindRefMap(const Key &k, bool create) {
    if (create) return &g_refMap[k.temp][k.ns][k.name];
    auto mIt = g_refMap[k.temp].find(k.ns);
    if (mIt == g_refMap[k.temp].end()) return nullptr;
    auto vIt = mIt->second.find(k.name);
    return vIt == mIt->second.end() ? nullptr : &vIt->second;
}

TESForm *FormOf(UInt32 id) {
    return id ? LookupFormByID(id) : nullptr;
}

// ---- Serialization helpers ----

void WriteStr(const F4SESerializationInterface *ser, const std::string &s) {
    UInt32 len = static_cast<UInt32>(s.size());
    ser->WriteRecordData(&len, sizeof(len));
    if (len) ser->WriteRecordData(s.data(), len);
}

bool ReadStr(const F4SESerializationInterface *ser, std::string &out) {
    UInt32 len = 0;
    if (ser->ReadRecordData(&len, sizeof(len)) != sizeof(len) || len > 0x10000) return false;
    out.resize(len);
    return len == 0 || ser->ReadRecordData(&out[0], len) == len;
}

void WriteVal(const F4SESerializationInterface *ser, const AuxVal &v) {
    ser->WriteRecordData(&v.type, sizeof(v.type));
    if (v.type == 1)
        ser->WriteRecordData(&v.num, sizeof(v.num));
    else if (v.type == 2)
        ser->WriteRecordData(&v.refID, sizeof(v.refID));
    else if (v.type == 4)
        WriteStr(ser, v.str);
}

bool ReadVal(const F4SESerializationInterface *ser, AuxVal &v) {
    if (ser->ReadRecordData(&v.type, sizeof(v.type)) != sizeof(v.type)) return false;
    if (v.type == 1) return ser->ReadRecordData(&v.num, sizeof(v.num)) == sizeof(v.num);
    if (v.type == 2) {
        UInt32 saved = 0;
        if (ser->ReadRecordData(&saved, sizeof(saved)) != sizeof(saved)) return false;
        UInt32 live = 0;
        v.refID = (saved && ser->ResolveFormId(saved, &live)) ? live : 0;
        return true;
    }
    if (v.type == 4) return ReadStr(ser, v.str);
    return v.type == 0;
}

// Temporaries and keywords stay, as in JIP LN: ForgetTemporaries.
void ClearSaved() {
    g_aux[0].clear();
    g_refMap[0].clear();
    g_refIter.clear();
}

void RevertAuxVars(const F4SESerializationInterface *) {
    RevertQuestItems();
    RevertMerchantChests();
    RevertImageSpaces();
    RevertStarted();
    std::lock_guard<std::mutex> hold(g_auxLock);
    ClearSaved();
}

void SaveAuxVars(const F4SESerializationInterface *ser) {
    SaveQuestItems(ser, CHUNK_QUEST_ITEMS, SERIAL_VERSION);
    SaveStarted(ser, CHUNK_STARTED, SERIAL_VERSION);
    SaveMerchantChests(ser, CHUNK_CHESTS, SERIAL_VERSION);
    SaveImageSpaces(ser, CHUNK_SPACES, SERIAL_VERSION);
    std::lock_guard<std::mutex> hold(g_auxLock);
    if (!g_aux[0].empty() && ser->OpenRecord(CHUNK_AUXVAR, SERIAL_VERSION)) {
        UInt32 nMods = static_cast<UInt32>(g_aux[0].size());
        ser->WriteRecordData(&nMods, sizeof(nMods));
        for (const auto &m : g_aux[0]) {
            WriteStr(ser, m.first);
            UInt32 nOwners = static_cast<UInt32>(m.second.size());
            ser->WriteRecordData(&nOwners, sizeof(nOwners));
            for (const auto &o : m.second) {
                ser->WriteRecordData(&o.first, sizeof(o.first));
                UInt32 nVars = static_cast<UInt32>(o.second.size());
                ser->WriteRecordData(&nVars, sizeof(nVars));
                for (const auto &v : o.second) {
                    WriteStr(ser, v.first);
                    UInt32 nElems = static_cast<UInt32>(v.second.size());
                    ser->WriteRecordData(&nElems, sizeof(nElems));
                    for (const auto &el : v.second) WriteVal(ser, el);
                }
            }
        }
    }
    if (!g_refMap[0].empty() && ser->OpenRecord(CHUNK_REFMAP, SERIAL_VERSION)) {
        UInt32 nMods = static_cast<UInt32>(g_refMap[0].size());
        ser->WriteRecordData(&nMods, sizeof(nMods));
        for (const auto &m : g_refMap[0]) {
            WriteStr(ser, m.first);
            UInt32 nVars = static_cast<UInt32>(m.second.size());
            ser->WriteRecordData(&nVars, sizeof(nVars));
            for (const auto &v : m.second) {
                WriteStr(ser, v.first);
                UInt32 nEntries = static_cast<UInt32>(v.second.size());
                ser->WriteRecordData(&nEntries, sizeof(nEntries));
                for (const auto &e : v.second) {
                    ser->WriteRecordData(&e.first, sizeof(e.first));
                    WriteVal(ser, e.second);
                }
            }
        }
    }
}

void LoadAuxVarChunk(const F4SESerializationInterface *ser) {
    UInt32 nMods = 0;
    if (ser->ReadRecordData(&nMods, sizeof(nMods)) != sizeof(nMods)) return;
    for (UInt32 mi = 0; mi < nMods; ++mi) {
        std::string ns;
        UInt32 nOwners = 0;
        if (!ReadStr(ser, ns) || ser->ReadRecordData(&nOwners, sizeof(nOwners)) != sizeof(nOwners)) return;
        for (UInt32 oi = 0; oi < nOwners; ++oi) {
            UInt32 savedOwner = 0, liveOwner = 0, nVars = 0;
            if (ser->ReadRecordData(&savedOwner, sizeof(savedOwner)) != sizeof(savedOwner) ||
                ser->ReadRecordData(&nVars, sizeof(nVars)) != sizeof(nVars))
                return;
            bool keep = savedOwner != 0 && ser->ResolveFormId(savedOwner, &liveOwner);
            for (UInt32 vi = 0; vi < nVars; ++vi) {
                std::string var;
                UInt32 nElems = 0;
                if (!ReadStr(ser, var) || ser->ReadRecordData(&nElems, sizeof(nElems)) != sizeof(nElems)) return;
                AuxArr elems;
                elems.reserve(keep ? nElems : 0);
                for (UInt32 ei = 0; ei < nElems; ++ei) {
                    AuxVal v;
                    if (!ReadVal(ser, v)) return;
                    if (keep) elems.push_back(std::move(v));
                }
                if (keep && !elems.empty()) g_aux[0][ns][liveOwner][var] = std::move(elems);
            }
        }
    }
}

void LoadRefMapChunk(const F4SESerializationInterface *ser) {
    UInt32 nMods = 0;
    if (ser->ReadRecordData(&nMods, sizeof(nMods)) != sizeof(nMods)) return;
    for (UInt32 mi = 0; mi < nMods; ++mi) {
        std::string ns;
        UInt32 nVars = 0;
        if (!ReadStr(ser, ns) || ser->ReadRecordData(&nVars, sizeof(nVars)) != sizeof(nVars)) return;
        for (UInt32 vi = 0; vi < nVars; ++vi) {
            std::string var;
            UInt32 nEntries = 0;
            if (!ReadStr(ser, var) || ser->ReadRecordData(&nEntries, sizeof(nEntries)) != sizeof(nEntries)) return;
            for (UInt32 ei = 0; ei < nEntries; ++ei) {
                UInt32 savedKey = 0, liveKey = 0;
                AuxVal v;
                if (ser->ReadRecordData(&savedKey, sizeof(savedKey)) != sizeof(savedKey) || !ReadVal(ser, v)) return;
                if (savedKey && ser->ResolveFormId(savedKey, &liveKey)) g_refMap[0][ns][var][liveKey] = std::move(v);
            }
        }
    }
}

void LoadAuxVars(const F4SESerializationInterface *ser) {
    std::lock_guard<std::mutex> hold(g_auxLock);
    ClearSaved();
    UInt32 type = 0, version = 0, length = 0;
    while (ser->GetNextRecordInfo(&type, &version, &length)) {
        if (version != SERIAL_VERSION) continue;
        if (type == CHUNK_AUXVAR)
            LoadAuxVarChunk(ser);
        else if (type == CHUNK_REFMAP)
            LoadRefMapChunk(ser);
        else if (type == CHUNK_QUEST_ITEMS)
            LoadQuestItems(ser);
        else if (type == CHUNK_STARTED)
            LoadStarted(ser, length);
        else if (type == CHUNK_CHESTS)
            LoadMerchantChests(ser, length);
        else if (type == CHUNK_SPACES)
            LoadImageSpaces(ser, length);
    }
}

void DeleteAuxVarForm(UInt64 handle) {
    UInt32 formID = static_cast<UInt32>(handle & 0xFFFFFFFFu);
    if (!formID) return;
    std::lock_guard<std::mutex> hold(g_auxLock);
    for (int t = 0; t < 2; ++t) {
        for (auto mIt = g_aux[t].begin(); mIt != g_aux[t].end();) {
            mIt->second.erase(formID);
            mIt = mIt->second.empty() ? g_aux[t].erase(mIt) : std::next(mIt);
        }
        for (auto mIt = g_refMap[t].begin(); mIt != g_refMap[t].end();) {
            for (auto vIt = mIt->second.begin(); vIt != mIt->second.end();) {
                vIt->second.erase(formID);
                vIt = vIt->second.empty() ? mIt->second.erase(vIt) : std::next(vIt);
            }
            mIt = mIt->second.empty() ? g_refMap[t].erase(mIt) : std::next(mIt);
        }
    }
    for (auto kIt = g_keywords.begin(); kIt != g_keywords.end();) {
        kIt->second.erase(formID);
        kIt = kIt->second.empty() ? g_keywords.erase(kIt) : std::next(kIt);
    }
}

// ---- Papyrus natives: AuxiliaryVariable ----

SInt32 AuxVarSize(StaticFunctionTag *, TESForm *owner, BSFixedString var, BSFixedString plugin) {
    Key k;
    if (!MakeKey(var.c_str(), plugin.c_str(), k)) return 0;
    std::lock_guard<std::mutex> hold(g_auxLock);
    AuxArr *arr = FindAuxArr(k, SubjectID(owner), false);
    return arr ? static_cast<SInt32>(arr->size()) : 0;
}

SInt32 AuxVarType(StaticFunctionTag *, TESForm *owner, BSFixedString var, SInt32 idx, BSFixedString plugin) {
    Key k;
    if (!MakeKey(var.c_str(), plugin.c_str(), k)) return 0;
    std::lock_guard<std::mutex> hold(g_auxLock);
    AuxVal *v = GetAuxSlot(k, SubjectID(owner), idx, false);
    return v ? static_cast<SInt32>(v->type) : 0;
}

float AuxVarGetFlt(StaticFunctionTag *, TESForm *owner, BSFixedString var, SInt32 idx, BSFixedString plugin) {
    Key k;
    if (!MakeKey(var.c_str(), plugin.c_str(), k)) return 0.0f;
    std::lock_guard<std::mutex> hold(g_auxLock);
    AuxVal *v = GetAuxSlot(k, SubjectID(owner), idx, false);
    return (v && v->type == 1) ? static_cast<float>(v->num) : 0.0f;
}

TESForm *AuxVarGetRef(StaticFunctionTag *, TESForm *owner, BSFixedString var, SInt32 idx, BSFixedString plugin) {
    Key k;
    if (!MakeKey(var.c_str(), plugin.c_str(), k)) return nullptr;
    UInt32 id = 0;
    {
        std::lock_guard<std::mutex> hold(g_auxLock);
        AuxVal *v = GetAuxSlot(k, SubjectID(owner), idx, false);
        if (v && v->type == 2) id = v->refID;
    }
    return FormOf(id);
}

BSFixedString AuxVarGetStr(StaticFunctionTag *, TESForm *owner, BSFixedString var, SInt32 idx, BSFixedString plugin) {
    Key k;
    if (!MakeKey(var.c_str(), plugin.c_str(), k)) return BSFixedString("");
    std::lock_guard<std::mutex> hold(g_auxLock);
    AuxVal *v = GetAuxSlot(k, SubjectID(owner), idx, false);
    return (v && v->type == 4) ? BSFixedString(v->str.c_str()) : BSFixedString("");
}

bool AuxVarSetFlt(StaticFunctionTag *, TESForm *owner, BSFixedString var, float val, SInt32 idx, BSFixedString plugin) {
    Key k;
    if (!MakeKey(var.c_str(), plugin.c_str(), k)) return false;
    std::lock_guard<std::mutex> hold(g_auxLock);
    AuxVal *slot = GetAuxSlot(k, SubjectID(owner), idx, true);
    if (!slot) return false;
    slot->type = 1;
    slot->num = static_cast<double>(val);
    slot->refID = 0;
    slot->str.clear();
    return true;
}

bool AuxVarSetRef(StaticFunctionTag *, TESForm *owner, BSFixedString var, TESForm *val, SInt32 idx,
                  BSFixedString plugin) {
    Key k;
    if (!MakeKey(var.c_str(), plugin.c_str(), k)) return false;
    std::lock_guard<std::mutex> hold(g_auxLock);
    AuxVal *slot = GetAuxSlot(k, SubjectID(owner), idx, true);
    if (!slot) return false;
    slot->type = 2;
    slot->num = 0.0;
    slot->refID = val ? val->formID : 0;
    slot->str.clear();
    return true;
}

bool AuxVarSetStr(StaticFunctionTag *, TESForm *owner, BSFixedString var, BSFixedString val, SInt32 idx,
                  BSFixedString plugin) {
    Key k;
    if (!MakeKey(var.c_str(), plugin.c_str(), k)) return false;
    std::lock_guard<std::mutex> hold(g_auxLock);
    AuxVal *slot = GetAuxSlot(k, SubjectID(owner), idx, true);
    if (!slot) return false;
    slot->type = 4;
    slot->num = 0.0;
    slot->refID = 0;
    slot->str = val.c_str() ? val.c_str() : "";
    return true;
}

SInt32 AuxVarErase(StaticFunctionTag *, TESForm *owner, BSFixedString var, SInt32 idx, BSFixedString plugin) {
    Key k;
    if (!MakeKey(var.c_str(), plugin.c_str(), k)) return -1;
    std::lock_guard<std::mutex> hold(g_auxLock);
    UInt32 ownerID = SubjectID(owner);
    auto mIt = g_aux[k.temp].find(k.ns);
    if (mIt == g_aux[k.temp].end()) return -1;
    auto oIt = mIt->second.find(ownerID);
    if (oIt == mIt->second.end()) return -1;
    auto vIt = oIt->second.find(k.name);
    if (vIt == oIt->second.end()) return -1;
    SInt32 remain = 0;
    if (idx >= 0) {
        if (idx >= static_cast<SInt32>(vIt->second.size())) return -1;
        vIt->second.erase(vIt->second.begin() + idx);
        remain = static_cast<SInt32>(vIt->second.size());
        if (vIt->second.empty()) oIt->second.erase(vIt);
    } else {
        oIt->second.erase(vIt);
    }
    if (oIt->second.empty()) {
        mIt->second.erase(oIt);
        if (mIt->second.empty()) g_aux[k.temp].erase(mIt);
    }
    return remain;
}

void AuxVarEraseAll(StaticFunctionTag *, TESForm *owner, SInt32 type, BSFixedString plugin) {
    int temp = type & 1;
    std::string ns = (type > 1) ? PUBLIC_NS : Lower(plugin.c_str());
    UInt32 ownerID = SubjectID(owner);
    std::lock_guard<std::mutex> hold(g_auxLock);
    auto mIt = g_aux[temp].find(ns);
    if (mIt == g_aux[temp].end()) return;
    mIt->second.erase(ownerID);
    if (mIt->second.empty()) g_aux[temp].erase(mIt);
}

// ---- Papyrus natives: RefMap ----

SInt32 RefMapSize(StaticFunctionTag *, BSFixedString var, BSFixedString plugin) {
    Key k;
    if (!MakeKey(var.c_str(), plugin.c_str(), k)) return 0;
    std::lock_guard<std::mutex> hold(g_auxLock);
    RefEntries *m = FindRefMap(k, false);
    return m ? static_cast<SInt32>(m->size()) : 0;
}

SInt32 RefMapGetType(StaticFunctionTag *, BSFixedString var, TESForm *form, BSFixedString plugin) {
    Key k;
    if (!MakeKey(var.c_str(), plugin.c_str(), k)) return 0;
    std::lock_guard<std::mutex> hold(g_auxLock);
    RefEntries *m = FindRefMap(k, false);
    if (!m) return 0;
    auto it = m->find(SubjectID(form));
    return it == m->end() ? 0 : static_cast<SInt32>(it->second.type);
}

float RefMapGetFlt(StaticFunctionTag *, BSFixedString var, TESForm *form, BSFixedString plugin) {
    Key k;
    if (!MakeKey(var.c_str(), plugin.c_str(), k)) return 0.0f;
    std::lock_guard<std::mutex> hold(g_auxLock);
    RefEntries *m = FindRefMap(k, false);
    if (!m) return 0.0f;
    auto it = m->find(SubjectID(form));
    return (it != m->end() && it->second.type == 1) ? static_cast<float>(it->second.num) : 0.0f;
}

TESForm *RefMapGetRef(StaticFunctionTag *, BSFixedString var, TESForm *form, BSFixedString plugin) {
    Key k;
    if (!MakeKey(var.c_str(), plugin.c_str(), k)) return nullptr;
    UInt32 id = 0;
    {
        std::lock_guard<std::mutex> hold(g_auxLock);
        RefEntries *m = FindRefMap(k, false);
        if (m) {
            auto it = m->find(SubjectID(form));
            if (it != m->end() && it->second.type == 2) id = it->second.refID;
        }
    }
    return FormOf(id);
}

BSFixedString RefMapGetStr(StaticFunctionTag *, BSFixedString var, TESForm *form, BSFixedString plugin) {
    Key k;
    if (!MakeKey(var.c_str(), plugin.c_str(), k)) return BSFixedString("");
    std::lock_guard<std::mutex> hold(g_auxLock);
    RefEntries *m = FindRefMap(k, false);
    if (!m) return BSFixedString("");
    auto it = m->find(SubjectID(form));
    return (it != m->end() && it->second.type == 4) ? BSFixedString(it->second.str.c_str()) : BSFixedString("");
}

bool RefMapSetFlt(StaticFunctionTag *, BSFixedString var, float val, TESForm *form, BSFixedString plugin) {
    Key k;
    if (!MakeKey(var.c_str(), plugin.c_str(), k)) return false;
    std::lock_guard<std::mutex> hold(g_auxLock);
    AuxVal &slot = (*FindRefMap(k, true))[SubjectID(form)];
    slot.type = 1;
    slot.num = static_cast<double>(val);
    slot.refID = 0;
    slot.str.clear();
    return true;
}

bool RefMapSetRef(StaticFunctionTag *, BSFixedString var, TESForm *val, TESForm *form, BSFixedString plugin) {
    Key k;
    if (!MakeKey(var.c_str(), plugin.c_str(), k)) return false;
    std::lock_guard<std::mutex> hold(g_auxLock);
    AuxVal &slot = (*FindRefMap(k, true))[SubjectID(form)];
    slot.type = 2;
    slot.num = 0.0;
    slot.refID = val ? val->formID : 0;
    slot.str.clear();
    return true;
}

bool RefMapSetStr(StaticFunctionTag *, BSFixedString var, BSFixedString val, TESForm *form, BSFixedString plugin) {
    Key k;
    if (!MakeKey(var.c_str(), plugin.c_str(), k)) return false;
    std::lock_guard<std::mutex> hold(g_auxLock);
    AuxVal &slot = (*FindRefMap(k, true))[SubjectID(form)];
    slot.type = 4;
    slot.num = 0.0;
    slot.refID = 0;
    slot.str = val.c_str() ? val.c_str() : "";
    return true;
}

SInt32 RefMapErase(StaticFunctionTag *, BSFixedString var, TESForm *form, BSFixedString plugin) {
    Key k;
    if (!MakeKey(var.c_str(), plugin.c_str(), k)) return 0;
    std::lock_guard<std::mutex> hold(g_auxLock);
    auto mIt = g_refMap[k.temp].find(k.ns);
    if (mIt == g_refMap[k.temp].end()) return 0;
    auto vIt = mIt->second.find(k.name);
    if (vIt == mIt->second.end()) return 0;
    SInt32 erased = static_cast<SInt32>(vIt->second.erase(SubjectID(form)));
    if (vIt->second.empty()) {
        mIt->second.erase(vIt);
        if (mIt->second.empty()) g_refMap[k.temp].erase(mIt);
    }
    return erased;
}

void RefMapDestroy(StaticFunctionTag *, BSFixedString var, BSFixedString plugin) {
    Key k;
    if (!MakeKey(var.c_str(), plugin.c_str(), k)) return;
    std::lock_guard<std::mutex> hold(g_auxLock);
    auto mIt = g_refMap[k.temp].find(k.ns);
    if (mIt == g_refMap[k.temp].end()) return;
    mIt->second.erase(k.name);
    if (mIt->second.empty()) g_refMap[k.temp].erase(mIt);
    g_refIter.erase(IterKey(k));
}

TESForm *RefMapFirst(StaticFunctionTag *, BSFixedString var, BSFixedString plugin) {
    Key k;
    if (!MakeKey(var.c_str(), plugin.c_str(), k)) return nullptr;
    UInt32 id = 0;
    {
        std::lock_guard<std::mutex> hold(g_auxLock);
        RefEntries *m = FindRefMap(k, false);
        if (m && !m->empty()) {
            id = m->begin()->first;
            g_refIter[IterKey(k)] = id;
        } else {
            g_refIter.erase(IterKey(k));
        }
    }
    return FormOf(id);
}

TESForm *RefMapNext(StaticFunctionTag *, BSFixedString var, BSFixedString plugin) {
    Key k;
    if (!MakeKey(var.c_str(), plugin.c_str(), k)) return nullptr;
    UInt32 id = 0;
    {
        std::lock_guard<std::mutex> hold(g_auxLock);
        std::string ik = IterKey(k);
        auto itPos = g_refIter.find(ik);
        RefEntries *m = FindRefMap(k, false);
        if (m && itPos != g_refIter.end()) {
            auto next = m->upper_bound(itPos->second);
            if (next != m->end()) {
                id = next->first;
                itPos->second = id;
            } else {
                g_refIter.erase(itPos);
            }
        }
    }
    return FormOf(id);
}

// ---- Papyrus natives: JIP string keywords (AssignKeyword / HasKeyword / GetKeywordForms) ----

void AssignKeyword(StaticFunctionTag *, TESForm *form, BSFixedString keyword) {
    if (!form) return;
    std::string key = Lower(keyword.c_str());
    if (key.empty()) return;
    std::lock_guard<std::mutex> hold(g_auxLock);
    g_keywords[key].insert(form->formID);
}

bool HasKeyword(StaticFunctionTag *, TESForm *form, BSFixedString keyword) {
    if (!form) return false;
    std::string key = Lower(keyword.c_str());
    if (key.empty()) return false;
    std::lock_guard<std::mutex> hold(g_auxLock);
    auto it = g_keywords.find(key);
    if (it == g_keywords.end()) return false;
    if (it->second.count(form->formID)) return true;
    auto *ref = DYNAMIC_CAST(form, TESForm, TESObjectREFR);
    return ref && ref->baseForm && it->second.count(ref->baseForm->formID) != 0;
}

VMArray<TESForm *> GetKeywordForms(StaticFunctionTag *, BSFixedString keyword) {
    VMArray<TESForm *> out;
    std::string key = Lower(keyword.c_str());
    if (key.empty()) return out;
    std::vector<UInt32> ids;
    {
        std::lock_guard<std::mutex> hold(g_auxLock);
        auto it = g_keywords.find(key);
        if (it != g_keywords.end()) ids.assign(it->second.begin(), it->second.end());
    }
    for (UInt32 id : ids) {
        if (TESForm *f = FormOf(id)) out.Push(&f);
    }
    return out;
}

}  // namespace

void ForgetTemporaries() {
    std::lock_guard<std::mutex> hold(g_auxLock);
    g_aux[1].clear();
    g_refMap[1].clear();
    g_refIter.clear();
    g_keywords.clear();
}

void InitAuxVarSerialization(void *serialization, UInt32 handle) {
    auto *ser = static_cast<F4SESerializationInterface *>(serialization);
    if (!ser) return;
    ser->SetUniqueID(handle, SERIAL_UID);
    ser->SetRevertCallback(handle, RevertAuxVars);
    ser->SetSaveCallback(handle, SaveAuxVars);
    ser->SetLoadCallback(handle, LoadAuxVars);
    ser->SetFormDeleteCallback(handle, DeleteAuxVarForm);
    _MESSAGE("AuxVar/RefMap serialization registered");
}

void RegisterAuxVars(VirtualMachine *vm) {
    vm->RegisterFunction(new NativeFunction3<StaticFunctionTag, SInt32, TESForm *, BSFixedString, BSFixedString>(
        "AuxVarSize", EXTENDER_SCRIPT, AuxVarSize, vm));
    vm->RegisterFunction(
        new NativeFunction4<StaticFunctionTag, SInt32, TESForm *, BSFixedString, SInt32, BSFixedString>(
            "AuxVarType", EXTENDER_SCRIPT, AuxVarType, vm));
    vm->RegisterFunction(new NativeFunction4<StaticFunctionTag, float, TESForm *, BSFixedString, SInt32, BSFixedString>(
        "AuxVarGetFlt", EXTENDER_SCRIPT, AuxVarGetFlt, vm));
    vm->RegisterFunction(
        new NativeFunction4<StaticFunctionTag, TESForm *, TESForm *, BSFixedString, SInt32, BSFixedString>(
            "AuxVarGetRef", EXTENDER_SCRIPT, AuxVarGetRef, vm));
    vm->RegisterFunction(
        new NativeFunction4<StaticFunctionTag, BSFixedString, TESForm *, BSFixedString, SInt32, BSFixedString>(
            "AuxVarGetStr", EXTENDER_SCRIPT, AuxVarGetStr, vm));
    vm->RegisterFunction(
        new NativeFunction5<StaticFunctionTag, bool, TESForm *, BSFixedString, float, SInt32, BSFixedString>(
            "AuxVarSetFlt", EXTENDER_SCRIPT, AuxVarSetFlt, vm));
    vm->RegisterFunction(
        new NativeFunction5<StaticFunctionTag, bool, TESForm *, BSFixedString, TESForm *, SInt32, BSFixedString>(
            "AuxVarSetRef", EXTENDER_SCRIPT, AuxVarSetRef, vm));
    vm->RegisterFunction(
        new NativeFunction5<StaticFunctionTag, bool, TESForm *, BSFixedString, BSFixedString, SInt32, BSFixedString>(
            "AuxVarSetStr", EXTENDER_SCRIPT, AuxVarSetStr, vm));
    vm->RegisterFunction(
        new NativeFunction4<StaticFunctionTag, SInt32, TESForm *, BSFixedString, SInt32, BSFixedString>(
            "AuxVarErase", EXTENDER_SCRIPT, AuxVarErase, vm));
    vm->RegisterFunction(new NativeFunction3<StaticFunctionTag, void, TESForm *, SInt32, BSFixedString>(
        "AuxVarEraseAll", EXTENDER_SCRIPT, AuxVarEraseAll, vm));

    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, SInt32, BSFixedString, BSFixedString>(
        "RefMapSize", EXTENDER_SCRIPT, RefMapSize, vm));
    vm->RegisterFunction(new NativeFunction3<StaticFunctionTag, SInt32, BSFixedString, TESForm *, BSFixedString>(
        "RefMapGetType", EXTENDER_SCRIPT, RefMapGetType, vm));
    vm->RegisterFunction(new NativeFunction3<StaticFunctionTag, float, BSFixedString, TESForm *, BSFixedString>(
        "RefMapGetFlt", EXTENDER_SCRIPT, RefMapGetFlt, vm));
    vm->RegisterFunction(new NativeFunction3<StaticFunctionTag, TESForm *, BSFixedString, TESForm *, BSFixedString>(
        "RefMapGetRef", EXTENDER_SCRIPT, RefMapGetRef, vm));
    vm->RegisterFunction(
        new NativeFunction3<StaticFunctionTag, BSFixedString, BSFixedString, TESForm *, BSFixedString>(
            "RefMapGetStr", EXTENDER_SCRIPT, RefMapGetStr, vm));
    vm->RegisterFunction(new NativeFunction4<StaticFunctionTag, bool, BSFixedString, float, TESForm *, BSFixedString>(
        "RefMapSetFlt", EXTENDER_SCRIPT, RefMapSetFlt, vm));
    vm->RegisterFunction(
        new NativeFunction4<StaticFunctionTag, bool, BSFixedString, TESForm *, TESForm *, BSFixedString>(
            "RefMapSetRef", EXTENDER_SCRIPT, RefMapSetRef, vm));
    vm->RegisterFunction(
        new NativeFunction4<StaticFunctionTag, bool, BSFixedString, BSFixedString, TESForm *, BSFixedString>(
            "RefMapSetStr", EXTENDER_SCRIPT, RefMapSetStr, vm));
    vm->RegisterFunction(new NativeFunction3<StaticFunctionTag, SInt32, BSFixedString, TESForm *, BSFixedString>(
        "RefMapErase", EXTENDER_SCRIPT, RefMapErase, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, void, BSFixedString, BSFixedString>(
        "RefMapDestroy", EXTENDER_SCRIPT, RefMapDestroy, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, TESForm *, BSFixedString, BSFixedString>(
        "RefMapFirst", EXTENDER_SCRIPT, RefMapFirst, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, TESForm *, BSFixedString, BSFixedString>(
        "RefMapNext", EXTENDER_SCRIPT, RefMapNext, vm));

    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, void, TESForm *, BSFixedString>(
        "AssignKeyword", EXTENDER_SCRIPT, AssignKeyword, vm));
    vm->RegisterFunction(new NativeFunction2<StaticFunctionTag, bool, TESForm *, BSFixedString>(
        "HasKeyword", EXTENDER_SCRIPT, HasKeyword, vm));
    vm->RegisterFunction(new NativeFunction1<StaticFunctionTag, VMArray<TESForm *>, BSFixedString>(
        "GetKeywordForms", EXTENDER_SCRIPT, GetKeywordForms, vm));
    AnyThread(vm, {"AuxVarSize", "AuxVarType", "AuxVarGetFlt", "AuxVarGetRef", "AuxVarGetStr",
                    "AuxVarSetFlt", "AuxVarSetRef", "AuxVarSetStr", "AuxVarErase", "AuxVarEraseAll",
                    "RefMapSize", "RefMapGetType", "RefMapGetFlt", "RefMapGetRef", "RefMapGetStr",
                    "RefMapSetFlt", "RefMapSetRef", "RefMapSetStr", "RefMapErase", "RefMapDestroy", "RefMapFirst", "RefMapNext",
                    "AssignKeyword", "HasKeyword", "GetKeywordForms"});
}

}  // namespace condition
