#include "vehicle/manifest.hpp"

#include "vehicle/csv_writer.hpp"
#include "vehicle/extended_csv.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iomanip>
#include <limits>
#include <sstream>
#include <stdexcept>

namespace vehicle::app {
namespace {

std::string pathUtf8(const std::filesystem::path& path) {
    const auto text = path.u8string();
    return std::string(text.begin(), text.end());
}

std::filesystem::path utf8Path(const std::string& text) {
    return std::filesystem::path(std::u8string(text.begin(), text.end()));
}

double number(const std::string& option, const std::string& value) {
    std::size_t consumed = 0;
    double result = 0;
    try {
        result = std::stod(value, &consumed);
    } catch (const std::exception&) {
        throw std::invalid_argument("Invalid number for " + option);
    }
    if (consumed != value.size() || !std::isfinite(result))
        throw std::invalid_argument("Invalid number for " + option);
    return result;
}

// --- SHA-256 (FIPS 180-4) ---
constexpr std::array<std::uint32_t, 64> k{
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
    0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
    0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2};

class Sha256 {
  public:
    void update(const unsigned char* data, std::size_t size) {
        for (std::size_t i = 0; i < size; ++i) {
            block_[used_++] = data[i];
            if (used_ == 64) {
                compress();
                used_ = 0;
            }
        }
        bits_ += static_cast<std::uint64_t>(size) * 8;
    }
    std::string hex() {
        const std::uint64_t bits = bits_;
        const unsigned char pad = 0x80;
        update(&pad, 1);
        const unsigned char zero = 0;
        while (used_ != 56)
            update(&zero, 1);
        for (int i = 7; i >= 0; --i)
            block_[used_++] = static_cast<unsigned char>(bits >> (8 * i));
        compress();
        std::ostringstream out;
        for (const auto value : h_)
            out << std::hex << std::setw(8) << std::setfill('0') << value;
        return out.str();
    }

  private:
    static std::uint32_t rotr(std::uint32_t x, int n) { return (x >> n) | (x << (32 - n)); }
    void compress() {
        std::array<std::uint32_t, 64> w{};
        for (int i = 0; i < 16; ++i)
            w[i] = (std::uint32_t(block_[4 * i]) << 24) | (std::uint32_t(block_[4 * i + 1]) << 16) |
                   (std::uint32_t(block_[4 * i + 2]) << 8) | std::uint32_t(block_[4 * i + 3]);
        for (int i = 16; i < 64; ++i) {
            const auto s0 = rotr(w[i - 15], 7) ^ rotr(w[i - 15], 18) ^ (w[i - 15] >> 3);
            const auto s1 = rotr(w[i - 2], 17) ^ rotr(w[i - 2], 19) ^ (w[i - 2] >> 10);
            w[i] = w[i - 16] + s0 + w[i - 7] + s1;
        }
        auto [a, b, c, d, e, f, g, h] = h_;
        for (int i = 0; i < 64; ++i) {
            const auto t1 = h + (rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25)) + ((e & f) ^ (~e & g)) + k[i] + w[i];
            const auto t2 = (rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22)) + ((a & b) ^ (a & c) ^ (b & c));
            h = g;
            g = f;
            f = e;
            e = d + t1;
            d = c;
            c = b;
            b = a;
            a = t1 + t2;
        }
        const std::array<std::uint32_t, 8> add{a, b, c, d, e, f, g, h};
        for (int i = 0; i < 8; ++i)
            h_[i] += add[i];
    }
    std::array<std::uint32_t, 8> h_{0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
                                    0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19};
    std::array<unsigned char, 64> block_{};
    std::size_t used_ = 0;
    std::uint64_t bits_ = 0;
};

// --- Minimal JSON for the manifest's own flat format ---
std::string quote(const std::string& text) {
    std::string out = "\"";
    for (const unsigned char ch : text) {
        if (ch == '"' || ch == '\\') {
            out += '\\';
            out += static_cast<char>(ch);
        } else if (ch < 0x20) {
            char buffer[8];
            std::snprintf(buffer, sizeof buffer, "\\u%04x", ch);
            out += buffer;
        } else
            out += static_cast<char>(ch);
    }
    return out + "\"";
}

std::string exact(double value) {
    std::ostringstream out;
    out << std::setprecision(17) << value;
    return out.str();
}

