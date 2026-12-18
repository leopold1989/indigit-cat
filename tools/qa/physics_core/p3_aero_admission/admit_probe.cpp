#include "independent_reference.hpp"

#include "vehicle/aero.hpp"
#include "vehicle/common/sha256.hpp"
#include "vehicle/extended.hpp"
#include "vehicle/prototype_aero.hpp"

#include <algorithm>
#include <cctype>
#include <charconv>
#include <clocale>
#include <cmath>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iterator>
#include <limits>
#include <map>
#include <optional>
#include <stdexcept>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace {
namespace proto = vehicle::prototype;

struct Input {
    double n(const std::string& key) const {
        const auto found = num.find(key);
        if (found == num.end())
            throw std::runtime_error("missing number " + key);
        return found->second;
    }
    const std::string& s(const std::string& key) const {
        const auto found = str.find(key);
        if (found == str.end())
            throw std::runtime_error("missing string " + key);
        return found->second;
    }
    std::map<std::string, double> num;
    std::map<std::string, std::string> str;
};

struct ErrorPoint {
    std::string name;
    double absolute = 0;
    double normalized = 0;
    bool finite = false;
};

struct Trial {
    std::string id;
    std::string family;
    std::string consumption;
    bool threw = false;
    std::string exception_type;
    std::string code_name;
    std::string path;
    std::string reason;
    bool emitted = false;
    bool have_flags = false;
    bool grid_qualified = false;
    bool iteration_established = false;
    bool scientific_validated = false;
    bool real_map_eligible = false;
    std::string admission;
    bool have_admitted = false;
    double admitted_cx = 0, admitted_cy = 0, admitted_cz = 0;
    double admitted_cmx = 0, admitted_cmy = 0, admitted_cmz = 0;
    independent::Vec3 force, moment, moment_sprung, moment_total, point, slip;
    double body_power = 0, air_power = 0, wind_power = 0, slip_power = 0;
    int force_applications = 0;
    int moment_applications = 0;
    std::string moment_reference;
    bool have_primary = false;
    bool primary_ok = false;
    double primary_worst = 0;
    bool primary_worst_finite = true;
    std::string primary_worst_name;
    std::vector<ErrorPoint> errors;
    bool have_equals_scale = false;
    bool equals_scale = false;
    bool have_equals_relative = false;
    bool equals_relative = false;
    bool have_equals_direct = false;
    bool equals_direct = false;
    bool have_equals_coefficient = false;
    bool equals_coefficient = false;
    bool have_force_ratio = false;
    double force_ratio = 0;
    bool have_implied_fx = false;
    double implied_fx = 0;
    bool have_warnings = false;
    unsigned warnings = 0;
    std::string warning_names;
    bool have_seal = false;
    std::size_t byte_count = 0;
    std::string declared_hash;
    std::string actual_hash;
    bool have_bytes_match = false;
    bool bytes_match_canonical = false;
    bool repeated_histories = false;
    std::string injected;
    bool validate_threw = false;
    std::string hypothesis;
};

struct Check {
    std::string id;
    std::string group;
    std::string status;
    std::string conclusion;
    std::string detail;
};

struct Report {
    std::vector<Trial> trials;
    std::vector<Check> checks;
    std::vector<std::string> execution_failures;
    std::vector<std::pair<std::string, std::string>> hashes;
    bool reference_table_ok = false;
    std::string reference_worst_name;
    double reference_worst = 0;
    bool reference_worst_finite = true;
    double relative_speed = 0;
    double query_speed = 0;
    double domain_hi = 0;
    double scale_speed = 0;
    double alternate_scale = 0;
    bool have_independent_force_ratio = false;
    double independent_force_ratio = 0;
    bool execution_ok = false;
};

const char* finiteClass(double value) {
    if (std::isfinite(value))
        return "finite";
    if (std::isnan(value))
        return "not_a_number";
    return value > 0 ? "positive_overflow" : "negative_overflow";
}

std::string sanitize(std::string text) {
    std::string lower = text;
    for (char& ch : lower)
        ch = static_cast<char>(std::tolower(static_cast<unsigned char>(ch)));
    if (lower.find("nan") != std::string::npos || lower.find("inf") != std::string::npos)
        return "omitted_nonstandard_token";
    return text;
}

const char* codeName(proto::AeroErrorCode code) {
    switch (code) {
    case proto::AeroErrorCode::MissingData:
        return "MissingData";
    case proto::AeroErrorCode::MissingWrench:
        return "MissingWrench";
    case proto::AeroErrorCode::IterationNotEstablished:
        return "IterationNotEstablished";
    case proto::AeroErrorCode::GridUnqualified:
        return "GridUnqualified";
    case proto::AeroErrorCode::QualityProfileUnapproved:
        return "QualityProfileUnapproved";
    case proto::AeroErrorCode::InvalidFrame:
        return "InvalidFrame";
    case proto::AeroErrorCode::InvalidHash:
        return "InvalidHash";
    case proto::AeroErrorCode::OutsideDomain:
        return "OutsideDomain";
    case proto::AeroErrorCode::UnsupportedAttitude:
        return "UnsupportedAttitude";
    case proto::AeroErrorCode::DuplicateApplication:
        return "DuplicateApplication";
    }
    return "unknown";
}

class Json {
  public:
    void obj() {
        sep();
        out.push_back('{');
        first.push_back(1);
    }
    void endObj() {
        first.pop_back();
        out.push_back('}');
    }
    void arr() {
        sep();
        out.push_back('[');
        first.push_back(1);
    }
    void endArr() {
        first.pop_back();
        out.push_back(']');
    }
    void key(std::string_view text) {
        sep();
        quote(text);
        out.push_back(':');
        suppress = true;
    }
    void string(std::string_view text) {
        sep();
        quote(text);
    }
    void boolean(bool value) {
        sep();
        out += value ? "true" : "false";
    }
    void null() {
        sep();
        out += "null";
    }
    void number(double value) {
        sep();
        if (!std::isfinite(value))
            throw std::runtime_error("refusing a non-finite JSON number");
        char buffer[64];
        const int count = std::snprintf(buffer, sizeof buffer, "%.17g", value);
        if (count <= 0 || static_cast<std::size_t>(count) >= sizeof buffer)
            throw std::runtime_error("number format failed");
        const std::string token(buffer);
        if (token.find("nan") != std::string::npos || token.find("inf") != std::string::npos ||
            token.find("NAN") != std::string::npos || token.find("INF") != std::string::npos)
            throw std::runtime_error("number format was nonstandard");
        out += token;
    }
    void quantity(double value) {
        obj();
        key("class");
        string(finiteClass(value));
        if (std::isfinite(value)) {
            key("value");
            number(value);
        }
        endObj();
    }
    const std::string& text() const { return out; }

  private:
    std::string out;
    std::vector<char> first{1};
    bool suppress = false;
    void sep() {
        if (suppress) {
            suppress = false;
            return;
        }
        if (first.empty())
            return;
        if (first.back()) {
            first.back() = 0;
            return;
        }
        out.push_back(',');
    }
    void quote(std::string_view text) {
        out.push_back('"');
        for (unsigned char ch : text) {
            if (ch == '"' || ch == '\\') {
                out.push_back('\\');
                out.push_back(static_cast<char>(ch));
            } else if (ch < 0x20) {
                char buffer[8];
                std::snprintf(buffer, sizeof buffer, "\\u%04x", ch);
                out += buffer;
            } else {
                out.push_back(static_cast<char>(ch));
            }
        }
        out.push_back('"');
    }
};

std::string readFile(const std::filesystem::path& path) {
    std::ifstream in(path, std::ios::binary);
    if (!in)
        throw std::runtime_error("cannot read " + path.string());
    return {std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>()};
}

Input parseInput(const std::string& text) {
    std::size_t i = 0;
    auto peek = [&]() {
        if (i >= text.size())
            throw std::runtime_error("unexpected end of input");
        return text[i];
    };
    auto get = [&]() {
        const char ch = peek();
        ++i;
        return ch;
    };
    auto skip = [&]() {
        while (i < text.size() && std::isspace(static_cast<unsigned char>(text[i])))
            ++i;
    };
    auto expect = [&](char ch) {
        if (get() != ch)
            throw std::runtime_error(std::string("expected '") + ch + "'");
    };
    auto parseString = [&]() {
        expect('"');
        std::string value;
        while (true) {
            const char ch = get();
            if (ch == '"')
                break;
            if (ch == '\\')
                throw std::runtime_error("input escapes are not accepted");
            value.push_back(ch);
        }
        return value;
    };
    auto parseNumber = [&]() {
        const char* begin = text.data() + i;
        double value = 0;
        const auto result = std::from_chars(begin, text.data() + text.size(), value);
        if (result.ec != std::errc{})
            throw std::runtime_error("bad input number");
        i = static_cast<std::size_t>(result.ptr - text.data());
        return value;
    };
    Input input;
    skip();
    expect('{');
    skip();
    if (peek() != '}') {
        while (true) {
            skip();
            const std::string key = parseString();
            skip();
            expect(':');
            skip();
            if (peek() == '"')
                input.str.emplace(key, parseString());
            else
                input.num.emplace(key, parseNumber());
            skip();
            if (peek() == ',') {
                get();
                continue;
            }
            if (peek() == '}')
                break;
            throw std::runtime_error("expected comma or object end");
        }
    }
    expect('}');
    skip();
    if (i != text.size())
        throw std::runtime_error("trailing input");
    return input;
}

bool nearSample(double actual, double expected) {
    return std::abs(actual - expected) <= 1e-15 * std::max(1.0, std::abs(expected));
}

independent::Pose poseFrom(const Input& input) {
    independent::Pose pose;
    const double rotation[9] = {input.n("r00"), input.n("r01"), input.n("r02"), input.n("r10"), input.n("r11"),
                                input.n("r12"), input.n("r20"), input.n("r21"), input.n("r22")};
    for (int i = 0; i < 9; ++i)
        pose.rotation[i] = rotation[i];
    pose.origin = {input.n("origin_x_m"), input.n("origin_y_m"), input.n("origin_z_m")};
    pose.sourcePoint = {input.n("source_point_x_m"), input.n("source_point_y_m"), input.n("source_point_z_m")};
    pose.sprungCg = {input.n("sprung_cg_x_m"), input.n("sprung_cg_y_m"), input.n("sprung_cg_z_m")};
    pose.totalCg = {input.n("total_cg_x_m"), input.n("total_cg_y_m"), input.n("total_cg_z_m")};
    pose.velocityQ = {input.n("velocity_q_x_m_s"), input.n("velocity_q_y_m_s"), input.n("velocity_q_z_m_s")};
    pose.angular = {input.n("omega_x_rad_s"), input.n("omega_y_rad_s"), input.n("omega_z_rad_s")};
    pose.velocityG = {input.n("velocity_g_x_m_s"), input.n("velocity_g_y_m_s"), input.n("velocity_g_z_m_s")};
    pose.wind = {input.n("wind_x_m_s"), input.n("wind_y_m_s"), input.n("wind_z_m_s")};
    return pose;
}

