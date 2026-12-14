// SourceRecorder's case driver: runs a Fallout 4 story case's route in the
// original game, step by step on the game's main thread, while the recorder
// writes the timeline. tools\live\source_case.py converts the case; each
// step it writes is one line, `<case file line> <verb> <rest>`, between
// `case <name>` and `end`, with source records as `{Plugin.esm:XXXXXX}`:
//
//   run <console line>         wait <s>                 ready <s>
//   until <s> <condition>      expect <condition>       unless <condition> | <step>
//   check <step>               line <s> <INFO> begin|end
//   menu <s> <id>              closed <s> <id>          answer <s> <button>
//   activate <ref>             talk <s> <ref>           choose <s> <INFO or DIAL>,...
//   bye <s>                    walk <ref>               save <name>     load <name>
//   newgame <s>                skip <what>              dismiss <s> <menu> [key]
//   click <s> <menu> <text>       shoot <hits> <ref> <weapon> [x y z]
//   look <ref> [x y z]           logoff <s>
//
// A condition is `[ref.]Function [arg [arg]] <op> <value>`, run through the
// function's own condition evaluator. A failed step ends its case (`check`
// only notes it) and the next case starts. Talking, choosing and the topics
// offered read New Vegas's dialogue menu (fnv_decomp DialogMenu and
// TopicMenuController; JIP LN's GameUI.h for the globals); Fallout 3 has
// no dialogue reading yet. `walk` jumps short of its ref (noted), then walks in.
// `talk` stands the player in front of the NPC, facing it, and has the NPC
// start a GREETING conversation: a script `activate` on an NPC never opens
// dialogue. `activate` is `activate player 1`, which runs the object's
// OnActivate block as the player's click does (without the 1 it skips it).
// `newgame` clicks the start menu's New, then its Yes.
//
// See: docs/fork/fo4_source_recording_plan.md#driving

#include "recorder.h"

#include <windows.h>

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <set>
#include <sstream>
#include <string>
#include <utility>
#include <vector>

