#include "vehicle/component_suspension.hpp"
#include "vehicle/prototype_dynamics.hpp"
#include "vehicle/common/sha256.hpp"
#include <algorithm>
#include <bit>
#include <charconv>
#include <cmath>
#include <functional>
#include <limits>
#include <memory>
#include <mutex>
#include <numbers>
#include <numeric>
#include <thread>
#include <type_traits>
#include <tuple>
#include <utility>

namespace vehicle::component_suspension {
std::string_view errorCodeName(ErrorCode code) {
    switch (code) {
#define FE(n)          \
    case ErrorCode::n: \
        return #n
        FE(MissingParameter);
        FE(MissingSource);
        FE(MissingDomain);
        FE(InvalidSource);
        FE(InvalidUnits);
        FE(InvalidParameter);
        FE(InvalidProgram);
        FE(UnknownContract);
        FE(ConfigurationMismatch);
        FE(MissingRotorPartition);
        FE(UnsupportedRotor);
        FE(StaticEquilibriumUnavailable);
        FE(StaticTangentialBiasUnsupported);
        FE(MissingSteeringKinematics);
        FE(UnsupportedRoad);
        FE(AngleDomain);
        FE(TravelLimit);
        FE(LiftUnsupported);
        FE(ContactFailure);
        FE(NonFiniteInput);
        FE(NonFiniteForce);
        FE(NonFiniteEvaluation);
        FE(MassMatrixInvalid);
        FE(SpectrumNotConverged);
        FE(SolveResidual);
        FE(DerivativeFailure);
        FE(OwnershipViolation);
        FE(PowerResidual);
        FE(EnergyBudget);
        FE(InvalidTargetTime);
        FE(NumericalStepLimit);
        FE(StepExhausted);
        FE(EventUnresolved);
        FE(ResourceFailure);
        FE(StagePortFailure);
#undef FE
    }
    throw std::invalid_argument("full: unknown error enum");
}
FullError::FullError(ErrorCode c, std::string p, std::string r, ErrorContext x,
                     std::optional<WheelId> w, std::optional<wheel_contact::ErrorCode> u,
                     std::optional<component::ErrorCode> cc, std::optional<prototype::StagePortErrorCode> pc)
    : std::invalid_argument("full:" + std::string(errorCodeName(c)) + ":" + p + ":" + r),
      code_(c), path_(std::move(p)), reason_(std::move(r)), context_(std::move(x)),
      wheel_(w), upstream_(u), component_(cc), stagePort_(pc) {}
namespace {
// Neumaier compensation preserves low bits when world-origin moment terms cancel.
// Each component stays binary64; all physical terms keep their original frame and point.
struct BalanceSum {
    Vector3 sum{}, correction{};
    void addComponent(std::size_t j, double term) {
        const double next = sum[j] + term;
        correction[j] += std::abs(sum[j]) >= std::abs(term) ? (sum[j] - next) + term : (term - next) + sum[j];
        sum[j] = next;
    }
    void addTerm(const Vector3& term) {
        for (std::size_t j = 0; j < 3; ++j)
            addComponent(j, term[j]);
    }
    // Retain each product's low part before the large world-origin terms cancel.
    // FMA recovers a*b - rounded(a*b) in binary64; no rounded cross product is formed.
    void addCross(const Vector3& a, const Vector3& b) {
        for (std::size_t j = 0; j < 3; ++j) {
            const auto k = (j + 1) % 3, l = (j + 2) % 3;
            const double positive = a[k] * b[l], negative = a[l] * b[k];
            addComponent(j, positive);
            addComponent(j, std::fma(a[k], b[l], -positive));
            addComponent(j, -negative);
            addComponent(j, -std::fma(a[l], b[k], -negative));
        }
    }
    Vector3 value() const {
        return {sum[0] + correction[0], sum[1] + correction[1], sum[2] + correction[2]};
    }
};
// Stage-A failure capture is bounded by construction: one record per worker thread and at most
// maximumFailureRecords per process. Nothing here runs unless the momentum gate already failed.
struct FailureLog {
    std::mutex mutex;
    std::vector<FailureRecord> records;
};
FailureLog& failureLog() {
    static FailureLog log;
    return log;
}
thread_local bool failureRecorded = false;
DiagnosticHarness& diagnosticHarness() {
    static DiagnosticHarness harness;
    return harness;
}
constexpr std::size_t maximumFailureRecords = 16;
// Mirrors the momentum gate's per-axis arithmetic one-to-one (same literals, same order) so the
// recorded scale, threshold and verdict are the values the gate actually used.
BalanceAxisDiagnostic balanceSample(double lhs, double rhs) {
    BalanceAxisDiagnostic sample;
    sample.lhs = lhs;
    sample.rhs = rhs;
    sample.residual = lhs - rhs;
    sample.scale = std::max({1., std::abs(lhs), std::abs(rhs)});
    sample.threshold = 1e-10 * sample.scale;
    sample.exceedanceRatio = std::abs(sample.residual) / sample.threshold;
    sample.exceeded = std::abs(sample.residual) > sample.threshold;
    return sample;
}
void captureBalanceFailure(ErrorContext& ctx, const BalanceDiagnostics& balance,
                           std::optional<unsigned> divisor) {
    auto record = std::make_shared<FailureRecord>();
    record->selector = diagnosticHarness().selector;
    record->sourceHead = diagnosticHarness().sourceHead;
    record->executableIdentity = diagnosticHarness().executableIdentity;
    record->configurationSha256 = ctx.configurationSha256;
    record->requestId = ctx.requestId;
    record->trialId = ctx.trialId;
    record->stageId = ctx.stageId;
    record->timeS = ctx.timeS;
    record->divisor = divisor;
    record->workerThread = static_cast<unsigned long long>(std::hash<std::thread::id>{}(std::this_thread::get_id()));
    if (ctx.progress) {
        record->stepCaptured = true;
        record->stepS = ctx.progress->stepS;
        record->acceptedInternalSteps = ctx.progress->acceptedInternalSteps;
        record->rejectedTrials = ctx.progress->rejectedTrials;
        record->totalTrials = ctx.progress->totalTrials;
    }
    record->balance = balance;
    ctx.failure = record;
    if (!failureRecorded) {
        failureRecorded = true;
        std::lock_guard<std::mutex> lock(failureLog().mutex);
        if (failureLog().records.size() < maximumFailureRecords)
            failureLog().records.push_back(*record);
    }
}
} // namespace
void setDiagnosticHarness(DiagnosticHarness value) {
    diagnosticHarness() = std::move(value);
}
std::vector<FailureRecord> firstFailureRecords() {
    std::lock_guard<std::mutex> lock(failureLog().mutex);
    return failureLog().records;
}
namespace {
constexpr std::size_t N = 18;
constexpr double pi = std::numbers::pi;
[[noreturn]] void fail(ErrorCode c, const std::string& p, const std::string& r,
                       const ErrorContext& x = {}, std::optional<WheelId> w = {}) {
    throw FullError(c, p, r, x, w);
}
void need(std::string_view s, const std::string& p, ErrorCode c = ErrorCode::MissingParameter) {
    if (s.find_first_not_of(" \t\r\n") == std::string_view::npos)
        fail(c, p, "missing");
}
template <class T>
T given(const std::optional<T>& x, const std::string& p,
        ErrorCode c = ErrorCode::MissingParameter) {
    if (!x)
        fail(c, p, "missing");
    return *x;
}
double finite(double x, const std::string& p, const ErrorContext& c = {}) {
    if (!std::isfinite(x))
        fail(ErrorCode::NonFiniteInput, p, "non-finite", c);
    return x;
}
void inside(double x, Range r, const std::string& p, ErrorCode code = ErrorCode::InvalidParameter,
            const ErrorContext& c = {}, std::optional<WheelId> w = {}) {
    finite(x, p, c);
    if (x < r.lo || x > r.hi)
        fail(code, p, "outside frozen interval", c, w);
}
void rangeCheck(Range r, const std::string& p) {
    if (!std::isfinite(r.lo) || !std::isfinite(r.hi) || r.lo > r.hi)
        fail(ErrorCode::MissingDomain, p, "invalid finite interval");
}
bool hashValid(std::string_view x) {
    return x.size() == 64 && x != std::string(64, '0') && std::all_of(x.begin(), x.end(), [](char c) { return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'); });
}
struct Encoding {
    std::map<std::string, std::string> fields;
    void text(const std::string& p, const std::string& s) { fields.emplace(p, s); }
    void number(const std::string& p, double x) {
        finite(x, p);
        if (x == 0)
            x = 0;
        char b[64];
        auto r = std::to_chars(b, b + 64, x, std::chars_format::general, std::numeric_limits<double>::max_digits10);
        if (r.ec != std::errc{})
            fail(ErrorCode::NonFiniteEvaluation, p, "encoding");
        text(p, {b, r.ptr});
    }
    void range(const std::string& p, Range r) {
        number(p + ".lo", r.lo);
        number(p + ".hi", r.hi);
    }
    void source(const std::string& p, const SourceRecord& s) {
        text(p + ".source", std::string(component::sourceName(given(s.source, p))));
        for (const auto& [n, v] : std::initializer_list<std::pair<const char*, const std::string&>>{
                 {"sourceReference", s.sourceReference}, {"sourceHash", s.sourceHash}, {"applicableIdentity", s.applicableIdentity}, {"sourceVersion", s.sourceVersion}, {"originalUnits", s.originalUnits}, {"siUnits", s.siUnits}, {"conversionReference", s.conversionReference}, {"frame", s.frame}, {"referencePoint", s.referencePoint}, {"quantityDefinition", s.quantityDefinition}, {"extractionDate", s.extractionDate}, {"licenseStatus", s.licenseStatus}, {"uncertainty", s.uncertainty}, {"domainReference", s.domainReference}, {"fixedConstraint", s.fixedConstraint}})
            text(p + "." + n, v);
        number(p + ".rangeCount", static_cast<double>(s.valueRangeSI.size()));
        for (std::size_t i = 0; i < s.valueRangeSI.size(); ++i)
            range(p + ".range" + std::to_string(i), s.valueRangeSI[i]);
        text(p + ".calibration", s.calibration ? "present" : "absent");
        if (s.calibration) {
            const auto& c = *s.calibration;
            text(p + ".method", c.method);
            text(p + ".calibrationGroup", c.calibrationGroup);
            text(p + ".calibrationHash", c.calibrationHash);
            text(p + ".holdoutGroup", c.holdoutGroup);
            text(p + ".holdoutHash", c.holdoutHash);
            number(p + ".calibrationRuns.size", static_cast<double>(c.calibrationRuns.size()));
            number(p + ".holdoutRuns.size", static_cast<double>(c.holdoutRuns.size()));
            for (std::size_t i = 0; i < c.calibrationRuns.size(); ++i)
                text(p + ".calRun" + std::to_string(i), c.calibrationRuns[i]);
            for (std::size_t i = 0; i < c.holdoutRuns.size(); ++i)
                text(p + ".valRun" + std::to_string(i), c.holdoutRuns[i]);
        }
    }
    std::string bytes(std::string_view schema) const {
        auto rec = [](std::string_view p, std::string_view s) { return std::to_string(p.size()) + ":" + std::string(p) + std::to_string(s.size()) + ":" + std::string(s) + "\n"; };
        std::string r = rec("schema", schema);
        for (const auto& [p, s] : fields)
            r += rec(p, s);
        return r;
    }
};
void sourceCheck(const SourceRecord& s, const std::string& p, const std::string& id,
                 const std::string& unit, const std::string& domain, const std::string& frame,
                 const std::string& point, std::size_t count = 1) {
    auto src = given(s.source, p + ".source", ErrorCode::MissingSource);
    switch (src) {
    case component::Source::OfficialSpec:
    case component::Source::Measured:
    case component::Source::Calibrated:
    case component::Source::Estimated:
    case component::Source::Assumed:
        break;
    default:
        fail(ErrorCode::InvalidSource, p, "unknown provenance");
    }
    for (const auto& [n, v] : std::initializer_list<std::pair<const char*, const std::string&>>{
             {"sourceReference", s.sourceReference}, {"sourceHash", s.sourceHash}, {"applicableIdentity", s.applicableIdentity}, {"sourceVersion", s.sourceVersion}, {"originalUnits", s.originalUnits}, {"siUnits", s.siUnits}, {"conversionReference", s.conversionReference}, {"frame", s.frame}, {"referencePoint", s.referencePoint}, {"quantityDefinition", s.quantityDefinition}, {"extractionDate", s.extractionDate}, {"licenseStatus", s.licenseStatus}, {"uncertainty", s.uncertainty}, {"domainReference", s.domainReference}})
        need(v, p + "." + n, ErrorCode::MissingSource);
    if (!hashValid(s.sourceHash) || s.applicableIdentity != id)
        fail(ErrorCode::InvalidSource, p, "hash/identity");
    if (s.siUnits != unit || s.frame != frame || s.referencePoint != point)
        fail(ErrorCode::InvalidUnits, p, "SI/frame/point mismatch");
    if (s.domainReference != domain || s.valueRangeSI.size() != count)
        fail(ErrorCode::MissingDomain, p, "source domain");
    for (auto r : s.valueRangeSI)
        rangeCheck(r, p);
    if (src == component::Source::Calibrated) {
        const auto& c = given(s.calibration, p + ".calibration", ErrorCode::MissingSource);
        if (c.method.empty() || !hashValid(c.calibrationHash) || !hashValid(c.holdoutHash) || c.calibrationHash == c.holdoutHash || c.calibrationGroup.empty() || c.holdoutGroup.empty() || c.calibrationGroup == c.holdoutGroup || c.calibrationRuns.empty() || c.holdoutRuns.empty())
            fail(ErrorCode::InvalidSource, p, "independent holdout missing");
        for (const auto& r : c.calibrationRuns)
            if (r.empty() || std::find(c.holdoutRuns.begin(), c.holdoutRuns.end(), r) != c.holdoutRuns.end())
                fail(ErrorCode::InvalidSource, p, "shared original run");
        for (const auto& r : c.holdoutRuns)
            need(r, p, ErrorCode::InvalidSource);
    }
}
template <class T>
void encodeParameter(Encoding& e, const std::string& p, const Parameter<T>& x) {
    const auto& v = given(x.value, p);
    const auto& s = given(x.source, p + ".source", ErrorCode::MissingSource);
    if constexpr (std::is_same_v<T, double>)
        e.number(p, v);
    else
        for (std::size_t i = 0; i < v.size(); ++i)
            e.number(p + "[" + std::to_string(i) + "]", v[i]);
    e.source(p + ".source", s);
}
struct Dual {
    double value{}, tangent{};
    Dual() = default;
    Dual(double v)
        : value(v) {}
    Dual(double v, double d)
        : value(v), tangent(d) {}
    Dual& operator+=(Dual x) {
        value += x.value;
        tangent += x.tangent;
        return *this;
    }
};
Dual operator+(Dual a, Dual b) {
    return {a.value + b.value, a.tangent + b.tangent};
}
Dual operator-(Dual a, Dual b) {
    return {a.value - b.value, a.tangent - b.tangent};
}
Dual operator-(Dual a) {
    return {-a.value, -a.tangent};
}
Dual operator*(Dual a, Dual b) {
    return {a.value * b.value, a.tangent * b.value + a.value * b.tangent};
}
Dual operator/(Dual a, Dual b) {
    return {a.value / b.value, (a.tangent * b.value - a.value * b.tangent) / (b.value * b.value)};
}
double val(double x) {
    return x;
}
double val(Dual x) {
    return x.value;
}
double tangent(double) {
    return 0;
}
double tangent(Dual x) {
    return x.tangent;
}
struct WideDual {
    double value{};
    std::array<double, 8> gradient{};
    WideDual() = default;
    WideDual(double v)
        : value(v) {}
    WideDual& operator+=(const WideDual& x) {
        value += x.value;
        for (std::size_t i = 0; i < 8; ++i)
            gradient[i] += x.gradient[i];
        return *this;
    }
};
WideDual operator+(const WideDual& a, const WideDual& b) {
    WideDual r(a.value + b.value);
    for (std::size_t i = 0; i < 8; ++i)
        r.gradient[i] = a.gradient[i] + b.gradient[i];
    return r;
}
WideDual operator-(const WideDual& a, const WideDual& b) {
    WideDual r(a.value - b.value);
    for (std::size_t i = 0; i < 8; ++i)
        r.gradient[i] = a.gradient[i] - b.gradient[i];
    return r;
}
WideDual operator-(const WideDual& a) {
    return WideDual(0) - a;
}
WideDual operator*(const WideDual& a, const WideDual& b) {
    WideDual r(a.value * b.value);
    for (std::size_t i = 0; i < 8; ++i)
        r.gradient[i] = a.gradient[i] * b.value + a.value * b.gradient[i];
    return r;
}
WideDual operator/(const WideDual& a, const WideDual& b) {
    WideDual r(a.value / b.value);
    for (std::size_t i = 0; i < 8; ++i)
        r.gradient[i] = (a.gradient[i] * b.value - a.value * b.gradient[i]) / (b.value * b.value);
    return r;
}
double val(const WideDual& x) {
    return x.value;
}
double tangent(const WideDual& x) {
    double result = 0;
    for (double v : x.gradient) {
        if (!std::isfinite(v))
            return v;
        result = std::max(result, std::abs(v));
    }
    return result;
}
double partial(Dual x, std::size_t) {
    return x.tangent;
}
double partial(const WideDual& x, std::size_t direction) {
    return x.gradient[direction];
}
WideDual chain(WideDual x, double value, double slope) {
    x.value = value;
    for (double& v : x.gradient)
        v *= slope;
    return x;
}
template <class T>
bool zero(T x) {
    return val(x) == 0 && tangent(x) == 0;
}
template <class F>
void bits(unsigned mask, F f) {
    while (mask) {
        unsigned i = std::countr_zero(mask);
        f(i);
        mask &= mask - 1;
    }
}
double sn(double x) {
    return std::sin(std::remainder(x, 2 * pi));
}
double cs(double x) {
    return std::cos(std::remainder(x, 2 * pi));
}
double sq(double x) {
    return std::sqrt(x);
}
double at(double x) {
    return std::atan(x);
}
double ex(double x) {
    return std::exp(x);
}
Dual sn(Dual x) {
    return {sn(x.value), cs(x.value) * x.tangent};
}
Dual cs(Dual x) {
    return {cs(x.value), -sn(x.value) * x.tangent};
}
Dual sq(Dual x) {
    double r = sq(x.value);
    return {r, x.tangent / (2 * r)};
}
Dual at(Dual x) {
    return {at(x.value), x.tangent / (1 + x.value * x.value)};
}
Dual ex(Dual x) {
    double r = ex(x.value);
    return {r, r * x.tangent};
}
WideDual sn(const WideDual& x) {
    return chain(x, sn(x.value), cs(x.value));
}
WideDual cs(const WideDual& x) {
    return chain(x, cs(x.value), -sn(x.value));
}
WideDual sq(const WideDual& x) {
    return chain(x, sq(x.value), 1 / (2 * sq(x.value)));
}
WideDual at(const WideDual& x) {
    return chain(x, at(x.value), 1 / (1 + x.value * x.value));
}
WideDual ex(const WideDual& x) {
    return chain(x, ex(x.value), ex(x.value));
}
template <class T>
T absolute(T x) {
    return val(x) < 0 ? -x : x;
}
template <class T>
T sign(T x) {
    return T(std::copysign(1., val(x)));
}
template <class T>
T atanTwo(T y, T x) {
    if constexpr (std::is_same_v<T, double>)
        return std::atan2(y, x);
    else {
        double den = x.value * x.value + y.value * y.value;
        if (!(den > 0))
            fail(ErrorCode::DerivativeFailure, "atan2", "zero denominator");
        if constexpr (std::is_same_v<T, WideDual>) {
            WideDual r(std::atan2(y.value, x.value));
            for (std::size_t i = 0; i < 8; ++i)
                r.gradient[i] = (x.value * y.gradient[i] - y.value * x.gradient[i]) / den;
            return r;
        } else
            return {std::atan2(y.value, x.value), (x.value * y.tangent - y.value * x.tangent) / den};
    }
}
template <class T>
struct Jet2 {
    T value{};
    std::array<T, N> g{};
    std::array<T, 78> h{};
    unsigned mask{};
    Jet2() = default;
    Jet2(double v)
        : value(v) {}
    static Jet2 seed(T v, std::size_t i) {
        Jet2 r;
        r.value = v;
        r.g[i] = 1.;
        r.mask = 1u << i;
        return r;
    }
    static int nonlinearIndex(std::size_t i) {
        if (i >= 2 && i < 10)
            return static_cast<int>(i) - 2;
        if (i >= 14)
            return static_cast<int>(i) - 6;
        return -1;
    }
    T hessian(std::size_t i, std::size_t j) const {
        int a = nonlinearIndex(i), b = nonlinearIndex(j);
        if (a < 0 || b < 0)
            return T(0);
        if (a < b)
            std::swap(a, b);
        return h[static_cast<std::size_t>(a * (a + 1) / 2 + b)];
    }
    void setHessian(std::size_t i, std::size_t j, T x) {
        int a = nonlinearIndex(i), b = nonlinearIndex(j);
        if (a < 0 || b < 0) {
            if (!zero(x))
                fail(ErrorCode::DerivativeFailure, "kinematics.affineCoordinates", "nonlinear X/Y/chi term");
            return;
        }
        if (a < b)
            std::swap(a, b);
        h[static_cast<std::size_t>(a * (a + 1) / 2 + b)] = x;
    }
};
template <class T>
Jet2<T> operator+(const Jet2<T>& a, const Jet2<T>& b) {
    if (a.mask == 0 && zero(a.value))
        return b;
    if (b.mask == 0 && zero(b.value))
        return a;
    Jet2<T> r;
    r.value = a.value + b.value;
    r.mask = a.mask | b.mask;
    bits(r.mask, [&](unsigned i) {r.g[i]=a.g[i]+b.g[i];bits(r.mask&((1u<<(i+1))-1),[&](unsigned j){r.setHessian(i,j,a.hessian(i,j)+b.hessian(i,j));}); });
    return r;
}
template <class T>
Jet2<T> operator-(const Jet2<T>& a, const Jet2<T>& b) {
    if (b.mask == 0 && zero(b.value))
        return a;
    Jet2<T> r;
    r.value = a.value - b.value;
    r.mask = a.mask | b.mask;
    bits(r.mask, [&](unsigned i) {r.g[i]=a.g[i]-b.g[i];bits(r.mask&((1u<<(i+1))-1),[&](unsigned j){r.setHessian(i,j,a.hessian(i,j)-b.hessian(i,j));}); });
    return r;
}
template <class T>
Jet2<T> operator-(const Jet2<T>& a) {
    return Jet2<T>(0) - a;
}
template <class T>
Jet2<T> operator*(const Jet2<T>& a, const Jet2<T>& b) {
    Jet2<T> r;
    if ((a.mask == 0 && zero(a.value)) || (b.mask == 0 && zero(b.value)))
        return r;
    r.value = a.value * b.value;
    r.mask = a.mask | b.mask;
    bits(r.mask, [&](unsigned i) {r.g[i]=a.g[i]*b.value+a.value*b.g[i];bits(r.mask&((1u<<(i+1))-1),[&](unsigned j){r.setHessian(i,j,a.hessian(i,j)*b.value+a.g[i]*b.g[j]+a.g[j]*b.g[i]+a.value*b.hessian(i,j));}); });
    return r;
}
template <class T>
Jet2<T> unary(const Jet2<T>& a, T f, T fp, T fpp) {
    Jet2<T> r;
    r.value = f;
    r.mask = a.mask;
    bits(r.mask, [&](unsigned i) {r.g[i]=fp*a.g[i];bits(r.mask&((1u<<(i+1))-1),[&](unsigned j){r.setHessian(i,j,fpp*a.g[i]*a.g[j]+fp*a.hessian(i,j));}); });
    return r;
}
template <class T>
Jet2<T> inverse(const Jet2<T>& a) {
    T r = T(1) / a.value;
    return unary(a, r, -r * r, T(2) * r * r * r);
}
template <class T>
Jet2<T> operator/(const Jet2<T>& a, const Jet2<T>& b) {
    return a * inverse(b);
}
template <class T>
Jet2<T> sn(const Jet2<T>& a) {
    return unary(a, sn(a.value), cs(a.value), -sn(a.value));
}
template <class T>
Jet2<T> cs(const Jet2<T>& a) {
    return unary(a, cs(a.value), -sn(a.value), -cs(a.value));
}
template <class T>
struct First {
    T value{};
    std::array<T, N> g{};
    unsigned mask{};
    First() = default;
    First(double v)
        : value(v) {}
};
template <class T>
First<T> operator+(const First<T>& a, const First<T>& b) {
    First<T> r;
    r.value = a.value + b.value;
    r.mask = a.mask | b.mask;
    bits(r.mask, [&](unsigned i) { r.g[i] = a.g[i] + b.g[i]; });
    return r;
}
template <class T>
First<T> operator*(const First<T>& a, const First<T>& b) {
    First<T> r;
    if ((a.mask == 0 && zero(a.value)) || (b.mask == 0 && zero(b.value)))
        return r;
    r.value = a.value * b.value;
    r.mask = a.mask | b.mask;
    bits(r.mask, [&](unsigned i) { r.g[i] = a.g[i] * b.value + a.value * b.g[i]; });
    return r;
}
template <class T>
First<T> first(const Jet2<T>& a) {
    First<T> r;
    r.value = a.value;
    r.g = a.g;
    for (std::size_t i = 0; i < N; ++i)
        if (!zero(r.g[i]))
            r.mask |= 1u << i;
    return r;
}
template <class T>
First<T> derivative(const Jet2<T>& a, std::size_t j) {
    First<T> r;
    r.value = a.g[j];
    for (std::size_t i = 0; i < N; ++i) {
        r.g[i] = a.hessian(j, i);
        if (!zero(r.g[i]))
            r.mask |= 1u << i;
    }
    return r;
}
template <class T>
using V3 = std::array<T, 3>;
template <class T>
using M3 = std::array<T, 9>;
template <class T>
V3<T> add(const V3<T>& a, const V3<T>& b) {
    return {a[0] + b[0], a[1] + b[1], a[2] + b[2]};
}
template <class T>
V3<T> sub(const V3<T>& a, const V3<T>& b) {
    return {a[0] - b[0], a[1] - b[1], a[2] - b[2]};
}
template <class T>
V3<T> mul(const V3<T>& a, T b) {
    return {a[0] * b, a[1] * b, a[2] * b};
}
template <class T>
T dot(const V3<T>& a, const V3<T>& b) {
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
}
template <class T>
V3<T> cross(const V3<T>& a, const V3<T>& b) {
    return {a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]};
}
template <class T>
V3<T> mv(const M3<T>& a, const V3<T>& b) {
    V3<T> r{};
    for (std::size_t i = 0; i < 3; ++i)
        for (std::size_t j = 0; j < 3; ++j)
            r[i] = r[i] + a[i * 3 + j] * b[j];
    return r;
}
template <class T>
M3<T> transpose(const M3<T>& a) {
    return {a[0], a[3], a[6], a[1], a[4], a[7], a[2], a[5], a[8]};
}
template <class T>
M3<T> mm(const M3<T>& a, const M3<T>& b) {
    M3<T> r{};
    for (std::size_t i = 0; i < 3; ++i)
        for (std::size_t j = 0; j < 3; ++j)
            for (std::size_t k = 0; k < 3; ++k)
                r[i * 3 + j] = r[i * 3 + j] + a[i * 3 + k] * b[k * 3 + j];
    return r;
}
template <class T>
V3<T> castV(Vector3 x) {
    return {T(x[0]), T(x[1]), T(x[2])};
}
template <class T>
M3<T> castM(Tensor3 x) {
    M3<T> r;
    for (std::size_t i = 0; i < 9; ++i)
        r[i] = T(x[i]);
    return r;
}
template <class T>
M3<Jet2<T>> rotationIncrement(const Jet2<T>& a, int axis) {
    using J = Jet2<T>;
    J s = sn(a), v = J(-2) * sn(a / J(2)) * sn(a / J(2));
    if (axis == 0)
        return {J(0), J(0), J(0), J(0), v, -s, J(0), s, v};
    if (axis == 1)
        return {v, J(0), s, J(0), J(0), J(0), -s, J(0), v};
    return {v, -s, J(0), s, v, J(0), J(0), J(0), J(0)};
}
template <class T>
M3<T> composeIncrement(const M3<T>& a, const M3<T>& b) {
    auto r = mm(a, b);
    for (std::size_t i = 0; i < 9; ++i)
        r[i] = r[i] + a[i] + b[i];
    return r;
}
template <class T>
T velocity(const Jet2<T>& a, const std::array<T, N>& u) {
    T r{};
    for (std::size_t i = 0; i < N; ++i)
        r = r + a.g[i] * u[i];
    return r;
}
template <class T>
T bias(const Jet2<T>& a, const std::array<T, N>& u) {
    T r{};
    for (std::size_t i = 0; i < N; ++i)
        for (std::size_t j = 0; j < N; ++j)
            r = r + a.hessian(i, j) * u[i] * u[j];
    return r;
}
template <class T>
V3<T> values(const V3<Jet2<T>>& a) {
    return {a[0].value, a[1].value, a[2].value};
}
template <class T>
V3<T> velocities(const V3<Jet2<T>>& a, const std::array<T, N>& u) {
    return {velocity(a[0], u), velocity(a[1], u), velocity(a[2], u)};
}
template <class T>
V3<T> biases(const V3<Jet2<T>>& a, const std::array<T, N>& u) {
    return {bias(a[0], u), bias(a[1], u), bias(a[2], u)};
}
template <class T>
struct Geometry {
    using J = Jet2<T>;
    std::array<J, N> coordinates;
    std::array<V3<J>, 4> deltaArm, deltaOffset;
    M3<J> R, increment;
    std::array<M3<J>, 4> Ri;
    V3<J> S, O, G, Q;
    std::array<V3<J>, 4> W, U, A, axle;
    std::array<J, 4> l, c;
    std::array<V3<First<T>>, N> bodyB;
    std::array<std::array<V3<First<T>>, N>, 4> carrierB;
};
template <class T>
void geometry(const FullDefinition& d, const std::array<T, N>& x, const FullInputs& in, Geometry<T>& k) {
    using J = Jet2<T>;
    const auto reference = prototype::mechanicalReference(*d.contact);
    const auto& g = reference.geometry;
    const auto& m = reference.mass;
    auto& y = k.coordinates;
    for (std::size_t i = 0; i < N; ++i)
        y[i] = J::seed(x[i], i);
    k.increment = composeIncrement(composeIncrement(rotationIncrement(y[2], 2), rotationIncrement(y[5], 1)), rotationIncrement(y[4], 0));
    k.R = k.increment;
    for (std::size_t j = 0; j < 3; ++j)
        k.R[4 * j] = k.R[4 * j] + J(1);
    V3<J> b3{k.R[2], k.R[5], k.R[8]};
    k.S = {J(g.sprungCgM[0]) + y[0] - J(g.totalCgM[0]), J(g.sprungCgM[1]) + y[1] - J(g.totalCgM[1]), y[3]};
    auto& da = k.deltaArm;
    auto& dd = k.deltaOffset;
    for (std::size_t i = 0; i < 4; ++i) {
        auto riInc = composeIncrement(k.increment, rotationIncrement(y[14 + i], 2));
        k.Ri[i] = riInc;
        for (std::size_t j = 0; j < 3; ++j)
            k.Ri[i][4 * j] = k.Ri[i][4 * j] + J(1);
        k.Ri[i] = mm(k.Ri[i], castM<J>(g.carrierToBody[i]));
        auto a = sub(g.wheelCenterM[i], g.sprungCgM), off = sub(g.unsprungCgM[i], g.wheelCenterM[i]);
        da[i] = mv(k.increment, castV<J>(a));
        dd[i] = mv(riInc, castV<J>(off));
        k.l[i] = (y[6 + i] - J(g.unsprungCgM[i][2]) - (y[3] - J(g.sprungCgM[2])) - da[i][2] - dd[i][2]) / b3[2];
        auto deltaD = add(add(da[i], mul(b3, k.l[i])), dd[i]);
        for (std::size_t j = 0; j < 2; ++j)
            k.S[j] = k.S[j] - J(m.unsprungKg[i] / m.totalMassKg) * deltaD[j];
    }
    auto ds = sub(k.S, castV<J>(g.sprungCgM));
    k.O = sub(ds, mv(k.increment, castV<J>(g.sprungCgM)));
    k.G = {y[0], y[1], J(m.sprungKg) * y[3]};
    for (std::size_t i = 0; i < 4; ++i) {
        k.W[i] = add(castV<J>(g.wheelCenterM[i]), add(ds, add(da[i], mul(b3, k.l[i]))));
        k.U[i] = add(castV<J>(g.unsprungCgM[i]), add(sub(k.W[i], castV<J>(g.wheelCenterM[i])), dd[i]));
        k.U[i][2] = y[6 + i];
        k.c[i] = J(in.road[i].value) - (k.W[i][2] - J(g.wheelCenterM[i][2]));
        k.A[i] = add(k.W[i], mul(b3, J(*d.wheels[i].installationLengthM.value) - k.l[i]));
        k.axle[i] = {k.Ri[i][1], k.Ri[i][4], k.Ri[i][7]};
        k.G[2] = k.G[2] + J(m.unsprungKg[i]) * y[6 + i];
    }
    k.G[2] = k.G[2] / J(m.totalMassKg);
    if (*d.program->aero.mode == AeroMode::PrescribedBodyFixedWrench)
        k.Q = add(k.O, mv(k.R, castV<J>(*d.program->aero.pointB.value)));
    k.bodyB[2][2] = First<T>(1);
    k.bodyB[4] = {first(cs(y[2]) * cs(y[5])), first(sn(y[2]) * cs(y[5])), first(-sn(y[5]))};
    k.bodyB[5] = {first(-sn(y[2])), first(cs(y[2])), First<T>(0)};
    for (std::size_t a = 0; a < N; ++a) {
        if constexpr (std::is_same_v<T, double>) {
            for (std::size_t j = 0; j < 3; ++j) {
                const std::size_t row = (j + 2) % 3, col = (j + 1) % 3;
                double vee = 0;
                for (std::size_t b = 0; b < 3; ++b)
                    vee += .5 * (k.R[row * 3 + b].g[a] * k.R[col * 3 + b].value - k.R[col * 3 + b].g[a] * k.R[row * 3 + b].value);
                if (std::abs(vee - k.bodyB[a][j].value) > 1e-10)
                    fail(ErrorCode::DerivativeFailure, "body.angularJacobian", "Euler/vee mismatch");
            }
        }
        for (std::size_t i = 0; i < 4; ++i) {
            k.carrierB[i][a] = k.bodyB[a];
            if (a == 14 + i)
                for (std::size_t j = 0; j < 3; ++j)
                    k.carrierB[i][a][j] = k.carrierB[i][a][j] + first(b3[j]);
        }
    }
}
template <class T>
std::unique_ptr<Geometry<T>> geometry(const FullDefinition& d, const std::array<T, N>& x, const FullInputs& in) {
    auto owned = std::make_unique<Geometry<T>>();
    geometry(d, x, in, *owned);
    return owned;
}
template <class T>
struct Mechanics {
    Geometry<T> k;
    std::array<First<T>, N * N> M;
    std::array<T, N> C{}, Q{};
    First<T> potential;
    T K{}, gravity{}, spring{}, radial{};
    M3<First<T>> rotationScratch, sprungInertiaScratch, unsprungInertiaScratch;
    std::array<V3<First<T>>, N> sprungJacobian, sprungInertiaJacobian, unsprungJacobian, unsprungInertiaJacobian;
};
template <class T>
std::unique_ptr<Mechanics<T>> mechanics(const FullDefinition& d, const Preload& pre,
                                        const std::array<T, N>& x, const std::array<T, N>& u, const FullInputs& in) {
    using F = First<T>;
    auto owned = std::make_unique<Mechanics<T>>();
    auto& z = *owned;
    geometry(d, x, in, z.k);
    const auto reference = prototype::mechanicalReference(*d.contact);
    const auto& g = reference.geometry;
    const auto& m = reference.mass;
    auto& k = z.k;
    auto& r = z.rotationScratch;
    for (std::size_t j = 0; j < 9; ++j)
        r[j] = first(k.R[j]);
    auto& is = z.sprungInertiaScratch;
    is = mm(mm(r, castM<F>(m.sprungInertiaAtCgKgM2)), transpose(r));
    auto& js = z.sprungJacobian;
    auto& isB = z.sprungInertiaJacobian;
    for (std::size_t a = 0; a < N; ++a) {
        for (std::size_t j = 0; j < 3; ++j)
            js[a][j] = derivative(k.S[j], a);
        isB[a] = mv(is, k.bodyB[a]);
    }
    auto product = [](const V3<F>& a, const V3<F>& b) {if constexpr(!std::is_same_v<T,double>){F r;for(std::size_t j=0;j<3;++j)r.value=r.value+a[j].value*b[j].value;return r;}else return dot(a,b); };
    for (std::size_t a = 0; a < N; ++a)
        for (std::size_t b = a; b < N; ++b) {
            F v;
            if constexpr (!std::is_same_v<T, double>)
                v.value = T(m.sprungKg) * product(js[a], js[b]).value + product(k.bodyB[a], isB[b]).value;
            else
                v = F(m.sprungKg) * product(js[a], js[b]) + product(k.bodyB[a], isB[b]);
            z.M[a * N + b] = v;
        }
    for (std::size_t i = 0; i < 4; ++i) {
        for (std::size_t j = 0; j < 9; ++j)
            r[j] = first(k.Ri[i][j]);
        auto& iu = z.unsprungInertiaScratch;
        iu = mm(mm(r, castM<F>(m.lockedInertiaAtUnsprungCgKgM2[i])), transpose(r));
        auto& ju = z.unsprungJacobian;
        auto& iuB = z.unsprungInertiaJacobian;
        V3<F> axle;
        for (std::size_t j = 0; j < 3; ++j)
            axle[j] = first(k.axle[i][j]);
        for (std::size_t a = 0; a < N; ++a) {
            for (std::size_t j = 0; j < 3; ++j)
                ju[a][j] = derivative(k.U[i][j], a);
            iuB[a] = mv(iu, k.carrierB[i][a]);
        }
        for (std::size_t a = 0; a < N; ++a)
            for (std::size_t b = a; b < N; ++b) {
                F v;
                if constexpr (!std::is_same_v<T, double>)
                    v.value = T(m.unsprungKg[i]) * product(ju[a], ju[b]).value + product(k.carrierB[i][a], iuB[b]).value;
                else
                    v = F(m.unsprungKg[i]) * product(ju[a], ju[b]) + product(k.carrierB[i][a], iuB[b]);
                if (b == 10 + i)
                    v = v + F(m.spinInertiaKgM2[i]) * product(k.carrierB[i][a], axle);
                if (a == 10 + i)
                    v = v + F(m.spinInertiaKgM2[i]) * product(k.carrierB[i][b], axle);
                if (a == 10 + i && b == 10 + i)
                    v = v + F(m.spinInertiaKgM2[i]);
                z.M[a * N + b] = z.M[a * N + b] + v;
            }
    }
    for (std::size_t a = 0; a < N; ++a)
        for (std::size_t b = 0; b < a; ++b)
            z.M[a * N + b] = z.M[b * N + a];
    for (std::size_t a = 0; a < N; ++a)
        for (std::size_t b = 0; b < N; ++b) {
            z.K = z.K + T(.5) * u[a] * z.M[a * N + b].value * u[b];
            if constexpr (std::is_same_v<T, double>) {
                if (u[b] != 0)
                    for (std::size_t c = 0; c < N; ++c)
                        if (u[c] != 0)
                            z.C[a] = z.C[a] + T(.5) * (z.M[a * N + c].g[b] + z.M[a * N + b].g[c] - z.M[b * N + c].g[a]) * u[b] * u[c];
            }
        }
    std::array<T, N> contracted{};
    auto omegaOf = [&](const auto& B) {V3<T> r{};for(std::size_t a=0;a<N;++a)for(std::size_t j=0;j<3;++j)r[j]=r[j]+B[a][j].value*u[a];return r; };
    auto angularBiasOf = [&](const auto& B) {V3<T> r{};for(std::size_t a=0;a<N;++a)if(!zero(u[a]))for(std::size_t b=0;b<N;++b)if(!zero(u[b]))for(std::size_t j=0;j<3;++j)r[j]=r[j]+B[a][j].g[b]*u[a]*u[b];return r; };
    auto rotationValue = [](const auto& rot) {M3<T> r;for(std::size_t j=0;j<9;++j)r[j]=rot[j].value;return r; };
    auto rot = rotationValue(k.R);
    auto inertia = mm(mm(rot, castM<T>(m.sprungInertiaAtCgKgM2)), transpose(rot));
    auto omega = omegaOf(k.bodyB);
    auto gyro = add(mv(inertia, angularBiasOf(k.bodyB)), cross(omega, mv(inertia, omega)));
    auto linearBias = biases(k.S, u);
    for (std::size_t a = 0; a < N; ++a)
        for (std::size_t j = 0; j < 3; ++j)
            contracted[a] = contracted[a] + T(m.sprungKg) * k.S[j].g[a] * linearBias[j] + k.bodyB[a][j].value * gyro[j];
    for (std::size_t i = 0; i < 4; ++i) {
        rot = rotationValue(k.Ri[i]);
        inertia = mm(mm(rot, castM<T>(m.lockedInertiaAtUnsprungCgKgM2[i])), transpose(rot));
        omega = omegaOf(k.carrierB[i]);
        auto axis = values(k.axle[i]);
        auto biasOmega = angularBiasOf(k.carrierB[i]);
        gyro = add(add(mv(inertia, biasOmega), cross(omega, mv(inertia, omega))), mul(cross(omega, axis), T(m.spinInertiaKgM2[i]) * u[10 + i]));
        linearBias = biases(k.U[i], u);
        for (std::size_t a = 0; a < N; ++a)
            for (std::size_t j = 0; j < 3; ++j)
                contracted[a] = contracted[a] + T(m.unsprungKg[i]) * k.U[i][j].g[a] * linearBias[j] + k.carrierB[i][a][j].value * gyro[j];
        contracted[10 + i] = contracted[10 + i] + T(m.spinInertiaKgM2[i]) * dot(axis, biasOmega);
    }
    if constexpr (!std::is_same_v<T, double>)
        z.C = contracted;
    else
        for (std::size_t a = 0; a < N; ++a)
            if (std::abs(z.C[a] - contracted[a]) > 1e-10 * std::max({1., std::abs(z.C[a]), std::abs(contracted[a])}))
                fail(ErrorCode::DerivativeFailure, "christoffel.contraction", "mass-gradient/kinematic contraction mismatch");
    z.gravity = T(*d.gravityMps2.value) * (T(m.sprungKg) * x[3]);
    z.potential.value = T(pre.EstaticJ);
    for (std::size_t i = 0; i < 4; ++i) {
        const double ks = *d.wheels[i].springRateNpm.value, kt = *d.wheels[i].radialRateNpm.value;
        z.gravity = z.gravity + T(*d.gravityMps2.value * m.unsprungKg[i]) * x[6 + i];
        T linL{}, linC{};
        for (std::size_t a = 0; a < N; ++a) {
            double ref = 0;
            if (a == 3)
                ref = g.sprungCgM[2];
            if (a >= 6 && a < 10)
                ref = g.unsprungCgM[a - 6][2];
            T rr = x[a] - T(ref);
            linL = linL + T(pre.referenceLGradient[i][a]) * rr;
            linC = linC + T(pre.referenceCGradient[i][a]) * rr;
        }
        z.potential.value = z.potential.value + T(pre.springForceN[i]) * (k.l[i].value - linL) + T(pre.normalLoadN[i]) * (k.c[i].value - linC) + T(.5 * ks) * k.l[i].value * k.l[i].value + T(.5 * kt) * k.c[i].value * k.c[i].value;
        for (std::size_t a = 0; a < N; ++a)
            z.potential.g[a] = z.potential.g[a] + T(pre.springForceN[i]) * (k.l[i].g[a] - T(pre.referenceLGradient[i][a])) + T(pre.normalLoadN[i]) * (k.c[i].g[a] - T(pre.referenceCGradient[i][a])) + T(ks) * k.l[i].value * k.l[i].g[a] + T(kt) * k.c[i].value * k.c[i].g[a];
        T es = T(pre.springCompressionM[i]) + k.l[i].value, dt = T(pre.radialCompressionM[i]) + k.c[i].value;
        z.spring = z.spring + T(.5 * ks) * es * es;
        z.radial = z.radial + T(.5 * kt) * dt * dt;
    }
    return owned;
}
std::array<double, 6> hermiteCoefficients(const HermiteSegment& s) {
    double h = s.endS - s.startS;
    std::array<double, 6> c{s.left.value, h * s.left.first, h * h * s.left.second / 2, 0, 0, 0};
    double r0 = s.right.value - c[0] - c[1] - c[2], r1 = h * s.right.first - c[1] - 2 * c[2], r2 = h * h * s.right.second - 2 * c[2];
    c[3] = 10 * r0 - 4 * r1 + r2 / 2;
    c[4] = -15 * r0 + 7 * r1 - r2;
    c[5] = 6 * r0 - 3 * r1 + r2 / 2;
    return c;
}
TimeJet sampleFunction(const TimeFunction& f, double t) {
    switch (*f.kind) {
    case FunctionKind::Constant:
        return {*f.constant, 0, 0};
    case FunctionKind::SinePowerPulse: {
        double tau = (t - *f.startS) / *f.durationS;
        if (tau < 0 || tau > 1)
            return {};
        double w = pi / *f.durationS, a = *f.amplitude, s = std::sin(pi * tau), c = std::cos(pi * tau);
        if (*f.power == 2)
            return {a * s * s, 2 * a * w * s * c, 2 * a * w * w * (c * c - s * s)};
        return {a * s * s * s * s, 4 * a * w * s * s * s * c, 4 * a * w * w * (3 * s * s * c * c - s * s * s * s)};
    }
    case FunctionKind::QuinticHermiteSegments: {
        const HermiteSegment* seg = &f.segments.back();
        for (const auto& s : f.segments)
            if (t <= s.endS) {
                seg = &s;
                break;
            }
        auto c = hermiteCoefficients(*seg);
        double h = seg->endS - seg->startS, tau = (t - seg->startS) / h;
        TimeJet r;
        double pow = 1;
        for (std::size_t i = 0; i < 6; ++i) {
            r.value += c[i] * pow;
            if (i >= 1)
                r.first += static_cast<double>(i) * c[i] * std::pow(tau, static_cast<int>(i) - 1) / h;
            if (i >= 2)
                r.second += static_cast<double>(i * (i - 1)) * c[i] * std::pow(tau, static_cast<int>(i) - 2) / (h * h);
            pow *= tau;
        }
        return r;
    }
    }
    fail(ErrorCode::InvalidProgram, "function.kind", "unknown enum");
}
template <class F>
void programFunctions(const FullProgram& p, F f) {
    for (std::size_t i = 0; i < 4; ++i) {
        auto s = "wheels[" + std::to_string(i) + "].";
        const auto& w = p.wheels[i];
        f(s + "steerRad", w.steerRad, "rad", true, 0);
        f(s + "driveTorqueNm", w.driveTorqueNm, "N*m", false, 1);
        f(s + "brakeMagnitudeNm", w.brakeMagnitudeNm, "N*m", false, 2);
        f(s + "roadHeightM", w.roadHeightM, "m", false, 3);
        for (std::size_t j = 0; j < 2; ++j)
            f(s + "roadTangentVelocityWorldMps[" + std::to_string(j) + "]", w.roadTangentVelocityWorldMps[j], "m/s", false, 4);
    }
    if (p.aero.mode && *p.aero.mode == AeroMode::PrescribedBodyFixedWrench)
        for (std::size_t j = 0; j < 3; ++j) {
            f("aero.forceB[" + std::to_string(j) + "]", p.aero.forceB[j], "N", false, 5);
            f("aero.momentAtPointBNm[" + std::to_string(j) + "]", p.aero.momentAtPointBNm[j], "N*m", false, 6);
        }
}
FullInputs sampleProgram(const FullDefinition& d, double t) {
    FullInputs r;
    const auto& p = *d.program;
    for (std::size_t i = 0; i < 4; ++i) {
        const auto& w = p.wheels[i];
        r.steer[i] = sampleFunction(w.steerRad, t);
        r.drive[i] = sampleFunction(w.driveTorqueNm, t);
        r.brake[i] = sampleFunction(w.brakeMagnitudeNm, t);
        r.road[i] = sampleFunction(w.roadHeightM, t);
        for (std::size_t j = 0; j < 2; ++j)
            r.roadTangentVelocityWorldMps[i][j] = sampleFunction(w.roadTangentVelocityWorldMps[j], t).value;
    }
    if (*p.aero.mode == AeroMode::PrescribedBodyFixedWrench)
        for (std::size_t j = 0; j < 3; ++j) {
            r.aeroForceB[j] = sampleFunction(p.aero.forceB[j], t).value;
            r.aeroMomentBNm[j] = sampleFunction(p.aero.momentAtPointBNm[j], t).value;
        }
    return r;
}
double nextBoundary(const FullProgram& p, double t, double target) {
    double r = target;
    programFunctions(p, [&](const std::string&, const TimeFunction& f, const char*, bool, int) {
        if (*f.kind == FunctionKind::SinePowerPulse)
            for (double x : {*f.startS, *f.startS + *f.durationS})
                if (x > t)
                    r = std::min(r, x);
        if (*f.kind == FunctionKind::QuinticHermiteSegments)
            for (const auto& s : f.segments)
                if (s.endS > t)
                    r = std::min(r, s.endS);
    });
    return r;
}
double inputRate(const FullProgram& p) {
    double r = 0;
    programFunctions(p, [&](const std::string&, const TimeFunction& f, const char*, bool, int) {if(*f.kind==FunctionKind::SinePowerPulse)r=std::max(r,*f.power*pi/ *f.durationS);if(*f.kind==FunctionKind::QuinticHermiteSegments)for(const auto& s:f.segments)r=std::max(r,5/(s.endS-s.startS)); });
    return r;
}
template <class F>
void domainFields(const FullDomain& d, F f) {
    f("timeS", d.timeS);
    for (std::size_t i = 0; i < 14; ++i) {
        f("q[" + std::to_string(i) + "]", d.q[i]);
        f("v[" + std::to_string(i) + "]", d.v[i]);
    }
    for (std::size_t i = 0; i < 4; ++i) {
        std::string p = "wheels[" + std::to_string(i) + "].";
        f(p + "lM", d.lM[i]);
        f(p + "ldotMps", d.ldotMps[i]);
        f(p + "springCompressionM", d.springCompressionM[i]);
        f(p + "radialCompressionM", d.radialCompressionM[i]);
        f(p + "currentRadiusM", d.currentRadiusM[i]);
        f(p + "normalLoadN", d.normalLoadN[i]);
        f(p + "spinRelativeRadS", d.spinRelativeRadS[i]);
    }
#define DF(n) f(#n, d.n)
    DF(steerRad);
    DF(steerRateRadS);
    DF(steerAccelerationRadS2);
    DF(roadHeightM);
    DF(roadRateMps);
    DF(roadTangentVelocityMps);
    DF(driveTorqueNm);
    DF(brakeMagnitudeNm);
    DF(aeroForceComponentN);
    DF(aeroMomentComponentNm);
#undef DF
}
template <class F>
void solverFields(const FullDP54Settings& d, F f) {
#define SF(n) f(#n, d.n)
    SF(relativeTolerance);
    SF(positionAbsoluteToleranceM);
    SF(angleAbsoluteToleranceRad);
    SF(linearVelocityAbsoluteToleranceMps);
    SF(angularVelocityAbsoluteToleranceRadS);
    SF(workAbsoluteToleranceJ);
    SF(initialInternalStepS);
    SF(maxInternalStepS);
    SF(safetyFactor);
    SF(minimumFactor);
    SF(maximumFactor);
    SF(rateTimeScaleS);
    SF(rateCoordinateScaleM);
    SF(rateCoordinateScaleRad);
    SF(rateLinearVelocityScaleMps);
    SF(rateAngularVelocityScaleRadS);
    SF(eventSpinToleranceRadS);
    SF(eventTimeToleranceS);
    SF(maxTrials);
    SF(maxConsecutiveRejected);
    SF(resolutionDivisor);
    SF(eventMaxIterations);
    SF(scratchLimitBytes);
    SF(trialLimitBytes);
#undef SF
}
bool lengthCoordinate(std::size_t i) {
    return i == 0 || i == 1 || i == 3 || (i >= 6 && i < 10);
}
std::array<double, N> referenceCoordinates(const FullDefinition& d) {
    std::array<double, N> x{};
    const auto reference = prototype::mechanicalReference(*d.contact);
    const auto& g = reference.geometry;
    x[0] = g.totalCgM[0];
    x[1] = g.totalCgM[1];
    x[3] = g.sprungCgM[2];
    for (std::size_t i = 0; i < 4; ++i)
        x[6 + i] = g.unsprungCgM[i][2];
    return x;
}
template <std::size_t K>
std::array<double, K> eigenvalues(std::array<double, K * K> a, const ErrorContext& ctx) {
    const auto original = a;
    std::array<double, K * K> v{};
    for (std::size_t i = 0; i < K; ++i)
        v[i * K + i] = 1;
    bool converged = false;
    for (unsigned sweep = 0; sweep < 32; ++sweep) {
        double off = 0;
        for (std::size_t p = 0; p < K; ++p)
            for (std::size_t q = p + 1; q < K; ++q)
                off = std::max(off, std::abs(a[p * K + q]));
        if (off <= 1e-14) {
            converged = true;
            break;
        }
        for (std::size_t p = 0; p < K; ++p)
            for (std::size_t q = p + 1; q < K; ++q) {
                double apq = a[p * K + q];
                if (apq == 0)
                    continue;
                double delta = (a[q * K + q] - a[p * K + p]) / 2;
                double t = apq / (delta + std::copysign(std::hypot(delta, apq), delta)), c = 1 / std::hypot(1., t), s = t * c;
                a[p * K + p] -= t * apq;
                a[q * K + q] += t * apq;
                a[p * K + q] = a[q * K + p] = 0;
                for (std::size_t j = 0; j < K; ++j) {
                    if (j != p && j != q) {
                        double x = a[j * K + p], y = a[j * K + q];
                        a[j * K + p] = a[p * K + j] = c * x - s * y;
                        a[j * K + q] = a[q * K + j] = s * x + c * y;
                    }
                    double x = v[j * K + p], y = v[j * K + q];
                    v[j * K + p] = c * x - s * y;
                    v[j * K + q] = s * x + c * y;
                }
            }
    }
    if (!converged) {
        double off = 0;
        for (std::size_t i = 0; i < K; ++i)
            for (std::size_t j = i + 1; j < K; ++j)
                off = std::max(off, std::abs(a[i * K + j]));
        converged = off <= 1e-14;
    }
    if (!converged)
        fail(ErrorCode::SpectrumNotConverged, "mass.spectrum", "32 sweeps exhausted", ctx);
    std::array<double, K> e;
    for (std::size_t i = 0; i < K; ++i)
        e[i] = a[i * K + i];
    for (std::size_t i = 0; i < K; ++i)
        for (std::size_t j = 0; j < K; ++j) {
            double ortho = 0, rebuild = 0;
            for (std::size_t k = 0; k < K; ++k) {
                ortho += v[k * K + i] * v[k * K + j];
                rebuild += v[i * K + k] * e[k] * v[j * K + k];
            }
            if (std::abs(ortho - (i == j ? 1. : 0.)) > 1e-10 || std::abs(rebuild - original[i * K + j]) > 1e-10 * std::max(1., std::abs(original[i * K + j])))
                fail(ErrorCode::MassMatrixInvalid, "mass.spectrum", "reconstruction/orthogonality", ctx);
        }
    return e;
}
struct Factor {
    Matrix14 A{}, L{};
    std::array<double, 14> D{};
    double condition{};
    Factor(const Matrix18& m, const ErrorContext& ctx) {
        for (std::size_t i = 0; i < 14; ++i) {
            if (!(m[i * N + i] > 0) || !std::isfinite(m[i * N + i]))
                fail(ErrorCode::MassMatrixInvalid, "mass.diagonal", "not positive finite", ctx);
            D[i] = 1 / std::sqrt(m[i * N + i]);
        }
        for (std::size_t i = 0; i < 14; ++i)
            for (std::size_t j = 0; j < 14; ++j)
                A[i * 14 + j] = D[i] * m[i * N + j] * D[j];
        auto e = eigenvalues<14>(A, ctx);
        auto [lo, hi] = std::minmax_element(e.begin(), e.end());
        condition = *hi / *lo;
        if (!(*lo > 0) || !std::isfinite(condition) || condition > 1e8)
            fail(ErrorCode::MassMatrixInvalid, "mass.condition", "SPD/condition", ctx);
        for (std::size_t i = 0; i < 14; ++i)
            for (std::size_t j = 0; j <= i; ++j) {
                double x = A[i * 14 + j];
                for (std::size_t k = 0; k < j; ++k)
                    x -= L[i * 14 + k] * L[j * 14 + k];
                if (i == j) {
                    if (!(x > 0))
                        fail(ErrorCode::MassMatrixInvalid, "mass.cholesky", "nonpositive pivot", ctx);
                    L[i * 14 + j] = std::sqrt(x);
                } else
                    L[i * 14 + j] = x / L[j * 14 + j];
            }
    }
    std::array<double, 14> solve(const std::array<double, 14>& b, const ErrorContext& ctx, double* residual = nullptr) const {
        std::array<double, 14> z{}, y{}, r{};
        for (std::size_t i = 0; i < 14; ++i) {
            double x = D[i] * b[i];
            for (std::size_t j = 0; j < i; ++j)
                x -= L[i * 14 + j] * y[j];
            y[i] = x / L[i * 14 + i];
        }
        for (std::size_t ii = 14; ii-- > 0;) {
            double x = y[ii];
            for (std::size_t j = ii + 1; j < 14; ++j)
                x -= L[j * 14 + ii] * z[j];
            z[ii] = x / L[ii * 14 + ii];
            r[ii] = D[ii] * z[ii];
        }
        double rn = 0, an = 0, zn = 0, bn = 0;
        for (std::size_t i = 0; i < 14; ++i) {
            double x = -D[i] * b[i], row = 0;
            for (std::size_t j = 0; j < 14; ++j) {
                x += A[i * 14 + j] * z[j];
                row += std::abs(A[i * 14 + j]);
            }
            rn = std::max(rn, std::abs(x));
            an = std::max(an, row);
            zn = std::max(zn, std::abs(z[i]));
            bn = std::max(bn, std::abs(D[i] * b[i]));
            finite(r[i], "acceleration", ctx);
        }
        double rel = rn / std::max(1., an * zn + bn);
        if (residual)
            *residual = rel;
        if (rel > 1e-10)
            fail(ErrorCode::SolveResidual, "mass.solve", "backward residual", ctx);
        return r;
    }
};
const wheel_contact::ContactDefinition& contactDefinition(const FullDefinition& d) {
    if (d.schema != configSchema && d.schema != prototype::dynamicsSchema)
        fail(ErrorCode::UnknownContract, "schema", "unsupported");
    const auto& o = d.ownership;
    if (o.normal != "state_radial" || o.contact != "wheel_center_carrier_spin_projection" || o.guide != "eliminated_audit_only" || o.planarLocks != "absent" || o.oldTransfer != "disabled")
        fail(ErrorCode::OwnershipViolation, "ownership", "duplicate/missing producer");
    if (!d.contact)
        fail(ErrorCode::MissingParameter, "contact", "missing");
    const auto& contact = *d.contact;
    if ((d.schema == prototype::dynamicsSchema) != contact.assembly.has_value())
        fail(ErrorCode::ConfigurationMismatch, "schema", "general geometry requires prototype mechanical contract");
    return contact;
}
void referenceCompatibility(const FullDefinition&, const wheel_contact::FourWheelContact&, const Preload&);
} // namespace

SevenVerticalVehicle::SevenVerticalVehicle(FullDefinition d) try
    : definition_(std::move(d)), contact_(contactDefinition(definition_)) {
    auto& def = definition_;
    const auto reference = prototype::mechanicalReference(*def.contact);
    const auto& id = def.contact->geometryIdentity();
    need(def.configurationId, "configurationId");
    const bool general = def.contact->assembly.has_value();
    if (def.kinematicsContract != (general ? prototype::dynamicsKinematics : kinematicsContract) || def.massContract != (general ? prototype::dynamicsMass : massContract) || def.suspensionContract != suspensionContract || def.rotorContract != rotorContract || def.otherMechanicalLosses != "explicitly-disabled-1")
        fail(ErrorCode::UnknownContract, "contracts", "unsupported mechanics");
    const auto& dom = given(def.domain, "domain", ErrorCode::MissingDomain);
    need(dom.version, "domain.version");
    Encoding e;
    e.text("configurationId", def.configurationId);
    e.text("contact", contact_.canonicalBytes());
    for (const auto& [p, s] : std::initializer_list<std::pair<const char*, const SourceRecord&>>{{"kinematics", def.kinematicsSource}, {"mass", def.massSource}, {"suspension", def.suspensionSource}, {"rotor", def.rotorSource}}) {
        sourceCheck(s, p, id, "1", dom.version, "B", "quantity_definition");
        e.source(p, s);
    }
    e.text("kinematicsContract", def.kinematicsContract);
    e.text("massContract", def.massContract);
    e.text("suspensionContract", def.suspensionContract);
    e.text("rotorContract", def.rotorContract);
    e.text("otherMechanicalLosses", def.otherMechanicalLosses);
    e.text("ownership.normal", def.ownership.normal);
    e.text("ownership.contact", def.ownership.contact);
    e.text("ownership.guide", def.ownership.guide);
    e.text("ownership.planarLocks", def.ownership.planarLocks);
    e.text("ownership.oldTransfer", def.ownership.oldTransfer);
    auto parameter = [&](const std::string& p, const Parameter<double>& x, const std::string& unit, const std::string& frame = "B") {
        double v = given(x.value, p);
        finite(v, p);
        const auto& s = given(x.source, p + ".source", ErrorCode::MissingSource);
        sourceCheck(s, p, id, unit, dom.version, frame, "quantity_definition");
        inside(v, s.valueRangeSI[0], p);
        encodeParameter(e, p, x);
        return v;
    };
    double gravity = parameter("gravityMps2", def.gravityMps2, "m/s^2", "W");
    if (!(gravity > 0))
        fail(ErrorCode::InvalidParameter, "gravityMps2", "must be positive");
    parameter("crossPreloadN", def.crossPreloadN, "N");
    for (std::size_t i = 0; i < 4; ++i) {
        auto p = "wheels[" + std::to_string(i) + "].";
        const auto& w = def.wheels[i];
        if (given(w.wheelId, p + "wheelId") != static_cast<WheelId>(i))
            fail(ErrorCode::InvalidParameter, p + "wheelId", "order");
        e.number(p + "wheelId", static_cast<double>(i));
        for (const auto& [n, x, u] : std::initializer_list<std::tuple<const char*, const Parameter<double>&, const char*>>{{"springRateNpm", w.springRateNpm, "N/m"}, {"damperNspm", w.damperNspm, "N*s/m"}, {"radialRateNpm", w.radialRateNpm, "N/m"}, {"radialDamperNspm", w.radialDamperNspm, "N*s/m"}, {"installationLengthM", w.installationLengthM, "m"}, {"rotorMassKg", w.rotorMassKg, "kg"}, {"rotorTransverseInertiaKgM2", w.rotorTransverseInertiaKgM2, "kg*m^2"}, {"temperatureK", w.temperatureK, "K"}, {"pressurePa", w.pressurePa, "Pa"}}) {
            if (!x.value && (std::string_view(n) == "rotorMassKg" || std::string_view(n) == "rotorTransverseInertiaKgM2"))
                fail(ErrorCode::MissingRotorPartition, p + n, "missing");
            double v = parameter(p + n, x, u);
            bool damp = std::string_view(n) == "damperNspm" || std::string_view(n) == "radialDamperNspm";
            if (v < 0 || (!damp && v == 0))
                fail(ErrorCode::InvalidParameter, p + n, "not positive/nonnegative");
        }
    }
    sourceCheck(dom.source, "domain.source", id, "1", dom.version, "B/W", "quantity_definition");
    e.text("domain.version", dom.version);
    e.source("domain.source", dom.source);
    domainFields(dom, [&](const std::string& p, const std::optional<Range>& r) {auto v=given(r,"domain."+p,ErrorCode::MissingDomain);rangeCheck(v,p);e.range("domain."+p,v); });
    auto subrange = [&](Range r, Range cap, const std::string& p) {if(r.lo<cap.lo||r.hi>cap.hi)fail(ErrorCode::MissingDomain,p,"domain exceeds mechanical capability"); };
    for (std::size_t i = 0; i < 14; ++i) {
        Range cap = lengthCoordinate(i) ? Range{0, 2} : Range{-10000, 10000};
        if (i < 2)
            cap = {-1000, 1000};
        if (i == 4 || i == 5)
            cap = {-.08, .08};
        subrange(*dom.q[i], cap, "domain.q");
        cap = {-200, 200};
        if (i < 2)
            cap = {-60, 60};
        if (i == 3 || (i >= 6 && i < 10))
            cap = {-2, 2};
        if (i == 4 || i == 5)
            cap = {-1, 1};
        if (i == 2)
            cap = {-1.5, 1.5};
        subrange(*dom.v[i], cap, "domain.v");
    }
    for (std::size_t i = 0; i < 4; ++i) {
        subrange(*dom.lM[i], {-.08, .08}, "domain.lM");
        subrange(*dom.ldotMps[i], {-2, 2}, "domain.ldotMps");
        subrange(*dom.springCompressionM[i], {0, .2}, "domain.springCompressionM");
        subrange(*dom.radialCompressionM[i], {0, .12 * reference.geometry.loadedRadiusM[i]}, "domain.radialCompressionM");
    }
    for (const auto& [r, cap, p] : std::initializer_list<std::tuple<Range, Range, const char*>>{{*dom.steerRad, {-.15, .15}, "steerRad"}, {*dom.steerRateRadS, {-.5, .5}, "steerRate"}, {*dom.steerAccelerationRadS2, {-2, 2}, "steerAcceleration"}, {*dom.roadHeightM, {-.03, .03}, "roadHeight"}, {*dom.roadRateMps, {-.5, .5}, "roadRate"}, {*dom.roadTangentVelocityMps, {-5, 5}, "roadVelocity"}})
        subrange(r, cap, p);
    const auto& settings = given(def.solver, "solver");
    if (settings.integratorContract != integratorContract)
        fail(ErrorCode::UnknownContract, "solver.integratorContract", "unsupported");
    sourceCheck(settings.source, "solver.source", id, "1", dom.version, "B/W", "quantity_definition");
    e.text("solver.integratorContract", settings.integratorContract);
    e.source("solver.source", settings.source);
    solverFields(settings, [&](const std::string& p, const auto& x) {auto v=given(x,"solver."+p);if(!(v>0)||!std::isfinite(static_cast<double>(v)))fail(ErrorCode::InvalidParameter,"solver."+p,"positive finite required");e.number("solver."+p,static_cast<double>(v)); });
    if (*settings.relativeTolerance > 1e-7 || *settings.positionAbsoluteToleranceM > 1e-9 || *settings.angleAbsoluteToleranceRad > 1e-10 || *settings.linearVelocityAbsoluteToleranceMps > 1e-8 || *settings.angularVelocityAbsoluteToleranceRadS > 1e-8 || *settings.workAbsoluteToleranceJ > 1e-7 || *settings.initialInternalStepS > *settings.maxInternalStepS || *settings.safetyFactor != .9 || *settings.minimumFactor != .1 || *settings.maximumFactor != 2 || *settings.maxTrials > 4096 || *settings.maxConsecutiveRejected > 20 || *settings.rateTimeScaleS != 1 || *settings.rateCoordinateScaleM != 1 || *settings.rateCoordinateScaleRad != 1 || *settings.rateLinearVelocityScaleMps != 100 || *settings.rateAngularVelocityScaleRadS != 100 || *settings.eventSpinToleranceRadS > 1e-8 || *settings.eventTimeToleranceS > 1e-10 || *settings.eventMaxIterations > 64 || *settings.scratchLimitBytes > 8388608 || *settings.trialLimitBytes > 2097152)
        fail(ErrorCode::InvalidParameter, "solver", "frozen control violated");
    if (sizeof(Mechanics<WideDual>) + sizeof(Mechanics<Dual>) * 2 + sizeof(Mechanics<double>) + sizeof(FullStage) + *settings.maxTrials * sizeof(FullAdvance::Step) > *settings.scratchLimitBytes || sizeof(FullTrial) > *settings.trialLimitBytes)
        fail(ErrorCode::ResourceFailure, "solver.scratchLimitBytes", "bounded workspace too small");
    const auto& p = given(def.program, "program");
    if (p.version != programContract)
        fail(ErrorCode::UnknownContract, "program.version", "unsupported");
    sourceCheck(p.source, "program.source", id, "1", dom.version, "B/W", "quantity_definition");
    e.text("program.version", p.version);
    e.source("program.source", p.source);
    auto time = given(p.timeS, "program.timeS", ErrorCode::MissingDomain);
    rangeCheck(time, "program.timeS");
    if (time.lo > dom.timeS->lo || time.hi < dom.timeS->hi)
        fail(ErrorCode::InvalidProgram, "program.timeS", "does not cover domain");
    e.range("program.timeS", time);
    std::vector<std::string> used;
    auto ps = [&](const std::string& path, double v, const std::string& unit, const std::string& frame = "B", const std::string& point = "quantity_definition") {
        auto it = p.quantitySources.find(path);
        if (it == p.quantitySources.end())
            fail(ErrorCode::MissingSource, "program." + path, "missing");
        sourceCheck(it->second, "program." + path, id, unit, dom.version, frame, point);
        inside(v, it->second.valueRangeSI[0], path);
        e.source("program.sources." + path, it->second);
        used.push_back(path);
        e.number("program." + path, v);
    };
    ps("timeS.lo", time.lo, "s", "W");
    ps("timeS.hi", time.hi, "s", "W");
    auto mode = given(p.aero.mode, "program.aero.mode");
    if (mode != AeroMode::Disabled && mode != AeroMode::PrescribedBodyFixedWrench)
        fail(ErrorCode::UnknownContract, "program.aero.mode", "unsupported");
    e.number("program.aero.mode", static_cast<double>(mode));
    if (mode == AeroMode::PrescribedBodyFixedWrench) {
        need(p.aero.referencePointId, "aero.referencePointId");
        if (p.aero.referencePointId == "G")
            fail(ErrorCode::InvalidProgram, "aero.referencePointId", "G is not body-fixed");
        const auto& point = given(p.aero.pointB.value, "aero.pointB");
        const auto& src = given(p.aero.pointB.source, "aero.pointB.source", ErrorCode::MissingSource);
        sourceCheck(src, "aero.pointB", id, "m", dom.version, "B", p.aero.referencePointId, 3);
        for (std::size_t j = 0; j < 3; ++j)
            inside(point[j], src.valueRangeSI[j], "aero.pointB");
        encodeParameter(e, "aero.pointB", p.aero.pointB);
        e.text("aero.referencePointId", p.aero.referencePointId);
    } else if (p.aero.pointB.value || p.aero.pointB.source || !p.aero.referencePointId.empty())
        fail(ErrorCode::InvalidProgram, "aero", "disabled port has orphan values");
    e.text("aero.wind.presence", p.aero.uniformWindWorldMps ? "present" : "absent");
    if (p.aero.uniformWindWorldMps)
        for (std::size_t j = 0; j < 3; ++j)
            ps("aero.uniformWindWorldMps[" + std::to_string(j) + "]", (*p.aero.uniformWindWorldMps)[j], "m/s", "W");
    programFunctions(p, [&](const std::string& path, const TimeFunction& f, const char* unit, bool steer, int kind) {
        auto fk = given(f.kind, "program." + path + ".kind");
        e.number("program." + path + ".kind", static_cast<double>(fk));
        Range bound = kind == 0 ? *dom.steerRad : kind == 1 ? *dom.driveTorqueNm
                                              : kind == 2   ? *dom.brakeMagnitudeNm
                                              : kind == 3   ? *dom.roadHeightM
                                              : kind == 4   ? *dom.roadTangentVelocityMps
                                              : kind == 5   ? *dom.aeroForceComponentN
                                                            : *dom.aeroMomentComponentNm;
        auto checkBounds = [&](double lo, double hi, double rate, double accel) {if(lo<bound.lo||hi>bound.hi)fail(ErrorCode::InvalidProgram,path,"whole-function Bernstein/pulse value bound");if(steer&&(rate>std::min(-dom.steerRateRadS->lo,dom.steerRateRadS->hi)||accel>std::min(-dom.steerAccelerationRadS2->lo,dom.steerAccelerationRadS2->hi)))fail(ErrorCode::MissingSteeringKinematics,path,"C2 derivative bound");if(kind==3&&rate>std::min(-dom.roadRateMps->lo,dom.roadRateMps->hi))fail(ErrorCode::UnsupportedRoad,path,"road velocity bound"); };
        auto put = [&](std::string n, double v, std::string u) {std::string frame=kind==3||kind==4?"W":"B";std::string point=(kind==5||kind==6)?p.aero.referencePointId:"quantity_definition";ps(path+"."+n,v,u,frame,point); };
        if (fk == FunctionKind::Constant) {
            if (f.amplitude || f.startS || f.durationS || f.power || !f.segments.empty())
                fail(ErrorCode::InvalidProgram, path, "orphan pulse/segments");
            double v = given(f.constant, path + ".constant");
            put("constant", v, unit);
            checkBounds(v, v, 0, 0);
        } else if (fk == FunctionKind::SinePowerPulse) {
            if (f.constant || !f.segments.empty())
                fail(ErrorCode::InvalidProgram, path, "orphan constant/segments");
            double a = given(f.amplitude, path + ".amplitude"), start = given(f.startS, path + ".startS"), h = given(f.durationS, path + ".durationS");
            unsigned power = given(f.power, path + ".power");
            if (!(h > 0) || (power != 2 && power != 4) || (steer && power != 4) || start < time.lo || start + h > time.hi)
                fail(ErrorCode::InvalidProgram, path, "pulse interval/power");
            put("amplitude", a, unit);
            put("startS", start, "s");
            put("durationS", h, "s");
            put("power", power, "1");
            checkBounds(std::min(0., a), std::max(0., a), power * pi * std::abs(a) / h, power * power * pi * pi * std::abs(a) / (h * h));
        } else if (fk == FunctionKind::QuinticHermiteSegments) {
            if (f.constant || f.amplitude || f.startS || f.durationS || f.power || f.segments.empty())
                fail(ErrorCode::InvalidProgram, path, "bad Hermite definition");
            if (f.segments.front().startS != time.lo || f.segments.back().endS != time.hi)
                fail(ErrorCode::InvalidProgram, path, "Hermite coverage");
            e.number(path + ".segments.size", static_cast<double>(f.segments.size()));
            for (std::size_t si = 0; si < f.segments.size(); ++si) {
                const auto& s = f.segments[si];
                double h = s.endS - s.startS;
                if (!(h > 0))
                    fail(ErrorCode::InvalidProgram, path, "nonpositive segment");
                if (si) {
                    const auto& prev = f.segments[si - 1];
                    if (s.startS != prev.endS || s.left.value != prev.right.value || s.left.first != prev.right.first || (steer && s.left.second != prev.right.second))
                        fail(steer ? ErrorCode::MissingSteeringKinematics : ErrorCode::InvalidProgram, path, "discontinuous jets");
                }
                std::string sp = "segments[" + std::to_string(si) + "].";
                put(sp + "startS", s.startS, "s");
                put(sp + "endS", s.endS, "s");
                for (auto [n, j] : {std::pair{"left", s.left}, std::pair{"right", s.right}}) {
                    put(sp + n + ".value", j.value, unit);
                    put(sp + n + ".first", j.first, std::string(unit) + "/s");
                    put(sp + n + ".second", j.second, std::string(unit) + "/s^2");
                }
                auto c = hermiteCoefficients(s);
                std::array<double, 6> b{};
                for (std::size_t k = 0; k < 6; ++k) {
                    double ck = 1, c5 = 1;
                    for (std::size_t j = 0; j <= k; ++j) {
                        if (j) {
                            ck *= static_cast<double>(k - j + 1) / j;
                            c5 *= static_cast<double>(6 - j) / j;
                        }
                        b[k] += c[j] * ck / c5;
                    }
                }
                double rate = 0, accel = 0;
                for (std::size_t k = 0; k < 5; ++k)
                    rate = std::max(rate, std::abs(5 * (b[k + 1] - b[k]) / h));
                for (std::size_t k = 0; k < 4; ++k)
                    accel = std::max(accel, std::abs(20 * (b[k + 2] - 2 * b[k + 1] + b[k]) / (h * h)));
                checkBounds(*std::min_element(b.begin(), b.end()), *std::max_element(b.begin(), b.end()), rate, accel);
            }
        } else
            fail(ErrorCode::InvalidProgram, path, "unknown function kind");
    });
    if (used.size() != p.quantitySources.size())
        fail(ErrorCode::InvalidSource, "program.quantitySources", "unknown/orphan source path");
    if (def.stagePorts) {
        e.text("stagePorts", def.stagePorts->canonicalBytes());
        const auto zeroFunction = [](const TimeFunction& f) { return f.kind == FunctionKind::Constant && f.constant == 0.; };
        for (const auto& port : def.stagePorts->descriptors()) {
            if (port.source.applicableIdentity != id || port.timeS.lo > dom.timeS->lo || port.timeS.hi < dom.timeS->hi)
                fail(ErrorCode::InvalidProgram, "stagePorts.domain", "identity/time coverage mismatch");
            switch (port.role) {
            case prototype::StagePortRole::WheelDrive:
                for (std::size_t i = 0; i < 4; ++i)
                    if (port.drivenWheels[i] && !zeroFunction(p.wheels[i].driveTorqueNm))
                        fail(ErrorCode::OwnershipViolation, "stagePorts.drive", "prescribed drive must be explicitly zero on provider-owned wheels");
                break;
            case prototype::StagePortRole::BodyWrench:
                if (mode != AeroMode::PrescribedBodyFixedWrench || p.aero.referencePointId != port.referencePointId || p.aero.pointB.value != port.pointB)
                    fail(ErrorCode::OwnershipViolation, "stagePorts.wrench", "body-fixed point must match declared mechanical port");
                for (std::size_t j = 0; j < 3; ++j)
                    if (!zeroFunction(p.aero.forceB[j]) || !zeroFunction(p.aero.momentAtPointBNm[j]))
                        fail(ErrorCode::OwnershipViolation, "stagePorts.wrench", "prescribed wrench must be explicitly zero");
                break;
            }
        }
    }
    const auto& mass = reference.mass;
    const auto& geo = reference.geometry;
    if (general) {
        def.contact->assembly->validateRotorPartitions();
        const auto& assembly = std::get<prototype::AssemblyDefinition>(def.contact->assembly->input());
        for (std::size_t i = 0; i < 4; ++i) {
            if (geo.contactPointM[i][2] != 0)
                fail(ErrorCode::UnsupportedRoad, "assembly.wheels.contactM", "reference road must be horizontal z=0");
            const auto& rotor = *assembly.wheels[i].rotor;
            if (*def.wheels[i].rotorMassKg.value != *rotor.massKg.value || *def.wheels[i].rotorTransverseInertiaKgM2.value != *rotor.transverseInertiaKgM2.value)
                fail(ErrorCode::UnsupportedRotor, "wheels.rotor", "assembly rotor partition mismatch", {}, static_cast<WheelId>(i));
        }
    }
    for (std::size_t i = 0; i < 4; ++i) {
        double mr = *def.wheels[i].rotorMassKg.value, jp = *def.wheels[i].rotorTransverseInertiaKgM2.value, j = mass.spinInertiaKgM2[i], mu = mass.unsprungKg[i];
        if (!(mr < mu) || 2 * jp < j)
            fail(ErrorCode::UnsupportedRotor, "wheels.rotor", "partition mass/polar", {}, static_cast<WheelId>(i));
        auto off = mv(transpose(geo.carrierToBody[i]), sub(geo.unsprungCgM[i], geo.wheelCenterM[i]));
        Tensor3 stat = mass.lockedInertiaAtUnsprungCgKgM2[i];
        double dd = dot(off, off), f = mr * mu / (mu - mr);
        for (std::size_t a = 0; a < 3; ++a)
            for (std::size_t b = 0; b < 3; ++b)
                stat[a * 3 + b] -= (a == b ? (a == 1 ? j : jp) : 0) + f * ((a == b ? dd : 0) - off[a] * off[b]);
        double scale = 1;
        for (double x : stat)
            scale = std::max(scale, std::abs(x));
        Tensor3 second{};
        double tr = (stat[0] + stat[4] + stat[8]) / 2;
        for (std::size_t a = 0; a < 3; ++a)
            for (std::size_t b = 0; b < 3; ++b) {
                second[a * 3 + b] = ((a == b ? tr : 0) - stat[a * 3 + b]) / scale;
                stat[a * 3 + b] /= scale;
            }
        for (auto mat : {stat, second}) {
            auto eig = eigenvalues<3>(mat, {});
            if (*std::min_element(eig.begin(), eig.end()) < -1e-12)
                fail(ErrorCode::UnsupportedRotor, "wheels.rotor", "nonphysical stator inertia", {}, static_cast<WheelId>(i));
        }
    }
    double length = 1;
    for (const auto& p : geo.contactPointM)
        for (const auto& q : geo.contactPointM)
            length = std::max({length, std::abs(p[0] - q[0]), std::abs(p[1] - q[1])});
    std::array<double, 16> A{};
    std::array<double, 4> b{mass.sprungKg * gravity, mass.sprungKg * gravity * geo.sprungCgM[0] / length, mass.sprungKg * gravity * geo.sprungCgM[1] / length, *def.crossPreloadN.value};
    constexpr std::array<double, 4> cr{1, -1, -1, 1};
    for (std::size_t i = 0; i < 4; ++i) {
        auto off = sub(geo.unsprungCgM[i], geo.wheelCenterM[i]);
        A[i] = 1;
        A[4 + i] = geo.contactPointM[i][0] / length;
        A[8 + i] = geo.contactPointM[i][1] / length;
        A[12 + i] = cr[i];
        b[1] += mass.unsprungKg[i] * gravity * off[0] / length;
        b[2] += mass.unsprungKg[i] * gravity * off[1] / length;
        b[3] -= cr[i] * mass.unsprungKg[i] * gravity;
    }
    const auto originalA = A;
    const auto originalB = b;
    for (std::size_t r = 0; r < 4; ++r) {
        double scale = 0;
        for (std::size_t c = 0; c < 4; ++c)
            scale = std::max(scale, std::abs(A[r * 4 + c]));
        if (scale == 0)
            fail(ErrorCode::StaticEquilibriumUnavailable, "preload", "zero row");
        for (std::size_t c = 0; c < 4; ++c)
            A[r * 4 + c] /= scale;
        b[r] /= scale;
    }
    for (std::size_t c = 0; c < 4; ++c) {
        std::size_t pivot = c;
        for (std::size_t r = c + 1; r < 4; ++r)
            if (std::abs(A[r * 4 + c]) > std::abs(A[pivot * 4 + c]))
                pivot = r;
        if (std::abs(A[pivot * 4 + c]) <= 1e-12)
            fail(ErrorCode::StaticEquilibriumUnavailable, "preload", "rank deficient");
        for (std::size_t k = 0; k < 4; ++k)
            std::swap(A[c * 4 + k], A[pivot * 4 + k]);
        std::swap(b[c], b[pivot]);
        for (std::size_t r = c + 1; r < 4; ++r) {
            double factor = A[r * 4 + c] / A[c * 4 + c];
            for (std::size_t k = c; k < 4; ++k)
                A[r * 4 + k] -= factor * A[c * 4 + k];
            b[r] -= factor * b[c];
        }
    }
    for (std::size_t i = 4; i-- > 0;) {
        double x = b[i];
        for (std::size_t j = i + 1; j < 4; ++j)
            x -= A[i * 4 + j] * preload_.springForceN[j];
        preload_.springForceN[i] = x / A[i * 4 + i];
    }
    for (std::size_t r = 0; r < 4; ++r) {
        double residual = -originalB[r];
        for (std::size_t c = 0; c < 4; ++c)
            residual += originalA[r * 4 + c] * preload_.springForceN[c];
        if (r == 1 || r == 2)
            residual *= length;
        if (std::abs(residual) > 1e-10)
            fail(ErrorCode::StaticEquilibriumUnavailable, "preload.residual", "unscaled force/moment residual");
    }
    preload_.EstaticJ = general ? mass.totalMassKg * gravity * geo.totalCgM[2] : def.contact->component->referenceGravityPotentialJ(gravity);
    for (std::size_t i = 0; i < 4; ++i) {
        double f = preload_.springForceN[i], normal = f + mass.unsprungKg[i] * gravity;
        if (!(f > 0 && normal > 0))
            fail(ErrorCode::StaticEquilibriumUnavailable, "preload", "nonpositive");
        preload_.normalLoadN[i] = normal;
        preload_.springCompressionM[i] = f / *def.wheels[i].springRateNpm.value;
        preload_.radialCompressionM[i] = normal / *def.wheels[i].radialRateNpm.value;
        preload_.EstaticJ += .5 * f * preload_.springCompressionM[i] + .5 * normal * preload_.radialCompressionM[i];
    }
    auto x = referenceCoordinates(def);
    FullInputs zero{};
    auto kg = geometry(def, x, zero);
    for (std::size_t i = 0; i < 4; ++i) {
        preload_.referenceLGradient[i] = kg->l[i].g;
        preload_.referenceCGradient[i] = kg->c[i].g;
        preload_.parentPaths.push_back(std::string(general ? "contact.assembly.wheels[" : "contact.component.wheels[") + std::to_string(i) + "]");
    }
    bytes_ = e.bytes(def.schema);
    hash_ = common::sha256(bytes_);
    referenceCompatibility(def, contact_, preload_);
} catch (const wheel_contact::WheelContactError& x) {
    throw FullError(ErrorCode::ContactFailure, x.fieldPath(), x.reason(), {}, x.wheelId(), x.code());
} catch (const component::ComponentError& x) {
    throw FullError(ErrorCode::InvalidParameter, x.fieldPath(), x.what(), {}, {}, {}, x.code());
} catch (const prototype::AssemblyError& x) {
    throw FullError(x.code() == prototype::AssemblyErrorCode::MissingRotorPartition ? ErrorCode::MissingRotorPartition : ErrorCode::UnsupportedRotor,
                    x.paths().empty() ? "assembly.rotor" : x.paths().front(), x.what());
} catch (const std::bad_alloc&) {
    throw FullError(ErrorCode::ResourceFailure, "scratch", "allocation failed");
}

namespace {
template <class T>
T phase(T b, T c, T e, T x) {
    T bx = b * x;
    return c * at(bx - e * (bx - at(bx)));
}
template <class T>
std::array<T, 2> mfDerivative(const tire::Parameters& p, T load, T kappa, T alpha, T gamma, bool otherCamberSide = false) {
    T df = (load - T(p.LFZO * p.FNOMIN)) / T(p.LFZO * p.FNOMIN), gs = sn(gamma), am = -alpha;
    T shx = (T(p.PHX1) + T(p.PHX2) * df) * T(p.LHX), svx = load * (T(p.PVX1) + T(p.PVX2) * df) * T(p.LVX * p.LMUX), kx = kappa + shx;
    T cx = T(p.PCX1 * p.LCX), dx = (T(p.PDX1) + T(p.PDX2) * df) * T(p.LMUX) * load;
    T exx = (T(p.PEX1) + T(p.PEX2) * df + T(p.PEX3) * df * df) * (T(1) - T(p.PEX4) * sign(kx)) * T(p.LEX);
    T stiff = load * (T(p.PKX1) + T(p.PKX2) * df) * ex(T(p.PKX3) * df) * T(p.LKX);
    T fx0 = dx * sn(phase(stiff / (cx * dx), cx, exx, kx)) + svx;
    T f0 = T(p.LFZO * p.FNOMIN), kyg = load * (T(p.PKY6) + T(p.PKY7) * df) * T(p.LKYG);
    T svyg = load * (T(p.PVY3) + T(p.PVY4) * df) * gs * T(p.LKYG * p.LMUY);
    T svy = load * (T(p.PVY1) + T(p.PVY2) * df) * T(p.LVY * p.LMUY) + svyg;
    T absGs = val(gs) == 0 && otherCamberSide ? -gs : absolute(gs);
    T ky = T(p.PKY1) * f0 * (T(1) - T(p.PKY3) * absGs) * sn(T(p.PKY4) * at(load / ((T(p.PKY2) + T(p.PKY5) * gs * gs) * f0))) * T(p.LKY);
    T shy = (T(p.PHY1) + T(p.PHY2) * df) * T(p.LHY) + (kyg * gs - svyg) / ky;
    T cy = T(p.PCY1 * p.LCY), dy = (T(p.PDY1) + T(p.PDY2) * df) * (T(1) - T(p.PDY3) * gs * gs) * T(p.LMUY) * load, ay = am + shy;
    T ey = (T(p.PEY1) + T(p.PEY2) * df) * (T(1) + T(p.PEY5) * gs * gs - (T(p.PEY3) + T(p.PEY4) * gs) * sign(ay)) * T(p.LEY);
    T fy0 = dy * sn(phase(ky / (cy * dy), cy, ey, ay)) + svy;
    T bx = (T(p.RBX1) + T(p.RBX3) * gs * gs) * cs(at(T(p.RBX2) * kappa)) * T(p.LXAL), cxa = T(p.RCX1), exa = T(p.REX1) + T(p.REX2) * df;
    T gx = cs(phase(bx, cxa, exa, am + T(p.RHX1))) / cs(phase(bx, cxa, exa, T(p.RHX1)));
    T mu = (T(p.PDY1) + T(p.PDY2) * df) / (T(1) + T(p.PDY3) * gs * gs) * T(p.LMUY);
    T dv = mu * load * (T(p.RVY1) + T(p.RVY2) * df + T(p.RVY3) * gs) * cs(at(T(p.RVY4) * am));
    T sv = dv * sn(T(p.RVY5) * at(T(p.RVY6) * kappa)) * T(p.LVYKA), sh = T(p.RHY1) + T(p.RHY2) * df;
    T by = (T(p.RBY1) + T(p.RBY4) * gs * gs) * cs(at(T(p.RBY2) * (am - T(p.RBY3)))) * T(p.LYKA), cyk = T(p.RCY1), eyk = T(p.REY1) + T(p.REY2) * df;
    T gy = cs(phase(by, cyk, eyk, kappa + sh)) / cs(phase(by, cyk, eyk, sh));
    return {gx * fx0, gy * fy0 + sv};
}
template <class T>
V3<T> angular(const std::array<V3<First<T>>, N>& b, const std::array<T, N>& u) {
    V3<T> r{};
    for (std::size_t a = 0; a < N; ++a)
        for (std::size_t j = 0; j < 3; ++j)
            r[j] = r[j] + b[a][j].value * u[a];
    return r;
}
template <class T>
V3<T> angularBias(const std::array<V3<First<T>>, N>& b, const std::array<T, N>& u) {
    V3<T> r{};
    for (std::size_t a = 0; a < N; ++a)
        for (std::size_t c = 0; c < N; ++c)
            for (std::size_t j = 0; j < 3; ++j)
                r[j] = r[j] + b[a][j].g[c] * u[a] * u[c];
    return r;
}
template <class T>
M3<T> matrixValues(const M3<Jet2<T>>& a) {
    M3<T> r;
    for (std::size_t j = 0; j < 9; ++j)
        r[j] = a[j].value;
    return r;
}
template <class T>
struct ForceData {
    std::array<T, N> Q{};
    std::array<T, 4> normal{}, spring{}, ldot{}, cdot{}, ell{}, omega{};
    std::array<V3<T>, 4> force{}, couple{}, moment{}, axis{}, carrier{};
    std::array<T, 10> power{};
};
double driveValue(const FullInputs& in, std::size_t i) {
    return in.stagePorts && in.stagePorts->drivenWheels[i] ? in.stagePorts->driveNm[i].value : in.drive[i].value;
}
Vector3 wrenchValue(const FullInputs& in, bool moment) {
    if (!in.stagePorts || !in.stagePorts->bodyWrench)
        return moment ? in.aeroMomentBNm : in.aeroForceB;
    Vector3 r;
    for (std::size_t j = 0; j < 3; ++j)
        r[j] = (moment ? in.stagePorts->momentBNm[j] : in.stagePorts->forceB[j]).value;
    return r;
}
template <class T>
T portScalar(const prototype::PortScalar& s, const Geometry<T>& k, const std::array<T, N>& u, const FullInputs& in) {
    T r(s.value);
    for (std::size_t j = 0; j < 14; ++j) {
        r = r + T(s.stateGradient[j]) * (k.coordinates[j].value - T(in.stagePorts->inputMechanical[j]));
        r = r + T(s.stateGradient[14 + j]) * (u[j] - T(in.stagePorts->inputMechanical[14 + j]));
    }
    return r;
}
template <class T>
ForceData<T> forces(const FullDefinition& d, const Preload& pre, const Geometry<T>& k,
                    const std::array<T, N>& u, const FullInputs& in,
                    const wheel_contact::ContactEvaluation* actual = nullptr,
                    unsigned branch = 0, const std::array<int, 4>* brakeSide = nullptr, std::optional<std::size_t> branchWheel = {}) {
    ForceData<T> f;
    auto R = matrixValues(k.R);
    for (std::size_t i = 0; i < 4; ++i) {
        const auto& w = d.wheels[i];
        T ld = velocity(k.l[i], u), cd = T(in.road[i].first) + velocity(k.c[i], u);
        f.ldot[i] = ld;
        f.cdot[i] = cd;
        f.normal[i] = T(pre.normalLoadN[i]) + T(*w.radialRateNpm.value) * k.c[i].value + T(*w.radialDamperNspm.value) * cd;
        f.spring[i] = T(pre.springForceN[i]) + T(*w.springRateNpm.value) * k.l[i].value + T(*w.damperNspm.value) * ld;
        T ell = k.W[i][2].value - T(in.road[i].value);
        f.ell[i] = ell;
        auto axis = values(k.axle[i]);
        f.axis[i] = axis;
        V3<T> n{T(0), T(0), T(1)}, heading = cross(axis, n);
        heading = mul(heading, T(1) / sq(dot(heading, heading)));
        auto left = cross(n, heading);
        T gamma = atanTwo(dot(axis, n), dot(axis, left));
        auto oc = angular(k.carrierB[i], u);
        f.carrier[i] = oc;
        T qa = dot(axis, oc), omega = u[10 + i] + qa;
        f.omega[i] = omega;
        auto vw = velocities(k.W[i], u);
        auto road = castV<T>(in.roadTangentVelocityWorldMps[i]);
        road[2] = T(in.road[i].first);
        auto rwp = mul(n, -ell);
        auto transport = add(sub(vw, road), cross(sub(oc, mul(axis, qa)), rwp));
        T vx = dot(heading, transport), vy = dot(left, transport);
        unsigned active = branchWheel && *branchWheel == i ? branch : 0;
        T den = absolute(vx);
        if (val(den) < .5 || (val(den) == .5 && (active & 1)))
            den = T(.5);
        T reff = T(d.contact->effectiveRadiusM(i));
        T kappa = (reff * omega - vx) / den, alpha = atanTwo(-vy, den);
        auto mf = mfDerivative(d.contact->wheels[i]->model->parameters, f.normal[i], kappa, alpha, gamma, (active & 2) != 0);
        for (std::size_t j = 0; j < 2; ++j) {
            if (!std::isfinite(val(mf[j])) || !std::isfinite(tangent(mf[j])))
                fail(ErrorCode::DerivativeFailure, "contact.derivative", "nonfinite MF derivative", {}, static_cast<WheelId>(i));
        }
        if (actual) {
            const auto& a = actual->wheels[i];
            for (auto [v, expected] : {std::pair{val(mf[0]), a.forceC.FxN}, std::pair{val(mf[1]), a.forceC.FyN}, std::pair{val(vx), a.vxMps}, std::pair{val(vy), a.vyMps}, std::pair{val(omega), a.omegaRadS}})
                if (std::abs(v - expected) > 1e-10 * std::max(1., std::abs(expected)))
                    fail(ErrorCode::DerivativeFailure, "contact.derivative.value", "public value mismatch", {}, static_cast<WheelId>(i));
        }
        V3<T> ft = add(mul(heading, mf[0]), mul(left, mf[1])), cp = mul(axis, (ell * cs(gamma) - reff) * mf[0]), mw = add(cross(rwp, ft), cp);
        T tau = -reff * mf[0];
        if constexpr (std::is_same_v<T, double>)
            if (actual) {
                ft = mv(R, actual->wheels[i].tangentialForceB);
                cp = mv(R, actual->wheels[i].radiusCoupleBNm);
                mw = mv(R, actual->wheels[i].momentAtWheelCenterBNm);
                tau = actual->wheels[i].tauSpinNm;
            }
        f.force[i] = ft;
        f.couple[i] = cp;
        f.moment[i] = mw;
        for (std::size_t a = 0; a < N; ++a) {
            f.Q[a] = f.Q[a] - T(*w.damperNspm.value) * ld * k.l[i].g[a] - T(*w.radialDamperNspm.value) * cd * k.c[i].g[a];
            for (std::size_t j = 0; j < 3; ++j)
                f.Q[a] = f.Q[a] + k.W[i][j].g[a] * ft[j] + k.carrierB[i][a][j].value * mw[j];
        }
        T spin = u[10 + i];
        T brake = brakeSide ? T(in.brake[i].value * (*brakeSide)[i]) : val(spin) == 0 ? T(0)
                                                                                      : T(in.brake[i].value) * sign(spin);
        T drive = in.stagePorts && in.stagePorts->drivenWheels[i] ? portScalar(in.stagePorts->driveNm[i], k, u, in) : T(in.drive[i].value);
        f.Q[10 + i] = f.Q[10 + i] + tau + drive - brake;
        f.power[0] = f.power[0] + drive * spin;
        f.power[2] = f.power[2] + dot(ft, road);
        T diss = mf[0] * (reff * omega - vx) - mf[1] * vy;
        if constexpr (std::is_same_v<T, double>)
            if (actual)
                diss = actual->wheels[i].dissipationW;
        f.power[3] = f.power[3] + diss;
        f.power[4] = f.power[4] + brake * spin;
        f.power[6] = f.power[6] + f.normal[i] * T(in.road[i].first);
        f.power[7] = f.power[7] + T(*w.damperNspm.value) * ld * ld;
        f.power[8] = f.power[8] + T(*w.radialDamperNspm.value) * cd * cd;
        f.power[9] = f.power[9] + absolute(drive * spin) + absolute(f.normal[i] * T(in.road[i].first)) + absolute(dot(ft, road));
    }
    if (*d.program->aero.mode == AeroMode::PrescribedBodyFixedWrench) {
        auto fb = castV<T>(in.aeroForceB), mb = castV<T>(in.aeroMomentBNm);
        if (in.stagePorts && in.stagePorts->bodyWrench)
            for (std::size_t j = 0; j < 3; ++j) {
                fb[j] = portScalar(in.stagePorts->forceB[j], k, u, in);
                mb[j] = portScalar(in.stagePorts->momentBNm[j], k, u, in);
            }
        auto force = mv(R, fb), moment = mv(R, mb);
        for (std::size_t a = 0; a < N; ++a)
            for (std::size_t j = 0; j < 3; ++j)
                f.Q[a] = f.Q[a] + k.Q[j].g[a] * force[j] + k.bodyB[a][j].value * moment[j];
        f.power[1] = dot(force, velocities(k.Q, u)) + dot(moment, angular(k.bodyB, u));
        f.power[9] = f.power[9] + absolute(f.power[1]);
    }
    return f;
}
wheel_contact::ContactStage contactInput(const FullDefinition& d, const Preload& pre, const Geometry<double>& k,
                                         const std::array<double, N>& u, const FullInputs& in,
                                         const std::string& contactHash, const ErrorContext& ctx) {
    wheel_contact::ContactStage s;
    s.configurationSha256 = contactHash;
    s.stageId = ctx.stageId;
    s.timeS = ctx.timeS;
    auto R = matrixValues(k.R), rt = transpose(R);
    auto omega = angular(k.bodyB, u);
    s.referenceMotion = wheel_contact::ReferenceMotion{"O", Vector3{0, 0, 0}, mv(rt, velocities(k.O, u)), Vector3{0, 0, 0}, mv(rt, omega)};
    const auto reference = prototype::mechanicalReference(*d.contact);
    const auto& g = reference.geometry;
    const auto& dom = *d.domain;
    for (std::size_t i = 0; i < 4; ++i) {
        auto wid = static_cast<WheelId>(i);
        auto& w = s.wheels[i];
        if (std::hypot(in.roadTangentVelocityWorldMps[i][0], in.roadTangentVelocityWorldMps[i][1]) > 5)
            fail(ErrorCode::UnsupportedRoad, "roadTangentVelocityWorldMps", "horizontal norm exceeds 5 m/s", ctx, wid);
        std::string p = "wheels[" + std::to_string(i) + "].";
        double l = k.l[i].value, ld = velocity(k.l[i], u), cd = in.road[i].first + velocity(k.c[i], u), es = pre.springCompressionM[i] + l, dt = pre.radialCompressionM[i] + k.c[i].value, ell = k.W[i][2].value - in.road[i].value, normal = pre.normalLoadN[i] + *d.wheels[i].radialRateNpm.value * k.c[i].value + *d.wheels[i].radialDamperNspm.value * cd;
        inside(l, *dom.lM[i], p + "lM", ErrorCode::TravelLimit, ctx, wid);
        inside(ld, *dom.ldotMps[i], p + "ldotMps", ErrorCode::TravelLimit, ctx, wid);
        inside(es, *dom.springCompressionM[i], p + "springCompressionM", ErrorCode::TravelLimit, ctx, wid);
        if (!(*d.wheels[i].installationLengthM.value - l > 0) || !(es > 0))
            fail(ErrorCode::TravelLimit, p + "installationLengthM", "nonpositive length/compression", ctx, wid);
        if (!(ell > 0) || !(dt > 0) || !(normal > 0))
            fail(ErrorCode::LiftUnsupported, p + "radialCompressionM", "nonpositive ell/dT/N", ctx, wid);
        inside(dt, *dom.radialCompressionM[i], p + "radialCompressionM", ErrorCode::TravelLimit, ctx, wid);
        inside(ell, *dom.currentRadiusM[i], p + "currentRadiusM", ErrorCode::LiftUnsupported, ctx, wid);
        inside(normal, *dom.normalLoadN[i], p + "normalLoadN", ErrorCode::ContactFailure, ctx, wid);
        inside(u[10 + i], *dom.spinRelativeRadS[i], p + "spinRelativeRadS", ErrorCode::InvalidParameter, ctx, wid);
        auto axis = values(k.axle[i]);
        auto heading = cross(axis, Vector3{0, 0, 1});
        heading = mul(heading, 1 / std::sqrt(dot(heading, heading)));
        auto wc = values(k.W[i]);
        auto pc = wc;
        pc[2] = in.road[i].value;
        auto wb = g.wheelCenterM[i];
        wb[2] += l;
        auto road = in.roadTangentVelocityWorldMps[i];
        road[2] = in.road[i].first;
        w.wheelId = wid;
        w.wheelCenterB = wb;
        w.wheelCenterRateInB = Vector3{0, 0, ld};
        w.contactPointB = mv(rt, sub(pc, values(k.O)));
        w.normalB = mv(rt, Vector3{0, 0, 1});
        w.rollingHeadingB = mv(rt, heading);
        w.axleB = mv(rt, axis);
        w.carrierAngularVelocityB = mv(rt, angular(k.carrierB[i], u));
        w.spinRelativeRadS = u[10 + i];
        w.roadVelocityAtContactB = mv(rt, road);
        w.normalLoadN = normal;
        w.tireTemperatureK = *d.wheels[i].temperatureK.value;
        w.tirePressurePa = *d.wheels[i].pressurePa.value;
    }
    return s;
}
void referenceCompatibility(const FullDefinition& d, const wheel_contact::FourWheelContact& contact, const Preload& pre) {
    auto x = referenceCoordinates(d);
    std::array<double, N> u{};
    FullInputs in{};
    auto k = geometry(d, x, in);
    ErrorContext ctx;
    ctx.stageId = "reference-static";
    ctx.timeS = d.domain->timeS->lo;
    auto s = contactInput(d, pre, *k, u, in, contact.configurationSha256(), ctx);
    auto result = contact.evaluate(s);
    for (const auto& w : result.wheels)
        if (std::abs(w.forceC.FxN) > 1e-10 || std::abs(w.forceC.FyN) > 1e-10)
            fail(ErrorCode::StaticTangentialBiasUnsupported, "contact.reference.forceC", "nonzero static MF offset", ctx, w.wheelId);
    auto m = mechanics(d, pre, x, u, in);
    for (double g : m->potential.g)
        if (std::abs(g) > 1e-10)
            fail(ErrorCode::StaticEquilibriumUnavailable, "preload.gradient", "reference potential gradient");
}
template <class T>
void liftGeometry(const Geometry<T>& a, Geometry<Dual>& r, std::optional<std::size_t> direction = {}) {
    auto jet = [&](const Jet2<T>& x) {Jet2<Dual> y;y.value={val(x.value),direction?val(x.g[*direction]):0};y.mask=x.mask;for(std::size_t i=0;i<N;++i)y.g[i]={val(x.g[i]),direction?val(x.hessian(i,*direction)):0};for(std::size_t i=0;i<x.h.size();++i)y.h[i]=val(x.h[i]);return y; };
    auto vec = [&](const auto& x, auto& y) {for(std::size_t j=0;j<x.size();++j)y[j]=jet(x[j]); };
    vec(a.coordinates, r.coordinates);
    vec(a.R, r.R);
    vec(a.increment, r.increment);
    vec(a.S, r.S);
    vec(a.O, r.O);
    vec(a.G, r.G);
    vec(a.Q, r.Q);
    for (std::size_t i = 0; i < 4; ++i) {
        vec(a.Ri[i], r.Ri[i]);
        vec(a.W[i], r.W[i]);
        vec(a.U[i], r.U[i]);
        vec(a.A[i], r.A[i]);
        vec(a.axle[i], r.axle[i]);
        r.l[i] = jet(a.l[i]);
        r.c[i] = jet(a.c[i]);
    }
    for (std::size_t a0 = 0; a0 < N; ++a0)
        for (std::size_t j = 0; j < 3; ++j) {
            r.bodyB[a0][j].value = {val(a.bodyB[a0][j].value), direction ? val(a.bodyB[a0][j].g[*direction]) : 0};
            for (std::size_t b = 0; b < N; ++b)
                r.bodyB[a0][j].g[b] = val(a.bodyB[a0][j].g[b]);
            for (std::size_t i = 0; i < 4; ++i) {
                r.carrierB[i][a0][j].value = {val(a.carrierB[i][a0][j].value), direction ? val(a.carrierB[i][a0][j].g[*direction]) : 0};
                for (std::size_t b = 0; b < N; ++b)
                    r.carrierB[i][a0][j].g[b] = val(a.carrierB[i][a0][j].g[b]);
            }
        }
}
template <class T>
PointMotion pointMotion(const std::string& id, const V3<Jet2<T>>& p, const Geometry<T>& k, const std::array<T, N>& u) {
    PointMotion r;
    r.pointId = id;
    auto rt = transpose(matrixValues(k.R));
    auto vp = velocities(p, u);
    auto biasP = biases(p, u);
    auto pb = mv(rt, sub(values(p), values(k.O)));
    auto rel = mv(rt, sub(vp, velocities(k.O, u)));
    auto wb = mv(rt, angular(k.bodyB, u));
    rel = sub(rel, cross(wb, pb));
    for (std::size_t j = 0; j < 3; ++j) {
        r.positionWorldM[j] = val(p[j].value);
        r.linearVelocityWorldMps[j] = val(vp[j]);
        r.pointBFromO_m[j] = val(pb[j]);
        r.pointRateInB_Mps[j] = val(rel[j]);
        for (std::size_t a = 0; a < N; ++a)
            r.linearJacobianWorld[j * N + a] = val(p[j].g[a]);
    }
    r.accelerationBiasWorldMps2 = Vector3{val(biasP[0]), val(biasP[1]), val(biasP[2])};
    return r;
}
template <class T>
AngularMotion angularMotion(const std::array<V3<First<T>>, N>& b, const std::array<T, N>& u) {
    AngularMotion r;
    auto w = angular(b, u), v = angularBias(b, u);
    for (std::size_t j = 0; j < 3; ++j) {
        r.velocityWorldRadS[j] = val(w[j]);
        r.accelerationBiasWorldRadS2[j] = val(v[j]);
        for (std::size_t a = 0; a < N; ++a)
            r.jacobianWorld[j * N + a] = val(b[a][j].value);
    }
    return r;
}
FullKinematics publicKinematics(const FullDefinition& d, const Geometry<double>& k, const std::array<double, N>& u, const FullInputs& in) {
    FullKinematics r;
    r.bodyToWorld = matrixValues(k.R);
    r.S = pointMotion("S", k.S, k, u);
    r.O = pointMotion("O", k.O, k, u);
    r.G = pointMotion("G", k.G, k, u);
    r.body = angularMotion(k.bodyB, u);
    for (std::size_t i = 0; i < 4; ++i) {
        auto s = std::to_string(i);
        r.carrierToWorld[i] = matrixValues(k.Ri[i]);
        r.U[i] = pointMotion("U_" + s, k.U[i], k, u);
        r.W[i] = pointMotion("W_" + s, k.W[i], k, u);
        r.springUpper[i] = pointMotion("A_spring_" + s, k.A[i], k, u);
        auto p = k.W[i];
        p[2] = Jet2<double>(in.road[i].value);
        r.P[i] = pointMotion("P_" + s, p, k, u);
        r.P[i].velocityBiasWorldMps = {0, 0, in.road[i].first};
        r.P[i].linearVelocityWorldMps[2] = in.road[i].first;
        r.P[i].accelerationBiasWorldMps2.reset();
        r.carrier[i] = angularMotion(k.carrierB[i], u);
        r.rotor[i] = r.carrier[i];
        auto axis = values(k.axle[i]);
        r.axleWorld[i] = axis;
        auto adot = cross(r.carrier[i].velocityWorldRadS, axis);
        for (std::size_t j = 0; j < 3; ++j) {
            r.rotor[i].jacobianWorld[j * N + 10 + i] += axis[j];
            r.rotor[i].velocityWorldRadS[j] += u[10 + i] * axis[j];
            r.rotor[i].accelerationBiasWorldRadS2[j] += u[10 + i] * adot[j];
        }
        r.lM[i] = k.l[i].value;
        r.ldotMps[i] = velocity(k.l[i], u);
        r.cM[i] = k.c[i].value;
        r.cdotMps[i] = in.road[i].first + velocity(k.c[i], u);
        r.currentRadiusM[i] = k.W[i][2].value - in.road[i].value;
    }
    if (*d.program->aero.mode == AeroMode::PrescribedBodyFixedWrench)
        r.Q = pointMotion(d.program->aero.referencePointId, k.Q, k, u);
    return r;
}
void fillAcceleration(FullKinematics& k, const std::array<double, N>& a) {
    auto point = [&](PointMotion& p) {if(!p.accelerationBiasWorldMps2)return;auto v=*p.accelerationBiasWorldMps2;for(std::size_t j=0;j<3;++j)for(std::size_t b=0;b<N;++b)v[j]+=p.linearJacobianWorld[j*N+b]*a[b];p.accelerationWorldMps2=v; };
    auto angularFill = [&](AngularMotion& p) {auto v=p.accelerationBiasWorldRadS2;for(std::size_t j=0;j<3;++j)for(std::size_t b=0;b<N;++b)v[j]+=p.jacobianWorld[j*N+b]*a[b];p.accelerationWorldRadS2=v; };
    point(k.S);
    point(k.O);
    point(k.G);
    if (k.Q)
        point(*k.Q);
    angularFill(k.body);
    for (std::size_t i = 0; i < 4; ++i) {
        point(k.U[i]);
        point(k.W[i]);
        point(k.P[i]);
        point(k.springUpper[i]);
        angularFill(k.carrier[i]);
        angularFill(k.rotor[i]);
    }
}
std::string anchorHash(const std::string& config, const InitialAnchor& a) {
    Encoding e;
    e.text("configuration", config);
    e.number("time0S", a.time0S);
    e.number("excitation", a.excitationScale0J);
    e.text("sources", a.initialSourcesCanonicalBytes);
    for (std::size_t i = 0; i < 14; ++i) {
        e.number("q" + std::to_string(i), a.q0[i]);
        e.number("v" + std::to_string(i), a.v0[i]);
    }
    return common::sha256(e.bytes("full-initial-anchor-1"));
}
void stateCoordinates(const FullState& s, const FullInputs& in, std::array<double, N>& x, std::array<double, N>& u) {
    for (std::size_t i = 0; i < 14; ++i) {
        x[i] = s.y[i];
        u[i] = s.y[14 + i];
    }
    for (std::size_t i = 0; i < 4; ++i) {
        x[14 + i] = in.steer[i].value;
        u[14 + i] = in.steer[i].first;
    }
}
double energyResidual(const FullState& s, double energy) {
    return energy - s.E0J - s.y[28] - s.y[29] - s.y[30] + s.y[31] + s.y[32] - s.y[33] - s.y[34] + s.y[35] + s.y[36];
}
} // namespace

void SevenVerticalVehicle::validateState(const FullState& s, const ErrorContext& ctx) const {
    if (s.configurationSha256 != hash_)
        fail(ErrorCode::ConfigurationMismatch, "state.configurationSha256", "mismatch", ctx);
    finite(s.timeS, "state.timeS", ctx);
    for (std::size_t i = 0; i < 38; ++i)
        finite(s.y[i], "state.y[" + std::to_string(i) + "]", ctx);
    if (s.initialStateSha256 != anchorHash(hash_, s.anchor))
        fail(ErrorCode::ConfigurationMismatch, "state.initialStateSha256", "anchor mismatch", ctx);
    const auto& dom = *definition_.domain;
    inside(s.timeS, *dom.timeS, "state.timeS", ErrorCode::InvalidTargetTime, ctx);
    if (s.excitationScaleJ != s.anchor.excitationScale0J || !(s.excitationScaleJ > 0) || s.EstaticJ != preload_.EstaticJ)
        fail(ErrorCode::ConfigurationMismatch, "state.energyAnchor", "metadata mismatch", ctx);
    FullState a = s;
    a.timeS = s.anchor.time0S;
    for (std::size_t i = 0; i < 14; ++i) {
        a.y[i] = s.anchor.q0[i];
        a.y[14 + i] = s.anchor.v0[i];
    }
    auto in = sampleProgram(definition_, a.timeS);
    std::array<double, N> x{}, u{};
    stateCoordinates(a, in, x, u);
    auto m = mechanics(definition_, preload_, x, u, in);
    double expected = m->K + m->potential.value;
    if (s.E0J != expected)
        fail(ErrorCode::ConfigurationMismatch, "state.E0J", "anchor energy mismatch", ctx);
}
FullState SevenVerticalVehicle::initialize(const FullInitial& initial) const try {
    auto mode = given(initial.mode, "initial.mode");
    if (mode != InitialMode::ReferenceEquilibrium && mode != InitialMode::CheckedDynamic)
        fail(ErrorCode::InvalidParameter, "initial.mode", "unknown");
    const auto& id = definition_.contact->geometryIdentity();
    const auto& dom = *definition_.domain;
    Encoding e;
    auto read = [&](const Parameter<double>& p, const std::string& path, const std::string& unit) {double x=given(p.value,path);finite(x,path);const auto& s=given(p.source,path+".source",ErrorCode::MissingSource);sourceCheck(s,path,id,unit,dom.version,"W","initial_state");inside(x,s.valueRangeSI[0],path);encodeParameter(e,path,p);return x; };
    FullState s;
    s.configurationSha256 = hash_;
    s.timeS = read(initial.timeS, "initial.timeS", "s");
    s.excitationScaleJ = read(initial.excitationScaleJ, "initial.excitationScaleJ", "J");
    if (!(s.excitationScaleJ > 0))
        fail(ErrorCode::InvalidParameter, "initial.excitationScaleJ", "positive required");
    e.number("mode", static_cast<double>(mode));
    for (std::size_t i = 0; i < 14; ++i) {
        s.y[i] = read(initial.q[i], "initial.q[" + std::to_string(i) + "]", lengthCoordinate(i) ? "m" : "rad");
        s.y[14 + i] = read(initial.v[i], "initial.v[" + std::to_string(i) + "]", lengthCoordinate(i) ? "m/s" : "rad/s");
        s.anchor.q0[i] = s.y[i];
        s.anchor.v0[i] = s.y[14 + i];
    }
    s.anchor.time0S = s.timeS;
    s.anchor.excitationScale0J = s.excitationScaleJ;
    s.anchor.initialSourcesCanonicalBytes = e.bytes("full-initial-sources-1");
    s.initialStateSha256 = anchorHash(hash_, s.anchor);
    s.EstaticJ = preload_.EstaticJ;
    if (std::hypot(s.y[14], s.y[15]) > 60)
        fail(ErrorCode::InvalidParameter, "horizontalVelocityMps", "over 60", {hash_, {}, {}, "initialize", s.timeS});
    auto in = sampleProgram(definition_, s.timeS);
    std::array<double, N> x{}, u{};
    stateCoordinates(s, in, x, u);
    auto m = mechanics(definition_, preload_, x, u, in);
    s.E0J = m->K + m->potential.value;
    if (mode == InitialMode::ReferenceEquilibrium) {
        auto ref = referenceCoordinates(definition_);
        for (std::size_t i = 0; i < 14; ++i)
            if (s.y[i] != ref[i] || s.y[14 + i] != 0)
                fail(ErrorCode::StaticEquilibriumUnavailable, "initial.reference", "not reference q/v");
        for (std::size_t i = 0; i < 4; ++i)
            if (s.y[10 + i] != 0 || in.steer[i] != TimeJet{} || in.road[i].value != 0 || in.road[i].first != 0 || in.drive[i].value != 0 || in.brake[i].value != 0 || in.roadTangentVelocityWorldMps[i] != Vector3{})
                fail(ErrorCode::StaticEquilibriumUnavailable, "initial.inputs", "nonzero static port");
        if (in.aeroForceB != Vector3{} || in.aeroMomentBNm != Vector3{})
            fail(ErrorCode::StaticEquilibriumUnavailable, "initial.aero", "nonzero static port");
    }
    validateState(s, {});
    auto stage = evaluateAt(s, {hash_, {}, {}, "initialize", s.timeS}, false);
    if (mode == InitialMode::ReferenceEquilibrium)
        for (double a : stage.acceleration)
            if (std::abs(a) > 1e-10)
                fail(ErrorCode::StaticEquilibriumUnavailable, "initial.acceleration", "not balanced");
    return s;
} catch (const std::bad_alloc&) {
    throw FullError(ErrorCode::ResourceFailure, "initialize", "allocation failed");
}

FullStage SevenVerticalVehicle::evaluateAt(const FullState& s, ErrorContext ctx, bool rate, const std::array<int, 4>* brakeSide) const try {
    ctx.configurationSha256 = hash_;
    ctx.timeS = s.timeS;
    need(ctx.stageId, "stageId");
    const auto& d = definition_;
    const auto& dom = *d.domain;
    if (s.configurationSha256 != hash_)
        fail(ErrorCode::ConfigurationMismatch, "state.configurationSha256", "mismatch", ctx);
    finite(s.timeS, "state.timeS", ctx);
    for (std::size_t j = 0; j < 38; ++j)
        finite(s.y[j], "state.y[" + std::to_string(j) + "]", ctx);
    inside(s.timeS, *dom.timeS, "timeS", ErrorCode::InvalidTargetTime, ctx);
    for (auto j : {std::size_t(4), std::size_t(5)})
        inside(s.y[j], *dom.q[j], "q[" + std::to_string(j) + "]", ErrorCode::AngleDomain, ctx);
    for (std::size_t j = 0; j < 14; ++j) {
        inside(s.y[j], *dom.q[j], "q[" + std::to_string(j) + "]", ErrorCode::InvalidParameter, ctx);
        inside(s.y[14 + j], *dom.v[j], "v[" + std::to_string(j) + "]", j == 2 || j == 4 || j == 5 ? ErrorCode::AngleDomain : ErrorCode::InvalidParameter, ctx);
    }
    if (std::hypot(s.y[14], s.y[15]) > 60)
        fail(ErrorCode::InvalidParameter, "horizontalVelocityMps", "over 60", ctx);
    FullStage out;
    out.configurationSha256 = hash_;
    out.contactConfigurationSha256 = contact_.configurationSha256();
    out.stageId = ctx.stageId;
    out.timeS = s.timeS;
    out.inputs = sampleProgram(d, s.timeS);
    const auto& in = out.inputs;
    std::array<double, N> x{}, u{};
    stateCoordinates(s, in, x, u);
    for (std::size_t i = 0; i < 4; ++i) {
        inside(in.steer[i].value, *dom.steerRad, "steerRad", ErrorCode::AngleDomain, ctx);
        inside(in.steer[i].first, *dom.steerRateRadS, "steerRate", ErrorCode::MissingSteeringKinematics, ctx);
        inside(in.steer[i].second, *dom.steerAccelerationRadS2, "steerAcceleration", ErrorCode::MissingSteeringKinematics, ctx);
    }
    auto m = mechanics(d, preload_, x, u, in);
    auto& k = m->k;
    if (d.stagePorts) {
        out.kinematics = publicKinematics(d, k, u, in);
        std::array<double, 28> mechanical;
        std::copy_n(s.y.begin(), 28, mechanical.begin());
        out.inputs.stagePorts = d.stagePorts->evaluate({hash_, ctx.stageId, s.timeS, mechanical, out.kinematics, out.inputs});
        for (std::size_t i = 0; i < 4; ++i) {
            inside(driveValue(in, i), *dom.driveTorqueNm, "stagePorts.driveTorqueNm", ErrorCode::InvalidParameter, ctx);
            if (in.stagePorts->drivenWheels[i] && driveValue(in, i) < 0 && in.brake[i].value != 0)
                fail(ErrorCode::OwnershipViolation, "stagePorts.brake", "source absorption and friction brake require explicit separate allocation", ctx);
        }
        const auto force = wrenchValue(in, false), moment = wrenchValue(in, true);
        for (std::size_t j = 0; j < 3; ++j) {
            inside(force[j], *dom.aeroForceComponentN, "stagePorts.forceB", ErrorCode::InvalidParameter, ctx);
            inside(moment[j], *dom.aeroMomentComponentNm, "stagePorts.momentBNm", ErrorCode::InvalidParameter, ctx);
        }
    }
    auto csInput = contactInput(d, preload_, k, u, in, contact_.configurationSha256(), ctx);
    try {
        out.contact = contact_.evaluate(csInput);
    } catch (const wheel_contact::WheelContactError& e) {
        throw FullError(ErrorCode::ContactFailure, e.fieldPath(), e.reason(), ctx, e.wheelId(), e.code());
    }
    auto f = forces(d, preload_, k, u, in, &out.contact, 0, brakeSide);
    for (std::size_t a = 0; a < N; ++a) {
        out.christoffel[a] = m->C[a];
        out.potentialGradient[a] = m->potential.g[a];
        out.nonconservativeForce[a] = f.Q[a];
        for (std::size_t b = 0; b < N; ++b)
            out.massMatrix[a * N + b] = m->M[a * N + b].value;
    }
    Factor factor(out.massMatrix, ctx);
    out.scaledConditionNumber = factor.condition;
    std::array<double, 14> b{};
    for (std::size_t a = 0; a < 14; ++a) {
        b[a] = f.Q[a] - m->C[a] - m->potential.g[a];
        for (std::size_t i = 0; i < 4; ++i)
            b[a] -= out.massMatrix[a * N + 14 + i] * in.steer[i].second;
    }
    out.acceleration = factor.solve(b, ctx, &out.solveResidual);
    std::array<double, N> acc{};
    for (std::size_t a = 0; a < 14; ++a)
        acc[a] = out.acceleration[a];
    for (std::size_t a = 0; a < 14; ++a) {
        out.rhs[a] = u[a];
        out.rhs[14 + a] = acc[a];
        double residual = -b[a], norm = std::abs(b[a]);
        for (std::size_t j = 0; j < 14; ++j) {
            residual += out.massMatrix[a * N + j] * acc[j];
            norm += std::abs(out.massMatrix[a * N + j] * acc[j]);
        }
        if (std::abs(residual) > 1e-10 * std::max(1., norm))
            fail(ErrorCode::SolveResidual, "mass.originalEquation", "residual", ctx);
    }
    for (std::size_t i = 0; i < 4; ++i)
        acc[14 + i] = in.steer[i].second;
    for (std::size_t i = 0; i < 4; ++i) {
        double tau = m->C[14 + i] + m->potential.g[14 + i] - f.Q[14 + i];
        for (std::size_t a = 0; a < N; ++a)
            tau += out.massMatrix[(14 + i) * N + a] * acc[a];
        out.steerTorqueNm[i] = tau;
        f.power[5] += tau * in.steer[i].first;
        f.power[9] += std::abs(tau * in.steer[i].first);
        out.springForceN[i] = f.spring[i];
        out.normalLoadN[i] = f.normal[i];
        out.spinRelativeRadS[i] = u[10 + i];
        out.omegaAbsoluteRadS[i] = f.omega[i];
    }
    out.kinematics = publicKinematics(d, k, u, in);
    fillAcceleration(out.kinematics, acc);
    for (std::size_t j = 0; j < 10; ++j) {
        out.ledgerPowerW[j] = f.power[j];
        out.rhs[28 + j] = f.power[j];
    }
    const auto reference = prototype::mechanicalReference(*d.contact);
    const auto& mass = reference.mass;
    const auto& g = reference.geometry;
    auto R = matrixValues(k.R);
    auto omega = angular(k.bodyB, u);
    auto is = mm(mm(R, mass.sprungInertiaAtCgKgM2), transpose(R));
    auto vS = velocities(k.S, u);
    double independentK = .5 * mass.sprungKg * dot(vS, vS) + .5 * dot(omega, mv(is, omega));
    for (std::size_t i = 0; i < 4; ++i) {
        auto ri = matrixValues(k.Ri[i]);
        auto iu = mm(mm(ri, mass.lockedInertiaAtUnsprungCgKgM2[i]), transpose(ri));
        auto vu = velocities(k.U[i], u);
        auto oc = f.carrier[i];
        independentK += .5 * mass.unsprungKg[i] * dot(vu, vu) + .5 * dot(oc, mv(iu, oc)) + mass.spinInertiaKgM2[i] * u[10 + i] * dot(f.axis[i], oc) + .5 * mass.spinInertiaKgM2[i] * u[10 + i] * u[10 + i];
    }
    out.massReconstructionResidualJ = m->K - independentK;
    if (std::abs(out.massReconstructionResidualJ) > 1e-10 * std::max(1., std::abs(independentK)))
        fail(ErrorCode::MassMatrixInvalid, "kinetic.partition", "K reconstruction", ctx);
    out.kineticEnergyJ = m->K;
    out.gravityEnergyJ = m->gravity;
    out.springEnergyJ = m->spring;
    out.radialEnergyJ = m->radial;
    out.potentialEnergyJ = m->potential.value;
    out.energyJ = m->K + m->potential.value;
    if (std::abs(out.potentialEnergyJ - m->gravity - m->spring - m->radial) > 1e-10 * std::max(1., std::abs(out.potentialEnergyJ)))
        fail(ErrorCode::StaticEquilibriumUnavailable, "potential.referenceDifference", "not equivalent to total U", ctx);
    double derivative = 0, ut = 0;
    for (std::size_t a = 0; a < N; ++a) {
        derivative += m->potential.g[a] * u[a];
        for (std::size_t b0 = 0; b0 < N; ++b0) {
            derivative += u[a] * out.massMatrix[a * N + b0] * acc[b0];
            double mdot = 0;
            for (std::size_t c = 0; c < N; ++c)
                mdot += m->M[a * N + b0].g[c] * u[c];
            derivative += .5 * u[a] * mdot * u[b0];
        }
    }
    for (std::size_t i = 0; i < 4; ++i)
        ut += (preload_.normalLoadN[i] + *d.wheels[i].radialRateNpm.value * k.c[i].value) * in.road[i].first;
    derivative += ut;
    double expected = f.power[0] + f.power[1] + f.power[2] - f.power[3] - f.power[4] + f.power[5] + f.power[6] - f.power[7] - f.power[8];
    out.powerResidualW = derivative - expected;
    if (std::abs(out.powerResidualW) > 1e-10 * std::max({1., std::abs(derivative), std::abs(expected)}))
        fail(ErrorCode::PowerResidual, "power.full", "local energy derivative", ctx);
    out.energyResidualJ = energyResidual(s, out.energyJ);
    Vector3 forceRate = mul(*out.kinematics.S.accelerationWorldMps2, mass.sprungKg), externalForce{0, 0, -mass.sprungKg * *d.gravityMps2.value};
    auto alpha = *out.kinematics.body.accelerationWorldRadS2;
    Vector3 momentumRate = add(cross(values(k.S), forceRate), add(mv(is, alpha), cross(omega, mv(is, omega))));
    BalanceSum forceRateSum, externalForceSum, momentumRateSum, externalMomentSum;
    forceRateSum.addTerm(forceRate);
    externalForceSum.addTerm(externalForce);
    momentumRateSum.addTerm(momentumRate);
    externalMomentSum.addCross(values(k.S), externalForce);
    for (std::size_t i = 0; i < 4; ++i) {
        auto aU = *out.kinematics.U[i].accelerationWorldMps2;
        auto fc = add(f.force[i], Vector3{0, 0, f.normal[i]});
        auto grav = Vector3{0, 0, -mass.unsprungKg[i] * *d.gravityMps2.value};
        forceRateSum.addTerm(mul(aU, mass.unsprungKg[i]));
        externalForceSum.addTerm(fc);
        externalForceSum.addTerm(grav);
        auto p = values(k.W[i]);
        p[2] = in.road[i].value;
        externalMomentSum.addCross(p, fc);
        externalMomentSum.addTerm(f.couple[i]);
        externalMomentSum.addCross(values(k.U[i]), grav);
        auto ri = matrixValues(k.Ri[i]);
        auto iu = mm(mm(ri, mass.lockedInertiaAtUnsprungCgKgM2[i]), transpose(ri));
        auto oc = f.carrier[i];
        auto ac = *out.kinematics.carrier[i].accelerationWorldRadS2;
        auto axis = f.axis[i];
        auto adot = cross(oc, axis);
        auto hdot = add(add(mv(iu, ac), cross(oc, mv(iu, oc))), add(mul(axis, mass.spinInertiaKgM2[i] * acc[10 + i]), mul(adot, mass.spinInertiaKgM2[i] * u[10 + i])));
        momentumRateSum.addTerm(add(cross(values(k.U[i]), mul(aU, mass.unsprungKg[i])), hdot));
        auto b3 = Vector3{R[2], R[5], R[8]};
        auto rg = add(sub(mul(aU, mass.unsprungKg[i]), add(fc, grav)), mul(b3, f.spring[i]));
        auto mu = sub(hdot, add(add(cross(sub(p, values(k.U[i])), fc), f.couple[i]), add(cross(sub(values(k.W[i]), values(k.U[i])), mul(b3, -f.spring[i])), mul(b3, out.steerTorqueNm[i]))));
        auto mw = add(mu, cross(sub(values(k.U[i]), values(k.W[i])), rg));
        auto& audit = out.guides[i];
        audit.forceOnUnsprungWorldN = rg;
        audit.momentAtUnsprungWorldNm = mu;
        audit.momentAtWheelWorldNm = mw;
        audit.axialForceResidualN = dot(rg, b3);
        audit.axialMomentResidualNm = dot(mw, b3);
        audit.pairPowerResidualW = audit.axialForceResidualN * f.ldot[i] + audit.axialMomentResidualNm * in.steer[i].first;
        if (std::abs(audit.axialForceResidualN) > 1e-10 * std::max(1., std::sqrt(dot(rg, rg))) || std::abs(audit.axialMomentResidualNm) > 1e-10 * std::max(1., std::sqrt(dot(mw, mw))) || std::abs(audit.pairPowerResidualW) > 1e-10 * std::max(1., std::abs(expected)))
            fail(ErrorCode::PowerResidual, "guide.audit", "ideal guide residual", ctx, static_cast<WheelId>(i));
    }
    if (*d.program->aero.mode == AeroMode::PrescribedBodyFixedWrench) {
        auto af = mv(R, wrenchValue(in, false)), am = mv(R, wrenchValue(in, true));
        externalForceSum.addTerm(af);
        externalMomentSum.addCross(values(k.Q), af);
        externalMomentSum.addTerm(am);
    }
    forceRate = forceRateSum.value();
    externalForce = externalForceSum.value();
    momentumRate = momentumRateSum.value();
    const Vector3 externalMoment = externalMomentSum.value();
    // Stage-A diagnostics: the per-axis values are computed before the unchanged gate so a
    // failure keeps the signed lhs/rhs/residual/scale/threshold instead of only the OR outcome.
    BalanceDiagnostics balance;
    for (std::size_t j = 0; j < 3; ++j) {
        balance.force[j] = balanceSample(forceRate[j], externalForce[j]);
        balance.angularMomentum[j] = balanceSample(momentumRate[j], externalMoment[j]);
    }
    for (std::size_t j = 0; j < 3; ++j) {
        out.forceResidualN = std::max(out.forceResidualN, std::abs(forceRate[j] - externalForce[j]));
        out.angularMomentumResidualNm = std::max(out.angularMomentumResidualNm, std::abs(momentumRate[j] - externalMoment[j]));
        if (std::abs(forceRate[j] - externalForce[j]) > 1e-10 * std::max({1., std::abs(forceRate[j]), std::abs(externalForce[j])}) || std::abs(momentumRate[j] - externalMoment[j]) > 1e-10 * std::max({1., std::abs(momentumRate[j]), std::abs(externalMoment[j])})) {
            balance.failingAxis = static_cast<int>(j);
            balance.forceFailed = balance.force[j].exceeded;
            balance.angularFailed = balance.angularMomentum[j].exceeded;
            captureBalanceFailure(ctx, balance, d.solver->resolutionDivisor);
            throw FullError(ErrorCode::PowerResidual, "momentum.fixedWorldOrigin", "force/angular momentum", ctx);
        }
    }
    if (rate) {
        std::array<double, 784> envelope{};
        auto storeColumn = [&](std::size_t column, const std::array<double, 14>& ap, const auto& geometryD, const auto& velocityD, const auto& baseForce, std::size_t direction = 0) {
            for (std::size_t a = 0; a < 14; ++a) {
                out.mechanicalJacobian[(14 + a) * 28 + column] = ap[a];
                envelope[(14 + a) * 28 + column] = std::abs(ap[a]);
            }
            for (std::size_t i = 0; i < 4; ++i) {
                const auto& contact = out.contact.wheels[i];
                bool denBranch = contact.vxMps == .5, camberBranch = std::sin(contact.gammaRad) == 0 && d.contact->wheels[i]->model->parameters.PKY3 != 0;
                for (unsigned branch : {1u, 2u})
                    if ((branch == 1 && denBranch) || (branch == 2 && camberBranch)) {
                        auto alternative = forces(d, preload_, geometryD, velocityD, in, &out.contact, branch, brakeSide, i);
                        std::array<double, 14> change{};
                        for (std::size_t a = 0; a < 14; ++a)
                            change[a] = partial(alternative.Q[a], direction) - partial(baseForce.Q[a], direction);
                        auto delta = factor.solve(change, ctx);
                        for (std::size_t a = 0; a < 14; ++a)
                            envelope[(14 + a) * 28 + column] += std::abs(delta[a]);
                    }
            }
        };
        for (std::size_t p = 0; p < 14; ++p)
            out.mechanicalJacobian[p * 28 + 14 + p] = 1;
        const bool translating = u[2] == 0 && u[4] == 0 && u[5] == 0 && u[14] == 0 && u[15] == 0 && u[16] == 0 && u[17] == 0;
        // Owned by this evaluation; each lift overwrites all derivative-bearing fields.
        auto kd = std::make_unique<Geometry<Dual>>();
        if (translating) {
            // At zero body/steer rates the point maps are affine in all moving coordinates.
            // Their acceleration biases, C(q,v), and dC/dq vanish identically.
            std::array<Dual, N> velocityD;
            for (std::size_t a = 0; a < N; ++a)
                velocityD[a] = u[a];
            for (std::size_t p = 2; p < 10; ++p) {
                liftGeometry(k, *kd, p);
                auto forceD = forces(d, preload_, *kd, velocityD, in, &out.contact, 0, brakeSide);
                std::array<double, 14> bp{};
                for (std::size_t a = 0; a < 14; ++a) {
                    double up = 0;
                    for (std::size_t i = 0; i < 4; ++i) {
                        const double ks = *d.wheels[i].springRateNpm.value, kt = *d.wheels[i].radialRateNpm.value;
                        up += ks * k.l[i].g[a] * k.l[i].g[p] + (preload_.springForceN[i] + ks * k.l[i].value) * k.l[i].hessian(a, p) + kt * k.c[i].g[a] * k.c[i].g[p] + (preload_.normalLoadN[i] + kt * k.c[i].value) * k.c[i].hessian(a, p);
                    }
                    bp[a] = forceD.Q[a].tangent - up;
                    for (std::size_t j = 0; j < 14; ++j)
                        bp[a] -= m->M[a * N + j].g[p] * acc[j];
                    for (std::size_t i = 0; i < 4; ++i)
                        bp[a] -= m->M[a * N + 14 + i].g[p] * in.steer[i].second;
                }
                storeColumn(p, factor.solve(bp, ctx), *kd, velocityD, forceD);
            }
        } else {
            std::array<WideDual, N> xd{}, ud{};
            for (std::size_t a = 0; a < N; ++a) {
                xd[a] = x[a];
                ud[a] = u[a];
                if (a >= 2 && a < 10)
                    xd[a].gradient[a - 2] = 1;
            }
            auto md = mechanics(d, preload_, xd, ud, in);
            auto fd = forces(d, preload_, md->k, ud, in, &out.contact, 0, brakeSide);
            for (std::size_t p = 2; p < 10; ++p) {
                std::array<double, 14> bp{};
                for (std::size_t a = 0; a < 14; ++a) {
                    WideDual v = fd.Q[a] - md->C[a] - md->potential.g[a];
                    for (std::size_t i = 0; i < 4; ++i)
                        v = v - md->M[a * N + 14 + i].value * WideDual(in.steer[i].second);
                    bp[a] = partial(v, p - 2);
                    for (std::size_t j = 0; j < 14; ++j)
                        bp[a] -= partial(md->M[a * N + j].value, p - 2) * acc[j];
                }
                auto ap = factor.solve(bp, ctx);
                storeColumn(p, ap, md->k, ud, fd, p - 2);
            }
        }
        liftGeometry(k, *kd);
        for (std::size_t p = 0; p < 14; ++p) {
            std::array<Dual, N> ud;
            for (std::size_t a = 0; a < N; ++a)
                ud[a] = {u[a], a == p ? 1. : 0.};
            auto fd = forces(d, preload_, *kd, ud, in, &out.contact, 0, brakeSide);
            std::array<double, 14> bp{};
            for (std::size_t a = 0; a < 14; ++a) {
                double cp = 0;
                for (std::size_t c = 0; c < N; ++c)
                    cp += (m->M[a * N + c].g[p] + m->M[a * N + p].g[c] - m->M[p * N + c].g[a]) * u[c];
                bp[a] = fd.Q[a].tangent - cp;
            }
            auto ap = factor.solve(bp, ctx);
            storeColumn(14 + p, ap, *kd, ud, fd);
        }
        if (in.stagePorts) {
            const auto& ports = *in.stagePorts;
            auto portColumn = [&](int column) {
                std::array<double, 14> result{};
                auto value = [&](const prototype::PortScalar& v) { return column < 0 ? v.value : column == 28 ? v.timeDerivative
                                                                                                              : v.stateGradient[static_cast<std::size_t>(column)]; };
                for (std::size_t i = 0; i < 4; ++i)
                    if (ports.drivenWheels[i])
                        result[10 + i] += value(ports.driveNm[i]);
                if (ports.bodyWrench) {
                    Vector3 fb{}, mb{}, actualF{}, actualM{};
                    for (std::size_t j = 0; j < 3; ++j) {
                        fb[j] = value(ports.forceB[j]);
                        mb[j] = value(ports.momentBNm[j]);
                        actualF[j] = ports.forceB[j].value;
                        actualM[j] = ports.momentBNm[j].value;
                    }
                    auto force = mv(R, fb), moment = mv(R, mb);
                    actualF = mv(R, actualF);
                    actualM = mv(R, actualM);
                    for (std::size_t a = 0; a < 14; ++a)
                        for (std::size_t j = 0; j < 3; ++j) {
                            result[a] += k.Q[j].g[a] * force[j] + k.bodyB[a][j].value * moment[j];
                            if (column == 28)
                                for (std::size_t i = 0; i < 4; ++i)
                                    result[a] += in.steer[i].first * (k.Q[j].hessian(a, 14 + i) * actualF[j] + k.bodyB[a][j].g[14 + i] * actualM[j]);
                        }
                }
                return result;
            };
            for (auto column : {0, 1, 10, 11, 12, 13}) {
                auto ap = factor.solve(portColumn(column), ctx);
                for (std::size_t a = 0; a < 14; ++a) {
                    out.mechanicalJacobian[(14 + a) * 28 + column] = ap[a];
                    envelope[(14 + a) * 28 + column] = std::abs(ap[a]);
                }
            }
            auto sourceAcceleration = factor.solve(portColumn(-1), ctx);
            auto qt = portColumn(28);
            for (std::size_t a = 0; a < 14; ++a)
                for (std::size_t b0 = 0; b0 < 14; ++b0)
                    for (std::size_t i = 0; i < 4; ++i)
                        qt[a] -= m->M[a * N + b0].g[14 + i] * in.steer[i].first * sourceAcceleration[b0];
            auto at = factor.solve(qt, ctx);
            for (std::size_t a = 0; a < 14; ++a)
                out.stagePortTimeDerivative[14 + a] = at[a];
        }
        out.RfastPerS = std::max(1., inputRate(*d.program));
        for (std::size_t a = 0; a < 28; ++a) {
            double row = std::abs(out.stagePortTimeDerivative[a]) / (a < 14 ? 1. : 100.);
            for (std::size_t b0 = 0; b0 < 28; ++b0) {
                double v = a < 14 ? std::abs(out.mechanicalJacobian[a * 28 + b0]) : envelope[a * 28 + b0];
                if (!std::isfinite(v))
                    fail(ErrorCode::DerivativeFailure, "mechanicalJacobian", "nonfinite", ctx);
                row += v * (b0 < 14 ? 1. : 100.) / (a < 14 ? 1. : 100.);
            }
            out.RfastPerS = std::max(out.RfastPerS, row);
        }
    }
    for (double v : out.rhs)
        if (!std::isfinite(v))
            fail(ErrorCode::NonFiniteEvaluation, "rhs", "nonfinite", ctx);
    static_cast<void>(g);
    return out;
} catch (const FullError& e) {
    auto c = e.context();
    if (c.configurationSha256.empty())
        c = ctx;
    throw FullError(e.code(), e.fieldPath(), e.reason(), c, e.wheelId(), e.upstreamCode(), e.componentCode(), e.stagePortCode());
} catch (const prototype::StagePortError& e) {
    throw FullError(ErrorCode::StagePortFailure, e.path(), e.reason(), ctx, {}, {}, {}, e.code());
} catch (const std::bad_alloc&) {
    throw FullError(ErrorCode::ResourceFailure, "evaluate", "allocation failed", ctx);
}

FullStage SevenVerticalVehicle::evaluate(const FullState& s, std::string stageId) const {
    ErrorContext c{hash_, {}, {}, std::move(stageId), s.timeS};
    validateState(s, c);
    return evaluateAt(s, c, true);
}
FullStage SevenVerticalVehicle::evaluateCoupled(const FullState& s, ErrorContext c,
                                                const std::array<int, 4>& side) const {
    validateState(s, c);
    return evaluateAt(s, std::move(c), true, &side);
}
std::size_t SevenVerticalVehicle::evaluationScratchBytes() noexcept {
    return sizeof(Mechanics<WideDual>) + sizeof(Mechanics<Dual>) * 2 + sizeof(Mechanics<double>) + sizeof(FullStage);
}
double SevenVerticalVehicle::nextTimeBoundary(double t, double target) const {
    double boundary = nextBoundary(*definition_.program, t, target);
    return definition_.stagePorts ? definition_.stagePorts->nextTimeBoundary(t, boundary) : boundary;
}
FullKinematics SevenVerticalVehicle::deriveKinematics(const FullState& s, std::string stageId) const {
    ErrorContext c{hash_, {}, {}, std::move(stageId), s.timeS};
    need(c.stageId, "stageId");
    validateState(s, c);
    const auto& dom = *definition_.domain;
    for (auto j : {std::size_t(4), std::size_t(5)})
        inside(s.y[j], *dom.q[j], "q[" + std::to_string(j) + "]", ErrorCode::AngleDomain, c);
    for (std::size_t j = 0; j < 14; ++j) {
        inside(s.y[j], *dom.q[j], "q[" + std::to_string(j) + "]", ErrorCode::InvalidParameter, c);
        inside(s.y[14 + j], *dom.v[j], "v[" + std::to_string(j) + "]", ErrorCode::InvalidParameter, c);
    }
    if (std::hypot(s.y[14], s.y[15]) > 60)
        fail(ErrorCode::InvalidParameter, "horizontalVelocityMps", "over 60", c);
    auto in = sampleProgram(definition_, s.timeS);
    std::array<double, N> x{}, u{};
    stateCoordinates(s, in, x, u);
    auto k = geometry(definition_, x, in);
    static_cast<void>(contactInput(definition_, preload_, *k, u, in, contact_.configurationSha256(), c));
    return publicKinematics(definition_, *k, u, in);
}

namespace {
constexpr std::array<double, 7> dpC{0, 1. / 5, 3. / 10, 4. / 5, 8. / 9, 1, 1};
constexpr std::array<std::array<double, 7>, 7> dpA{{{}, {1. / 5}, {3. / 40, 9. / 40}, {44. / 45, -56. / 15, 32. / 9}, {19372. / 6561, -25360. / 2187, 64448. / 6561, -212. / 729}, {9017. / 3168, -355. / 33, 46732. / 5247, 49. / 176, -5103. / 18656}, {35. / 384, 0, 500. / 1113, 125. / 192, -2187. / 6784, 11. / 84}}};
constexpr std::array<double, 7> dpB5{35. / 384, 0, 500. / 1113, 125. / 192, -2187. / 6784, 11. / 84, 0};
constexpr std::array<double, 7> dpB4{5179. / 57600, 0, 7571. / 16695, 393. / 640, -92097. / 339200, 187. / 2100, 1. / 40};
double errorScale(const FullDP54Settings& d, std::size_t j, const FullState& s, double candidate) {
    double atol;
    if (j < 14)
        atol = lengthCoordinate(j) ? *d.positionAbsoluteToleranceM : *d.angleAbsoluteToleranceRad;
    else if (j < 28)
        atol = lengthCoordinate(j - 14) ? *d.linearVelocityAbsoluteToleranceMps : *d.angularVelocityAbsoluteToleranceRadS;
    else
        atol = *d.workAbsoluteToleranceJ;
    double scale = j >= 14 && j < 28 ? std::max(std::abs(s.y[j]), std::abs(candidate)) : std::abs(candidate - s.y[j]);
    return atol + *d.relativeTolerance * scale;
}
void energyCheck(const FullState& s, const FullStage& stage, const ErrorContext& c) {
    double scale = std::max({1., s.excitationScaleJ, s.y[37]});
    if (std::abs(stage.energyResidualJ) > .001 * scale)
        fail(ErrorCode::EnergyBudget, "energyResidualJ", "0.1 percent full mechanical budget", c);
}
} // namespace
void SevenVerticalVehicle::checkAccepted(const FullState& s, const FullStage& stage, const ErrorContext& c) const {
    validateState(s, c);
    energyCheck(s, stage, c);
}
std::unique_ptr<FullTrial> SevenVerticalVehicle::trialAt(const FullState& s, double h, const std::string& trialId,
                                                         const std::string& requestId, const std::array<int, 4>* forcedSide,
                                                         StepProgress progress, const FullStage* leftStage) const try {
    const auto& settings = *definition_.solver;
    ErrorContext ctx{hash_, requestId, trialId, {}, s.timeS};
    progress.stepS = h;
    ctx.progress = progress;
    need(trialId, "trialId");
    finite(h, "hS", ctx);
    if (!(h > 0) || h > *settings.maxInternalStepS || !(s.timeS + h > s.timeS))
        fail(ErrorCode::InvalidParameter, "hS", "nonpositive/unrepresentable/exceeds max", ctx);
    if (s.timeS + h > definition_.program->timeS->hi || s.timeS + h > definition_.domain->timeS->hi)
        fail(ErrorCode::InvalidTargetTime, "trial.timeS", "outside program", ctx);
    double knownBoundary = nextBoundary(*definition_.program, s.timeS, s.timeS + h);
    if (definition_.stagePorts)
        knownBoundary = definition_.stagePorts->nextTimeBoundary(s.timeS, knownBoundary);
    if (s.timeS + h > knownBoundary)
        fail(ErrorCode::InvalidProgram, "trial.hS", "crosses input join", ctx);
    auto owned = std::make_unique<FullTrial>();
    auto& result = *owned;
    result.hS = h;
    result.state5 = s;
    result.state4 = s;
    result.state5.timeS = result.state4.timeS = s.timeS + h;
    auto leftInput = sampleProgram(definition_, s.timeS);
    std::array<int, 4> side{};
    for (std::size_t i = 0; i < 4; ++i) {
        double spin = s.y[24 + i];
        side[i] = spin > 0 ? 1 : spin < 0 ? -1
                                          : 0;
        if (leftInput.brake[i].value > 0 && side[i] == 0)
            fail(ErrorCode::EventUnresolved, "brake.start", "already at stop boundary", ctx, static_cast<WheelId>(i));
    }
    if (forcedSide)
        side = *forcedSide;
    for (std::size_t stage = 0; stage < 7; ++stage) {
        FullState candidate = s;
        candidate.timeS = s.timeS + dpC[stage] * h;
        for (std::size_t j = 0; j < 38; ++j) {
            double delta = 0;
            for (std::size_t k0 = 0; k0 < stage; ++k0)
                delta += dpA[stage][k0] * result.stages[k0].rhs[j];
            candidate.y[j] += h * delta;
        }
        ctx.stageId = trialId + "/" + std::to_string(stage);
        ctx.timeS = candidate.timeS;
        auto input = sampleProgram(definition_, candidate.timeS);
        for (std::size_t i = 0; i < 4; ++i) {
            if (input.brake[i].value > 0 && side[i] == 0)
                fail(ErrorCode::EventUnresolved, "brake.onset", "no legal single-sided branch", ctx, static_cast<WheelId>(i));
            if (input.brake[i].value > 0 && side[i] * candidate.y[24 + i] < 0 && !result.event)
                result.event = EventBracket{static_cast<WheelId>(i), s.timeS, candidate.timeS, candidate.y[24 + i]};
        }
        if (stage == 0 && leftStage) {
            result.stages[stage] = *leftStage;
            result.stages[stage].stageId = ctx.stageId;
            result.stages[stage].contact.stageId = ctx.stageId;
        } else
            result.stages[stage] = evaluateAt(candidate, ctx, true, &side);
        double upper = .2 / (*settings.resolutionDivisor * result.stages[stage].RfastPerS);
        if (h > upper) {
            ctx.suggestedUpperStepS = upper;
            fail(ErrorCode::NumericalStepLimit, "hS", "stage Jacobian rate ceiling", ctx);
        }
    }
    for (std::size_t j = 0; j < 38; ++j) {
        double d5 = 0, d4 = 0, error = 0;
        for (std::size_t k0 = 0; k0 < 7; ++k0) {
            d5 += dpB5[k0] * result.stages[k0].rhs[j];
            d4 += dpB4[k0] * result.stages[k0].rhs[j];
            error += (dpB5[k0] - dpB4[k0]) * result.stages[k0].rhs[j];
        }
        result.y5[j] = s.y[j] + h * d5;
        result.y4[j] = s.y[j] + h * d4;
        result.state5.y[j] = result.y5[j];
        result.state4.y[j] = result.y4[j];
        result.errorNorm = std::max(result.errorNorm, std::abs(h * error) / errorScale(settings, j, s, result.y5[j]));
    }
    for (std::size_t i = 0; i < 4; ++i)
        if (result.stages[6].inputs.brake[i].value > 0 && side[i] * result.y5[24 + i] < 0 && !result.event)
            result.event = EventBracket{static_cast<WheelId>(i), s.timeS, s.timeS + h, result.y5[24 + i]};
    if (!std::isfinite(result.errorNorm))
        fail(ErrorCode::NonFiniteEvaluation, "trial.errorNorm", "nonfinite", ctx);
    return owned;
} catch (const std::bad_alloc&) {
    throw FullError(ErrorCode::ResourceFailure, "trial", "allocation failed", {hash_, requestId, trialId, {}, s.timeS});
}
FullTrial SevenVerticalVehicle::trial(const FullState& s, double h, std::string id) const {
    ErrorContext c{hash_, {}, id, {}, s.timeS};
    validateState(s, c);
    return std::move(*trialAt(s, h, id, {}));
}
FullAdvance SevenVerticalVehicle::advance(const FullState& initial, FullAdvanceRequest request) const try {
    ErrorContext ctx{hash_, request.requestId, {}, {}, initial.timeS};
    need(request.requestId, "requestId");
    validateState(initial, ctx);
    double target = given(request.targetTimeS, "targetTimeS");
    finite(target, "targetTimeS", ctx);
    if (!(target > initial.timeS) || target > definition_.domain->timeS->hi || target > definition_.program->timeS->hi)
        fail(ErrorCode::InvalidTargetTime, "targetTimeS", "must advance inside program/domain", ctx);
    const auto& settings = *definition_.solver;
    FullAdvance result;
    result.acceptedSteps.reserve(*settings.maxTrials);
    result.finalState = initial;
    result.minInternalStepS = std::numeric_limits<double>::infinity();
    double h = *settings.initialInternalStepS;
    unsigned consecutive = 0;
    try {
        auto initialStage = evaluateAt(initial, {hash_, request.requestId, {}, "public-left", initial.timeS}, true);
        energyCheck(initial, initialStage, ctx);
        for (std::size_t i = 0; i < 4; ++i)
            if (initialStage.inputs.brake[i].value > 0 && initial.y[24 + i] == 0) {
                result.outcome = Outcome::StopBoundary;
                result.stop = EventBracket{static_cast<WheelId>(i), initial.timeS, initial.timeS, 0};
                result.endpointStage = std::move(initialStage);
                result.minInternalStepS = 0;
                return result;
            }
        while (result.finalState.timeS < target) {
            if (result.totalTrials >= *settings.maxTrials)
                fail(ErrorCode::StepExhausted, "solver.maxTrials", "public request trial budget", ctx);
            auto left = evaluateAt(result.finalState, {hash_, request.requestId, {}, "private-left", result.finalState.timeS}, true);
            double boundary = nextBoundary(*definition_.program, result.finalState.timeS, target);
            if (definition_.stagePorts)
                boundary = definition_.stagePorts->nextTimeBoundary(result.finalState.timeS, boundary);
            h = std::min({h, *settings.maxInternalStepS, boundary - result.finalState.timeS, *settings.safetyFactor * .2 / (*settings.resolutionDivisor * left.RfastPerS)});
            if (!(h > 0) || !(result.finalState.timeS + h > result.finalState.timeS))
                fail(ErrorCode::StepExhausted, "timeS", "no representable progress", ctx);
            std::unique_ptr<FullTrial> candidate;
            try {
                ++result.totalTrials;
                candidate = trialAt(result.finalState, h, request.requestId + "/trial" + std::to_string(result.totalTrials), request.requestId, nullptr, StepProgress{result.acceptedInternalSteps, result.rejectedTrials, result.totalTrials}, &left);
            } catch (const FullError& e) {
                if (e.code() != ErrorCode::NumericalStepLimit)
                    throw;
                ++result.rejectedTrials;
                ++consecutive;
                if (consecutive > *settings.maxConsecutiveRejected)
                    fail(ErrorCode::StepExhausted, "solver.maxConsecutiveRejected", "rate rejections", ctx);
                h = std::min(h * .9, given(e.context().suggestedUpperStepS, "suggestedUpperStepS"));
                continue;
            }
            auto& trial = *candidate;
            if (trial.errorNorm > 1) {
                ++result.rejectedTrials;
                ++consecutive;
                if (consecutive > *settings.maxConsecutiveRejected)
                    fail(ErrorCode::StepExhausted, "solver.maxConsecutiveRejected", "embedded error", ctx);
                h *= std::clamp(*settings.safetyFactor * std::pow(trial.errorNorm, -.2), *settings.minimumFactor, 1.);
                continue;
            }
            if (trial.event) {
                const FullState leftState = result.finalState;
                std::array<int, 4> side{};
                for (std::size_t i = 0; i < 4; ++i)
                    side[i] = leftState.y[24 + i] > 0 ? 1 : leftState.y[24 + i] < 0 ? -1
                                                                                    : 0;
                double low = 0, high = h;
                std::unique_ptr<FullTrial> insideTrial;
                std::size_t eventWheel = static_cast<std::size_t>(trial.event->wheel);
                bool resolved = false;
                for (unsigned iteration = 0; iteration < *settings.eventMaxIterations; ++iteration) {
                    if (result.totalTrials >= *settings.maxTrials)
                        fail(ErrorCode::StepExhausted, "solver.maxTrials", "event location budget", ctx);
                    double mid = (low + high) / 2;
                    if (!(leftState.timeS + mid > leftState.timeS))
                        fail(ErrorCode::EventUnresolved, "event.timeS", "unrepresentable bracket", ctx);
                    ++result.totalTrials;
                    auto test = trialAt(leftState, mid, request.requestId + "/event" + std::to_string(iteration), request.requestId, &side, StepProgress{result.acceptedInternalSteps, result.rejectedTrials, result.totalTrials});
                    bool positive = !test->event;
                    for (std::size_t i = 0; i < 4; ++i)
                        if (test->stages[6].inputs.brake[i].value > 0 && side[i] * test->y5[24 + i] < 0)
                            positive = false;
                    if (positive && test->errorNorm <= 1) {
                        low = mid;
                        insideTrial = std::move(test);
                        double best = std::numeric_limits<double>::infinity();
                        for (std::size_t i = 0; i < 4; ++i)
                            if (insideTrial->stages[6].inputs.brake[i].value > 0 && std::abs(insideTrial->y5[24 + i]) < best) {
                                best = std::abs(insideTrial->y5[24 + i]);
                                eventWheel = i;
                            }
                    } else
                        high = mid;
                    double ulp = std::nextafter(leftState.timeS + high, std::numeric_limits<double>::infinity()) - (leftState.timeS + high);
                    if (insideTrial && high - low <= std::max(8 * ulp, *settings.eventTimeToleranceS) && std::abs(insideTrial->y5[24 + eventWheel]) <= *settings.eventSpinToleranceRadS) {
                        resolved = true;
                        break;
                    }
                }
                if (!resolved || !insideTrial)
                    fail(ErrorCode::EventUnresolved, "event.bracket", "single-sided time/spin tolerance unresolved", ctx);
                result.finalState = insideTrial->state5;
                result.acceptedSteps.push_back({result.finalState.timeS, insideTrial->hS, insideTrial->errorNorm});
                ++result.acceptedInternalSteps;
                result.minInternalStepS = std::min(result.minInternalStepS, insideTrial->hS);
                result.maxInternalStepS = std::max(result.maxInternalStepS, insideTrial->hS);
                result.maxErrorNorm = std::max(result.maxErrorNorm, insideTrial->errorNorm);
                result.outcome = Outcome::StopBoundary;
                result.stop = EventBracket{static_cast<WheelId>(eventWheel), leftState.timeS + low, leftState.timeS + high, result.finalState.y[24 + eventWheel]};
                break;
            }
            result.finalState = trial.state5;
            result.acceptedSteps.push_back({result.finalState.timeS, h, trial.errorNorm});
            ++result.acceptedInternalSteps;
            consecutive = 0;
            result.maxErrorNorm = std::max(result.maxErrorNorm, trial.errorNorm);
            result.minInternalStepS = std::min(result.minInternalStepS, h);
            result.maxInternalStepS = std::max(result.maxInternalStepS, h);
            energyCheck(result.finalState, trial.stages[6], ctx);
            h *= trial.errorNorm == 0 ? *settings.maximumFactor : std::clamp(*settings.safetyFactor * std::pow(trial.errorNorm, -.2), *settings.minimumFactor, *settings.maximumFactor);
        }
        result.endpointStage = evaluateAt(result.finalState, {hash_, request.requestId, {}, "public-endpoint", result.finalState.timeS}, true);
        energyCheck(result.finalState, result.endpointStage, ctx);
        for (std::size_t j = 0; j < 10; ++j)
            result.intervalIntegralsJ[j] = result.finalState.y[28 + j] - initial.y[28 + j];
        return result;
    } catch (const FullError& e) {
        auto c = e.context();
        c.requestId = request.requestId;
        c.uncommittedAcceptedInternalSteps = result.acceptedInternalSteps;
        c.uncommittedCandidateTimeS = result.finalState.timeS;
        throw FullError(e.code(), e.fieldPath(), e.reason(), c, e.wheelId(), e.upstreamCode(), e.componentCode(), e.stagePortCode());
    } catch (const std::bad_alloc&) {
        auto c = ctx;
        c.uncommittedAcceptedInternalSteps = result.acceptedInternalSteps;
        c.uncommittedCandidateTimeS = result.finalState.timeS;
        throw FullError(ErrorCode::ResourceFailure, "advance", "allocation failed", c);
    }
} catch (const std::bad_alloc&) {
    throw FullError(ErrorCode::ResourceFailure, "advance", "allocation failed", {hash_, request.requestId, {}, {}, initial.timeS});
}
} // namespace vehicle::component_suspension
