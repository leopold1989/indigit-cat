#include "aero_import.hpp"
#include "strict_json.hpp"
#include "vehicle/common/io.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <fstream>
#include <iterator>
#include <map>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace vehicle::aero {
namespace {

constexpr std::string_view bodyFrame = "BODY_X_FORWARD_Y_LEFT_Z_UP";
constexpr std::string_view saeFrame = "SAE_X_FORWARD_Y_RIGHT_Z_DOWN";

[[noreturn]] void reject(const std::string& detail) {
    throw std::invalid_argument("aeromap import: " + detail);
}

std::string trim(std::string s) {
    const auto first = s.find_first_not_of(" \t\r");
    if (first == std::string::npos)
        return {};
    const auto last = s.find_last_not_of(" \t\r");
    return s.substr(first, last - first + 1);
}

double number(const std::string& text, const std::string& what) {
    const std::string t = trim(text);
    std::size_t used = 0;
    double v = 0;
    try {
        v = std::stod(t, &used);
    } catch (const std::exception&) {
        reject("invalid number for " + what + ": '" + t + "'");
    }
    if (used != t.size() || !std::isfinite(v))
        reject("invalid number for " + what + ": '" + t + "'");
    return v;
}

std::vector<double> list(const std::string& text, const std::string& what) {
    std::vector<double> out;
    std::stringstream in(text);
    std::string item;
    while (std::getline(in, item, ','))
        out.push_back(number(item, what));
    return out;
}

Range range(const std::string& text, const std::string& what) {
    const auto v = list(text, what);
    if (v.size() != 2)
        reject(what + " must be 'lo,hi'");
    return {v[0], v[1]};
}

} // namespace

std::uint64_t fnv1a64(std::string_view bytes) {
    std::uint64_t h = 14695981039346656037ull;
    for (unsigned char c : bytes) {
        h ^= c;
        h *= 1099511628211ull;
    }
    return h;
}

