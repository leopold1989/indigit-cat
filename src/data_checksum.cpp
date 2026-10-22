#include "vehicle/common/sha256.hpp"

#include <algorithm>
#include <cctype>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

namespace {
namespace fs = std::filesystem;

fs::path fromUtf8(std::string_view value) {
    return fs::path(std::u8string(value.begin(), value.end()));
}

std::string display(const fs::path& path) {
    const auto utf8 = path.generic_u8string();
    return std::string(utf8.begin(), utf8.end());
}

bool checkManifest(const fs::path& manifest, std::size_t& entries) {
    std::ifstream input(manifest, std::ios::binary);
    if (!input) {
        std::cerr << display(manifest) << ": cannot read manifest\n";
        return false;
    }
    bool valid = true;
    std::size_t lineNumber = 0;
    std::string line;
    while (std::getline(input, line)) {
        ++lineNumber;
        if (!line.empty() && line.back() == '\r')
            line.pop_back();
        const bool format = line.size() > 66 && line[64] == ' ' && (line[65] == ' ' || line[65] == '*') &&
                            std::all_of(line.begin(), line.begin() + 64, [](unsigned char c) {
                                return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F');
                            }) &&
                            line.find('\0') == std::string::npos;
        if (!format) {
            std::cerr << display(manifest) << ':' << lineNumber << ": malformed checksum line: " << line << '\n';
            valid = false;
            continue;
        }
        const fs::path relative = fromUtf8(line.substr(66));
        if (relative.is_absolute() || relative.has_root_name() ||
            std::any_of(relative.begin(), relative.end(), [](const fs::path& part) { return part == ".."; })) {
            std::cerr << display(manifest) << ':' << lineNumber << ": invalid file path: " << line.substr(66) << '\n';
            valid = false;
            continue;
        }
        const fs::path file = manifest.parent_path() / relative;
        ++entries;
        try {
            if (!fs::is_regular_file(file))
                throw std::runtime_error("missing or non-regular file");
            auto expected = line.substr(0, 64);
            std::transform(expected.begin(), expected.end(), expected.begin(),
                           [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
            if (vehicle::common::sha256File(file) != expected)
                throw std::runtime_error("SHA256 mismatch");
            std::cout << display(file) << ": OK\n";
        } catch (const std::exception& error) {
            std::cerr << display(file) << ": " << error.what() << '\n';
            valid = false;
        }
    }
    if (input.bad() || lineNumber == 0) {
        std::cerr << display(manifest) << ": unreadable or empty manifest\n";
        valid = false;
    }
    return valid;
}
} // namespace

int main(int argc, char** argv) {
    if (argc != 1 && (argc != 3 || std::string(argv[1]) != "--root")) {
        std::cerr << "Usage: vehicle_data_checksum [--root <repository>]\n";
        return 2;
    }
    const fs::path data = (argc == 1 ? fs::current_path() : fromUtf8(argv[2])) / "car-data";
    try {
        std::vector<fs::path> manifests;
        for (const auto& entry : fs::recursive_directory_iterator(data)) {
            if (entry.path().filename() == "SHA256SUMS.txt" && entry.is_regular_file())
                manifests.push_back(entry.path());
        }
        std::sort(manifests.begin(), manifests.end());
        if (manifests.empty())
            throw std::runtime_error("no SHA256SUMS.txt manifests found");
        bool valid = true;
        std::size_t entries = 0;
        for (const auto& manifest : manifests) {
            if (!checkManifest(manifest, entries))
                valid = false;
        }
        std::cout << "Checked " << entries << " files in " << manifests.size() << " manifests\n";
        return valid ? 0 : 1;
    } catch (const std::exception& error) {
        std::cerr << display(data) << ": " << error.what() << '\n';
        return 1;
    }
}
