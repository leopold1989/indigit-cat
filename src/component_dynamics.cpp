#include "vehicle/component_dynamics.hpp"
#include "vehicle/common/sha256.hpp"
#include <algorithm>
#include <charconv>
#include <cmath>
#include <limits>
#include <type_traits>
#include <utility>

namespace vehicle::component_dynamics {
std::string_view errorCodeName(ErrorCode code) {
    switch (code) {
#define PE(n)          \
    case ErrorCode::n: \
        return #n
        PE(MissingParameter);
        PE(MissingSource);
        PE(MissingDomain);
        PE(InvalidSource);
        PE(InvalidUnits);
        PE(InvalidParameter);
        PE(InvalidDomain);
        PE(InvalidProgram);
        PE(UnknownContract);
        PE(ConfigurationMismatch);
        PE(UnmappableAeroReference);
        PE(UnsupportedPlanarReduction);
        PE(InvalidSupportBalance);
        PE(InvalidInertia);
        PE(NonFiniteInput);
        PE(NonFiniteForce);
        PE(NonFiniteEvaluation);
        PE(StageOutsideDomain);
        PE(ContactFailure);
        PE(BrakeZeroEventRequired);
        PE(InvalidTargetTime);
        PE(StepExhausted);
        PE(PowerResidual);
        PE(AngularMomentumResidual);
#undef PE
    }
    throw std::invalid_argument("component_dynamics:unknown error code");
}
PlanarError::PlanarError(ErrorCode c, std::string p, std::string why, ErrorContext context, std::optional<WheelId> wheel, std::optional<wheel_contact::ErrorCode> upstream)
    : std::invalid_argument("component_dynamics:" + std::string(errorCodeName(c)) + ":" + p + ":" + why), code_(c), path_(std::move(p)), reason_(std::move(why)), context_(std::move(context)), wheel_(wheel), upstream_(upstream) {}
namespace {
[[noreturn]] void fail(ErrorCode c, const std::string& path, const std::string& reason, const ErrorContext& ctx = {}, std::optional<WheelId> wheel = {}) {
    throw PlanarError(c, path, reason, ctx, wheel);
}
bool blank(std::string_view s) {
    return s.find_first_not_of(" \t\r\n") == std::string_view::npos;
}
void need(std::string_view v, const std::string& p, ErrorCode code = ErrorCode::MissingParameter, const ErrorContext& ctx = {}) {
    if (blank(v))
        fail(code, p, "缺失", ctx);
}
template <class T>
T given(const std::optional<T>& v, const std::string& p, ErrorCode code = ErrorCode::MissingParameter, const ErrorContext& ctx = {}) {
    if (!v)
        fail(code, p, "缺失", ctx);
    return *v;
}
double finite(double v, const std::string& p, ErrorCode code = ErrorCode::NonFiniteInput, const ErrorContext& ctx = {}) {
    if (!std::isfinite(v))
        fail(code, p, "non-finite", ctx);
    return v;
}
Vector3 finite(Vector3 v, const std::string& p, ErrorCode code = ErrorCode::NonFiniteInput, const ErrorContext& ctx = {}) {
    for (double x : v)
        finite(x, p, code, ctx);
    return v;
}
bool hashValid(std::string_view s) {
    return s.size() == 64 && s != std::string(64, '0') && std::all_of(s.begin(), s.end(), [](char c) { return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'); });
}
Vector3 add(Vector3 a, Vector3 b) {
    return {a[0] + b[0], a[1] + b[1], a[2] + b[2]};
}
Vector3 sub(Vector3 a, Vector3 b) {
    return {a[0] - b[0], a[1] - b[1], a[2] - b[2]};
}
Vector3 mul(Vector3 a, double s) {
    return {a[0] * s, a[1] * s, a[2] * s};
}
double dot(Vector3 a, Vector3 b) {
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
}
Vector3 cross(Vector3 a, Vector3 b) {
    return {a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]};
}
Vector3 matvec(const Tensor3& m, Vector3 v) {
    Vector3 r{};
    for (std::size_t j = 0; j < 3; ++j)
        for (std::size_t k = 0; k < 3; ++k)
            r[j] += m[j * 3 + k] * v[k];
    return r;
}
Vector3 rotate(Vector3 v, double angle) {
    const double c = std::cos(angle), s = std::sin(angle);
    return {c * v[0] - s * v[1], s * v[0] + c * v[1], v[2]};
}
void inside(double value, Range r, const std::string& p, const ErrorContext& ctx = {}, ErrorCode code = ErrorCode::StageOutsideDomain) {
    finite(value, p, ErrorCode::NonFiniteEvaluation, ctx);
    if (value < r.lo || value > r.hi)
        fail(code, p, "outside declared closed interval", ctx);
}
void sourceCheck(const SourceRecord& s, const std::string& p, const std::string& identity, const std::string& unit, const std::string& domain, const std::string& frame = "B", const std::string& point = "quantity_definition", std::size_t count = 1) {
    if (!s.source)
        fail(ErrorCode::MissingSource, p + ".source", "缺失");
    switch (*s.source) {
    case component::Source::OfficialSpec:
    case component::Source::Measured:
    case component::Source::Calibrated:
    case component::Source::Estimated:
    case component::Source::Assumed:
        break;
    default:
        fail(ErrorCode::InvalidSource, p + ".source", "unknown source enum");
    }
    for (const auto& [n, v] : std::initializer_list<std::pair<const char*, const std::string&>>{{"sourceReference", s.sourceReference}, {"sourceHash", s.sourceHash}, {"applicableIdentity", s.applicableIdentity}, {"sourceVersion", s.sourceVersion}, {"originalUnits", s.originalUnits}, {"siUnits", s.siUnits}, {"conversionReference", s.conversionReference}, {"frame", s.frame}, {"referencePoint", s.referencePoint}, {"quantityDefinition", s.quantityDefinition}, {"extractionDate", s.extractionDate}, {"licenseStatus", s.licenseStatus}, {"uncertainty", s.uncertainty}, {"domainReference", s.domainReference}})
        need(v, p + "." + n, ErrorCode::MissingSource);
    if (!hashValid(s.sourceHash))
        fail(ErrorCode::InvalidSource, p + ".sourceHash", "invalid lowercase SHA256");
    if (s.applicableIdentity != identity)
        fail(ErrorCode::InvalidSource, p + ".applicableIdentity", "identity mismatch");
    if (s.siUnits != unit)
        fail(ErrorCode::InvalidUnits, p + ".siUnits", "expected " + unit);
    if (s.frame != frame)
        fail(ErrorCode::InvalidUnits, p + ".frame", "expected " + frame);
    if (s.referencePoint != point)
        fail(ErrorCode::InvalidUnits, p + ".referencePoint", "expected " + point);
    if (s.domainReference != domain)
        fail(ErrorCode::MissingDomain, p + ".domainReference", "unresolved domain");
    if (s.valueRangeSI.size() != count)
        fail(ErrorCode::MissingDomain, p + ".valueRangeSI", "missing per-element ranges");
    for (auto r : s.valueRangeSI)
        if (!std::isfinite(r.lo) || !std::isfinite(r.hi) || r.lo > r.hi)
            fail(ErrorCode::InvalidDomain, p + ".valueRangeSI", "invalid interval");
    if (*s.source == component::Source::Calibrated) {
        const auto& c = given(s.calibration, p + ".calibration", ErrorCode::MissingSource);
        need(c.method, p + ".calibration.method", ErrorCode::MissingSource);
        need(c.calibrationGroup, p + ".calibration.calibrationGroup", ErrorCode::MissingSource);
        need(c.holdoutGroup, p + ".calibration.holdoutGroup", ErrorCode::MissingSource);
        if (!hashValid(c.calibrationHash) || !hashValid(c.holdoutHash) || c.calibrationHash == c.holdoutHash || c.calibrationGroup == c.holdoutGroup || c.calibrationRuns.empty() || c.holdoutRuns.empty())
            fail(ErrorCode::InvalidSource, p + ".calibration", "invalid independent holdout");
        for (auto& run : c.calibrationRuns) {
            need(run, p + ".calibration", ErrorCode::MissingSource);
            if (std::find(c.holdoutRuns.begin(), c.holdoutRuns.end(), run) != c.holdoutRuns.end())
                fail(ErrorCode::InvalidSource, p + ".calibration", "shared original run");
        }
        for (auto& run : c.holdoutRuns)
            need(run, p + ".calibration", ErrorCode::MissingSource);
    }
}
template <class F>
void domainFields(const PlanarDomain& d, F f) {
    f("timeS", d.timeS);
    f("vxBodyMps", d.vxBodyMps);
    f("vyBodyMps", d.vyBodyMps);
    f("yawRateRadS", d.yawRateRadS);
    f("spinRelativeRadS", d.spinRelativeRadS);
    f("steerRad", d.steerRad);
    f("XWorldM", d.XWorldM);
    f("YWorldM", d.YWorldM);
    f("yawUnwrappedRad", d.yawUnwrappedRad);
    f("wheelAngleRelativeRad", d.wheelAngleRelativeRad);
    f("driveTorqueNm", d.driveTorqueNm);
    f("brakeMagnitudeNm", d.brakeMagnitudeNm);
    f("aeroForceComponentN", d.aeroForceComponentN);
    f("aeroMomentComponentNm", d.aeroMomentComponentNm);
}
template <class F>
void solverFields(const DP54Settings& d, F f) {
    f("relativeTolerance", d.relativeTolerance);
    f("positionAbsoluteToleranceM", d.positionAbsoluteToleranceM);
    f("angleAbsoluteToleranceRad", d.angleAbsoluteToleranceRad);
    f("linearVelocityAbsoluteToleranceMps", d.linearVelocityAbsoluteToleranceMps);
    f("angularVelocityAbsoluteToleranceRadS", d.angularVelocityAbsoluteToleranceRadS);
    f("workAbsoluteToleranceJ", d.workAbsoluteToleranceJ);
    f("initialInternalStepS", d.initialInternalStepS);
    f("maxInternalStepS", d.maxInternalStepS);
    f("safetyFactor", d.safetyFactor);
    f("minimumFactor", d.minimumFactor);
    f("maximumFactor", d.maximumFactor);
}
struct Encoding {
    std::map<std::string, std::string> fields;
    void text(const std::string& p, const std::string& v) { fields.emplace(p, v); }
    void number(const std::string& p, double v) {
        if (v == 0)
            v = 0;
        finite(v, p, ErrorCode::NonFiniteEvaluation);
        char b[64];
        auto r = std::to_chars(b, b + 64, v, std::chars_format::general, std::numeric_limits<double>::max_digits10);
        if (r.ec != std::errc{})
            fail(ErrorCode::NonFiniteEvaluation, p, "encoding failed");
        text(p, {b, r.ptr});
    }
    void vector(const std::string& p, Vector3 v) {
        for (std::size_t i = 0; i < 3; ++i)
            number(p + "[" + std::to_string(i) + "]", v[i]);
    }
    void range(const std::string& p, Range r) {
        number(p + ".lo", r.lo);
        number(p + ".hi", r.hi);
    }
    void strings(const std::string& p, const std::vector<std::string>& v) {
        text(p + ".size", std::to_string(v.size()));
        for (std::size_t i = 0; i < v.size(); ++i)
            text(p + "[" + std::to_string(i) + "]", v[i]);
    }
    void source(const std::string& p, const SourceRecord& s) {
        text(p + ".presence", "present");
        text(p + ".source", std::string(component::sourceName(*s.source)));
        for (const auto& [n, v] : std::initializer_list<std::pair<const char*, const std::string&>>{{"sourceReference", s.sourceReference}, {"sourceHash", s.sourceHash}, {"applicableIdentity", s.applicableIdentity}, {"sourceVersion", s.sourceVersion}, {"originalUnits", s.originalUnits}, {"siUnits", s.siUnits}, {"conversionReference", s.conversionReference}, {"frame", s.frame}, {"referencePoint", s.referencePoint}, {"quantityDefinition", s.quantityDefinition}, {"extractionDate", s.extractionDate}, {"licenseStatus", s.licenseStatus}, {"uncertainty", s.uncertainty}, {"domainReference", s.domainReference}, {"fixedConstraint", s.fixedConstraint}})
            text(p + "." + n, v);
        text(p + ".valueRangeSI.size", std::to_string(s.valueRangeSI.size()));
        for (std::size_t i = 0; i < s.valueRangeSI.size(); ++i)
            range(p + ".valueRangeSI[" + std::to_string(i) + "]", s.valueRangeSI[i]);
        text(p + ".calibration.presence", s.calibration ? "present" : "absent");
        if (s.calibration) {
            const auto& c = *s.calibration;
            auto q = p + ".calibration";
            text(q + ".method", c.method);
            text(q + ".calibrationGroup", c.calibrationGroup);
            text(q + ".calibrationHash", c.calibrationHash);
            strings(q + ".calibrationRuns", c.calibrationRuns);
            text(q + ".holdoutGroup", c.holdoutGroup);
            text(q + ".holdoutHash", c.holdoutHash);
            strings(q + ".holdoutRuns", c.holdoutRuns);
        }
    }
    template <class T>
    void parameter(const std::string& p, const Parameter<T>& v) {
        text(p + ".value.presence", "present");
        if constexpr (std::is_same_v<T, double>)
            number(p + ".value", *v.value);
        else
            vector(p + ".value", *v.value);
        source(p + ".source", *v.source);
    }
    std::string bytes(const std::string& schema) const {
        auto record = [](const std::string& p, const std::string& v) { return std::to_string(p.size()) + ":" + p + std::to_string(v.size()) + ":" + v + "\n"; };
        auto result = record("schema", schema);
        for (auto& [p, v] : fields)
            result += record(p, v);
        return result;
    }
};
constexpr std::array<const char*, 4> names{"FL", "FR", "RL", "RR"};
wheel_contact::FourWheelContact makeContact(const PlanarDefinition& d) {
    try {
        const auto& contact = given(d.contact, "contact");
        if (contact.assembly)
            throw PlanarError(ErrorCode::UnsupportedPlanarReduction, "contact.assembly", "planar mode requires v1 geometry");
        return wheel_contact::FourWheelContact(contact);
    } catch (const wheel_contact::WheelContactError& e) {
        throw PlanarError(ErrorCode::ContactFailure, "contact." + e.fieldPath(), e.reason(), {}, e.wheelId(), e.code());
    }
}
template <class T>
T checkParameter(const Parameter<T>& p, const std::string& path, const std::string& identity, const std::string& unit, const std::string& domain, const std::string& frame = "B") {
    auto value = given(p.value, path + ".value");
    const auto& s = given(p.source, path + ".source", ErrorCode::MissingSource);
    std::size_t count = 1;
    if constexpr (!std::is_same_v<T, double>)
        count = 3;
    sourceCheck(s, path + ".source", identity, unit, domain, frame, "quantity_definition", count);
    finite(value, path + ".value");
    if constexpr (std::is_same_v<T, double>)
        inside(value, s.valueRangeSI[0], path);
    else
        for (std::size_t j = 0; j < 3; ++j)
            inside(value[j], s.valueRangeSI[j], path);
    return value;
}
} // namespace
FourWheelPlanar::FourWheelPlanar(PlanarDefinition d)
    : definition_(std::move(d)), contact_(makeContact(definition_)) {
    const auto& v = definition_;
    const auto& cv = *v.contact->component;
    const auto& id = cv.definition().identity;
    if (v.schema != configSchema)
        fail(ErrorCode::UnknownContract, "schema", "unsupported contract");
    if (v.reductionContract != reductionContract)
        fail(ErrorCode::UnknownContract, "reductionContract", "unsupported contract");
    if (v.otherMechanicalLosses != otherMechanicalLosses)
        fail(ErrorCode::UnknownContract, "otherMechanicalLosses", "unsupported contract");
    need(v.configurationId, "configurationId");
    const auto& domain = given(v.domain, "domain", ErrorCode::MissingDomain);
    need(domain.version, "domain.version", ErrorCode::MissingDomain);
    sourceCheck(domain.source, "domain.source", id, std::string(domainUnits), domain.version, "B/W", "quantity_definition", 14);
    std::size_t di = 0;
    domainFields(domain, [&](const std::string& n, const auto& optional) {auto r=given(optional,"domain."+n,ErrorCode::MissingDomain);if(!std::isfinite(r.lo)||!std::isfinite(r.hi)||r.lo>r.hi)fail(ErrorCode::InvalidDomain,"domain."+n,"invalid range");inside(r.lo,domain.source.valueRangeSI[di],"domain."+n);inside(r.hi,domain.source.valueRangeSI[di++],"domain."+n); });
    sourceCheck(v.reductionSource, "reductionSource", id, "1", domain.version);
    need(v.reductionSource.fixedConstraint, "reductionSource.fixedConstraint", ErrorCode::MissingSource);
    if (v.reductionSource.source != component::Source::Assumed)
        fail(ErrorCode::InvalidSource, "reductionSource.source", "ideal planar reduction is assumed");
    const double g = checkParameter(v.gravityMps2, "gravityMps2", id, "m/s^2", domain.version, "W");
    if (g <= 0)
        fail(ErrorCode::InvalidParameter, "gravityMps2", "must be positive");
    const auto& settings = given(v.solver, "solver");
    if (settings.integratorContract != integratorContract)
        fail(ErrorCode::UnknownContract, "solver.integratorContract", "unsupported");
    sourceCheck(settings.source, "solver.source", id, std::string(solverUnits), domain.version, "B/W", "quantity_definition", 13);
    std::size_t si = 0;
    solverFields(settings, [&](const std::string& n, const auto& optional) {double value=finite(given(optional,"solver."+n),"solver."+n);if(value<=0)fail(ErrorCode::InvalidParameter,"solver."+n,"must be positive");inside(value,settings.source.valueRangeSI[si++],"solver."+n); });
    for (const auto& [n, x] : std::array<std::pair<const char*, const std::optional<unsigned>*>, 2>{{{"maxTrials", &settings.maxTrials}, {"maxConsecutiveRejected", &settings.maxConsecutiveRejected}}}) {
        const auto value = given(*x, std::string("solver.") + n);
        if (value == 0 || value > (std::string_view(n) == "maxTrials" ? 4096u : 20u))
            fail(ErrorCode::InvalidParameter, std::string("solver.") + n, "budget outside fixed upper bound");
        inside(value, settings.source.valueRangeSI[si++], std::string("solver.") + n);
    }
    if (*settings.initialInternalStepS > *settings.maxInternalStepS || *settings.safetyFactor != .9 || *settings.minimumFactor != .1 || *settings.maximumFactor != 2)
        fail(ErrorCode::InvalidParameter, "solver", "step/profile controls inconsistent");
    const auto& geometry = cv.geometry();
    const auto& mass = cv.massProperties();
    mass_ = mass.totalMassKg.value;
    inertia_ = mass.sprungInertiaAtCgKgM2;
    auto parallel = [&](double m, Vector3 p) {const double rr=dot(p,p);for(std::size_t j=0;j<3;++j)for(std::size_t k=0;k<3;++k)inertia_[j*3+k]+=m*((j==k?rr:0)-p[j]*p[k]); };
    parallel(mass.sprungKg, sub(geometry.sprungCgM.value, geometry.totalCgM));
    double support = 0, mx = 0, my = 0;
    for (std::size_t i = 0; i < 4; ++i) {
        auto p = "wheels[" + std::to_string(i) + "]";
        const auto& w = v.wheels[i];
        if (!w.wheelId || *w.wheelId != static_cast<WheelId>(i))
            fail(ErrorCode::InvalidParameter, p + ".wheelId", "slot mismatch");
        const double steer = checkParameter(w.steerRad, p + ".steerRad", id, "rad", domain.version);
        inside(steer, *domain.steerRad, p + ".steerRad");
        if (std::abs(steer) > .15)
            fail(ErrorCode::UnsupportedPlanarReduction, p + ".steerRad", "fixed steering outside planar reduction");
        const double n = checkParameter(w.normalLoadN, p + ".normalLoadN", id, "N", domain.version), t = checkParameter(w.temperatureK, p + ".temperatureK", id, "K", domain.version), pressure = checkParameter(w.pressurePa, p + ".pressurePa", id, "Pa", domain.version);
        const auto road = checkParameter(w.roadVelocityWorldMps, p + ".roadVelocityWorldMps", id, "m/s", domain.version, "W");
        if (n <= 0 || t <= 0 || pressure <= 0)
            fail(ErrorCode::InvalidParameter, p, "positive N/T/P required");
        if (road[2] != 0)
            fail(ErrorCode::UnsupportedPlanarReduction, p + ".roadVelocityWorldMps", "vertical road unsupported");
        const auto offset = *cv.definition().wheels[i].unsprungCgFromCenterM.value;
        if (offset[0] != 0 || offset[1] != 0)
            fail(ErrorCode::UnsupportedPlanarReduction, p + ".unsprungCgFromCenterM", "xy offset incompatible with fixed planar reduction");
        const auto& cd = *contact_.definition().wheels[i]->domain;
        inside(n, *cd.normalLoadN, p + ".normalLoadN");
        inside(t, *cd.temperatureK, p + ".temperatureK");
        inside(pressure, *cd.pressurePa, p + ".pressurePa");
        Tensor3 rotation{std::cos(steer), -std::sin(steer), 0, std::sin(steer), std::cos(steer), 0, 0, 0, 1};
        const auto& iu = mass.lockedInertiaAtUnsprungCgKgM2[i];
        for (std::size_t j = 0; j < 3; ++j)
            for (std::size_t k = 0; k < 3; ++k)
                for (std::size_t a = 0; a < 3; ++a)
                    for (std::size_t b = 0; b < 3; ++b)
                        inertia_[j * 3 + k] += rotation[j * 3 + a] * iu[a * 3 + b] * rotation[k * 3 + b];
        parallel(mass.unsprungKg[i], sub(geometry.unsprungCgM[i], geometry.totalCgM));
        support += n;
        mx += geometry.contactPointM[i][0] * n;
        my += geometry.contactPointM[i][1] * n;
    }
    iz_ = inertia_[8];
    for (double x : inertia_)
        finite(x, "lockedInertia", ErrorCode::NonFiniteEvaluation);
    if (iz_ <= 0 || std::abs(iz_ - mass.totalLockedInertiaAtCgKgM2.value[8]) / std::max(1., std::abs(iz_)) > 1e-10)
        fail(ErrorCode::InvalidInertia, "lockedInertia.zz", "inconsistent fixed-steer inertia");
    const double forceScale = std::max(1., mass_ * g), momentScale = std::max({1., mass_ * g * geometry.wheelbaseM.value, mass_ * g * geometry.frontTrackM, mass_ * g * geometry.rearTrackM});
    if (!std::isfinite(forceScale) || !std::isfinite(momentScale))
        fail(ErrorCode::NonFiniteEvaluation, "supportBalance", "overflow");
    if (std::abs(support - mass_ * g) / forceScale > 1e-10 || std::abs(mx) / momentScale > 1e-10 || std::abs(my) / momentScale > 1e-10)
        fail(ErrorCode::InvalidSupportBalance, "wheels.normalLoadN", "reference force/moment imbalance");
    const auto& program = given(v.program, "program");
    if (program.version != loadProgramContract)
        fail(ErrorCode::UnknownContract, "program.version", "unsupported");
    sourceCheck(program.source, "program.source", id, "1", domain.version);
    if (program.knots.size() < 2)
        fail(ErrorCode::InvalidProgram, "program.knots", "need two knots");
    std::map<std::string, std::pair<std::string, std::size_t>> quantities{{"timeS", {"s", 1}}, {"aero.pointB", {"m", 3}}, {"aero.forceB", {"N", 3}}, {"aero.momentAtPointBNm", {"N*m", 3}}};
    for (auto n : names) {
        quantities[std::string("driveTorqueNm.") + n] = {"N*m", 1};
        quantities[std::string("brakeMagnitudeNm.") + n] = {"N*m", 1};
    }
    if (program.quantitySources.size() != quantities.size())
        fail(ErrorCode::InvalidProgram, "program.quantitySources", "exact quantity keys required");
    const auto& firstAero = given(program.knots.front().aero, "program.knots[0].aero");
    need(firstAero.referencePointId, "program.aero.referencePointId", ErrorCode::UnmappableAeroReference);
    for (auto& [key, meta] : quantities) {
        auto it = program.quantitySources.find(key);
        if (it == program.quantitySources.end())
            fail(ErrorCode::MissingSource, "program.quantitySources." + key, "缺失");
        sourceCheck(it->second, "program.quantitySources." + key, id, meta.first, domain.version, key == "timeS" ? "W" : "B", key.starts_with("aero.") ? firstAero.referencePointId : "quantity_definition", meta.second);
    }
    double previous = -std::numeric_limits<double>::infinity();
    for (std::size_t index = 0; index < program.knots.size(); ++index) {
        const auto& k = program.knots[index];
        auto p = "program.knots[" + std::to_string(index) + "]";
        double time = finite(given(k.timeS, p + ".timeS"), p + ".timeS");
        if (time <= previous)
            fail(ErrorCode::InvalidProgram, p + ".timeS", "not strictly increasing");
        previous = time;
        inside(time, *domain.timeS, p + ".timeS");
        inside(time, program.quantitySources.at("timeS").valueRangeSI[0], p + ".timeS");
        for (std::size_t i = 0; i < 4; ++i) {
            double t = finite(given(k.driveTorqueNm[i], p + ".driveTorqueNm[" + std::to_string(i) + "]"), p + ".driveTorqueNm"), b = finite(given(k.brakeMagnitudeNm[i], p + ".brakeMagnitudeNm[" + std::to_string(i) + "]"), p + ".brakeMagnitudeNm");
            if (b < 0)
                fail(ErrorCode::InvalidProgram, p + ".brakeMagnitudeNm", "negative braking");
            inside(t, *domain.driveTorqueNm, p + ".driveTorqueNm");
            inside(b, *domain.brakeMagnitudeNm, p + ".brakeMagnitudeNm");
            inside(t, program.quantitySources.at(std::string("driveTorqueNm.") + names[i]).valueRangeSI[0], p + ".driveTorqueNm");
            inside(b, program.quantitySources.at(std::string("brakeMagnitudeNm.") + names[i]).valueRangeSI[0], p + ".brakeMagnitudeNm");
        }
        const auto& aero = given(k.aero, p + ".aero");
        auto mode = given(aero.mode, p + ".aero.mode");
        if (mode != AeroMode::Disabled && mode != AeroMode::PrescribedWrench)
            fail(ErrorCode::InvalidProgram, p + ".aero.mode", "unknown mode");
        auto point = finite(given(aero.pointB, p + ".aero.pointB", ErrorCode::UnmappableAeroReference), p + ".aero.pointB"), f = finite(given(aero.forceB, p + ".aero.forceB"), p + ".aero.forceB"), m = finite(given(aero.momentAtPointBNm, p + ".aero.momentAtPointBNm"), p + ".aero.momentAtPointBNm");
        if (aero.referencePointId != firstAero.referencePointId || aero.mode != firstAero.mode || point != given(firstAero.pointB, "program.aero.pointB", ErrorCode::UnmappableAeroReference))
            fail(ErrorCode::InvalidProgram, p + ".aero", "reference/mode changed");
        for (std::size_t j = 0; j < 3; ++j) {
            inside(f[j], *domain.aeroForceComponentN, p + ".aero.forceB");
            inside(m[j], *domain.aeroMomentComponentNm, p + ".aero.momentAtPointBNm");
            inside(point[j], program.quantitySources.at("aero.pointB").valueRangeSI[j], p + ".aero.pointB");
            inside(f[j], program.quantitySources.at("aero.forceB").valueRangeSI[j], p + ".aero.forceB");
            inside(m[j], program.quantitySources.at("aero.momentAtPointBNm").valueRangeSI[j], p + ".aero.momentAtPointBNm");
            if (mode == AeroMode::Disabled && (f[j] != 0 || m[j] != 0))
                fail(ErrorCode::InvalidProgram, p + ".aero", "disabled wrench must be explicit zero");
        }
    }
    Encoding e;
    e.text("configurationId", v.configurationId);
    for (const auto* p : {"contact.presence", "domain.presence", "program.presence", "solver.presence"})
        e.text(p, "present");
    e.text("reductionContract", v.reductionContract);
    e.text("otherMechanicalLosses", v.otherMechanicalLosses);
    e.source("reductionSource", v.reductionSource);
    e.text("contact.configurationSha256", contact_.configurationSha256());
    e.text("contact.canonicalBytes", contact_.canonicalBytes());
    e.parameter("gravityMps2", v.gravityMps2);
    e.text("domain.version", domain.version);
    e.source("domain.source", domain.source);
    domainFields(domain, [&](const std::string& n, const auto& r) { e.range("domain." + n, *r); });
    e.text("solver.integratorContract", settings.integratorContract);
    e.source("solver.source", settings.source);
    solverFields(settings, [&](const std::string& n, const auto& value) { e.number("solver." + n, *value); });
    e.number("solver.maxTrials", *settings.maxTrials);
    e.number("solver.maxConsecutiveRejected", *settings.maxConsecutiveRejected);
    for (std::size_t i = 0; i < 4; ++i) {
        auto p = "wheels[" + std::to_string(i) + "]";
        auto& w = v.wheels[i];
        e.number(p + ".wheelId", i);
        e.parameter(p + ".steerRad", w.steerRad);
        e.parameter(p + ".normalLoadN", w.normalLoadN);
        e.parameter(p + ".temperatureK", w.temperatureK);
        e.parameter(p + ".pressurePa", w.pressurePa);
        e.parameter(p + ".roadVelocityWorldMps", w.roadVelocityWorldMps);
    }
    e.text("program.version", program.version);
    e.source("program.source", program.source);
    e.number("program.knots.size", program.knots.size());
    for (auto& [key, value] : program.quantitySources)
        e.source("program.quantitySources." + key, value);
    for (std::size_t j = 0; j < program.knots.size(); ++j) {
        auto p = "program.knots[" + std::to_string(j) + "]";
        auto& k = program.knots[j];
        e.number(p + ".timeS", *k.timeS);
        for (std::size_t i = 0; i < 4; ++i) {
            e.number(p + ".driveTorqueNm[" + std::to_string(i) + "]", *k.driveTorqueNm[i]);
            e.number(p + ".brakeMagnitudeNm[" + std::to_string(i) + "]", *k.brakeMagnitudeNm[i]);
        }
        auto& a = *k.aero;
        e.text(p + ".aero.mode", *a.mode == AeroMode::Disabled ? "Disabled" : "PrescribedWrench");
        e.text(p + ".aero.referencePointId", a.referencePointId);
        e.vector(p + ".aero.pointB", *a.pointB);
        e.vector(p + ".aero.forceB", *a.forceB);
        e.vector(p + ".aero.momentAtPointBNm", *a.momentAtPointBNm);
    }
    bytes_ = e.bytes(std::string(configSchema));
    hash_ = common::sha256(bytes_);
}
double FourWheelPlanar::kinetic(const std::array<double, 19>& y, const ErrorContext& context) const {
    double k = .5 * mass_ * (y[0] * y[0] + y[1] * y[1]) + .5 * iz_ * y[2] * y[2];
    for (std::size_t i = 0; i < 4; ++i)
        k += .5 * definition_.contact->component->massProperties().spinInertiaKgM2[i] * y[10 + i] * y[10 + i];
    return finite(k, "kineticEnergyJ", ErrorCode::NonFiniteEvaluation, context);
}
void FourWheelPlanar::validateState(const PlanarState& s, const ErrorContext& ctx) const {
    if (s.configurationSha256 != hash_ || !hashValid(s.initialStateSha256))
        fail(ErrorCode::ConfigurationMismatch, "state.configurationSha256/initialStateSha256", "state identity mismatch", ctx);
    finite(s.timeS, "state.timeS", ErrorCode::NonFiniteInput, ctx);
    finite(s.KrefJ, "state.KrefJ", ErrorCode::NonFiniteInput, ctx);
    if (s.KrefJ < 0)
        fail(ErrorCode::InvalidParameter, "state.KrefJ", "negative reference kinetic energy", ctx);
    for (std::size_t i = 0; i < 19; ++i)
        finite(s.y[i], "state.y[" + std::to_string(i) + "]", ErrorCode::NonFiniteInput, ctx);
    const auto& d = *definition_.domain;
    inside(s.timeS, *d.timeS, "state.timeS", ctx);
    inside(s.y[0], *d.vxBodyMps, "state.vxBodyMps", ctx);
    inside(s.y[1], *d.vyBodyMps, "state.vyBodyMps", ctx);
    inside(s.y[2], *d.yawRateRadS, "state.yawRateRadS", ctx);
    inside(s.y[3], *d.XWorldM, "state.XWorldM", ctx);
    inside(s.y[4], *d.YWorldM, "state.YWorldM", ctx);
    inside(s.y[5], *d.yawUnwrappedRad, "state.yawUnwrappedRad", ctx);
    for (std::size_t i = 0; i < 4; ++i) {
        inside(s.y[6 + i], *d.wheelAngleRelativeRad, "state.wheelAngleRelativeRad[" + std::to_string(i) + "]", ctx);
        inside(s.y[10 + i], *d.spinRelativeRadS, "state.spinRelativeRadS[" + std::to_string(i) + "]", ctx);
    }
    if (s.y[17] < -1e-10 || s.y[18] < -1e-10)
        fail(ErrorCode::InvalidParameter, "state.dissipation", "negative cumulative dissipation", ctx);
}
LoadKnot FourWheelPlanar::sample(double time, const ErrorContext& ctx) const {
    const auto& knots = definition_.program->knots;
    if (time < *knots.front().timeS || time > *knots.back().timeS)
        fail(ErrorCode::StageOutsideDomain, "program.timeS", "no program extrapolation", ctx);
    auto hi = std::lower_bound(knots.begin(), knots.end(), time, [](const auto& k, double t) { return *k.timeS < t; });
    if (hi != knots.end() && *hi->timeS == time)
        return *hi;
    const auto& b = *hi;
    const auto& a = *(hi - 1);
    const double f = static_cast<double>((static_cast<long double>(time) - *a.timeS) / (static_cast<long double>(*b.timeS) - *a.timeS));
    LoadKnot k = a;
    k.timeS = time;
    auto lerp = [&](double x, double y) { return finite(std::lerp(x, y, f), "program.interpolation", ErrorCode::NonFiniteEvaluation, ctx); };
    for (std::size_t i = 0; i < 4; ++i) {
        k.driveTorqueNm[i] = lerp(*a.driveTorqueNm[i], *b.driveTorqueNm[i]);
        k.brakeMagnitudeNm[i] = lerp(*a.brakeMagnitudeNm[i], *b.brakeMagnitudeNm[i]);
    }
    for (std::size_t j = 0; j < 3; ++j) {
        (*k.aero->forceB)[j] = lerp((*a.aero->forceB)[j], (*b.aero->forceB)[j]);
        (*k.aero->momentAtPointBNm)[j] = lerp((*a.aero->momentAtPointBNm)[j], (*b.aero->momentAtPointBNm)[j]);
    }
    return k;
}
PlanarState FourWheelPlanar::initialize(const PlanarInitial& p) const {
    PlanarState s;
    s.configurationSha256 = hash_;
    s.timeS = given(p.timeS, "initial.timeS");
    s.y = {given(p.vxBodyMps, "initial.vxBodyMps"), given(p.vyBodyMps, "initial.vyBodyMps"), given(p.yawRateRadS, "initial.yawRateRadS"), given(p.XWorldM, "initial.XWorldM"), given(p.YWorldM, "initial.YWorldM"), given(p.yawUnwrappedRad, "initial.yawUnwrappedRad")};
    Encoding e;
    e.text("configurationSha256", hash_);
    e.number("timeS", finite(s.timeS, "initial.timeS"));
    for (std::size_t i = 0; i < 4; ++i) {
        s.y[6 + i] = given(p.wheelAngleRelativeRad[i], "initial.wheelAngleRelativeRad[" + std::to_string(i) + "]");
        s.y[10 + i] = given(p.spinRelativeRadS[i], "initial.spinRelativeRadS[" + std::to_string(i) + "]");
    }
    for (std::size_t i = 0; i < 14; ++i)
        e.number("y[" + std::to_string(i) + "]", finite(s.y[i], "initial.y[" + std::to_string(i) + "]"));
    s.initialStateSha256 = common::sha256(e.bytes("component-planar-initial-1"));
    s.KrefJ = kinetic(s.y, {"", "", "initialize", hash_, s.timeS});
    (void)evaluate(s, "initialize");
    return s;
}
PlanarStage FourWheelPlanar::evaluate(const PlanarState& s, std::string stageId) const {
    return evaluateAt(s, {"", "", std::move(stageId), hash_, s.timeS});
}
PlanarStage FourWheelPlanar::evaluateAt(const PlanarState& s, ErrorContext ctx) const {
    ctx.timeS = s.timeS;
    ctx.configurationSha256 = hash_;
    need(ctx.stageId, "stageId", ErrorCode::MissingParameter, ctx);
    validateState(s, ctx);
    PlanarStage e;
    e.configurationSha256 = hash_;
    e.stageId = ctx.stageId;
    e.timeS = s.timeS;
    e.load = sample(s.timeS, ctx);
    const auto& g = definition_.contact->component->geometry();
    const auto& mass = definition_.contact->component->massProperties();
    const auto& y = s.y;
    wheel_contact::ContactStage input;
    input.configurationSha256 = contact_.configurationSha256();
    input.stageId = ctx.stageId;
    input.timeS = s.timeS;
    input.referenceMotion = wheel_contact::ReferenceMotion{"G0-planar-total", g.totalCgM, Vector3{y[0], y[1], 0}, Vector3{0, 0, 0}, Vector3{0, 0, y[2]}};
    for (std::size_t i = 0; i < 4; ++i) {
        const auto& w = definition_.wheels[i];
        double delta = *w.steerRad.value;
        input.wheels[i] = wheel_contact::WheelContactInput{static_cast<WheelId>(i), g.wheelCenterM[i], Vector3{0, 0, 0}, g.contactPointM[i], Vector3{0, 0, 1}, Vector3{std::cos(delta), std::sin(delta), 0}, Vector3{-std::sin(delta), std::cos(delta), 0}, Vector3{0, 0, y[2]}, y[10 + i], rotate(*w.roadVelocityWorldMps.value, -y[5]), *w.normalLoadN.value, *w.temperatureK.value, *w.pressurePa.value};
    }
    try {
        e.contact = contact_.evaluate(input);
    } catch (const wheel_contact::WheelContactError& upstream) {
        auto code = upstream.code() == wheel_contact::ErrorCode::ForceEvaluationFailed || upstream.code() == wheel_contact::ErrorCode::NonFiniteEvaluation ? ErrorCode::NonFiniteForce : ErrorCode::ContactFailure;
        throw PlanarError(code, "contact." + upstream.fieldPath(), upstream.reason(), ctx, upstream.wheelId(), upstream.code());
    }
    const auto& aero = *e.load.aero;
    Vector3 normalMoment{}, spinMomentum{}, spinMomentumRate{};
    double sumN = 0;
    for (std::size_t i = 0; i < 4; ++i) {
        auto& w = e.contact.wheels[i];
        e.spinRelativeRadS[i] = w.spinRelativeRadS;
        e.omegaAbsoluteRadS[i] = w.omegaRadS;
        e.totalForceB = add(e.totalForceB, w.tangentialForceB);
        e.totalMomentAtGBNm = add(e.totalMomentAtGBNm, w.momentAtReferenceBNm);
        e.roadPowerW += w.roadPowerW;
        e.contactDissipationW += w.dissipationW;
        const double t = *e.load.driveTorqueNm[i], b = *e.load.brakeMagnitudeNm[i], spin = y[10 + i];
        const double brakeTorque = spin == 0 ? 0 : -std::copysign(b, spin);
        e.rhs[6 + i] = spin;
        e.rhs[10 + i] = (t + brakeTorque + w.tauSpinNm) / mass.spinInertiaKgM2[i];
        e.sourcePowerW += t * spin;
        e.brakeDissipationW += b * std::abs(spin);
        sumN += w.normalLoadN;
        normalMoment = add(normalMoment, cross(sub(g.contactPointM[i], g.totalCgM), Vector3{0, 0, w.normalLoadN}));
        spinMomentum = add(spinMomentum, mul(w.axleB, mass.spinInertiaKgM2[i] * spin));
        spinMomentumRate = add(spinMomentumRate, mul(w.axleB, mass.spinInertiaKgM2[i] * e.rhs[10 + i]));
    }
    e.aeroMomentAtGBNm = add(*aero.momentAtPointBNm, cross(sub(*aero.pointB, g.totalCgM), *aero.forceB));
    e.totalForceB = add(e.totalForceB, *aero.forceB);
    e.totalMomentAtGBNm = add(e.totalMomentAtGBNm, e.aeroMomentAtGBNm);
    e.aeroPowerW = dot(*aero.forceB, Vector3{y[0], y[1], 0}) + e.aeroMomentAtGBNm[2] * y[2];
    e.rhs[0] = y[2] * y[1] + e.totalForceB[0] / mass_;
    e.rhs[1] = -y[2] * y[0] + e.totalForceB[1] / mass_;
    e.rhs[2] = e.totalMomentAtGBNm[2] / iz_;
    auto world = rotate({y[0], y[1], 0}, y[5]);
    e.rhs[3] = world[0];
    e.rhs[4] = world[1];
    e.rhs[5] = y[2];
    e.rhs[14] = e.sourcePowerW;
    e.rhs[15] = e.aeroPowerW;
    e.rhs[16] = e.roadPowerW;
    e.rhs[17] = e.contactDissipationW;
    e.rhs[18] = e.brakeDissipationW;
    e.kineticEnergyJ = kinetic(y, ctx);
    double kdot = mass_ * (y[0] * e.rhs[0] + y[1] * e.rhs[1]) + iz_ * y[2] * e.rhs[2];
    for (std::size_t i = 0; i < 4; ++i)
        kdot += mass.spinInertiaKgM2[i] * y[10 + i] * e.rhs[10 + i];
    e.energyDerivativeResidualW = kdot - e.sourcePowerW - e.aeroPowerW - e.roadPowerW + e.contactDissipationW + e.brakeDissipationW;
    e.angularMomentumB = add(matvec(inertia_, {0, 0, y[2]}), spinMomentum);
    e.angularMomentumRateB = add(add(matvec(inertia_, {0, 0, e.rhs[2]}), spinMomentumRate), cross(Vector3{0, 0, y[2]}, e.angularMomentumB));
    const auto external = add(e.totalMomentAtGBNm, normalMoment);
    e.lockMomentBNm = sub(e.angularMomentumRateB, external);
    e.lockForceZN = mass_ * (*definition_.gravityMps2.value) - sumN - (*aero.forceB)[2];
    e.angularMomentumZResidualNm = e.lockMomentBNm[2];
    e.lockPowerW = e.lockMomentBNm[2] * y[2];
    for (double x : e.rhs)
        finite(x, "rhs", ErrorCode::NonFiniteEvaluation, ctx);
    for (auto v : {e.totalForceB, e.totalMomentAtGBNm, e.aeroMomentAtGBNm, e.lockMomentBNm, e.angularMomentumB, e.angularMomentumRateB})
        finite(v, "stage.wrench", ErrorCode::NonFiniteEvaluation, ctx);
    for (double x : {e.energyDerivativeResidualW, e.lockForceZN, e.lockPowerW, e.angularMomentumZResidualNm})
        finite(x, "stage.audit", ErrorCode::NonFiniteEvaluation, ctx);
    const double powerScale = std::max({1., std::abs(kdot), std::abs(e.sourcePowerW), std::abs(e.aeroPowerW), std::abs(e.roadPowerW), std::abs(e.contactDissipationW), std::abs(e.brakeDissipationW)});
    if (std::abs(e.energyDerivativeResidualW) / powerScale > 1e-10)
        fail(ErrorCode::PowerResidual, "energyDerivativeResidualW", "stage budget mismatch", ctx);
    if (std::abs(e.angularMomentumZResidualNm) / std::max({1., std::abs(external[2]), std::abs(e.angularMomentumRateB[2])}) > 1e-10)
        fail(ErrorCode::AngularMomentumResidual, "lockMomentBNm.z", "locked yaw residual", ctx);
    return e;
}
DP54Trial FourWheelPlanar::trial(const PlanarState& s, double h, std::string trialId) const {
    return trialAt(s, h, trialId, "");
}
DP54Trial FourWheelPlanar::trialAt(const PlanarState& start, double h, const std::string& id, const std::string& request) const {
    ErrorContext ctx{request, id, id + "/start", hash_, start.timeS};
    need(id, "trialId", ErrorCode::MissingParameter, ctx);
    validateState(start, ctx);
    const auto& cfg = *definition_.solver;
    finite(h, "hS", ErrorCode::NonFiniteInput, ctx);
    if (h <= 0 || h > *cfg.maxInternalStepS)
        fail(ErrorCode::InvalidParameter, "hS", "outside frozen step range", ctx);
    const double end = finite(start.timeS + h, "trial.timeS", ErrorCode::NonFiniteEvaluation, ctx);
    if (end <= start.timeS)
        fail(ErrorCode::StepExhausted, "hS", "no representable progress", ctx);
    auto next = std::find_if(definition_.program->knots.begin(), definition_.program->knots.end(), [&](const auto& k) { return *k.timeS > start.timeS; });
    if (next == definition_.program->knots.end() || end > *next->timeS)
        fail(ErrorCode::InvalidTargetTime, "hS", "trial crosses program knot/end", ctx);
    constexpr double c[]{0, 1. / 5, 3. / 10, 4. / 5, 8. / 9, 1, 1};
    constexpr double a[7][7]{{}, {1. / 5}, {3. / 40, 9. / 40}, {44. / 45, -56. / 15, 32. / 9}, {19372. / 6561, -25360. / 2187, 64448. / 6561, -212. / 729}, {9017. / 3168, -355. / 33, 46732. / 5247, 49. / 176, -5103. / 18656}, {35. / 384, 0, 500. / 1113, 125. / 192, -2187. / 6784, 11. / 84}};
    constexpr double b5[]{35. / 384, 0, 500. / 1113, 125. / 192, -2187. / 6784, 11. / 84, 0}, b4[]{5179. / 57600, 0, 7571. / 16695, 393. / 640, -92097. / 339200, 187. / 2100, 1. / 40};
    DP54Trial result;
    result.hS = h;
    auto brakeCheck = [&](const PlanarState& s, const ErrorContext& context) {auto load=sample(s.timeS,context);for(std::size_t i=0;i<4;++i)if(*load.brakeMagnitudeNm[i]>0&&(start.y[10+i]==0||s.y[10+i]==0||std::signbit(start.y[10+i])!=std::signbit(s.y[10+i])))fail(ErrorCode::BrakeZeroEventRequired,"state.spinRelativeRadS["+std::to_string(i)+"]","brake zero event requires explicit location/restart",context,static_cast<WheelId>(i)); };
    for (std::size_t i = 0; i < 7; ++i) {
        PlanarState stage = start;
        stage.timeS = c[i] == 1 ? end : start.timeS + c[i] * h;
        for (std::size_t j = 0; j < 19; ++j) {
            double change = 0;
            for (std::size_t k = 0; k < i; ++k)
                change += a[i][k] * result.stages[k].rhs[j];
            stage.y[j] = finite(start.y[j] + h * change, "trial.y", ErrorCode::NonFiniteEvaluation, ctx);
        }
        ctx.stageId = id + "/stage-" + std::to_string(i);
        ctx.timeS = stage.timeS;
        brakeCheck(stage, ctx);
        result.stages[i] = evaluateAt(stage, ctx);
    }
    result.state5 = start;
    result.state4 = start;
    result.state5.timeS = end;
    result.state4.timeS = end;
    for (std::size_t j = 0; j < 19; ++j) {
        double v5 = 0, v4 = 0;
        for (std::size_t i = 0; i < 7; ++i) {
            v5 += b5[i] * result.stages[i].rhs[j];
            v4 += b4[i] * result.stages[i].rhs[j];
        }
        result.y5[j] = finite(start.y[j] + h * v5, "trial.y5", ErrorCode::NonFiniteEvaluation, ctx);
        result.y4[j] = finite(start.y[j] + h * v4, "trial.y4", ErrorCode::NonFiniteEvaluation, ctx);
        result.state5.y[j] = result.y5[j];
        result.state4.y[j] = result.y4[j];
    }
    ctx.timeS = end;
    ctx.stageId = id + "/candidate5";
    brakeCheck(result.state5, ctx);
    (void)evaluateAt(result.state5, ctx);
    ctx.stageId = id + "/candidate4";
    brakeCheck(result.state4, ctx);
    (void)evaluateAt(result.state4, ctx);
    for (std::size_t j = 0; j < 19; ++j) {
        double atol = j < 2 ? *cfg.linearVelocityAbsoluteToleranceMps : (j == 2 || (j >= 10 && j < 14)) ? *cfg.angularVelocityAbsoluteToleranceRadS
                                                                    : (j == 3 || j == 4)                ? *cfg.positionAbsoluteToleranceM
                                                                    : j >= 14                           ? *cfg.workAbsoluteToleranceJ
                                                                                                        : *cfg.angleAbsoluteToleranceRad;
        const bool increment = (j >= 3 && j < 10) || j >= 14;
        double scale = increment ? std::max(std::abs(result.y5[j] - start.y[j]), std::abs(result.y4[j] - start.y[j])) : std::max({std::abs(start.y[j]), std::abs(result.y5[j]), std::abs(result.y4[j])});
        double denominator = finite(atol + *cfg.relativeTolerance * scale, "trial.errorDenominator", ErrorCode::NonFiniteEvaluation, ctx);
        double error = finite(std::abs(result.y5[j] - result.y4[j]) / denominator, "trial.errorNorm", ErrorCode::NonFiniteEvaluation, ctx);
        result.errorNorm = std::max(result.errorNorm, error);
    }
    return result;
}
PlanarAdvance FourWheelPlanar::advance(const PlanarState& start, AdvanceRequest request) const {
    ErrorContext ctx{request.requestId, "", "advance", hash_, start.timeS};
    need(request.requestId, "requestId", ErrorCode::MissingParameter, ctx);
    validateState(start, ctx);
    const double target = finite(given(request.targetTimeS, "targetTimeS", ErrorCode::MissingParameter, ctx), "targetTimeS", ErrorCode::NonFiniteInput, ctx);
    if (target <= start.timeS || target > *definition_.program->knots.back().timeS || target > definition_.domain->timeS->hi)
        fail(ErrorCode::InvalidTargetTime, "targetTimeS", "outside future program/domain", ctx);
    PlanarAdvance result;
    result.finalState = start;
    result.minInternalStepS = std::numeric_limits<double>::infinity();
    const auto& cfg = *definition_.solver;
    double h = *cfg.initialInternalStepS;
    unsigned consecutive = 0;
    while (result.finalState.timeS < target) {
        auto& state = result.finalState;
        ctx.timeS = state.timeS;
        if (result.totalTrials >= *cfg.maxTrials)
            fail(ErrorCode::StepExhausted, "solver.maxTrials", "request trial budget exhausted", ctx);
        double boundary = target;
        for (const auto& k : definition_.program->knots)
            if (*k.timeS > state.timeS) {
                boundary = std::min(boundary, *k.timeS);
                break;
            }
        const double remaining = boundary - state.timeS;
        h = std::min({h, *cfg.maxInternalStepS, remaining});
        const auto id = request.requestId + "/trial-" + std::to_string(result.totalTrials);
        const auto candidate = trialAt(state, h, id, request.requestId);
        ++result.totalTrials;
        result.minInternalStepS = std::min(result.minInternalStepS, h);
        result.maxErrorNorm = std::max(result.maxErrorNorm, candidate.errorNorm);
        double factor = candidate.errorNorm == 0 ? *cfg.maximumFactor : std::clamp(*cfg.safetyFactor * std::pow(candidate.errorNorm, -.2), *cfg.minimumFactor, *cfg.maximumFactor);
        if (candidate.errorNorm <= 1) {
            state = candidate.state5;
            if (h == remaining)
                state.timeS = boundary;
            ++result.acceptedInternalSteps;
            consecutive = 0;
        } else {
            ++result.rejectedTrials;
            ++consecutive;
            if (consecutive >= *cfg.maxConsecutiveRejected)
                fail(ErrorCode::StepExhausted, "solver.maxConsecutiveRejected", "consecutive rejection budget exhausted", {request.requestId, id, "error-control", hash_, state.timeS});
            factor = std::min(1., factor);
        }
        h = finite(h * factor, "solver.nextInternalStepS", ErrorCode::NonFiniteEvaluation, ctx);
    }
    result.endpointStage = evaluateAt(result.finalState, {request.requestId, "", "endpoint", hash_, target});
    for (std::size_t i = 0; i < 5; ++i)
        result.intervalIntegralsJ[i] = finite(result.finalState.y[14 + i] - start.y[14 + i], "intervalIntegralsJ", ErrorCode::NonFiniteEvaluation, ctx);
    return result;
}
MechanicsModel selectMechanics(std::string_view schema) {
    if (schema == configSchema)
        return MechanicsModel::PlanarFixed;
    if (schema == component_suspension::configSchema)
        return MechanicsModel::GuidedFull14;
    throw PlanarError(ErrorCode::UnknownContract, "mechanics.schema", "explicit supported model required");
}
MechanicalSolver makeMechanicalSolver(MechanicsModel model, MechanicalDefinition definition) {
    if (model == MechanicsModel::PlanarFixed && std::holds_alternative<PlanarDefinition>(definition))
        return FourWheelPlanar(std::get<PlanarDefinition>(std::move(definition)));
    if (model == MechanicsModel::GuidedFull14 && std::holds_alternative<component_suspension::FullDefinition>(definition))
        return component_suspension::SevenVerticalVehicle(std::get<component_suspension::FullDefinition>(std::move(definition)));
    throw PlanarError(ErrorCode::ConfigurationMismatch, "mechanics.definition", "selected model and definition disagree");
}
MechanicalSnapshot mechanicalSnapshot(const FourWheelPlanar& model, const PlanarState& state) {
    auto stage = model.evaluate(state, "mechanical-snapshot");
    MechanicalSnapshot s;
    s.model = MechanicsModel::PlanarFixed;
    s.configurationSha256 = state.configurationSha256;
    s.initialStateSha256 = state.initialStateSha256;
    s.timeS = state.timeS;
    s.yawUnwrappedRad = state.y[5];
    s.yawRateRadS = state.y[2];
    s.totalCgPositionWorldM = {state.y[3], state.y[4], model.definition().contact->component->geometry().totalCgHeightM};
    s.totalCgYawVelocityMps = {state.y[0], state.y[1], 0};
    s.spinRelativeRadS = stage.spinRelativeRadS;
    s.omegaAbsoluteRadS = stage.omegaAbsoluteRadS;
    for (std::size_t i = 0; i < 4; ++i)
        s.normalLoadN[i] = stage.contact.wheels[i].normalLoadN;
    return s;
}
MechanicalSnapshot mechanicalSnapshot(const component_suspension::SevenVerticalVehicle& model, const component_suspension::FullState& state) {
    auto stage = model.evaluate(state, "mechanical-snapshot");
    MechanicalSnapshot s;
    s.model = MechanicsModel::GuidedFull14;
    s.configurationSha256 = state.configurationSha256;
    s.initialStateSha256 = state.initialStateSha256;
    s.timeS = state.timeS;
    s.yawUnwrappedRad = state.y[2];
    s.yawRateRadS = state.y[16];
    s.totalCgPositionWorldM = stage.kinematics.G.positionWorldM;
    s.totalCgYawVelocityMps = rotate(Vector3{state.y[14], state.y[15], 0}, -state.y[2]);
    s.spinRelativeRadS = stage.spinRelativeRadS;
    s.omegaAbsoluteRadS = stage.omegaAbsoluteRadS;
    s.normalLoadN = stage.normalLoadN;
    s.sprungPositionWorldM = stage.kinematics.S.positionWorldM;
    s.rollRad = state.y[4];
    s.pitchRad = state.y[5];
    return s;
}
} // namespace vehicle::component_dynamics