class JsonReader {
  public:
    explicit JsonReader(std::string text)
        : text_(std::move(text)) {}
    void expect(char ch) {
        skip();
        if (position_ >= text_.size() || text_[position_] != ch)
            fail(std::string("expected '") + ch + "'");
        ++position_;
    }
    bool consume(char ch) {
        skip();
        if (position_ < text_.size() && text_[position_] == ch) {
            ++position_;
            return true;
        }
        return false;
    }
    std::string string() {
        expect('"');
        std::string out;
        while (true) {
            if (position_ >= text_.size())
                fail("unterminated string");
            const char ch = text_[position_++];
            if (ch == '"')
                return out;
            if (ch != '\\') {
                out += ch;
                continue;
            }
            if (position_ >= text_.size())
                fail("bad escape");
            const char escaped = text_[position_++];
            if (escaped == '"' || escaped == '\\' || escaped == '/')
                out += escaped;
            else if (escaped == 'u') {
                if (position_ + 4 > text_.size())
                    fail("bad escape");
                const auto code = std::stoul(text_.substr(position_, 4), nullptr, 16);
                if (code >= 0x20)
                    fail("unsupported escape");
                out += static_cast<char>(code);
                position_ += 4;
            } else
                fail("unsupported escape");
        }
    }
    std::string scalar() {
        skip();
        const auto start = position_;
        while (position_ < text_.size() && std::string_view(",}] \t\r\n").find(text_[position_]) == std::string_view::npos)
            ++position_;
        if (start == position_)
            fail("expected value");
        return text_.substr(start, position_ - start);
    }
    void end() {
        skip();
        if (position_ != text_.size())
            fail("trailing data");
    }
    [[noreturn]] void fail(const std::string& what) const {
        throw std::runtime_error("Manifest parse error at byte " + std::to_string(position_) + ": " + what);
    }

  private:
    void skip() {
        while (position_ < text_.size() && std::string_view(" \t\r\n").find(text_[position_]) != std::string_view::npos)
            ++position_;
    }
    std::string text_;
    std::size_t position_ = 0;
};

struct CsvTable {
    std::vector<std::string> headerLines;
    std::vector<std::string> columns;
    std::vector<std::vector<double>> rows;
};

CsvTable readCsv(const std::filesystem::path& path) {
    std::ifstream stream(path, std::ios::binary);
    if (!stream)
        throw std::runtime_error("Cannot open CSV " + pathUtf8(path));
    CsvTable table;
    std::string line;
    bool haveColumns = false;
    while (std::getline(stream, line)) {
        // Binary input retains CR from CRLF. Remove only that line terminator,
        // not cell whitespace or a lone CR on an unterminated final line.
        if (!stream.eof() && !line.empty() && line.back() == '\r')
            line.pop_back();
        if (!haveColumns && line.rfind("#", 0) == 0) {
            table.headerLines.push_back(line);
            continue;
        }
        std::vector<std::string> cells;
        std::stringstream fields(line);
        for (std::string cell; std::getline(fields, cell, ',');)
            cells.push_back(cell);
        // getline does not emit the empty field after a final delimiter.
        if (!line.empty() && line.back() == ',')
            cells.emplace_back();
        if (!haveColumns) {
            table.columns = cells;
            haveColumns = true;
            continue;
        }
        if (cells.size() != table.columns.size())
            throw std::runtime_error("CSV row has wrong column count in " + pathUtf8(path));
        std::vector<double> row;
        row.reserve(cells.size());
        for (const auto& cell : cells) {
            if (cell.empty()) {
                // Not-applicable cell (e.g. EV gear): NaN; must be empty in both.
                row.push_back(std::numeric_limits<double>::quiet_NaN());
                continue;
            }
            char* endPointer = nullptr;
            const double value = std::strtod(cell.c_str(), &endPointer);
            if (*endPointer != '\0' || std::isnan(value))
                throw std::runtime_error("Non-numeric CSV cell in " + pathUtf8(path));
            row.push_back(value);
        }
        table.rows.push_back(std::move(row));
    }
    if (stream.bad() || !haveColumns)
        throw std::runtime_error("CSV read failed: " + pathUtf8(path));
    return table;
}

} // namespace

