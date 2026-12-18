#include "vehicle/prototype_aero.hpp"
#include "vehicle/common/sha256.hpp"
#include "vehicle/component_suspension.hpp"
#include <algorithm>
#include <cmath>
#include <limits>
#include <locale>
#include <sstream>

namespace vehicle::prototype {
namespace {
constexpr double kIterationStability = 0.002;
constexpr double kGridGate = 0.02;
constexpr double kScale[6] = {0.10, 0.05, 0.05, 0.01, 0.01, 0.01};
constexpr double kResidualBound[6] = {1e-5, 1e-6, 1e-6, 1e-6, 1e-5, 1e-5};
constexpr int kHistory = 2000;

[[noreturn]] void fail(AeroErrorCode code, const char* path, const char* reason) {
    throw AeroError(code, path, reason);
}
[[noreturn]] void failStage(const StagePortInput& input, StagePortErrorCode code,
                            const char* path, const char* reason) {
    std::ostringstream diagnostic;
    diagnostic.imbue(std::locale::classic());
    diagnostic.precision(std::numeric_limits<double>::max_digits10);
    diagnostic << reason << " stage=" << input.stageId << " time_s=" << input.timeS;
    throw StagePortError(code, path, diagnostic.str());
}
bool finite(double value) {
    return std::isfinite(value);
}
bool finite(AeroVector value) {
    return finite(value.x) && finite(value.y) && finite(value.z);
}
void append(std::string& out, std::string_view text) {
    out.append(text);
    out.push_back('\n');
}
void append(std::string& out, double value) {
    std::ostringstream stream;
    stream.precision(std::numeric_limits<double>::max_digits10);
    stream << value;
    out += stream.str();
    out.push_back('\n');
}
void append(std::string& out, const AeroVector& value) {
    append(out, value.x);
    append(out, value.y);
    append(out, value.z);
}
void append(std::string& out, const AeroCoefficients& value) {
    append(out, value.cx);
    append(out, value.cy);
    append(out, value.cz);
    append(out, value.cmx);
    append(out, value.cmy);
    append(out, value.cmz);
    append(out, value.cxPresent ? "1" : "0");
    append(out, value.cyPresent ? "1" : "0");
    append(out, value.czPresent ? "1" : "0");
    append(out, value.cmxPresent ? "1" : "0");
    append(out, value.cmyPresent ? "1" : "0");
    append(out, value.cmzPresent ? "1" : "0");
}
AeroVector add(AeroVector a, AeroVector b) {
    return {a.x + b.x, a.y + b.y, a.z + b.z};
}
AeroVector sub(AeroVector a, AeroVector b) {
    return {a.x - b.x, a.y - b.y, a.z - b.z};
}
double dot(AeroVector a, AeroVector b) {
    return a.x * b.x + a.y * b.y + a.z * b.z;
}
AeroVector cross(AeroVector a, AeroVector b) {
    return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x};
}
AeroVector rotate(const std::array<double, 9>& rotation, AeroVector value) {
    return {rotation[0] * value.x + rotation[1] * value.y + rotation[2] * value.z,
            rotation[3] * value.x + rotation[4] * value.y + rotation[5] * value.z,
            rotation[6] * value.x + rotation[7] * value.y + rotation[8] * value.z};
}
bool properRotation(const std::array<double, 9>& rotation) {
    for (double value : rotation)
        if (!finite(value))
            return false;
    auto at = [&](int row, int column) { return rotation[row * 3 + column]; };
    for (int i = 0; i < 3; ++i)
        for (int j = 0; j < 3; ++j) {
            const double column = at(0, i) * at(0, j) + at(1, i) * at(1, j) + at(2, i) * at(2, j);
            if (std::abs(column - (i == j ? 1.0 : 0.0)) > 1e-9)
                return false;
        }
    const double det = at(0, 0) * (at(1, 1) * at(2, 2) - at(1, 2) * at(2, 1)) - at(0, 1) * (at(1, 0) * at(2, 2) - at(1, 2) * at(2, 0)) + at(0, 2) * (at(1, 0) * at(2, 1) - at(1, 1) * at(2, 0));
    return std::abs(det - 1.0) <= 1e-9;
}
std::array<double, 6> coefficient(const AeroCoefficients& value) {
    return {value.cx, value.cy, value.cz, value.cmx, value.cmy, value.cmz};
}
bool componentsPresent(const AeroCoefficients& value) {
    return value.cxPresent && value.cyPresent && value.czPresent && value.cmxPresent && value.cmyPresent && value.cmzPresent;
}
std::array<double, 6> meanOf(const GridHistory& grid, int first, int last) {
    std::array<double, 6> sum{};
    const double count = static_cast<double>(last - first + 1);
    for (int i = first; i <= last; ++i) {
        if (!componentsPresent(grid.records[static_cast<std::size_t>(i)].coefficient))
            fail(AeroErrorCode::MissingWrench, "grid.coefficient", "a coefficient observation is missing");
        const auto sample = coefficient(grid.records[static_cast<std::size_t>(i)].coefficient);
        for (int j = 0; j < 6; ++j) {
            if (!finite(sample[static_cast<std::size_t>(j)]))
                fail(AeroErrorCode::MissingWrench, "grid.coefficient", "a coefficient observation is not finite");
            sum[static_cast<std::size_t>(j)] += sample[static_cast<std::size_t>(j)];
        }
    }
    for (double& value : sum)
        value /= count;
    return sum;
}
double medianOf(std::vector<double> values) {
    std::sort(values.begin(), values.end());
    const auto mid = values.size() / 2;
    return values.size() % 2 ? values[mid] : 0.5 * (values[mid - 1] + values[mid]);
}
std::array<double, 6> establishIteration(const GridHistory& grid, int index) {
    const char* path = index == 0 ? "grid0" : index == 1 ? "grid1"
                                                         : "grid2";
    if (grid.records.size() != static_cast<std::size_t>(kHistory))
        fail(AeroErrorCode::IterationNotEstablished, path, "2000 complete outer iterations are required");
    for (int sample = 0; sample < kHistory; ++sample) {
        const auto& record = grid.records[static_cast<std::size_t>(sample)];
        for (double residual : record.initialResidual)
            if (!finite(residual))
                fail(AeroErrorCode::IterationNotEstablished, path, "an initial residual is missing");
        if (!finite(record.massImbalanceRatio))
            fail(AeroErrorCode::IterationNotEstablished, path, "a mass-flux sample is missing");
    }
    for (int field = 0; field < 6; ++field) {
        double last = 0;
        std::vector<double> first;
        first.reserve(50);
        for (int sample = 0; sample < kHistory; ++sample) {
            const double residual = grid.records[static_cast<std::size_t>(sample)].initialResidual[static_cast<std::size_t>(field)];
            if (sample < 50)
                first.push_back(residual);
            if (sample >= 1800)
                last = std::max(last, std::abs(residual));
        }
        const double baseline = medianOf(first);
        if (last > kResidualBound[field] || (baseline > kResidualBound[field] && last / baseline > 1e-3))
            fail(AeroErrorCode::IterationNotEstablished, path, "outer residual gate failed");
    }
    for (int sample = 1800; sample < kHistory; ++sample)
        if (std::abs(grid.records[static_cast<std::size_t>(sample)].massImbalanceRatio) > 1e-4)
            fail(AeroErrorCode::IterationNotEstablished, path, "mass imbalance gate failed");
    const auto checkpoint = meanOf(grid, 800, 999);
    const auto previous = meanOf(grid, 1600, 1799);
    const auto last = meanOf(grid, 1800, 1999);
    for (int field = 0; field < 6; ++field) {
        const double scale = std::max({std::abs(checkpoint[static_cast<std::size_t>(field)]), std::abs(previous[static_cast<std::size_t>(field)]), std::abs(last[static_cast<std::size_t>(field)]), kScale[field]});
        if (std::abs(last[static_cast<std::size_t>(field)] - checkpoint[static_cast<std::size_t>(field)]) / scale > kIterationStability || std::abs(last[static_cast<std::size_t>(field)] - previous[static_cast<std::size_t>(field)]) / scale > kIterationStability)
            fail(AeroErrorCode::IterationNotEstablished, path, "checkpoint or last-window coefficient gate failed");
        double variance = 0;
        for (int sample = 1800; sample < kHistory; ++sample) {
            const double delta = coefficient(grid.records[static_cast<std::size_t>(sample)].coefficient)[static_cast<std::size_t>(field)] - last[static_cast<std::size_t>(field)];
            variance += delta * delta;
        }
        if (std::sqrt(variance / 200.0) / scale > kIterationStability)
            fail(AeroErrorCode::IterationNotEstablished, path, "last-window scatter gate failed");
        double sxx = 0, sxy = 0;
        for (int iteration = 1801; iteration <= 2000; ++iteration) {
            const double centered = iteration - 1900.5;
            const double delta = coefficient(grid.records[static_cast<std::size_t>(iteration - 1)].coefficient)[static_cast<std::size_t>(field)] - last[static_cast<std::size_t>(field)];
            sxx += centered * centered;
            sxy += centered * delta;
        }
        if (std::abs(sxy / sxx) * 199.0 / scale > kIterationStability)
            fail(AeroErrorCode::IterationNotEstablished, path, "last-window trend gate failed");
    }
    return last;
}
AeroCoefficients fromArray(const std::array<double, 6>& value) {
    AeroCoefficients result;
    result.cx = value[0];
    result.cy = value[1];
    result.cz = value[2];
    result.cmx = value[3];
    result.cmy = value[4];
    result.cmz = value[5];
    return result;
}
bool samePoint(AeroVector a, AeroVector b) {
    return std::abs(a.x - b.x) <= 1e-12 && std::abs(a.y - b.y) <= 1e-12 && std::abs(a.z - b.z) <= 1e-12;
}
AeroCoefficients qualifyGrids(const AeroDefinition& definition) {
    if (definition.grids.size() != 3)
        fail(AeroErrorCode::GridUnqualified, "grids", "coarse, mid, and fine histories are required");
    std::array<std::array<double, 6>, 3> windows{};
    for (int i = 0; i < 3; ++i) {
        const auto& grid = definition.grids[static_cast<std::size_t>(i)];
        if (grid.geometryHash != definition.grids[0].geometryHash || grid.configHash != definition.grids[0].configHash || !samePoint(grid.referencePoint, definition.sourcePoint) || grid.areaM2 != definition.areaM2 || grid.lengthM != definition.lengthM || grid.densityKgM3 != definition.densityKgM3)
            fail(AeroErrorCode::GridUnqualified, "grid.identity", "grid family, reference point, or scale does not match");
        windows[static_cast<std::size_t>(i)] = establishIteration(grid, i);
    }
    for (int field = 0; field < 6; ++field) {
        const double fine = windows[2][static_cast<std::size_t>(field)];
        const double error = std::abs(windows[1][static_cast<std::size_t>(field)] - fine) / std::max(std::abs(fine), kScale[field]);
        if (error > kGridGate)
            fail(AeroErrorCode::GridUnqualified, "grid.convergence", "a six-component last-two-grid error exceeds 2%");
    }
    return fromArray(windows[2]);
}
void requireInside(const AeroDefinition& definition) {
    if (!finite(definition.querySpeedMps) || !finite(definition.queryBetaRad) || !finite(definition.queryHeightM) || !finite(definition.queryPitchRad) || !finite(definition.queryRollRad) || !finite(definition.queryAlphaRad))
        fail(AeroErrorCode::MissingData, "query", "query is not finite");
    if ((!definition.domain.pitchActive && definition.queryPitchRad != definition.domain.fixedPitchRad) || (!definition.domain.rollActive && definition.queryRollRad != definition.domain.fixedRollRad) || (!definition.domain.alphaActive && definition.queryAlphaRad != definition.domain.fixedAlphaRad))
        fail(AeroErrorCode::UnsupportedAttitude, "attitude", "the fixed attitude axis does not contain the query");
    if (!definition.domain.cellComplete)
        fail(AeroErrorCode::OutsideDomain, "cell", "a cell vertex is missing or unqualified");
    if (definition.querySpeedMps < definition.domain.speedLo || definition.querySpeedMps > definition.domain.speedHi || definition.queryBetaRad < definition.domain.betaLo || definition.queryBetaRad > definition.domain.betaHi || definition.queryHeightM < definition.domain.heightLo || definition.queryHeightM > definition.domain.heightHi)
        fail(AeroErrorCode::OutsideDomain, "query", "query is outside the closed map domain");
}
} // namespace

