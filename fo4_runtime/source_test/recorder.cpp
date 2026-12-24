// SourceRecorder: the original games' side of the story-run answer key. One
// 32-bit plugin, test-only and never shipped, that both FOSE (Fallout 3) and
// NVSE (New Vegas) load. It writes one timeline of what the game does, wide
// enough that a run never has to be recorded again for a missing field:
//
//   header   schema, recorder, game, extender, the load order (`mod` lines)
//   world    cells, game time, every global and every quest's running flag,
//            stage, objectives and script variables (full state first, then
//            changes)
//   actors   every loaded actor (New Vegas: the process manager's high and
//            middle-high lists; Fallout 3: the player's cell), loading and
//            unloading, position and heading, package, AI procedure, sitting,
//            talking, the idle playing (New Vegas), the line a SayTo is saying
//   events   New Vegas: each line begun and ended, and xNVSE's game events
//            (events.cpp)
//
// Every read is guarded; a reader that faults is logged once and turned off,
// so a wrong layout shows in the timeline instead of crashing the game.
//
// Layouts: Fallout 3 from the FOSE 1.3 beta 2 source (references\FOSE), for
// 1.7.0.3 and the German no-gore 1.7.0.3; New Vegas from JIP LN NVSE
// (references\JIP-LN-NVSE), for 1.4.0.525. The process and SayTo layouts are
// JIP's for both.
//
// Environment:
//   SOURCE_RECORD       the timeline file (default: source_timeline.log beside the exe)
//   SOURCE_RECORD_MENU  console lines, ';'-separated, run once at the main menu
//   SOURCE_RECORD_CELL  console lines run once the player is in a cell (New Vegas: and no menu has been
//                       open for 5 s, so the DLCs' new-game message boxes are gone)
//   SOURCE_RECORD_SKIP  New Vegas: "events" and/or "lines" leaves that part out
//   SOURCE_RECORD_ANSWER  New Vegas: when set, presses Enter on any message box (no player to click OK)
//   SOURCE_RECORD_CASE  a case's steps, converted from a Fallout 4 story case (tools\live\source_case.py),
//                       run in turn from the main menu on (case.cpp)
//
// See: docs/fork/fo4_source_recording_plan.md#gaps

#include "recorder.h"

#include <windows.h>

#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <set>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <vector>

// ---------------------------------------------------------------------------
// Guarded reads and the timeline writer
// ---------------------------------------------------------------------------

namespace rec {

namespace {
FILE* g_out = nullptr;
DWORD g_startTick = 0;
CRITICAL_SECTION g_lock;
}  // namespace

bool ReadBytes(std::uintptr_t addr, void* out, std::size_t size) {
    if (addr < 0x10000) return false;
    __try {
        std::memcpy(out, reinterpret_cast<const void*>(addr), size);
        return true;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return false;
    }
}

std::uintptr_t Ptr(std::uintptr_t addr) {
    std::uintptr_t value = 0;
    return ReadBytes(addr, &value, sizeof value) ? value : 0;
}

std::uint32_t IdOf(std::uintptr_t form) {
    std::uint32_t id = 0;
    return form && ReadBytes(form + 0x0C, &id, sizeof id) ? id : 0;
}

void Emit(const char* format, ...) {
    if (!g_out) return;
    char line[1024];
    int head = std::snprintf(line, sizeof line, "%lu|", static_cast<unsigned long>(GetTickCount() - g_startTick));
    va_list args;
    va_start(args, format);
    std::vsnprintf(line + head, sizeof line - head, format, args);
    va_end(args);
    EnterCriticalSection(&g_lock);
    std::fputs(line, g_out);
    std::fputc('\n', g_out);
    LeaveCriticalSection(&g_lock);
}

void Flush() {
    EnterCriticalSection(&g_lock);
    if (g_out) std::fflush(g_out);
    LeaveCriticalSection(&g_lock);
}

void OpenTimeline() {
    char path[MAX_PATH] = {};
    const char* chosen = std::getenv("SOURCE_RECORD");
    if (!chosen) {
        GetModuleFileNameA(nullptr, path, MAX_PATH);
        char* slash = std::strrchr(path, '\\');
        std::strcpy(slash ? slash + 1 : path, "source_timeline.log");
        chosen = path;
    }
    InitializeCriticalSection(&g_lock);
    g_out = std::fopen(chosen, "w");
    g_startTick = GetTickCount();
}

}  // namespace rec