RunRequest parseOptions(const Options& options) {
    RunRequest request;
    bool extendedOptionsUsed = false;
    for (const auto& [option, value] : options) {
        if (option == "--model") {
            if (value == "extended")
                request.extendedModel = true;
            else if (value == "legacy")
                request.extendedModel = false;
            else
                throw std::invalid_argument("Unknown model: " + value);
            continue;
        }
        if (option == "--road") {
            if (value == "dry")
                request.extended.road = RoadCondition::Dry;
            else if (value == "wet")
                request.extended.road = RoadCondition::Wet;
            else if (value == "snow")
                request.extended.road = RoadCondition::Snow;
            else if (value == "ice")
                request.extended.road = RoadCondition::Ice;
            else
                throw std::invalid_argument("Unknown road condition: " + value);
            extendedOptionsUsed = true;
            continue;
        }
        if (option == "--powertrain") {
            if (value == "electric")
                request.config.powertrain = Powertrain::Electric;
            else if (value == "combustion")
                request.config.powertrain = Powertrain::Combustion;
            else
                throw std::invalid_argument("Unknown powertrain: " + value);
            continue;
        }
        if (option != "--duration" && option != "--throttle" && option != "--brake" &&
            option != "--initial-speed" && option != "--wind" && option != "--ambient" && option != "--payload" &&
            option != "--altitude" && option != "--accessory" && option != "--tire-pressure" &&
            option != "--steer" && option != "--crosswind")
            throw std::invalid_argument("Unknown option: " + option);
        const double value_ = number(option, value);
        auto& e = request.extended;
        if (option == "--duration")
            request.config.durationS = value_;
        else if (option == "--throttle")
            request.config.throttle = value_;
        else if (option == "--brake")
            request.config.brake = value_;
        else if (option == "--initial-speed")
            request.config.initialSpeedMps = value_;
        else if (option == "--wind")
            request.config.windMps = value_;
        else {
            extendedOptionsUsed = true;
            if (option == "--ambient")
                e.ambientTemperatureK = e.roadTemperatureK = value_ + 273.15;
            else if (option == "--payload")
                e.payloadKg = value_;
            else if (option == "--altitude")
                e.altitudeM = value_;
            else if (option == "--accessory")
                e.accessoryPowerW = value_;
            else if (option == "--tire-pressure")
                e.tirePressurePa = value_ * 1000;
            else if (option == "--steer")
                e.steerAngleRad = value_ * 0.017453292519943295;
            else
                e.crossWindMps = value_;
        }
    }
    if (extendedOptionsUsed && !request.extendedModel)
        throw std::invalid_argument("Environment/thermal options require --model extended");
    if (request.extendedModel) {
        if (request.config.powertrain == Powertrain::Electric)
            request.extended.frontDriveTorqueFraction = 0; // EV stays RWD.
        request.extended.base = request.config;
    }
    return request;
}

RunSummary runToCsv(const RunRequest& request, const std::filesystem::path& csv) {
    RunSummary summary;
    summary.stepS = request.config.stepS;
    if (request.extendedModel) {
        ExtendedExperiment experiment(request.extended);
        storage::ExtendedCsvWriter writer(csv, request.extended);
        writer.write(experiment.snapshot());
        experiment.start();
        while (experiment.snapshot().motion.status != RunStatus::Completed) {
            experiment.step();
            writer.write(experiment.snapshot());
            ++summary.acceptedSteps;
        }
        writer.close();
        summary.simulatedTimeS = experiment.snapshot().motion.timeS;
        summary.finalSpeedMps = experiment.snapshot().motion.speedMps;
        return summary;
    }
    Experiment experiment(request.config);
    storage::CsvWriter writer(csv, request.config);
    writer.write(experiment.snapshot());
    experiment.start();
    while (experiment.snapshot().status != RunStatus::Completed) {
        experiment.step();
        writer.write(experiment.snapshot());
        ++summary.acceptedSteps;
    }
    writer.close();
    summary.simulatedTimeS = experiment.snapshot().timeS;
    summary.finalSpeedMps = experiment.snapshot().speedMps;
    return summary;
}

std::string sha256(std::string_view bytes) {
    Sha256 hash;
    hash.update(reinterpret_cast<const unsigned char*>(bytes.data()), bytes.size());
    return hash.hex();
}

std::string sha256File(const std::filesystem::path& path) {
    std::ifstream stream(path, std::ios::binary);
    if (!stream)
        throw std::runtime_error("Cannot open for hashing: " + pathUtf8(path));
    Sha256 hash;
    std::array<char, 65536> buffer{};
    while (stream) {
        stream.read(buffer.data(), buffer.size());
        hash.update(reinterpret_cast<const unsigned char*>(buffer.data()), static_cast<std::size_t>(stream.gcount()));
    }
    if (stream.bad())
        throw std::runtime_error("Read failed while hashing: " + pathUtf8(path));
    return hash.hex();
}

