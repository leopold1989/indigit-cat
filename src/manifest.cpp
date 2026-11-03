#include "vehicle/manifest.hpp"
#include "vehicle/common/io.hpp"
#include "vehicle/common/sha256.hpp"
#include "recording_limits.hpp"
#include "vehicle/road.hpp"
#include "vehicle/dynamic_recording.hpp"
#include "strict_json.hpp"

#include "vehicle/csv_writer.hpp"
#include "vehicle/extended_csv.hpp"
#include "aero_import.hpp"
#include <algorithm>
#include <array>
#include <charconv>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iomanip>
#include <limits>
#include <locale>
#include <sstream>
#include <stdexcept>

namespace vehicle::app {
namespace {

using common::pathUtf8;
using common::utf8Path;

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

std::uint64_t stepCount(const std::string& option, const std::string& value) {
    std::uint64_t count = 0;
    const auto parsed = std::from_chars(value.data(), value.data() + value.size(), count);
    if (parsed.ec != std::errc{} || parsed.ptr != value.data() + value.size())
        throw std::invalid_argument(option + " requires an unsigned integer");
    return count;
}

template <class ConfigType>
struct NumericOption {
    const char* name;
    double ConfigType::* member;
};
// Canonical SI fields shared by parsing and frozen serialization. Legacy
// display-unit aliases remain accepted below for old CLI/manifests.
constexpr NumericOption<Config> baseOptions[]{
    {"--mass-kg", &Config::massKg}, {"--wheel-radius-m", &Config::wheelRadiusM}, {"--drag-area-m2", &Config::dragAreaM2}, {"--rolling-coefficient", &Config::rollingCoefficient}, {"--friction-coefficient", &Config::frictionCoefficient}, {"--air-density-kg-m3", &Config::airDensityKgM3}, {"--initial-speed", &Config::initialSpeedMps}, {"--duration", &Config::durationS}, {"--step-s", &Config::stepS}, {"--throttle", &Config::throttle}, {"--brake", &Config::brake}, {"--wind", &Config::windMps}, {"--road-grade", &Config::roadGrade}};
constexpr NumericOption<ExtendedConfig> extendedOptions[]{
    {"--payload", &ExtendedConfig::payloadKg}, {"--ambient-k", &ExtendedConfig::ambientTemperatureK}, {"--road-temperature-k", &ExtendedConfig::roadTemperatureK}, {"--altitude", &ExtendedConfig::altitudeM}, {"--tire-pressure-pa", &ExtendedConfig::tirePressurePa}, {"--accessory", &ExtendedConfig::accessoryPowerW}, {"--roof-drag-area-m2", &ExtendedConfig::roofDragAreaM2}, {"--initial-engine-temperature-k", &ExtendedConfig::initialEngineTemperatureK}, {"--initial-tire-temperature-k", &ExtendedConfig::initialTireTemperatureK}, {"--tire-heat-capacity-j-k", &ExtendedConfig::tireHeatCapacityJPerK}, {"--engine-heat-capacity-j-k", &ExtendedConfig::engineHeatCapacityJPerK}, {"--tire-optimal-temperature-k", &ExtendedConfig::tireGripOptimalTemperatureK}, {"--engine-derate-temperature-k", &ExtendedConfig::engineDerateTemperatureK}, {"--wheel-inertia-kg-m2", &ExtendedConfig::wheelInertiaKgM2}, {"--tire-stiffness-n", &ExtendedConfig::tireStiffnessN}, {"--slip-regularization-m-s", &ExtendedConfig::slipRegularizationMps}, {"--turbo-rise-s", &ExtendedConfig::turboRiseTimeS}, {"--turbo-fall-s", &ExtendedConfig::turboFallTimeS}, {"--shift-duration-s", &ExtendedConfig::shiftDurationS}, {"--final-drive-ratio", &ExtendedConfig::finalDriveRatio}, {"--wheelbase-m", &ExtendedConfig::wheelbaseM}, {"--cg-height-m", &ExtendedConfig::cgHeightM}, {"--front-static-load-fraction", &ExtendedConfig::frontStaticLoadFraction}, {"--front-track-m", &ExtendedConfig::frontTrackM}, {"--rear-track-m", &ExtendedConfig::rearTrackM}, {"--front-roll-stiffness-fraction", &ExtendedConfig::frontRollStiffnessFraction}, {"--steer-rad", &ExtendedConfig::steerAngleRad}, {"--crosswind", &ExtendedConfig::crossWindMps}, {"--crosswind-drag-area-m2", &ExtendedConfig::crossWindDragAreaM2}, {"--front-drive-torque-fraction", &ExtendedConfig::frontDriveTorqueFraction}};
constexpr NumericOption<lateral::Parameters> lateralOptions[]{
    {"--lateral-mass-kg", &lateral::Parameters::massKg},
    {"--yaw-inertia-kg-m2", &lateral::Parameters::yawInertiaKgM2},
    {"--front-axle-to-cg-m", &lateral::Parameters::frontAxleToCgM},
    {"--rear-axle-to-cg-m", &lateral::Parameters::rearAxleToCgM},
    {"--front-cornering-stiffness-n-rad", &lateral::Parameters::frontCorneringStiffnessNPerRad},
    {"--rear-cornering-stiffness-n-rad", &lateral::Parameters::rearCorneringStiffnessNPerRad}};

// Same public-grid endpoint convention as the existing solvers. Correct the
// division's rounding using n*h; duration itself is NEVER shortened for replay.
std::uint64_t completionSteps(const Config& config) {
    const double gridCount = std::ceil(config.durationS / config.stepS);
    if (!std::isfinite(config.durationS) || config.durationS <= 0 ||
        !std::isfinite(config.stepS) || config.stepS <= 0 || !std::isfinite(gridCount) ||
        gridCount < 1 || gridCount >= static_cast<double>(std::numeric_limits<std::uint64_t>::max()))
        throw std::invalid_argument("Invalid duration/step for an accepted-step boundary");
    auto steps = static_cast<std::uint64_t>(gridCount);
    while (steps && static_cast<double>(steps - 1) * config.stepS >= config.durationS)
        --steps;
    while (static_cast<double>(steps) * config.stepS < config.durationS)
        ++steps;
    return steps;
}
void checkStop(const RunRequest& request, const Config& config) {
    if (request.stopAfterSteps && *request.stopAfterSteps > completionSteps(config))
        throw std::invalid_argument("--stop-after-steps exceeds the completion boundary");
}
void checkEvents(const std::vector<AuditEvent>& events) {
    double lastTime = 0;
    std::uint64_t lastStep = 0;
    for (const auto& event : events) {
        if (!std::isfinite(event.simTimeS) || event.simTimeS < lastTime ||
            event.acceptedStep < lastStep ||
            (event.command != "Start" && event.command != "Pause" &&
             event.command != "Step" && event.command != "Reset"))
            throw std::invalid_argument("Invalid/non-monotone manifest audit event");
        lastTime = event.simTimeS;
        lastStep = event.acceptedStep;
    }
}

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
    out.imbue(std::locale::classic());
    out << std::setprecision(std::numeric_limits<double>::max_digits10) << value;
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
    std::istringstream stream(common::readFileBounded(path, common::tableByteLimit, common::csvLineByteLimit));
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
        for (std::string cell; std::getline(fields, cell, ',');) {
            if (cells.size() == common::replayColumnLimit)
                throw std::runtime_error("CSV column limit exceeded");
            cells.push_back(cell);
        }
        // getline does not emit the empty field after a final delimiter.
        if (!line.empty() && line.back() == ',') {
            if (cells.size() == common::replayColumnLimit)
                throw std::runtime_error("CSV column limit exceeded");
            cells.emplace_back();
        }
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
            if (endPointer != cell.data() + cell.size() || std::isnan(value))
                throw std::runtime_error("Non-numeric CSV cell in " + pathUtf8(path));
            row.push_back(value);
        }
        if (table.rows.size() == common::replayRowLimit)
            throw std::runtime_error("CSV replay row limit exceeded");
        table.rows.push_back(std::move(row));
    }
    if (stream.bad() || !haveColumns)
        throw std::runtime_error("CSV read failed: " + pathUtf8(path));
    return table;
}

} // namespace