namespace {

using namespace rec;

// ---------------------------------------------------------------------------
// The script extenders' plugin ABI (FOSE and NVSE PluginAPI.h, CommandTable.h):
// the leading fields both share.
// ---------------------------------------------------------------------------

struct XSEInterface {
    std::uint32_t xseVersion;
    std::uint32_t runtimeVersion;
    std::uint32_t editorVersion;
    std::uint32_t isEditor;
    void* registerCommand;
    void* setOpcodeBase;
    void* (*QueryInterface)(std::uint32_t id);
    std::uint32_t (*GetPluginHandle)();
};

// NVSE's messaging interface (PluginAPI.h NVSEMessagingInterface).
struct XSEMessage {
    const char* sender;
    std::uint32_t type, dataLen;
    void* data;
};
struct MessagingInterface {
    std::uint32_t version;
    bool (*RegisterListener)(std::uint32_t listener, const char* sender, void (*handler)(XSEMessage*));
};

struct PluginInfo {
    std::uint32_t infoVersion;
    const char* name;
    std::uint32_t version;
};

using EvalFn = bool (*)(void* thisObj, void* arg1, void* arg2, double* result);

struct CommandInfo {
    const char* longName;
    const char* shortName;
    std::uint32_t opcode;
    const char* helpText;
    std::uint16_t needsParent;
    std::uint16_t numParams;
    void* params;
    void* execute;
    void* parse;
    EvalFn eval;
    std::uint32_t flags;
};

struct CommandTableInterface {
    std::uint32_t version;
    const CommandInfo* (*Start)();
    const CommandInfo* (*End)();
    const CommandInfo* (*GetByOpcode)(std::uint32_t opcode);
    const CommandInfo* (*GetByName)(const char* name);
};

struct NVSEConsoleInterface {
    std::uint32_t version;
    bool (*RunScriptLine)(const char* line, void* ref);
};

constexpr std::uint32_t kRecorderVersion = 5;
constexpr std::uint32_t kFoseCommandTable = 5, kNvseConsole = 1, kNvseCommandTable = 3, kNvseEvents = 8;
// NVSE's messaging interface, and its message once every plugin has set up (after their own hooks).
constexpr std::uint32_t kNvseMessaging = 2, kDeferredInit = 18;
constexpr std::uint32_t kFo3Runtime = 0x01070030, kFo3RuntimeNoGore = 0x01070031, kFose13 = 0x01030000;
constexpr std::uint32_t kFnvRuntime = 0x040020D0;

// ---------------------------------------------------------------------------
// Form types (the same in both games) and each game's layouts
// ---------------------------------------------------------------------------

constexpr std::uint8_t kTypeTalkingActivator = 0x16;
constexpr std::uint8_t kTypeGlobal = 0x06;
constexpr std::uint8_t kTypeCell = 0x39;
constexpr std::uint8_t kTypeACHR = 0x3B;
constexpr std::uint8_t kTypeACRE = 0x3C;
constexpr std::uint8_t kTypeTopic = 0x45;
constexpr std::uint8_t kTypeInfo = 0x46;
constexpr std::uint8_t kTypeQuest = 0x47;
constexpr std::uint8_t kTypeIdle = 0x48;
constexpr std::uint8_t kTypePackage = 0x49;
constexpr std::uint8_t kExtraSayTo = 0x75;  // ExtraSayToTopicInfo, 0x18: INFO, topic, quest from 0C, by type

constexpr std::uintptr_t kFormType = 0x04;
constexpr std::uintptr_t kProcessPackage = 0x04;  // BaseProcess::currentPackage.package
constexpr std::uintptr_t kProcessLevel = 0x28;    // 0 High, 1 MiddleHigh: the two with AnimData
constexpr std::uintptr_t kCellObjects = 0xAC;
constexpr std::uintptr_t kQuestRunning = 0x3C;
constexpr std::uintptr_t kQuestObjectives = 0x4C;  // tList of objectives and (New Vegas) local variable entries
constexpr std::uintptr_t kQuestEvents = 0x5C;      // ScriptEventList: its variable list head at +0C
constexpr std::uintptr_t kQuestStage = 0x60;
constexpr std::uintptr_t kQuestStages = 0x44;  // tList of StageInfo {UInt8 stage, UInt8 isDone, ...} (xNVSE)
constexpr std::uintptr_t kQuestEditorId = 0x64;  // String {char*, UInt16 len, UInt16 size}
constexpr std::uintptr_t kObjectiveQuest = 0x10, kObjectiveStatus = 0x20;  // BGSQuestObjective; id at +04
constexpr std::uintptr_t kGlobalValue = 0x24;
constexpr std::uintptr_t kModName = 0x20, kModsLoaded = 0x0C;  // ModInfo::name; ModList's count, then array
constexpr std::uint32_t kGameHour = 0x38, kGameDaysPassed = 0x39;  // both games' time globals

// Where one game keeps what the timeline reads; a zero offset is a read the game lacks.
struct Layout {
    const char* game;
    std::uintptr_t player, dataHandler;  // the globals holding the singletons
    std::uintptr_t refBase, refRotZ, refPos, refCell, refExtraHead;
    std::uintptr_t actorProcess, dataQuests, dataGlobals, dataMods, playerTopic;
    std::uintptr_t animData, idleDone;  // MiddleHighProcess::animData; the engine's "idle finished" test
    std::uintptr_t processManager;      // ProcessManager: objects array at +04, begin/end offsets at +14/+24
    std::uintptr_t interfaceManager;    // the global holding InterfaceManager: open menu IDs at +0x114
    // The player's camera point (the crosshair's ray start): the first-person eye, plus the third-person offset
    // while the byte at `thirdPerson` is set (JIP's GetCrosshairRef).
    std::uintptr_t eye, eyeThird, thirdPerson;
};

constexpr Layout kFallout3{"fallout3", 0x0107A104, 0x0106CDCC, 0x1C, 0x28, 0x2C, 0x3C, 0x44,
                           0x60, 0xD4, 0xAC, 0x19C, 0x604, 0, 0, 0, 0, 0, 0, 0};
constexpr Layout kFallout3NoGore{"fallout3", 0x01077104, 0x01069DCC, 0x1C, 0x28, 0x2C, 0x3C, 0x44,
                                 0x60, 0xD4, 0xAC, 0x19C, 0x604, 0, 0, 0, 0, 0, 0, 0};
constexpr Layout kNewVegas{"falloutnv", 0x011DEA3C, 0x011C3F2C, 0x20, 0x2C, 0x30, 0x40, 0x48,
                           0x68, 0x118, 0xE8, 0x210, 0, 0x1C0, 0x4985F0, 0x11E0E80, 0x11D8A80,
                           0xDD4, 0xD58, 0x64B};
constexpr std::uintptr_t kMenuStack = 0x114;
constexpr std::uint32_t kMessageMenu = 1001;

// The console's own run path in Fallout 3 1.7.0.3 English (ConsoleManager's
// line handler at 0x62B620, matched call for call against New Vegas's at
// 0x71C3A4). FOSE 1.3 beta 2 leaves its console interface out; NVSE has one.
struct ConsoleCalls {
    std::uintptr_t construct, markTemporary, setText, run, destruct, manager;
};
constexpr ConsoleCalls kConsole17{0x517010, 0x4553B0, 0x517450, 0x518D30, 0x519960, 0x1075D18};
constexpr std::size_t kScriptSize = 0x54;  // FOSE GameForms.h: STATIC_ASSERT(sizeof(Script) == 0x54)
using ThisCall = void(__thiscall*)(void*);
using SetTextCall = void(__thiscall*)(void*, const char*);
using RunCall = bool(__thiscall*)(void*, void*, int, void*);
using IdleDoneCall = bool(__cdecl*)(std::uintptr_t);

// Positions: how often an actor near the player, and one farther away, is sampled.
constexpr DWORD kNearMs = 100, kFarMs = 1000;
constexpr float kNear = 4000.0f;

// ---------------------------------------------------------------------------
// Guarded reads of game objects
// ---------------------------------------------------------------------------

std::uint8_t TypeOf(std::uintptr_t form) {
    std::uint8_t type = 0;
    return ReadBytes(form + kFormType, &type, 1) ? type : 0;
}

// The form at `form` when it is of `type`, else 0.
std::uintptr_t Typed(std::uintptr_t form, std::uint8_t type) {
    return form && TypeOf(form) == type ? form : 0;
}

bool CallEval(EvalFn fn, std::uintptr_t ref, std::uintptr_t arg, double* out, std::uintptr_t arg2 = 0) {
    __try {
        return fn(reinterpret_cast<void*>(ref), reinterpret_cast<void*>(arg), reinterpret_cast<void*>(arg2), out);
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return false;
    }
}

bool CallIdleDone(std::uintptr_t fn, std::uintptr_t idle, bool* done) {
    __try {
        *done = reinterpret_cast<IdleDoneCall>(fn)(idle);
        return true;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return false;
    }
}

// Each item of the tList whose first node sits at `node`.
std::vector<std::uintptr_t> ListItems(std::uintptr_t node) {
    std::vector<std::uintptr_t> items;
    for (int guard = 0; node && guard < 200000; ++guard) {
        std::uintptr_t pair[2] = {0, 0};
        if (!ReadBytes(node, pair, sizeof pair)) break;
        if (pair[0]) items.push_back(pair[0]);
        node = pair[1];
    }
    return items;
}

std::string EditorId(std::uintptr_t quest) {
    struct { std::uintptr_t data; std::uint16_t len, size; } str{};
    char text[129] = {};
    if (!ReadBytes(quest + kQuestEditorId, &str, sizeof str) || !str.data) return "";
    std::size_t len = str.len < 128 ? str.len : 128;
    return ReadBytes(str.data, text, len) ? std::string(text, len) : "";
}

float FloatAt(std::uintptr_t addr) {
    float value = 0;
    return ReadBytes(addr, &value, sizeof value) ? value : 0;
}

// A reader that faulted once is reported and switched off.
struct Reader {
    const char* name;
    bool off;
};

bool Usable(Reader& reader, bool ok) {
    if (!ok && !reader.off) {
        reader.off = true;
        Emit("fault|%s", reader.name);
    }
    return !reader.off;
}

// ---------------------------------------------------------------------------
// State
// ---------------------------------------------------------------------------

struct ActorState {
    std::uint32_t base = 0, package = 0, info = 0, idle = 0;
    int procedure = -1, sitting = -1, talking = -1, loaded = 0;
    float pos[4] = {1e9f, 0, 0, 0};
    DWORD posTick = 0;
    bool seen = false;
};

struct VarState {
    double value = 0;
    DWORD tick = 0;
    bool seen = false;
};

struct QuestState {
    int running = -1, stage = -1;
    std::set<int> done;
    std::unordered_map<std::uint32_t, std::uint32_t> objectives;
    std::unordered_map<std::uint32_t, VarState> vars;
};

const Layout* g_game = nullptr;
const ConsoleCalls* g_console = nullptr;
NVSEConsoleInterface* g_nvseConsole = nullptr;
EvalFn g_getSitting = nullptr, g_isTalking = nullptr, g_getProcedure = nullptr, g_getStage = nullptr;
Reader g_readPackage{"package", false}, g_readSitting{"GetSitting", false}, g_readTalking{"IsTalking", false};
Reader g_readProcedure{"GetCurrentAIProcedure", false}, g_readStage{"GetStage", false};
Reader g_readIdle{"idle", false};
std::unordered_map<std::uint32_t, ActorState> g_actors;
std::unordered_map<std::uintptr_t, QuestState> g_quests;
std::unordered_map<std::uint32_t, float> g_globals;
std::uint32_t g_cell = 0, g_topic = 0;
float g_days = -1, g_playerPos[3] = {0, 0, 0};
DWORD g_daysTick = 0;
bool g_menuRan = false, g_cellRan = false, g_modsWritten = false;
DWORD g_menuSince = 0;
CommandTableInterface* g_table = nullptr;
std::vector<std::string> g_mods;
std::vector<std::uint32_t> g_menuIds;
// Fallout 3's LookupFormByID (FOSE GameAPI.cpp, by runtime); New Vegas reads its form map instead.
std::uintptr_t g_lookupCall = 0;
constexpr std::uintptr_t kFo3Lookup = 0x455190, kFo3LookupNoGore = 0x455270;
constexpr std::uintptr_t kFnvFormMap = 0x11C54C0;  // NiTPointerMap<TESForm>: buckets count +04, buckets +08
using LookupCall = std::uintptr_t(__cdecl*)(std::uint32_t);

// ---------------------------------------------------------------------------
// The console
// ---------------------------------------------------------------------------

// Runs one console line the way Fallout 3's console does; false when it faulted or had no context.
bool RunFallout3Line(const char* line) {
    std::uintptr_t manager = Ptr(g_console->manager);
    void* context = reinterpret_cast<void*>(manager ? Ptr(manager) : 0);
    if (!context) return false;
    alignas(8) unsigned char script[kScriptSize + 0x40] = {};
    __try {
        reinterpret_cast<ThisCall>(g_console->construct)(script);
        reinterpret_cast<ThisCall>(g_console->markTemporary)(script);
        reinterpret_cast<SetTextCall>(g_console->setText)(script, line);
        reinterpret_cast<RunCall>(g_console->run)(script, context, 1, nullptr);
        reinterpret_cast<ThisCall>(g_console->destruct)(script);
        return true;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return false;
    }
}

// One console line, run on `ref` when given (NVSE's RunScriptLine takes the calling reference; Fallout 3's runs
// on none). False only when it faulted: RunScriptLine's bool is whatever AL holds when New Vegas's compile-and-run
// (0x5AC400, void in fnv_decomp tesscript.cpp) returns, so a line that ran can come back false, as
// `setstage DLC01Quest03 155` did in Tale of Two Wastelands after its stage had disabled all nine riot slaves.
bool ConsoleLine(const char* line, std::uintptr_t ref = 0) {
    if (!g_nvseConsole) return RunFallout3Line(line);
    __try {
        g_nvseConsole->RunScriptLine(line, reinterpret_cast<void*>(ref));
        return true;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return false;
    }
}

void RunLines(const char* env) {
    const char* text = std::getenv(env);
    if (!text) return;
    if (!g_console && !g_nvseConsole) {
        Emit("fault|no console path for this runtime");
        return;
    }
    std::string all(text), line;
    for (std::size_t start = 0; start <= all.size();) {
        std::size_t end = all.find(';', start);
        line = all.substr(start, end == std::string::npos ? std::string::npos : end - start);
        if (!line.empty()) {
            Emit("cmd|%s", line.c_str());
            Flush();
            if (!ConsoleLine(line.c_str())) Emit("fault|console line %s", line.c_str());
        }
        if (end == std::string::npos) break;
        start = end + 1;
    }
}

// ---------------------------------------------------------------------------
// Actors
// ---------------------------------------------------------------------------

int EvalInt(EvalFn fn, Reader& reader, std::uintptr_t ref, std::uintptr_t arg) {
    double value = 0;
    if (!fn || reader.off) return -1;
    return Usable(reader, CallEval(fn, ref, arg, &value)) ? static_cast<int>(value) : -1;
}

// The INFO and topic a SayTo is saying on `ref`, from its ExtraSayToTopicInfo.
void SayTo(std::uintptr_t ref, std::uintptr_t* info, std::uintptr_t* topic) {
    *info = *topic = 0;
    std::uintptr_t extra = Ptr(ref + g_game->refExtraHead);
    for (int guard = 0; extra && guard < 256; ++guard) {
        std::uint8_t type = 0;
        if (!ReadBytes(extra + 4, &type, 1)) return;
        if (type == kExtraSayTo) {
            for (std::uintptr_t field = 0x0C; field <= 0x14; field += 4) {
                std::uintptr_t form = Ptr(extra + field);
                if (!*info) *info = Typed(form, kTypeInfo);
                if (!*topic) *topic = Typed(form, kTypeTopic);
            }
            return;
        }
        extra = Ptr(extra + 8);
    }
}

std::uint32_t PackageOf(std::uintptr_t process) {
    if (g_readPackage.off) return 0;
    std::uintptr_t package = process ? Ptr(process + kProcessPackage) : 0;
    Usable(g_readPackage, !package || TypeOf(package) == kTypePackage);
    return g_readPackage.off ? 0 : IdOf(package);
}

// The idle `process` is playing, as JIP's AnimData::GetPlayedIdle reads it: the queued one, else the
// current one unless the engine calls it finished.
std::uint32_t IdleOf(std::uintptr_t process) {
    std::uint32_t level = 9;
    if (!g_game->animData || g_readIdle.off || !ReadBytes(process + kProcessLevel, &level, 4) || level > 1) return 0;
    std::uintptr_t anim = Ptr(process + g_game->animData);
    std::uintptr_t queued = anim ? Ptr(Ptr(anim + 0x128) + 0x2C) : 0;
    if (queued) return IdOf(Typed(queued, kTypeIdle));
    std::uintptr_t idle = anim ? Ptr(Ptr(anim + 0x124) + 0x2C) : 0;
    bool done = false;
    if (!idle || !Usable(g_readIdle, CallIdleDone(g_game->idleDone, idle, &done)) || done) return 0;
    return IdOf(Typed(idle, kTypeIdle));
}

void Changed(const char* kind, std::uint32_t ref, int& held, int now) {
    if (now != held) {
        held = now;
        Emit("%s|%08X|%d", kind, ref, now);
    }
}

void ChangedForm(const char* kind, std::uint32_t ref, std::uint32_t& held, std::uint32_t now) {
    if (now != held) {
        held = now;
        Emit("%s|%08X|%08X", kind, ref, now);
    }
}

// Position and heading (degrees), every 100 ms near the player and every second beyond, when moved.
void SamplePosition(std::uintptr_t ref, std::uint32_t id, ActorState& state) {
    float now[4] = {0, 0, 0, 0};
    if (!Place(ref, now)) return;
    float dx = now[0] - g_playerPos[0], dy = now[1] - g_playerPos[1];
    DWORD tick = GetTickCount(), every = dx * dx + dy * dy < kNear * kNear ? kNearMs : kFarMs;
    bool moved = std::fabs(now[0] - state.pos[0]) + std::fabs(now[1] - state.pos[1]) +
                 std::fabs(now[2] - state.pos[2]) >= 1.0f || std::fabs(now[3] - state.pos[3]) >= 1.0f;
    if (!moved || tick - state.posTick < every) return;
    std::memcpy(state.pos, now, sizeof now);
    state.posTick = tick;
    Emit("pos|%08X|%.1f|%.1f|%.1f|%.1f", id, now[0], now[1], now[2], now[3]);
}

void SampleActor(std::uintptr_t ref, bool isActor) {
    std::uint32_t id = IdOf(ref);
    ActorState& state = g_actors[id];
    if (!state.seen) {
        state.seen = true;
        state.base = IdOf(Ptr(ref + g_game->refBase));
        Emit("actor|%08X|%08X", id, state.base);
    }
    Changed("loaded", id, state.loaded, 1);
    SamplePosition(ref, id, state);
    std::uintptr_t info = 0, topic = 0;
    SayTo(ref, &info, &topic);
    if (IdOf(info) != state.info) {
        state.info = IdOf(info);
        Emit("sayto|%08X|%08X|%08X", id, state.info, IdOf(topic));
    }
    if (!isActor) return;
    std::uintptr_t process = Ptr(ref + g_game->actorProcess);
    Changed("talk", id, state.talking, EvalInt(g_isTalking, g_readTalking, ref, 0));
    ChangedForm("pkg", id, state.package, PackageOf(process));
    ChangedForm("idle", id, state.idle, process ? IdleOf(process) : 0);
    Changed("proc", id, state.procedure, EvalInt(g_getProcedure, g_readProcedure, ref, 0));
    Changed("sit", id, state.sitting, EvalInt(g_getSitting, g_readSitting, ref, 0));
}

// The actors the process manager keeps in high and middle-high processing: every loaded actor.
std::vector<std::uintptr_t> LoadedActors() {
    std::vector<std::uintptr_t> actors;
    std::uintptr_t manager = g_game->processManager;
    std::uintptr_t objects = manager ? Ptr(manager + 0x08) : 0;
    std::uint32_t begin[4] = {}, end[4] = {};
    if (!objects || !ReadBytes(manager + 0x14, begin, sizeof begin) || !ReadBytes(manager + 0x24, end, sizeof end))
        return actors;
    for (int level = 0; level < 2; ++level)
        for (std::uint32_t i = begin[level]; i < end[level] && i - begin[level] < 4096; ++i) {
            std::uintptr_t ref = Ptr(objects + i * 4);
            std::uint8_t type = TypeOf(ref);
            if (type == kTypeACHR || type == kTypeACRE) actors.push_back(ref);
        }
    return actors;
}

void SampleActors(std::uintptr_t player) {
    std::uintptr_t cell = Typed(Ptr(player + g_game->refCell), kTypeCell);
    if (IdOf(cell) != g_cell) {
        g_cell = IdOf(cell);
        Emit("cell|%08X", g_cell);
    }
    ReadBytes(player + g_game->refPos, g_playerPos, sizeof g_playerPos);
    std::unordered_set<std::uint32_t> now{IdOf(player)};
    SampleActor(player, true);
    for (std::uintptr_t ref : ListItems(cell ? cell + kCellObjects : 0)) {
        std::uint8_t type = TypeOf(ref);
        bool actor = type == kTypeACHR || type == kTypeACRE;
        if ((actor || TypeOf(Ptr(ref + g_game->refBase)) == kTypeTalkingActivator) && now.insert(IdOf(ref)).second)
            SampleActor(ref, actor);
    }
    for (std::uintptr_t ref : LoadedActors())
        if (now.insert(IdOf(ref)).second) SampleActor(ref, true);
    for (auto& [id, state] : g_actors)
        if (!now.count(id)) Changed("loaded", id, state.loaded, 0);
    std::uint32_t topic = g_game->playerTopic ? IdOf(Typed(Ptr(player + g_game->playerTopic), kTypeTopic)) : 0;
    if (topic != g_topic) {
        g_topic = topic;
        Emit("ptopic|%08X", topic);
    }
}

// ---------------------------------------------------------------------------
// Quests, globals, game time and the load order
// ---------------------------------------------------------------------------

int QuestStage(std::uintptr_t quest) {
    if (g_getStage) return EvalInt(g_getStage, g_readStage, 0, quest);
    std::uint8_t stage = 0;
    return ReadBytes(quest + kQuestStage, &stage, 1) ? stage : -1;
}

// Each objective's status (bit 0 shown, bit 1 completed): the list's entries that point back at the quest.
void SampleObjectives(std::uintptr_t quest, const std::string& name, QuestState& state) {
    for (std::uintptr_t entry : ListItems(quest + kQuestObjectives)) {
        if (Ptr(entry + kObjectiveQuest) != quest) continue;
        std::uint32_t id = 0, status = 0;
        if (!ReadBytes(entry + 4, &id, 4) || !ReadBytes(entry + kObjectiveStatus, &status, 4)) continue;
        auto held = state.objectives.find(id);
        if (held != state.objectives.end() && held->second == status) continue;
        state.objectives[id] = status;
        Emit("obj|%s|%08X|%u|%u", name.c_str(), IdOf(quest), id, status);
    }
}

// The quest script's variables: whole numbers at once, fractions (timers) at most once a second.
void SampleVariables(std::uintptr_t quest, const std::string& name, QuestState& state) {
    std::uintptr_t events = Ptr(quest + kQuestEvents);
    DWORD tick = GetTickCount();
    for (std::uintptr_t var : ListItems(events ? Ptr(events + 0x0C) : 0)) {
        std::uint32_t id = 0;
        double value = 0;
        if (!ReadBytes(var, &id, 4) || !ReadBytes(var + 8, &value, 8)) continue;
        VarState& held = state.vars[id];
        if (held.seen && value == held.value) continue;
        bool whole = value == std::floor(value);
        if (held.seen && !whole && tick - held.tick < 1000) continue;
        held = {value, tick, true};
        Emit("var|%s|%08X|%u|%.17g", name.c_str(), IdOf(quest), id, value);
    }
}

// Each stage of `quest` whose done flag set since the last sample: every SetStage, even two in one tick.
void SampleDone(std::uintptr_t quest, const std::string& name, QuestState& state) {
    for (std::uintptr_t info : ListItems(quest + kQuestStages)) {
        std::uint8_t entry[2] = {};
        if (!ReadBytes(info, entry, sizeof entry) || !entry[1] || !state.done.insert(entry[0]).second) continue;
        Emit("done|%s|%08X|%d", name.c_str(), IdOf(quest), entry[0]);
    }
}

void SampleQuests() {
    std::uintptr_t data = Ptr(g_game->dataHandler);
    for (std::uintptr_t quest : ListItems(data ? data + g_game->dataQuests : 0)) {
        if (TypeOf(quest) != kTypeQuest) continue;
        QuestState& state = g_quests[quest];
        std::uint8_t flags = 0;
        int running = ReadBytes(quest + kQuestRunning, &flags, 1) ? flags & 1 : -1;
        int stage = QuestStage(quest);
        std::string name = EditorId(quest);
        if (running != state.running) Emit("quest|%s|%08X|%d", name.c_str(), IdOf(quest), running);
        if (stage != state.stage) Emit("stage|%s|%08X|%d", name.c_str(), IdOf(quest), stage);
        state.running = running;
        state.stage = stage;
        SampleDone(quest, name, state);
        SampleObjectives(quest, name, state);
        SampleVariables(quest, name, state);
    }
}

// Every global's value on change, except the clock's, which goes in a `gtime` line once a second.
void SampleGlobals() {
    std::uintptr_t data = Ptr(g_game->dataHandler);
    DWORD tick = GetTickCount();
    for (std::uintptr_t global : ListItems(data ? data + g_game->dataGlobals : 0)) {
        if (TypeOf(global) != kTypeGlobal) continue;
        std::uint32_t id = IdOf(global);
        float value = FloatAt(global + kGlobalValue);
        if (id == kGameDaysPassed && value != g_days && tick - g_daysTick >= 1000) {
            g_days = value;
            g_daysTick = tick;
            Emit("gtime|%.6f", value);
        }
        if (id == kGameDaysPassed || id == kGameHour) continue;
        auto held = g_globals.find(id);
        if (held != g_globals.end() && held->second == value) continue;
        g_globals[id] = value;
        Emit("global|%08X|%.9g", id, value);
    }
}

// The load order, once the game has loaded its plugins.
void WriteMods() {
    std::uintptr_t data = Ptr(g_game->dataHandler);
    std::uint32_t count = 0;
    if (g_modsWritten || !data || !ReadBytes(data + g_game->dataMods + kModsLoaded - 4, &count, 4) || !count) return;
    g_modsWritten = true;
    for (std::uint32_t i = 0; i < count && i < 0xFF; ++i) {
        char name[0x101] = {};
        std::uintptr_t mod = Ptr(data + g_game->dataMods + kModsLoaded + i * 4);
        if (mod && ReadBytes(mod + kModName, name, 0x100)) Emit("mod|%02X|%s", i, name);
        g_mods.emplace_back(name);
    }
}

std::uintptr_t CallLookup(std::uint32_t id) {
    __try {
        return reinterpret_cast<LookupCall>(g_lookupCall)(id);
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return 0;
    }
}

// New Vegas's form map, as NiTPointerMap::Lookup walks it: the bucket is the ID modulo the bucket count.
std::uintptr_t MapLookup(std::uint32_t id) {
    std::uintptr_t map = Ptr(kFnvFormMap);
    std::uint32_t count = 0;
    if (!map || !ReadBytes(map + 4, &count, 4) || !count) return 0;
    std::uintptr_t entry = Ptr(Ptr(map + 8) + (id % count) * 4);
    for (int guard = 0; entry && guard < 4096; ++guard, entry = Ptr(entry)) {
        std::uint32_t key = 0;
        if (ReadBytes(entry + 4, &key, 4) && key == id) return Ptr(entry + 8);
    }
    return 0;
}

// ---------------------------------------------------------------------------
// The tick: the game's PeekMessageA, between frames on the main thread. Both
// exes call it through their import table from WinMain's message loop.
// ---------------------------------------------------------------------------

std::string g_menus;
DWORD g_answerTick = 0, g_menusSince = 0;
// New Vegas: InterfaceManager's mode (1 game, 2 menus) and the menu a pick or activation asked for, which the
// interface opens next frame only in game mode (fnv_decomp FUN_007094f0: 4 is the dialogue menu), with its ref.
constexpr std::uintptr_t kInterfaceMode = 0x0C, kPendingMenu = 0x11D8950;
std::uint32_t g_ui[3] = {~0u, 0, 0};
// How long the game must go with no menu open before the cell's console lines run.
constexpr DWORD kQuietMs = 5000;
unsigned g_answers = 0;

// The open menus, by ID, on change; with SOURCE_RECORD_ANSWER set, a message box gets Down (selecting its
// first button) and Enter, in turn, once a second.
void SampleMenus() {
    std::uintptr_t manager = g_game->interfaceManager ? Ptr(g_game->interfaceManager) : 0;
    std::uint32_t stack[10] = {};
    if (!manager || !ReadBytes(manager + kMenuStack, stack, sizeof stack)) return;
    std::string now;
    bool message = false;
    g_menuIds.clear();
    for (std::uint32_t id : stack)
        if (id) {
            now += (now.empty() ? "" : ",") + std::to_string(id);
            message = message || id == kMessageMenu;
            g_menuIds.push_back(id);
        }
    DWORD tick = GetTickCount();
    if (now != g_menus) {
        g_menus = now;
        g_menusSince = tick;
        Emit("menus|%s", now.c_str());
    }
    std::uint32_t ui[3] = {};
    ReadBytes(manager + kInterfaceMode, ui, 4);
    ReadBytes(kPendingMenu, ui + 1, 8);
    if (std::memcmp(ui, g_ui, sizeof ui) != 0) {
        std::memcpy(g_ui, ui, sizeof ui);
        Emit("ui|%u|%u|%08X", ui[0], ui[1], IdOf(ui[2]));
    }
    if (message && std::getenv("SOURCE_RECORD_ANSWER") && !CaseAnswers() && tick - g_answerTick >= 1000) {
        g_answerTick = tick;
        const char* key = g_answers++ % 2 ? "28" : "208";
        Emit("answer|%u|%s", kMessageMenu, key);
        ConsoleLine((std::string("MenuTapKey ") + key).c_str());
    }
}

// The part of the tick running now, named in the fault a tick that never returned writes.
const char* g_step = "";

void Tick() {
    g_step = "mods";
    WriteMods();
    g_step = "menus";
    SampleMenus();
    std::uintptr_t player = Ptr(g_game->player);
    if (!player || !Ptr(player + g_game->refCell)) {
        if (!g_menuSince) {
            g_menuSince = GetTickCount();
            Emit("menu|player %08X", static_cast<unsigned>(player));
        }
        if (!g_menuRan && GetTickCount() - g_menuSince > 3000) {
            g_menuRan = true;
            RunLines("SOURCE_RECORD_MENU");
        }
        g_step = "case at the main menu";
        if (g_menuRan) CaseTick();
        Flush();
        return;
    }
    g_step = "actors";
    SampleActors(player);
    g_step = "quests";
    SampleQuests();
    g_step = "globals";
    SampleGlobals();
    if (!g_cellRan && MenusQuiet()) {
        g_cellRan = true;
        g_step = "cell console lines";
        RunLines("SOURCE_RECORD_CELL");
    }
    g_step = "topics";
    if (g_game->interfaceManager) SampleTopics();
    g_step = "case";
    CaseTick();
    Flush();
}

using PeekFn = BOOL(WINAPI*)(LPMSG, HWND, UINT, UINT, UINT);
PeekFn g_realPeek = nullptr;
DWORD g_lastTick = 0, g_mainThread = 0;
bool g_inTick = false;

// Ticks only on the thread that loaded the plugin: other game threads call PeekMessageA too, and the
// game's own reads (GetStage, IsTalking) are not safe there.
BOOL WINAPI PeekHook(LPMSG msg, HWND wnd, UINT first, UINT last, UINT remove) {
    DWORD now = GetTickCount();
    static bool stuckSaid = false;
    if (g_inTick && !stuckSaid && now - g_lastTick > 2000 && GetCurrentThreadId() == g_mainThread) {
        stuckSaid = true;
        Emit("fault|tick did not return from %s", g_step);
        Flush();
    }
    if (!g_inTick && now - g_lastTick >= kNearMs && GetCurrentThreadId() == g_mainThread) {
        g_inTick = true;
        g_lastTick = now;
        Tick();
        g_inTick = false;
    }
    return g_realPeek(msg, wnd, first, last, remove);
}

// The exe's import slot for `dll`!`name`, or null.
void** ImportSlot(const char* dll, const char* name) {
    auto base = reinterpret_cast<std::uint8_t*>(GetModuleHandleA(nullptr));
    auto dos = reinterpret_cast<IMAGE_DOS_HEADER*>(base);
    auto nt = reinterpret_cast<IMAGE_NT_HEADERS*>(base + dos->e_lfanew);
    auto dir = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
    for (auto imp = reinterpret_cast<IMAGE_IMPORT_DESCRIPTOR*>(base + dir.VirtualAddress); imp->Name; ++imp) {
        if (_stricmp(reinterpret_cast<char*>(base + imp->Name), dll) != 0) continue;
        auto names = reinterpret_cast<IMAGE_THUNK_DATA*>(base + imp->OriginalFirstThunk);
        auto slots = reinterpret_cast<void**>(base + imp->FirstThunk);
        for (int i = 0; names[i].u1.AddressOfData; ++i) {
            if (IMAGE_SNAP_BY_ORDINAL(names[i].u1.Ordinal)) continue;
            auto byName = reinterpret_cast<IMAGE_IMPORT_BY_NAME*>(base + names[i].u1.AddressOfData);
            if (std::strcmp(reinterpret_cast<char*>(byName->Name), name) == 0) return &slots[i];
        }
    }
    return nullptr;
}

bool HookPeek() {
    void** slot = ImportSlot("user32.dll", "PeekMessageA");
    DWORD old = 0;
    if (!slot || !VirtualProtect(slot, sizeof *slot, PAGE_READWRITE, &old)) return false;
    g_realPeek = reinterpret_cast<PeekFn>(*slot);
    *slot = reinterpret_cast<void*>(&PeekHook);
    VirtualProtect(slot, sizeof *slot, old, &old);
    return true;
}

EvalFn Eval(CommandTableInterface* table, const char* name) {
    const CommandInfo* info = table ? table->GetByName(name) : nullptr;
    if (!info || !info->eval) Emit("fault|no eval for %s", name);
    return info ? info->eval : nullptr;
}

// Opens the timeline, writes its header, finds the evals and hooks the tick, for `game` under the extender `xse`.
bool Start(const XSEInterface* xse, const Layout* game, std::uint32_t tableId) {
    g_game = game;
    OpenTimeline();
    Emit("start|%s|runtime %08X|xse %08X", game->game, xse->runtimeVersion, xse->xseVersion);
    Emit("schema|%d|recorder %u", kSchema, kRecorderVersion);
    auto table = static_cast<CommandTableInterface*>(xse->QueryInterface(tableId));
    g_table = table;
    const char* cases = std::getenv("SOURCE_RECORD_CASE");
    if (cases && !LoadCases(cases)) Emit("fault|no case file %s", cases);
    g_getSitting = Eval(table, "GetSitting");
    g_isTalking = Eval(table, "IsTalking");
    g_getProcedure = Eval(table, "GetCurrentAIProcedure");
    g_getStage = Eval(table, "GetStage");
    g_mainThread = GetCurrentThreadId();
    if (!HookPeek()) Emit("fault|no PeekMessageA import");
    Flush();
    return true;
}

void Describe(PluginInfo* info) {
    info->infoVersion = 1;
    info->name = "SourceRecorder";
    info->version = kRecorderVersion;
}

}  // namespace