AeroMap parseAeroMap(std::string_view text) {
    std::map<std::string, std::string> header;
    std::vector<std::string> rows;
    {
        std::istringstream in{std::string(text)};
        std::string line;
        bool table = false;
        while (std::getline(in, line)) {
            line = trim(line);
            if (line.empty() || line.front() == '#')
                continue;
            if (!table) {
                if (line == "[table]") {
                    table = true;
                    continue;
                }
                const auto eq = line.find('=');
                if (eq == std::string::npos)
                    reject("header line without '=': " + line);
                const auto key = trim(line.substr(0, eq));
                if (!header.emplace(key, trim(line.substr(eq + 1))).second)
                    reject("duplicate header key " + key);
            } else
                rows.push_back(line);
        }
        if (!table)
            reject("missing [table] section");
    }
    const auto need = [&](const char* key) -> const std::string& {
        const auto it = header.find(key);
        if (it == header.end() || it->second.empty())
            reject(std::string("missing required key ") + key);
        return it->second;
    };
    if (need("schema") != "aeromap-1")
        reject("unknown schema " + header["schema"]);
    if (need("units") != requiredUnits)
        reject("units must be exactly '" + std::string(requiredUnits) + "'");
    const std::string frame = need("frame");
    if (frame != bodyFrame && frame != saeFrame)
        reject("unsupported frame " + frame);
    if (need("origin") != "CG")
        reject("moment_reference_point must be expressed from origin=CG");
    if (need("coefficient_definition") != "signed_force_on_vehicle")
        reject("coefficient_definition must be signed_force_on_vehicle");

    AeroMap m;
    m.sourceSchema = need("schema");
    m.sourceFrame = frame;
    m.referenceAreaM2 = number(need("reference_area_m2"), "reference_area_m2");
    m.referenceLengthM = number(need("reference_length_m"), "reference_length_m");
    const auto ref = list(need("moment_reference_point_m"), "moment_reference_point_m");
    if (ref.size() != 3)
        reject("moment_reference_point_m must be 'x,y,z'");
    m.momentReferencePointBodyM = {ref[0], ref[1], ref[2]};
    m.speedAxisMps = list(need("speed_axis_m_s"), "speed_axis_m_s");
    m.betaAxisRad = list(need("beta_axis_rad"), "beta_axis_rad");
    m.rideHeightAxisM = list(need("ride_height_axis_m"), "ride_height_axis_m");
    m.validity.speedMps = range(need("speed_valid_m_s"), "speed_valid_m_s");
    m.validity.betaRad = range(need("beta_valid_rad"), "beta_valid_rad");
    m.validity.rideHeightM = range(need("ride_height_valid_m"), "ride_height_valid_m");
    m.validity.pitchRad = range(need("pitch_valid_rad"), "pitch_valid_rad");
    m.validity.rollRad = range(need("roll_valid_rad"), "roll_valid_rad");
    m.provenance = need("provenance");
    m.sourceReference = need("source_reference");
    m.qualityEvidenceReference = need("quality_evidence_reference");
    if (need("hash_algorithm") != "fnv1a64")
        reject("hash_algorithm must be fnv1a64");

    if (rows.empty() || rows.front() != "speed_m_s,beta_rad,ride_height_m,Cx,Cy,Cz,CMx,CMy,CMz")
        reject("table header must be speed_m_s,beta_rad,ride_height_m,Cx,Cy,Cz,CMx,CMy,CMz");
    const std::size_t ns = m.speedAxisMps.size(), nb = m.betaAxisRad.size(), nh = m.rideHeightAxisM.size();
    if (ns < 2 || nb < 2 || nh < 2)
        reject("each axis needs at least two nodes");
    // Validate against the rows actually supplied before multiplying dimensions
    // or allocating. A tiny incomplete file must not request a huge dense grid.
    const auto supplied = rows.size() - 1;
    if (ns > supplied / nb || ns * nb > supplied / nh || ns * nb * nh != supplied)
        reject("incomplete table grid or excess rows");
    const auto index = [](const std::vector<double>& axis, double x, const char* name) {
        for (std::size_t i = 0; i < axis.size(); ++i)
            if (axis[i] == x)
                return i;
        reject(std::string("table value not on ") + name + " axis");
    };
    m.coefficients.assign(ns * nb * nh, {});
    std::vector<bool> seen(m.coefficients.size(), false);
    for (std::size_t r = 1; r < rows.size(); ++r) {
        const auto v = list(rows[r], "table row");
        if (v.size() != 9)
            reject("table row needs 9 columns");
        const std::size_t cell = (index(m.speedAxisMps, v[0], "speed") * nb +
                                  index(m.betaAxisRad, v[1], "beta")) *
                                     nh +
                                 index(m.rideHeightAxisM, v[2], "ride_height");
        if (seen[cell])
            reject("duplicate table node");
        seen[cell] = true;
        m.coefficients[cell] = {v[3], v[4], v[5], v[6], v[7], v[8]};
    }
    for (bool s : seen)
        if (!s)
            reject("incomplete table grid");

    if (frame == saeFrame) {
        // R = diag(1,-1,-1): proper rotation, so forces, moments and the
        // reference point transform identically; beta_body = -beta_sae.
        for (auto& c : m.coefficients) {
            c.cy = -c.cy;
            c.cz = -c.cz;
            c.cmy = -c.cmy;
            c.cmz = -c.cmz;
        }
        m.momentReferencePointBodyM[1] = -m.momentReferencePointBodyM[1];
        m.momentReferencePointBodyM[2] = -m.momentReferencePointBodyM[2];
        std::vector<double> beta(nb);
        for (std::size_t j = 0; j < nb; ++j)
            beta[j] = -m.betaAxisRad[nb - 1 - j];
        std::vector<Coefficients> reordered(m.coefficients.size());
        for (std::size_t i = 0; i < ns; ++i)
            for (std::size_t j = 0; j < nb; ++j)
                for (std::size_t k = 0; k < nh; ++k)
                    reordered[(i * nb + j) * nh + k] = m.coefficients[(i * nb + (nb - 1 - j)) * nh + k];
        m.betaAxisRad = std::move(beta);
        m.coefficients = std::move(reordered);
        m.validity.betaRad = {-m.validity.betaRad.hi, -m.validity.betaRad.lo};
    }
    validate(m);
    return m;
}

AeroMap importAeroMap(const std::filesystem::path& path) {
    std::string bytes;
    return importAeroMap(path, bytes);
}

AeroMap importAeroMap(const std::filesystem::path& path, std::string& rawBytes) {
    const auto utf8 = path.u8string();
    const std::string name(utf8.begin(), utf8.end());
    const auto bytes = common::readFileBounded(path, common::tableByteLimit);
    AeroMap map;
    try {
        map = parseAeroMap(bytes);
    } catch (const std::invalid_argument& error) {
        throw std::invalid_argument(name + ": " + error.what());
    }
    map.fileHashFnv1a64 = fnv1a64(bytes);
    rawBytes = bytes;
    return map;
}

