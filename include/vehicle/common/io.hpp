#pragma once
#include <cstddef>
#include <filesystem>
#include <istream>
#include <string>
#include <string_view>
#include <vector>

namespace vehicle::common {
// Reader budgets, not solver limits. Oversize input fails, never truncates.
inline constexpr std::size_t metadataByteLimit = 1U << 20;
inline constexpr std::size_t tableByteLimit = 64U << 20;
inline constexpr std::size_t csvLineByteLimit = 64U << 10;
inline constexpr std::size_t replayRowLimit = 200000;
inline constexpr std::size_t replayColumnLimit = 1024;

std::string pathUtf8(const std::filesystem::path& path);
std::filesystem::path utf8Path(std::string_view text);
// Checks bytes on each read, even if the file grows after the size check.
// maximumLineBytes == 0 disables the optional per-line byte budget.
std::string readBounded(std::istream& input, std::size_t maximumBytes,
                        std::size_t maximumLineBytes = 0);
std::string readFileBounded(const std::filesystem::path& path, std::size_t maximumBytes,
                            std::size_t maximumLineBytes = 0);

// Exclusively reserves a new directory. Noncopyable ownership; destruction
// removes only registered files and the empty directory, never recursively.
// Same-user hostile interference with the private directory is not supported.
class ScratchDirectory {
  public:
    explicit ScratchDirectory(const std::filesystem::path& parent = std::filesystem::temp_directory_path());
    ~ScratchDirectory() noexcept;
    ScratchDirectory(const ScratchDirectory&) = delete;
    ScratchDirectory& operator=(const ScratchDirectory&) = delete;
    const std::filesystem::path& path() const noexcept { return directory_; }
    // Register before opening so failure/exception unwinding also cleans up.
    std::filesystem::path file(std::string_view name);

  private:
    std::filesystem::path directory_;
    std::vector<std::filesystem::path> files_;
};
} // namespace vehicle::common
