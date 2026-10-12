#include "cycle_import.hpp"
#include "vehicle/manifest.hpp"

#include <array>
#include <charconv>
#include <cmath>
#include <fstream>
#include <stdexcept>
#include <vector>

namespace vehicle::cycle {
namespace {

[[noreturn]] void reject(std::size_t line, const std::string& detail) {
    throw std::invalid_argument("cycle import: line " + std::to_string(line) + ": " + detail);
}

std::string lower(std::string_view text) {
    std::string result(text);
    for (char& c : result)
        if (c >= 'A' && c <= 'Z')
            c = static_cast<char>(c - 'A' + 'a');
    return result;
}

bool wordCharacter(char c) {
    return (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_';
}

bool token(std::string_view text, std::string_view value) {
    for (std::size_t pos = text.find(value); pos != std::string_view::npos;
         pos = text.find(value, pos + 1)) {
        const auto end = pos + value.size();
        if ((pos == 0 || !wordCharacter(text[pos - 1])) &&
            (end == text.size() || !wordCharacter(text[end])))
            return true;
    }
    return false;
}

std::vector<std::string_view> columns(std::string_view line) {
    std::vector<std::string_view> result;
    while (!line.empty()) {
        const auto begin = line.find_first_not_of(" \t");
        if (begin == std::string_view::npos)
            break;
        line.remove_prefix(begin);
        const auto end = line.find_first_of(" \t");
        result.push_back(line.substr(0, end));
        if (end == std::string_view::npos)
            break;
        line.remove_prefix(end);
    }
    return result;
}

bool numericStart(std::string_view value) {
    // A leading prose bullet ("-") or punctuation is not a numeric row.
    // Multiple signs followed by digits still go through the strict parser
    // so malformed numbers cannot be silently skipped as header text.
    while (!value.empty() && (value.front() == '+' || value.front() == '-'))
        value.remove_prefix(1);
    if (value.empty())
        return false;
    const char c = value.front();
    const auto folded = lower(value);
    return (c >= '0' && c <= '9') ||
           (c == '.' && value.size() > 1 && value[1] >= '0' && value[1] <= '9') ||
           folded == "nan" || folded.starts_with("nan(") || folded == "inf" || folded == "infinity";
}

double number(std::string_view text, std::size_t line) {
    if (!text.empty() && text.front() == '+') {
        text.remove_prefix(1);
        if (!text.empty() && (text.front() == '+' || text.front() == '-'))
            reject(line, "invalid numeric sign");
    }
    double value = 0;
    const auto result = std::from_chars(text.data(), text.data() + text.size(), value);
    if (result.ec != std::errc{} || result.ptr != text.data() + text.size() || !std::isfinite(value))
        reject(line, "expected a finite number");
    return value;
}

} // namespace

SpeedTrace parseCycle(std::string_view text) {
    SpeedTrace trace;
    double speedFactor = 0;
    std::size_t lineNumber = 0;
    while (!text.empty()) {
        ++lineNumber;
        const auto end = text.find('\n');
        auto line = text.substr(0, end);
        if (end == std::string_view::npos)
            text = {};
        else
            text.remove_prefix(end + 1);
        if (!line.empty() && line.back() == '\r')
            line.remove_suffix(1);
        const auto row = columns(line);
        if (row.empty())
            continue;
        if (numericStart(row.front())) {
            if (speedFactor == 0)
                reject(lineNumber, "numeric row before a speed unit declaration");
            if (row.size() != 2)
                reject(lineNumber, "expected exactly two time/speed columns");
            const double time = number(row[0], lineNumber), speed = number(row[1], lineNumber);
            if (!trace.timeS.empty() && time <= trace.timeS.back())
                reject(lineNumber, "time must be strictly increasing");
            if (speed < 0)
                reject(lineNumber, "speed must be nonnegative");
            const double speedMps = speed * speedFactor;
            if (!std::isfinite(speedMps))
                reject(lineNumber, "speed conversion is non-finite");
            trace.timeS.push_back(time);
            trace.speedMps.push_back(speedMps);
        } else {
            if (!trace.timeS.empty())
                reject(lineNumber, "non-numeric line after numeric rows");
            const auto folded = lower(line);
            const bool mph = token(folded, "mph"), kph = token(folded, "km/h");
            if (mph && kph)
                reject(lineNumber, "ambiguous speed units");
            if (mph || kph) {
                const double factor = mph ? 0.44704 : 1.0 / 3.6;
                if (speedFactor != 0 && speedFactor != factor)
                    reject(lineNumber, "conflicting speed units");
                speedFactor = factor;
            }
        }
    }
    if (speedFactor == 0)
        reject(lineNumber + 1, "missing speed unit mph or km/h");
    if (trace.timeS.size() < 2)
        reject(lineNumber + 1, "at least two samples required");
    return trace;
}

ImportedCycle importCycle(const std::filesystem::path& path) {
    std::ifstream in(path, std::ios::binary);
    if (!in)
        throw std::runtime_error("cycle import: cannot open file");
    std::string bytes;
    std::array<char, 65536> buffer{};
    while (in.read(buffer.data(), static_cast<std::streamsize>(buffer.size())) || in.gcount() > 0)
        bytes.append(buffer.data(), static_cast<std::size_t>(in.gcount()));
    if (in.bad() || !in.eof())
        throw std::runtime_error("cycle import: read failure");
    return {parseCycle(bytes), vehicle::app::sha256(bytes)};
}

} // namespace vehicle::cycle
