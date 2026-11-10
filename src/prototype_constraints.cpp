#include "vehicle/prototype_constraints.hpp"
#include <algorithm>
#include <cmath>

namespace vehicle::prototype {
namespace {
struct Problem {
    ConstraintExecution execution;
    ConstraintIssue issue;
    std::string diagnostic;
};
[[noreturn]] void invalid(ConstraintIssue issue, std::string path) {
    throw Problem{ConstraintExecution::InvalidConfiguration, issue, std::move(path)};
}
void present(std::string_view text, std::string path) {
    if (text.find_first_not_of(" \t\r\n") == std::string_view::npos)
        throw Problem{ConstraintExecution::Complete, ConstraintIssue::MissingInput, std::move(path)};
}
void finite(double value, std::string path) {
    if (!std::isfinite(value))
        invalid(ConstraintIssue::InvalidInput, std::move(path));
}
bool hashValid(const std::string& hash) {
    return hash.size() == 64 && hash != std::string(64, '0') && std::all_of(hash.begin(), hash.end(), [](char c) { return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'); });
}
double scalar(const CatalogParameter& parameter, std::string_view unit, std::string path) {
    if (parameter.unit != unit)
        invalid(ConstraintIssue::InvalidUnits, path + ".unit");
    const auto& p = parameter.data;
    if (!p.value)
        throw Problem{ConstraintExecution::Complete, ConstraintIssue::MissingInput, path + ".value"};
    finite(*p.value, path);
    if (!p.source || !p.source->source)
        invalid(ConstraintIssue::MissingSource, path + ".source");
    const auto& s = *p.source;
    switch (*s.source) {
    case component::Source::OfficialSpec:
    case component::Source::Measured:
    case component::Source::Estimated:
    case component::Source::Assumed:
        break;
    case component::Source::Calibrated:
        if (!s.calibration)
            invalid(ConstraintIssue::MissingSource, path + ".calibration");
        break;
    default:
        invalid(ConstraintIssue::MissingSource, path + ".provenance");
    }
    for (const auto* text : {&s.sourceReference, &s.applicableIdentity, &s.sourceVersion, &s.originalUnits, &s.conversionReference, &s.frame, &s.referencePoint, &s.quantityDefinition, &s.extractionDate, &s.licenseStatus, &s.uncertainty, &s.domainReference})
        if (text->find_first_not_of(" \t\r\n") == std::string::npos)
            invalid(ConstraintIssue::MissingSource, path + ".source metadata");
    if (s.siUnits != unit)
        invalid(ConstraintIssue::InvalidUnits, path + ".source.siUnits");
    if (!hashValid(s.sourceHash))
        invalid(ConstraintIssue::MissingSource, path + ".sourceHash");
    if (s.valueRangeSI.size() != 1)
        invalid(ConstraintIssue::MissingSource, path + ".valueRangeSI");
    const auto range = s.valueRangeSI.front();
    finite(range.lo, path + ".range.lo");
    finite(range.hi, path + ".range.hi");
    if (range.lo > range.hi || (range.lo == range.hi && s.fixedConstraint.empty()))
        invalid(ConstraintIssue::InvalidInput, path + ".range");
    if (*p.value < range.lo || *p.value > range.hi)
        throw Problem{ConstraintExecution::Unsupported, ConstraintIssue::UnsupportedDomain, path + ".source domain"};
    if (s.calibration) {
        const auto& c = *s.calibration;
        if (c.method.empty() || c.calibrationGroup.empty() || c.holdoutGroup.empty() || !hashValid(c.calibrationHash) || !hashValid(c.holdoutHash) || c.calibrationRuns.empty() || c.holdoutRuns.empty())
            invalid(ConstraintIssue::MissingSource, path + ".calibration");
        if (c.calibrationGroup == c.holdoutGroup || c.calibrationHash == c.holdoutHash)
            invalid(ConstraintIssue::InvalidInput, path + ".calibration overlap");
        for (const auto& run : c.calibrationRuns)
            if (run.empty() || std::find(c.holdoutRuns.begin(), c.holdoutRuns.end(), run) != c.holdoutRuns.end())
                invalid(ConstraintIssue::InvalidInput, path + ".calibration overlap");
        for (const auto& run : c.holdoutRuns)
            if (run.empty())
                invalid(ConstraintIssue::MissingSource, path + ".holdout run");
    }
    return *p.value;
}
void nonnegative(double value, std::string path) {
    if (value < 0)
        invalid(ConstraintIssue::InvalidInput, std::move(path));
}
void failure(ConstraintResult& result, const Problem& problem) {
    result.state = ConstraintState::Unknown;
    result.execution = problem.execution;
    result.issue = problem.issue;
    result.diagnostic = problem.diagnostic;
    result.actual.reset();
    result.limit.reset();
}
void costCheck(const CatalogPrice& price, double amount, std::string_view unit) {
    present(price.currency, "price.currency");
    present(price.year, "price.year");
    present(price.basis, "price.basis");
    if (price.currency != unit || price.year.size() != 4 || !std::all_of(price.year.begin(), price.year.end(), [](char c) { return c >= '0' && c <= '9'; }))
        invalid(ConstraintIssue::InvalidUnits, "price currency/year");
    nonnegative(amount, "price.amount");
    if (scalar({price.currency, price.amount}, price.currency, "price.amount") != amount)
        invalid(ConstraintIssue::InvalidInput, "price amount conflicts with metric");
}
ConstraintResult bound(std::string id, const CatalogParameter& capacity, double demand, std::string_view unit) {
    ConstraintResult r;
    r.id = std::move(id);
    r.necessaryOnly = true;
    try {
        const double available = scalar(capacity, unit, r.id);
        nonnegative(available, r.id);
        r.actual = available;
        r.limit = demand;
        r.state = available >= demand ? ConstraintState::Pass : ConstraintState::Fail;
        r.diagnostic = "necessary capacity bound only";
    } catch (const Problem& p) {
        failure(r, p);
    }
    return r;
}
AnalyticDemand demandFor(const FlatAccelerationScenario& s) {
    present(s.id, "scenario.id");
    present(s.assumptions, "scenario.assumptions");
    if (!s.resistanceCoverage)
        throw Problem{ConstraintExecution::Complete, ConstraintIssue::MissingInput, "scenario.resistanceCoverage"};
    switch (*s.resistanceCoverage) {
    case ResistanceCoverage::NonnegativeAdditionalLosses:
    case ResistanceCoverage::Complete:
        break;
    default:
        invalid(ConstraintIssue::InvalidInput, "scenario.resistanceCoverage");
    }
    const double mass = scalar(s.massKg, "kg", "massKg"), v0 = scalar(s.initialSpeedMps, "m/s", "initialSpeedMps"), a = scalar(s.accelerationMps2, "m/s^2", "accelerationMps2"), t = scalar(s.durationS, "s", "durationS");
    const double grade = scalar(s.gradeRiseRun, "1", "gradeRiseRun"), wind = scalar(s.windMps, "m/s", "windMps"), resistance = scalar(s.resistanceN, "N", "resistanceN");
    if (mass <= 0)
        invalid(ConstraintIssue::InvalidInput, "massKg must be positive");
    nonnegative(v0, "initialSpeedMps");
    nonnegative(t, "durationS");
    nonnegative(resistance, "resistanceN");
    if (grade != 0 || wind != 0)
        throw Problem{ConstraintExecution::Unsupported, ConstraintIssue::UnsupportedDomain, "only flat road, zero wind admitted"};
    AnalyticDemand d{};
    const double dv = a * t;
    d.finalSpeedMps = v0 + dv;
    d.distanceM = (v0 / 2 + d.finalSpeedMps / 2) * t;
    d.tangentForceN = mass * a + resistance;
    d.initialPowerW = d.tangentForceN * v0;
    d.finalPowerW = d.tangentForceN * d.finalSpeedMps;
    d.peakSupplyW = std::max({0., d.initialPowerW, d.finalPowerW});
    d.peakAbsorptionW = std::max({0., -d.initialPowerW, -d.finalPowerW});
    // Factored deltaK avoids subtracting two nearly equal squared speeds.
    d.deltaKJ = mass * dv * (v0 / 2 + d.finalSpeedMps / 2);
    d.deltaUJ = 0;
    d.knownLossJ = resistance * d.distanceM;
    d.wheelWorkJ = d.deltaKJ + d.deltaUJ + d.knownLossJ;
    if (t > 0)
        d.averagePowerW = d.initialPowerW / 2 + d.finalPowerW / 2;
    for (double x : {dv, d.finalSpeedMps, d.distanceM, d.tangentForceN, d.initialPowerW, d.finalPowerW, d.peakSupplyW, d.peakAbsorptionW, d.deltaKJ, d.knownLossJ, d.wheelWorkJ})
        if (!std::isfinite(x))
            throw Problem{ConstraintExecution::Failed, ConstraintIssue::ComputationFailed, "analytic overflow"};
    if (d.finalSpeedMps < 0)
        throw Problem{ConstraintExecution::Unsupported, ConstraintIssue::UnsupportedDomain, "trajectory reverses direction"};
    if (d.tangentForceN < 0 && *s.resistanceCoverage != ResistanceCoverage::Complete)
        throw Problem{ConstraintExecution::Unsupported, ConstraintIssue::UnsupportedDomain, "absorption bound requires complete resistance accounting"};
    return d;
}
ConstraintResult adhesionBound(const AdhesionAssumptions& h, double demand) {
    ConstraintResult r;
    r.id = "adhesion";
    r.necessaryOnly = true;
    try {
        present(h.loadBasis, "adhesion.loadBasis");
        if (!h.activeContacts)
            throw Problem{ConstraintExecution::Complete, ConstraintIssue::MissingInput, "adhesion.activeContacts"};
        double cap = 0;
        for (std::size_t i = 0; i < 4; ++i) {
            const auto path = "adhesion.contact[" + std::to_string(i) + "]";
            const double n = scalar(h.normalLoadsN[i], "N", path + ".load"), mu = scalar(h.friction[i], "1", path + ".mu"), fy = scalar(h.lateralForcesN[i], "N", path + ".lateral");
            nonnegative(n, path + ".load");
            nonnegative(mu, path + ".mu");
            const double friction = mu * n, lateral = std::abs(fy);
            if (!std::isfinite(friction))
                throw Problem{ConstraintExecution::Failed, ConstraintIssue::ComputationFailed, path + ".cap overflow"};
            if (lateral > friction) {
                r.state = ConstraintState::Fail;
                r.diagnostic = path + " lateral demand exceeds friction circle";
                return r;
            }
            if ((*h.activeContacts)[i] && friction > 0)
                cap += friction * std::sqrt((1 - lateral / friction) * (1 + lateral / friction));
        }
        if (!std::isfinite(cap))
            throw Problem{ConstraintExecution::Failed, ConstraintIssue::ComputationFailed, "adhesion sum overflow"};
        r.actual = cap;
        r.limit = demand;
        r.state = cap >= demand ? ConstraintState::Pass : ConstraintState::Fail;
        r.diagnostic = "prescribed-load necessary friction-circle cap only";
    } catch (const Problem& p) {
        failure(r, p);
    }
    return r;
}
} // namespace
ConstraintResult evaluateTarget(const MetricTarget& t, const MetricObservation& o) {
    ConstraintResult r;
    r.id = t.metric;
    r.required = t.required;
    try {
        if (t.unit.find_first_not_of(" \t\r\n") == std::string::npos)
            invalid(ConstraintIssue::InvalidUnits, "target.unit");
        present(t.metric, "target.metric");
        present(t.scenarioId, "target.scenarioId");
        present(t.statistic, "target.statistic");
        present(t.requirementReference, "target.requirementReference");
        if (!t.direction || !t.comparison)
            invalid(ConstraintIssue::InvalidInput, "target direction/comparison missing");
        switch (*t.direction) {
        case TargetDirection::Minimize:
        case TargetDirection::Maximize:
            break;
        default:
            invalid(ConstraintIssue::InvalidInput, "target.direction");
        }
        const double threshold = scalar({t.unit, t.threshold}, t.unit, "target.threshold");
        if (*t.threshold.source->source != component::Source::Assumed)
            invalid(ConstraintIssue::MissingSource, "target must be assumed user requirement");
        switch (*t.comparison) {
        case TargetComparison::AtMost:
        case TargetComparison::AtLeast:
            if (t.upper)
                invalid(ConstraintIssue::InvalidInput, "upper only allowed for range");
            break;
        case TargetComparison::InclusiveRange:
            if (!t.upper)
                invalid(ConstraintIssue::InvalidInput, "range upper missing");
            finite(*t.upper, "target.upper");
            if (*t.upper < threshold || *t.upper > t.threshold.source->valueRangeSI.front().hi)
                invalid(ConstraintIssue::InvalidInput, "target.upper outside range");
            break;
        default:
            invalid(ConstraintIssue::InvalidInput, "target.comparison");
        }
        if (t.metric == "cost") {
            if (!t.costBasis)
                throw Problem{ConstraintExecution::Complete, ConstraintIssue::MissingInput, "target.costBasis"};
            costCheck(*t.costBasis, threshold, t.unit);
        }
        if (o.execution != ConstraintExecution::Complete) {
            r.execution = o.execution;
            r.issue = ConstraintIssue::ComputationFailed;
            r.diagnostic = o.diagnostic.empty() ? "upstream evaluation incomplete" : o.diagnostic;
            return r;
        }
        present(o.metric, "observation.metric");
        present(o.scenarioId, "observation.scenarioId");
        present(o.statistic, "observation.statistic");
        if (o.metric != t.metric || o.scenarioId != t.scenarioId || o.statistic != t.statistic)
            throw Problem{ConstraintExecution::Complete, ConstraintIssue::ScenarioMismatch, "metric/scenario/statistic mismatch"};
        if (o.unit != t.unit)
            invalid(ConstraintIssue::InvalidUnits, "observation.unit");
        if (!o.inapplicableBasis.empty() || !o.inapplicableReason.empty()) {
            present(o.inapplicableBasis, "inapplicable capability/scenario basis");
            present(o.inapplicableReason, "inapplicable reason");
            r.state = ConstraintState::Inapplicable;
            r.diagnostic = o.inapplicableBasis + ": " + o.inapplicableReason;
            return r;
        }
        if (o.value.value && !std::isfinite(*o.value.value))
            throw Problem{ConstraintExecution::Failed, ConstraintIssue::ComputationFailed, "nonfinite observation"};
        const double value = scalar({o.unit, o.value}, o.unit, "observation.value");
        if (t.metric == "cost") {
            if (!o.costBasis)
                throw Problem{ConstraintExecution::Complete, ConstraintIssue::MissingInput, "observation.costBasis"};
            costCheck(*o.costBasis, value, o.unit);
            if (o.costBasis->currency != t.costBasis->currency || o.costBasis->year != t.costBasis->year || o.costBasis->basis != t.costBasis->basis)
                invalid(ConstraintIssue::InvalidUnits, "incomparable currency/year/basis");
        }
        bool passed = false;
        switch (*t.comparison) {
        case TargetComparison::AtMost:
            passed = value <= threshold;
            break;
        case TargetComparison::AtLeast:
            passed = value >= threshold;
            break;
        case TargetComparison::InclusiveRange:
            passed = value >= threshold && value <= *t.upper;
            break;
        }
        r.actual = value;
        r.limit = threshold;
        r.state = passed ? ConstraintState::Pass : ConstraintState::Fail;
    } catch (const Problem& p) {
        failure(r, p);
    }
    return r;
}
ConstraintFeasibility assessConstraints(std::span<const ConstraintResult> results) {
    bool required = false, unknown = false, necessary = false;
    for (const auto& r : results) {
        if (r.required) {
            required = true;
            if (r.state == ConstraintState::Fail && r.execution == ConstraintExecution::Complete)
                return ConstraintFeasibility::Excluded;
            unknown = unknown || r.state != ConstraintState::Pass || r.execution != ConstraintExecution::Complete;
            necessary = necessary || r.necessaryOnly;
        }
        if (r.state == ConstraintState::Inapplicable && r.diagnostic.find_first_not_of(" \t\r\n") == std::string::npos)
            unknown = true;
    }
    if (!required || unknown)
        return ConstraintFeasibility::Undetermined;
    return necessary ? ConstraintFeasibility::NotExcluded : ConstraintFeasibility::Feasible;
}
NecessaryAssessment evaluateNecessary(const FlatAccelerationScenario& s, const WheelCapacity& c) {
    NecessaryAssessment out;
    constexpr std::array<std::string_view, 4> ids{"traction", "power", "energy", "adhesion"};
    for (std::size_t i = 0; i < 4; ++i) {
        out.constraints[i].id = ids[i];
        out.constraints[i].necessaryOnly = true;
    }
    try {
        out.demand = demandFor(s);
        const auto& d = *out.demand;
        if (!c.effort)
            throw Problem{ConstraintExecution::Complete, ConstraintIssue::MissingInput, "capacity.effort"};
        const auto needed = d.tangentForceN < 0 ? TangentEffort::Braking : TangentEffort::Propulsion;
        if (*c.effort != needed)
            throw Problem{ConstraintExecution::Unsupported, ConstraintIssue::UnsupportedDomain, "capacity effort does not match required tangent port"};
        out.constraints[0] = bound("traction", c.tangentForceN, std::abs(d.tangentForceN), "N");
        out.constraints[1] = bound("power", c.peakPowerW, std::max(d.peakSupplyW, d.peakAbsorptionW), "W");
        out.constraints[2] = bound("energy", c.deliveredEnergyJ, std::abs(d.wheelWorkJ), "J");
        if (c.adhesion)
            out.constraints[3] = adhesionBound(*c.adhesion, std::abs(d.tangentForceN));
        else {
            out.constraints[3].issue = ConstraintIssue::MissingInput;
            out.constraints[3].diagnostic = "adhesion load model missing";
        }
        for (const auto& r : out.constraints)
            if (r.execution != ConstraintExecution::Complete) {
                out.execution = r.execution;
                out.issue = r.issue;
                out.diagnostic = r.diagnostic;
                break;
            }
    } catch (const Problem& p) {
        out.execution = p.execution;
        out.issue = p.issue;
        out.diagnostic = p.diagnostic;
        for (auto& r : out.constraints)
            failure(r, p);
    }
    return out;
}
} // namespace vehicle::prototype