AeroError::AeroError(AeroErrorCode code, std::string path, std::string reason)
    : std::invalid_argument(std::to_string(static_cast<int>(code)) + " " + path + ": " + reason), code_(code), path_(std::move(path)), reason_(std::move(reason)) {}

std::string canonicalAeroBytes(const AeroDefinition& definition) {
    std::string out;
    append(out, definition.schema);
    append(out, definition.provenance ? std::to_string(static_cast<int>(*definition.provenance)) : "missing");
    append(out, definition.realPackage ? "real" : "fixture");
    append(out, definition.qualityProfile);
    for (double value : definition.sourceToBody)
        append(out, value);
    append(out, definition.originOffsetB);
    append(out, definition.sourcePoint);
    append(out, definition.anglesInDegrees ? "deg" : "rad");
    append(out, definition.kind == AeroRequestKind::GridQualifiedFixture ? "grid" : "prescribed");
    append(out, definition.sourceCoefficients);
    append(out, definition.directForce ? "direct" : "coefficient");
    append(out, definition.directForceN);
    append(out, definition.directMomentNm);
    append(out, definition.densityKgM3);
    append(out, definition.speedMps);
    append(out, definition.areaM2);
    append(out, definition.lengthM);
    append(out, definition.motion.sprungCgB);
    append(out, definition.motion.totalCgB);
    append(out, definition.motion.velocityAtQB);
    append(out, definition.motion.angularVelocityB);
    append(out, definition.motion.totalCgVelocityB);
    append(out, definition.motion.uniformWindB);
    append(out, definition.motion.uniformWind ? "uniform" : "shear");
    append(out, definition.domain.speedLo);
    append(out, definition.domain.speedHi);
    append(out, definition.domain.betaLo);
    append(out, definition.domain.betaHi);
    append(out, definition.domain.heightLo);
    append(out, definition.domain.heightHi);
    append(out, definition.domain.fixedPitchRad);
    append(out, definition.domain.fixedRollRad);
    append(out, definition.domain.fixedAlphaRad);
    append(out, definition.domain.pitchActive ? "1" : "0");
    append(out, definition.domain.rollActive ? "1" : "0");
    append(out, definition.domain.alphaActive ? "1" : "0");
    append(out, definition.domain.cellComplete ? "1" : "0");
    append(out, definition.querySpeedMps);
    append(out, definition.queryBetaRad);
    append(out, definition.queryHeightM);
    append(out, definition.queryPitchRad);
    append(out, definition.queryRollRad);
    append(out, definition.queryAlphaRad);
    append(out, std::to_string(definition.priorApplications));
    append(out, definition.repeatMomentTransfer ? "repeat" : "once");
    for (const auto& grid : definition.grids) {
        append(out, grid.geometryHash);
        append(out, grid.configHash);
        append(out, grid.referencePoint);
        append(out, grid.areaM2);
        append(out, grid.lengthM);
        append(out, grid.densityKgM3);
        append(out, std::to_string(grid.records.size()));
        for (const auto& record : grid.records) {
            append(out, record.coefficient);
            for (double residual : record.initialResidual)
                append(out, residual);
            append(out, record.massImbalanceRatio);
        }
    }
    return out;
}