independent::Scales scalesFrom(double rho, double speed, double cx, double cy, double cz, double cmx, double cmy, double cmz,
                               double area, double length) {
    independent::Scales scales;
    scales.rho = rho;
    scales.speed = speed;
    scales.area = area;
    scales.length = length;
    scales.cx = cx;
    scales.cy = cy;
    scales.cz = cz;
    scales.cmx = cmx;
    scales.cmy = cmy;
    scales.cmz = cmz;
    return scales;
}

independent::Scales normalScales(const Input& input, double rho, double speed) {
    return scalesFrom(rho, speed, input.n("cx"), input.n("cy"), input.n("cz"), input.n("cmx"), input.n("cmy"), input.n("cmz"),
                      input.n("area_m2"), input.n("length_m"));
}

void checkInput(const Input& input) {
    if (input.s("label") != "assumed" || input.s("quality_profile") != "fixture_only")
        throw std::runtime_error("probe accepts only assumed fixture_only inputs");
    if (input.s("scientific_validation") != "unvalidated")
        throw std::runtime_error("scientific_validation must stay unvalidated");
    if (input.s("real_grid_evidence") != "not_an_input" || input.s("cfd") != "not_run")
        throw std::runtime_error("real grid evidence and CFD are not inputs of this probe");
    if (input.n("history_length") != 2000.0)
        throw std::runtime_error("history_length must be 2000");
    const char* exact[] = {"scale_speed_m_s", "query_speed_m_s", "domain_speed_hi_m_s", "alternate_scale_speed_m_s",
                           "direct_force_x_n", "cx", "area_m2", "length_m"};
    const double values[] = {20, 20, 20, 40, 125, -0.5, 2, 2};
    for (std::size_t i = 0; i < 8; ++i)
        if (!nearSample(input.n(exact[i]), values[i]))
            throw std::runtime_error(std::string(exact[i]) + " left the prescribed sample");
    if (!nearSample(input.n("rho_kg_m3"), 1.2))
        throw std::runtime_error("density left the prescribed sample");
    if (input.n("direct_force_y_n") != 0 || input.n("direct_force_z_n") != 0)
        throw std::runtime_error("direct force is not (+125, 0, 0) N");
    if (input.n("r00") != 1 || input.n("r11") != -1 || input.n("r22") != -1)
        throw std::runtime_error("source frame is not the prescribed SAE rotation");
    const double relative = independent::relativeSpeed(poseFrom(input));
    if (!(std::abs(relative - 20.0) <= 1e-12))
        throw std::runtime_error("relative flow is not 20 m/s");
}

struct Cmp {
    bool ok = true;
    double worst = 0;
    bool have = false;
    bool worst_finite = true;
    std::string worst_name;
    std::vector<ErrorPoint> errors;
    void add(const char* name, double actual, double expected) {
        const bool finite = std::isfinite(actual) && std::isfinite(expected);
        const double scale = std::max(1.0, std::abs(expected));
        const double absolute = finite ? std::abs(actual - expected) : 0;
        const double normalized = finite ? absolute / scale : 0;
        if (!finite || normalized > 1e-10)
            ok = false;
        errors.push_back({name, absolute, normalized, finite});
        const double rank = finite ? normalized : 1;
        if (!have || rank >= worst) {
            have = true;
            worst = finite ? normalized : 0;
            worst_finite = finite;
            worst_name = name;
        }
    }
};

void addWrench(Cmp& cmp, const Trial& trial, const independent::WrenchIndependent& wrench) {
    cmp.add("point.x", trial.point.x, wrench.pointB.x);
    cmp.add("point.y", trial.point.y, wrench.pointB.y);
    cmp.add("point.z", trial.point.z, wrench.pointB.z);
    cmp.add("force.x", trial.force.x, wrench.forceBody.x);
    cmp.add("force.y", trial.force.y, wrench.forceBody.y);
    cmp.add("force.z", trial.force.z, wrench.forceBody.z);
    cmp.add("momentQ.x", trial.moment.x, wrench.momentQ.x);
    cmp.add("momentQ.y", trial.moment.y, wrench.momentQ.y);
    cmp.add("momentQ.z", trial.moment.z, wrench.momentQ.z);
    cmp.add("momentS.x", trial.moment_sprung.x, wrench.momentSprung.x);
    cmp.add("momentS.y", trial.moment_sprung.y, wrench.momentSprung.y);
    cmp.add("momentS.z", trial.moment_sprung.z, wrench.momentSprung.z);
    cmp.add("momentG.x", trial.moment_total.x, wrench.momentTotal.x);
    cmp.add("momentG.y", trial.moment_total.y, wrench.momentTotal.y);
    cmp.add("momentG.z", trial.moment_total.z, wrench.momentTotal.z);
    cmp.add("slip.x", trial.slip.x, wrench.slip.x);
    cmp.add("slip.y", trial.slip.y, wrench.slip.y);
    cmp.add("slip.z", trial.slip.z, wrench.slip.z);
    cmp.add("P_body", trial.body_power, wrench.bodyPowerW);
    cmp.add("P_air", trial.air_power, wrench.airReferencePowerW);
    cmp.add("P_wind", trial.wind_power, wrench.windTranslationPowerW);
    cmp.add("P_slip", trial.slip_power, wrench.slipPowerW);
}

void storeCmp(Trial& trial, const Cmp& cmp) {
    trial.have_primary = true;
    trial.primary_ok = cmp.ok && trial.emitted;
    trial.primary_worst = cmp.worst;
    trial.primary_worst_finite = cmp.worst_finite;
    trial.primary_worst_name = cmp.worst_name;
    trial.errors = cmp.errors;
}

bool sameWrench(const Trial& trial, const independent::WrenchIndependent& wrench) {
    if (!trial.emitted)
        return false;
    Cmp cmp;
    addWrench(cmp, trial, wrench);
    return cmp.ok;
}

struct Attempt {
    bool threw = false;
    bool aero = false;
    proto::AeroErrorCode code = proto::AeroErrorCode::MissingData;
    std::string type;
    std::string path;
    std::string reason;
};

struct Admitted {
    Attempt attempt;
    std::optional<proto::AeroEvaluation> value;
};

Admitted admit(const proto::AeroDefinition& definition) {
    Admitted out;
    try {
        out.value = proto::admitPrototypeAero(definition);
        out.attempt.type = "returned";
    } catch (const proto::AeroError& error) {
        out.attempt.threw = true;
        out.attempt.aero = true;
        out.attempt.code = error.code();
        out.attempt.type = "AeroError";
        out.attempt.path = error.path();
        out.attempt.reason = error.reason();
    } catch (const std::exception& error) {
        out.attempt.threw = true;
        out.attempt.type = "std::exception";
        out.attempt.reason = error.what();
    }
    return out;
}

void applyAttempt(Trial& trial, const Admitted& admitted) {
    trial.threw = admitted.attempt.threw;
    trial.exception_type = admitted.attempt.type;
    trial.path = sanitize(admitted.attempt.path);
    trial.reason = sanitize(admitted.attempt.reason);
    if (admitted.attempt.aero)
        trial.code_name = codeName(admitted.attempt.code);
    if (!admitted.value)
        return;
    const auto& evaluation = *admitted.value;
    trial.emitted = true;
    trial.have_flags = true;
    trial.grid_qualified = evaluation.gridQualified;
    trial.iteration_established = evaluation.iterationEstablished;
    trial.scientific_validated = evaluation.scientificValidated;
    trial.real_map_eligible = evaluation.realMapEligible;
    trial.admission = sanitize(evaluation.admission);
    trial.have_admitted = true;
    trial.admitted_cx = evaluation.admittedSourceCoefficients.cx;
    trial.admitted_cy = evaluation.admittedSourceCoefficients.cy;
    trial.admitted_cz = evaluation.admittedSourceCoefficients.cz;
    trial.admitted_cmx = evaluation.admittedSourceCoefficients.cmx;
    trial.admitted_cmy = evaluation.admittedSourceCoefficients.cmy;
    trial.admitted_cmz = evaluation.admittedSourceCoefficients.cmz;
    trial.force = {evaluation.forceB.x, evaluation.forceB.y, evaluation.forceB.z};
    trial.moment = {evaluation.consumedMomentB.x, evaluation.consumedMomentB.y, evaluation.consumedMomentB.z};
    trial.moment_sprung = {evaluation.reportedMomentAtSprungCgB.x, evaluation.reportedMomentAtSprungCgB.y,
                           evaluation.reportedMomentAtSprungCgB.z};
    trial.moment_total = {evaluation.reportedMomentAtTotalCgB.x, evaluation.reportedMomentAtTotalCgB.y,
                          evaluation.reportedMomentAtTotalCgB.z};
    trial.point = {evaluation.pointB.x, evaluation.pointB.y, evaluation.pointB.z};
    trial.slip = {evaluation.totalCgSlipB.x, evaluation.totalCgSlipB.y, evaluation.totalCgSlipB.z};
    trial.body_power = evaluation.bodyPowerW;
    trial.air_power = evaluation.airReferencePowerW;
    trial.wind_power = evaluation.windTranslationPowerW;
    trial.slip_power = evaluation.totalCgSlipPowerW;
    trial.force_applications = evaluation.forceApplications;
    trial.moment_applications = evaluation.momentApplications;
    trial.moment_reference = sanitize(evaluation.momentReference);
}

void seal(proto::AeroDefinition& definition) {
    definition.bytes = proto::canonicalAeroBytes(definition);
    definition.declaredHash = vehicle::common::sha256(definition.bytes);
}

void noteSeal(Trial& trial, const proto::AeroDefinition& definition) {
    trial.have_seal = true;
    trial.byte_count = definition.bytes.size();
    trial.declared_hash = definition.declaredHash;
}

proto::AeroCoefficients coefficients(double cx, double cy, double cz, double cmx, double cmy, double cmz) {
    proto::AeroCoefficients value;
    value.cx = cx;
    value.cy = cy;
    value.cz = cz;
    value.cmx = cmx;
    value.cmy = cmy;
    value.cmz = cmz;
    return value;
}

