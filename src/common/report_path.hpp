#pragma once

#include <filesystem>

#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <string>
#include <system_error>
#endif

// Private report input check. It does not replace path spelling, file reads or
// output publication, and is deliberately not part of the common public API.
namespace vehicle::app::report_path {
#ifdef _WIN32
inline std::filesystem::path finalPath(const std::filesystem::path& path) {
    struct InputHandle {
        HANDLE value;
        ~InputHandle() {
            if (value != INVALID_HANDLE_VALUE)
                CloseHandle(value);
        }
    } handle{CreateFileW(path.c_str(), 0, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                         nullptr, OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS, nullptr)};
    const auto fail = [&](DWORD error) -> void {
        throw std::filesystem::filesystem_error("Experiment report: cannot resolve final input path (Windows error " + std::to_string(error) + ")", path, std::error_code(static_cast<int>(error), std::system_category()));
    };
    if (handle.value == INVALID_HANDLE_VALUE)
        fail(GetLastError());
    // Follow reparse points and ask for the normalized target, never the opened
    // alias spelling. MinGW 13 canonical() alone does not resolve these links.
    constexpr DWORD flags = FILE_NAME_NORMALIZED | VOLUME_NAME_DOS;
    const auto capacity = GetFinalPathNameByHandleW(handle.value, nullptr, 0, flags);
    if (capacity == 0)
        fail(GetLastError());
    std::wstring name(capacity, L'\0');
    const auto length = GetFinalPathNameByHandleW(handle.value, name.data(), capacity, flags);
    if (length == 0)
        fail(GetLastError());
    if (length >= capacity)
        fail(ERROR_INSUFFICIENT_BUFFER);
    name.resize(length);
    return std::filesystem::path(name);
}
#endif
inline bool sameDirectory(const std::filesystem::path& manifest, const std::filesystem::path& csv) {
#ifdef _WIN32
    return finalPath(manifest).parent_path() == finalPath(csv).parent_path();
#else
    return manifest.parent_path() == csv.parent_path();
#endif
}
} // namespace vehicle::app::report_path
