#include "vehicle/common/io.hpp"
#include <array>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <fstream>
#include <stdexcept>
#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#endif

namespace vehicle::common {
#ifdef _WIN32
namespace {
bool supportedExtendedFilePath(std::wstring_view path) {
    if (path.find(L'\0') != std::wstring_view::npos)
        return false;
    if (path.size() >= 7 && ((path[4] >= L'A' && path[4] <= L'Z') || (path[4] >= L'a' && path[4] <= L'z')) &&
        path[5] == L':' && path[6] == L'\\')
        return true;
    if (path.size() < 8 || CompareStringOrdinal(path.data() + 4, 4, L"UNC\\", 4, TRUE) != CSTR_EQUAL)
        return false;
    const auto serverEnd = path.find(L'\\', 8);
    if (serverEnd == std::wstring_view::npos || serverEnd == 8)
        return false;
    const auto shareEnd = path.find(L'\\', serverEnd + 1);
    return shareEnd != std::wstring_view::npos && shareEnd > serverEnd + 1;
}
} // namespace
#endif
std::string pathUtf8(const std::filesystem::path& path) {
    const auto text = path.u8string();
    return {text.begin(), text.end()};
}
std::filesystem::path utf8Path(std::string_view text) {
    return std::filesystem::path(std::u8string(text.begin(), text.end()));
}
std::string readBounded(std::istream& input, std::size_t maximumBytes, std::size_t maximumLineBytes) {
    std::string result;
    std::array<char, 8192> buffer{};
    std::size_t lineBytes = 0;
    while (input) {
        input.read(buffer.data(), static_cast<std::streamsize>(buffer.size()));
        const auto count = static_cast<std::size_t>(input.gcount());
        if (count > maximumBytes - result.size())
            throw std::runtime_error("input exceeds byte limit " + std::to_string(maximumBytes));
        if (maximumLineBytes)
            for (std::size_t i = 0; i < count; ++i) {
                if (buffer[i] == '\n')
                    lineBytes = 0;
                else if (++lineBytes > maximumLineBytes)
                    throw std::runtime_error("input exceeds line byte limit " + std::to_string(maximumLineBytes));
            }
        result.append(buffer.data(), count);
    }
    if (!input.eof() || input.bad())
        throw std::runtime_error("input read failed");
    return result;
}
std::string readFileBounded(const std::filesystem::path& path, std::size_t maximumBytes,
                            std::size_t maximumLineBytes) {
    bool regularWithinLimit = false;
#ifdef _WIN32
    struct InputHandle {
        HANDLE value = INVALID_HANDLE_VALUE;
        ~InputHandle() {
            if (value != INVALID_HANDLE_VALUE)
                CloseHandle(value);
        }
    } handle;
    if (path.native().starts_with(L"\\\\?\\")) {
        // MinGW's filesystem status rejects extended paths. Inspect the final
        // object without following a reparse point; deny deletion until read ends.
        if (supportedExtendedFilePath(path.native())) {
            handle.value = CreateFileW(path.c_str(), FILE_READ_ATTRIBUTES, FILE_SHARE_READ | FILE_SHARE_WRITE,
                                       nullptr, OPEN_EXISTING,
                                       FILE_FLAG_OPEN_REPARSE_POINT | FILE_FLAG_BACKUP_SEMANTICS, nullptr);
            BY_HANDLE_FILE_INFORMATION info{};
            if (handle.value != INVALID_HANDLE_VALUE && GetFileType(handle.value) == FILE_TYPE_DISK &&
                GetFileInformationByHandle(handle.value, &info) &&
                !(info.dwFileAttributes & (FILE_ATTRIBUTE_DIRECTORY | FILE_ATTRIBUTE_DEVICE |
                                           FILE_ATTRIBUTE_REPARSE_POINT))) {
                const auto size = (static_cast<std::uintmax_t>(info.nFileSizeHigh) << 32) | info.nFileSizeLow;
                regularWithinLimit = size <= maximumBytes;
            }
        }
    } else
#endif
        regularWithinLimit = std::filesystem::is_regular_file(path) &&
                             std::filesystem::file_size(path) <= maximumBytes;
    if (!regularWithinLimit)
        throw std::runtime_error("input is not a regular file or exceeds byte limit " +
                                 std::to_string(maximumBytes) + ": " + pathUtf8(path));
    std::ifstream input(path, std::ios::binary);
    if (!input)
        throw std::runtime_error("cannot open input: " + pathUtf8(path));
    return readBounded(input, maximumBytes, maximumLineBytes);
}
ScratchDirectory::ScratchDirectory(const std::filesystem::path& parent) {
    static std::atomic<unsigned long long> sequence{0};
    for (unsigned attempt = 0; attempt < 100; ++attempt) {
        auto candidate = parent / (".vehicle-scratch-" +
                                   std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()) + "-" +
                                   std::to_string(sequence.fetch_add(1, std::memory_order_relaxed)));
        if (std::filesystem::create_directory(candidate)) {
            directory_.swap(candidate); // noexcept: no allocation after acquisition
            return;
        }
    }
    throw std::runtime_error("cannot reserve scratch directory");
}
ScratchDirectory::~ScratchDirectory() noexcept {
    std::error_code ignored;
    for (const auto& file : files_)
        std::filesystem::remove(file, ignored);
    std::filesystem::remove(directory_, ignored);
}
std::filesystem::path ScratchDirectory::file(std::string_view name) {
    const auto leaf = utf8Path(name);
    if (name.empty() || name.find('\0') != std::string_view::npos ||
        name.find_first_of("/\\:") != std::string_view::npos || leaf.has_parent_path() ||
        leaf.has_root_path() || leaf == "." || leaf == "..")
        throw std::invalid_argument("scratch file requires a bare filename");
    auto result = directory_ / leaf;
    files_.push_back(result);
    return result;
}
} // namespace vehicle::common