RunRequest parseOptions(const Options& options) {
    RunRequest request;
    request.frozenOptions = options;
    bool extendedOptionsUsed = false;
    std::optional<std::string> mapPath, policy;
    std::optional<double> height;
    std::size_t models = 0;
    bool gradeSeen = false;
    for (const auto& [option, value] : options) {
        if (option == "--road-grade") {
            if (gradeSeen)
                throw std::invalid_argument("Duplicate --road-grade");
            gradeSeen = true;
        }
        if (option == "--aeromap" || option == "--aero-policy" || option == "--ride-height-m") {
            if (option == "--aeromap") {
                if (mapPath || value.empty())
                    throw std::invalid_argument("Duplicate or empty --aeromap");
                mapPath = value;
            } else if (option == "--aero-policy") {
                if (policy || (value != "scientific" && value != "exploratory"))
                    throw std::invalid_argument("Duplicate or invalid --aero-policy (scientific|exploratory)");
                policy = value;
            } else {
                if (height)
                    throw std::invalid_argument("Duplicate --ride-height-m");
                height = number(option, value);
            }
            continue;
        }
        if (option == "--stop-after-steps") {
            if (request.stopAfterSteps)
                throw std::invalid_argument("Duplicate --stop-after-steps");
            request.stopAfterSteps = stepCount(option, value);
            continue;
        }
        if (option == "--model") {
            ++models;
            if (value == "extended")
                request.extendedModel = true;
            else if (value == "legacy")
                request.extendedModel = false;
            else
                throw std::invalid_argument("UnsupportedModelVersion: model=" + value + "; supported=legacy,extended; component not implemented (dynamic requires its typed entry)");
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
        bool recognized = false;
        for (const auto& field : baseOptions)
            if (option == field.name) {
                request.config.*field.member = number(option, value);
                recognized = true;
                break;
            }
        if (recognized)
            continue;
        for (const auto& field : extendedOptions)
            if (option == field.name) {
                request.extended.*field.member = number(option, value);
                recognized = extendedOptionsUsed = true;
                break;
            }
        for (const auto& field : lateralOptions)
            if (option == field.name) {
                request.extended.lateralAssumed.*field.member = number(option, value);
                recognized = extendedOptionsUsed = true;
                break;
            }
        if (option.starts_with("--gear-ratio-")) {
            const auto index = stepCount(option, option.substr(13));
            if (index < 1 || index > request.extended.gearRatios.size())
                throw std::invalid_argument("Gear ratio index must be 1..8");
            request.extended.gearRatios[index - 1] = number(option, value);
            recognized = extendedOptionsUsed = true;
        }
        if (recognized)
            continue;
        if (option == "--stage-aeromap")
            throw std::invalid_argument(
                "--stage-aeromap: versioned stage AeroMap has no complete consumer in this build (typed unsupported)");
        if (option != "--ambient" && option != "--tire-pressure" && option != "--steer")
            throw std::invalid_argument("Unknown option: " + option);
        const double value_ = number(option, value);
        auto& e = request.extended;
        extendedOptionsUsed = true;
        if (option == "--ambient")
            e.ambientTemperatureK = e.roadTemperatureK = value_ + 273.15;
        else if (option == "--tire-pressure")
            e.tirePressurePa = value_ * 1000;
        else
            e.steerAngleRad = value_ * 0.017453292519943295;
    }
    if (extendedOptionsUsed && !request.extendedModel)
        throw std::invalid_argument("Environment/thermal options require --model extended");
    if (request.extendedModel) {
        if (request.config.powertrain == Powertrain::Electric &&
            std::none_of(options.begin(), options.end(), [](const auto& option) {
                return option.first == "--front-drive-torque-fraction";
            }))
            request.extended.frontDriveTorqueFraction = 0; // EV stays RWD.
        request.extended.base = request.config;
    }
    if (mapPath || policy || height) {
        if (!mapPath || !policy || !height || !request.extendedModel || models != 1)
            throw std::invalid_argument("--aeromap, --aero-policy and --ride-height-m require each other and exactly one --model extended");
        const auto path = std::filesystem::absolute(utf8Path(*mapPath)).lexically_normal();
        const auto name = pathUtf8(path);
        std::string bytes;
        auto map = aero::importAeroMap(path, bytes);
        if (*policy == "scientific" && (map.provenance == "assumed" || map.provenance == "estimated"))
            throw std::invalid_argument(name + ": scientific AeroMap rejects provenance=" + map.provenance);
        MappedAeroConfig mapped{std::move(map),
                                *policy == "scientific" ? aero::LookupPolicy::Scientific : aero::LookupPolicy::Exploratory,
                                *height};
        try {
            validateMappedAero(mapped);
        } catch (const std::invalid_argument& error) {
            throw std::invalid_argument(name + " policy=" + *policy + ": " + error.what());
        }
        const auto hash = sha256(bytes);
        if (sha256File(path) != hash)
            throw std::runtime_error(name + ": AeroMap changed while preparing experiment");
        std::ostringstream fnv;
        fnv << std::hex << std::setw(16) << std::setfill('0') << mapped.map.fileHashFnv1a64;
        FrozenAeroMap frozen;
        frozen.path = name;
        frozen.sha256 = hash;
        frozen.fnv1a64 = fnv.str();
        frozen.schema = mapped.map.sourceSchema;
        frozen.policy = *policy;
        frozen.provenance = mapped.map.provenance;
        frozen.rideHeightM = *height;
        request.aeromap = std::move(frozen);
        for (auto& [option, value] : request.frozenOptions)
            if (option == "--aeromap")
                value = name;
        request.extended.mappedAero = std::move(mapped);
    }
    return request;
}

Options frozenOptions(const RunRequest& request) {
    const auto& config = request.extendedModel ? request.extended.base : request.config;
    Options options{{"--model", request.extendedModel ? "extended" : "legacy"},
                    {"--powertrain", config.powertrain == Powertrain::Electric ? "electric" : "combustion"}};
    for (const auto& field : baseOptions) {
        if (field.member == &Config::roadGrade && config.roadGrade == 0)
            continue;
        options.emplace_back(field.name, exact(config.*field.member));
    }
    if (request.extendedModel) {
        constexpr const char* roads[]{"dry", "wet", "snow", "ice"};
        const auto road = static_cast<unsigned>(request.extended.road);
        if (road >= std::size(roads))
            throw std::invalid_argument("Invalid frozen road");
        options.emplace_back("--road", roads[road]);
        for (const auto& field : extendedOptions)
            options.emplace_back(field.name, exact(request.extended.*field.member));
        for (const auto& field : lateralOptions)
            options.emplace_back(field.name, exact(request.extended.lateralAssumed.*field.member));
        for (std::size_t i = 0; i < request.extended.gearRatios.size(); ++i)
            options.emplace_back("--gear-ratio-" + std::to_string(i + 1), exact(request.extended.gearRatios[i]));
    }
    if (request.extended.mappedAero.has_value() != request.aeromap.has_value() ||
        (request.aeromap && !request.extendedModel))
        throw std::invalid_argument("Mapped frozen options require shared application preparation");
    if (request.aeromap) {
        const auto& map = *request.aeromap;
        if (!map.rideHeightM)
            throw std::invalid_argument("Mapped frozen options missing ride height");
        options.emplace_back("--aeromap", map.path);
        options.emplace_back("--aero-policy", map.policy);
        options.emplace_back("--ride-height-m", exact(*map.rideHeightM));
    }
    if (request.stopAfterSteps)
        options.emplace_back("--stop-after-steps", std::to_string(*request.stopAfterSteps));
    return options;
}

RunSummary runToCsv(const RunRequest& request, const std::filesystem::path& csv) {
    RunSummary summary;
    summary.stepS = request.config.stepS;
    if (request.extendedModel) {
        if (request.extended.mappedAero.has_value() != request.aeromap.has_value())
            throw std::invalid_argument("Mapped recording requires shared application preparation and frozen metadata");
        double recordedTime = 0;
        const auto context = [&] {
            return (request.aeromap ? request.aeromap->path + " policy=" + request.aeromap->policy + "; " : "") + "CSV=" + pathUtf8(csv) + " last_recorded_t=" + exact(recordedTime) + " s: ";
        };
        try {
            ExtendedExperiment experiment(request.extended);
            summary.stepS = request.extended.base.stepS;
            checkStop(request, request.extended.base);
            storage::ExtendedCsvWriter writer(csv, request.extended);
            writer.write(experiment.snapshot());
            experiment.start();
            while (experiment.snapshot().motion.status != RunStatus::Completed &&
                   (!request.stopAfterSteps || summary.acceptedSteps < *request.stopAfterSteps)) {
                experiment.step();
                writer.write(experiment.snapshot());
                recordedTime = experiment.snapshot().motion.timeS;
                ++summary.acceptedSteps;
            }
            writer.close();
            summary.simulatedTimeS = experiment.snapshot().motion.timeS;
            summary.finalSpeedMps = experiment.snapshot().motion.speedMps;
            return summary;
        } catch (const std::domain_error& error) {
            throw std::domain_error(context() + error.what());
        } catch (const std::invalid_argument& error) {
            throw std::invalid_argument(context() + error.what());
        } catch (const std::runtime_error& error) {
            throw std::runtime_error(context() + error.what());
        }
    }
    Experiment experiment(request.config);
    checkStop(request, request.config);
    storage::CsvWriter writer(csv, request.config);
    writer.write(experiment.snapshot());
    experiment.start();
    while (experiment.snapshot().status != RunStatus::Completed &&
           (!request.stopAfterSteps || summary.acceptedSteps < *request.stopAfterSteps)) {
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
    return common::sha256(bytes);
}

std::string sha256File(const std::filesystem::path& path) {
    return common::sha256File(path);
}

FrozenAeroMap freezeStageAeromap(const std::filesystem::path& mapPath) {
    std::string bytes;
    const auto map = aero::importStageAeromap(mapPath, bytes);
    FrozenAeroMap frozen;
    frozen.path = pathUtf8(mapPath);
    frozen.sha256 = sha256(bytes);
    {
        std::ostringstream fnv;
        fnv << std::hex << std::setw(16) << std::setfill('0') << aero::fnv1a64(bytes);
        frozen.fnv1a64 = fnv.str();
    }
    frozen.format = map.sourceSchema;
    frozen.schema = map.sourceSchema;
    frozen.provenance = map.provenance;
    frozen.policy = (map.qualityStatus == "approved" && map.mapEligible) ? "scientific" : "exploratory";
    frozen.stageMapEligible = map.mapEligible;
    frozen.sourceSha256 = frozen.sha256;
    static constexpr std::array<const char*, 6> names{"U", "beta", "h", "theta", "phi", "alpha"};
    for (std::size_t axis = 0; axis < names.size(); ++axis) {
        FrozenStageAxis record;
        record.name = names[axis];
        record.active = map.axes[axis].active;
        record.values = map.axes[axis].values;
        frozen.stageAxes.push_back(std::move(record));
    }
    frozen.qPointBodyM = map.momentReferencePointBodyM;
    frozen.hasQPoint = true;
    if (!map.axes[2].active && map.axes[2].values.size() == 1)
        frozen.rideHeightM = map.axes[2].values.front();
    std::ostringstream evidence;
    for (const auto& [id, sha] : map.artifactSha256)
        evidence << id << ':' << sha << '\n';
    frozen.evidenceSha256 = sha256(evidence.str());
    return frozen;
}

Manifest describe(const RunRequest& request, std::string entryPoint) {
    Manifest manifest;
    manifest.entryPoint = std::move(entryPoint);
    const auto& config = request.extendedModel ? request.extended.base : request.config;
    checkStop(request, config);
    manifest.stepS = config.stepS;
    manifest.options = frozenOptions(request);
    if (request.stopAfterSteps && *request.stopAfterSteps < completionSteps(config))
        manifest.executionStatus = "partial (accepted-step boundary)";
    if (config.roadGrade != 0) {
        (void)ConstantGradeRoad(config.roadGrade);
        if (request.extended.mappedAero)
            throw std::invalid_argument("nonzero roadGrade does not support mappedAero");
    }
    const auto& contract = request.extendedModel
                               ? (request.extended.mappedAero ? identity::mapped
                                  : config.roadGrade != 0     ? identity::extendedGrade
                                                              : identity::extended)
                               : (config.roadGrade != 0 ? identity::legacyGrade : identity::legacy);
    manifest.model = contract.model;
    manifest.csvSchema = contract.csvSchema;
    manifest.modelVersion = contract.version;
    manifest.manifestSchema = contract.manifestSchema;
    manifest.integrator = contract.integrator;
    if (contract.mapped) {
        if (!request.aeromap)
            throw std::invalid_argument("Mapped manifest requires frozen application metadata");
        manifest.aeromap = request.aeromap;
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

std::string renderManifest(const Manifest& m) {
    checkEvents(m.events);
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
    if (m.aeromap) {
        const auto& a = *m.aeromap;
        if (a.format == "aeromap-1" && !a.rideHeightM)
            throw std::invalid_argument("Mapped manifest missing ride height");
        field("aeromap_path", quote(a.path));
        field("aeromap_sha256", quote(a.sha256));
        field("aeromap_fnv1a64", quote(a.fnv1a64));
        field("aeromap_schema", quote(a.schema));
        field("aero_policy", quote(a.policy));
        field("aeromap_provenance", quote(a.provenance));
        if (a.format != "aeromap-1") {
            field("aeromap_format", quote(a.format));
            field("aeromap_source_sha256", quote(a.sourceSha256));
            field("aeromap_evidence_sha256", quote(a.evidenceSha256));
            field("aeromap_stage_map_eligible", a.stageMapEligible ? "true" : "false");
            std::string axes = "[";
            for (std::size_t i = 0; i < a.stageAxes.size(); ++i) {
                const auto& axis = a.stageAxes[i];
                axes += (i ? ", " : "") + std::string("{\"name\": ") + quote(axis.name) +
                        ", \"active\": " + (axis.active ? "true" : "false") + ", \"values\": [";
                for (std::size_t v = 0; v < axis.values.size(); ++v)
                    axes += (v ? ", " : "") + exact(axis.values[v]);
                axes += "]}";
            }
            field("aeromap_stage_axes", axes + "]");
            if (a.hasQPoint)
                field("aeromap_q_point_body_m",
                      "[" + exact(a.qPointBodyM[0]) + ", " + exact(a.qPointBodyM[1]) + ", " +
                          exact(a.qPointBodyM[2]) + "]");
        }
        if (a.rideHeightM)
            field("ride_height_m", exact(*a.rideHeightM));
    }
    std::string options = "[";
    for (std::size_t i = 0; i < m.options.size(); ++i)
        options += (i ? ", [" : "[") + quote(m.options[i].first) + ", " + quote(m.options[i].second) + "]";
    field("options", options + "]");
    std::string events = "[";
    for (std::size_t i = 0; i < m.events.size(); ++i) {
        const auto& event = m.events[i];
        events += (i ? ", " : "") + std::string("{\"sim_time_s\": ") + exact(event.simTimeS) +
                  ", \"accepted_step\": " + std::to_string(event.acceptedStep) +
                  ", \"command\": " + quote(event.command) + "}";
    }
    field("events", events + "]");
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
    return out.str();
}
void writeManifest(const Manifest& m, const std::filesystem::path& path) {
    const auto text = renderManifest(m);
    std::ofstream stream;
    stream.exceptions(std::ios::failbit | std::ios::badbit);
    try {
        stream.open(path, std::ios::out | std::ios::trunc | std::ios::binary);
        stream.write(text.data(), static_cast<std::streamsize>(text.size()));
        stream.flush();
        stream.close();
    } catch (const std::ios_base::failure&) {
        throw std::runtime_error("Manifest write failed: " + pathUtf8(path));
    }
}

Manifest readManifest(const std::filesystem::path& path) {
    JsonReader json(common::readFileBounded(path, common::metadataByteLimit));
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
        } else if (key == "events") {
            json.expect('[');
            if (!json.consume(']')) {
                do {
                    AuditEvent event;
                    std::vector<std::string> eventKeys;
                    json.expect('{');
                    do {
                        const auto eventKey = json.string();
                        if (std::find(eventKeys.begin(), eventKeys.end(), eventKey) != eventKeys.end())
                            json.fail("duplicate audit key " + eventKey);
                        eventKeys.push_back(eventKey);
                        json.expect(':');
                        if (eventKey == "sim_time_s")
                            event.simTimeS = number(eventKey, json.scalar());
                        else if (eventKey == "accepted_step")
                            event.acceptedStep = stepCount(eventKey, json.scalar());
                        else if (eventKey == "command")
                            event.command = json.string();
                        else
                            json.fail("unknown audit key " + eventKey);
                    } while (json.consume(','));
                    json.expect('}');
                    if (eventKeys.size() != 3)
                        json.fail("audit event requires sim_time_s, accepted_step and command");
                    m.events.push_back(std::move(event));
                } while (json.consume(','));
                json.expect(']');
            }
        } else if (key == "step_s")
            m.stepS = number(key, json.scalar());
        else if (key == "ride_height_m") {
            if (!m.aeromap)
                m.aeromap.emplace();
            m.aeromap->rideHeightM = number(key, json.scalar());
        } else if (key == "aeromap_q_point_body_m") {
            if (!m.aeromap)
                m.aeromap.emplace();
            json.expect('[');
            for (std::size_t i = 0; i < 3; ++i) {
                m.aeromap->qPointBodyM[i] = number(key, json.scalar());
                if (i < 2)
                    json.expect(',');
            }
            json.expect(']');
            m.aeromap->hasQPoint = true;
        } else if (key == "aeromap_stage_axes") {
            if (!m.aeromap)
                m.aeromap.emplace();
            json.expect('[');
            if (!json.consume(']')) {
                do {
                    FrozenStageAxis axis;
                    std::vector<std::string> axisKeys;
                    json.expect('{');
                    do {
                        const auto axisKey = json.string();
                        if (std::find(axisKeys.begin(), axisKeys.end(), axisKey) != axisKeys.end())
                            json.fail("duplicate stage axis key " + axisKey);
                        axisKeys.push_back(axisKey);
                        json.expect(':');
                        if (axisKey == "name")
                            axis.name = json.string();
                        else if (axisKey == "active") {
                            const auto value = json.scalar();
                            if (value != "true" && value != "false")
                                json.fail("stage axis active must be boolean");
                            axis.active = value == "true";
                        } else if (axisKey == "values") {
                            json.expect('[');
                            if (!json.consume(']')) {
                                do {
                                    axis.values.push_back(number(axisKey, json.scalar()));
                                } while (json.consume(','));
                                json.expect(']');
                            }
                        } else
                            json.fail("unknown stage axis key " + axisKey);
                    } while (json.consume(','));
                    json.expect('}');
                    if (axisKeys.size() != 3 || axis.name.empty() || axis.values.empty())
                        json.fail("stage axis requires name, active and values");
                    m.aeromap->stageAxes.push_back(std::move(axis));
                } while (json.consume(','));
                json.expect(']');
            }
        } else if (key == "aeromap_stage_map_eligible") {
            const auto value = json.scalar();
            if (value != "true" && value != "false")
                json.fail("aeromap_stage_map_eligible must be boolean");
            if (!m.aeromap)
                m.aeromap.emplace();
            m.aeromap->stageMapEligible = value == "true";
        } else if (key == "solver_threads") {
            const auto count = stepCount(key, json.scalar());
            if (count == 0 || count > static_cast<std::uint64_t>(std::numeric_limits<int>::max()))
                json.fail("solver_threads out of range");
            m.solverThreads = static_cast<int>(count);
        } else if (key == "csv_bytes")
            m.csvBytes = stepCount(key, json.scalar());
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
            else if (key == "aeromap_path" || key == "aeromap_sha256" || key == "aeromap_fnv1a64" ||
                     key == "aeromap_schema" || key == "aero_policy" || key == "aeromap_provenance" ||
                     key == "aeromap_format" || key == "aeromap_source_sha256" ||
                     key == "aeromap_evidence_sha256") {
                if (!m.aeromap)
                    m.aeromap.emplace();
                auto& a = *m.aeromap;
                if (key == "aeromap_path")
                    a.path = std::move(value);
                else if (key == "aeromap_sha256")
                    a.sha256 = std::move(value);
                else if (key == "aeromap_fnv1a64")
                    a.fnv1a64 = std::move(value);
                else if (key == "aeromap_schema")
                    a.schema = std::move(value);
                else if (key == "aero_policy")
                    a.policy = std::move(value);
                else if (key == "aeromap_provenance")
                    a.provenance = std::move(value);
                else if (key == "aeromap_format")
                    a.format = std::move(value);
                else if (key == "aeromap_source_sha256")
                    a.sourceSha256 = std::move(value);
                else
                    a.evidenceSha256 = std::move(value);
            } else
                json.fail("unknown key " + key);
        }
    } while (json.consume(','));
    json.expect('}');
    json.end();
    checkEvents(m.events);
    for (const char* key : {"model", "csv_schema", "model_version", "options", "step_s", "csv_file", "csv_sha256"})
        if (std::find(seen.begin(), seen.end(), key) == seen.end())
            throw std::runtime_error(std::string("Manifest missing required key: ") + key);
    // Missing optional solver metadata in schema 1/2 retains its old meaning,
    // after model/version validation. Explicit metadata must match exactly.
    const auto& contract = identity::modelVersion(m.model, m.modelVersion);
    if (std::find(seen.begin(), seen.end(), "integrator") == seen.end())
        m.integrator = contract.integrator;
    identity::validate(m.model, m.modelVersion, m.csvSchema, m.manifestSchema, m.integrator);
    if (m.aeromap && m.aeromap->format != "aeromap-1") {
        const auto& a = *m.aeromap;
        const auto hex64 = [](const std::string& value) {
            return value.size() == 64 &&
                   std::all_of(value.begin(), value.end(), [](char ch) {
                       return (ch >= '0' && ch <= '9') || (ch >= 'a' && ch <= 'f');
                   });
        };
        if (a.stageAxes.size() != 6 || !a.hasQPoint || !hex64(a.sourceSha256) || !hex64(a.evidenceSha256))
            throw std::runtime_error("Stage AeroMap manifest incomplete");
        static constexpr std::array<const char*, 6> names{"U", "beta", "h", "theta", "phi", "alpha"};
        for (std::size_t axis = 0; axis < names.size(); ++axis) {
            const auto& declared = a.stageAxes[axis];
            if (declared.name != names[axis])
                throw std::runtime_error("Stage AeroMap manifest axes must be U,beta,h,theta,phi,alpha");
            if (declared.active ? declared.values.size() < 2 : declared.values.size() != 1)
                throw std::runtime_error("Stage AeroMap manifest axis mode/value count mismatch");
            for (std::size_t i = 1; i < declared.values.size(); ++i)
                if (!(declared.values[i] > declared.values[i - 1]))
                    throw std::runtime_error("Stage AeroMap manifest axis values must be strictly increasing");
        }
        if (a.policy != (a.stageMapEligible ? "scientific" : "exploratory"))
            throw std::runtime_error("Stage AeroMap manifest policy disagrees with stageMapEligible");
    } else if (m.aeromap && !m.aeromap->stageAxes.empty()) {
        throw std::runtime_error("Legacy AeroMap manifest cannot carry stage axes");
    }
    if (std::string_view(contract.model) == "dynamic" || contract.mapped != m.aeromap.has_value())
        throw std::runtime_error("MixedIdentityContract: manifest_schema/AeroMap fields");
    return m;
}

ReplayResult replay(const std::filesystem::path& manifestPath) {
    // Schema 3 uses its strict typed adapter; do not change schema 1/2 parsing.
    // The token is an identification hint only, never trusted as validation.
    {
        const auto bytes = common::readFileBounded(manifestPath, common::metadataByteLimit);
        bool schema3 = false;
        // Standard Unicode escapes are legal in the new schema string.
        // A failed hint parse leaves the established old reader in charge.
        try {
            const auto hint = dynamic_io::parse(bytes);
            schema3 = hint.at("manifest_schema").str() == dynamicManifestSchema || hint.at("model").str() == "dynamic";
            if (schema3)
                identity::validate(hint.at("model").str(), hint.at("model_version").str(),
                                   hint.at("csv_schema").str(), hint.at("manifest_schema").str(), hint.at("integrator").str());
        } catch (const std::invalid_argument&) {
        }
        if (schema3) {
            try {
                return replayDynamic(manifestPath);
            } catch (const std::exception& error) {
                throw DynamicReplayError(error.what());
            }
        }
    }
    const auto manifest = readManifest(manifestPath);
    if (manifest.aeromap && manifest.aeromap->format != "aeromap-1")
        throw std::runtime_error("Stage AeroMap manifest cannot be replayed by this build (typed unsupported)");
    if (!manifest.replayable)
        throw std::runtime_error("Manifest is not replayable: " + manifest.replayNote);
    if (manifest.csvFile.empty() || utf8Path(manifest.csvFile).has_parent_path())
        throw std::runtime_error("Manifest csv_file must be a bare file name");
    const auto directory = manifestPath.parent_path();
    const auto recordedPath = directory / utf8Path(manifest.csvFile);
    ReplayResult result;
    if (std::filesystem::file_size(recordedPath) > common::tableByteLimit)
        throw std::runtime_error("CSV replay byte limit exceeded");
    result.hashMatches = std::filesystem::file_size(recordedPath) == manifest.csvBytes &&
                         sha256File(recordedPath) == manifest.csvSha256;
    if (!result.hashMatches)
        return result; // Recorded data changed since the manifest was written.

    const bool mapped = manifest.manifestSchema == "vehicle-experiment-manifest-2";
    if (mapped != manifest.aeromap.has_value())
        throw std::runtime_error("Manifest schema/map fields inconsistent");
    if (mapped) {
        const auto& a = *manifest.aeromap;
        const auto hex = [](const std::string& s, std::size_t n) {
            return s.size() == n && s.find_first_not_of("0123456789abcdef") == std::string::npos;
        };
        if (manifest.model != "extended" || a.path.empty() || !utf8Path(a.path).is_absolute() ||
            !hex(a.sha256, 64) || !hex(a.fnv1a64, 16) || a.schema.empty() ||
            (a.policy != "scientific" && a.policy != "exploratory") ||
            !a.rideHeightM || !aero::isKnownProvenance(a.provenance))
            throw std::runtime_error("Manifest missing/invalid required AeroMap fields");
        // Check frozen options before trying any files; no stale normalization.
        std::size_t maps = 0, policies = 0, heights = 0, models = 0;
        for (const auto& [key, value] : manifest.options) {
            if (key == "--aeromap") {
                ++maps;
                if (value != a.path)
                    throw std::runtime_error("SourceIdentityMismatch: aeromap_path/options contradiction");
            } else if (key == "--aero-policy") {
                ++policies;
                if (value != a.policy)
                    throw std::runtime_error("Manifest aero_policy/options contradiction");
            } else if (key == "--ride-height-m") {
                ++heights;
                if (number(key, value) != *a.rideHeightM)
                    throw std::runtime_error("Manifest ride height/options contradiction");
            } else if (key == "--model") {
                ++models;
                if (value != "extended")
                    throw std::runtime_error("Manifest model/options contradiction");
            }
        }
        if (maps != 1 || policies != 1 || heights != 1 || models != 1)
            throw std::runtime_error("Manifest incomplete/duplicate mapped options");
    } else {
        for (const auto& [key, value] : manifest.options) {
            (void)value;
            if (key == "--aeromap" || key == "--aero-policy" || key == "--ride-height-m")
                throw std::runtime_error("Manifest schema1 forbids AeroMap options");
        }
    }
    const auto request = parseOptions(manifest.options);
    if (mapped) {
        const auto& a = *manifest.aeromap;
        const auto& b = *request.aeromap;
        if (a.sha256 != b.sha256 || a.fnv1a64 != b.fnv1a64 || a.schema != b.schema ||
            a.provenance != b.provenance)
            throw std::runtime_error("SourceIdentityMismatch: " + a.path + ": AeroMap SHA256/FNV/schema/provenance mismatch");
    }
    const auto expected = describe(request, manifest.entryPoint);
    if (expected.model != manifest.model || expected.csvSchema != manifest.csvSchema ||
        expected.modelVersion != manifest.modelVersion || expected.stepS != manifest.stepS ||
        expected.manifestSchema != manifest.manifestSchema ||
        expected.integrator != manifest.integrator || expected.seed != manifest.seed ||
        expected.solverThreads != manifest.solverThreads)
        throw std::runtime_error("MixedIdentityContract: frozen options/model/schema/version/step_s/integrator/seed/solver_threads");

    const auto recorded = readCsv(recordedPath);
    const auto& config = request.extendedModel ? request.extended.base : request.config;
    checkReplayBudget(config.durationS, config.stepS, recorded.rows.size(), request.stopAfterSteps);
    common::ScratchDirectory scratch;
    const auto replayPath = scratch.file("recomputed.csv");
    runToCsv(request, replayPath);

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