Manifest describe(const RunRequest& request, std::string entryPoint) {
    Manifest manifest;
    manifest.entryPoint = std::move(entryPoint);
    manifest.stepS = request.config.stepS;
    if (request.extendedModel) {
        manifest.model = "extended";
        manifest.csvSchema = "longitudinal-slip-thermal-4";
        manifest.modelVersion = "assumed-fixed-split-slip-thermal-v0.4";
        manifest.integrator = "Dormand_Prince_5_4_error_control_stiffness_microsteps_zero_events";
    } else {
        manifest.model = "legacy";
        manifest.csvSchema = "longitudinal-demo-1";
        manifest.modelVersion = "assumed-1d-v0.1";
        manifest.integrator = "implicit-midpoint";
    }
    return manifest;
}

std::filesystem::path manifestPathFor(const std::filesystem::path& csv) {
    auto path = csv;
    path += ".manifest.json";
    return path;
}

void attachCsv(Manifest& manifest, const std::filesystem::path& csv) {
    manifest.csvFile = pathUtf8(csv.filename());
    manifest.csvBytes = static_cast<std::uint64_t>(std::filesystem::file_size(csv));
    manifest.csvSha256 = sha256File(csv);
}

void writeManifest(const Manifest& m, const std::filesystem::path& path) {
    std::ostringstream out;
    out << "{\n";
    const auto field = [&out](const char* name, const std::string& json, bool last = false) {
        out << "  " << quote(name) << ": " << json << (last ? "\n" : ",\n");
    };
    field("manifest_schema", quote(m.manifestSchema));
    field("entry_point", quote(m.entryPoint));
    field("model", quote(m.model));
    field("csv_schema", quote(m.csvSchema));
    field("model_version", quote(m.modelVersion));
    std::string options = "[";
    for (std::size_t i = 0; i < m.options.size(); ++i)
        options += (i ? ", [" : "[") + quote(m.options[i].first) + ", " + quote(m.options[i].second) + "]";
    field("options", options + "]");
    field("step_s", exact(m.stepS));
    field("integrator", quote(m.integrator));
    field("seed", quote(m.seed));
    field("solver_threads", std::to_string(m.solverThreads));
    field("parameter_provenance", quote(m.parameterProvenance));
    field("csv_file", quote(m.csvFile));
    field("csv_bytes", std::to_string(m.csvBytes));
    field("csv_sha256", quote(m.csvSha256));
    field("execution_status", quote(m.executionStatus));
    field("scientific_validation", quote(m.scientificValidation));
    field("replayable", m.replayable ? "true" : "false");
    field("replay_note", quote(m.replayNote), true);
    out << "}\n";
    std::ofstream stream;
    stream.exceptions(std::ios::failbit | std::ios::badbit);
    try {
        stream.open(path, std::ios::out | std::ios::trunc | std::ios::binary);
        const auto text = out.str();
        stream.write(text.data(), static_cast<std::streamsize>(text.size()));
        stream.flush();
        stream.close();
    } catch (const std::ios_base::failure&) {
        throw std::runtime_error("Manifest write failed: " + pathUtf8(path));
    }
}