AeroEvaluation admitPrototypeAero(const AeroDefinition& definition) {
    if (definition.schema != aeroModuleSchema)
        fail(AeroErrorCode::MissingData, "schema", "internal prototype schema required");
    if (!definition.provenance)
        fail(AeroErrorCode::MissingData, "source", "source enum is missing");
    if (!properRotation(definition.sourceToBody) || !finite(definition.originOffsetB) || !finite(definition.sourcePoint) || definition.anglesInDegrees)
        fail(AeroErrorCode::InvalidFrame, "sourceToBody", "proper source-to-body frame required before grid history");
    if (!definition.directForce && !componentsPresent(definition.sourceCoefficients))
        fail(AeroErrorCode::MissingWrench, "coefficient", "a wrench component is missing");
    if (definition.realPackage || *definition.provenance != component::Source::Assumed || definition.qualityProfile != "fixture_only")
        fail(AeroErrorCode::QualityProfileUnapproved, "qualityProfile", "DES-036 profile remains PROPOSED/UNFROZEN; only an explicit assumed fixture is admitted");
    if (definition.bytes != canonicalAeroBytes(definition) || definition.declaredHash != common::sha256(definition.bytes))
        fail(AeroErrorCode::InvalidHash, "declaredHash", "fixture hash does not match its bytes");
    AeroCoefficients admitted = definition.sourceCoefficients;
    bool iterationEstablished = false;
    bool gridQualified = false;
    if (definition.kind == AeroRequestKind::GridQualifiedFixture) {
        admitted = qualifyGrids(definition);
        iterationEstablished = true;
        gridQualified = true;
    }
    requireInside(definition);
    if (!definition.motion.uniformWind)
        fail(AeroErrorCode::OutsideDomain, "wind", "sheared or rotating wind has no single-point port");
    if (!finite(definition.motion.sprungCgB) || !finite(definition.motion.totalCgB) || !finite(definition.motion.velocityAtQB) || !finite(definition.motion.angularVelocityB) || !finite(definition.motion.totalCgVelocityB) || !finite(definition.motion.uniformWindB))
        fail(AeroErrorCode::MissingData, "kinematics", "kinematic input is not finite");
    if (definition.priorApplications != 0 || definition.repeatMomentTransfer)
        fail(AeroErrorCode::DuplicateApplication, "application", "the wrench is consumed once at Q");
    AeroVector forceS, momentS;
    if (definition.directForce) {
        if (!finite(definition.directForceN) || !finite(definition.directMomentNm))
            fail(AeroErrorCode::MissingWrench, "directForce", "direct wrench is not finite");
        forceS = definition.directForceN;
        momentS = definition.directMomentNm;
    } else {
        if (!(definition.densityKgM3 > 0) || !(definition.areaM2 > 0) || !(definition.lengthM > 0) || !(definition.speedMps > 0))
            fail(AeroErrorCode::MissingWrench, "scale", "absolute density, area, length, and speed are required");
        const double dynamicPressure = 0.5 * definition.densityKgM3 * definition.speedMps * definition.speedMps;
        const double forceScale = dynamicPressure * definition.areaM2;
        const double momentScale = forceScale * definition.lengthM;
        forceS = {forceScale * admitted.cx, forceScale * admitted.cy, forceScale * admitted.cz};
        momentS = {momentScale * admitted.cmx, momentScale * admitted.cmy, momentScale * admitted.cmz};
    }
    const AeroVector forceB = rotate(definition.sourceToBody, forceS);
    const AeroVector momentQ = rotate(definition.sourceToBody, momentS);
    const AeroVector pointB = add(definition.originOffsetB, rotate(definition.sourceToBody, definition.sourcePoint));
    const AeroVector sprungArm = sub(pointB, definition.motion.sprungCgB);
    const AeroVector totalArm = sub(pointB, definition.motion.totalCgB);
    const AeroVector slip = sub(sub(definition.motion.velocityAtQB, definition.motion.totalCgVelocityB), cross(definition.motion.angularVelocityB, totalArm));
    AeroEvaluation evaluation;
    evaluation.pointB = pointB;
    evaluation.forceB = forceB;
    evaluation.consumedMomentB = momentQ;
    evaluation.reportedMomentAtSprungCgB = add(momentQ, cross(sprungArm, forceB));
    evaluation.reportedMomentAtTotalCgB = add(momentQ, cross(totalArm, forceB));
    evaluation.totalCgSlipB = slip;
    evaluation.bodyPowerW = dot(forceB, definition.motion.velocityAtQB) + dot(momentQ, definition.motion.angularVelocityB);
    evaluation.windTranslationPowerW = dot(forceB, definition.motion.uniformWindB);
    evaluation.airReferencePowerW = dot(forceB, sub(definition.motion.velocityAtQB, definition.motion.uniformWindB)) + dot(momentQ, definition.motion.angularVelocityB);
    evaluation.totalCgSlipPowerW = dot(forceB, slip);
    evaluation.forceApplications = 1;
    evaluation.momentApplications = 1;
    evaluation.iterationEstablished = iterationEstablished;
    evaluation.gridQualified = gridQualified;
    evaluation.admittedSourceCoefficients = admitted;
    return evaluation;
}
PrescribedAeroStagePort::PrescribedAeroStagePort(PrescribedAeroFixture fixture,
                                                 component::SourceRecord source,
                                                 component::Range timeS)
    : fixture_(std::move(fixture)) {
    if (source.source != component::Source::Assumed)
        fail(AeroErrorCode::QualityProfileUnapproved, "source", "only an assumed stage fixture is admitted");
    descriptor_.id = "stage-aero-fixture";
    descriptor_.version = "prototype-stage-aero-wrench-fixture-1";
    descriptor_.role = StagePortRole::BodyWrench;
    descriptor_.source = std::move(source);
    descriptor_.timeS = timeS;
    descriptor_.pointB = fixture_.pointB;
    descriptor_.referencePointId = "Q";
    PortEncoding e;
    e.text(descriptor_.version);
    for (const auto& v : {fixture_.pointB, fixture_.forceB, fixture_.momentAtQBNm, fixture_.windWorldMps})
        for (double x : v)
            e.number(x);
    for (const auto& range : fixture_.domain) {
        if (!(range.lo <= range.hi))
            fail(AeroErrorCode::OutsideDomain, "fixture.domain", "finite ordered bounds required");
        e.number(range.lo);
        e.number(range.hi);
    }
    if (!(fixture_.domain[0].lo > 0) || fixture_.domain[2].lo < 0)
        fail(AeroErrorCode::OutsideDomain, "fixture.domain", "positive speed and nonnegative clearance required");
    canonical_ = std::move(e.bytes);
}

