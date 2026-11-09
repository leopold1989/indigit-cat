#include "vehicle/prototype_assembly.hpp"
#include "vehicle/common/sha256.hpp"
#include <algorithm>
#include <charconv>
#include <cmath>
#include <functional>
#include <set>
#include <type_traits>

namespace vehicle::prototype {
namespace {
using namespace component;
[[noreturn]] void fail(ErrorCode code, const std::string& path, const std::string& reason) {
    throw ComponentError(code, path, reason);
}
[[noreturn]] void reject(AssemblyErrorCode code, const std::string& path) {
    throw AssemblyError(code, {path});
}
void required(const std::string& s, const std::string& path) {
    if (s.find_first_not_of(" \t\r\n") == std::string::npos)
        fail(ErrorCode::MissingParameter, path, "missing");
}
double finite(double x, const std::string& path) {
    if (!std::isfinite(x))
        fail(ErrorCode::DerivedOverflow, path, "non-finite derived value");
    return x;
}
bool close(double x, double y) {
    return std::isfinite(x) && std::isfinite(y) && std::abs(x - y) / std::max(1., std::abs(y)) <= 1e-10;
}
template <class T, class F>
void each(const T& value, F f) {
    if constexpr (std::is_same_v<T, double>)
        f(value, std::size_t{0});
    else
        for (std::size_t i = 0; i < value.size(); ++i)
            f(value[i], i);
}
struct SourceContext {
    std::string identity, frame, point, unit;
};
bool validHash(const std::string& hash) {
    return hash.size() == 64 && hash != std::string(64, '0') && std::all_of(hash.begin(), hash.end(), [](char c) { return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'); });
}
template <class T>
T checked(const Parameter<T>& p, const SourceContext& context, const std::string& path) {
    if (!p.value)
        fail(ErrorCode::MissingParameter, path, "missing");
    if (!p.source || !p.source->source)
        fail(ErrorCode::MissingSource, path, "missing");
    const auto& s = *p.source;
    (void)sourceName(*s.source);
    for (const auto* field : {&s.sourceReference, &s.sourceHash, &s.applicableIdentity, &s.sourceVersion, &s.originalUnits, &s.siUnits, &s.conversionReference, &s.frame, &s.referencePoint, &s.quantityDefinition, &s.extractionDate, &s.licenseStatus, &s.uncertainty, &s.domainReference})
        if (field->find_first_not_of(" \t\r\n") == std::string::npos)
            fail(ErrorCode::MissingSource, path, "incomplete source record");
    if (!validHash(s.sourceHash))
        fail(ErrorCode::InvalidSourceHash, path, "invalid SHA256");
    if (s.applicableIdentity != context.identity)
        fail(ErrorCode::SourceIdentityMismatch, path, "identity conflict");
    if (s.frame != context.frame || s.referencePoint != context.point)
        fail(ErrorCode::InvalidReference, path, "frame/reference point conflict");
    if (s.siUnits != context.unit)
        fail(ErrorCode::InvalidUnits, path, "SI unit conflict");
    std::size_t count = 0;
    each(*p.value, [&](double x, std::size_t i) {
        ++count;
        if (!std::isfinite(x))
            fail(ErrorCode::NonFiniteParameter, path, "non-finite input");
        if (i >= s.valueRangeSI.size())
            fail(ErrorCode::MissingDomain, path, "missing interval");
        const auto r = s.valueRangeSI[i];
        if (!std::isfinite(r.lo) || !std::isfinite(r.hi) || r.lo > r.hi || (r.lo == r.hi && s.fixedConstraint.empty()))
            fail(ErrorCode::InvalidDomain, path, "invalid interval");
        if (x < r.lo || x > r.hi)
            fail(ErrorCode::OutOfParameterDomain, path, "outside source interval");
    });
    if (count != s.valueRangeSI.size())
        fail(ErrorCode::InvalidDomain, path, "interval count mismatch");
    if (*s.source == Source::Calibrated && !s.calibration)
        fail(ErrorCode::MissingSource, path, "missing calibration");
    if (s.calibration) {
        const auto& c = *s.calibration;
        required(c.method, path);
        required(c.calibrationGroup, path);
        required(c.holdoutGroup, path);
        if (!validHash(c.calibrationHash) || !validHash(c.holdoutHash))
            fail(ErrorCode::InvalidSourceHash, path, "invalid calibration/holdout SHA256");
        if (c.calibrationRuns.empty() || c.holdoutRuns.empty() || c.calibrationGroup == c.holdoutGroup || c.calibrationHash == c.holdoutHash)
            fail(ErrorCode::InvalidSource, path, "invalid calibration/holdout separation");
        for (const auto& run : c.holdoutRuns)
            required(run, path);
        for (const auto& run : c.calibrationRuns) {
            required(run, path);
            if (std::find(c.holdoutRuns.begin(), c.holdoutRuns.end(), run) != c.holdoutRuns.end())
                fail(ErrorCode::InvalidSource, path, "overlapping calibration/holdout run");
        }
    }
    return *p.value;
}
Tensor3 transpose(const Tensor3& a) {
    return {a[0], a[3], a[6], a[1], a[4], a[7], a[2], a[5], a[8]};
}
Tensor3 multiply(const Tensor3& a, const Tensor3& b) {
    Tensor3 c{};
    for (std::size_t i = 0; i < 3; ++i)
        for (std::size_t j = 0; j < 3; ++j)
            for (std::size_t k = 0; k < 3; ++k)
                c[3 * i + j] = finite(c[3 * i + j] + a[3 * i + k] * b[3 * k + j], "matrix product");
    return c;
}
Vector3 transformVector(const Tensor3& r, const Vector3& x) {
    Vector3 out{};
    for (std::size_t i = 0; i < 3; ++i)
        for (std::size_t j = 0; j < 3; ++j)
            out[i] = finite(out[i] + r[3 * i + j] * x[j], "transformed point");
    return out;
}
Vector3 add(const Vector3& a, const Vector3& b) {
    return {finite(a[0] + b[0], "point"), finite(a[1] + b[1], "point"), finite(a[2] + b[2], "point")};
}
Vector3 subtract(const Vector3& a, const Vector3& b) {
    return {finite(a[0] - b[0], "offset"), finite(a[1] - b[1], "offset"), finite(a[2] - b[2], "offset")};
}
void rotationCheck(const Tensor3& r, const std::string& path) {
    const auto gram = multiply(transpose(r), r);
    for (std::size_t i = 0; i < 9; ++i)
        if (!close(gram[i], identityRotation[i]))
            reject(AssemblyErrorCode::InvalidRotation, path);
    const double det = r[0] * (r[4] * r[8] - r[5] * r[7]) - r[1] * (r[3] * r[8] - r[5] * r[6]) + r[2] * (r[3] * r[7] - r[4] * r[6]);
    if (!close(det, 1))
        reject(AssemblyErrorCode::InvalidRotation, path);
}
std::map<std::string, AssemblyTransform> mounts(const AssemblyDefinition& d) {
    std::map<std::string, const AssemblyMount*> nodes;
    for (const auto& node : d.mounts) {
        required(node.id, "mount.id");
        if (node.id == "B" || !nodes.emplace(node.id, &node).second)
            reject(AssemblyErrorCode::InvalidTopology, node.id);
    }
    std::map<std::string, AssemblyTransform> result;
    std::set<std::string> visiting;
    std::function<AssemblyTransform(const std::string&)> resolve = [&](const std::string& id) -> AssemblyTransform {
        if (id.empty())
            return {};
        if (result.contains(id))
            return result.at(id);
        if (!nodes.contains(id) || !visiting.insert(id).second)
            reject(AssemblyErrorCode::InvalidTopology, id);
        const auto& n = *nodes.at(id);
        const auto parent = resolve(n.parentId);
        const SourceContext context{d.identity, n.parentId.empty() ? "B" : n.parentId, n.parentId.empty() ? "O" : "O_" + n.parentId, "1"};
        const auto& r = checked(n.rotation, context, "mounts." + id + ".rotation");
        rotationCheck(r, id);
        auto positionContext = context;
        positionContext.unit = "m";
        const auto& t = checked(n.translationM, positionContext, "mounts." + id + ".translationM");
        AssemblyTransform value{multiply(parent.r, r), add(parent.t, transformVector(parent.r, t))};
        rotationCheck(value.r, id);
        result.emplace(id, value);
        visiting.erase(id);
        return value;
    };
    for (const auto& [id, node] : nodes)
        (void)resolve(id);
    return result;
}
struct Spectrum {
    Vector3 values;
    double reconstruction = 0, orthogonality = 0;
    unsigned sweeps = 0;
};
Spectrum spectrum(const Tensor3& original, const std::string& path) {
    Tensor3 a = original, q = identityRotation;
    unsigned sweeps = 0;
    const auto off = [&] { return std::max({std::abs(a[1]), std::abs(a[2]), std::abs(a[5])}); };
    while (off() > 1e-14 && sweeps < 32) {
        for (const auto& [p, r] : std::array<std::pair<std::size_t, std::size_t>, 3>{{{0, 1}, {0, 2}, {1, 2}}}) {
            const double apq = a[3 * p + r];
            if (apq == 0)
                continue;
            const double delta = (a[3 * r + r] - a[3 * p + p]) * .5;
            const double t = finite(apq / (delta + std::copysign(std::hypot(delta, apq), delta)), path);
            const double c = 1 / std::hypot(1., t), s = t * c;
            a[3 * p + p] -= t * apq;
            a[3 * r + r] += t * apq;
            a[3 * p + r] = a[3 * r + p] = 0;
            for (std::size_t k = 0; k < 3; ++k) {
                if (k != p && k != r) {
                    const double kp = a[3 * k + p], kr = a[3 * k + r];
                    a[3 * k + p] = a[3 * p + k] = c * kp - s * kr;
                    a[3 * k + r] = a[3 * r + k] = s * kp + c * kr;
                }
                const double kp = q[3 * k + p], kr = q[3 * k + r];
                q[3 * k + p] = c * kp - s * kr;
                q[3 * k + r] = s * kp + c * kr;
            }
        }
        ++sweeps;
    }
    if (off() > 1e-14)
        fail(ErrorCode::InertiaCheckFailed, path, "Jacobi exceeded 32 sweeps");
    Spectrum out{{a[0], a[4], a[8]}, 0, 0, sweeps};
    for (std::size_t i = 0; i < 3; ++i)
        for (std::size_t j = 0; j < 3; ++j) {
            double recon = 0, orth = 0;
            for (std::size_t k = 0; k < 3; ++k) {
                recon += q[3 * i + k] * out.values[k] * q[3 * j + k];
                orth += q[3 * k + i] * q[3 * k + j];
            }
            out.reconstruction = std::max(out.reconstruction, finite(std::abs(recon - original[3 * i + j]), path));
            out.orthogonality = std::max(out.orthogonality, finite(std::abs(orth - (i == j ? 1. : 0.)), path));
        }
    if (out.reconstruction > 1e-10 || out.orthogonality > 1e-10)
        fail(ErrorCode::InertiaCheckFailed, path, "spectral residual");
    return out;
}
InertiaDiagnostic inertia(const Tensor3& raw, const std::string& path, bool semidefinite = false) {
    double scale = 1, symmetry = 0;
    for (double x : raw)
        scale = std::max(scale, std::abs(finite(x, path)));
    Tensor3 normalized{};
    for (std::size_t i = 0; i < 3; ++i)
        for (std::size_t j = 0; j < 3; ++j) {
            symmetry = std::max(symmetry, std::abs(raw[3 * i + j] - raw[3 * j + i]) / std::max(1., std::abs(raw[3 * j + i])));
            normalized[3 * i + j] = (raw[3 * i + j] / scale + raw[3 * j + i] / scale) * .5;
        }
    if (symmetry > 1e-10)
        fail(ErrorCode::InconsistentInertia, path, "asymmetric tensor");
    const auto eig = spectrum(normalized, path);
    const auto [lo, hi] = std::minmax_element(eig.values.begin(), eig.values.end());
    if (semidefinite ? *lo < -1e-12 : *lo <= 0)
        fail(ErrorCode::InvalidInertia, path, "nonpositive inertia spectrum");
    const double condition = *lo > 0 ? *hi / *lo : 0;
    if (!semidefinite && condition > 1e8)
        fail(ErrorCode::IllConditionedInertia, path, "condition >1e8");
    Tensor3 second{};
    const double halfTrace = (normalized[0] + normalized[4] + normalized[8]) * .5;
    for (std::size_t i = 0; i < 9; ++i)
        second[i] = (i % 4 == 0 ? halfTrace : 0) - normalized[i];
    const auto sec = spectrum(second, path);
    const double minimum = *std::min_element(sec.values.begin(), sec.values.end());
    if (minimum < -1e-12)
        fail(ErrorCode::InvalidInertia, path, "negative second mass moment spectrum");
    return {path, scale, symmetry, condition, minimum, std::max(eig.reconstruction, sec.reconstruction), std::max(eig.orthogonality, sec.orthogonality), eig.sweeps, sec.sweeps};
}
Tensor3 parallelAxis(const Vector3& d) {
    const double norm = finite(d[0] * d[0] + d[1] * d[1] + d[2] * d[2], "parallel axis");
    Tensor3 out{};
    for (std::size_t i = 0; i < 3; ++i)
        for (std::size_t j = 0; j < 3; ++j)
            out[3 * i + j] = finite((i == j ? norm : 0) - d[i] * d[j], "parallel axis");
    return out;
}
AssemblyGroupProperties aggregate(const std::vector<AssemblyGroupProperties>& parts) {
    AssemblyGroupProperties out;
    for (const auto& p : parts) {
        out.massKg = finite(out.massKg + p.massKg, "group mass");
        for (std::size_t j = 0; j < 3; ++j)
            out.cgM[j] = finite(out.cgM[j] + finite(p.massKg * p.cgM[j], "first moment"), "first moment");
    }
    if (out.massKg <= 0)
        fail(ErrorCode::InvalidMass, "group", "empty/nonpositive group");
    for (double& x : out.cgM)
        x = finite(x / out.massKg, "group CG");
    for (const auto& p : parts) {
        const auto shift = parallelAxis(subtract(p.cgM, out.cgM));
        for (std::size_t i = 0; i < 9; ++i)
            out.inertiaAtCgKgM2[i] = finite(out.inertiaAtCgKgM2[i] + p.inertiaAtCgKgM2[i] + p.massKg * shift[i], "group inertia");
    }
    return out;
}
std::size_t groupIndex(MassGroup group) {
    switch (group) {
    case MassGroup::Sprung:
        return 0;
    case MassGroup::FL:
        return 1;
    case MassGroup::FR:
        return 2;
    case MassGroup::RL:
        return 3;
    case MassGroup::RR:
        return 4;
    }
    fail(ErrorCode::InvalidParameter, "massGroup", "unknown group");
}
double catalogMass(const ComponentCatalog& catalog, const std::string& id) {
    const auto& model = catalog.model(catalog.instance(id).model);
    return *model.parameters.at(ParameterId::MassKg).data.value;
}
struct Encoding {
    std::string bytes;
    void text(std::string_view s) { bytes += std::to_string(s.size()) + ":" + std::string(s); }
    void number(double x) {
        char buffer[64];
        const auto result = std::to_chars(buffer, buffer + sizeof(buffer), x == 0 ? 0 : x, std::chars_format::general, 17);
        if (result.ec != std::errc{})
            fail(ErrorCode::DerivedOverflow, "canonical", "number encoding failed");
        text(std::string_view(buffer, result.ptr));
    }
    void source(const SourceRecord& s) {
        text(sourceName(*s.source));
        for (const auto* field : {&s.sourceReference, &s.sourceHash, &s.applicableIdentity, &s.sourceVersion, &s.originalUnits, &s.siUnits, &s.conversionReference, &s.frame, &s.referencePoint, &s.quantityDefinition, &s.extractionDate, &s.licenseStatus, &s.uncertainty, &s.domainReference, &s.fixedConstraint})
            text(*field);
        number(static_cast<double>(s.valueRangeSI.size()));
        for (const auto& r : s.valueRangeSI) {
            number(r.lo);
            number(r.hi);
        }
        text(s.calibration ? "calibrated" : "absent");
        if (s.calibration) {
            const auto& c = *s.calibration;
            for (const auto* field : {&c.method, &c.calibrationGroup, &c.calibrationHash, &c.holdoutGroup, &c.holdoutHash})
                text(*field);
            for (const auto* runs : {&c.calibrationRuns, &c.holdoutRuns}) {
                number(static_cast<double>(runs->size()));
                for (const auto& run : *runs)
                    text(run);
            }
        }
    }
    template <class T>
    void parameter(const Parameter<T>& p) {
        each(*p.value, [&](double x, std::size_t) { number(x); });
        source(*p.source);
    }
};
} // namespace
AssemblyError::AssemblyError(AssemblyErrorCode code, std::vector<std::string> paths)
    : std::invalid_argument("assembly:" + std::to_string(static_cast<int>(code)) + ":" + (paths.empty() ? "" : paths.front())), code_(code), paths_(std::move(paths)) {}

PrototypeAssembly::PrototypeAssembly(ComponentCatalog catalog, AssemblyDefinition definition)
    : catalog_(std::move(catalog)), input_(std::move(definition)) {
    const auto& d = std::get<AssemblyDefinition>(input_);
    required(d.identity, "identity");
    required(d.configurationId, "configurationId");
    required(d.loadingId, "loadingId");
    mountTransforms_ = mounts(d);
    const auto mount = [&](const std::string& id) -> const AssemblyTransform& {
        if (!mountTransforms_.contains(id))
            reject(AssemblyErrorCode::InvalidTopology, id);
        return mountTransforms_.at(id);
    };
    std::set<std::string> massIds, physicalIds;
    std::array<std::vector<AssemblyGroupProperties>, 5> parts;
    auto orderedElements = d.elements;
    std::sort(orderedElements.begin(), orderedElements.end(), [](const auto& a, const auto& b) { return a.massElementId < b.massElementId; });
    for (const auto& element : orderedElements) {
        const auto p = "elements." + element.massElementId;
        required(element.massElementId, p);
        if (!massIds.insert(element.massElementId).second)
            reject(AssemblyErrorCode::DuplicateMassOwnership, p);
        std::vector<std::string> coverage{element.instanceId};
        switch (element.shape) {
        case MassShape::Rigid:
        case MassShape::PointMass:
            if (element.coveredInstanceIds)
                reject(AssemblyErrorCode::MissingMassCoverage, p);
            break;
        case MassShape::Aggregate:
            if (!element.coveredInstanceIds || element.coveredInstanceIds->empty())
                reject(AssemblyErrorCode::MissingMassCoverage, p);
            coverage.insert(coverage.end(), element.coveredInstanceIds->begin(), element.coveredInstanceIds->end());
            break;
        default:
            fail(ErrorCode::InvalidParameter, p, "unknown mass shape");
        }
        for (const auto& id : coverage) {
            (void)catalog_.instance(id);
            if (!physicalIds.insert(id).second)
                reject(AssemblyErrorCode::DuplicateMassOwnership, p + "." + id);
        }
        const auto& model = catalog_.model(catalog_.instance(element.instanceId).model);
        const auto& cg = checked(element.localCgM, {model.key.modelId, "F", "O_F", "m"}, p + ".localCgM");
        const auto& tensor = checked(element.inertiaAtLocalCgKgM2, {model.key.modelId, "F", "CG_F", "kg*m^2"}, p + ".inertia");
        for (const auto* source : {&*element.localCgM.source, &*element.inertiaAtLocalCgKgM2.source})
            if (source->domainReference != model.domain.id + "/" + model.domain.version)
                fail(ErrorCode::InvalidDomain, p, "catalog model domain conflict");
        if (element.shape == MassShape::PointMass) {
            if (std::any_of(tensor.begin(), tensor.end(), [](double x) { return x != 0; }))
                fail(ErrorCode::InvalidInertia, p, "point_mass requires explicit zero own inertia");
        } else
            diagnostics_.push_back(inertia(tensor, p));
        const auto& transform = mount(element.mountId);
        parts[groupIndex(element.group)].push_back({catalogMass(catalog_, element.instanceId), add(transform.t, transformVector(transform.r, cg)), multiply(multiply(transform.r, tensor), transpose(transform.r))});
    }
    for (std::size_t i = 0; i < 5; ++i) {
        groups_[i] = aggregate(parts[i]);
        diagnostics_.push_back(inertia(groups_[i].inertiaAtCgKgM2, "groups[" + std::to_string(i) + "]"));
    }
    total_ = aggregate({groups_.begin(), groups_.end()});
    diagnostics_.push_back(inertia(total_.inertiaAtCgKgM2, "total"));
    for (std::size_t i = 0; i < 4; ++i) {
        const auto& w = d.wheels[i];
        auto& out = wheels_[i];
        const auto& transform = mount(w.mountId);
        const auto p = "wheels[" + std::to_string(i) + "]";
        const auto get = [&]<class T>(const Parameter<T>& parameter, std::string unit) -> T { return checked(parameter, {d.identity, w.mountId, "O_" + w.mountId, std::move(unit)}, p); };
        out.centerM = add(transform.t, transformVector(transform.r, get(w.centerM, "m")));
        out.contactM = add(transform.t, transformVector(transform.r, get(w.contactM, "m")));
        out.loadedRadiusM = get(w.loadedRadiusM, "m");
        out.effectiveRadiusM = get(w.effectiveRadiusM, "m");
        out.spinInertiaKgM2 = get(w.spinInertiaKgM2, "kg*m^2");
        out.carrierToB = transform.r;
        out.spinAxisB = transformVector(transform.r, {0, 1, 0});
        if (out.loadedRadiusM <= 0 || out.effectiveRadiusM <= 0)
            fail(ErrorCode::InvalidGeometry, p, "nonpositive radius");
        for (std::size_t j = 0; j < 3; ++j)
            if (!close(out.contactM[j], out.centerM[j] - (j == 2 ? out.loadedRadiusM : 0)))
                fail(ErrorCode::InvalidGeometry, p, "P must equal W-Rloaded*eZ");
        const auto shift = parallelAxis(subtract(groups_[i + 1].cgM, out.centerM));
        Tensor3 aboutW = groups_[i + 1].inertiaAtCgKgM2;
        for (std::size_t j = 0; j < 9; ++j)
            aboutW[j] = finite(aboutW[j] + groups_[i + 1].massKg * shift[j], p);
        const auto product = transformVector(aboutW, out.spinAxisB);
        double upper = 0;
        for (std::size_t j = 0; j < 3; ++j)
            upper = finite(upper + out.spinAxisB[j] * product[j], p);
        if (out.spinInertiaKgM2 <= 0 || (out.spinInertiaKgM2 > upper && !close(out.spinInertiaKgM2, upper)))
            fail(ErrorCode::InvalidInertia, p, "spin exceeds locked inertia about W axis");
        if (w.rotor) {
            (void)get(w.rotor->massKg, "kg");
            (void)get(w.rotor->transverseInertiaKgM2, "kg*m^2");
        }
    }
    freezeIdentity();
}
PrototypeAssembly::PrototypeAssembly(ComponentCatalog catalog, LegacyAssemblyInput input)
    : catalog_(std::move(catalog)), input_(std::move(input)) {
    const auto& legacy = std::get<LegacyAssemblyInput>(input_);
    const auto& v = legacy.vehicle;
    const auto& m = v.massProperties();
    const auto& g = v.geometry();
    groups_[0] = {m.sprungKg, g.sprungCgM.value, m.sprungInertiaAtCgKgM2};
    for (std::size_t i = 0; i < 4; ++i) {
        groups_[i + 1] = {m.unsprungKg[i], g.unsprungCgM[i], m.lockedInertiaAtUnsprungCgKgM2[i]};
        wheels_[i] = {g.wheelCenterM[i], g.contactPointM[i], {0, 1, 0}, identityRotation, g.loadedRadiusM[i], g.effectiveRadiusM[i], m.spinInertiaKgM2[i]};
    }
    std::set<std::string> ids;
    for (std::size_t i = 0; i < 5; ++i) {
        if (!ids.insert(legacy.instanceIds[i]).second)
            reject(AssemblyErrorCode::DuplicateMassOwnership, legacy.instanceIds[i]);
        if (catalogMass(catalog_, legacy.instanceIds[i]) != groups_[i].massKg)
            fail(ErrorCode::InconsistentMass, legacy.instanceIds[i], "catalog/v1 aggregate mass mismatch");
    }
    total_ = {m.totalMassKg.value, g.totalCgM, m.totalLockedInertiaAtCgKgM2.value};
    diagnostics_ = m.inertiaDiagnostics;
    freezeIdentity();
}
PrototypeAssembly PrototypeAssembly::fromLegacy(ComponentCatalog catalog, LegacyAssemblyInput input) {
    return PrototypeAssembly(std::move(catalog), std::move(input));
}
const AssemblyTransform& PrototypeAssembly::mountTransform(const std::string& mountId) const {
    if (mountId == "B") {
        static const AssemblyTransform fixedB;
        return fixedB;
    }
    if (std::holds_alternative<LegacyAssemblyInput>(input_))
        reject(AssemblyErrorCode::UnavailableMountTransform, mountId);
    const auto found = mountTransforms_.find(mountId);
    if (found == mountTransforms_.end())
        reject(AssemblyErrorCode::MissingMount, mountId);
    return found->second;
}
void PrototypeAssembly::freezeIdentity() {
    Encoding e;
    e.text("prototype-assembly-geometry-1");
    e.text("prototype-mass-ownership-1");
    e.text(catalog_.canonicalBytes());
    std::visit([&](const auto& d) {
        using T = std::decay_t<decltype(d)>;
        if constexpr (std::is_same_v<T, LegacyAssemblyInput>) {
            e.text("v1-parent");
            e.text(d.vehicle.canonicalBytes());
            for (const auto& id : d.instanceIds)
                e.text(id);
        } else {
            e.text("general");
            e.text(d.identity);
            e.text(d.configurationId);
            e.text(d.loadingId);
            auto nodes = d.mounts;
            std::sort(nodes.begin(), nodes.end(), [](const auto& a, const auto& b) { return a.id < b.id; });
            e.number(static_cast<double>(nodes.size()));
            for (const auto& n : nodes) {
                e.text(n.id);
                e.text(n.parentId);
                e.parameter(n.rotation);
                e.parameter(n.translationM);
            }
            auto elements = d.elements;
            std::sort(elements.begin(), elements.end(), [](const auto& a, const auto& b) { return a.massElementId < b.massElementId; });
            e.number(static_cast<double>(elements.size()));
            for (const auto& a : elements) {
                e.text(a.instanceId);
                e.text(a.massElementId);
                e.text(a.mountId);
                e.number(static_cast<double>(groupIndex(a.group)));
                e.number(static_cast<double>(a.shape));
                e.parameter(a.localCgM);
                e.parameter(a.inertiaAtLocalCgKgM2);
                auto coverage = a.coveredInstanceIds.value_or(std::vector<std::string>{});
                std::sort(coverage.begin(), coverage.end());
                e.number(static_cast<double>(coverage.size()));
                for (const auto& id : coverage)
                    e.text(id);
            }
            for (const auto& w : d.wheels) {
                e.text(w.mountId);
                e.parameter(w.centerM);
                e.parameter(w.contactM);
                e.parameter(w.loadedRadiusM);
                e.parameter(w.effectiveRadiusM);
                e.parameter(w.spinInertiaKgM2);
                e.text(w.rotor ? "rotor" : "missing");
                if (w.rotor) {
                    e.parameter(w.rotor->massKg);
                    e.parameter(w.rotor->transverseInertiaKgM2);
                }
            }
        }
    },
               input_);
    canonical_ = std::move(e.bytes);
    hash_ = common::sha256(canonical_);
}
ComponentVehicle PrototypeAssembly::toLegacy() const {
    if (const auto* legacy = std::get_if<LegacyAssemblyInput>(&input_))
        return legacy->vehicle;
    reject(AssemblyErrorCode::UnsupportedLegacyGeometry, "missing explicit v1 source/domain mapping");
}
ComponentVehicle PrototypeAssembly::toLegacy(VehicleDefinition mapping) const {
    const ComponentVehicle candidate(std::move(mapping));
    const auto& g = candidate.geometry();
    const auto& m = candidate.massProperties();
    std::vector<std::string> paths;
    const auto exact = [&](bool ok, std::string path) { if (!ok) paths.push_back(std::move(path)); };
    const auto compare = [&](const auto& actual, const auto& expected, const std::string& path) {
        each(actual, [&](double x, std::size_t i) {
            double ref;
            if constexpr (std::is_same_v<std::decay_t<decltype(expected)>, double>)
                ref = expected;
            else
                ref = expected[i];
            if (!close(x, ref))
                paths.push_back(path + "[" + std::to_string(i) + "]");
        });
    };
    std::visit([&](const auto& input) {
        using T = std::decay_t<decltype(input)>;
        if constexpr (std::is_same_v<T, AssemblyDefinition>) {
            exact(input.identity == candidate.definition().identity, "identity");
            exact(input.configurationId == candidate.definition().configurationId, "configurationId");
            exact(input.loadingId == candidate.definition().loadingId, "loadingId");
        } else {
            exact(input.vehicle.definition().identity == candidate.definition().identity, "identity");
            exact(input.vehicle.definition().configurationId == candidate.definition().configurationId, "configurationId");
            exact(input.vehicle.definition().loadingId == candidate.definition().loadingId, "loadingId");
        }
    },
               input_);
    exact(total_.cgM[0] == 0 && total_.cgM[1] == 0 && total_.cgM[2] > 0, "total.cgM");
    compare(total_.cgM, g.totalCgM, "total.cgM");
    exact(total_.massKg == m.totalMassKg.value, "total.massKg");
    compare(total_.inertiaAtCgKgM2, m.totalLockedInertiaAtCgKgM2.value, "total.inertia");
    compare(groups_[0].cgM, g.sprungCgM.value, "sprung.cgM");
    exact(groups_[0].massKg == m.sprungKg, "sprung.massKg");
    compare(groups_[0].inertiaAtCgKgM2, m.sprungInertiaAtCgKgM2, "sprung.inertia");
    for (std::size_t i = 0; i < 4; ++i) {
        const auto& w = wheels_[i];
        const auto p = "wheels[" + std::to_string(i) + "]";
        exact(w.carrierToB == identityRotation, p + ".carrierToB");
        exact(w.contactM == g.contactPointM[i], p + ".contactM");
        exact(w.centerM == g.wheelCenterM[i], p + ".centerM");
        exact(w.loadedRadiusM == g.loadedRadiusM[i] && w.effectiveRadiusM == g.effectiveRadiusM[i], p + ".radii");
        exact(w.spinInertiaKgM2 == m.spinInertiaKgM2[i], p + ".spinInertia");
        exact(groups_[i + 1].massKg == m.unsprungKg[i], p + ".massKg");
        compare(groups_[i + 1].cgM, g.unsprungCgM[i], p + ".cgM");
        compare(groups_[i + 1].inertiaAtCgKgM2, m.lockedInertiaAtUnsprungCgKgM2[i], p + ".inertia");
    }
    if (!paths.empty())
        throw AssemblyError(AssemblyErrorCode::UnsupportedLegacyGeometry, std::move(paths));
    return candidate;
}
void PrototypeAssembly::validateRotorPartitions() const {
    const auto* d = std::get_if<AssemblyDefinition>(&input_);
    if (!d)
        reject(AssemblyErrorCode::MissingRotorPartition, "v1 has no rotor partition");
    for (std::size_t i = 0; i < 4; ++i) {
        const auto p = "wheels[" + std::to_string(i) + "].rotor";
        const auto& w = d->wheels[i];
        if (!w.rotor)
            reject(AssemblyErrorCode::MissingRotorPartition, p);
        const auto& wheel = wheels_[i];
        const auto& u = groups_[i + 1];
        const double mr = *w.rotor->massKg.value, jp = *w.rotor->transverseInertiaKgM2.value, j = wheel.spinInertiaKgM2;
        if (mr <= 0 || mr >= u.massKg || jp <= 0 || j > 2 * jp)
            reject(AssemblyErrorCode::InvalidRotorPartition, p);
        const auto rt = transpose(wheel.carrierToB);
        auto residual = multiply(multiply(rt, u.inertiaAtCgKgM2), wheel.carrierToB);
        const auto shift = parallelAxis(transformVector(rt, subtract(u.cgM, wheel.centerM)));
        const double coefficient = finite(mr * u.massKg / (u.massKg - mr), p);
        for (std::size_t k = 0; k < 9; ++k)
            residual[k] = finite(residual[k] - coefficient * shift[k] - (k == 4 ? j : (k == 0 || k == 8 ? jp : 0)), p);
        try {
            (void)inertia(residual, p, true);
        } catch (const ComponentError&) {
            reject(AssemblyErrorCode::InvalidRotorPartition, p);
        }
    }
}
} // namespace vehicle::prototype