proto::AeroDefinition baseDefinition(const Input& input) {
    proto::AeroDefinition definition;
    definition.provenance = vehicle::component::Source::Assumed;
    definition.qualityProfile = "fixture_only";
    definition.realPackage = false;
    definition.sourceToBody = {input.n("r00"), input.n("r01"), input.n("r02"), input.n("r10"), input.n("r11"),
                               input.n("r12"), input.n("r20"), input.n("r21"), input.n("r22")};
    definition.originOffsetB = {input.n("origin_x_m"), input.n("origin_y_m"), input.n("origin_z_m")};
    definition.sourcePoint = {input.n("source_point_x_m"), input.n("source_point_y_m"), input.n("source_point_z_m")};
    definition.sourceCoefficients = coefficients(input.n("cx"), input.n("cy"), input.n("cz"), input.n("cmx"), input.n("cmy"),
                                                 input.n("cmz"));
    definition.densityKgM3 = input.n("rho_kg_m3");
    definition.speedMps = input.n("scale_speed_m_s");
    definition.areaM2 = input.n("area_m2");
    definition.lengthM = input.n("length_m");
    definition.domain.speedLo = input.n("domain_speed_lo_m_s");
    definition.domain.speedHi = input.n("domain_speed_hi_m_s");
    definition.domain.betaLo = input.n("domain_beta_lo_rad");
    definition.domain.betaHi = input.n("domain_beta_hi_rad");
    definition.domain.heightLo = input.n("domain_height_lo_m");
    definition.domain.heightHi = input.n("domain_height_hi_m");
    definition.motion.sprungCgB = {input.n("sprung_cg_x_m"), input.n("sprung_cg_y_m"), input.n("sprung_cg_z_m")};
    definition.motion.totalCgB = {input.n("total_cg_x_m"), input.n("total_cg_y_m"), input.n("total_cg_z_m")};
    definition.motion.velocityAtQB = {input.n("velocity_q_x_m_s"), input.n("velocity_q_y_m_s"), input.n("velocity_q_z_m_s")};
    definition.motion.angularVelocityB = {input.n("omega_x_rad_s"), input.n("omega_y_rad_s"), input.n("omega_z_rad_s")};
    definition.motion.totalCgVelocityB = {input.n("velocity_g_x_m_s"), input.n("velocity_g_y_m_s"), input.n("velocity_g_z_m_s")};
    definition.motion.uniformWindB = {input.n("wind_x_m_s"), input.n("wind_y_m_s"), input.n("wind_z_m_s")};
    definition.motion.uniformWind = true;
    definition.querySpeedMps = input.n("query_speed_m_s");
    definition.kind = proto::AeroRequestKind::PrescribedFixture;
    return definition;
}

proto::GridHistory historyOf(const Input& input, proto::AeroCoefficients value, bool drift) {
    proto::GridHistory grid;
    grid.geometryHash = input.s("geometry_hash");
    grid.configHash = input.s("config_hash");
    grid.referencePoint = {input.n("source_point_x_m"), input.n("source_point_y_m"), input.n("source_point_z_m")};
    grid.areaM2 = input.n("area_m2");
    grid.lengthM = input.n("length_m");
    grid.densityKgM3 = input.n("rho_kg_m3");
    const double residual = input.n("synthetic_residual");
    grid.records.resize(2000);
    for (int i = 0; i < 2000; ++i) {
        auto sample = value;
        if (drift && i >= 1000)
            sample.cx = value.cx + input.n("drift_cx");
        auto& record = grid.records[static_cast<std::size_t>(i)];
        record.coefficient = sample;
        record.initialResidual = {residual, residual, residual, residual, residual, residual};
        record.massImbalanceRatio = 0;
    }
    return grid;
}

proto::AeroDefinition gridDefinition(const Input& input, proto::AeroCoefficients coarse, proto::AeroCoefficients mid,
                                     proto::AeroCoefficients fine, bool drift) {
    auto definition = baseDefinition(input);
    definition.kind = proto::AeroRequestKind::GridQualifiedFixture;
    definition.sourceCoefficients = {};
    definition.grids = {historyOf(input, coarse, drift), historyOf(input, mid, drift), historyOf(input, fine, drift)};
    return definition;
}

proto::AeroCoefficients prescribedCoefficients(const Input& input) {
    return coefficients(input.n("cx"), input.n("cy"), input.n("cz"), input.n("cmx"), input.n("cmy"), input.n("cmz"));
}

proto::AeroCoefficients fineCoefficients(const Input& input) {
    return coefficients(input.n("fine_cx"), input.n("fine_cy"), input.n("fine_cz"), input.n("fine_cmx"), input.n("fine_cmy"),
                        input.n("fine_cmz"));
}

proto::AeroCoefficients midCoefficients(const Input& input) {
    auto value = fineCoefficients(input);
    value.cx = input.n("mid_cx");
    value.cmx = input.n("mid_cmx");
    return value;
}

proto::AeroCoefficients coarseCoefficients(const Input& input) {
    auto value = fineCoefficients(input);
    value.cx = input.n("coarse_cx");
    value.cmx = input.n("coarse_cmx");
    return value;
}

std::string boundaryOf(const Trial& trial) {
    if (trial.threw && trial.path == "scale")
        return "rejected by the scale predicate (value > 0) before a wrench is formed";
    if (trial.threw && trial.path == "directForce")
        return "rejected by the direct-wrench finite gate before publication";
    if (trial.threw && trial.path == "coefficient")
        return "rejected by the component-presence gate before a wrench is formed";
    if (trial.threw && trial.path == "declaredHash")
        return "rejected by the fixture digest gate before a wrench is formed";
    if (trial.threw)
        return "rejected at " + trial.path + " before a wrench is published";
    if (!trial.emitted)
        return "no wrench published";
    const bool forceFinite = std::isfinite(trial.force.x) && std::isfinite(trial.force.y) && std::isfinite(trial.force.z);
    const bool momentFinite = std::isfinite(trial.moment.x) && std::isfinite(trial.moment.y) && std::isfinite(trial.moment.z);
    const bool powerFinite = std::isfinite(trial.body_power);
    if (forceFinite && momentFinite && powerFinite)
        return "wrench published and finite";
    if (forceFinite && !momentFinite)
        return "wrench published with a finite force and a non-finite consumed moment; no product gate";
    if (!forceFinite && momentFinite)
        return "wrench published with a non-finite force and a finite consumed moment; no finite-output gate";
    return "wrench published with a non-finite component; no finite-output gate on the coefficient product";
}

void requireExecution(Report& report, bool ok, const std::string& name) {
    if (!ok)
        report.execution_failures.push_back(name);
}

const Trial* findTrial(const Report& report, const std::string& id) {
    for (const auto& trial : report.trials)
        if (trial.id == id)
            return &trial;
    return nullptr;
}

bool rejected(const Trial* trial, const char* code) {
    return trial && trial->threw && !trial->emitted && trial->code_name == code;
}

std::string fmt(double value) {
    if (!std::isfinite(value))
        return finiteClass(value);
    char buffer[64];
    std::snprintf(buffer, sizeof buffer, "%.17g", value);
    return buffer;
}

void tableCheck(Report& report, const independent::WrenchIndependent& wrench) {
    Cmp table;
    table.add("point.x", wrench.pointB.x, 0.5);
    table.add("point.y", wrench.pointB.y, -0.2);
    table.add("point.z", wrench.pointB.z, 0.8);
    table.add("force.x", wrench.forceBody.x, -240);
    table.add("force.y", wrench.forceBody.y, -48);
    table.add("force.z", wrench.forceBody.z, -96);
    table.add("momentQ.x", wrench.momentQ.x, 19.2);
    table.add("momentQ.y", wrench.momentQ.y, 28.8);
    table.add("momentQ.z", wrench.momentQ.z, -38.4);
    table.add("momentS.x", wrench.momentSprung.x, 52.8);
    table.add("momentS.y", wrench.momentSprung.y, 4.8);
    table.add("momentS.z", wrench.momentSprung.z, -110.4);
    table.add("momentG.x", wrench.momentTotal.x, 48);
    table.add("momentG.y", wrench.momentTotal.y, 19.2);
    table.add("momentG.z", wrench.momentTotal.z, -105.6);
    table.add("slip.x", wrench.slip.x, 0);
    table.add("slip.y", wrench.slip.y, 0);
    table.add("slip.z", wrench.slip.z, 0.012);
    table.add("P_body", wrench.bodyPowerW, -790.08);
    table.add("P_air", wrench.airReferencePowerW, -4801.536);
    table.add("P_wind", wrench.windTranslationPowerW, 4011.456);
    table.add("P_slip", wrench.slipPowerW, -1.152);
    report.reference_table_ok = table.ok;
    report.reference_worst = table.worst;
    report.reference_worst_finite = table.worst_finite;
    report.reference_worst_name = table.worst_name;
    requireExecution(report, table.ok, "independent_reference_disagrees_with_DES-036_section_8_1_table");
}

Trial makeAdmitted(const std::string& id, const std::string& family, proto::AeroDefinition definition, bool doSeal) {
    Trial trial;
    trial.id = id;
    trial.family = family;
    if (doSeal)
        seal(definition);
    noteSeal(trial, definition);
    applyAttempt(trial, admit(definition));
    trial.consumption = boundaryOf(trial);
    return trial;
}

void injectCoefficient(proto::AeroDefinition& definition, int which, double value) {
    double* fields[] = {&definition.sourceCoefficients.cx, &definition.sourceCoefficients.cy, &definition.sourceCoefficients.cz,
                        &definition.sourceCoefficients.cmx, &definition.sourceCoefficients.cmy, &definition.sourceCoefficients.cmz};
    *fields[which] = value;
}

void injectScale(proto::AeroDefinition& definition, int which, double value) {
    double* fields[] = {&definition.densityKgM3, &definition.speedMps, &definition.areaM2, &definition.lengthM};
    *fields[which] = value;
}

std::string warningNames(unsigned warnings) {
    std::string names;
    auto add = [&](unsigned bit, const char* name) {
        if ((warnings & bit) == 0)
            return;
        if (!names.empty())
            names.push_back('+');
        names += name;
    };
    add(vehicle::aero::SpeedClamped, "SpeedClamped");
    add(vehicle::aero::BetaClamped, "BetaClamped");
    add(vehicle::aero::RideHeightClamped, "RideHeightClamped");
    add(vehicle::aero::AttitudeOutsideValidity, "AttitudeOutsideValidity");
    add(vehicle::aero::FixedAxisMismatch, "FixedAxisMismatch");
    if (names.empty())
        names = "none";
    return names;
}

vehicle::aero::AeroMap planarMap(const Input& input, double speedHi, double cx0, double cx1, double cy, double cz, double cmx,
                                 double cmy, double cmz) {
    vehicle::aero::AeroMap map;
    map.speedAxisMps = {input.n("clamp_axis_lo_m_s"), input.n("clamp_axis_hi_m_s")};
    map.betaAxisRad = {input.n("planar_beta_lo_rad"), input.n("planar_beta_hi_rad")};
    map.rideHeightAxisM = {input.n("planar_height_lo_m"), input.n("planar_height_hi_m")};
    map.referenceAreaM2 = input.n("area_m2");
    map.referenceLengthM = input.n("planar_length_m");
    map.momentReferencePointBodyM = {input.n("planar_ref_x_m"), input.n("planar_ref_y_m"), input.n("planar_ref_z_m")};
    map.validity.speedMps = {input.n("clamp_axis_lo_m_s"), speedHi};
    map.validity.betaRad = {map.betaAxisRad.front(), map.betaAxisRad.back()};
    map.validity.rideHeightM = {map.rideHeightAxisM.front(), map.rideHeightAxisM.back()};
    map.validity.pitchRad = {0, 0};
    map.validity.rollRad = {0, 0};
    map.provenance = "assumed";
    map.sourceReference = "synthetic planar fixture, not CFD";
    map.qualityEvidenceReference = "none";
    map.sourceFrame = "BODY";
    map.sourceSchema = "aeromap-1";
    map.coefficients.resize(8);
    for (int speed = 0; speed < 2; ++speed)
        for (int beta = 0; beta < 2; ++beta)
            for (int height = 0; height < 2; ++height) {
                auto& node = map.coefficients[static_cast<std::size_t>((speed * 2 + beta) * 2 + height)];
                node.cx = speed ? cx1 : cx0;
                node.cy = cy;
                node.cz = cz;
                node.cmx = cmx;
                node.cmy = cmy;
                node.cmz = cmz;
            }
    return map;
}