namespace rec {
namespace {

enum class Result { kWait, kDone, kFail };

struct Step {
    int line = 0;
    std::string verb, rest;
};

struct Case {
    std::string name;
    std::vector<Step> steps;
};

constexpr std::uint32_t kDialogMenuId = 1009, kMessageMenuId = 1001, kStartMenuId = 1013;
constexpr std::uintptr_t kStartMenu = 0x11DAAC0;  // the StartMenu
constexpr std::uintptr_t kStartOptions = 0x84;    // StartMenu: its main options ListBox
constexpr std::uintptr_t kOptionName = 4;         // StartMenu::Option: optionName
constexpr std::uintptr_t kListSelected = 0x10;    // ListBox: its selected tile
// Tiles (JIP LN GameTiles.h, GameUI.h): the TileMenu of each open menu, by menu ID from kFirstMenu; a TileMenu's
// Menu; a Menu's HandleClick slot; a tile's children (DList), values (BSSimpleArray data, count) and parent.
constexpr std::uintptr_t kTileMenus = 0x11F350C, kTileMenuMenu = 0x3C, kHandleClick = 0x0C;
constexpr std::uintptr_t kTileChildren = 4, kNodeData = 8, kTileValues = 0x14, kTileValueCount = 0x18;
constexpr std::uintptr_t kTileParent = 0x28, kValueNumber = 8, kValueText = 0x0C;
constexpr std::uint32_t kFirstMenu = 1001, kValueVisible = 0xFA3, kValueId = 0xFAA, kValueString = 0xFC4;
constexpr std::uintptr_t kMaxValues = 256;
constexpr int kMaxDepth = 32;
constexpr std::uintptr_t kOptionList = 0x30;      // StartMenu: one option ListBox's size
constexpr int kOptionLists = 4;                   // StartMenu: its option ListBoxes, from kStartOptions
constexpr std::uintptr_t kStartClick = 0x7CE9B0;  // StartMenu::HandleClick(int id, Tile* tile)
constexpr int kPlainClick = 2;  // a click id HandleClick has no special case for, so it runs the clicked option
constexpr std::uintptr_t kDialogMenu = 0x11D9510;      // the open DialogMenu
constexpr std::uintptr_t kLastInfo = 0x11D9518;        // the INFO HandleSelection last chose
constexpr std::uintptr_t kHandleSelection = 0x7624F0;  // DialogMenu::HandleSelection(int id, Tile* tile)
constexpr std::uintptr_t kTopicController = 0x70;      // DialogMenu: TopicMenuController*
// DialogMenu: eDialogState, and its value while the topic list is shown (3 while a line is said: the old list
// is still in memory then, and a click on it runs that topic again).
constexpr std::uintptr_t kDialogState = 0x28;
constexpr std::uint32_t kShowingTopics = 2;
constexpr std::uintptr_t kResponseItems = 0x44;        // DialogMenu: its topic ListBox's item list (ListBox at 0x40)
constexpr std::uintptr_t kTopicInfo = 0x18, kTopicTopic = 0x1C;  // MenuTopic: pInfo, m_pOriginalTopic
constexpr DWORD kTalkEvery = 3000, kChooseEvery = 1000, kPressEvery = 500, kRetryEvery = 10000, kSkipEvery = 3000,
                kDismissEvery = 1500;
constexpr int kEnter = 28, kDown = 208, kEscape = 1;
// The terminal menu (ComputersMenu) and its own close (0x757EA0, on its singleton at 0x11D9334): its Back
// (0x758A80) calls it once no earlier page is left; Tab reaches Back only through a key gate (0x702450).
constexpr std::uint32_t kComputersMenuId = 1057;
constexpr std::uintptr_t kComputersClose = 0x757EA0;
// The engine's GOODBYE topic; TESTopicInfo flags1 and its Goodbye bit, set on every INFO that ends a conversation
// (Trudy's welcome offers no GOODBYE, only such a topic).
constexpr std::uint32_t kGoodbye = 0xD4;
constexpr std::uintptr_t kInfoFlags = 0x25;
constexpr std::uint8_t kGoodbyeFlag = 1;
constexpr double kFacing = 90.0;  // units in front of an NPC `talk` stands the player
// `shoot`: ms between shots and to draw; the camera height where the game's layout has no camera point; the aim over
// the target's origin; the attack button (NVSE's key code for the left mouse button).
constexpr DWORD kShootEvery = 3000, kDrawWithin = 30000;
constexpr const char* kAttackKey = "256";
// `shoot`: the farthest it shoots from (a bottle is about a degree wide at 900), and how far above the player's
// height it sets the player down.
constexpr double kShootFrom = 300.0;
constexpr float kLandAbove = 32.0f;
// `shoot`: shots it allows for each hit, and the target's hit count when the step began.
constexpr int kMostShots = 6;
int g_hitsFrom = 0;
DWORD g_aimed = 0;
bool g_firing = false;
// `walk`: units short of its ref it jumps to first, and how long it runs from there.
constexpr int kWalkFrom = 256;
constexpr DWORD kWalkFor = 2500;
constexpr const char* kReadyKey = "19";    // DIK_R, New Vegas's default Ready Item key
constexpr const char* kForwardKey = "17";  // DIK_W, its default Forward key
constexpr const char* kActivateKey = "18";  // DIK_E, its default Activate key
constexpr float kTalkAim = 50.0f;  // `talk`'s aim over the speaker's origin: a seated speaker's chest
bool g_holding = false;
constexpr double kFireHeight = 64.0, kAimAbove = 6.0;
using SelectCall = void(__thiscall*)(void*, int, void*);

std::vector<Case> g_cases;
std::size_t g_caseAt = 0, g_stepAt = 0;
bool g_inCase = false, g_finished = false, g_first = true, g_innerRuns = false, g_lockReady = false, g_started = false;
DWORD g_since = 0, g_acted = 0, g_entered = 0;
int g_presses = 0, g_passed = 0, g_failed = 0;
std::string g_why, g_topics;
CRITICAL_SECTION g_heardLock;
std::vector<std::pair<std::uint32_t, bool>> g_heard;

// ---------------------------------------------------------------------------
// Words, forms and conditions
// ---------------------------------------------------------------------------

std::vector<std::string> Words(const std::string& text) {
    std::istringstream in(text);
    std::vector<std::string> words;
    for (std::string word; in >> word;) words.push_back(word);
    return words;
}

// The runtime FormID of `{Plugin.esm:XXXXXX}`: the plugin's own record, else the one it injected into a plugin
// loaded before it (TTW's Fallout3.esm keeps CG00 as 0001F388); false (and g_why) when the plugin isn't loaded.
bool FormId(const std::string& token, std::uint32_t* id) {
    std::size_t colon = token.rfind(':');
    if (token.size() < 4 || token.front() != '{' || token.back() != '}' || colon == std::string::npos) return false;
    std::string plugin = token.substr(1, colon - 1);
    int index = ModIndex(plugin.c_str());
    if (index < 0) {
        g_why = "plugin not loaded: " + plugin;
        return false;
    }
    std::uint32_t low = std::strtoul(token.substr(colon + 1).c_str(), nullptr, 16) & 0xFFFFFF;
    *id = (static_cast<std::uint32_t>(index) << 24) | low;
    for (int master = 0; master < index && !LookupForm(*id); ++master) {
        std::uint32_t injected = (static_cast<std::uint32_t>(master) << 24) | low;
        if (LookupForm(injected)) *id = injected;
    }
    return true;
}

// `text` with each `{Plugin.esm:XXXXXX}` as its runtime FormID; false when one can't be.
bool Fill(const std::string& text, std::string* out) {
    out->clear();
    for (std::size_t at = 0; at < text.size();) {
        std::size_t open = text.find('{', at), close = text.find('}', open);
        if (open == std::string::npos || close == std::string::npos) {
            *out += text.substr(at);
            break;
        }
        std::uint32_t id = 0;
        if (!FormId(text.substr(open, close - open + 1), &id)) return false;
        char hex[9];
        std::snprintf(hex, sizeof hex, "%08X", id);
        *out += text.substr(at, open - at) + hex;
        at = close + 1;
    }
    return true;
}

// A condition's subject or argument: the player, a source record, or a whole number.
bool Operand(const std::string& word, std::uintptr_t* out) {
    std::uint32_t id = 0;
    if (_stricmp(word.c_str(), "player") == 0) {
        *out = Player();
    } else if (word.front() == '{') {
        *out = FormId(word, &id) ? LookupForm(id) : 0;
        if (!*out && g_why.empty()) g_why = "no form " + word;
        return *out != 0;
    } else {
        char* end = nullptr;
        *out = static_cast<std::uintptr_t>(std::strtol(word.c_str(), &end, 10));
        if (*end) {
            g_why = "unknown name " + word;
            return false;
        }
    }
    return true;
}

bool Compare(double value, const std::string& op, double wanted) {
    if (op == "<") return value < wanted;
    if (op == "<=") return value <= wanted;
    if (op == ">") return value > wanted;
    if (op == ">=") return value >= wanted;
    if (op == "!=") return value != wanted;
    return value == wanted;
}

// Whether `[ref.]Function [arg [arg]] <op> <value>` holds now; `value` gets the function's result.
bool Holds(const std::string& text, double* value) {
    std::vector<std::string> words = Words(text);
    *value = 0;
    g_why.clear();
    if (words.size() < 3 || words.size() > 5) {
        g_why = "not a condition: " + text;
        return false;
    }
    std::string function = words[0];
    std::uintptr_t ref = 0, args[2] = {0, 0};
    std::size_t dot = function.find('.', function.front() == '{' ? function.find('}') : 0);
    if (dot != std::string::npos) {
        if (!Operand(function.substr(0, dot), &ref)) return false;
        function = function.substr(dot + 1);
    }
    for (std::size_t i = 1; i + 2 < words.size(); ++i)
        if (!Operand(words[i], &args[i - 1])) return false;
    if (!Condition(function.c_str(), ref, args[0], args[1], value)) {
        g_why = "no condition " + function;
        return false;
    }
    return Compare(*value, words[words.size() - 2], std::atof(words.back().c_str()));
}

// The leading seconds of `rest`, and what follows them.
double Seconds(const std::string& rest, std::string* tail) {
    std::size_t space = rest.find(' ');
    *tail = space == std::string::npos ? "" : rest.substr(space + 1);
    return std::atof(rest.c_str());
}

bool Heard(std::uint32_t info, bool end) {
    EnterCriticalSection(&g_heardLock);
    bool found = false;
    for (const auto& line : g_heard) found = found || (line.first == info && line.second == end);
    LeaveCriticalSection(&g_heardLock);
    return found;
}

// ---------------------------------------------------------------------------
// New Vegas's dialogue menu
// ---------------------------------------------------------------------------

// The open dialogue menu's topics in list order, as (INFO, topic) forms: the controller's current list, past its
// first entry (the line playing), as DialogMenu::LoadTopicsList fills the list box.
std::vector<std::pair<std::uintptr_t, std::uintptr_t>> Topics(std::uintptr_t menu) {
    std::vector<std::pair<std::uintptr_t, std::uintptr_t>> topics;
    std::uintptr_t controller = menu && MenuOpen(kDialogMenuId) ? Ptr(menu + kTopicController) : 0;
    std::uintptr_t list = controller ? Ptr(controller + 4) : 0;
    std::uintptr_t node = list ? Ptr(list + 4) : 0;
    for (int guard = 0; node && guard < 64; ++guard, node = Ptr(node + 4)) {
        std::uintptr_t topic = Ptr(node);
        topics.emplace_back(topic ? Ptr(topic + kTopicInfo) : 0, topic ? Ptr(topic + kTopicTopic) : 0);
    }
    return topics;
}

// The list box tile showing topic `index`, or 0.
std::uintptr_t TileFor(std::uintptr_t menu, int index) {
    std::uintptr_t node = menu + kResponseItems;
    for (int guard = 0; node && guard < 64; ++guard, node = Ptr(node + 4)) {
        std::uintptr_t item = Ptr(node);
        std::uint32_t value = 0;
        if (item && ReadBytes(item + 4, &value, 4) && static_cast<int>(value) == index) return Ptr(item);
    }
    return 0;
}

bool Select(std::uintptr_t menu, std::uintptr_t tile) {
    __try {
        reinterpret_cast<SelectCall>(kHandleSelection)(reinterpret_cast<void*>(menu), -1,
                                                       reinterpret_cast<void*>(tile));
        return true;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return false;
    }
}

// Picks the first offered topic whose info or topic is in `wanted`, as a click on its line does, once a second until
// the game takes it: says that INFO, or another (a lost speech challenge says a SpeechChallengeFailure line).
Result Pick(const std::set<std::uint32_t>& wanted, DWORD elapsed, double seconds) {
    std::uintptr_t menu = Ptr(kDialogMenu);
    auto topics = menu && Ptr(menu + kDialogState) == kShowingTopics
                      ? Topics(menu) : std::vector<std::pair<std::uintptr_t, std::uintptr_t>>();
    int index = -1;
    for (std::size_t i = 0; i < topics.size() && index < 0; ++i)
        if (wanted.count(IdOf(topics[i].first)) || wanted.count(IdOf(topics[i].second))) index = static_cast<int>(i);
    DWORD tick = GetTickCount();
    if (index < 0 || tick - g_acted < kChooseEvery) {
        g_why = "none offered (topics " + g_topics + ")";
        return elapsed > seconds * 1000 ? Result::kFail : Result::kWait;
    }
    g_acted = tick;
    std::uintptr_t info = topics[index].first, tile = TileFor(menu, index), before = Ptr(kLastInfo);
    if (!tile || !Select(menu, tile) || (Ptr(kLastInfo) != info && Ptr(kLastInfo) == before)) {
        g_why = tile ? "the menu did not take topic " + std::to_string(index) : "no tile for topic " + std::to_string(index);
        return elapsed > seconds * 1000 ? Result::kFail : Result::kWait;
    }
    Emit("chose|%08X|%08X|%08X", IdOf(info), IdOf(topics[index].second), IdOf(Ptr(kLastInfo)));
    return Result::kDone;
}

// `choose <s> <INFO or DIAL>,...[,-]`: picks one; with `-`, none offered within <s> passes too (another way of the
// talk already ended at an earlier pick).
Result Choose(const std::string& rest, DWORD elapsed) {
    std::string ids;
    double seconds = Seconds(rest, &ids);
    std::set<std::uint32_t> wanted;
    bool optional = false;
    std::istringstream in(ids);
    for (std::string token; std::getline(in, token, ',');) {
        std::uint32_t id = 0;
        if (FormId(token, &id)) wanted.insert(id);
        optional = optional || token == "-";
    }
    Result result = Pick(wanted, elapsed, seconds);
    if (result != Result::kFail || !optional) return result;
    Emit("note|nothing chosen|0|%s", g_why.c_str());
    return Result::kDone;
}

// Presses Down row+1 times (the first selects row 0), then Enter, one key each half second, over and over.
Result PressRow(int row) {
    DWORD tick = GetTickCount();
    if (tick - g_acted < kPressEvery) return Result::kWait;
    g_acted = tick;
    int key = g_presses++ % (row + 2) <= row ? kDown : kEnter;
    RunLine(("MenuTapKey " + std::to_string(key)).c_str());
    return Result::kWait;
}

// `answer <s> <button>`: presses a message box's button as the keyboard does.
Result Answer(const std::string& rest, DWORD elapsed, bool first) {
    std::string tail;
    double seconds = Seconds(rest, &tail);
    int button = std::atoi(tail.c_str());
    if (first) g_presses = 0;
    if (!MenuOpen(kMessageMenuId)) {
        g_why = "no message box";
        return g_presses ? Result::kDone : elapsed > seconds * 1000 ? Result::kFail : Result::kWait;
    }
    return PressRow(button);
}

// `dismiss <s> <menu> [key]`: once menu `menu` opens, taps `key` (scan code, default Enter) in it every
// kDismissEvery until it closes.
Result Dismiss(const std::string& rest, DWORD elapsed, bool first) {
    std::string tail;
    double seconds = Seconds(rest, &tail);
    std::istringstream in(tail);
    std::uint32_t menu = 0;
    int key = kEnter;
    in >> menu >> key;
    if (first) g_presses = 0;
    DWORD tick = GetTickCount();
    if (!MenuOpen(menu)) {
        g_why = "menu " + std::to_string(menu) + " never opened";
        return g_presses ? Result::kDone : elapsed > seconds * 1000 ? Result::kFail : Result::kWait;
    }
    g_why = "menu " + std::to_string(menu) + " stayed open";
    if (elapsed > seconds * 1000) return Result::kFail;
    if (tick - g_acted >= kDismissEvery) {
        g_acted = tick;
        ++g_presses;
        RunLine(("MenuTapKey " + std::to_string(key)).c_str());
    }
    return Result::kWait;
}

// Calls the terminal's own close; whether it ran.
bool CloseTerminal() {
    __try {
        reinterpret_cast<void(__cdecl*)()>(kComputersClose)();
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return false;
    }
    return true;
}

// `logoff <s>`: closes the open terminal through its own close, then waits until it has.
Result Logoff(const std::string& rest, DWORD elapsed, bool first) {
    std::string tail;
    double seconds = Seconds(rest, &tail);
    if (!MenuOpen(kComputersMenuId)) return Result::kDone;
    g_why = "the terminal stayed open";
    if (first) {
        Emit("cmd|logoff");
        if (!CloseTerminal()) {
            g_why = "the terminal's close faulted";
            return Result::kFail;
        }
    }
    return elapsed > seconds * 1000 ? Result::kFail : Result::kWait;
}

// The value `id` of `tile` (JIP LN GameTiles.h Tile::Value), or 0.
std::uintptr_t TileValue(std::uintptr_t tile, std::uint32_t id) {
    std::uintptr_t values = Ptr(tile + kTileValues);
    std::uintptr_t count = Ptr(tile + kTileValueCount);
    for (std::uintptr_t i = 0; values && i < count && i < kMaxValues; ++i) {
        std::uintptr_t value = Ptr(values + 4 * i);
        if (value && Ptr(value) == id) return value;
    }
    return 0;
}

// A tile value's number, or `otherwise` when the tile has no such value.
float ValueNumber(std::uintptr_t value, float otherwise) {
    float number = otherwise;
    return value && ReadBytes(value + kValueNumber, &number, sizeof number) ? number : otherwise;
}

// A tile's string value, up to its NUL or kMaxText bytes, read a byte at a time past an unreadable chunk (a
// string near the end of a page); "" when it has none.
std::string TileText(std::uintptr_t tile) {
    constexpr std::size_t kMaxText = 1024, kChunk = 32;
    std::uintptr_t value = TileValue(tile, kValueString);
    std::uintptr_t at = value ? Ptr(value + kValueText) : 0;
    std::string text;
    char chunk[kChunk];
    while (at && text.size() < kMaxText) {
        std::size_t got = ReadBytes(at, chunk, kChunk) ? kChunk : ReadBytes(at, chunk, 1) ? 1 : 0;
        std::size_t end = std::find(chunk, chunk + got, '\0') - chunk;
        text.append(chunk, end);
        if (!got || end < got) break;
        at += got;
    }
    return text;
}

// The first visible tile at or under `tile` whose text is `text` (case and surrounding spaces ignored).
std::uintptr_t FindText(std::uintptr_t tile, const std::string& text, int depth) {
    if (!tile || depth > kMaxDepth || ValueNumber(TileValue(tile, kValueVisible), 1) == 0) return 0;
    std::string trimmed = TileText(tile);
    trimmed.erase(0, trimmed.find_first_not_of(" \t"));
    trimmed.erase(trimmed.find_last_not_of(" \t") + 1);
    if (!trimmed.empty() && _stricmp(trimmed.c_str(), text.c_str()) == 0) return tile;
    for (std::uintptr_t node = Ptr(tile + kTileChildren); node; node = Ptr(node))
        if (std::uintptr_t found = FindText(Ptr(node + kNodeData), text, depth + 1)) return found;
    return 0;
}

// The first tile at or under `tile` whose id value is `id`, or 0.
std::uintptr_t FindId(std::uintptr_t tile, int id, int depth) {
    if (!tile || depth > kMaxDepth) return 0;
    if (static_cast<int>(ValueNumber(TileValue(tile, kValueId), -1)) == id) return tile;
    for (std::uintptr_t node = Ptr(tile + kTileChildren); node; node = Ptr(node))
        if (std::uintptr_t found = FindId(Ptr(node + kNodeData), id, depth + 1)) return found;
    return 0;
}

// Every text at or under `tile`, with " (hidden)" after an invisible one, for a failed `click`'s reason.
void Texts(std::uintptr_t tile, int depth, std::string* out) {
    if (!tile || depth > kMaxDepth) return;
    std::string shown = TileText(tile);
    if (!shown.empty()) {
        *out += (out->empty() ? "" : " | ") + shown;
        if (ValueNumber(TileValue(tile, kValueVisible), 1) == 0) *out += " (hidden)";
    }
    for (std::uintptr_t node = Ptr(tile + kTileChildren); node; node = Ptr(node)) Texts(Ptr(node + kNodeData), depth + 1, out);
}

// Calls `menu`'s HandleClick(id, tile), its fourth virtual, as a mouse click does; whether it ran.
bool MenuClick(std::uintptr_t menu, int id, std::uintptr_t tile) {
    using Click = void(__thiscall*)(void*, int, void*);
    __try {
        reinterpret_cast<Click>(Ptr(Ptr(menu) + kHandleClick))(reinterpret_cast<void*>(menu), id,
                                                              reinterpret_cast<void*>(tile));
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return false;
    }
    return true;
}

// A list entry's click: each tile from `tile` (showing its text) up through the first with an id, as a click with
// id -1. A list menu runs only the one that is its list box item: ComputersMenu's HandleClick (0x757F70) ignores a
// tile that is not. The chain is read before any click, since the entry's click may rebuild the list.
bool ClickEntry(std::uintptr_t menu, std::uintptr_t root, std::uintptr_t tile) {
    std::vector<std::uintptr_t> chain;
    for (; tile && tile != root && static_cast<int>(chain.size()) <= kMaxDepth; tile = Ptr(tile + kTileParent)) {
        chain.push_back(tile);
        if (ValueNumber(TileValue(tile, kValueId), -1) >= 0) break;
    }
    for (std::uintptr_t each : chain)
        if (!MenuClick(menu, -1, each)) return false;
    Emit("note|entry click|0|%u tiles", static_cast<unsigned>(chain.size()));
    return true;
}

// `click <s> <menu> <text>`: clicks the button of open menu `menu` showing `text`: the nearest tile with an id
// at or above the text, through the menu's own click handler; `#<id>` clicks button `id`: its tile, or none for a
// 3D menu's buttons (LoveTesterMenu: 2 raises, 4 is done; SPECIALBookMenu's tiles have the same ids).
// `@<text>` clicks a list entry (ClickEntry).
Result ClickText(const std::string& rest, DWORD elapsed) {
    std::string tail, text;
    double seconds = Seconds(rest, &tail);
    std::istringstream in(tail);
    std::uint32_t id = 0;
    in >> id;
    std::getline(in >> std::ws, text);
    std::uintptr_t root = id >= kFirstMenu && MenuOpen(id) ? Ptr(Ptr(kTileMenus) + 4 * (id - kFirstMenu)) : 0;
    std::uintptr_t menu = root ? Ptr(root + kTileMenuMenu) : 0;
    if (menu && text.size() > 1 && text[0] == '#') {
        int button = std::atoi(text.c_str() + 1);
        std::uintptr_t tile = FindId(root, button, 0);
        Emit("cmd|click %u %s %s", id, text.c_str(), tile ? "tile" : "no tile");
        g_why = "the click faulted";
        return MenuClick(menu, button, tile) ? Result::kDone : Result::kFail;
    }
    bool entry = text.size() > 1 && text[0] == '@';
    if (entry) text.erase(0, 1);
    std::uintptr_t tile = menu ? FindText(root, text, 0) : 0;
    while (!entry && tile && tile != root && ValueNumber(TileValue(tile, kValueId), -1) < 0) tile = Ptr(tile + kTileParent);
    g_why = "no " + text + " in menu " + std::to_string(id);
    if ((!tile || tile == root) && elapsed > seconds * 1000) {
        std::string shown;
        Texts(root, 0, &shown);
        g_why += " (shows: " + shown + ")";
        return Result::kFail;
    }
    if (!tile || tile == root) return Result::kWait;
    int button = entry ? -1 : static_cast<int>(ValueNumber(TileValue(tile, kValueId), -1));
    Emit("cmd|click %u %s %d", id, text.c_str(), button);
    g_why = "the click faulted";
    return (entry ? ClickEntry(menu, root, tile) : MenuClick(menu, button, tile)) ? Result::kDone : Result::kFail;
}

// ---------------------------------------------------------------------------
// Steps
// ---------------------------------------------------------------------------

Result RunStep(const Step& step, DWORD elapsed, bool first);

// A console line with its source records filled in.
Result Console(const std::string& text) {
    std::string line;
    if (!Fill(text, &line)) return Result::kFail;
    if (!RunLine(line.c_str())) {
        g_why = "console refused " + line;
        return Result::kFail;
    }
    return Result::kDone;
}

// `line` run on source record `ref`: as its calling reference in New Vegas (`<id>.activate` as console text
// never activated anything there), as `<id>.<line>` in Fallout 3.
Result OnRef(const std::string& ref, const std::string& line) {
    std::uint32_t id = 0;
    if (!FormId(ref, &id)) return Result::kFail;
    if (!IsNewVegas()) return Console(ref + "." + line);
    std::uintptr_t form = LookupForm(id);
    g_why = form ? "console refused " + line : "no form " + ref;
    return form && RunLine(line.c_str(), form) ? Result::kDone : Result::kFail;
}

// `run <line>`: a console line, or `{ref}.<line>` run on that ref: OnRef, else (a ref the recorder can't look up)
// the console's own `prid` selection, then the line on it.
Result Run(const std::string& text) {
    const std::size_t dot = text.find("}.");
    if (text.empty() || text[0] != '{' || dot == std::string::npos) return Console(text);
    const std::string ref = text.substr(0, dot + 1), line = text.substr(dot + 2);
    if (OnRef(ref, line) == Result::kDone) return Result::kDone;
    return Console("prid " + ref) == Result::kFail ? Result::kFail : Console(line);
}

// Waits for `ok`, failing with g_why once `seconds` pass.
Result Until(bool ok, DWORD elapsed, double seconds) {
    return ok ? Result::kDone : elapsed > seconds * 1000 ? Result::kFail : Result::kWait;
}

Result UntilHolds(const std::string& rest, DWORD elapsed, double seconds) {
    double value = 0;
    bool ok = Holds(rest, &value);
    if (!ok && g_why.empty()) g_why = rest + " (is " + std::to_string(value) + ")";
    return Until(ok, elapsed, seconds);
}

// `unless <condition> | <step>`: the step only when the condition fails at the start.
Result Unless(const Step& step, DWORD elapsed, bool first) {
    std::size_t bar = step.rest.find(" | ");
    if (bar == std::string::npos) return Result::kFail;
    double value = 0;
    if (first) g_innerRuns = !Holds(step.rest.substr(0, bar), &value);
    if (!g_innerRuns) return Result::kDone;
    std::string inner = step.rest.substr(bar + 3);
    std::size_t space = inner.find(' ');
    Step sub{step.line, inner.substr(0, space), space == std::string::npos ? "" : inner.substr(space + 1)};
    return RunStep(sub, elapsed, first);
}

Result Inner(const Step& step, DWORD elapsed, bool first) {
    std::size_t space = step.rest.find(' ');
    Step sub{step.line, step.rest.substr(0, space), space == std::string::npos ? "" : step.rest.substr(space + 1)};
    Result result = RunStep(sub, elapsed, first);
    if (result != Result::kFail) return result;
    Emit("note|check failed|%d|%s", step.line, g_why.c_str());
    return Result::kDone;
}

// Stands the player kFacing units in front of `ref`, facing it, level: where the crosshair picks it.
bool FaceFront(const std::string& ref) {
    std::uint32_t id = 0;
    float at[4] = {};
    if (!FormId(ref, &id) || !Place(LookupForm(id), at)) return false;
    double turn = at[3] / 57.29578;
    char line[160];
    const double x = at[0] + kFacing * std::sin(turn), y = at[1] + kFacing * std::cos(turn);
    const char* moves[] = {"player.setpos x %.1f", "player.setpos y %.1f", "player.setpos z %.1f",
                           "player.setangle z %.1f", "player.setangle x 0"};
    const double values[] = {x, y, at[2], std::fmod(at[3] + 180.0, 360.0), 0};
    for (int i = 0; i < 5; ++i) {
        std::snprintf(line, sizeof line, moves[i], values[i]);
        RunLine(line);
    }
    return true;
}

void AimAt(const float me[4], const float target[4]);

// Turns the crosshair onto `ref`'s chest and holds the Activate key, as a player starts a talk; false when either
// place is unknown.
bool AimAtSpeaker(const std::string& ref) {
    std::uint32_t id = 0;
    float at[4] = {}, me[4] = {};
    if (!FormId(ref, &id) || !Place(LookupForm(id), at) || !Place(Player(), me)) return false;
    at[2] += kTalkAim;
    AimAt(me, at);
    RunLine(("HoldKey " + std::string(kActivateKey)).c_str());
    return true;
}

// Faces `ref` from in front, then every kTalkEvery in turn: has it start a GREETING conversation with the player, or
// presses Activate on it (a seated speaker such as Caesar on his throne never takes StartConversation). A script
// Activate on an NPC with no OnActivate block never opens dialogue (GECK wiki, Activate).
Result Talk(const std::string& rest, DWORD elapsed) {
    std::string ref;
    double seconds = Seconds(rest, &ref);
    if (MenuOpen(kDialogMenuId)) return Result::kDone;
    if (!IsNewVegas()) {
        g_why = "talk reads the dialogue menu, New Vegas only";
        return Result::kFail;
    }
    g_why = "no dialogue menu";
    if (elapsed > seconds * 1000) return Result::kFail;
    DWORD tick = GetTickCount();
    if (!g_acted || tick - g_acted >= kTalkEvery) {
        g_acted = tick;
        g_presses = 0;
        if (AnyMenuOpen() || !FaceFront(ref)) g_presses = 1;
    } else if (!g_presses && tick - g_acted >= kPressEvery) {
        g_presses = 1;
        if ((elapsed / kTalkEvery) % 2 == 0) OnRef(ref, "StartConversation player GREETING");
        else if (AimAtSpeaker(ref)) g_presses = 2;
    } else if (g_presses == 2 && tick - g_acted >= kPressEvery * 2) {
        RunLine(("ReleaseKey " + std::string(kActivateKey)).c_str());
        g_presses = 1;
    }
    return Result::kWait;
}

// The ID of the first offered INFO with the Goodbye flag, else GOODBYE's.
std::uint32_t Leaving() {
    for (const auto& topic : Topics(Ptr(kDialogMenu))) {
        std::uint8_t flags = 0;
        if (topic.first && ReadBytes(topic.first + kInfoFlags, &flags, 1) && (flags & kGoodbyeFlag))
            return IdOf(topic.first);
    }
    return kGoodbye;
}

// Picks the topic that ends the conversation once, then waits for the menu to close (its line plays first).
Result Bye(const std::string& rest, DWORD elapsed, bool first) {
    std::string tail;
    double seconds = Seconds(rest, &tail);
    if (first) g_presses = 0, g_acted = 0;
    if (!MenuOpen(kDialogMenuId)) return Result::kDone;
    if (elapsed > seconds * 1000) {
        g_why = "the dialogue menu stays open";
        return Result::kFail;
    }
    if (!g_presses && Pick({Leaving()}, elapsed, seconds) == Result::kDone) g_presses = 1;
    return Result::kWait;
}

// `line <s> <INFO>[,<INFO>...] begin|end`: any of them heard this case.
Result Line(const std::string& rest, DWORD elapsed) {
    std::vector<std::string> words = Words(rest);
    if (words.size() != 3) return Result::kFail;
    bool heard = false;
    std::istringstream in(words[1]);
    for (std::string token; std::getline(in, token, ',');) {
        std::uint32_t info = 0;
        heard = heard || (FormId(token, &info) && Heard(info, words[2] == "end"));
    }
    g_why = "not heard";
    return Until(heard, elapsed, std::atof(words[0].c_str()));
}

Result Menu(const std::string& rest, DWORD elapsed, bool open) {
    std::string id;
    double seconds = Seconds(rest, &id);
    g_why = open ? "not open" : "still open";
    return Until(MenuOpen(std::strtoul(id.c_str(), nullptr, 10)) == open, elapsed, seconds);
}

// The option named `name` in the start menu's option list `index` (0 the main list, then the sub-lists such as
// New's Yes/No) as its list and tile, or {0, 0}; JIP LN GameUI.h StartMenu and ListBox.
std::pair<std::uintptr_t, std::uintptr_t> StartOption(int index, const char* name) {
    std::uintptr_t menu = MenuOpen(kStartMenuId) ? Ptr(kStartMenu) : 0;
    std::uintptr_t list = menu ? menu + kStartOptions + index * kOptionList : 0;
    std::uintptr_t node = list ? list + 4 : 0;
    for (int guard = 0; node && guard < 32; ++guard, node = Ptr(node + 4)) {
        std::uintptr_t item = Ptr(node), option = item ? Ptr(item + 4) : 0;
        char text[32] = {};
        if (option && ReadBytes(Ptr(option + kOptionName), text, sizeof text - 1) && _stricmp(text, name) == 0)
            return {list, Ptr(item)};
    }
    return {0, 0};
}

// Selects, then clicks `tile` of `list` in the start menu as the mouse does (ListBox::SetSelectedTile, its first
// virtual; fnv_decomp startmenu.cpp FUN_007ce9b0); whether the list took the selection (it won't while the menu
// is still coming up) and the click ran.
bool ClickStart(std::uintptr_t list, std::uintptr_t tile) {
    using SetSelected = bool(__thiscall*)(void*, void*);
    using Click = void(__thiscall*)(void*, int, void*);
    std::uintptr_t menu = Ptr(kStartMenu);
    __try {
        reinterpret_cast<SetSelected>(Ptr(Ptr(list)))(reinterpret_cast<void*>(list), reinterpret_cast<void*>(tile));
        if (Ptr(list + kListSelected) != tile) return false;
        reinterpret_cast<Click>(kStartClick)(reinterpret_cast<void*>(menu), kPlainClick, reinterpret_cast<void*>(tile));
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return false;
    }
    return true;
}

// Taps Escape every kSkipEvery: it skips the intro movie, and in the cell closes the start menu a skipped movie
// leaves open, which pauses the game.
Result TapEscape(DWORD tick) {
    if (tick - g_acted >= kSkipEvery) {
        g_acted = tick;
        RunLine(("TapKey " + std::to_string(kEscape)).c_str());
    }
    return Result::kWait;
}

// `newgame <s>`: clicks the main menu's New, then Yes in the list it opens, as the mouse does (Enter runs
// Continue), skipping the intro movie (TapEscape) and answering message boxes with their first button; done in
// the first cell once the start menu is closed.
Result NewGame(const std::string& rest, DWORD elapsed) {
    double seconds = std::atof(rest.c_str());
    DWORD tick = GetTickCount();
    if (InCell() && !MenuOpen(kStartMenuId)) return Result::kDone;
    g_why = IsNewVegas() ? "no new game" : "newgame reads the start menu, New Vegas only";
    if (!IsNewVegas() || elapsed > seconds * 1000) return Result::kFail;
    if (MenuOpen(kMessageMenuId)) return PressRow(0);
    g_presses = 0;
    if (g_started) return TapEscape(tick);
    if (g_entered && tick - g_entered < kRetryEvery) return Result::kWait;
    for (int list = kOptionLists - 1; list >= 0; --list) {
        auto option = StartOption(list, list ? "Yes" : "New");
        if (!option.second || !ClickStart(option.first, option.second)) continue;
        g_entered = tick;
        g_started = list != 0;
        Emit("cmd|click %s", list ? "Yes" : "New");
        break;
    }
    return Result::kWait;
}

// Turns the player's crosshair at kAimAbove over `target`'s origin: from the camera point, else (a game whose layout
// lacks it) from kFireHeight over the player's origin.
void AimAt(const float me[4], const float target[4]) {
    float eye[3] = {me[0], me[1], me[2] + static_cast<float>(kFireHeight)};
    Eye(eye);
    const double dx = target[0] - eye[0], dy = target[1] - eye[1];
    const double dz = target[2] + kAimAbove - eye[2];
    char line[64];
    std::snprintf(line, sizeof line, "player.setangle z %.1f", std::fmod(std::atan2(dx, dy) * 57.29578 + 360.0, 360.0));
    RunLine(line);
    std::snprintf(line, sizeof line, "player.setangle x %.1f", -std::atan2(dz, std::hypot(dx, dy)) * 57.29578);
    RunLine(line);
}

// Whether the player's weapon is out; while not, holds the ready key kPressEvery every kShootEvery, as a press is.
bool WeaponOut(DWORD tick) {
    double out = 0;
    bool read = Condition("IsWeaponOut", Player(), 0, 0, &out);
    if (read && out != 0) {
        if (g_holding) RunLine(("ReleaseKey " + std::string(kReadyKey)).c_str());
        g_holding = false;
        return true;
    }
    if (g_holding && tick - g_acted >= kPressEvery) {
        RunLine(("ReleaseKey " + std::string(kReadyKey)).c_str());
        g_holding = false;
        Emit("note|draw|0|IsWeaponOut read %d is %g", read ? 1 : 0, out);
    } else if (!g_holding && (!g_acted || tick - g_acted >= kShootEvery)) {
        RunLine(("HoldKey " + std::string(kReadyKey)).c_str());
        g_holding = true;
        g_acted = tick;
    }
    return false;
}

// Where `words[0]`'s ref is: the live ref's place, else the authored x y z at `words[from]` (an exterior's refs
// can't be looked up, by the recorder or by the console's moveto).
bool Target(const std::vector<std::string>& words, std::size_t from, float at[4]) {
    std::uint32_t id = 0;
    if (words.empty() || !FormId(words[0], &id)) return false;
    if (Place(LookupForm(id), at)) return true;
    if (words.size() != from + 3) return false;
    for (std::size_t i = 0; i < 3; ++i) at[i] = std::stof(words[from + i]);
    return true;
}

// Puts the player at `at` plus `north` units (the world's y), one setpos per axis: no ref needed.
Result SetPos(const float at[4], float north) {
    const float to[3] = {at[0], at[1] + north, at[2]};
    for (int i = 0; i < 3; ++i)
        if (Console(std::string("player.setpos ") + "xyz"[i] + " " + std::to_string(to[i])) == Result::kFail)
            return Result::kFail;
    return Result::kWait;
}

// Walks the player up to kShootFrom units from `target` (no nearer), on the line from it to the player, as a player
// steps up to a target before shooting; a little above the player's height, to land rather than sink.
void Approach(const float me[4], const float target[4]) {
    const double dx = me[0] - target[0], dy = me[1] - target[1], away = std::hypot(dx, dy);
    if (away <= kShootFrom) return;
    const float to[4] = {static_cast<float>(target[0] + dx * kShootFrom / away),
                         static_cast<float>(target[1] + dy * kShootFrom / away), me[2] + kLandAbove, 0};
    SetPos(to, 0);
}

// Whether the player has `weapon` (a source record) equipped.
bool Equipped(const std::string& weapon) {
    std::uint32_t id = 0;
    double out = 0;
    return FormId(weapon, &id) && Condition("GetEquipped", Player(), LookupForm(id), 0, &out) && out != 0;
}

// The hits `ref` has taken since the step began: its `onhit` events in New Vegas, the shots fired in Fallout 3
// (which has no event feed).
int Hits(std::uint32_t ref) {
    return IsNewVegas() ? HitsOn(ref) - g_hitsFrom : g_presses;
}

// `shoot <hits> <ref> <weapon> [x y z]`: with `weapon` equipped and out, shoots at `ref` until it takes `hits`, as a
// player does, failing after kMostShots a hit. Each shot turns the crosshair onto `ref`, waits kPressEvery for the
// turn to land, then holds the attack button kPressEvery, as a click is; kShootEvery between shots (the bullet
// follows the crosshair, as a player's does).
Result Shoot(const std::string& rest, DWORD elapsed, bool first) {
    std::string tail;
    const int hits = static_cast<int>(Seconds(rest, &tail));
    std::vector<std::string> words = Words(tail);
    std::uint32_t id = 0;
    float at[4] = {}, me[4] = {};
    g_why = "no " + tail;
    if (words.size() < 2 || !FormId(words[0], &id) || !Target(words, 2, at) || !Place(Player(), me))
        return Result::kFail;
    if (first) g_presses = 0, g_acted = 0, g_aimed = 0, g_firing = false, g_hitsFrom = HitsOn(id);
    if (!g_firing && Hits(id) >= hits) return Result::kDone;
    g_why = std::to_string(Hits(id)) + " of " + std::to_string(hits) + " hits in " + std::to_string(g_presses) +
            " shots";
    if (g_presses >= hits * kMostShots) return Result::kFail;
    g_why = words[1] + " is not equipped";
    if (!Equipped(words[1])) return Result::kFail;
    const DWORD tick = GetTickCount();
    if (first) {
        Approach(me, at);
        g_acted = tick;
    }
    g_why = "the weapon never came out";
    if (!WeaponOut(tick)) return elapsed > kDrawWithin ? Result::kFail : Result::kWait;
    if (!g_aimed) {
        if (g_acted && tick - g_acted < kShootEvery) return Result::kWait;
        AimAt(me, at);
        g_aimed = tick;
    } else if (!g_firing && tick - g_aimed >= kPressEvery) {
        Emit("cmd|shoot %s", words[0].c_str());
        RunLine(("HoldKey " + std::string(kAttackKey)).c_str());
        g_firing = true, g_aimed = tick;
    } else if (g_firing && tick - g_aimed >= kPressEvery) {
        RunLine(("ReleaseKey " + std::string(kAttackKey)).c_str());
        g_firing = false, g_aimed = 0, g_acted = tick;
        ++g_presses;
    }
    return Result::kWait;
}

// `walk <ref> [x y z]`: a jump kWalkFrom units south of `ref` (of x y z when it can't be looked up), facing north,
// the forward key held kWalkFor to run across it, then a jump onto it: the player crosses a trigger's edge as a walk
// does (a jump into an exterior trigger entered nothing). The player's own place is not read: it lags a jump.
Result Walk(const std::string& rest, DWORD elapsed, bool first) {
    const std::string forward(kForwardKey);
    float at[4] = {};
    g_why = "no " + rest;
    if (!Target(Words(rest), 1, at)) return Result::kFail;
    if (first) {
        g_presses = 0;
        Emit("jump|%s", rest.c_str());
        return SetPos(at, -kWalkFrom);
    }
    if (elapsed < kPressEvery * 2) return Result::kWait;
    if (!g_presses) {
        RunLine("player.setangle z 0");
        RunLine("player.setangle x 0");
        RunLine(("HoldKey " + forward).c_str());
        g_presses = 1;
    }
    if (elapsed < kPressEvery * 2 + kWalkFor) return Result::kWait;
    RunLine(("ReleaseKey " + forward).c_str());
    return SetPos(at, 0) == Result::kFail ? Result::kFail : Result::kDone;
}

// `look <ref> [x y z]`: turns the player to face `ref` (its live place, else x y z), after kPressEvery * 2 for the
// player's own place to catch up with a jump the step before.
Result Look(const std::string& rest, DWORD elapsed) {
    float at[4] = {}, me[4] = {};
    g_why = "no " + rest;
    if (elapsed < kPressEvery * 2) return Result::kWait;
    if (!Target(Words(rest), 1, at) || !Place(Player(), me)) return Result::kFail;
    AimAt(me, at);
    return Result::kDone;
}

Result RunStep(const Step& step, DWORD elapsed, bool first) {
    const std::string& v = step.verb;
    std::string tail;
    double seconds = Seconds(step.rest, &tail);
    if (v == "run") return Run(step.rest);
    if (v == "wait") return elapsed >= seconds * 1000 ? Result::kDone : Result::kWait;
    if (v == "until") return UntilHolds(tail, elapsed, seconds);
    if (v == "expect") return UntilHolds(step.rest, elapsed, 0);
    if (v == "unless") return Unless(step, elapsed, first);
    if (v == "check") return Inner(step, elapsed, first);
    if (v == "line") return Line(step.rest, elapsed);
    if (v == "menu" || v == "closed") return Menu(step.rest, elapsed, v == "menu");
    if (v == "ready") return Until(InCell() && MenusQuiet(), elapsed, seconds);
    if (v == "activate") return OnRef(step.rest, "activate player 1");
    if (v == "talk") return Talk(step.rest, elapsed);
    if (v == "choose") {
        g_why = "choose reads the dialogue menu, New Vegas only";
        return IsNewVegas() ? Choose(step.rest, elapsed) : Result::kFail;
    }
    if (v == "bye") return Bye(step.rest, elapsed, first);
    if (v == "answer") return Answer(step.rest, elapsed, first);
    if (v == "dismiss") return Dismiss(step.rest, elapsed, first);
    if (v == "logoff") return Logoff(step.rest, elapsed, first);
    if (v == "click") return ClickText(step.rest, elapsed);
    if (v == "walk") return Walk(step.rest, elapsed, first);
    if (v == "shoot") return Shoot(step.rest, elapsed, first);
    if (v == "look") return Look(step.rest, elapsed);
    if (v == "newgame") return NewGame(step.rest, elapsed);
    if (v == "save" || v == "load") return Console(v + " " + step.rest);
    if (v == "skip") {
        Emit("note|skipped|%d|%s", step.line, step.rest.c_str());
        return Result::kDone;
    }
    g_why = "unknown step " + v;
    return Result::kFail;
}

// New Vegas opens its level-up menu on its own once XP crosses a level, and every step waits behind it. A player
// presses Right on the highlighted skill until the points are spent (taps past that do nothing), Continue, then on
// a perk level Enter on the highlighted perk and Done; a level with no perk shows Done in place of Continue.
constexpr std::uint32_t kLevelUpMenuId = 1027;
constexpr int kLevelTaps = 20;
std::vector<Step> g_levelSteps;
int g_levelAt = -1;
DWORD g_levelSince = 0;
bool g_levelFirst = true;

const std::vector<Step>& LevelSteps() {
    if (!g_levelSteps.empty()) return g_levelSteps;
    for (int i = 0; i < kLevelTaps; ++i) {
        g_levelSteps.push_back({0, "run", "MenuTapKey 205"});
        g_levelSteps.push_back({0, "wait", "0.3"});
    }
    const std::string menu = "10 " + std::to_string(kLevelUpMenuId) + " ";
    g_levelSteps.push_back({0, "click", "3 " + std::to_string(kLevelUpMenuId) + " Continue"});
    g_levelSteps.push_back({0, "wait", "2"});
    g_levelSteps.push_back({0, "run", "MenuTapKey 28"});
    g_levelSteps.push_back({0, "wait", "1"});
    g_levelSteps.push_back({0, "click", menu + "Done"});
    return g_levelSteps;
}

// Whether the level-up menu is being worked through now; the step it held starts over after, its seconds anew. A
// step that names the menu itself works it instead.
bool LevelUp(const Step& held, DWORD tick) {
    const bool open = MenuOpen(kLevelUpMenuId);
    if (g_levelAt < 0) {
        if (!open || held.rest.find(std::to_string(kLevelUpMenuId)) != std::string::npos) return false;
        g_levelAt = 0, g_levelSince = tick, g_levelFirst = true;
        Emit("note|level up|%d|the menu opened", held.line);
    }
    const std::vector<Step>& steps = LevelSteps();
    if ((!open && g_levelAt > 0) || g_levelAt >= static_cast<int>(steps.size())) {
        Emit("note|level up|%d|%s", held.line, open ? "the menu stayed open" : "closed");
        g_since = tick, g_acted = 0, g_first = true, g_levelAt = -1;
        return false;
    }
    g_why.clear();
    Result result = RunStep(steps[g_levelAt], tick - g_levelSince, g_levelFirst);
    g_levelFirst = false;
    if (result == Result::kWait) return true;
    if (result == Result::kFail) Emit("note|level up|%d|%s", held.line, g_why.c_str());
    ++g_levelAt, g_levelSince = tick, g_levelFirst = true;
    return true;
}

void NextCase() {
    ++g_caseAt;
    g_inCase = false;
    if (g_caseAt < g_cases.size()) return;
    g_finished = true;
    Emit("cases|%d|%d", g_passed, g_failed);
}

}  // namespace

bool LoadCases(const char* path) {
    InitializeCriticalSection(&g_heardLock);
    g_lockReady = true;
    FILE* file = std::fopen(path, "r");
    if (!file) return false;
    char text[4096];
    while (std::fgets(text, sizeof text, file)) {
        std::string line(text);
        while (!line.empty() && (line.back() == '\n' || line.back() == '\r')) line.pop_back();
        if (line.rfind("case ", 0) == 0) {
            g_cases.push_back({line.substr(5), {}});
        } else if (!line.empty() && line != "end" && !g_cases.empty()) {
            std::istringstream in(line);
            Step step;
            in >> step.line >> step.verb;
            std::getline(in >> std::ws, step.rest);
            g_cases.back().steps.push_back(step);
        }
    }
    std::fclose(file);
    Emit("casefile|%u|%s", static_cast<unsigned>(g_cases.size()), path);
    return true;
}

bool HasCases() {
    return !g_cases.empty();
}

bool CaseAnswers() {
    if (!g_inCase || g_finished) return false;
    const std::vector<Step>& steps = g_cases[g_caseAt].steps;
    for (std::size_t at = g_stepAt; at < steps.size() && at <= g_stepAt + 1; ++at) {
        if (steps[at].verb == "answer" || steps[at].verb == "newgame" || steps[at].rest.find("answer ") != std::string::npos)
            return true;
        if (steps[at].verb == "click" && steps[at].rest.find(" " + std::to_string(kMessageMenuId) + " ") != std::string::npos)
            return true;
    }
    return false;
}

void CaseHeard(std::uint32_t info, bool end) {
    if (!g_lockReady) return;
    EnterCriticalSection(&g_heardLock);
    g_heard.emplace_back(info, end);
    LeaveCriticalSection(&g_heardLock);
}

void SampleTopics() {
    if (!IsNewVegas()) return;
    std::string now;
    for (const auto& topic : Topics(Ptr(kDialogMenu))) {
        char pair[20];
        std::snprintf(pair, sizeof pair, "%08X:%08X", IdOf(topic.first), IdOf(topic.second));
        now += (now.empty() ? "" : ",") + std::string(pair);
    }
    if (now == g_topics) return;
    g_topics = now;
    Emit("topics|%s", now.c_str());
}

void CaseTick() {
    if (g_cases.empty() || g_finished) return;
    DWORD tick = GetTickCount();
    const Case& current = g_cases[g_caseAt];
    if (!g_inCase) {
        g_inCase = true;
        g_stepAt = 0;
        g_since = tick;
        g_acted = 0;
        g_first = true;
        EnterCriticalSection(&g_heardLock);
        g_heard.clear();
        LeaveCriticalSection(&g_heardLock);
        Emit("case|%s|begin", current.name.c_str());
    }
    if (g_stepAt >= current.steps.size()) {
        Emit("case|%s|passed", current.name.c_str());
        ++g_passed;
        NextCase();
        return;
    }
    const Step& step = current.steps[g_stepAt];
    if (IsNewVegas() && LevelUp(step, tick)) return;
    if (g_first) Emit("step|%d|%s %s", step.line, step.verb.c_str(), step.rest.c_str());
    g_why.clear();
    Result result = RunStep(step, tick - g_since, g_first);
    g_first = false;
    if (result == Result::kDone) {
        ++g_stepAt;
        g_since = tick;
        g_acted = 0;
        g_first = true;
    } else if (result == Result::kFail) {
        Emit("case|%s|failed|%d|%s", current.name.c_str(), step.line, g_why.c_str());
        ++g_failed;
        NextCase();
    }
}

}  // namespace rec