std::unique_ptr<const StagePortProvider> PrescribedAeroStagePort::frozenCopy() const {
    return std::make_unique<PrescribedAeroStagePort>(*this);
}

StagePortContribution PrescribedAeroStagePort::evaluate(const StagePortInput& in) const {
    if (!in.kinematics.Q || in.kinematics.Q->pointId != descriptor_.referencePointId)
        failStage(in, StagePortErrorCode::StageIdentityMismatch, "stage.Q", "missing named body-fixed point");
    const auto& q = *in.kinematics.Q;
    const auto& rotation = in.kinematics.bodyToWorld;
    component::Vector3 relativeB{};
    for (std::size_t j = 0; j < 3; ++j)
        for (std::size_t i = 0; i < 3; ++i)
            relativeB[j] += rotation[3 * i + j] *
                            (q.linearVelocityWorldMps[i] - fixture_.windWorldMps[i]);

    const double roadHeight = in.prescribed.road[0].value;
    for (const auto& road : in.prescribed.road)
        if (road.value != roadHeight)
            failStage(in, StagePortErrorCode::ConditionMismatch, "stage.road", "fixture requires a common horizontal road plane");

    const double horizontal = std::hypot(relativeB[0], relativeB[1]);
    const double speed = std::hypot(horizontal, relativeB[2]);
    if (!(speed > 0))
        failStage(in, StagePortErrorCode::OutOfMap, "stage.U", "relative speed must be positive");
    const std::array<double, 6> query{speed, std::atan2(relativeB[1], relativeB[0]),
                                      q.positionWorldM[2] - roadHeight, in.mechanical[5],
                                      in.mechanical[4], std::atan2(relativeB[2], horizontal)};
    constexpr std::array<const char*, 6> names{"stage.U", "stage.beta", "stage.height",
                                               "stage.pitch", "stage.roll", "stage.alpha"};
    for (std::size_t i = 0; i < query.size(); ++i)
        if (!(query[i] >= fixture_.domain[i].lo && query[i] <= fixture_.domain[i].hi))
            failStage(in, StagePortErrorCode::OutOfMap, names[i], "stage query is outside the declared fixture domain");

    StagePortContribution out;
    out.configurationSha256 = in.configurationSha256;
    out.stageId = in.stageId;
    out.timeS = in.timeS;
    // The fixture imposes a constant body-frame wrench. Its value derivatives
    // vanish within the admitted domain; the mechanical projection handles Q
    // and body orientation, including their state derivatives.
    for (std::size_t i = 0; i < 3; ++i) {
        out.forceB[i].value = fixture_.forceB[i];
        out.momentBNm[i].value = fixture_.momentAtQBNm[i];
    }
    return out;
}

} // namespace vehicle::prototype