bool planarComponentsMatch(const vehicle::aero::BodyWrench& actual, const independent::PlanarWrench& expected) {
    Cmp cmp;
    cmp.add("force.x", actual.forceN[0], expected.force.x);
    cmp.add("force.y", actual.forceN[1], expected.force.y);
    cmp.add("force.z", actual.forceN[2], expected.force.z);
    cmp.add("moment.x", actual.momentAtCgNm[0], expected.momentAtCg.x);
    cmp.add("moment.y", actual.momentAtCgNm[1], expected.momentAtCg.y);
    cmp.add("moment.z", actual.momentAtCgNm[2], expected.momentAtCg.z);
    return cmp.ok;
}

Trial runPlanar(const std::string& id, const Input& input, vehicle::aero::AeroMap map, vehicle::aero::LookupPolicy policy,
                double vx, bool evaluateToo) {
    Trial trial;
    trial.id = id;
    trial.family = "planar_entry";
    vehicle::MappedAeroConfig config;
    config.map = std::move(map);
    config.policy = policy;
    config.rideHeightM = input.n("planar_ride_height_m");
    try {
        vehicle::validateMappedAero(config);
    } catch (const std::invalid_argument& error) {
        trial.validate_threw = true;
        trial.threw = true;
        trial.exception_type = "std::invalid_argument";
        trial.reason = sanitize(error.what());
        trial.consumption = "planar entry rejected the map before evaluation";
        return trial;
    } catch (const std::exception& error) {
        trial.validate_threw = true;
        trial.threw = true;
        trial.exception_type = "std::exception";
        trial.reason = sanitize(error.what());
        trial.consumption = "planar entry rejected the map before evaluation";
        return trial;
    }
    if (!evaluateToo) {
        trial.emitted = true;
        trial.consumption = "planar validation accepted the map; evaluation was not requested";
        return trial;
    }
    try {
        const auto sample = vehicle::evaluateMappedAero(config, vx, vehicle::AeroKinematics{}, 0, 0, input.n("rho_kg_m3"));
        trial.emitted = true;
        trial.have_flags = true;
        trial.force = {sample.wrench.forceN[0], sample.wrench.forceN[1], sample.wrench.forceN[2]};
        trial.moment = {sample.wrench.momentAtCgNm[0], sample.wrench.momentAtCgNm[1], sample.wrench.momentAtCgNm[2]};
        trial.have_warnings = true;
        trial.warnings = sample.warnings;
        trial.warning_names = warningNames(sample.warnings);
        trial.have_implied_fx = std::isfinite(sample.speedMps);
        trial.implied_fx = sample.speedMps;
        trial.scientific_validated = false;
        trial.consumption = sample.warnings ? "planar evaluation published a wrench and raised a warning" : "planar evaluation published a wrench with no warning";
    } catch (const std::domain_error& error) {
        trial.threw = true;
        trial.exception_type = "std::domain_error";
        trial.reason = sanitize(error.what());
        trial.consumption = "planar evaluation rejected the query before a wrench was published";
    } catch (const std::exception& error) {
        trial.threw = true;
        trial.exception_type = "std::exception";
        trial.reason = sanitize(error.what());
        trial.consumption = "planar evaluation rejected the query before a wrench was published";
    }
    return trial;
}

void emitQuantityMembers(Json& json, const char* name, double value) {
    json.key(name);
    json.quantity(value);
}

void emitTrial(Json& json, const Trial& trial) {
    json.obj();
    json.key("id");
    json.string(trial.id);
    json.key("family");
    json.string(trial.family);
    json.key("threw");
    json.boolean(trial.threw);
    json.key("exception_type");
    json.string(trial.exception_type);
    json.key("error_code");
    if (trial.code_name.empty())
        json.null();
    else
        json.string(trial.code_name);
    json.key("path");
    json.string(trial.path);
    json.key("reason");
    json.string(trial.reason);
    json.key("output_emitted");
    json.boolean(trial.emitted);
    json.key("consumption_boundary");
    json.string(trial.consumption);
    if (!trial.injected.empty()) {
        json.key("injected");
        json.string(trial.injected);
    }
    if (trial.have_seal) {
        json.key("canonical_byte_count");
        json.number(static_cast<double>(trial.byte_count));
        json.key("declared_hash");
        json.string(trial.declared_hash);
    }
    if (!trial.actual_hash.empty()) {
        json.key("actual_hash");
        json.string(trial.actual_hash);
    }
    if (trial.have_bytes_match) {
        json.key("bytes_match_canonical");
        json.boolean(trial.bytes_match_canonical);
    }
    if (trial.repeated_histories) {
        json.key("histories_identical");
        json.boolean(true);
    }
    if (trial.validate_threw) {
        json.key("validate_rejected");
        json.boolean(true);
    }
    if (trial.have_flags && trial.family != "planar_entry") {
        json.key("grid_qualified");
        json.boolean(trial.grid_qualified);
        json.key("iteration_established");
        json.boolean(trial.iteration_established);
        json.key("scientific_validated");
        json.boolean(trial.scientific_validated);
        json.key("real_map_eligible");
        json.boolean(trial.real_map_eligible);
        json.key("admission");
        json.string(trial.admission);
        json.key("force_applications");
        json.number(trial.force_applications);
        json.key("moment_applications");
        json.number(trial.moment_applications);
        json.key("moment_reference");
        json.string(trial.moment_reference);
    }
    if (trial.have_admitted) {
        json.key("admitted_source_coefficients");
        json.obj();
        emitQuantityMembers(json, "cx", trial.admitted_cx);
        emitQuantityMembers(json, "cy", trial.admitted_cy);
        emitQuantityMembers(json, "cz", trial.admitted_cz);
        emitQuantityMembers(json, "cmx", trial.admitted_cmx);
        emitQuantityMembers(json, "cmy", trial.admitted_cmy);
        emitQuantityMembers(json, "cmz", trial.admitted_cmz);
        json.endObj();
    }
    if (trial.emitted && trial.family != "planar_entry") {
        json.key("force_N");
        json.obj();
        emitQuantityMembers(json, "x", trial.force.x);
        emitQuantityMembers(json, "y", trial.force.y);
        emitQuantityMembers(json, "z", trial.force.z);
        json.endObj();
        json.key("consumed_moment_N_m");
        json.obj();
        emitQuantityMembers(json, "x", trial.moment.x);
        emitQuantityMembers(json, "y", trial.moment.y);
        emitQuantityMembers(json, "z", trial.moment.z);
        json.endObj();
        emitQuantityMembers(json, "body_power_W", trial.body_power);
        emitQuantityMembers(json, "air_reference_power_W", trial.air_power);
        emitQuantityMembers(json, "wind_translation_power_W", trial.wind_power);
        emitQuantityMembers(json, "slip_power_W", trial.slip_power);
    }
    if (trial.emitted && trial.family == "planar_entry" && trial.have_flags) {
        json.key("force_N");
        json.obj();
        emitQuantityMembers(json, "x", trial.force.x);
        emitQuantityMembers(json, "y", trial.force.y);
        emitQuantityMembers(json, "z", trial.force.z);
        json.endObj();
        json.key("moment_at_cg_N_m");
        json.obj();
        emitQuantityMembers(json, "x", trial.moment.x);
        emitQuantityMembers(json, "y", trial.moment.y);
        emitQuantityMembers(json, "z", trial.moment.z);
        json.endObj();
        json.key("kinematic_speed_m_s");
        json.quantity(trial.implied_fx);
    }
    if (trial.have_warnings) {
        json.key("warnings");
        json.number(trial.warnings);
        json.key("warning_names");
        json.string(trial.warning_names);
    }
    if (trial.have_primary) {
        json.key("matches_independent");
        json.boolean(trial.primary_ok);
        json.key("worst_component");
        json.string(trial.primary_worst_name);
        if (trial.primary_worst_finite) {
            json.key("worst_normalized_error");
            json.number(trial.primary_worst);
        }
    }
    if (trial.have_equals_scale) {
        json.key("matches_scale_speed");
        json.boolean(trial.equals_scale);
    }
    if (trial.have_equals_relative) {
        json.key("matches_relative_flow");
        json.boolean(trial.equals_relative);
    }
    if (trial.have_equals_direct) {
        json.key("matches_direct_wrench");
        json.boolean(trial.equals_direct);
    }
    if (trial.have_equals_coefficient) {
        json.key("matches_coefficient_wrench");
        json.boolean(trial.equals_coefficient);
    }
    if (trial.have_force_ratio) {
        json.key("force_ratio");
        json.obj();
        json.key("value");
        json.number(trial.force_ratio);
        json.key("unit");
        json.string("1");
        json.key("numerator");
        json.string("N");
        json.key("denominator");
        json.string("N");
        json.endObj();
    }
    if (trial.have_implied_fx && trial.family != "planar_entry") {
        json.key("coefficient_implied_fx_N");
        json.quantity(trial.implied_fx);
    }
    if (!trial.hypothesis.empty()) {
        json.key("hypothesis");
        json.string(trial.hypothesis);
    }
    if (!trial.errors.empty() && trial.have_primary) {
        json.key("errors");
        json.arr();
        for (const auto& error : trial.errors) {
            json.obj();
            json.key("name");
            json.string(error.name);
            json.key("finite");
            json.boolean(error.finite);
            if (error.finite) {
                json.key("absolute");
                json.number(error.absolute);
                json.key("normalized");
                json.number(error.normalized);
                json.key("normalized_scale");
                json.number(1);
            }
            json.endObj();
        }
        json.endArr();
    }
    json.endObj();
}

Check makeCheck(const char* id, const char* group, const char* status, const char* conclusion, std::string detail) {
    return {id, group, status, conclusion, std::move(detail)};
}

