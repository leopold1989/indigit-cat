#pragma once

#include <cstddef>
#include <filesystem>
#include <map>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

// Standalone storage adapter: these records are not simulation configuration.
namespace vehicle::params {

struct Entry {
    std::string name;
    std::optional<std::string> value;
    std::string unit;
    std::string provenance;
    std::string source;
};

struct BaselineParams {
    std::string schema;
    std::string vehicle;
    std::string market;
    int modelYear = 0;
    std::string identitySource;
    std::vector<Entry> entries; // File order, including explicitly missing fields.
    std::string fileSha256;     // SHA-256 of the original bytes, including comments.

    // Always includes all five labels and "missing", even if a count is zero.
    std::map<std::string, std::size_t> provenanceSummary() const;
    // Missing is nullopt, never zero; unknown/text/non-numeric fields throw
    // std::invalid_argument. No default parameters are supplied.
    std::optional<double> number(std::string_view name) const;
};

// Format/rule failures throw std::invalid_argument with a 1-based line number.
BaselineParams parseBaselineParams(std::string_view text);
// Open/read failures throw std::runtime_error; parsing uses the same rules.
BaselineParams loadBaselineParams(const std::filesystem::path& path);

} // namespace vehicle::params
