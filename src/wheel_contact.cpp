#include "vehicle/wheel_contact.hpp"
#include "vehicle/common/sha256.hpp"
#include <algorithm>
#include <charconv>
#include <cmath>
#include <limits>
#include <tuple>
#include <utility>

namespace vehicle::wheel_contact {
std::string_view errorCodeName(ErrorCode c) {
    switch (c) {
#define WC_ERROR(n)    \
    case ErrorCode::n: \
        return #n
        WC_ERROR(UnknownSchema);
        WC_ERROR(MissingClosure);
        WC_ERROR(InvalidClosure);
        WC_ERROR(MissingCoefficients);
        WC_ERROR(NonFiniteCoefficient);
        WC_ERROR(MissingSource);
        WC_ERROR(InvalidSource);
        WC_ERROR(InvalidSourceHash);
        WC_ERROR(SourceIdentityMismatch);
        WC_ERROR(MissingKinematics);
        WC_ERROR(InvalidReference);
        WC_ERROR(NonFiniteInput);
        WC_ERROR(InvalidContactFrame);
        WC_ERROR(InvalidContactGeometry);
        WC_ERROR(NonPositiveLoad);
        WC_ERROR(ReverseContactVelocity);
        WC_ERROR(OutOfDomain);
        WC_ERROR(MissingDomain);
        WC_ERROR(ForceEvaluationFailed);
        WC_ERROR(NonFiniteEvaluation);
        WC_ERROR(NonPassiveContact);
#undef WC_ERROR
    }
    throw std::invalid_argument("wheel_contact:InvalidReference:errorCode:unknown error code");
}
WheelContactError::WheelContactError(ErrorCode c, std::string p, std::optional<WheelId> id, std::string reason)
    : std::invalid_argument("wheel_contact:" + std::string(errorCodeName(c)) + ":" + p + ":" + reason), code_(c), path_(std::move(p)), wheelId_(id), reason_(std::move(reason)) {}
namespace {
using Id = std::optional<WheelId>;
[[noreturn]] void fail(ErrorCode c, const std::string& p, Id id, const std::string& why) {
    throw WheelContactError(c, p, id, why);
}
std::string wheelPath(std::size_t i) {
    return "wheels[" + std::to_string(i) + "]";
}
bool blank(std::string_view s) {
    return s.find_first_not_of(" \t\n\r") == std::string_view::npos;
}
void need(const std::string& s, const std::string& p, Id id, ErrorCode c) {
    if (blank(s))
        fail(c, p, id, "缺失");
}
bool hashValid(std::string_view s) {
    return s.size() == 64 && s != std::string(64, '0') && std::all_of(s.begin(), s.end(), [](char c) { return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'); });
}
void hashCheck(const std::string& s, const std::string& p, Id id) {
    need(s, p, id, ErrorCode::MissingSource);
    if (!hashValid(s))
        fail(ErrorCode::InvalidSourceHash, p, id, "expected non-placeholder lowercase SHA256");
}
double finite(double v, const std::string& p, Id id, ErrorCode c) {
    if (!std::isfinite(v))
        fail(c, p, id, "non-finite");
    return v;
}
Vector3 finite(Vector3 v, const std::string& p, Id id, ErrorCode c) {
    for (double x : v)
        finite(x, p, id, c);
    return v;
}
Vector3 add(Vector3 a, Vector3 b) {
    for (std::size_t j = 0; j < 3; ++j)
        a[j] += b[j];
    return a;
}
Vector3 sub(Vector3 a, Vector3 b) {
    for (std::size_t j = 0; j < 3; ++j)
        a[j] -= b[j];
    return a;
}
Vector3 mul(Vector3 a, double s) {
    for (auto& x : a)
        x *= s;
    return a;
}
double dot(Vector3 a, Vector3 b) {
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
}
Vector3 cross(Vector3 a, Vector3 b) {
    return {a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]};
}
struct Field {
    std::string_view name;
    double tire::Parameters::*member;
};
constexpr std::array<Field, 100> fields {{
#define WC_FIELD(n) \
    { #n, &tire::Parameters::n }
    WC_FIELD(PCX1), WC_FIELD(PDX1), WC_FIELD(PDX2), WC_FIELD(PDX3), WC_FIELD(PEX1), WC_FIELD(PEX2), WC_FIELD(PEX3), WC_FIELD(PEX4), WC_FIELD(PKX1), WC_FIELD(PKX2), WC_FIELD(PKX3), WC_FIELD(PHX1), WC_FIELD(PHX2), WC_FIELD(PVX1), WC_FIELD(PVX2),
    WC_FIELD(RBX1), WC_FIELD(RBX2), WC_FIELD(RBX3), WC_FIELD(RCX1), WC_FIELD(REX1), WC_FIELD(REX2), WC_FIELD(RHX1), WC_FIELD(PTX1), WC_FIELD(PTX2), WC_FIELD(PTX3),
    WC_FIELD(PCY1), WC_FIELD(PDY1), WC_FIELD(PDY2), WC_FIELD(PDY3), WC_FIELD(PEY1), WC_FIELD(PEY2), WC_FIELD(PEY3), WC_FIELD(PEY4), WC_FIELD(PKY1), WC_FIELD(PKY2), WC_FIELD(PKY3), WC_FIELD(PHY1), WC_FIELD(PHY2), WC_FIELD(PHY3), WC_FIELD(PVY1), WC_FIELD(PVY2), WC_FIELD(PVY3), WC_FIELD(PVY4),
    WC_FIELD(RBY1), WC_FIELD(RBY2), WC_FIELD(RBY3), WC_FIELD(RCY1), WC_FIELD(REY1), WC_FIELD(REY2), WC_FIELD(RHY1), WC_FIELD(RHY2), WC_FIELD(RVY1), WC_FIELD(RVY2), WC_FIELD(RVY3), WC_FIELD(RVY4), WC_FIELD(RVY5), WC_FIELD(RVY6), WC_FIELD(PTY1), WC_FIELD(PTY2), WC_FIELD(PEY5), WC_FIELD(PKY4), WC_FIELD(PKY5), WC_FIELD(PKY6), WC_FIELD(PKY7), WC_FIELD(PPY1), WC_FIELD(PPY2), WC_FIELD(PPY3), WC_FIELD(PPY4), WC_FIELD(PPY5), WC_FIELD(RBY4),
    WC_FIELD(LFZO), WC_FIELD(LCX), WC_FIELD(LMUX), WC_FIELD(LEX), WC_FIELD(LKX), WC_FIELD(LHX), WC_FIELD(LVX), WC_FIELD(LGAX), WC_FIELD(LCY), WC_FIELD(LMUY), WC_FIELD(LEY), WC_FIELD(LKY), WC_FIELD(LKYG), WC_FIELD(LHY), WC_FIELD(LVY), WC_FIELD(LGAY), WC_FIELD(LTR), WC_FIELD(LRES), WC_FIELD(LGAZ), WC_FIELD(LXAL), WC_FIELD(LYKA), WC_FIELD(LVYKA), WC_FIELD(LS), WC_FIELD(LSGKP), WC_FIELD(LSGAL), WC_FIELD(LGYR), WC_FIELD(LMX), WC_FIELD(LVMX), WC_FIELD(LMY), WC_FIELD(FNOMIN)
#undef WC_FIELD
}};
template <class F>
void domainFields(const ContactDomain& d, F f) {
    f("normalLoadN", d.normalLoadN);
    f("vxMps", d.vxMps);
    f("vyMps", d.vyMps);
    f("omegaRadS", d.omegaRadS);
    f("kappa", d.kappa);
    f("alphaPublicRad", d.alphaPublicRad);
    f("gammaRad", d.gammaRad);
    f("temperatureK", d.temperatureK);
    f("pressurePa", d.pressurePa);
    f("currentLoadedRadiusM", d.currentLoadedRadiusM);
    f("effectiveRadiusM", d.effectiveRadiusM);
}
std::string literal(component::Source s, const std::string& p, Id id) {
    switch (s) {
    case component::Source::OfficialSpec:
    case component::Source::Measured:
    case component::Source::Calibrated:
    case component::Source::Estimated:
    case component::Source::Assumed:
        return std::string(component::sourceName(s));
    }
    fail(ErrorCode::InvalidSource, p, id, "unknown source enum");
}
void sourceCheck(const component::SourceRecord& s, const std::string& p, Id id, const std::string& identity,
                 const std::string& units, const std::string& frame, const std::string& point, const std::string& domain, std::size_t size) {
    if (!s.source)
        fail(ErrorCode::MissingSource, p + ".source", id, "缺失");
    literal(*s.source, p + ".source", id);
    for (const auto& [n, v] : std::initializer_list<std::pair<const char*, const std::string&>>{
             {"sourceReference", s.sourceReference}, {"sourceVersion", s.sourceVersion}, {"applicableIdentity", s.applicableIdentity}, {"originalUnits", s.originalUnits}, {"siUnits", s.siUnits}, {"conversionReference", s.conversionReference}, {"frame", s.frame}, {"referencePoint", s.referencePoint}, {"quantityDefinition", s.quantityDefinition}, {"extractionDate", s.extractionDate}, {"licenseStatus", s.licenseStatus}, {"uncertainty", s.uncertainty}, {"domainReference", s.domainReference}})
        need(v, p + "." + n, id, ErrorCode::MissingSource);
    hashCheck(s.sourceHash, p + ".sourceHash", id);
    if (s.applicableIdentity != identity)
        fail(ErrorCode::SourceIdentityMismatch, p + ".applicableIdentity", id, "identity conflict");
    if (s.siUnits != units)
        fail(ErrorCode::InvalidSource, p + ".siUnits", id, "expected " + units);
    if (s.frame != frame)
        fail(ErrorCode::InvalidReference, p + ".frame", id, "expected " + frame);
    if (s.referencePoint != point)
        fail(ErrorCode::InvalidReference, p + ".referencePoint", id, "expected " + point);
    if (s.domainReference != domain)
        fail(ErrorCode::MissingDomain, p + ".domainReference", id, "unresolved domain");
    if (s.valueRangeSI.size() != size)
        fail(ErrorCode::MissingDomain, p + ".valueRangeSI", id, "missing per-element range");
    for (auto r : s.valueRangeSI)
        if (!std::isfinite(r.lo) || !std::isfinite(r.hi) || r.lo > r.hi)
            fail(ErrorCode::InvalidSource, p + ".valueRangeSI", id, "invalid range");
    if (*s.source == component::Source::Calibrated) {
        if (!s.calibration)
            fail(ErrorCode::MissingSource, p + ".calibration", id, "缺失");
        const auto& c = *s.calibration;
        for (const auto* v : {&c.method, &c.calibrationGroup, &c.holdoutGroup})
            need(*v, p + ".calibration", id, ErrorCode::MissingSource);
        hashCheck(c.calibrationHash, p + ".calibration.calibrationHash", id);
        hashCheck(c.holdoutHash, p + ".calibration.holdoutHash", id);
        if (c.calibrationRuns.empty() || c.holdoutRuns.empty())
            fail(ErrorCode::MissingSource, p + ".calibration", id, "缺失 run groups");
        if (c.calibrationGroup == c.holdoutGroup || c.calibrationHash == c.holdoutHash)
            fail(ErrorCode::InvalidSource, p + ".calibration", id, "shared calibration/holdout source");
        for (const auto& run : c.calibrationRuns) {
            need(run, p + ".calibration", id, ErrorCode::MissingSource);
            if (std::find(c.holdoutRuns.begin(), c.holdoutRuns.end(), run) != c.holdoutRuns.end())
                fail(ErrorCode::InvalidSource, p + ".calibration", id, "shared original run");
        }
        for (const auto& run : c.holdoutRuns)
            need(run, p + ".calibration", id, ErrorCode::MissingSource);
    }
}
void inside(double x, const component::Range& range, const std::string& p, Id id) {
    if (x < range.lo || x > range.hi)
        fail(ErrorCode::OutOfDomain, p, id, "outside declared closed interval");
}
struct Encoding {
    std::map<std::string, std::string> records;
    void text(const std::string& p, const std::string& v) { records.emplace(p, v); }
    void number(const std::string& p, double v) {
        if (v == 0)
            v = 0;
        char buf[64];
        auto r = std::to_chars(buf, buf + sizeof(buf), v, std::chars_format::general, std::numeric_limits<double>::max_digits10);
        if (r.ec != std::errc{})
            fail(ErrorCode::NonFiniteEvaluation, p, std::nullopt, "encoding error");
        text(p, {buf, r.ptr});
    }
    void range(const std::string& p, component::Range r) {
        number(p + ".lo", r.lo);
        number(p + ".hi", r.hi);
    }
    void strings(const std::string& p, const std::vector<std::string>& a) {
        text(p + ".size", std::to_string(a.size()));
        for (std::size_t j = 0; j < a.size(); ++j)
            text(p + "[" + std::to_string(j) + "]", a[j]);
    }
    void source(const std::string& p, const component::SourceRecord& s) {
        text(p + ".presence", "present");
        text(p + ".source", std::string(component::sourceName(*s.source)));
        for (const auto& [n, v] : std::initializer_list<std::pair<const char*, const std::string&>>{
                 {"sourceReference", s.sourceReference}, {"sourceHash", s.sourceHash}, {"sourceVersion", s.sourceVersion}, {"applicableIdentity", s.applicableIdentity}, {"originalUnits", s.originalUnits}, {"siUnits", s.siUnits}, {"conversionReference", s.conversionReference}, {"frame", s.frame}, {"referencePoint", s.referencePoint}, {"quantityDefinition", s.quantityDefinition}, {"extractionDate", s.extractionDate}, {"licenseStatus", s.licenseStatus}, {"uncertainty", s.uncertainty}, {"domainReference", s.domainReference}, {"fixedConstraint", s.fixedConstraint}})
            text(p + "." + n, v);
        text(p + ".valueRangeSI.size", std::to_string(s.valueRangeSI.size()));
        for (std::size_t j = 0; j < s.valueRangeSI.size(); ++j)
            range(p + ".valueRangeSI[" + std::to_string(j) + "]", s.valueRangeSI[j]);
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
    static std::string record(const std::string& p, const std::string& v) { return std::to_string(p.size()) + ":" + p + std::to_string(v.size()) + ":" + v + "\n"; }
};
std::string encode(const ContactDefinition& d) {
    Encoding e;
    e.text("configurationId", d.configurationId);
    if (d.component) {
        e.text("component.configurationSha256", d.component->configurationSha256());
        e.text("component.presence", "present");
    } else {
        e.text("assembly.configurationSha256", d.assembly->configurationSha256());
        e.text("assembly.presence", "prototype-assembly-geometry-1");
    }
    e.text("lowSpeedContract", d.lowSpeedContract);
    e.text("kinematicsContract", d.kinematicsContract);
    e.text("radiusWrenchContract", d.radiusWrenchContract);
    e.text("vEpsilonMps.value.presence", "present");
    e.number("vEpsilonMps.value", *d.vEpsilonMps.value);
    e.source("vEpsilonMps.source", *d.vEpsilonMps.source);
    e.source("kinematicsSource", *d.kinematicsSource);
    e.source("radiusClosureSource", *d.radiusClosureSource);
    for (std::size_t i = 0; i < 4; ++i) {
        const auto p = wheelPath(i);
        const auto& t = *d.wheels[i];
        const auto& domain = *t.domain;
        e.text(p + ".presence", "present");
        e.text(p + ".wheelId", std::to_string(i));
        e.text(p + ".identity", t.identity);
        e.text(p + ".coefficientConvention", t.coefficientConvention);
        e.text(p + ".canonicalSide", t.canonicalSide);
        e.text(p + ".installationWheelIds.size", std::to_string(t.installationWheelIds.size()));
        for (std::size_t j = 0; j < t.installationWheelIds.size(); ++j)
            e.text(p + ".installationWheelIds[" + std::to_string(j) + "]", std::to_string(static_cast<unsigned>(t.installationWheelIds[j])));
        e.text(p + ".model.presence", "present");
        e.text(p + ".model.provenance", t.model->provenance);
        e.text(p + ".model.fileHashFnv1a64", std::to_string(t.model->fileHashFnv1a64));
        e.text(p + ".model.sourceFrame", t.model->sourceFrame);
        e.text(p + ".model.sourceSchema", t.model->sourceSchema);
        for (const auto& f : fields) {
            const auto path = p + ".coefficients." + std::string(f.name);
            e.text(path + ".presence", "present");
            e.number(path, *t.coefficientBindings.at(std::string(f.name)));
        }
        e.source(p + ".source", *t.source);
        e.text(p + ".domain.presence", "present");
        e.text(p + ".domain.domainId", domain.domainId);
        e.text(p + ".domain.version", domain.version);
        e.text(p + ".domain.identity", domain.identity);
        e.text(p + ".domain.evidenceReference", domain.evidenceReference);
        e.text(p + ".domain.evidenceNature", domain.evidenceNature);
        domainFields(domain, [&](const std::string& n, const auto& r) {e.text(p+".domain."+n+".presence","present");e.range(p+".domain."+n,*r); });
    }
    auto bytes = Encoding::record("schema", d.schema);
    for (const auto& [p, v] : e.records)
        bytes += Encoding::record(p, v);
    return bytes;
}
template <class T>
const T& input(const std::optional<T>& v, const std::string& p, Id id) {
    if (!v)
        fail(ErrorCode::MissingKinematics, p, id, "缺失");
    return *v;
}
template <class F>
void wheelInputs(const WheelContactInput& w, const std::string& p, Id id, F f) {
    f(input(w.wheelCenterB, p + ".wheelCenterB", id), p + ".wheelCenterB");
    f(input(w.wheelCenterRateInB, p + ".wheelCenterRateInB", id), p + ".wheelCenterRateInB");
    f(input(w.contactPointB, p + ".contactPointB", id), p + ".contactPointB");
    f(input(w.normalB, p + ".normalB", id), p + ".normalB");
    f(input(w.rollingHeadingB, p + ".rollingHeadingB", id), p + ".rollingHeadingB");
    f(input(w.axleB, p + ".axleB", id), p + ".axleB");
    f(input(w.carrierAngularVelocityB, p + ".carrierAngularVelocityB", id), p + ".carrierAngularVelocityB");
    f(input(w.spinRelativeRadS, p + ".spinRelativeRadS", id), p + ".spinRelativeRadS");
    f(input(w.roadVelocityAtContactB, p + ".roadVelocityAtContactB", id), p + ".roadVelocityAtContactB");
    f(input(w.normalLoadN, p + ".normalLoadN", id), p + ".normalLoadN");
    f(input(w.tireTemperatureK, p + ".tireTemperatureK", id), p + ".tireTemperatureK");
    f(input(w.tirePressurePa, p + ".tirePressurePa", id), p + ".tirePressurePa");
}
} // namespace
const std::string& ContactDefinition::geometryIdentity() const {
    if (component.has_value() == assembly.has_value())
        fail(ErrorCode::InvalidReference, "geometryProvider", std::nullopt, "exactly one v1 or general assembly required");
    if (component)
        return component->definition().identity;
    return std::visit([](const auto& input) -> const std::string& {
        if constexpr (std::is_same_v<std::decay_t<decltype(input)>, prototype::AssemblyDefinition>)
            return input.identity;
        else
            return input.vehicle.definition().identity;
    },
                      assembly->input());
}
double ContactDefinition::loadedRadiusM(std::size_t wheel) const {
    return component ? component->geometry().loadedRadiusM.at(wheel) : assembly.value().wheels().at(wheel).loadedRadiusM;
}
double ContactDefinition::effectiveRadiusM(std::size_t wheel) const {
    return component ? component->geometry().effectiveRadiusM.at(wheel) : assembly.value().wheels().at(wheel).effectiveRadiusM;
}
void bindCoefficient(TireDefinition& d, std::string_view name, double value) {
    auto it = std::find_if(fields.begin(), fields.end(), [&](const auto& f) { return f.name == name; });
    if (it == fields.end())
        fail(ErrorCode::MissingCoefficients, "coefficients." + std::string(name), d.wheelId, "unknown coefficient");
    if (!d.model)
        d.model = tire::TireModel{};
    d.model->parameters.*it->member = value;
    d.coefficientBindings[std::string(name)] = value;
}
FourWheelContact::FourWheelContact(ContactDefinition definition)
    : definition_(std::move(definition)) {
    const auto& d = definition_;
    if (d.schema != configSchema)
        fail(ErrorCode::UnknownSchema, "schema", std::nullopt, "unsupported version");
    need(d.configurationId, "configurationId", std::nullopt, ErrorCode::InvalidReference);
    for (const auto& [p, v, expected] : std::array<std::array<std::string_view, 3>, 3>{{{"lowSpeedContract", d.lowSpeedContract, lowSpeedContract}, {"kinematicsContract", d.kinematicsContract, kinematicsContract}, {"radiusWrenchContract", d.radiusWrenchContract, radiusWrenchContract}}}) {
        if (blank(v))
            fail(ErrorCode::MissingClosure, std::string(p), std::nullopt, "缺失");
        if (v != expected)
            fail(ErrorCode::UnknownSchema, std::string(p), std::nullopt, "unsupported contract");
    }
    if (d.component && d.assembly)
        fail(ErrorCode::InvalidReference, "geometryProvider", std::nullopt, "exactly one v1 or general assembly required");
    if (!d.component && !d.assembly)
        fail(ErrorCode::InvalidReference, "component", std::nullopt, "缺失");
    if (!d.vEpsilonMps.value || !d.vEpsilonMps.source)
        fail(ErrorCode::MissingClosure, "vEpsilonMps", std::nullopt, "缺失");
    if (*d.vEpsilonMps.value != .5)
        fail(ErrorCode::InvalidClosure, "vEpsilonMps", std::nullopt, "must equal fixed 0.5 m/s");
    if (!d.kinematicsSource)
        fail(ErrorCode::MissingClosure, "kinematicsSource", std::nullopt, "缺失");
    if (!d.radiusClosureSource)
        fail(ErrorCode::MissingClosure, "radiusClosureSource", std::nullopt, "缺失");
    const auto& identity = d.geometryIdentity();
    for (const auto& [p, s, u, f, r] : std::array<std::tuple<std::string, const component::SourceRecord*, std::string, std::string, std::string>, 3>{{{"vEpsilonMps.source", &*d.vEpsilonMps.source, "m/s", "C", "contact_reference_line"}, {"kinematicsSource", &*d.kinematicsSource, "1", "B", "quantity_definition"}, {"radiusClosureSource", &*d.radiusClosureSource, "1", "B", "quantity_definition"}}}) {
        sourceCheck(*s, p, std::nullopt, identity, u, f, r, "contact-contract/1", 1);
        if (s->source != component::Source::Assumed)
            fail(ErrorCode::InvalidClosure, p + ".source", std::nullopt, "algorithm assumptions must remain assumed");
    }
    inside(.5, d.vEpsilonMps.source->valueRangeSI[0], "vEpsilonMps", std::nullopt);
    for (std::size_t i = 0; i < 4; ++i) {
        const auto p = wheelPath(i);
        Id id = static_cast<WheelId>(i);
        if (!d.wheels[i])
            fail(ErrorCode::MissingCoefficients, p, id, "缺失 wheel package");
        const auto& t = *d.wheels[i];
        if (!t.wheelId || *t.wheelId != id)
            fail(ErrorCode::InvalidReference, p + ".wheelId", id, "slot mismatch");
        need(t.identity, p + ".identity", id, ErrorCode::MissingSource);
        if (t.canonicalSide != canonicalSide)
            fail(ErrorCode::InvalidSource, p + ".canonicalSide", id, "explicit canonical side required");
        if (t.coefficientConvention != coefficientConvention)
            fail(ErrorCode::InvalidSource, p + ".coefficientConvention", id, "unsupported coefficient convention");
        std::array<bool, 4> seen{};
        for (auto installed : t.installationWheelIds) {
            auto n = static_cast<unsigned>(installed);
            if (n >= 4 || seen[n])
                fail(ErrorCode::InvalidSource, p + ".installationWheelIds", id, "invalid/duplicate wheel");
            seen[n] = true;
        }
        if (!seen[i])
            fail(ErrorCode::SourceIdentityMismatch, p + ".installationWheelIds", id, "not authorized for this slot");
        if (!t.model)
            fail(ErrorCode::MissingCoefficients, p + ".model", id, "缺失");
        for (const auto& f : fields) {
            auto it = t.coefficientBindings.find(std::string(f.name));
            if (it == t.coefficientBindings.end() || !it->second)
                fail(ErrorCode::MissingCoefficients, p + ".coefficients." + std::string(f.name), id, "缺失 explicit binding");
        }
        if (t.coefficientBindings.size() != 100)
            fail(ErrorCode::MissingCoefficients, p + ".coefficients", id, "expected exact100 named fields");
    }
    for (std::size_t i = 0; i < 4; ++i) {
        const auto& t = *d.wheels[i];
        const auto p = wheelPath(i);
        Id id = static_cast<WheelId>(i);
        if (!t.source)
            fail(ErrorCode::MissingSource, p + ".source", id, "缺失");
        if (!t.domain)
            fail(ErrorCode::MissingDomain, p + ".domain", id, "缺失");
        sourceCheck(*t.source, p + ".source", id, t.identity, std::string(coefficientConvention), "C", "P", t.domain->domainId + "/" + t.domain->version, 100);
        if (t.model->provenance != literal(*t.source->source, p + ".source.source", id))
            fail(ErrorCode::InvalidSource, p + ".model.provenance", id, "source mismatch");
        if (t.model->sourceFrame != t.canonicalSide)
            fail(ErrorCode::InvalidSource, p + ".model.sourceFrame", id, "canonical frame mismatch");
        if (t.model->sourceSchema != t.coefficientConvention)
            fail(ErrorCode::InvalidSource, p + ".model.sourceSchema", id, "coefficient schema mismatch");
    }
    for (std::size_t i = 0; i < 4; ++i) {
        const auto& t = *d.wheels[i];
        const auto p = wheelPath(i);
        Id id = static_cast<WheelId>(i);
        std::size_t j = 0;
        for (const auto& f : fields) {
            auto path = p + ".coefficients." + std::string(f.name);
            double v = *t.coefficientBindings.at(std::string(f.name));
            finite(v, path, id, ErrorCode::NonFiniteCoefficient);
            double raw = t.model->parameters.*f.member;
            finite(raw, path, id, ErrorCode::NonFiniteCoefficient);
            if (raw != v)
                fail(ErrorCode::InvalidSource, path, id, "binding/model mismatch");
            inside(v, t.source->valueRangeSI[j++], path, id);
        }
        try {
            tire::validate(*t.model);
        } catch (const std::invalid_argument& e) {
            fail(ErrorCode::ForceEvaluationFailed, p + ".model", id, e.what());
        }
    }
    for (std::size_t i = 0; i < 4; ++i) {
        const auto& domain = *d.wheels[i]->domain;
        const auto p = wheelPath(i) + ".domain";
        Id id = static_cast<WheelId>(i);
        for (const auto& [n, v] : std::initializer_list<std::pair<const char*, const std::string&>>{{"domainId", domain.domainId}, {"version", domain.version}, {"identity", domain.identity}, {"evidenceReference", domain.evidenceReference}, {"evidenceNature", domain.evidenceNature}})
            need(v, p + "." + n, id, ErrorCode::MissingDomain);
        if (domain.identity != d.wheels[i]->identity)
            fail(ErrorCode::SourceIdentityMismatch, p + ".identity", id, "domain identity mismatch");
        domainFields(domain, [&](const std::string& name, const auto& r) {if(!r)fail(ErrorCode::MissingDomain,p+"."+name,id,"缺失");if(!std::isfinite(r->lo)||!std::isfinite(r->hi)||r->lo>r->hi)fail(ErrorCode::OutOfDomain,p+"."+name,id,"invalid finite interval"); });
        if (domain.normalLoadN->lo <= 0 || domain.temperatureK->lo <= 0 || domain.pressurePa->lo <= 0 || domain.currentLoadedRadiusM->lo <= 0 || domain.effectiveRadiusM->lo <= 0 || domain.vxMps->lo < 0)
            fail(ErrorCode::OutOfDomain, p, id, "positive load/temperature/pressure/radii and forward domain required");
        inside(d.effectiveRadiusM(i), *domain.effectiveRadiusM, wheelPath(i) + ".effectiveRadiusM", id);
        inside(d.loadedRadiusM(i), *domain.currentLoadedRadiusM, wheelPath(i) + ".currentLoadedRadiusM", id);
    }
    bytes_ = encode(d);
    hash_ = common::sha256(bytes_);
}
ContactEvaluation FourWheelContact::evaluate(const ContactStage& s) const {
    if (s.configurationSha256 != hash_)
        fail(ErrorCode::InvalidReference, "configurationSha256", std::nullopt, "frozen hash mismatch");
    need(s.stageId, "stageId", std::nullopt, ErrorCode::MissingKinematics);
    const double time = input(s.timeS, "timeS", std::nullopt);
    finite(time, "timeS", std::nullopt, ErrorCode::NonFiniteInput);
    const auto m = input(s.referenceMotion, "referenceMotion", std::nullopt);
    need(m.pointId, "referenceMotion.pointId", std::nullopt, ErrorCode::MissingKinematics);
    const auto a = input(m.pointB, "referenceMotion.pointB", std::nullopt);
    const auto va = input(m.linearVelocityB, "referenceMotion.linearVelocityB", std::nullopt);
    const auto da = input(m.pointRateInB, "referenceMotion.pointRateInB", std::nullopt);
    const auto ob = input(m.bodyAngularVelocityB, "referenceMotion.bodyAngularVelocityB", std::nullopt);
    for (const auto& [v, p] : std::array<std::pair<Vector3, const char*>, 4>{{{a, "pointB"}, {va, "linearVelocityB"}, {da, "pointRateInB"}, {ob, "bodyAngularVelocityB"}}})
        finite(v, std::string("referenceMotion.") + p, std::nullopt, ErrorCode::NonFiniteInput);
    for (std::size_t i = 0; i < 4; ++i) {
        const auto p = wheelPath(i);
        Id id = static_cast<WheelId>(i);
        const auto& w = s.wheels[i];
        if (!w.wheelId)
            fail(ErrorCode::MissingKinematics, p + ".wheelId", id, "缺失");
        if (*w.wheelId != id)
            fail(ErrorCode::InvalidReference, p + ".wheelId", id, "slot mismatch");
        wheelInputs(w, p, id, [&](const auto& v, const std::string& path) { finite(v, path, id, ErrorCode::NonFiniteInput); });
    }
    ContactEvaluation out{s.stageId, hash_, time, {}};
    for (std::size_t i = 0; i < 4; ++i) {
        const auto p = wheelPath(i);
        Id id = static_cast<WheelId>(i);
        const auto& w = s.wheels[i];
        auto& e = out.wheels[i];
        auto geom = [&](const auto& v, const std::string& field) { return finite(v, p + "." + field, id, ErrorCode::InvalidContactGeometry); };
        const auto n = *w.normalB, axle = *w.axleB;
        for (const auto& [v, name] : std::array<std::pair<Vector3, const char*>, 2>{{{n, "normalB"}, {axle, "axleB"}}}) {
            double norm = dot(v, v);
            if (!std::isfinite(norm) || std::abs(norm - 1) > 1e-10)
                fail(ErrorCode::InvalidContactFrame, p + "." + name, id, "expected unit vector");
        }
        auto tangent = geom(sub(*w.rollingHeadingB, mul(n, geom(dot(*w.rollingHeadingB, n), "rollingHeadingB"))), "rollingHeadingB");
        double length = std::hypot(tangent[0], tangent[1], tangent[2]);
        if (!std::isfinite(length) || length < 1e-8)
            fail(ErrorCode::InvalidContactFrame, p + ".rollingHeadingB", id, "degenerate tangent heading");
        auto ex = geom(mul(tangent, 1 / length), "rollingHeadingB"), ey = geom(cross(n, ex), "rollingHeadingB");
        const std::array<Vector3, 3> basis{ex, ey, n};
        for (std::size_t j = 0; j < 3; ++j)
            for (std::size_t k = 0; k < 3; ++k) {
                const double residual = finite(dot(basis[j], basis[k]) - (j == k ? 1. : 0.), p + ".rollingHeadingB", id, ErrorCode::InvalidContactFrame);
                if (std::abs(residual) > 1e-10)
                    fail(ErrorCode::InvalidContactFrame, p + ".rollingHeadingB", id, "contact basis orthogonality residual");
            }
        double alignment = geom(dot(axle, ex), "axleB"), left = geom(dot(axle, ey), "axleB");
        if (std::abs(alignment) > 1e-10 || left <= 0)
            fail(ErrorCode::InvalidContactFrame, p + ".axleB", id, "not nominal left branch perpendicular to heading");
        const auto r = geom(sub(*w.contactPointB, *w.wheelCenterB), "contactPointB");
        const double ell = geom(-dot(n, r), "contactPointB");
        if (ell <= 0)
            fail(ErrorCode::InvalidContactGeometry, p + ".contactPointB", id, "nonpositive loaded radius");
        auto residual = geom(add(r, mul(n, ell)), "contactPointB");
        for (double v : residual)
            if (std::abs(v) > 1e-10)
                fail(ErrorCode::InvalidContactGeometry, p + ".contactPointB", id, "contact not below wheel along normal");
        e.wheelId = *id;
        e.referencePointId = m.pointId;
        e.wheelCenterB = *w.wheelCenterB;
        e.contactPointB = *w.contactPointB;
        e.referencePointB = a;
        e.axleB = axle;
        for (std::size_t j = 0; j < 3; ++j) {
            e.contactToBody[j * 3] = ex[j];
            e.contactToBody[j * 3 + 1] = ey[j];
            e.contactToBody[j * 3 + 2] = n[j];
        }
        e.gammaRad = geom(std::atan2(dot(axle, n), left), "gammaRad");
        e.currentLoadedRadiusM = ell;
        e.effectiveRadiusM = definition_.effectiveRadiusM(i);
        e.wheelCenterVelocityB = geom(add(add(va, geom(cross(ob, geom(sub(*w.wheelCenterB, a), "wheelCenterB")), "wheelCenterVelocityB")), geom(sub(*w.wheelCenterRateInB, da), "wheelCenterVelocityB")), "wheelCenterVelocityB");
        e.qRadS = geom(dot(axle, *w.carrierAngularVelocityB), "qRadS");
        e.spinRelativeRadS = *w.spinRelativeRadS;
        e.omegaRadS = geom(e.spinRelativeRadS + e.qRadS, "omegaRadS");
        const auto perpendicular = geom(sub(*w.carrierAngularVelocityB, mul(axle, e.qRadS)), "carrierAngularVelocityB");
        e.transportVelocityB = geom(add(geom(sub(e.wheelCenterVelocityB, *w.roadVelocityAtContactB), "transportVelocityB"), geom(cross(perpendicular, r), "transportVelocityB")), "transportVelocityB");
        e.vxMps = geom(dot(ex, e.transportVelocityB), "vxMps");
        e.vyMps = geom(dot(ey, e.transportVelocityB), "vyMps");
        e.normalLoadN = *w.normalLoadN;
        e.tireTemperatureK = *w.tireTemperatureK;
        e.tirePressurePa = *w.tirePressurePa;
    }
    for (std::size_t i = 0; i < 4; ++i)
        if (out.wheels[i].normalLoadN <= 0)
            fail(ErrorCode::NonPositiveLoad, wheelPath(i) + ".normalLoadN", static_cast<WheelId>(i), "strictly positive input load required");
    for (std::size_t i = 0; i < 4; ++i)
        if (out.wheels[i].vxMps < 0)
            fail(ErrorCode::ReverseContactVelocity, wheelPath(i) + ".vxMps", static_cast<WheelId>(i), "reverse contact outside forward domain");
    for (std::size_t i = 0; i < 4; ++i) {
        auto& e = out.wheels[i];
        const auto& domain = *definition_.wheels[i]->domain;
        auto p = wheelPath(i);
        Id id = e.wheelId;
        e.denominatorMps = std::max(std::abs(e.vxMps), .5);
        e.slipNumeratorMps = finite(e.effectiveRadiusM * e.omegaRadS - e.vxMps, p + ".slipNumeratorMps", id, ErrorCode::NonFiniteEvaluation);
        e.kappa = finite(e.slipNumeratorMps / e.denominatorMps, p + ".kappa", id, ErrorCode::NonFiniteEvaluation);
        e.alphaPublicRad = std::atan2(-e.vyMps, e.denominatorMps);
        for (const auto& [name, value, range] : std::array<std::tuple<const char*, double, component::Range>, 11>{{{"normalLoadN", e.normalLoadN, *domain.normalLoadN}, {"vxMps", e.vxMps, *domain.vxMps}, {"vyMps", e.vyMps, *domain.vyMps}, {"omegaRadS", e.omegaRadS, *domain.omegaRadS}, {"kappa", e.kappa, *domain.kappa}, {"alphaPublicRad", e.alphaPublicRad, *domain.alphaPublicRad}, {"gammaRad", e.gammaRad, *domain.gammaRad}, {"tireTemperatureK", e.tireTemperatureK, *domain.temperatureK}, {"tirePressurePa", e.tirePressurePa, *domain.pressurePa}, {"currentLoadedRadiusM", e.currentLoadedRadiusM, *domain.currentLoadedRadiusM}, {"effectiveRadiusM", e.effectiveRadiusM, *domain.effectiveRadiusM}}})
            inside(value, range, p + "." + name, id);
    }
    for (std::size_t i = 0; i < 4; ++i) {
        auto& e = out.wheels[i];
        const auto& w = s.wheels[i];
        const auto p = wheelPath(i);
        Id id = e.wheelId;
        try {
            e.forceC = tire::evaluate(*definition_.wheels[i]->model, e.normalLoadN, e.kappa, e.alphaPublicRad, e.gammaRad);
        } catch (const std::invalid_argument& error) {
            fail(ErrorCode::ForceEvaluationFailed, p + ".forceC", id, error.what());
        }
        auto checked = [&](const auto& value, const std::string& field) { return finite(value, p + "." + field, id, ErrorCode::NonFiniteEvaluation); };
        checked(e.forceC.FxN, "forceC.FxN");
        checked(e.forceC.FyN, "forceC.FyN");
        const auto& matrix = e.contactToBody;
        Vector3 ex{matrix[0], matrix[3], matrix[6]}, ey{matrix[1], matrix[4], matrix[7]};
        e.tangentialForceB = checked(add(mul(ex, e.forceC.FxN), mul(ey, e.forceC.FyN)), "tangentialForceB");
        const double couple = checked((e.currentLoadedRadiusM * std::cos(e.gammaRad) - e.effectiveRadiusM) * e.forceC.FxN, "radiusCoupleBNm");
        e.radiusCoupleBNm = checked(mul(e.axleB, couple), "radiusCoupleBNm");
        e.momentAtWheelCenterBNm = checked(add(checked(cross(sub(e.contactPointB, e.wheelCenterB), e.tangentialForceB), "momentAtWheelCenterBNm"), e.radiusCoupleBNm), "momentAtWheelCenterBNm");
        e.momentAtReferenceBNm = checked(add(checked(cross(checked(sub(e.contactPointB, a), "momentAtReferenceBNm"), e.tangentialForceB), "momentAtReferenceBNm"), e.radiusCoupleBNm), "momentAtReferenceBNm");
        e.tauSpinNm = checked(dot(e.axleB, e.momentAtWheelCenterBNm), "tauSpinNm");
        const auto rotor = checked(add(*w.carrierAngularVelocityB, mul(e.axleB, e.spinRelativeRadS)), "rotorAngularVelocityB");
        e.radiusCouplePowerW = checked(dot(e.radiusCoupleBNm, rotor), "radiusCouplePowerW");
        e.wheelPowerW = checked(checked(dot(e.tangentialForceB, e.wheelCenterVelocityB), "wheelPowerW") + checked(dot(e.momentAtWheelCenterBNm, *w.carrierAngularVelocityB), "wheelPowerW") + checked(e.tauSpinNm * e.spinRelativeRadS, "wheelPowerW"), "wheelPowerW");
        e.roadPowerW = checked(dot(e.tangentialForceB, *w.roadVelocityAtContactB), "roadPowerW");
        e.relativePowerW = checked(e.wheelPowerW - e.roadPowerW, "relativePowerW");
        e.dissipationW = checked(checked(e.forceC.FxN * e.slipNumeratorMps, "dissipationW") - checked(e.forceC.FyN * e.vyMps, "dissipationW"), "dissipationW");
        if (e.dissipationW < -1e-10)
            fail(ErrorCode::NonPassiveContact, p + ".dissipationW", id, "steady contact creates unmodelled energy");
    }
    return out;
}
} // namespace vehicle::wheel_contact