void classify(Report& report) {
    const Trial* normal = findTrial(report, "normal_prescribed");
    const Trial* nanCx = findTrial(report, "nonfinite_coefficient_cx_not_a_number");
    const Trial* infScale = findTrial(report, "nonfinite_scale_density_positive_overflow");
    const Trial* nanScale = findTrial(report, "nonfinite_scale_density_not_a_number");
    const Trial* overflow = findTrial(report, "finite_product_overflow_force");
    const Trial* momentOverflow = findTrial(report, "finite_product_overflow_moment");
    const Trial* speed = findTrial(report, "scale_speed_40");
    const Trial* direct = findTrial(report, "direct_only");
    const Trial* both = findTrial(report, "both_grid_and_direct");
    const Trial* repeated = findTrial(report, "repeated_histories");
    const Trial* missing = findTrial(report, "missing_component");
    const Trial* unconverged = findTrial(report, "unconverged");
    const Trial* qualified = findTrial(report, "qualified_grid");
    const Trial* realPackage = findTrial(report, "real_package_flag");
    const Trial* proposed = findTrial(report, "proposed_unfrozen_profile");
    const Trial* planar = findTrial(report, "planar_clean");
    const Trial* planarCz = findTrial(report, "planar_reject_cz");
    const Trial* clamp = findTrial(report, "planar_exploratory_clamp");
    const Trial* outside = findTrial(report, "planar_scientific_outside");
    const Trial* digest = findTrial(report, "digest_mismatch_declared_hash");

    if (normal && normal->primary_ok && normal->have_flags && !normal->scientific_validated)
        report.checks.push_back(makeCheck("legal_prescribed_fixture", "legally_usable", "PASS", "REPRODUCED",
                                           "Sealed assumed fixture_only, one coefficient source, U = 20 m/s, finite wrench, scientific_validated false."));
    else
        report.checks.push_back(makeCheck("legal_prescribed_fixture", "legally_usable", "FAIL", "NOT_REPRODUCED",
                                           "The prescribed control did not match the independent wrench or was marked scientific."));

    if (qualified && qualified->primary_ok && qualified->grid_qualified && qualified->have_flags && !qualified->scientific_validated)
        report.checks.push_back(makeCheck("legal_synthetic_grid", "legally_usable", "PASS", "REPRODUCED",
                                           "Distinct synthetic coarse/mid/fine histories were admitted as fixture_only with scientific_validated false. This is not real-grid evidence."));
    else
        report.checks.push_back(makeCheck("legal_synthetic_grid", "legally_usable", "FAIL", "NOT_REPRODUCED",
                                           "The qualified synthetic grid did not match the independent fine-window wrench."));

    if (planar && planar->primary_ok && planar->emitted && !planar->threw)
        report.checks.push_back(makeCheck("legal_planar_fixture", "legally_usable", "PASS", "REPRODUCED",
                                           "An assumed planar map with Cz, CMx, and CMy at zero evaluated inside its domain. Usable only by that planar consumer. scientific_validation remains unvalidated."));
    else
        report.checks.push_back(makeCheck("legal_planar_fixture", "legally_usable", "FAIL", "NOT_REPRODUCED",
                                           "The clean planar fixture did not match the independent planar wrench."));

    auto coefficientGate = [&](const char* id, const Trial* trial) {
        if (!trial)
            report.checks.push_back(makeCheck(id, "must_reject", "NOT_ASSESSED", "INCONCLUSIVE", "trial missing"));
        else if (trial->threw && !trial->emitted)
            report.checks.push_back(makeCheck(id, "must_reject", "PASS", "REPRODUCED", "implementation rejected the sample: " + trial->code_name + " " + trial->path));
        else if (trial->emitted && (!std::isfinite(trial->force.x) || !std::isfinite(trial->moment.x) || !std::isfinite(trial->body_power)))
            report.checks.push_back(makeCheck(id, "must_reject", "FAIL", "REPRODUCED", "violation reproduced: " + trial->consumption));
        else
            report.checks.push_back(makeCheck(id, "must_reject", "FAIL", "INCONCLUSIVE", trial->consumption));
    };
    coefficientGate("must_reject_nonfinite_coefficient", nanCx);
    if (nanScale && nanScale->threw && !nanScale->emitted)
        report.checks.push_back(makeCheck("must_reject_not_a_number_scale", "must_reject", "PASS", "REPRODUCED",
                                           "A not-a-number density fails the (value > 0) scale predicate."));
    else
        report.checks.push_back(makeCheck("must_reject_not_a_number_scale", "must_reject", "FAIL", "REPRODUCED",
                                           nanScale ? nanScale->consumption : "missing"));
    coefficientGate("must_reject_positive_overflow_scale", infScale);
    coefficientGate("must_reject_finite_product_overflow", overflow);
    if (momentOverflow && momentOverflow->emitted && std::isfinite(momentOverflow->force.x) && !std::isfinite(momentOverflow->moment.x))
        report.checks.push_back(makeCheck("must_reject_moment_product_overflow", "must_reject", "FAIL", "REPRODUCED",
                                           "Finite inputs produced a finite force and a non-finite moment. Boundary: " + momentOverflow->consumption));
    else if (momentOverflow && momentOverflow->threw)
        report.checks.push_back(makeCheck("must_reject_moment_product_overflow", "must_reject", "PASS", "REPRODUCED",
                                           "implementation rejected the overflowing moment product"));
    else
        report.checks.push_back(makeCheck("must_reject_moment_product_overflow", "must_reject", "INCONCLUSIVE", "INCONCLUSIVE",
                                           momentOverflow ? momentOverflow->consumption : "missing"));

    if (rejected(digest, "InvalidHash"))
        report.checks.push_back(makeCheck("must_reject_digest_mismatch", "must_reject", "PASS", "REPRODUCED",
                                           "A replaced SHA-256 is rejected and no wrench is published."));
    else
        report.checks.push_back(makeCheck("must_reject_digest_mismatch", "must_reject", "FAIL", "NOT_REPRODUCED",
                                           "digest mismatch was not rejected"));
    if (rejected(missing, "MissingWrench"))
        report.checks.push_back(makeCheck("must_reject_missing_component", "must_reject", "PASS", "REPRODUCED",
                                           "A missing Cz flag is rejected on the coefficient path."));
    else
        report.checks.push_back(makeCheck("must_reject_missing_component", "must_reject", "FAIL", "NOT_REPRODUCED",
                                           missing ? missing->consumption : "missing"));
    if (rejected(unconverged, "IterationNotEstablished"))
        report.checks.push_back(makeCheck("must_reject_unconverged", "must_reject", "PASS", "REPRODUCED",
                                           "Checkpoint drift is rejected before a wrench is published."));
    else
        report.checks.push_back(makeCheck("must_reject_unconverged", "must_reject", "FAIL", "NOT_REPRODUCED",
                                           unconverged ? unconverged->code_name : "missing"));
    if (rejected(realPackage, "QualityProfileUnapproved") && rejected(proposed, "QualityProfileUnapproved"))
        report.checks.push_back(makeCheck("must_reject_real_or_unapproved_profile", "must_reject", "PASS", "REPRODUCED",
                                           "realPackage and a non-fixture profile are rejected by the quality gate. This does not inspect or condemn CFD."));
    else
        report.checks.push_back(makeCheck("must_reject_real_or_unapproved_profile", "must_reject", "FAIL", "NOT_REPRODUCED",
                                           "quality gate did not reject the negative controls"));
    if (repeated && repeated->emitted && repeated->grid_qualified)
        report.checks.push_back(makeCheck("must_reject_repeated_histories_as_refinement", "must_reject", "FAIL", "REPRODUCED",
                                           "Three identical synthetic histories were marked gridQualified. The gate does not require distinct refinement. They are not legal three-grid evidence."));
    else if (repeated && repeated->threw)
        report.checks.push_back(makeCheck("must_reject_repeated_histories_as_refinement", "must_reject", "PASS", "REPRODUCED",
                                           "Identical histories were rejected."));
    else
        report.checks.push_back(makeCheck("must_reject_repeated_histories_as_refinement", "must_reject", "INCONCLUSIVE", "INCONCLUSIVE",
                                           repeated ? repeated->consumption : "missing"));

    if (speed && speed->equals_scale && !speed->equals_relative && speed->emitted) {
        std::string detail = "DES-036 defines one U = |v_Q - w_Q|. Query, domain cap, and relative flow stayed at 20 m/s while scale speed was 40 m/s. The implementation admitted the sample and the force follows the scale speed. Ratio " +
                             fmt(speed->force_ratio) + " (N/N). Definition allows different speeds: false.";
        report.checks.push_back(makeCheck("must_reject_unbound_scale_speed", "must_reject", "FAIL", "REPRODUCED", std::move(detail)));
    } else if (speed && speed->threw) {
        report.checks.push_back(makeCheck("must_reject_unbound_scale_speed", "must_reject", "PASS", "REPRODUCED",
                                           "Implementation rejected a scale speed that differs from the 20 m/s relative flow."));
    } else if (speed && speed->equals_relative && !speed->equals_scale) {
        report.checks.push_back(makeCheck("must_reject_unbound_scale_speed", "must_reject", "PASS", "REPRODUCED",
                                           "Published force matches the 20 m/s relative flow, not the 40 m/s scale."));
    } else {
        report.checks.push_back(makeCheck("must_reject_unbound_scale_speed", "must_reject", "INCONCLUSIVE", "INCONCLUSIVE",
                                           speed ? speed->consumption : "missing"));
    }

    if (both && direct && direct->primary_ok && both->emitted && both->equals_direct && !both->equals_coefficient && both->grid_qualified &&
        both->have_flags && !both->scientific_validated)
        report.checks.push_back(makeCheck("must_reject_direct_plus_grid", "must_reject", "FAIL", "REPRODUCED",
                                           "gridQualified and admitted coefficients describe the fine window, while Fx is the direct 125 N load. scientific_validated stays false and does not bind the source."));
    else if (both && both->threw)
        report.checks.push_back(makeCheck("must_reject_direct_plus_grid", "must_reject", "PASS", "REPRODUCED",
                                           "The combined direct and grid request was rejected."));
    else
        report.checks.push_back(makeCheck("must_reject_direct_plus_grid", "must_reject", "INCONCLUSIVE", "INCONCLUSIVE",
                                           both ? both->consumption : "missing"));

    if (planarCz && planarCz->threw && !planarCz->emitted)
        report.checks.push_back(makeCheck("must_reject_planar_unsupported_component", "must_reject", "PASS", "REPRODUCED",
                                           "The extended planar entry rejects a non-zero Cz. The same six-component coefficient is a different consumer from prototype admission."));
    else
        report.checks.push_back(makeCheck("must_reject_planar_unsupported_component", "must_reject", "FAIL", "NOT_REPRODUCED",
                                           planarCz ? planarCz->reason : "missing"));
    if (outside && outside->threw && !outside->emitted)
        report.checks.push_back(makeCheck("must_reject_scientific_lookup_outside", "must_reject", "PASS", "REPRODUCED",
                                           "LookupPolicy Scientific rejects a query outside the declared speed domain. That enum is not a scientific validation."));
    else
        report.checks.push_back(makeCheck("must_reject_scientific_lookup_outside", "must_reject", "FAIL", "NOT_REPRODUCED",
                                           outside ? outside->consumption : "missing"));

    if (clamp && clamp->emitted && clamp->have_warnings && clamp->warnings != 0 && !clamp->threw)
        report.checks.push_back(makeCheck("warning_only_exploratory_clamp", "warning_only", "LIMIT", "REPRODUCED",
                                           "Exploratory lookup warns (" + clamp->warning_names + ") and still publishes a wrench. " + clamp->hypothesis));
    else if (clamp && clamp->threw)
        report.checks.push_back(makeCheck("warning_only_exploratory_clamp", "warning_only", "PASS", "NOT_REPRODUCED",
                                           "Exploratory mode rejected the outside query instead of warning."));
    else
        report.checks.push_back(makeCheck("warning_only_exploratory_clamp", "warning_only", "INCONCLUSIVE", "INCONCLUSIVE",
                                           clamp ? clamp->consumption : "missing"));

    report.checks.push_back(makeCheck("real_cfd_contamination", "not_assessed", "NOT_ASSESSED", "NOT_ASSESSED",
                                       "No CFD mesh, log, or solver was read or run. Rejection of realPackage is the fixture gate only. This probe does not conclude that real CFD is contaminated."));
}