// ---------------------------------------------------------------------------
// Game calls the case driver uses
// ---------------------------------------------------------------------------

namespace rec {

std::uintptr_t Player() {
    return g_game ? Ptr(g_game->player) : 0;
}

bool InCell() {
    std::uintptr_t player = Player();
    return player && Ptr(player + g_game->refCell);
}

bool IsNewVegas() {
    return g_game == &kNewVegas;
}

bool RunLine(const char* line, std::uintptr_t ref) {
    if (ref)
        Emit("cmd|%s on %08X", line, IdOf(ref));
    else
        Emit("cmd|%s", line);
    bool ran = (g_console || g_nvseConsole) && ConsoleLine(line, ref);
    if (!ran) Emit("fault|console line %s", line);
    return ran;
}

bool MenuOpen(std::uint32_t id) {
    for (std::uint32_t open : g_menuIds)
        if (open == id) return true;
    return false;
}

bool AnyMenuOpen() {
    return !g_menuIds.empty();
}

bool MenusQuiet() {
    return !g_game->interfaceManager || (g_menus.empty() && GetTickCount() - g_menusSince >= kQuietMs);
}

bool Place(std::uintptr_t ref, float out[4]) {
    if (!ref || !ReadBytes(ref + g_game->refPos, out, 3 * sizeof(float)) || !ReadBytes(ref + g_game->refRotZ, out + 3, 4))
        return false;
    out[3] = std::fmod(out[3] * 57.29578f + 360.0f, 360.0f);
    return true;
}

bool Eye(float out[3]) {
    const std::uintptr_t player = Player();
    std::uint8_t third = 0;
    float offset[3] = {};
    if (!player || !g_game->eye || !ReadBytes(player + g_game->eye, out, 3 * sizeof(float)) ||
        !ReadBytes(player + g_game->thirdPerson, &third, 1))
        return false;
    if (third && !ReadBytes(player + g_game->eyeThird, offset, sizeof offset)) return false;
    for (int i = 0; i < 3; ++i) out[i] += offset[i];
    return true;
}

std::uintptr_t LookupForm(std::uint32_t id) {
    return g_lookupCall ? CallLookup(id) : MapLookup(id);
}

bool Condition(const char* name, std::uintptr_t ref, std::uintptr_t arg1, std::uintptr_t arg2, double* out) {
    const CommandInfo* info = g_table ? g_table->GetByName(name) : nullptr;
    return info && info->eval && CallEval(info->eval, ref, arg1, out, arg2);
}

int ModIndex(const char* name) {
    for (std::size_t i = 0; i < g_mods.size(); ++i)
        if (_stricmp(g_mods[i].c_str(), name) == 0) return static_cast<int>(i);
    return -1;
}

}  // namespace rec

