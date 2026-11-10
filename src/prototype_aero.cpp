#include "vehicle/prototype_aero.hpp"
#include "vehicle/common/sha256.hpp"
#include <algorithm>
#include <charconv>
#include <cmath>
#include <set>

namespace vehicle::prototype {
namespace {
void check(bool ok, AeroErrorCode code, const std::string& path, const std::string& reason) {
    if (!ok)
        throw AeroError(code, path, reason);
}
struct Encoding {
    std::string bytes;
    void text(std::string_view s) { bytes += std::to_string(s.size()) + ":" + std::string(s); }
    void number(double n) {
        check(std::isfinite(n), AeroErrorCode::InvalidData, "canonical", "nonfinite number");
        char b[64];
        const auto r = std::to_chars(b, b + sizeof b, n == 0 ? 0 : n, std::chars_format::general, 17);
        check(r.ec == std::errc{}, AeroErrorCode::InvalidData, "canonical", "number encoding");
        text(std::string_view(b, r.ptr));
    }
    template <class T>
    void values(const T& a) {
        for (double x : a)
            number(x);
    }
};
template <class T>
const T& required(const std::optional<T>& v, const std::string& path) {
    check(v.has_value(), AeroErrorCode::MissingData, path, "missing");
    return *v;
}
bool digest(const std::string& s) {
    return s.size() == 64 && std::all_of(s.begin(), s.end(), [](char c) { return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'); });
}
AeroSix normalized(const AeroSix& c, const component::Tensor3& r) {
    AeroSix b{};
    for (std::size_t group = 0; group < 2; ++group)
        for (std::size_t i = 0; i < 3; ++i)
            for (std::size_t j = 0; j < 3; ++j)
                b[group * 3 + i] += r[3 * i + j] * c[group * 3 + j];
    return b;
}
AeroSix iterationMean(const AeroGrid& grid, const component::Tensor3& rotation) {
    const auto fail = [&](bool ok, const std::string& reason) { check(ok, AeroErrorCode::IterationNotEstablished, grid.id, reason); };
    fail(grid.history.size() == 2000, "fixture profile requires 2000 complete outer iterations");
    constexpr AeroSix limits{1e-5, 1e-6, 1e-6, 1e-6, 1e-5, 1e-5};
    std::array<AeroSix, 3> means{};
    AeroSix sourceMean{}, variance{}, trend{};
    for (std::size_t k = 0; k < 2000; ++k) {
        const auto& row = grid.history[k];
        fail(row.iteration == k + 1 && row.outerInitialResidual && row.coefficients && row.inflowKgS && row.netBoundaryKgS, "missing outer residual/load/mass history");
        for (double x : *row.outerInitialResidual)
            fail(std::isfinite(x) && x >= 0, "invalid outer residual");
        for (double x : *row.coefficients)
            fail(std::isfinite(x), "nonfinite coefficient");
        fail(std::isfinite(*row.inflowKgS) && *row.inflowKgS > 0 && std::isfinite(*row.netBoundaryKgS), "invalid boundary mass flux");
        if (k >= 1800) {
            fail(std::abs(*row.netBoundaryKgS) / std::max(*row.inflowKgS, 1e-12) <= 1e-4, "boundary mass imbalance");
            for (std::size_t j = 0; j < 6; ++j) {
                std::array<double, 50> initial{};
                for (std::size_t a = 0; a < 50; ++a) {
                    fail(grid.history[a].outerInitialResidual.has_value(), "missing initial residual");
                    initial[a] = (*grid.history[a].outerInitialResidual)[j];
                }
                std::sort(initial.begin(), initial.end());
                const double r0 = (initial[24] + initial[25]) / 2;
                const double residual = (*row.outerInitialResidual)[j];
                fail(residual <= limits[j] && (r0 <= limits[j] || residual / r0 <= 1e-3), "outer residual convergence failed: component " + std::to_string(j));
                sourceMean[j] += (*row.coefficients)[j] / 200;
            }
        }
        const auto c = normalized(*row.coefficients, rotation);
        const int window = k >= 800 && k < 1000 ? 0 : k >= 1600 && k < 1800 ? 1
                                                  : k >= 1800               ? 2
                                                                            : -1;
        if (window >= 0)
            for (std::size_t j = 0; j < 6; ++j)
                means[window][j] += c[j] / 200;
    }
    for (std::size_t k = 1800; k < 2000; ++k) {
        const auto c = normalized(*grid.history[k].coefficients, rotation);
        for (std::size_t j = 0; j < 6; ++j) {
            variance[j] += (c[j] - means[2][j]) * (c[j] - means[2][j]) / 200;
            trend[j] += (static_cast<double>(k - 1800) - 99.5) * (c[j] - means[2][j]);
        }
    }
    for (std::size_t j = 0; j < 6; ++j) {
        const double scale = std::max({aeroCoefficientScales[j], std::abs(means[0][j]), std::abs(means[1][j]), std::abs(means[2][j])});
        fail(std::abs(means[2][j] - means[0][j]) / scale <= .002 && std::abs(means[2][j] - means[1][j]) / scale <= .002 && std::sqrt(variance[j]) / scale <= .002 && std::abs(trend[j]) * 199 / 666650 / scale <= .002, "six-load stability failed: component " + std::to_string(j));
    }
    return sourceMean;
}
} // namespace
AeroError::AeroError(AeroErrorCode code, std::string path, std::string reason)
    : std::invalid_argument("prototype aero: " + path + ": " + reason), code_(code), path_(std::move(path)) {}
std::string aeroHistoryBytes(const std::vector<AeroIteration>& rows) {
    Encoding e;
    e.text("prototype-outer-sixload-history-1");
    e.number(static_cast<double>(rows.size()));
    for (const auto& row : rows) {
        e.number(row.iteration);
        for (const auto* a : {&row.outerInitialResidual, &row.coefficients}) {
            e.number(a->has_value());
            if (*a)
                e.values(**a);
        }
        for (const auto* x : {&row.inflowKgS, &row.netBoundaryKgS}) {
            e.number(x->has_value());
            if (*x)
                e.number(**x);
        }
    }
    return e.bytes;
}
PrototypeAero::PrototypeAero(AeroDefinition d) : definition_(std::move(d)) {
    auto& m = definition_;
    check(m.nodes.size() > 0 && m.nodes.size() <= 128, AeroErrorCode::InvalidData, "nodes", "empty or oversized map (128-node bound)");
    const auto rotation = required(m.sourceToBody, "sourceToBody");
    std::vector<std::array<AeroSix, 3>> means;
    for (const auto& node : m.nodes) {
        std::array<AeroSix, 3> a{};
        for (std::size_t g = 0; g < 3; ++g)
            a[g] = iterationMean(node.grids[g], rotation);
        means.push_back(a);
    }
    for (std::size_t n = 0; n < m.nodes.size(); ++n) {
        const auto& grids = m.nodes[n].grids;
        AeroSix error{};
        for (std::size_t g = 0; g < 3; ++g) {
            check(grids[g].cellSizeM && std::isfinite(*grids[g].cellSizeM) && *grids[g].cellSizeM > 0, AeroErrorCode::GridNotQualified, grids[g].id, "missing positive refinement size");
            if (g)
                check(*grids[g - 1].cellSizeM > *grids[g].cellSizeM, AeroErrorCode::GridNotQualified, grids[g].id, "three distinct ordered grids required");
            check(!grids[g].familyId.empty() && grids[g].familyId == grids[0].familyId && grids[g].configurationSha256 == m.configurationSha256, AeroErrorCode::GridNotQualified, grids[g].id, "mixed family or configuration");
        }
        const auto middle = normalized(means[n][1], rotation), fine = normalized(means[n][2], rotation);
        for (std::size_t j = 0; j < 6; ++j) {
            error[j] = std::abs(middle[j] - fine[j]) / std::max(std::abs(fine[j]), aeroCoefficientScales[j]);
            check(error[j] <= .02, AeroErrorCode::GridNotQualified, m.nodes[n].id, "last difference >2%: component " + std::to_string(j));
        }
        coefficients_.push_back(means[n][2]);
        gridDifferences_.push_back(error);
    }
    for (double x : rotation)
        check(std::isfinite(x), AeroErrorCode::InvalidFrame, "sourceToBody", "nonfinite rotation");
    for (std::size_t i = 0; i < 3; ++i)
        for (std::size_t j = 0; j < 3; ++j) {
            double dot = 0;
            for (std::size_t k = 0; k < 3; ++k)
                dot += rotation[k * 3 + i] * rotation[k * 3 + j];
            check(std::abs(dot - (i == j ? 1 : 0)) <= 1e-10, AeroErrorCode::InvalidFrame, "sourceToBody", "nonorthogonal rotation");
        }
    const auto& r = rotation;
    const double det = r[0] * (r[4] * r[8] - r[5] * r[7]) - r[1] * (r[3] * r[8] - r[5] * r[6]) + r[2] * (r[3] * r[7] - r[4] * r[6]);
    check(std::abs(det - 1) <= 1e-10, AeroErrorCode::InvalidFrame, "sourceToBody", "proper rotation required");
    check(m.units == "SI;m;rad;m/s;kg/m3;m2;m2/s;dimensionless", AeroErrorCode::InvalidUnits, "units", "explicit SI contract required");
    Encoding e;
    for (const auto* s : {&m.schema, &m.modelId, &m.version, &m.geometrySha256, &m.configurationSha256, &m.qualityProfile, &m.units, &m.referencePointId, &m.heightPointId}) {
        check(!s->empty(), AeroErrorCode::MissingData, "metadata", "missing identity or reference point");
        e.text(*s);
    }
    check(m.schema == aeroSchema, AeroErrorCode::InvalidData, "schema", "unsupported version");
    check(m.referencePointId != "G", AeroErrorCode::InvalidFrame, "referencePointId", "total CG is not body fixed");
    std::size_t count = 1;
    for (const auto& axis : m.axes) {
        check(!axis.empty() && axis.size() <= 4096 / count, AeroErrorCode::InvalidData, "axes", "missing or oversized lattice");
        count *= axis.size();
        e.number(static_cast<double>(axis.size()));
        for (std::size_t i = 0; i < axis.size(); ++i) {
            check(std::isfinite(axis[i]) && (!i || axis[i] > axis[i - 1]), AeroErrorCode::InvalidData, "axes", "finite strictly increasing axes required");
            e.number(axis[i]);
        }
    }
    check(m.axes[0].front() > 0 && m.axes[2].front() > 0, AeroErrorCode::InvalidData, "axes", "positive speed and height required");
    check(count == m.nodes.size(), AeroErrorCode::OutsideCell, "nodes", "incomplete lattice");
    for (const auto* v : {&m.densityKgM3, &m.kinematicViscosityM2S, &m.areaM2, &m.lengthM}) {
        const double x = required(*v, "reference quantities");
        check(std::isfinite(x) && x > 0, AeroErrorCode::InvalidData, "reference quantities", "positive SI quantity required");
        e.number(x);
    }
    const double rate = required(m.maxReducedAngularRate, "angular rate domain");
    check(std::isfinite(rate) && rate >= 0 && rate <= .02, AeroErrorCode::InvalidData, "angular rate domain", "outside explicit assumed-small-rate-1 capability");
    e.number(rate);
    e.values(rotation);
    for (const auto* v : {&m.sourceOriginBodyM, &m.referencePointSourceM, &m.heightPointBodyM})
        e.values(required(*v, "point metadata"));
    pointBodyM_ = *m.sourceOriginBodyM;
    for (std::size_t i = 0; i < 3; ++i)
        for (std::size_t j = 0; j < 3; ++j)
            pointBodyM_[i] += rotation[3 * i + j] * (*m.referencePointSourceM)[j];
    const auto& s = m.source;
    check(s.frame == "explicit_RH_source", AeroErrorCode::InvalidFrame, "source.frame", "unknown frame convention");
    for (const auto* v : {&s.sourceReference, &s.sourceHash, &s.applicableIdentity, &s.sourceVersion, &s.originalUnits, &s.siUnits, &s.conversionReference, &s.frame, &s.referencePoint, &s.quantityDefinition, &s.extractionDate, &s.licenseStatus, &s.uncertainty, &s.domainReference}) {
        check(!v->empty(), AeroErrorCode::MissingData, "source", "missing provenance field");
        e.text(*v);
    }
    e.text(s.fixedConstraint);
    e.number(static_cast<double>(s.valueRangeSI.size()));
    for (auto range : s.valueRangeSI) {
        e.number(range.lo);
        e.number(range.hi);
        check(range.lo <= range.hi, AeroErrorCode::InvalidData, "source.range", "reversed range");
    }
    check(s.applicableIdentity == m.modelId && s.sourceVersion == m.version && s.siUnits == m.units && s.referencePoint == m.referencePointId, AeroErrorCode::IdentityMismatch, "source", "model/version/unit/reference mismatch");
    check(digest(s.sourceHash) && !m.sourceBytes.empty() && m.sourceBytes.size() <= 16 * 1024 * 1024 && common::sha256(m.sourceBytes) == s.sourceHash, AeroErrorCode::HashMismatch, "sourceBytes", "source bytes do not match SHA256");
    check(digest(m.geometrySha256) && digest(m.configurationSha256), AeroErrorCode::HashMismatch, "geometry/configuration", "SHA256 required");
    std::set<std::string> nodeIds, gridIds;
    for (const auto& node : m.nodes) {
        check(!node.id.empty() && nodeIds.insert(node.id).second, AeroErrorCode::InvalidData, "node.id", "duplicate/missing ID");
        e.text(node.id);
        std::size_t index = &node - m.nodes.data();
        for (std::size_t a = 6; a-- > 0;) {
            check(node.condition[a] == m.axes[a][index % m.axes[a].size()], AeroErrorCode::OutsideCell, node.id, "missing or misplaced lattice corner");
            index /= m.axes[a].size();
        }
        e.values(node.condition);
        for (const auto& grid : node.grids) {
            check(!grid.id.empty() && gridIds.insert(grid.id).second, AeroErrorCode::InvalidData, "grid.id", "duplicate/missing ID");
            const auto history = aeroHistoryBytes(grid.history);
            check(digest(grid.historySha256) && common::sha256(history) == grid.historySha256, AeroErrorCode::HashMismatch, grid.id, "history digest mismatch");
            e.text(grid.id);
            e.text(grid.familyId);
            e.text(grid.configurationSha256);
            e.text(grid.historySha256);
            e.number(*grid.cellSizeM);
        }
    }
    const auto kind = required(m.dataKind, "dataKind");
    check(kind == AeroDataKind::AssumedFixture && s.source == component::Source::Assumed && !s.calibration && m.qualityProfile == aeroFixtureProfile, AeroErrorCode::QualityProfileUnapproved, "qualityProfile", "real-source approval unavailable; only original assumed fixture profile admitted");
    e.number(static_cast<double>(kind));
    e.text(component::sourceName(*s.source));
    canonical_ = std::move(e.bytes);
    hash_ = common::sha256(canonical_);
}
} // namespace vehicle::prototype