std::string emitJson(const Report& report) {
    Json json;
    json.obj();
    json.key("task");
    json.string("PHYS-CORE-1218-P3");
    json.key("scientific_validation");
    json.string("unvalidated");
    json.key("study_identity");
    json.string("not an RD72 study");
    json.key("baseline");
    json.string("3ab1d6a6bf98509ceabc7d4fd198e961cc7f424a");
    json.key("compiler");
    json.string(__VERSION__);
    json.key("execution_status");
    json.string(report.execution_ok ? "PASS" : "FAIL");
    json.key("execution_failures");
    json.arr();
    for (const auto& failure : report.execution_failures)
        json.string(failure);
    json.endArr();
    json.key("reference_matches_des036_table");
    json.boolean(report.reference_table_ok);
    json.key("reference_worst_component");
    json.string(report.reference_worst_name);
    if (report.reference_worst_finite) {
        json.key("reference_worst_normalized_error");
        json.number(report.reference_worst);
    }
    json.key("relative_flow_m_s");
    json.number(report.relative_speed);
    json.key("query_speed_m_s");
    json.number(report.query_speed);
    json.key("domain_speed_hi_m_s");
    json.number(report.domain_hi);
    json.key("scale_speed_m_s");
    json.number(report.scale_speed);
    json.key("alternate_scale_speed_m_s");
    json.number(report.alternate_scale);
    json.key("definition_allows_different_speeds");
    json.boolean(false);
    json.key("definition_speed_citation");
    json.string("DES-036 section 2.1 defines U as |u_Q| at the named point. Section 8.1 keeps that U consistent with the port relative velocity.");
    if (report.have_independent_force_ratio) {
        json.key("independent_force_ratio_scale_over_relative");
        json.obj();
        json.key("value");
        json.number(report.independent_force_ratio);
        json.key("unit");
        json.string("1");
        json.key("numerator");
        json.string("N");
        json.key("denominator");
        json.string("N");
        json.endObj();
    }
    json.key("source_sha256");
    json.obj();
    for (const auto& [path, hash] : report.hashes) {
        json.key(path);
        json.string(hash);
    }
    json.endObj();
    json.key("smallest_rule");
    json.string("One surface consumes exactly one source: admitted coefficient wrench, direct wrench, or legacy planar/proxy drag. A second source is rejected, not added, and not left marked qualified after a silent replacement. Coefficient publication uses one speed U = |v_Q - w_Q| = query speed, F = (rho*U*U/2)*A*C_admitted and M_Q = F_scale*L*CM_admitted. gridQualified requires that admitted set from three distinct refinement histories and direct force off. Direct publication uses the direct wrench, sets gridQualified false, and does not present coefficients as the consumed source. scientific_validation stays unvalidated for assumed fixture_only. A non-finite coefficient, scale, or product is rejected before publication.");
    json.key("not_run");
    json.arr();
    json.string("CFD / OpenFOAM / mesh generation");
    json.string("RD72");
    json.string("real grid-package remeasurement");
    json.string("full extended time march and proxy-sum runtime");
    json.string("scientific validation campaign");
    json.endArr();
    json.key("physical_checks");
    json.arr();
    for (const auto& check : report.checks) {
        json.obj();
        json.key("id");
        json.string(check.id);
        json.key("group");
        json.string(check.group);
        json.key("status");
        json.string(check.status);
        json.key("conclusion");
        json.string(check.conclusion);
        json.key("detail");
        json.string(check.detail);
        json.endObj();
    }
    json.endArr();
    json.key("trials");
    json.arr();
    for (const auto& trial : report.trials)
        emitTrial(json, trial);
    json.endArr();
    json.endObj();
    return json.text();
}

std::string emitSummary(const Report& report) {
    std::string out;
    out += "# PHYS-CORE-1218-P3 compact results\n\n";
    out += "scientific_validation: unvalidated\n\n";
    out += "study_identity: not an RD72 study\n\n";
    out += "execution_status: ";
    out += report.execution_ok ? "PASS\n\n" : "FAIL\n\n";
    out += "baseline: 3ab1d6a6bf98509ceabc7d4fd198e961cc7f424a\n\n";
    out += "Independent reference matches DES-036 section 8.1 table: ";
    out += report.reference_table_ok ? "yes\n\n" : "no\n\n";
    if (!report.execution_failures.empty()) {
        out += "## Execution failures\n\n";
        for (const auto& failure : report.execution_failures)
            out += "- " + failure + "\n";
        out += "\n";
    }
    out += "## Physical checks\n\n";
    out += "| id | group | status | conclusion |\n|---|---|---|---|\n";
    for (const auto& check : report.checks)
        out += "| " + check.id + " | " + check.group + " | " + check.status + " | " + check.conclusion + " |\n";
    out += "\n## Speed and source\n\n";
    out += "Query, domain cap, and relative flow are " + fmt(report.query_speed) + " m/s, " + fmt(report.domain_hi) +
           " m/s, and " + fmt(report.relative_speed) + " m/s. Alternate scale speed is " + fmt(report.alternate_scale) +
           " m/s. Definition allows a different scale speed: false.\n\n";
    if (report.have_independent_force_ratio)
        out += "Independent force ratio of the 40 m/s scale to the 20 m/s scale: " + fmt(report.independent_force_ratio) +
               " (dimensionless, N/N).\n\n";
    out += "| trial | threw | code | gridQualified | admitted cx | Fx class | scientific_validated |\n";
    out += "|---|---|---|---|---|---|---|\n";
    for (const auto& trial : report.trials) {
        if (trial.family != "source_binding" && trial.family != "speed_scale" && trial.family != "history" && trial.id != "normal_prescribed")
            continue;
        out += "| " + trial.id + " | " + (trial.threw ? "yes" : "no") + " | " + (trial.code_name.empty() ? "-" : trial.code_name) +
               " | " + (trial.have_flags ? (trial.grid_qualified ? "true" : "false") : "-") + " | " +
               (trial.have_admitted ? fmt(trial.admitted_cx) : "-") + " | " + (trial.emitted ? finiteClass(trial.force.x) : "-") +
               " | " + (trial.have_flags ? (trial.scientific_validated ? "true" : "false") : "-") + " |\n";
    }
    out += "\n## Non-finite and overflow\n\n";
    out += "| trial | threw | code | Fx | consumed moment x | body power | boundary |\n|---|---|---|---|---|---|---|\n";
    for (const auto& trial : report.trials) {
        if (trial.family != "nonfinite_coefficient" && trial.family != "nonfinite_scale" && trial.family != "overflow" &&
            trial.family != "direct_gate")
            continue;
        out += "| " + trial.id + " | " + (trial.threw ? "yes" : "no") + " | " + (trial.code_name.empty() ? "-" : trial.code_name) +
               " | " + (trial.emitted ? finiteClass(trial.force.x) : "-") + " | " +
               (trial.emitted ? finiteClass(trial.moment.x) : "-") + " | " + (trial.emitted ? finiteClass(trial.body_power) : "-") +
               " | " + trial.consumption + " |\n";
    }
    out += "\n## Planar entry\n\n";
    out += "| trial | threw | warnings | Fx class | hypothesis |\n|---|---|---|---|---|\n";
    for (const auto& trial : report.trials) {
        if (trial.family != "planar_entry")
            continue;
        out += "| " + trial.id + " | " + (trial.threw ? "yes" : "no") + " | " + (trial.have_warnings ? trial.warning_names : "-") +
               " | " + (trial.emitted && trial.have_flags ? finiteClass(trial.force.x) : "-") + " | " +
               (trial.hypothesis.empty() ? trial.consumption : trial.hypothesis) + " |\n";
    }
    out += "\n## Rule\n\n";
    out += "One surface, one source. Coefficient speed, query speed, and relative flow are the same U. ";
    out += "Direct load and grid qualification do not stay marked together. scientific_validation stays unvalidated.\n\n";
    out += "Real CFD was not read or run. No contamination judgment is made.\n";
    return out;
}

bool illegalJson(const std::string& text) {
    std::string lower(text.size(), '\0');
    for (std::size_t i = 0; i < text.size(); ++i)
        lower[i] = static_cast<char>(std::tolower(static_cast<unsigned char>(text[i])));
    if (lower.find("nan") != std::string::npos || lower.find("inf") != std::string::npos)
        return true;
    bool inString = false;
    for (std::size_t i = 0; i < text.size(); ++i) {
        const unsigned char ch = static_cast<unsigned char>(text[i]);
        if (inString) {
            if (ch == '\\') {
                if (i + 1 < text.size())
                    ++i;
                continue;
            }
            if (ch == '"')
                inString = false;
            continue;
        }
        if (ch == '"') {
            inString = true;
            continue;
        }
        if (std::isalpha(ch)) {
            if ((ch == 'e' || ch == 'E') && i > 0 && std::isdigit(static_cast<unsigned char>(text[i - 1])))
                continue;
            std::size_t j = i;
            while (j < text.size() && std::isalpha(static_cast<unsigned char>(text[j])))
                ++j;
            const std::string word = text.substr(i, j - i);
            if (word != "true" && word != "false" && word != "null")
                return true;
            i = j - 1;
        }
    }
    return false;
}

