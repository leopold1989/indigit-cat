#include "vehicle/component_vehicle.hpp"
#include "vehicle/common/sha256.hpp"
#include <algorithm>
#include <charconv>
#include <cmath>
#include <limits>
#include <type_traits>
#include <utility>

namespace vehicle::component {
std::string_view errorCodeName(ErrorCode code) {
    switch (code) {
#define COMPONENT_ERROR(name) \
    case ErrorCode::name:     \
        return #name
        COMPONENT_ERROR(UnknownSchema);
        COMPONENT_ERROR(MissingParameter);
        COMPONENT_ERROR(MissingSource);
        COMPONENT_ERROR(MissingDomain);
        COMPONENT_ERROR(MissingInertiaReference);
        COMPONENT_ERROR(UnknownSource);
        COMPONENT_ERROR(InvalidSourceHash);
        COMPONENT_ERROR(SourceIdentityMismatch);
        COMPONENT_ERROR(InvalidSource);
        COMPONENT_ERROR(InvalidUnits);
        COMPONENT_ERROR(InvalidReference);
        COMPONENT_ERROR(NonFiniteParameter);
        COMPONENT_ERROR(InvalidParameter);
        COMPONENT_ERROR(InvalidDomain);
        COMPONENT_ERROR(OutOfParameterDomain);
        COMPONENT_ERROR(InvalidGeometry);
        COMPONENT_ERROR(InvalidMass);
        COMPONENT_ERROR(InvalidInertia);
        COMPONENT_ERROR(IllConditionedInertia);
        COMPONENT_ERROR(InertiaCheckFailed);
        COMPONENT_ERROR(InconsistentGeometry);
        COMPONENT_ERROR(InconsistentMass);
        COMPONENT_ERROR(InconsistentInertia);
        COMPONENT_ERROR(DerivedOverflow);
        COMPONENT_ERROR(UnmappableField);
#undef COMPONENT_ERROR
    }
    throw std::invalid_argument("component:InvalidParameter:errorCode:unknown error code");
}
ComponentError::ComponentError(ErrorCode code, std::string path, std::string reason)
    : std::invalid_argument("component:" + std::string(errorCodeName(code)) + ":" + path + ":" + reason),
      code_(code), fieldPath_(std::move(path)) {}
namespace {
[[noreturn]] void fail(ErrorCode code, const std::string& path, const std::string& reason) {
    throw ComponentError(code, path, reason);
}
bool blank(std::string_view text) {
    return text.empty() || text.find_first_not_of(" \t\r\n") == std::string_view::npos;
}
void required(const std::string& text, const std::string& path, ErrorCode code) {
    if (blank(text))
        fail(code, path, "缺失");
}
bool validHash(const std::string& h) {
    return h.size() == 64 && h != std::string(64, '0') && std::all_of(h.begin(), h.end(), [](char c) { return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'); });
}
void hashCheck(const std::string& h, const std::string& path) {
    required(h, path, ErrorCode::MissingSource);
    if (!validHash(h))
        fail(ErrorCode::InvalidSourceHash, path, "expected non-placeholder lowercase SHA256");
}
double finite(double x, const std::string& path, ErrorCode code = ErrorCode::DerivedOverflow) {
    if (!std::isfinite(x))
        fail(code, path, "non-finite");
    return x;
}
bool close(double calc, double ref) {
    return std::isfinite(calc) && std::isfinite(ref) && std::abs(calc - ref) / std::max(std::abs(ref), 1.) <= 1e-10;
}
std::string wp(std::size_t i) {
    return "wheels[" + std::to_string(i) + "].";
}
template <class T, class F>
void elements(const T& value, F f) {
    if constexpr (std::is_same_v<T, double>)
        f(value, std::size_t{0});
    else
        for (std::size_t i = 0; i < value.size(); ++i)
            f(value[i], i);
}
template <class F>
void parameters(const VehicleDefinition& d, F f) {
    f(d.geometry.aM, "geometry.aM", "m", "quantity_definition");
    f(d.geometry.bM, "geometry.bM", "m", "quantity_definition");
    f(d.geometry.frontTrackM, "geometry.frontTrackM", "m", "quantity_definition");
    f(d.geometry.rearTrackM, "geometry.rearTrackM", "m", "quantity_definition");
    f(d.geometry.totalCgHeightM, "geometry.totalCgHeightM", "m", "quantity_definition");
    f(d.mass.sprungKg, "mass.sprungKg", "kg", "quantity_definition");
    f(d.mass.sprungInertiaAtCgKgM2, "mass.sprungInertiaAtCgKgM2", "kg*m^2", "S0");
    for (std::size_t i = 0; i < 4; ++i) {
        const auto& w = d.wheels[i];
        const auto p = wp(i), n = std::to_string(i);
        f(w.unsprungKg, p + "unsprungKg", "kg", "quantity_definition");
        f(w.loadedRadiusM, p + "loadedRadiusM", "m", "quantity_definition");
        f(w.effectiveRadiusM, p + "effectiveRadiusM", "m", "quantity_definition");
        f(w.unsprungCgFromCenterM, p + "unsprungCgFromCenterM", "m", "W_" + n);
        f(w.lockedInertiaAtUnsprungCgKgM2, p + "lockedInertiaAtUnsprungCgKgM2", "kg*m^2", "U0_" + n);
        f(w.spinInertiaKgM2, p + "spinInertiaKgM2", "kg*m^2", "W_" + n + "_axis_positive_Y");
    }
    const auto& a = d.assertions;
    const auto optional = [&](const auto& v, const std::string& p, const std::string& u, const std::string& r) {if(v) f(*v,p,u,r); };
    optional(a.wheelbaseM, "assertions.wheelbaseM", "m", "quantity_definition");
    optional(a.frontStaticLoadFraction, "assertions.frontStaticLoadFraction", "1", "quantity_definition");
    optional(a.totalMassKg, "assertions.totalMassKg", "kg", "quantity_definition");
    optional(a.sprungCgM, "assertions.sprungCgM", "m", "O");
    optional(a.totalCgM, "assertions.totalCgM", "m", "O");
    optional(a.totalLockedInertiaAtCgKgM2, "assertions.totalLockedInertiaAtCgKgM2", "kg*m^2", "G0");
    for (std::size_t i = 0; i < 4; ++i) {
        const auto n = "[" + std::to_string(i) + "]";
        optional(a.wheelCenterM[i], "assertions.wheelCenterM" + n, "m", "O");
        optional(a.contactPointM[i], "assertions.contactPointM" + n, "m", "O");
        optional(a.unsprungCgM[i], "assertions.unsprungCgM" + n, "m", "O");
    }
}
void calibrationCheck(const SourceRecord& s, const std::string& path, SourcePolicy policy) {
    if (s.source != Source::Calibrated)
        return;
    if (!s.calibration)
        fail(ErrorCode::MissingSource, path + ".calibration", "缺失");
    const auto& c = *s.calibration;
    const auto p = path + ".calibration";
    for (const auto* text : {&c.method, &c.calibrationGroup, &c.holdoutGroup})
        required(*text, p, ErrorCode::MissingSource);
    hashCheck(c.calibrationHash, p + ".calibrationHash");
    hashCheck(c.holdoutHash, p + ".holdoutHash");
    if (c.calibrationRuns.empty() || c.holdoutRuns.empty())
        fail(ErrorCode::MissingSource, p, "缺失 run groups");
    for (const auto& r : c.calibrationRuns)
        required(r, p, ErrorCode::MissingSource);
    for (const auto& r : c.holdoutRuns)
        required(r, p, ErrorCode::MissingSource);
    if (policy == SourcePolicy::Scientific) {
        bool overlap = c.calibrationGroup == c.holdoutGroup || c.calibrationHash == c.holdoutHash;
        for (const auto& r : c.calibrationRuns)
            overlap = overlap || std::find(c.holdoutRuns.begin(), c.holdoutRuns.end(), r) != c.holdoutRuns.end();
        if (overlap)
            fail(ErrorCode::InvalidSource, p, "calibration/holdout share original input");
    }
}
void metadata(const SourceRecord& s, const std::string& path, const VehicleDefinition& d) {
    const auto p = path + ".source";
    if (!s.source)
        fail(ErrorCode::MissingSource, p + ".source", "缺失");
    switch (*s.source) {
    case Source::OfficialSpec:
    case Source::Measured:
    case Source::Calibrated:
    case Source::Estimated:
    case Source::Assumed:
        break;
    default:
        fail(ErrorCode::UnknownSource, p + ".source", "unknown enum");
    }
    required(s.sourceReference, p + ".sourceReference", ErrorCode::MissingSource);
    hashCheck(s.sourceHash, p + ".sourceHash");
    required(s.applicableIdentity, p + ".applicableIdentity", ErrorCode::MissingSource);
    if (s.applicableIdentity != d.identity)
        fail(ErrorCode::SourceIdentityMismatch, p + ".applicableIdentity", "identity conflict");
    for (const auto& [name, text] : std::initializer_list<std::pair<const char*, const std::string&>>{
             {"sourceVersion", s.sourceVersion}, {"originalUnits", s.originalUnits}, {"siUnits", s.siUnits}, {"conversionReference", s.conversionReference}, {"frame", s.frame}, {"quantityDefinition", s.quantityDefinition}, {"extractionDate", s.extractionDate}, {"licenseStatus", s.licenseStatus}, {"uncertainty", s.uncertainty}, {"domainReference", s.domainReference}})
        required(text, p + "." + name, ErrorCode::MissingSource);
    const bool inertia = path.find("Inertia") != std::string::npos;
    required(s.referencePoint, p + ".referencePoint", inertia ? ErrorCode::MissingInertiaReference : ErrorCode::MissingSource);
    calibrationCheck(s, p, *d.domain->policy);
}
void domainCheck(const VehicleDefinition& d) {
    if (!d.domain)
        fail(ErrorCode::MissingDomain, "domain", "缺失");
    const auto& t = *d.domain;
    for (const auto& [name, text] : std::initializer_list<std::pair<const char*, const std::string&>>{
             {"domainId", t.domainId}, {"version", t.version}, {"referenceIdentity", t.referenceIdentity}, {"loadingId", t.loadingId}, {"purpose", t.purpose}, {"referenceRoad", t.referenceRoad}, {"referenceConvention", t.referenceConvention}, {"unsupportedCombinations", t.unsupportedCombinations}})
        required(text, std::string("domain.") + name, ErrorCode::MissingDomain);
    if (t.referenceIdentity != d.identity || t.loadingId != d.loadingId)
        fail(ErrorCode::InvalidDomain, "domain", "identity/loading conflict");
    if (!t.policy)
        fail(ErrorCode::MissingDomain, "domain.policy", "缺失");
    if (*t.policy != SourcePolicy::Exploratory && *t.policy != SourcePolicy::Scientific)
        fail(ErrorCode::InvalidDomain, "domain.policy", "unknown purpose policy");
    if (t.referenceRoad != "flat" || blank(t.unsupportedCombinations) || t.unsupportedCombinations == "all")
        fail(ErrorCode::InvalidDomain, "domain", "flat reference and explicit unsupported combinations required");
    if (!t.referenceRollPitchSteerCamberRad)
        fail(ErrorCode::MissingDomain, "domain.referenceRollPitchSteerCamberRad", "缺失");
    for (double x : *t.referenceRollPitchSteerCamberRad)
        if (!std::isfinite(x) || x != 0)
            fail(ErrorCode::InvalidDomain, "domain.referenceRollPitchSteerCamberRad", "reference angles must be explicit zero");
}
void ranges(const std::vector<Range>& rs, const std::string& path, bool fixture) {
    for (const auto& r : rs) {
        if (!std::isfinite(r.lo) || !std::isfinite(r.hi) || r.lo > r.hi || (!fixture && r.lo == r.hi))
            fail(ErrorCode::InvalidDomain, path, "invalid finite interval or undeclared degenerate constraint");
    }
}
struct Spectrum {
    Vector3 eigenvalues;
    double reconstruction = 0, orthogonality = 0;
    unsigned sweeps = 0;
};
Spectrum spectrum(const Tensor3& original, const std::string& path) {
    Tensor3 a = original, q{1, 0, 0, 0, 1, 0, 0, 0, 1};
    auto off = [&] { return std::max({std::abs(a[1]), std::abs(a[2]), std::abs(a[5])}); };
    unsigned sweeps = 0;
    while (off() > 1e-14 && sweeps < 32) {
        for (const auto& [p, r] : std::array<std::pair<std::size_t, std::size_t>, 3>{{{0, 1}, {0, 2}, {1, 2}}}) {
            const double apq = a[p * 3 + r];
            if (apq == 0)
                continue;
            const double delta = (a[r * 3 + r] - a[p * 3 + p]) * .5;
            const double t = finite(apq / (delta + std::copysign(std::hypot(delta, apq), delta)), path, ErrorCode::InertiaCheckFailed);
            const double c = 1 / std::hypot(1., t), s = t * c;
            a[p * 3 + p] = finite(a[p * 3 + p] - t * apq, path, ErrorCode::InertiaCheckFailed);
            a[r * 3 + r] = finite(a[r * 3 + r] + t * apq, path, ErrorCode::InertiaCheckFailed);
            a[p * 3 + r] = a[r * 3 + p] = 0;
            for (std::size_t k = 0; k < 3; ++k) {
                if (k != p && k != r) {
                    const double akp = a[k * 3 + p], akr = a[k * 3 + r];
                    a[k * 3 + p] = a[p * 3 + k] = finite(c * akp - s * akr, path, ErrorCode::InertiaCheckFailed);
                    a[k * 3 + r] = a[r * 3 + k] = finite(s * akp + c * akr, path, ErrorCode::InertiaCheckFailed);
                }
                const double qkp = q[k * 3 + p], qkr = q[k * 3 + r];
                q[k * 3 + p] = finite(c * qkp - s * qkr, path, ErrorCode::InertiaCheckFailed);
                q[k * 3 + r] = finite(s * qkp + c * qkr, path, ErrorCode::InertiaCheckFailed);
            }
        }
        ++sweeps;
    }
    if (off() > 1e-14)
        fail(ErrorCode::InertiaCheckFailed, path, "Jacobi exceeded 32 sweeps");
    Spectrum result{{a[0], a[4], a[8]}, 0, 0, sweeps};
    for (std::size_t i = 0; i < 3; ++i)
        for (std::size_t j = 0; j < 3; ++j) {
            double recon = 0, orth = 0;
            for (std::size_t k = 0; k < 3; ++k) {
                recon += q[i * 3 + k] * result.eigenvalues[k] * q[j * 3 + k];
                orth += q[k * 3 + i] * q[k * 3 + j];
            }
            result.reconstruction = std::max(result.reconstruction, finite(std::abs(recon - original[i * 3 + j]), path, ErrorCode::InertiaCheckFailed));
            result.orthogonality = std::max(result.orthogonality, finite(std::abs(orth - (i == j ? 1. : 0.)), path, ErrorCode::InertiaCheckFailed));
        }
    if (result.reconstruction > 1e-10 || result.orthogonality > 1e-10)
        fail(ErrorCode::InertiaCheckFailed, path, "spectral reconstruction/orthogonality residual");
    return result;
}
InertiaDiagnostic inertia(const Tensor3& raw, const std::string& path) {
    double scale = 1, symmetry = 0;
    for (double x : raw)
        scale = std::max(scale, std::abs(finite(x, path)));
    for (std::size_t i = 0; i < 3; ++i) {
        if (raw[3 * i + i] <= 0)
            fail(ErrorCode::InvalidInertia, path, "nonpositive diagonal");
        for (std::size_t j = i + 1; j < 3; ++j) {
            const double residual = std::abs(raw[3 * i + j] - raw[3 * j + i]) / std::max(1., std::abs(raw[3 * j + i]));
            symmetry = std::max(symmetry, residual);
            if (!std::isfinite(residual) || residual > 1e-10)
                fail(ErrorCode::InconsistentInertia, path, "asymmetric input");
        }
    }
    Tensor3 normalized{};
    for (std::size_t i = 0; i < 3; ++i)
        for (std::size_t j = 0; j < 3; ++j)
            normalized[i * 3 + j] = (raw[i * 3 + j] / scale + raw[j * 3 + i] / scale) * .5;
    const auto eig = spectrum(normalized, path);
    const auto [minIt, maxIt] = std::minmax_element(eig.eigenvalues.begin(), eig.eigenvalues.end());
    if (*minIt <= 0)
        fail(ErrorCode::InvalidInertia, path, "inertia is not positive definite");
    const double condition = finite(*maxIt / *minIt, path, ErrorCode::IllConditionedInertia);
    if (condition > 1e8)
        fail(ErrorCode::IllConditionedInertia, path, "eigenvalue ratio exceeds 1e8");
    Tensor3 second{};
    const double halfTrace = (normalized[0] + normalized[4] + normalized[8]) * .5;
    for (std::size_t i = 0; i < 3; ++i)
        for (std::size_t j = 0; j < 3; ++j)
            second[i * 3 + j] = (i == j ? halfTrace : 0) - normalized[i * 3 + j];
    const auto sec = spectrum(second, path);
    const double minimum = *std::min_element(sec.eigenvalues.begin(), sec.eigenvalues.end());
    if (minimum < -1e-12)
        fail(ErrorCode::InvalidInertia, path, "negative second mass moment spectrum");
    return {path, scale, symmetry, condition, minimum, std::max(eig.reconstruction, sec.reconstruction),
            std::max(eig.orthogonality, sec.orthogonality), eig.sweeps, sec.sweeps};
}
void translate(Tensor3& sum, const Tensor3& own, double mass, const Vector3& from, const Vector3& to, const std::string& path) {
    Vector3 d{};
    for (std::size_t i = 0; i < 3; ++i)
        d[i] = finite(from[i] - to[i], path);
    const double norm = finite(d[0] * d[0] + d[1] * d[1] + d[2] * d[2], path);
    for (std::size_t i = 0; i < 3; ++i)
        for (std::size_t j = 0; j < 3; ++j)
            sum[i * 3 + j] = finite(sum[i * 3 + j] + own[i * 3 + j] + mass * finite((i == j ? norm : 0) - d[i] * d[j], path), path);
}
void support(const Vector3& point, const ReferenceGeometry& g, const std::string& path, bool inside) {
    for (double x : point)
        finite(x, path);
    if (point[2] <= 0)
        fail(ErrorCode::InvalidGeometry, path, "CG must be above ground");
    if (inside) {
        if (!(point[0] > -g.bM && point[0] < g.aM))
            fail(ErrorCode::InvalidGeometry, path, "CG projection outside support");
        const double track = finite(g.rearTrackM + finite((g.frontTrackM - g.rearTrackM) * (point[0] + g.bM), path) / g.wheelbaseM.value, path);
        if (!(std::abs(point[1]) < track * .5))
            fail(ErrorCode::InvalidGeometry, path, "CG projection outside support");
    }
}
std::string number(double v) {
    if (v == 0)
        v = 0;
    char buffer[64];
    const auto result = std::to_chars(buffer, buffer + sizeof(buffer), v, std::chars_format::general, std::numeric_limits<double>::max_digits10);
    if (result.ec != std::errc{})
        fail(ErrorCode::DerivedOverflow, "canonicalBytes", "double encoding failed");
    return {buffer, result.ptr};
}
struct Encoding {
    std::map<std::string, std::string> records;
    void text(const std::string& p, const std::string& v) { records.emplace(p, v); }
    void flag(const std::string& p, bool b) { text(p, b ? "present" : "absent"); }
    void nums(const std::string& p, const auto& v) {
        elements(v, [&](double x, std::size_t i) {
            if constexpr (std::is_same_v<std::decay_t<decltype(v)>, double>)
                text(p, number(x));
            else
                text(p + "[" + std::to_string(i) + "]", number(x));
        });
    }
    void intervals(const std::string& p, const std::vector<Range>& r) {
        text(p + ".size", std::to_string(r.size()));
        for (std::size_t i = 0; i < r.size(); ++i) {
            nums(p + "[" + std::to_string(i) + "].lo", r[i].lo);
            nums(p + "[" + std::to_string(i) + "].hi", r[i].hi);
        }
    }
    void strings(const std::string& p, const std::vector<std::string>& strings) {
        text(p + ".size", std::to_string(strings.size()));
        for (std::size_t i = 0; i < strings.size(); ++i)
            text(p + "[" + std::to_string(i) + "]", strings[i]);
    }
    void source(const std::string& p, const SourceRecord& s) {
        text(p + ".source", std::string(sourceName(*s.source)));
        for (const auto& [name, v] : std::initializer_list<std::pair<const char*, const std::string&>>{
                 {"sourceReference", s.sourceReference}, {"sourceHash", s.sourceHash}, {"applicableIdentity", s.applicableIdentity}, {"sourceVersion", s.sourceVersion}, {"originalUnits", s.originalUnits}, {"siUnits", s.siUnits}, {"conversionReference", s.conversionReference}, {"frame", s.frame}, {"referencePoint", s.referencePoint}, {"quantityDefinition", s.quantityDefinition}, {"extractionDate", s.extractionDate}, {"licenseStatus", s.licenseStatus}, {"uncertainty", s.uncertainty}, {"domainReference", s.domainReference}})
            text(p + "." + name, v);
        intervals(p + ".valueRangeSI", s.valueRangeSI);
        text(p + ".fixedConstraint", s.fixedConstraint);
        flag(p + ".calibration.presence", s.calibration.has_value());
        if (s.calibration) {
            const auto& c = *s.calibration;
            const auto cp = p + ".calibration";
            text(cp + ".method", c.method);
            text(cp + ".calibrationGroup", c.calibrationGroup);
            text(cp + ".calibrationHash", c.calibrationHash);
            text(cp + ".holdoutGroup", c.holdoutGroup);
            text(cp + ".holdoutHash", c.holdoutHash);
            strings(cp + ".calibrationRuns", c.calibrationRuns);
            strings(cp + ".holdoutRuns", c.holdoutRuns);
        }
    }
    static std::string record(const std::string& p, const std::string& v) {
        return std::to_string(p.size()) + ":" + p + std::to_string(v.size()) + ":" + v + "\n";
    }
};
std::string encode(const VehicleDefinition& d) {
    Encoding e;
    e.text("identity", d.identity);
    e.text("configurationId", d.configurationId);
    e.text("loadingId", d.loadingId);
    e.text("definitionSchema", d.definitionSchema);
    e.text("geometryContract", d.geometryContract);
    e.text("massContract", d.massContract);
    e.flag("domain.presence", true);
    const auto& t = *d.domain;
    e.text("domain.domainId", t.domainId);
    e.text("domain.version", t.version);
    e.text("domain.referenceIdentity", t.referenceIdentity);
    e.text("domain.loadingId", t.loadingId);
    e.text("domain.policy", *t.policy == SourcePolicy::Scientific ? "scientific" : "exploratory");
    e.text("domain.purpose", t.purpose);
    e.text("domain.referenceRoad", t.referenceRoad);
    e.flag("domain.referenceRollPitchSteerCamberRad.presence", true);
    e.nums("domain.referenceRollPitchSteerCamberRad", *t.referenceRollPitchSteerCamberRad);
    e.text("domain.referenceConvention", t.referenceConvention);
    e.text("domain.unsupportedCombinations", t.unsupportedCombinations);
    e.text("domain.mathematicalFixture", t.mathematicalFixture ? "true" : "false");
    e.text("domain.ranges.size", std::to_string(t.ranges.size()));
    for (const auto& [path, rs] : t.ranges)
        e.intervals("domain.ranges." + path, rs);
    parameters(d, [&](const auto& p, const std::string& path, const auto&, const auto&) {
        e.flag(path + ".presence", true);
        e.flag(path + ".value.presence", p.value.has_value());
        e.flag(path + ".source.presence", p.source.has_value());
        e.nums(path + ".value", *p.value);
        e.source(path + ".source", *p.source);
    });
    const auto absent = [&](const auto& p, const std::string& path) {if(!p) e.flag(path+".presence",false); };
    const auto& a = d.assertions;
    absent(a.wheelbaseM, "assertions.wheelbaseM");
    absent(a.frontStaticLoadFraction, "assertions.frontStaticLoadFraction");
    absent(a.totalMassKg, "assertions.totalMassKg");
    absent(a.sprungCgM, "assertions.sprungCgM");
    absent(a.totalCgM, "assertions.totalCgM");
    absent(a.totalLockedInertiaAtCgKgM2, "assertions.totalLockedInertiaAtCgKgM2");
    for (std::size_t i = 0; i < 4; ++i) {
        const auto n = "[" + std::to_string(i) + "]";
        absent(a.wheelCenterM[i], "assertions.wheelCenterM" + n);
        absent(a.contactPointM[i], "assertions.contactPointM" + n);
        absent(a.unsprungCgM[i], "assertions.unsprungCgM" + n);
    }
    auto bytes = Encoding::record("schema", d.definitionSchema);
    for (const auto& [p, v] : e.records)
        bytes += Encoding::record(p, v);
    return bytes;
}
template <class T>
void assertion(const std::optional<Parameter<T>>& p, const T& reference, const std::string& path, ErrorCode code) {
    if (!p)
        return;
    if constexpr (std::is_same_v<T, double>) {
        if (!close(*p->value, reference))
            fail(code, path, "inconsistent with canonical derivation");
    } else
        for (std::size_t i = 0; i < reference.size(); ++i)
            if (!close((*p->value)[i], reference[i]))
                fail(code, path, "inconsistent with canonical derivation");
}
} // namespace
std::string_view sourceName(Source source) {
    switch (source) {
    case Source::OfficialSpec:
        return "official_spec";
    case Source::Measured:
        return "measured";
    case Source::Calibrated:
        return "calibrated";
    case Source::Estimated:
        return "estimated";
    case Source::Assumed:
        return "assumed";
    }
    fail(ErrorCode::UnknownSource, "source", "unknown enum");
}
Source sourceFromString(std::string_view text) {
    for (auto source : {Source::OfficialSpec, Source::Measured, Source::Calibrated, Source::Estimated, Source::Assumed})
        if (sourceName(source) == text)
            return source;
    fail(ErrorCode::UnknownSource, "source", "unknown literal");
}
const Vector3& ReferenceGeometry::frontContactPoint(WheelSide side) const {
    if (side != WheelSide::Left && side != WheelSide::Right)
        fail(ErrorCode::InvalidParameter, "wheelSide", "unknown side");
    return contactPointM[side == WheelSide::Left ? 0 : 1];
}
const Vector3& ReferenceGeometry::rearContactPoint(WheelSide side) const {
    if (side != WheelSide::Left && side != WheelSide::Right)
        fail(ErrorCode::InvalidParameter, "wheelSide", "unknown side");
    return contactPointM[side == WheelSide::Left ? 2 : 3];
}
ComponentVehicle::ComponentVehicle(VehicleDefinition definition)
    : definition_(std::move(definition)) {
    const auto& d = definition_;
    for (const auto& [path, value, expected] : std::array<std::array<std::string_view, 3>, 3>{{{"definitionSchema", d.definitionSchema, component::definitionSchema},
                                                                                               {"geometryContract", d.geometryContract, component::geometryContract},
                                                                                               {"massContract", d.massContract, component::massContract}}}) {
        if (value != expected)
            fail(ErrorCode::UnknownSchema, std::string(path), "unsupported contract version");
    }
    required(d.identity, "identity", ErrorCode::MissingParameter);
    required(d.configurationId, "configurationId", ErrorCode::MissingParameter);
    required(d.loadingId, "loadingId", ErrorCode::MissingParameter);
    domainCheck(d);
    parameters(d, [&](const auto& p, const std::string& path, const auto&, const auto&) {
        if (!p.value)
            fail(ErrorCode::MissingParameter, path, "缺失");
        if (!p.source)
            fail(ErrorCode::MissingSource, path + ".source", "缺失");
        metadata(*p.source, path, d);
    });
    parameters(d, [&](const auto& p, const std::string& path, const std::string& units, const std::string& point) {
        const auto& s = *p.source;
        if (s.siUnits != units)
            fail(ErrorCode::InvalidUnits, path + ".source.siUnits", "expected " + units);
        if (s.frame != "B")
            fail(ErrorCode::InvalidReference, path + ".source.frame", "expected B");
        if (s.referencePoint != point)
            fail(ErrorCode::InvalidReference, path + ".source.referencePoint", "expected " + point);
        elements(*p.value, [&](double v, std::size_t) { finite(v, path, ErrorCode::NonFiniteParameter); });
    });
    parameters(d, [&](const auto& p, const std::string& path, const auto&, const auto&) {
        const auto& s = *p.source;
        const auto& t = *d.domain;
        if (s.domainReference != t.domainId + "/" + t.version)
            fail(ErrorCode::MissingDomain, path + ".source.domainReference", "unresolved domain");
        const auto it = t.ranges.find(path);
        if (it == t.ranges.end())
            fail(ErrorCode::MissingDomain, path + ".domain", "缺失");
        std::size_t count = 0;
        elements(*p.value, [&](double, std::size_t) { ++count; });
        if (s.valueRangeSI.size() != count || it->second.size() != count)
            fail(ErrorCode::MissingDomain, path + ".valueRangeSI", "missing per-element intervals");
        const bool fixed = t.mathematicalFixture || !blank(s.fixedConstraint);
        ranges(s.valueRangeSI, path + ".source.valueRangeSI", fixed);
        ranges(it->second, path + ".domain", fixed);
        elements(*p.value, [&](double x, std::size_t i) {
            const auto r = s.valueRangeSI[i], dr = it->second[i];
            if (x < r.lo || x > r.hi || x < dr.lo || x > dr.hi)
                fail(ErrorCode::OutOfParameterDomain, path, "outside declared finite interval");
        });
        provenance_.inputs.emplace(path, s);
    });
    for (const auto& [path, rs] : d.domain->ranges) {
        if (!provenance_.inputs.contains(path))
            fail(ErrorCode::InvalidDomain, "domain.ranges." + path, "no matching input");
        ranges(rs, "domain.ranges." + path, d.domain->mathematicalFixture || !blank(provenance_.inputs.at(path).fixedConstraint));
    }
    auto positive = [&](double x, const std::string& p, ErrorCode code) {if(x<=0) fail(code,p,"must be strictly positive");return x; };
    auto& g = geometry_;
    auto& m = mass_;
    g.aM = positive(*d.geometry.aM.value, "geometry.aM", ErrorCode::InvalidGeometry);
    g.bM = positive(*d.geometry.bM.value, "geometry.bM", ErrorCode::InvalidGeometry);
    g.frontTrackM = positive(*d.geometry.frontTrackM.value, "geometry.frontTrackM", ErrorCode::InvalidGeometry);
    g.rearTrackM = positive(*d.geometry.rearTrackM.value, "geometry.rearTrackM", ErrorCode::InvalidGeometry);
    g.totalCgHeightM = positive(*d.geometry.totalCgHeightM.value, "geometry.totalCgHeightM", ErrorCode::InvalidGeometry);
    m.sprungKg = positive(*d.mass.sprungKg.value, "mass.sprungKg", ErrorCode::InvalidMass);
    for (std::size_t i = 0; i < 4; ++i) {
        const auto& w = d.wheels[i];
        const auto p = wp(i);
        m.unsprungKg[i] = positive(*w.unsprungKg.value, p + "unsprungKg", ErrorCode::InvalidMass);
        g.loadedRadiusM[i] = positive(*w.loadedRadiusM.value, p + "loadedRadiusM", ErrorCode::InvalidGeometry);
        g.effectiveRadiusM[i] = positive(*w.effectiveRadiusM.value, p + "effectiveRadiusM", ErrorCode::InvalidGeometry);
        m.spinInertiaKgM2[i] = positive(*w.spinInertiaKgM2.value, p + "spinInertiaKgM2", ErrorCode::InvalidInertia);
    }
    g.wheelbaseM.value = finite(g.aM + g.bM, "geometry.wheelbaseM");
    g.frontStaticLoadFraction.value = finite(g.bM / g.wheelbaseM.value, "geometry.frontStaticLoadFraction");
    m.totalMassKg.value = m.sprungKg;
    for (double kg : m.unsprungKg)
        m.totalMassKg.value = finite(m.totalMassKg.value + kg, "mass.totalMassKg");
    g.totalCgM = {0, 0, g.totalCgHeightM};
    m.totalCgM = g.totalCgM;
    Vector3 unsprungMoment{};
    for (std::size_t i = 0; i < 4; ++i) {
        const bool front = i < 2, left = i % 2 == 0;
        g.contactPointM[i] = {front ? g.aM : -g.bM, (left ? 1. : -1.) * (front ? g.frontTrackM : g.rearTrackM) * .5, 0};
        g.wheelCenterM[i] = g.contactPointM[i];
        g.wheelCenterM[i][2] = g.loadedRadiusM[i];
        for (std::size_t j = 0; j < 3; ++j) {
            g.unsprungCgM[i][j] = finite(g.wheelCenterM[i][j] + (*d.wheels[i].unsprungCgFromCenterM.value)[j], wp(i) + "unsprungCgM");
            unsprungMoment[j] = finite(unsprungMoment[j] + finite(m.unsprungKg[i] * g.unsprungCgM[i][j], "mass.firstMoment"), "mass.firstMoment");
        }
    }
    for (std::size_t j = 0; j < 3; ++j) {
        const double moment = finite(m.totalMassKg.value * g.totalCgM[j], "mass.firstMoment");
        g.sprungCgM.value[j] = finite(finite(moment - unsprungMoment[j], "mass.firstMoment") / m.sprungKg, "geometry.sprungCgM");
        const double residual = finite(finite(m.sprungKg * g.sprungCgM.value[j], "mass.firstMoment") + unsprungMoment[j] - moment, "mass.firstMoment");
        if (!close(residual, 0))
            fail(ErrorCode::InconsistentMass, "mass.firstMoment", "mass moment does not close");
    }
    support(g.totalCgM, g, "geometry.totalCgM", true);
    support(g.sprungCgM.value, g, "geometry.sprungCgM", true);
    for (std::size_t i = 0; i < 4; ++i)
        support(g.unsprungCgM[i], g, wp(i) + "unsprungCgM", false);
    m.sprungInertiaAtCgKgM2 = *d.mass.sprungInertiaAtCgKgM2.value;
    m.inertiaDiagnostics.push_back(inertia(m.sprungInertiaAtCgKgM2, "mass.sprungInertiaAtCgKgM2"));
    translate(m.totalLockedInertiaAtCgKgM2.value, m.sprungInertiaAtCgKgM2, m.sprungKg, g.sprungCgM.value, g.totalCgM, "mass.totalLockedInertiaAtCgKgM2");
    for (std::size_t i = 0; i < 4; ++i) {
        const auto p = wp(i);
        const auto& tensor = *d.wheels[i].lockedInertiaAtUnsprungCgKgM2.value;
        m.lockedInertiaAtUnsprungCgKgM2[i] = tensor;
        m.inertiaDiagnostics.push_back(inertia(tensor, p + "lockedInertiaAtUnsprungCgKgM2"));
        const auto& du = *d.wheels[i].unsprungCgFromCenterM.value;
        const double upper = finite(tensor[4] + m.unsprungKg[i] * finite(du[0] * du[0] + du[2] * du[2], p + "spinInertiaKgM2"), p + "spinInertiaKgM2");
        if (m.spinInertiaKgM2[i] > upper && !close(m.spinInertiaKgM2[i], upper))
            fail(ErrorCode::InvalidInertia, p + "spinInertiaKgM2", "exceeds locked inertia about W axis");
        translate(m.totalLockedInertiaAtCgKgM2.value, tensor, m.unsprungKg[i], g.unsprungCgM[i], g.totalCgM, "mass.totalLockedInertiaAtCgKgM2");
    }
    m.inertiaDiagnostics.push_back(inertia(m.totalLockedInertiaAtCgKgM2.value, "mass.totalLockedInertiaAtCgKgM2"));
    const auto& a = d.assertions;
    assertion(a.wheelbaseM, g.wheelbaseM.value, "assertions.wheelbaseM", ErrorCode::InconsistentGeometry);
    assertion(a.frontStaticLoadFraction, g.frontStaticLoadFraction.value, "assertions.frontStaticLoadFraction", ErrorCode::InconsistentGeometry);
    assertion(a.totalMassKg, m.totalMassKg.value, "assertions.totalMassKg", ErrorCode::InconsistentMass);
    assertion(a.sprungCgM, g.sprungCgM.value, "assertions.sprungCgM", ErrorCode::InconsistentMass);
    if (a.sprungCgM)
        for (std::size_t j = 0; j < 3; ++j) {
            const double residual = finite(m.sprungKg * (*a.sprungCgM->value)[j] + unsprungMoment[j] - m.totalMassKg.value * g.totalCgM[j], "assertions.sprungCgM");
            if (!close(residual, 0))
                fail(ErrorCode::InconsistentMass, "assertions.sprungCgM", "redundant CG first moment does not close");
        }
    assertion(a.totalCgM, g.totalCgM, "assertions.totalCgM", ErrorCode::InconsistentMass);
    assertion(a.totalLockedInertiaAtCgKgM2, m.totalLockedInertiaAtCgKgM2.value, "assertions.totalLockedInertiaAtCgKgM2", ErrorCode::InconsistentInertia);
    for (std::size_t i = 0; i < 4; ++i) {
        const auto n = "[" + std::to_string(i) + "]";
        assertion(a.wheelCenterM[i], g.wheelCenterM[i], "assertions.wheelCenterM" + n, ErrorCode::InconsistentGeometry);
        assertion(a.contactPointM[i], g.contactPointM[i], "assertions.contactPointM" + n, ErrorCode::InconsistentGeometry);
        assertion(a.unsprungCgM[i], g.unsprungCgM[i], "assertions.unsprungCgM" + n, ErrorCode::InconsistentGeometry);
    }
    canonicalBytes_ = encode(d);
    sha256_ = common::sha256(canonicalBytes_);
    std::vector<std::string> massParents{"mass.sprungKg"}, cgParents{"mass.sprungKg", "geometry.totalCgHeightM"};
    std::vector<std::string> inertiaParents{"mass.sprungInertiaAtCgKgM2", "mass.sprungKg", "geometry.totalCgHeightM", "geometry.aM", "geometry.bM", "geometry.frontTrackM", "geometry.rearTrackM"};
    for (std::size_t i = 0; i < 4; ++i) {
        const auto p = wp(i);
        massParents.push_back(p + "unsprungKg");
        for (const auto* suffix : {"unsprungKg", "loadedRadiusM", "unsprungCgFromCenterM"}) {
            cgParents.push_back(p + suffix);
            inertiaParents.push_back(p + suffix);
        }
        inertiaParents.push_back(p + "lockedInertiaAtUnsprungCgKgM2");
    }
    for (const auto* path : {"geometry.aM", "geometry.bM", "geometry.frontTrackM", "geometry.rearTrackM"})
        cgParents.emplace_back(path);
    auto bind = [&](auto& derived, const std::string& path, const std::string& formula, const std::vector<std::string>& parents) {
        derived.formulaId = formula;
        derived.parentPaths = parents;
        derived.configurationSha256 = sha256_;
        provenance_.derived.emplace(path, static_cast<const Derivation&>(derived));
    };
    bind(g.wheelbaseM, "geometry.wheelbaseM", "DES031:L=a+b:1", {"geometry.aM", "geometry.bM"});
    bind(g.frontStaticLoadFraction, "geometry.frontStaticLoadFraction", "DES031:b/(a+b):1", {"geometry.aM", "geometry.bM"});
    bind(m.totalMassKg, "mass.totalMassKg", "DES031:ms+sum(mu):1", massParents);
    bind(g.sprungCgM, "geometry.sprungCgM", "DES031:first-mass-moment:1", cgParents);
    bind(m.totalLockedInertiaAtCgKgM2, "mass.totalLockedInertiaAtCgKgM2", "DES031:locked-parallel-axis:1", inertiaParents);
}
StaticAxleLoads ComponentVehicle::staticAxleLoads(double gravityMps2) const {
    finite(gravityMps2, "gravityMps2", ErrorCode::NonFiniteParameter);
    if (gravityMps2 <= 0)
        fail(ErrorCode::InvalidParameter, "gravityMps2", "must be strictly positive m/s^2");
    const double weight = finite(mass_.totalMassKg.value * gravityMps2, "staticAxleLoads");
    return {finite(weight * geometry_.frontStaticLoadFraction.value, "staticAxleLoads"),
            finite(weight * (geometry_.aM / geometry_.wheelbaseM.value), "staticAxleLoads")};
}
double ComponentVehicle::referenceGravityPotentialJ(double gravityMps2) const {
    finite(gravityMps2, "gravityMps2", ErrorCode::NonFiniteParameter);
    if (gravityMps2 <= 0)
        fail(ErrorCode::InvalidParameter, "gravityMps2", "must be strictly positive m/s^2");
    double moment = finite(mass_.sprungKg * geometry_.sprungCgM.value[2], "referenceGravityPotentialJ");
    for (std::size_t i = 0; i < 4; ++i)
        moment = finite(moment + finite(mass_.unsprungKg[i] * geometry_.unsprungCgM[i][2], "referenceGravityPotentialJ"), "referenceGravityPotentialJ");
    return finite(gravityMps2 * moment, "referenceGravityPotentialJ");
}
} // namespace vehicle::component
