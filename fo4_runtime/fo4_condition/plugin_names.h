// F3NV: the EditorIDs in a converted plugin's file, which Fallout 4 forgets once the plugin is loaded (names.cpp).
//
// Every record the converter makes from a source record has the source EditorID after FNV_ or FO3_, whatever new
// FormID it got. Placed references have none: their names come from the build's table.
// See docs/fork/nvse_script_language.md#name-tables. No F4SE in here, so it can be compiled and run on its own.
#pragma once

#include <windows.h>

#include <cctype>
#include <cstdint>
#include <cstring>
#include <string>
#include <unordered_map>
#include <vector>

namespace condition {

inline std::string Lower(std::string text) {
    for (char &c : text) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    return text;
}

// One plugin's own records: object ids by lower-case EditorID, and the EditorIDs by object id.
struct PluginNames {
    std::vector<std::string> masters;
    std::unordered_map<std::string, std::uint32_t> ids;
    std::unordered_map<std::uint32_t, std::string> names;

    // Of two records with one name the lower id counts: a record that kept its source id, not one made beside it.
    void Add(std::uint32_t id, const std::string &name) {
        auto found = ids.try_emplace(Lower(name), id);
        if (!found.second && id < found.first->second) found.first->second = id;
        names.try_emplace(id, name);
    }
};

// A file's bytes, mapped: a plugin is up to 400 MB and only its record headers are read.
class MappedFile {
public:
    explicit MappedFile(const std::string &path) {
        file_ = CreateFileA(path.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                            nullptr, OPEN_EXISTING, 0, nullptr);
        LARGE_INTEGER size{};
        if (file_ == INVALID_HANDLE_VALUE || !GetFileSizeEx(file_, &size) || !size.QuadPart) return;
        map_ = CreateFileMappingA(file_, nullptr, PAGE_READONLY, 0, 0, nullptr);
        data_ = map_ ? static_cast<const std::uint8_t *>(MapViewOfFile(map_, FILE_MAP_READ, 0, 0, 0)) : nullptr;
        size_ = data_ ? static_cast<std::size_t>(size.QuadPart) : 0;
    }
    ~MappedFile() {
        if (data_) UnmapViewOfFile(data_);
        if (map_) CloseHandle(map_);
        if (file_ != INVALID_HANDLE_VALUE) CloseHandle(file_);
    }
    MappedFile(const MappedFile &) = delete;
    MappedFile &operator=(const MappedFile &) = delete;

    const std::uint8_t *Data() const { return data_; }
    std::size_t Size() const { return size_; }

private:
    HANDLE file_ = INVALID_HANDLE_VALUE, map_ = nullptr;
    const std::uint8_t *data_ = nullptr;
    std::size_t size_ = 0;
};

template <typename T>
T ReadAt(const std::uint8_t *at) {
    T value;
    std::memcpy(&value, at, sizeof(T));
    return value;
}

// The text of a subrecord's `size` bytes, without its end zero.
inline std::string TextAt(const std::uint8_t *at, std::size_t size) {
    return std::string(reinterpret_cast<const char *>(at), strnlen(reinterpret_cast<const char *>(at), size));
}

// The records of the plugin file `path`; nothing for one that does not have `helper` as a master, which every
// converted plugin with source records has.
inline PluginNames ReadPluginNames(const std::string &path, const char *helper) {
    const std::size_t HEADER = 24, SUB = 6;
    const std::uint32_t COMPRESSED = 0x40000;
    // Group types whose records matter: top, world children, cell blocks and sub-blocks, quest children. A cell's and
    // a topic's children (6 to 9) have no EditorIDs.
    const std::uint32_t LAST_BLOCK = 5, QUEST_CHILDREN = 10;
    PluginNames out;
    MappedFile file(path);
    const std::uint8_t *data = file.Data();
    const std::size_t end = file.Size();
    if (end < HEADER || std::memcmp(data, "TES4", 4)) return out;
    std::size_t pos = HEADER + ReadAt<std::uint32_t>(data + 4);
    if (pos > end) return out;
    bool converted = false;
    for (std::size_t at = HEADER; at + SUB <= pos; at += SUB + ReadAt<std::uint16_t>(data + at + 4)) {
        const std::size_t size = ReadAt<std::uint16_t>(data + at + 4);
        if (std::memcmp(data + at, "MAST", 4) || at + SUB + size > pos) continue;
        out.masters.push_back(TextAt(data + at + SUB, size));
        converted = converted || !_stricmp(out.masters.back().c_str(), helper);
    }
    if (!converted) return out;
    const std::uint32_t own = static_cast<std::uint32_t>(out.masters.size());
    while (pos + HEADER <= end) {
        const std::uint8_t *head = data + pos;
        const std::size_t size = ReadAt<std::uint32_t>(head + 4);
        if (!std::memcmp(head, "GRUP", 4)) {
            const std::uint32_t type = ReadAt<std::uint32_t>(head + 12);
            pos += type <= LAST_BLOCK || type == QUEST_CHILDREN || size < HEADER ? HEADER : size;
            continue;
        }
        const std::uint32_t id = ReadAt<std::uint32_t>(head + 12);
        const std::size_t room = pos + HEADER + size <= end && size > SUB ? size - SUB : 0;
        pos += HEADER + size;
        if (!room || id >> 24 != own || ReadAt<std::uint32_t>(head + 8) & COMPRESSED) continue;
        if (std::memcmp(head + HEADER, "EDID", 4) || ReadAt<std::uint16_t>(head + HEADER + 4) > room) continue;
        std::string name = TextAt(head + HEADER + SUB, ReadAt<std::uint16_t>(head + HEADER + 4));
        const bool prefixed = !_strnicmp(name.c_str(), "FNV_", 4) || !_strnicmp(name.c_str(), "FO3_", 4);
        out.Add(id & 0xFFFFFF, prefixed ? name.substr(4) : name);
    }
    return out;
}

}  // namespace condition