Report run(const Input& input, const std::filesystem::path& repo) {
    Report report;
    const auto pose = poseFrom(input);
    report.relative_speed = independent::relativeSpeed(pose);
    report.query_speed = input.n("query_speed_m_s");
    report.domain_hi = input.n("domain_speed_hi_m_s");
    report.scale_speed = input.n("scale_speed_m_s");
    report.alternate_scale = input.n("alternate_scale_speed_m_s");
    const auto normalWrench = independent::coefficientWrench(normalScales(input, input.n("rho_kg_m3"), input.n("scale_speed_m_s")), pose);
    tableCheck(report, normalWrench);
    const auto fastWrench = independent::coefficientWrench(normalScales(input, input.n("rho_kg_m3"), input.n("alternate_scale_speed_m_s")), pose);
    if (std::isfinite(fastWrench.forceBody.x) && std::isfinite(normalWrench.forceBody.x) && normalWrench.forceBody.x != 0) {
        report.independent_force_ratio = fastWrench.forceBody.x / normalWrench.forceBody.x;
        report.have_independent_force_ratio = std::isfinite(report.independent_force_ratio);
    }
    const char* sources[] = {"src/prototype_aero.cpp", "src/aero.cpp", "src/extended.cpp", "include/vehicle/prototype_aero.hpp",
                             "include/vehicle/aero.hpp", "include/vehicle/extended.hpp", "tests/prototype_aero_tests.cpp",
                             "docs/design/DES-036.md"};
    for (const char* relative : sources)
        report.hashes.emplace_back(relative, vehicle::common::sha256File(repo / relative));

    {
        auto definition = baseDefinition(input);
        seal(definition);
        Trial trial = makeAdmitted("normal_prescribed", "control", definition, false);
        Cmp cmp;
        addWrench(cmp, trial, normalWrench);
        storeCmp(trial, cmp);
        report.trials.push_back(std::move(trial));
        requireExecution(report, report.trials.back().primary_ok, "normal_prescribed_disagrees_with_independent_wrench");
    }
    {
        auto definition = baseDefinition(input);
        seal(definition);
        Trial trial;
        trial.id = "digest_mismatch_declared_hash";
        trial.family = "digest";
        trial.have_bytes_match = true;
        trial.bytes_match_canonical = definition.bytes == proto::canonicalAeroBytes(definition);
        trial.actual_hash = vehicle::common::sha256(definition.bytes);
        definition.declaredHash.assign(64, '0');
        noteSeal(trial, definition);
        applyAttempt(trial, admit(definition));
        trial.consumption = boundaryOf(trial);
        const bool ok = trial.threw && trial.code_name == "InvalidHash" && !trial.emitted;
        report.trials.push_back(std::move(trial));
        requireExecution(report, ok, "digest_mismatch_was_not_rejected");
    }
    {
        auto definition = baseDefinition(input);
        seal(definition);
        definition.densityKgM3 = input.n("reseal_density_kg_m3");
        Trial trial;
        trial.id = "digest_mismatch_postseal_density";
        trial.family = "digest";
        trial.have_bytes_match = true;
        trial.bytes_match_canonical = definition.bytes == proto::canonicalAeroBytes(definition);
        noteSeal(trial, definition);
        applyAttempt(trial, admit(definition));
        trial.consumption = boundaryOf(trial);
        const bool ok = trial.threw && trial.code_name == "InvalidHash" && !trial.emitted && !trial.bytes_match_canonical;
        report.trials.push_back(std::move(trial));
        requireExecution(report, ok, "postseal_density_edit_was_not_rejected");
    }
    {
        auto definition = baseDefinition(input);
        definition.densityKgM3 = input.n("reseal_density_kg_m3");
        seal(definition);
        Trial trial = makeAdmitted("reseal_density", "control", definition, false);
        const auto expected = independent::coefficientWrench(normalScales(input, input.n("reseal_density_kg_m3"), input.n("scale_speed_m_s")), pose);
        Cmp cmp;
        addWrench(cmp, trial, expected);
        storeCmp(trial, cmp);
        report.trials.push_back(std::move(trial));
        requireExecution(report, report.trials.back().primary_ok, "resealed_density_disagrees_with_independent_wrench");
    }

    const char* coeffNames[] = {"cx", "cy", "cz", "cmx", "cmy", "cmz"};
    for (int which = 0; which < 6; ++which) {
        auto definition = baseDefinition(input);
        injectCoefficient(definition, which, std::numeric_limits<double>::quiet_NaN());
        seal(definition);
        Trial trial = makeAdmitted(std::string("nonfinite_coefficient_") + coeffNames[which] + "_not_a_number", "nonfinite_coefficient", definition, false);
        trial.injected = std::string(coeffNames[which]) + "=not_a_number";
        report.trials.push_back(std::move(trial));
    }
    {
        auto definition = baseDefinition(input);
        injectCoefficient(definition, 0, std::numeric_limits<double>::infinity());
        seal(definition);
        Trial trial = makeAdmitted("nonfinite_coefficient_cx_positive_overflow", "nonfinite_coefficient", definition, false);
        trial.injected = "cx=positive_overflow";
        report.trials.push_back(std::move(trial));
    }
    const char* scaleNames[] = {"density", "speed", "area", "length"};
    for (int which = 0; which < 4; ++which) {
        for (int kind = 0; kind < 2; ++kind) {
            auto definition = baseDefinition(input);
            const bool number = kind == 0;
            injectScale(definition, which, number ? std::numeric_limits<double>::quiet_NaN() : std::numeric_limits<double>::infinity());
            seal(definition);
            const char* kindName = number ? "not_a_number" : "positive_overflow";
            Trial trial = makeAdmitted(std::string("nonfinite_scale_") + scaleNames[which] + "_" + kindName, "nonfinite_scale", definition, false);
            trial.injected = std::string(scaleNames[which]) + "=" + kindName;
            report.trials.push_back(std::move(trial));
        }
    }
    {
        auto definition = baseDefinition(input);
        definition.directForce = true;
        definition.directForceN = {std::numeric_limits<double>::quiet_NaN(), 0, 0};
        seal(definition);
        Trial trial = makeAdmitted("direct_nonfinite_force", "direct_gate", definition, false);
        trial.injected = "direct_force_x=not_a_number";
        report.trials.push_back(std::move(trial));
    }
    {
        auto scales = normalScales(input, input.n("rho_kg_m3"), input.n("overflow_speed_m_s"));
        const auto predicted = independent::coefficientWrench(scales, pose);
        requireExecution(report, std::isfinite(input.n("overflow_speed_m_s")) && !std::isfinite(predicted.forceBody.x),
                         "force_overflow_inputs_did_not_overflow");
        auto definition = baseDefinition(input);
        definition.speedMps = input.n("overflow_speed_m_s");
        seal(definition);
        Trial trial = makeAdmitted("finite_product_overflow_force", "overflow", definition, false);
        trial.injected = "finite rho, area, length, coefficients, and scale speed whose product overflows";
        report.trials.push_back(std::move(trial));
    }
    {
        auto scales = scalesFrom(input.n("moment_overflow_rho_kg_m3"), input.n("moment_overflow_speed_m_s"), input.n("cx"),
                                 input.n("cy"), input.n("cz"), input.n("cmx"), input.n("cmy"), input.n("cmz"),
                                 input.n("moment_overflow_area_m2"), input.n("moment_overflow_length_m"));
        const auto predicted = independent::coefficientWrench(scales, pose);
        requireExecution(report,
                         std::isfinite(scales.rho) && std::isfinite(scales.speed) && std::isfinite(scales.area) && std::isfinite(scales.length) &&
                             std::isfinite(predicted.forceBody.x) && !std::isfinite(predicted.momentQ.x),
                         "moment_overflow_inputs_did_not_split_force_and_moment");
        auto definition = baseDefinition(input);
        definition.densityKgM3 = scales.rho;
        definition.speedMps = scales.speed;
        definition.areaM2 = scales.area;
        definition.lengthM = scales.length;
        seal(definition);
        Trial trial = makeAdmitted("finite_product_overflow_moment", "overflow", definition, false);
        trial.injected = "finite inputs whose moment product overflows while force stays finite";
        report.trials.push_back(std::move(trial));
    }
    {
        auto definition = baseDefinition(input);
        definition.speedMps = input.n("alternate_scale_speed_m_s");
        seal(definition);
        Trial trial = makeAdmitted("scale_speed_40", "speed_scale", definition, false);
        trial.have_equals_scale = true;
        trial.equals_scale = sameWrench(trial, fastWrench);
        trial.have_equals_relative = true;
        trial.equals_relative = sameWrench(trial, normalWrench);
        if (trial.emitted && std::isfinite(trial.force.x) && std::isfinite(normalWrench.forceBody.x) && normalWrench.forceBody.x != 0) {
            trial.force_ratio = trial.force.x / normalWrench.forceBody.x;
            trial.have_force_ratio = std::isfinite(trial.force_ratio);
        }
        const bool coherent = trial.threw || (trial.equals_scale != trial.equals_relative);
        report.trials.push_back(std::move(trial));
        requireExecution(report, coherent, "scale_speed_40_matched_neither_speed_hypothesis");
    }

    const auto fine = fineCoefficients(input);
    const auto mid = midCoefficients(input);
    const auto coarse = coarseCoefficients(input);
    const auto fineScales = scalesFrom(input.n("rho_kg_m3"), input.n("scale_speed_m_s"), fine.cx, fine.cy, fine.cz, fine.cmx, fine.cmy,
                                       fine.cmz, input.n("area_m2"), input.n("length_m"));
    const auto fineWrench = independent::coefficientWrench(fineScales, pose);
    const independent::Vec3 directForce{input.n("direct_force_x_n"), input.n("direct_force_y_n"), input.n("direct_force_z_n")};
    const auto directExpected = independent::directWrench(directForce, {}, pose);
    {
        auto definition = gridDefinition(input, coarse, mid, fine, false);
        seal(definition);
        Trial trial = makeAdmitted("qualified_grid", "source_binding", definition, false);
        Cmp cmp;
        addWrench(cmp, trial, fineWrench);
        if (trial.have_admitted) {
            cmp.add("admitted.cx", trial.admitted_cx, fine.cx);
            cmp.add("admitted.cy", trial.admitted_cy, fine.cy);
            cmp.add("admitted.cz", trial.admitted_cz, fine.cz);
            cmp.add("admitted.cmx", trial.admitted_cmx, fine.cmx);
            cmp.add("admitted.cmy", trial.admitted_cmy, fine.cmy);
            cmp.add("admitted.cmz", trial.admitted_cmz, fine.cmz);
        }
        storeCmp(trial, cmp);
        trial.have_equals_coefficient = true;
        trial.equals_coefficient = trial.primary_ok;
        report.trials.push_back(std::move(trial));
        requireExecution(report, report.trials.back().primary_ok && report.trials.back().grid_qualified && !report.trials.back().scientific_validated,
                         "qualified_grid_disagrees_with_independent_fine_wrench");
    }
    {
        auto definition = baseDefinition(input);
        definition.directForce = true;
        definition.directForceN = {directForce.x, directForce.y, directForce.z};
        seal(definition);
        Trial trial = makeAdmitted("direct_only", "source_binding", definition, false);
        Cmp cmp;
        addWrench(cmp, trial, directExpected);
        storeCmp(trial, cmp);
        trial.have_equals_direct = true;
        trial.equals_direct = trial.primary_ok;
        const auto implied = independent::coefficientWrench(normalScales(input, input.n("rho_kg_m3"), input.n("scale_speed_m_s")), pose);
        trial.have_implied_fx = true;
        trial.implied_fx = implied.forceBody.x;
        trial.have_equals_coefficient = true;
        trial.equals_coefficient = sameWrench(trial, implied);
        report.trials.push_back(std::move(trial));
        requireExecution(report, report.trials.back().primary_ok, "direct_only_disagrees_with_independent_direct_wrench");
    }
    {
        auto definition = gridDefinition(input, coarse, mid, fine, false);
        definition.directForce = true;
        definition.directForceN = {directForce.x, directForce.y, directForce.z};
        seal(definition);
        Trial trial = makeAdmitted("both_grid_and_direct", "source_binding", definition, false);
        trial.have_equals_direct = true;
        trial.equals_direct = sameWrench(trial, directExpected);
        independent::Scales admittedScales = fineScales;
        if (trial.have_admitted) {
            admittedScales.cx = trial.admitted_cx;
            admittedScales.cy = trial.admitted_cy;
            admittedScales.cz = trial.admitted_cz;
            admittedScales.cmx = trial.admitted_cmx;
            admittedScales.cmy = trial.admitted_cmy;
            admittedScales.cmz = trial.admitted_cmz;
        }
        const auto implied = independent::coefficientWrench(admittedScales, pose);
        trial.have_implied_fx = std::isfinite(implied.forceBody.x);
        trial.implied_fx = implied.forceBody.x;
        trial.have_equals_coefficient = true;
        trial.equals_coefficient = sameWrench(trial, implied);
        report.trials.push_back(std::move(trial));
    }
    {
        auto definition = gridDefinition(input, fine, fine, fine, false);
        seal(definition);
        Trial trial = makeAdmitted("repeated_histories", "history", definition, false);
        trial.repeated_histories = true;
        report.trials.push_back(std::move(trial));
    }
    {
        auto definition = baseDefinition(input);
        definition.sourceCoefficients.czPresent = false;
        seal(definition);
        Trial trial = makeAdmitted("missing_component", "history", definition, false);
        trial.injected = "czPresent=false";
        report.trials.push_back(std::move(trial));
    }
    {
        const auto prescribed = prescribedCoefficients(input);
        auto definition = gridDefinition(input, prescribed, prescribed, prescribed, true);
        seal(definition);
        Trial trial = makeAdmitted("unconverged", "history", definition, false);
        const bool ok = trial.threw && trial.code_name == "IterationNotEstablished" && !trial.emitted;
        report.trials.push_back(std::move(trial));
        requireExecution(report, ok, "unconverged_fixture_was_not_rejected");
    }
    {
        auto definition = baseDefinition(input);
        definition.realPackage = true;
        seal(definition);
        report.trials.push_back(makeAdmitted("real_package_flag", "profile_gate", definition, false));
    }
    {
        auto definition = baseDefinition(input);
        definition.qualityProfile = "PROPOSED_UNFROZEN";
        seal(definition);
        report.trials.push_back(makeAdmitted("proposed_unfrozen_profile", "profile_gate", definition, false));
    }
    {
        auto definition = baseDefinition(input);
        definition.directForce = true;
        definition.directForceN = {directForce.x, directForce.y, directForce.z};
        definition.sourceCoefficients.czPresent = false;
        seal(definition);
        Trial trial = makeAdmitted("missing_component_with_direct_force", "source_binding", definition, false);
        trial.injected = "direct force set and czPresent false";
        report.trials.push_back(std::move(trial));
    }

    const double planarCx = input.n("planar_cx");
    const double planarCy = input.n("planar_cy");
    const double planarCmz = input.n("planar_cmz");
    auto clean = planarMap(input, input.n("clamp_axis_hi_m_s"), planarCx, planarCx, planarCy, 0, 0, 0, planarCmz);
    Trial cleanTrial = runPlanar("planar_clean", input, clean, vehicle::aero::LookupPolicy::Scientific, input.n("query_speed_m_s"), true);
    if (cleanTrial.emitted && cleanTrial.have_flags) {
        const auto expected = independent::planarBody(input.n("rho_kg_m3"), input.n("query_speed_m_s"), input.n("area_m2"), input.n("planar_length_m"),
                                                      planarCx, planarCy, 0, 0, 0, planarCmz, input.n("planar_ref_x_m"), input.n("planar_ref_y_m"),
                                                      input.n("planar_ref_z_m"));
        vehicle::aero::BodyWrench actual;
        actual.forceN = {cleanTrial.force.x, cleanTrial.force.y, cleanTrial.force.z};
        actual.momentAtCgNm = {cleanTrial.moment.x, cleanTrial.moment.y, cleanTrial.moment.z};
        cleanTrial.have_primary = true;
        cleanTrial.primary_ok = planarComponentsMatch(actual, expected);
    }
    report.trials.push_back(std::move(cleanTrial));
    requireExecution(report, report.trials.back().primary_ok, "planar_clean_disagrees_with_independent_wrench");

    auto badCz = planarMap(input, input.n("clamp_axis_hi_m_s"), planarCx, planarCx, planarCy, input.n("planar_bad_cz"), 0, 0, planarCmz);
    report.trials.push_back(runPlanar("planar_reject_cz", input, std::move(badCz), vehicle::aero::LookupPolicy::Scientific, input.n("query_speed_m_s"), false));
    auto badCmx = planarMap(input, input.n("clamp_axis_hi_m_s"), planarCx, planarCx, planarCy, 0, input.n("planar_bad_cmx"), 0, planarCmz);
    report.trials.push_back(runPlanar("planar_reject_cmx", input, std::move(badCmx), vehicle::aero::LookupPolicy::Scientific, input.n("query_speed_m_s"), false));
    auto badCmy = planarMap(input, input.n("clamp_axis_hi_m_s"), planarCx, planarCx, planarCy, 0, 0, input.n("planar_bad_cmy"), planarCmz);
    report.trials.push_back(runPlanar("planar_reject_cmy", input, std::move(badCmy), vehicle::aero::LookupPolicy::Scientific, input.n("query_speed_m_s"), false));

    auto outsideMap = planarMap(input, input.n("clamp_validity_hi_m_s"), input.n("clamp_cx_at_axis_lo"), input.n("clamp_cx_at_axis_hi"), planarCy, 0, 0, 0, planarCmz);
    report.trials.push_back(runPlanar("planar_scientific_outside", input, outsideMap, vehicle::aero::LookupPolicy::Scientific, input.n("clamp_query_speed_m_s"), true));
    auto clampMap = planarMap(input, input.n("clamp_validity_hi_m_s"), input.n("clamp_cx_at_axis_lo"), input.n("clamp_cx_at_axis_hi"), planarCy, 0, 0, 0, planarCmz);
    Trial clampTrial = runPlanar("planar_exploratory_clamp", input, std::move(clampMap), vehicle::aero::LookupPolicy::Exploratory, input.n("clamp_query_speed_m_s"), true);
    if (clampTrial.emitted && clampTrial.have_flags) {
        const double axisLo = input.n("clamp_axis_lo_m_s");
        const double axisHi = input.n("clamp_axis_hi_m_s");
        const double validityHi = input.n("clamp_validity_hi_m_s");
        const double query = input.n("clamp_query_speed_m_s");
        const double clamped = std::min(std::max(query, axisLo), validityHi);
        const double fraction = (clamped - axisLo) / (axisHi - axisLo);
        const double cx = (1.0 - fraction) * input.n("clamp_cx_at_axis_lo") + fraction * input.n("clamp_cx_at_axis_hi");
        const auto atQuery = independent::planarBody(input.n("rho_kg_m3"), query, input.n("area_m2"), input.n("planar_length_m"), cx, planarCy, 0, 0, 0,
                                                     planarCmz, input.n("planar_ref_x_m"), input.n("planar_ref_y_m"), input.n("planar_ref_z_m"));
        const auto atClamp = independent::planarBody(input.n("rho_kg_m3"), clamped, input.n("area_m2"), input.n("planar_length_m"), cx, planarCy, 0, 0, 0,
                                                     planarCmz, input.n("planar_ref_x_m"), input.n("planar_ref_y_m"), input.n("planar_ref_z_m"));
        vehicle::aero::BodyWrench actual;
        actual.forceN = {clampTrial.force.x, clampTrial.force.y, clampTrial.force.z};
        actual.momentAtCgNm = {clampTrial.moment.x, clampTrial.moment.y, clampTrial.moment.z};
        const bool matchQuery = planarComponentsMatch(actual, atQuery);
        const bool matchClamp = planarComponentsMatch(actual, atClamp);
        if (matchQuery && !matchClamp)
            clampTrial.hypothesis = "warning clamps the lookup coordinate; dynamic pressure still uses the kinematic speed";
        else if (matchClamp && !matchQuery)
            clampTrial.hypothesis = "dynamic pressure uses the clamped speed";
        else
            clampTrial.hypothesis = "neither kinematic-speed nor clamped-speed hypothesis matched";
        requireExecution(report, matchQuery != matchClamp, "planar_clamp_matched_neither_or_both_hypotheses");
    } else if (!clampTrial.threw) {
        requireExecution(report, false, "planar_clamp_did_not_return_or_reject");
    }
    report.trials.push_back(std::move(clampTrial));

    classify(report);
    report.execution_ok = report.execution_failures.empty();
    return report;
}

} // namespace