extern "C" {

__declspec(dllexport) bool FOSEPlugin_Query(const XSEInterface* fose, PluginInfo* info) {
    Describe(info);
    bool runtime = fose->runtimeVersion == kFo3Runtime || fose->runtimeVersion == kFo3RuntimeNoGore;
    return !fose->isEditor && runtime && fose->xseVersion >= kFose13;
}

__declspec(dllexport) bool FOSEPlugin_Load(const XSEInterface* fose) {
    bool noGore = fose->runtimeVersion == kFo3RuntimeNoGore;
    g_console = noGore ? nullptr : &kConsole17;
    g_lookupCall = noGore ? kFo3LookupNoGore : kFo3Lookup;
    return Start(fose, noGore ? &kFallout3NoGore : &kFallout3, kFoseCommandTable);
}

__declspec(dllexport) bool NVSEPlugin_Query(const XSEInterface* nvse, PluginInfo* info) {
    Describe(info);
    return !nvse->isEditor && nvse->runtimeVersion == kFnvRuntime;
}

// Hooks the lines once every plugin has set up, so a plugin's own detour of the same call (Johnny Guitar's) is
// in place and the hook chains onto it.
void OnMessage(XSEMessage* message) {
    if (message->type == kDeferredInit) HookLines();
}

__declspec(dllexport) bool NVSEPlugin_Load(const XSEInterface* nvse) {
    g_nvseConsole = static_cast<NVSEConsoleInterface*>(nvse->QueryInterface(kNvseConsole));
    bool started = Start(nvse, &kNewVegas, kNvseCommandTable);
    const char* skip = std::getenv("SOURCE_RECORD_SKIP");
    std::string skipped = skip ? skip : "";
    if (skipped.find("events") == std::string::npos) ListenToEvents(nvse->QueryInterface(kNvseEvents));
    auto messaging = static_cast<MessagingInterface*>(nvse->QueryInterface(kNvseMessaging));
    if (skipped.find("lines") == std::string::npos &&
        !(messaging && messaging->RegisterListener(nvse->GetPluginHandle(), "NVSE", OnMessage)))
        Emit("fault|no NVSE messages to hook lines on");
    if (!skipped.empty()) Emit("skip|%s", skipped.c_str());
    Flush();
    return started;
}

}  // extern "C"
