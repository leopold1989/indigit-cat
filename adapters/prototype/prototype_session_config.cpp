#include "prototype_session_detail.hpp"
#include "prototype_import.hpp"
#include "vehicle/common/io.hpp"
#include "vehicle/common/sha256.hpp"
#include <stdexcept>
#include <utility>

namespace vehicle::prototype_io {
namespace session_detail {
std::vector<double> readNumbers(const Json& json, std::size_t expected) {
    if (json.kind != Json::Kind::Array || (expected && json.array.size() != expected))
        throw std::invalid_argument(
            "prototype config: numeric array dimension mismatch actual=" +
            std::to_string(json.kind == Json::Kind::Array ? json.array.size() : 0) +
            " expected=" + std::to_string(expected));
    std::vector<double> result;
    result.reserve(json.array.size());
    for (const auto& value : json.array)
        result.push_back(value.real());
    return result;
}

component::Range readRange(const Json& json) {
    const auto values = readNumbers(json, 2);
    return {values[0], values[1]};
}

component::SourceRecord readSource(const Json& json) {
    dynamic_io::keys(json,
                     {"source", "sourceReference", "sourceHash", "applicableIdentity", "sourceVersion",
                      "originalUnits", "siUnits", "conversionReference", "frame", "referencePoint",
                      "quantityDefinition", "extractionDate", "licenseStatus", "uncertainty",
                      "domainReference", "valueRangeSI", "calibration", "fixedConstraint"});
    component::SourceRecord source;
    source.source = component::sourceFromString(json.at("source").str());
    source.sourceReference = json.at("sourceReference").str();
    source.sourceHash = json.at("sourceHash").str();
    source.applicableIdentity = json.at("applicableIdentity").str();
    source.sourceVersion = json.at("sourceVersion").str();
    source.originalUnits = json.at("originalUnits").str();
    source.siUnits = json.at("siUnits").str();
    source.conversionReference = json.at("conversionReference").str();
    source.frame = json.at("frame").str();
    source.referencePoint = json.at("referencePoint").str();
    source.quantityDefinition = json.at("quantityDefinition").str();
    source.extractionDate = json.at("extractionDate").str();
    source.licenseStatus = json.at("licenseStatus").str();
    source.uncertainty = json.at("uncertainty").str();
    source.domainReference = json.at("domainReference").str();
    if (json.at("valueRangeSI").kind != Json::Kind::Array)
        throw std::invalid_argument("prototype config: source ranges must be an array");
    for (const auto& range : json.at("valueRangeSI").array) {
        dynamic_io::keys(range, {"lo", "hi"});
        source.valueRangeSI.push_back(
            {range.at("lo").real(), range.at("hi").real()});
    }
    if (json.at("calibration").kind != Json::Kind::Null)
        throw std::invalid_argument("prototype config: calibration records are not supported by the CLI fixture");
    source.fixedConstraint = json.at("fixedConstraint").str();
    return source;
}

component::SourceRecord derivedSource(component::SourceRecord source, std::string unit,
                                      std::string frame, std::string referencePoint,
                                      std::string domainReference, std::size_t rangeCount) {
    source.originalUnits = source.siUnits = std::move(unit);
    source.frame = std::move(frame);
    source.referencePoint = std::move(referencePoint);
    source.domainReference = std::move(domainReference);
    source.valueRangeSI.assign(rangeCount, {-1e8, 1e8});
    return source;
}
} // namespace session_detail

namespace {
void checkRootKeys(const dynamic_io::Json& config) {
    // battery, thermal, batteryTemperatureK and jointSolver are optional so mechanical-only
    // records keep their original key set. Presence is validated together by attachJoint.
    dynamic_io::keys(config,
                     {"schema", "definitionPath", "definitionSha256", "configurationId", "source",
                      "gravityMps2", "crossPreloadN", "stepS", "endTimeS", "initial", "wheel",
                      "contact", "tire", "domain", "solver", "program", "powertrain"},
                     {"battery", "thermal", "batteryTemperatureK", "jointSolver"});
    if (config.at("schema").str() != app::prototypeSessionSchema)
        throw std::invalid_argument("prototype config: unsupported schema");
}
} // namespace

LoadedSessionConfig loadSessionConfig(const std::filesystem::path& path) {
    LoadedSessionConfig result;
    result.configBytes = common::readFileBounded(path, common::metadataByteLimit);
    result.json = dynamic_io::parse(result.configBytes);
    checkRootKeys(result.json);
    result.definitionPath = common::utf8Path(result.json.at("definitionPath").str());
    if (result.definitionPath.is_relative())
        result.definitionPath = path.parent_path() / result.definitionPath;
    result.definitionBytes =
        common::readFileBounded(result.definitionPath, definitionByteLimit);
    if (common::sha256(result.definitionBytes) != result.json.at("definitionSha256").str())
        throw std::invalid_argument("prototype config: definition SHA-256 does not match the declared bytes");
    return result;
}

app::PrototypeSessionDefinition parseSessionConfig(const dynamic_io::Json& config,
                                                   std::string_view definitionBytes) {
    checkRootKeys(config);
    if (common::sha256(definitionBytes) != config.at("definitionSha256").str())
        throw std::invalid_argument("prototype config: definition SHA-256 does not match the frozen bytes");

    const auto baseSource = session_detail::readSource(config.at("source"));
    auto session = session_detail::mechanicalSession(config, definitionBytes, baseSource);
    session.mechanical.stagePorts = session_detail::powertrainPorts(config, baseSource);
    session_detail::attachJoint(config, session);
    return session;
}
} // namespace vehicle::prototype_io