int main(int argc, char** argv) {
    std::setlocale(LC_ALL, "C");
    if (argc != 4) {
        std::cerr << "usage: p3_aero_admission_probe <input.json> <output.json> <repo>\n";
        return 2;
    }
    try {
        const Input input = parseInput(readFile(argv[1]));
        checkInput(input);
        const Report report = run(input, argv[3]);
        std::string bytes = emitJson(report);
        bytes.push_back('\n');
        if (illegalJson(bytes)) {
            std::string lower(bytes.size(), '\0');
            for (std::size_t i = 0; i < bytes.size(); ++i)
                lower[i] = static_cast<char>(std::tolower(static_cast<unsigned char>(bytes[i])));
            const auto nanAt = lower.find("nan");
            const auto infAt = lower.find("inf");
            const auto at = nanAt == std::string::npos ? infAt : nanAt;
            const auto begin = at > 80 ? at - 80 : 0;
            std::cerr << "refusing to write a nonstandard JSON number near: " << bytes.substr(begin, 160) << '\n';
            return 1;
        }
        const std::filesystem::path output = argv[2];
        std::filesystem::create_directories(output.parent_path());
        const auto temporary = output.string() + ".tmp";
        {
            std::ofstream stream(temporary, std::ios::binary);
            if (!stream)
                throw std::runtime_error("cannot write output");
            stream << bytes;
        }
        std::filesystem::rename(temporary, output);
        const std::string digest = vehicle::common::sha256(bytes);
        std::ofstream hashStream(output.string() + ".sha256", std::ios::binary);
        hashStream << digest << "  " << output.filename().string() << '\n';
        std::ofstream summary(output.parent_path() / "summary.md", std::ios::binary);
        summary << emitSummary(report);
        std::cout << "execution_status=" << (report.execution_ok ? "PASS" : "FAIL") << " physical_checks=" << report.checks.size()
                  << " trials=" << report.trials.size() << " scientific_validation=unvalidated\n";
        return report.execution_ok ? 0 : 1;
    } catch (const std::exception& error) {
        std::cerr << sanitize(error.what()) << '\n';
        return 2;
    }
}
