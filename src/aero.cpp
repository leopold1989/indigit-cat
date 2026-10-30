#include "vehicle/aero.hpp"

#include <algorithm>
#include <cmath>
#include <stdexcept>

namespace vehicle::aero {
namespace {

void requireAxis(const std::vector<double>& axis, const char* name) {
    if (axis.size() < 2)
        throw std::invalid_argument(std::string("aeromap: axis ") + name + " needs at least two nodes");
    for (std::size_t i = 0; i < axis.size(); ++i) {
        if (!std::isfinite(axis[i]))
            throw std::invalid_argument(std::string("aeromap: axis ") + name + " has non-finite node");
        if (i > 0 && !(axis[i] > axis[i - 1]))
            throw std::invalid_argument(std::string("aeromap: axis ") + name + " must be strictly increasing");
    }
}

void requireRangeWithin(const Range& r, const std::vector<double>& axis, const char* name) {
    if (!std::isfinite(r.lo) || !std::isfinite(r.hi) || r.lo > r.hi)
        throw std::invalid_argument(std::string("aeromap: invalid validity range ") + name);
    if (r.lo < axis.front() || r.hi > axis.back())
        throw std::invalid_argument(std::string("aeromap: validity ") + name + " exceeds table support");
}

// Cell index i and weight s so that x = (1-s)*axis[i] + s*axis[i+1].
std::pair<std::size_t, double> locate(const std::vector<double>& axis, double x) {
    auto upper = std::upper_bound(axis.begin(), axis.end(), x);
    std::size_t i = upper == axis.begin() ? 0 : static_cast<std::size_t>(upper - axis.begin()) - 1;
    i = std::min(i, axis.size() - 2);
    const double s = (x - axis[i]) / (axis[i + 1] - axis[i]);
    return {i, s};
}

double clampInto(double x, const Range& r, unsigned flag, unsigned& warnings) {
    if (x < r.lo || x > r.hi) {
        warnings |= flag;
        return std::clamp(x, r.lo, r.hi);
    }
    return x;
}

} // namespace

bool isKnownProvenance(const std::string& p) {
    return p == "official_spec" || p == "measured" || p == "calibrated" || p == "estimated" ||
           p == "assumed";
}

void validate(const AeroMap& m) {
    requireAxis(m.speedAxisMps, "speed");
    requireAxis(m.betaAxisRad, "beta");
    requireAxis(m.rideHeightAxisM, "ride_height");
    if (m.speedAxisMps.front() < 0)
        throw std::invalid_argument("aeromap: speed axis must be non-negative");
    const std::size_t n = m.speedAxisMps.size() * m.betaAxisRad.size() * m.rideHeightAxisM.size();
    if (m.coefficients.size() != n)
        throw std::invalid_argument("aeromap: coefficient grid incomplete");
    for (const auto& c : m.coefficients)
        for (double v : {c.cx, c.cy, c.cz, c.cmx, c.cmy, c.cmz})
            if (!std::isfinite(v))
                throw std::invalid_argument("aeromap: non-finite coefficient");
    if (!(m.referenceAreaM2 > 0) || !std::isfinite(m.referenceAreaM2))
        throw std::invalid_argument("aeromap: reference area must be positive");
    if (!(m.referenceLengthM > 0) || !std::isfinite(m.referenceLengthM))
        throw std::invalid_argument("aeromap: reference length must be positive");
    for (double v : m.momentReferencePointBodyM)
        if (!std::isfinite(v))
            throw std::invalid_argument("aeromap: non-finite moment reference point");
    requireRangeWithin(m.validity.speedMps, m.speedAxisMps, "speed");
    requireRangeWithin(m.validity.betaRad, m.betaAxisRad, "beta");
    requireRangeWithin(m.validity.rideHeightM, m.rideHeightAxisM, "ride_height");
    for (const auto* r : {&m.validity.pitchRad, &m.validity.rollRad})
        if (!std::isfinite(r->lo) || !std::isfinite(r->hi) || r->lo > r->hi)
            throw std::invalid_argument("aeromap: invalid attitude validity range");
    if (!isKnownProvenance(m.provenance))
        throw std::invalid_argument("aeromap: provenance must be official_spec|measured|calibrated|estimated|assumed");
}

Lookup lookup(const AeroMap& m, const Query& q, LookupPolicy policy) {
    for (double v : {q.speedMps, q.betaRad, q.rideHeightM, q.pitchRad, q.rollRad})
        if (!std::isfinite(v))
            throw std::domain_error("aeromap: non-finite query");
    const auto& d = m.validity;
    const auto outside = [](double x, const Range& r) { return x < r.lo || x > r.hi; };
    Lookup out;
    double speed = q.speedMps, beta = q.betaRad, ride = q.rideHeightM;
    if (policy == LookupPolicy::Scientific) {
        if (q.pitchRad != 0.0 || q.rollRad != 0.0)
            throw std::domain_error("aeromap: non-zero attitude requires a map with attitude axes");
        if (outside(speed, d.speedMps) || outside(beta, d.betaRad) || outside(ride, d.rideHeightM) ||
            outside(q.pitchRad, d.pitchRad) || outside(q.rollRad, d.rollRad))
            throw std::domain_error("aeromap: query outside declared validity domain (scientific mode rejects extrapolation)");
    } else {
        speed = clampInto(speed, d.speedMps, SpeedClamped, out.warnings);
        beta = clampInto(beta, d.betaRad, BetaClamped, out.warnings);
        ride = clampInto(ride, d.rideHeightM, RideHeightClamped, out.warnings);
        if (outside(q.pitchRad, d.pitchRad) || outside(q.rollRad, d.rollRad))
            out.warnings |= AttitudeOutsideValidity; // no attitude axis to clamp
    }
    const auto [i, u] = locate(m.speedAxisMps, speed);
    const auto [j, v] = locate(m.betaAxisRad, beta);
    const auto [k, w] = locate(m.rideHeightAxisM, ride);
    const std::size_t nb = m.betaAxisRad.size(), nh = m.rideHeightAxisM.size();
    auto& c = out.coefficients;
    for (int a = 0; a < 2; ++a)
        for (int b = 0; b < 2; ++b)
            for (int e = 0; e < 2; ++e) {
                const double weight = (a ? u : 1 - u) * (b ? v : 1 - v) * (e ? w : 1 - w);
                const auto& n = m.coefficients[((i + a) * nb + (j + b)) * nh + (k + e)];
                c.cx += weight * n.cx;
                c.cy += weight * n.cy;
                c.cz += weight * n.cz;
                c.cmx += weight * n.cmx;
                c.cmy += weight * n.cmy;
                c.cmz += weight * n.cmz;
            }
    return out;
}

BodyWrench bodyWrench(const AeroMap& m, const Coefficients& c, double rho, double speed) {
    const double qa = 0.5 * rho * speed * speed * m.referenceAreaM2;
    BodyWrench out;
    out.forceN = {qa * c.cx, qa * c.cy, qa * c.cz};
    const double ql = qa * m.referenceLengthM;
    const auto& r = m.momentReferencePointBodyM;
    const auto& f = out.forceN;
    out.momentAtCgNm = {ql * c.cmx + (r[1] * f[2] - r[2] * f[1]),
                        ql * c.cmy + (r[2] * f[0] - r[0] * f[2]),
                        ql * c.cmz + (r[0] * f[1] - r[1] * f[0])};
    return out;
}

void validateStage(const StageAeroMap& m) {
    if (m.schema != "aeromap-component-cell-2")
        throw std::invalid_argument("stage aeromap: unknown schema " + m.schema);
    if (m.consumerContract != "ComponentAeroStageProvider")
        throw std::invalid_argument("stage aeromap: unexpected consumer contract " + m.consumerContract);
    if (m.scientificState != "unvalidated")
        throw std::invalid_argument("stage aeromap: this build cannot accept a validated scientific state");
    if (!isKnownProvenance(m.provenance))
        throw std::invalid_argument("stage aeromap: unknown provenance " + m.provenance);
    const std::map<std::string, std::string> expectedProvenance = {
        {"CFD", "estimated"}, {"synthetic_fixture", "assumed"}, {"measurement", "measured"}};
    const auto expected = expectedProvenance.find(m.sourceType);
    if (expected == expectedProvenance.end())
        throw std::invalid_argument("stage aeromap: unknown source type " + m.sourceType);
    if (m.provenance != expected->second || m.synthetic != (m.sourceType == "synthetic_fixture"))
        throw std::invalid_argument("stage aeromap: source type/provenance/synthetic flags disagree");
    if (m.qualityStatus != "approved" && m.qualityStatus != "fixture_only" &&
        m.qualityStatus != "PROPOSED_UNFROZEN")
        throw std::invalid_argument("stage aeromap: unknown quality profile status " + m.qualityStatus);
    if (m.mapEligible && (m.qualityStatus != "approved" || m.synthetic))
        throw std::invalid_argument("stage aeromap: mapEligible requires an approved non-synthetic profile");
    if (!(m.referenceAreaM2 > 0) || !(m.referenceLengthM > 0) ||
        !std::isfinite(m.referenceAreaM2) || !std::isfinite(m.referenceLengthM))
        throw std::invalid_argument("stage aeromap: positive reference area/length required");
    for (double v : m.momentReferencePointBodyM)
        if (!std::isfinite(v))
            throw std::invalid_argument("stage aeromap: non-finite moment reference point");
    if (m.axes[0].values.empty() || m.axes[2].values.empty())
        throw std::invalid_argument("stage aeromap: U and h axes must declare values");
    if (m.axes[0].values.front() <= 0 || m.axes[2].values.front() <= 0)
        throw std::invalid_argument("stage aeromap: U and h axes must be positive");
    std::size_t expectedCount = 1, active = 0;
    for (std::size_t axis = 0; axis < stageAxisCount; ++axis) {
        const auto& a = m.axes[axis];
        if (a.values.empty())
            throw std::invalid_argument("stage aeromap: empty axis");
        for (std::size_t i = 0; i < a.values.size(); ++i) {
            if (!std::isfinite(a.values[i]))
                throw std::invalid_argument("stage aeromap: non-finite axis value");
            if (i > 0 && !(a.values[i] > a.values[i - 1]))
                throw std::invalid_argument("stage aeromap: axis values must be strictly increasing");
        }
        if (a.active) {
            if (a.values.size() < 2)
                throw std::invalid_argument("stage aeromap: active axis needs at least two values");
            ++active;
        } else if (a.values.size() != 1) {
            throw std::invalid_argument("stage aeromap: fixed axis needs exactly one value");
        }
        expectedCount *= a.values.size();
    }
    if (active > 3)
        throw std::invalid_argument("stage aeromap: at most three active axes are supported");
    if (m.nodes.size() != expectedCount)
        throw std::invalid_argument("stage aeromap: node lattice incomplete");
    for (std::size_t n = 0; n < m.nodes.size(); ++n) {
        std::size_t remainder = n;
        for (std::size_t axis = stageAxisCount; axis-- > 0;) {
            const auto& a = m.axes[axis];
            const std::size_t index = remainder % a.values.size();
            remainder /= a.values.size();
            if (m.nodes[n].condition[axis] != a.values[index])
                throw std::invalid_argument("stage aeromap: node does not cover the declared lattice in axis-major order");
        }
        const auto& c = m.nodes[n].coefficients;
        for (double v : {c.cx, c.cy, c.cz, c.cmx, c.cmy, c.cmz})
            if (!std::isfinite(v))
                throw std::invalid_argument("stage aeromap: non-finite coefficient");
        if (m.nodes[n].evidenceId.empty())
            throw std::invalid_argument("stage aeromap: node evidence id required");
    }
    for (const auto& [id, sha] : m.artifactSha256) {
        if (id.empty() || sha.size() != 64 || !std::all_of(sha.begin(), sha.end(), [](char ch) {
                return (ch >= '0' && ch <= '9') || (ch >= 'a' && ch <= 'f');
            }))
            throw std::invalid_argument("stage aeromap: invalid artifact sha256 declaration");
    }
}

Lookup lookupStage(const StageAeroMap& m, const std::array<double, stageAxisCount>& condition,
                   LookupPolicy policy) {
    for (double v : condition)
        if (!std::isfinite(v))
            throw std::domain_error("stage aeromap: non-finite query");
    Lookup out;
    std::array<std::size_t, stageAxisCount> start{};
    std::array<double, stageAxisCount> fraction{};
    std::array<bool, stageAxisCount> active{};
    for (std::size_t axis = 0; axis < stageAxisCount; ++axis) {
        const auto& a = m.axes[axis];
        active[axis] = a.active;
        if (!a.active) {
            if (condition[axis] != a.values.front()) {
                if (policy == LookupPolicy::Scientific)
                    throw std::domain_error("stage aeromap: query is off a fixed axis");
                out.warnings |= FixedAxisMismatch;
            }
            start[axis] = 0;
            continue;
        }
        const double lo = a.values.front(), hi = a.values.back();
        double x = condition[axis];
        if (x < lo || x > hi) {
            if (policy == LookupPolicy::Scientific)
                throw std::domain_error("stage aeromap: query outside the declared active axis domain");
            x = std::clamp(x, lo, hi);
            out.warnings |= axis == 0 ? SpeedClamped : axis == 1 ? BetaClamped
                                                   : axis == 2   ? RideHeightClamped
                                                                 : AttitudeOutsideValidity;
        }
        auto upper = std::upper_bound(a.values.begin(), a.values.end(), x);
        std::size_t i = upper == a.values.begin() ? 0 : static_cast<std::size_t>(upper - a.values.begin()) - 1;
        i = std::min(i, a.values.size() - 2);
        start[axis] = i;
        fraction[axis] = (x - a.values[i]) / (a.values[i + 1] - a.values[i]);
    }
    std::size_t combinations = 1;
    for (std::size_t axis = 0; axis < stageAxisCount; ++axis)
        if (active[axis])
            combinations *= 2;
    auto& c = out.coefficients;
    for (std::size_t mask = 0; mask < combinations; ++mask) {
        std::size_t bit = 0;
        std::size_t index = 0;
        double weight = 1;
        bool invalid = false;
        for (std::size_t axis = 0; axis < stageAxisCount; ++axis) {
            const auto& a = m.axes[axis];
            std::size_t offset = 0;
            if (active[axis]) {
                offset = (mask >> bit) & 1u;
                weight *= offset ? fraction[axis] : 1 - fraction[axis];
                ++bit;
            } else if (start[axis] >= a.values.size()) {
                invalid = true;
            }
            index = index * a.values.size() + start[axis] + offset;
        }
        if (invalid)
            continue;
        const auto& n = m.nodes[index];
        c.cx += weight * n.coefficients.cx;
        c.cy += weight * n.coefficients.cy;
        c.cz += weight * n.coefficients.cz;
        c.cmx += weight * n.coefficients.cmx;
        c.cmy += weight * n.coefficients.cmy;
        c.cmz += weight * n.coefficients.cmz;
    }
    return out;
}

} // namespace vehicle::aero
