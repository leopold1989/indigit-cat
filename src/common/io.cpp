#include "vehicle/common/io.hpp"
#include <array>
#include <atomic>
#include <chrono>
#include <fstream>
#include <stdexcept>

namespace vehicle::common {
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
    if (!std::filesystem::is_regular_file(path) || std::filesystem::file_size(path) > maximumBytes)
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