StageAeroMap parseStageAeromap(std::string_view text) {
    using namespace vehicle::dynamic_io;
    const Json root = parse(text);
    const auto numberAt = [](const Json& object, std::string_view key, const std::string& where) {
        const Json& value = object.at(key);
        if (value.kind != Json::Kind::Number || !std::isfinite(value.real()))
            reject(where + ": finite number required");
        return value.real();
    };
    const auto textAt = [](const Json& object, std::string_view key, const std::string& where) {
        const Json& value = object.at(key);
        if (value.kind != Json::Kind::String)
            reject(where + ": string required");
        return value.text;
    };
    if (root.kind != Json::Kind::Object)
        reject("stage map: JSON object required");
    keys(root, {"schema", "id", "synthetic", "provenance", "sourceType", "geometryId", "configId",
                "coefficientOrder", "reference", "fluid", "domain", "nodes", "cells", "qualityProfile",
                "quality", "mapEligible", "scientificState", "rights", "artifacts", "consumerContract"});
    StageAeroMap map;
    map.sourceSchema = map.schema = textAt(root, "schema", "stage map");
    if (map.schema != "aeromap-component-cell-2")
        reject("stage map: unknown schema " + map.schema);
    map.consumerContract = textAt(root, "consumerContract", "stage map");
    map.provenance = textAt(root, "provenance", "stage map");
    map.sourceType = textAt(root, "sourceType", "stage map");
    map.geometryId = textAt(root, "geometryId", "stage map");
    map.configId = textAt(root, "configId", "stage map");
    map.synthetic = root.at("synthetic").bit();
    map.mapEligible = root.at("mapEligible").bit();
    map.scientificState = textAt(root, "scientificState", "stage map");
    map.sourceFrame = "BODY_X_FORWARD_Y_LEFT_Z_UP";
    const Json& order = root.at("coefficientOrder");
    if (order.kind != Json::Kind::Array || order.array.size() != 6)
        reject("stage map: exact six-entry coefficientOrder required");
    constexpr std::array<std::string_view, 6> expectedOrder{"Cx", "Cy", "Cz", "CMx", "CMy", "CMz"};
    for (std::size_t i = 0; i < 6; ++i)
        if (order.array[i].kind != Json::Kind::String || order.array[i].text != expectedOrder[i])
            reject("stage map: coefficientOrder must be Cx,Cy,Cz,CMx,CMy,CMz");
    const Json& fluid = root.at("fluid");
    for (const char* key : {"rho_kg_m3", "nu_m2_s"}) {
        const Json& value = fluid.at(key);
        if (value.kind != Json::Kind::Number || !(value.real() > 0) || !std::isfinite(value.real()))
            reject("stage map: positive finite fluid properties required");
    }
    const Json& rights = root.at("rights");
    for (const char* key : {"localUse", "redistribute"}) {
        const std::string value = textAt(rights, key, "stage map rights");
        if (value != "allowed" && value != "unknown" && value != "denied")
            reject("stage map: rights values must be allowed|unknown|denied");
    }
    if (root.at("quality").kind != Json::Kind::Object)
        reject("stage map: quality object required");
    const Json& domain = root.at("domain");
    const Json& axes = domain.at("axes");
    constexpr std::array<std::string_view, 6> names{"U", "beta", "h", "theta", "phi", "alpha"};
    constexpr std::array<std::string_view, 6> units{"m/s", "rad", "m", "rad", "rad", "rad"};
    std::size_t expected = 1;
    for (std::size_t axis = 0; axis < 6; ++axis) {
        const std::string key(names[axis]);
        const Json& declared = axes.at(key);
        const std::string mode = textAt(declared, "mode", "axis " + key);
        if (textAt(declared, "unit", "axis " + key) != units[axis])
            reject("stage map: unexpected unit on axis " + key);
        auto& target = map.axes[axis];
        target.active = mode == "active";
        if (!target.active && mode != "fixed")
            reject("stage map: axis " + key + " mode must be fixed|active");
        const Json& values = declared.at("values");
        if (values.kind != Json::Kind::Array || values.array.empty())
            reject("stage map: axis " + key + " needs values");
        for (const auto& value : values.array) {
            if (value.kind != Json::Kind::Number || !std::isfinite(value.real()))
                reject("stage map: axis " + key + " needs finite numbers");
            target.values.push_back(value.real());
        }
        expected *= target.values.size();
    }
    const Json& reference = root.at("reference");
    map.referenceAreaM2 = numberAt(reference, "referenceArea_m2", "stage map reference");
    map.referenceLengthM = numberAt(reference, "referenceLength_m", "stage map reference");
    const Json& point = reference.at("referencePointBodyFromO_m");
    if (point.kind != Json::Kind::Array || point.array.size() != 3)
        reject("stage map: reference point must have three components");
    for (std::size_t i = 0; i < 3; ++i) {
        if (point.array[i].kind != Json::Kind::Number || !std::isfinite(point.array[i].real()))
            reject("stage map: finite reference point required");
        map.momentReferencePointBodyM[i] = point.array[i].real();
    }
    const Json& profile = root.at("qualityProfile");
    map.qualityProfileId = textAt(profile, "profileId", "stage map profile");
    map.qualityStatus = textAt(profile, "status", "stage map profile");
    const Json& nodes = root.at("nodes");
    if (nodes.kind != Json::Kind::Array || nodes.array.size() != expected)
        reject("stage map: node count does not match the declared lattice");
    const Json& cells = root.at("cells");
    if (cells.kind != Json::Kind::Array || cells.array.empty())
        reject("stage map: cells required");
    const Json& artifacts = root.at("artifacts");
    if (artifacts.kind != Json::Kind::Array || artifacts.array.empty())
        reject("stage map: artifacts required");
    const auto collect = [&map](const Json& artifact) {
        const std::string id = artifact.at("id").str();
        const std::string sha = artifact.at("sha256").str();
        if (id.empty() || sha.size() != 64)
            reject("stage map: invalid artifact declaration");
        if (map.artifactSha256.contains(id))
            reject("stage map: duplicate artifact id " + id);
        map.artifactSha256[id] = sha;
    };
    for (const auto& artifact : artifacts.array)
        collect(artifact);
    for (std::size_t index = 0; index < nodes.array.size(); ++index) {
        const Json& node = nodes.array[index];
        const Json& condition = node.at("condition");
        StagePoint pointNode;
        for (std::size_t axis = 0; axis < 6; ++axis)
            pointNode.condition[axis] = numberAt(condition, names[axis], "stage map node condition");
        const Json& coefficients = node.at("coefficients");
        if (coefficients.kind != Json::Kind::Array || coefficients.array.size() != 6)
            reject("stage map: six coefficients required per node");
        std::array<double, 6> values{};
        for (std::size_t i = 0; i < 6; ++i) {
            if (coefficients.array[i].kind != Json::Kind::Number ||
                !std::isfinite(coefficients.array[i].real()))
                reject("stage map: finite coefficients required");
            values[i] = coefficients.array[i].real();
        }
        pointNode.coefficients = {values[0], values[1], values[2], values[3], values[4], values[5]};
        const Json& evidence = node.at("evidence");
        if (textAt(evidence, "schema", "stage map evidence") != "cfd-sixwrench-evidence-1")
            reject("stage map: node evidence must be cfd-sixwrench-evidence-1");
        pointNode.evidenceId = textAt(evidence, "id", "stage map evidence");
        if (evidence.at("synthetic").bit() != map.synthetic)
            reject("stage map: node synthetic flag disagrees with the map");
        const Json& nodeCondition = evidence.at("condition");
        for (std::size_t axis = 0; axis < 6; ++axis)
            if (numberAt(nodeCondition, names[axis], "stage map evidence condition") != pointNode.condition[axis])
                reject("stage map: node condition disagrees with its evidence record");
        const Json& nodeArtifacts = evidence.at("artifacts");
        if (nodeArtifacts.kind != Json::Kind::Array || nodeArtifacts.array.empty())
            reject("stage map: node evidence artifacts required");
        for (const auto& artifact : nodeArtifacts.array)
            collect(artifact);
        map.nodes.push_back(std::move(pointNode));
    }
    validateStage(map);
    return map;
}

StageAeroMap importStageAeromap(const std::filesystem::path& path) {
    std::string bytes;
    return importStageAeromap(path, bytes);
}

StageAeroMap importStageAeromap(const std::filesystem::path& path, std::string& rawBytes) {
    const auto utf8 = path.u8string();
    const std::string name(utf8.begin(), utf8.end());
    const auto bytes = common::readFileBounded(path, common::tableByteLimit);
    StageAeroMap map;
    try {
        map = parseStageAeromap(bytes);
    } catch (const std::invalid_argument& error) {
        throw std::invalid_argument(name + ": " + error.what());
    }
    rawBytes = bytes;
    return map;
}

} // namespace vehicle::aero