Manifest readManifest(const std::filesystem::path& path) {
    std::ifstream stream(path, std::ios::binary);
    if (!stream)
        throw std::runtime_error("Cannot open manifest " + pathUtf8(path));
    std::stringstream buffer;
    buffer << stream.rdbuf();
    JsonReader json(buffer.str());
    Manifest m;
    std::vector<std::string> seen;
    json.expect('{');
    do {
        const auto key = json.string();
        if (std::find(seen.begin(), seen.end(), key) != seen.end())
            json.fail("duplicate key " + key);
        seen.push_back(key);
        json.expect(':');
        if (key == "options") {
            json.expect('[');
            if (!json.consume(']')) {
                do {
                    json.expect('[');
                    auto option = json.string();
                    json.expect(',');
                    auto value = json.string();
                    json.expect(']');
                    m.options.emplace_back(std::move(option), std::move(value));
                } while (json.consume(','));
                json.expect(']');
            }
        } else if (key == "step_s")
            m.stepS = number(key, json.scalar());
        else if (key == "solver_threads")
            m.solverThreads = static_cast<int>(number(key, json.scalar()));
        else if (key == "csv_bytes")
            m.csvBytes = static_cast<std::uint64_t>(number(key, json.scalar()));
        else if (key == "replayable") {
            const auto value = json.scalar();
            if (value != "true" && value != "false")
                json.fail("replayable must be boolean");
            m.replayable = value == "true";
        } else {
            auto value = json.string();
            if (key == "manifest_schema")
                m.manifestSchema = std::move(value);
            else if (key == "entry_point")
                m.entryPoint = std::move(value);
            else if (key == "model")
                m.model = std::move(value);
            else if (key == "csv_schema")
                m.csvSchema = std::move(value);
            else if (key == "model_version")
                m.modelVersion = std::move(value);
            else if (key == "integrator")
                m.integrator = std::move(value);
            else if (key == "seed")
                m.seed = std::move(value);
            else if (key == "parameter_provenance")
                m.parameterProvenance = std::move(value);
            else if (key == "csv_file")
                m.csvFile = std::move(value);
            else if (key == "csv_sha256")
                m.csvSha256 = std::move(value);
            else if (key == "execution_status")
                m.executionStatus = std::move(value);
            else if (key == "scientific_validation")
                m.scientificValidation = std::move(value);
            else if (key == "replay_note")
                m.replayNote = std::move(value);
            else
                json.fail("unknown key " + key);
        }
    } while (json.consume(','));
    json.expect('}');
    json.end();
    if (m.manifestSchema != "vehicle-experiment-manifest-1")
        throw std::runtime_error("Unsupported manifest schema: " + m.manifestSchema);
    for (const char* key : {"model", "csv_schema", "model_version", "options", "step_s", "csv_file", "csv_sha256"})
        if (std::find(seen.begin(), seen.end(), key) == seen.end())
            throw std::runtime_error(std::string("Manifest missing required key: ") + key);
    return m;
}

ReplayResult replay(const std::filesystem::path& manifestPath) {
    const auto manifest = readManifest(manifestPath);
    if (!manifest.replayable)
        throw std::runtime_error("Manifest is not replayable: " + manifest.replayNote);
    if (manifest.csvFile.empty() || utf8Path(manifest.csvFile).has_parent_path())
        throw std::runtime_error("Manifest csv_file must be a bare file name");
    const auto directory = manifestPath.parent_path();
    const auto recordedPath = directory / utf8Path(manifest.csvFile);
    ReplayResult result;
    result.hashMatches = std::filesystem::file_size(recordedPath) == manifest.csvBytes &&
                         sha256File(recordedPath) == manifest.csvSha256;
    if (!result.hashMatches)
        return result; // Recorded data changed since the manifest was written.

    const auto request = parseOptions(manifest.options);
    const auto expected = describe(request, manifest.entryPoint);
    if (expected.model != manifest.model || expected.csvSchema != manifest.csvSchema ||
        expected.modelVersion != manifest.modelVersion || expected.stepS != manifest.stepS)
        throw std::runtime_error("Manifest model/schema/version/step does not match this build");

    auto replayPath = recordedPath;
    replayPath += ".replay.tmp";
    struct Cleanup {
        std::filesystem::path path;
        ~Cleanup() {
            std::error_code ignored;
            std::filesystem::remove(path, ignored);
        }
    } cleanup{replayPath};
    runToCsv(request, replayPath);

    const auto recorded = readCsv(recordedPath);
    const auto recomputed = readCsv(replayPath);
    result.rows = recorded.rows.size();
    result.structureMatches = recorded.headerLines == recomputed.headerLines && recorded.columns == recomputed.columns &&
                              recorded.rows.size() == recomputed.rows.size();
    if (!result.structureMatches)
        return result;
    for (std::size_t column = 0; column < recorded.columns.size(); ++column) {
        double scale = 0;
        for (const auto& row : recorded.rows)
            if (!std::isnan(row[column]))
                scale = std::max(scale, std::abs(row[column]));
        if (scale == 0)
            scale = 1;
        for (std::size_t row = 0; row < recorded.rows.size(); ++row) {
            const double reference = recorded.rows[row][column];
            if (std::isnan(reference) && std::isnan(recomputed.rows[row][column]))
                continue; // Both cells empty (not applicable).
            const double difference =
                std::abs(recomputed.rows[row][column] - reference) / std::max(std::abs(reference), scale);
            if (!(difference <= result.maxNormalizedDifference)) {
                result.maxNormalizedDifference = std::isnan(difference) ? INFINITY : difference;
                result.worstColumn = recorded.columns[column];
            }
        }
    }
    result.passed = result.maxNormalizedDifference <= replayTolerance;
    return result;
}

} // namespace vehicle::app
