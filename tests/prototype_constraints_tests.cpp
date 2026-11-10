#include "vehicle/prototype_constraints.hpp"
#include "vehicle/common/sha256.hpp"
#include <cmath>
#include <iostream>
#include <limits>

using namespace vehicle::prototype;
using namespace vehicle::component;
namespace {
void require(bool ok, const char* message) {
    if (!ok)
        throw std::runtime_error(message);
}
void near(double actual, double expected) {
    require(std::isfinite(actual) && std::abs(actual - expected) / std::max(1., std::abs(expected)) <= 1e-10, "independent analytic value mismatch");
}
CatalogParameter input(double value, std::string unit) {
    SourceRecord s;
    s.source = Source::Assumed;
    s.sourceReference = "REQ-038.4 original task10 mathematical fixture";
    s.sourceHash = vehicle::common::sha256("task10 original assumed fixture, not measured/OEM");
    s.applicableIdentity = "flat";
    s.sourceVersion = "1";
    s.originalUnits = unit;
    s.siUnits = unit;
    s.conversionReference = "identity SI";
    s.frame = "B";
    s.referencePoint = "declared particle/contact";
    s.quantityDefinition = "explicit fixture scalar";
    s.extractionDate = "2026-11-10";
    s.licenseStatus = "original fixture";
    s.uncertainty = "exact mathematical input";
    s.domainReference = "flat/1";
    s.valueRangeSI = {{-1e300, 1e300}};
    return {unit, {value, s}};
}
FlatAccelerationScenario scenario(double v = 0, double a = 2, double t = 5) {
    return {"flat", "constant mass; straight forward particle; no lift/rotation/assistance; explicit R only",
            input(1000, "kg"), input(v, "m/s"), input(a, "m/s^2"), input(t, "s"), input(0, "1"), input(0, "m/s"), input(0, "N"), ResistanceCoverage::Complete};
}
WheelCapacity capacity() {
    AdhesionAssumptions h;
    h.loadBasis = "prescribed maintained supports, zero-height particle; Coulomb circle";
    h.activeContacts = std::array<bool, 4>{true, true, true, true};
    for (int i = 0; i < 4; ++i) {
        h.normalLoadsN[i] = input(2500, "N");
        h.friction[i] = input(.2, "1");
        h.lateralForcesN[i] = input(0, "N");
    }
    return {TangentEffort::Propulsion, input(2000, "N"), input(20000, "W"), input(50000, "J"), h};
}
void analyticBounds() {
    // N01-N06 hand derivations predate implementation; reference.md N07/N08
    // are nonflat particle identities, deliberately outside this public domain.
    struct Row {
        double v, a, t, v1, s, f, p0, p1, peak, absorb, energy;
    };
    const Row rows[] = {{0, 2, 5, 10, 25, 2000, 0, 20000, 20000, 0, 50000},
                        {5, 1, 5, 10, 37.5, 1000, 5000, 10000, 10000, 0, 37500},
                        {10, 0, 5, 10, 50, 0, 0, 0, 0, 0, 0},
                        {0, 0, 5, 0, 0, 0, 0, 0, 0, 0, 0},
                        {10, -2, 5, 0, 25, -2000, -20000, 0, 0, 20000, -50000},
                        {10, 2, 0, 10, 0, 2000, 20000, 20000, 20000, 0, 0}};
    for (const auto& r : rows) {
        auto c = capacity();
        if (r.a < 0)
            c.effort = TangentEffort::Braking;
        const auto result = evaluateNecessary(scenario(r.v, r.a, r.t), c);
        require(result.execution == ConstraintExecution::Complete && result.demand.has_value(), "valid analytic execution");
        const auto& d = *result.demand;
        near(d.finalSpeedMps, r.v1);
        near(d.distanceM, r.s);
        near(d.tangentForceN, r.f);
        near(d.initialPowerW, r.p0);
        near(d.finalPowerW, r.p1);
        near(d.peakSupplyW, r.peak);
        near(d.peakAbsorptionW, r.absorb);
        near(d.deltaKJ, r.energy);
        near(d.deltaUJ, 0);
        near(d.knownLossJ, 0);
        near(d.wheelWorkJ, r.energy);
        if (r.t == 0)
            require(!d.averagePowerW, "snapshot average undefined");
        else
            near(*d.averagePowerW, r.energy / r.t);
        std::cout << "N: " << r.v << ',' << r.a << ',' << r.t << " force=" << d.tangentForceN << " peak=" << d.peakSupplyW << " absorb=" << d.peakAbsorptionW << " work=" << d.wheelWorkJ << '\n';
    }
    auto c = capacity();
    auto s = scenario();
    auto result = evaluateNecessary(s, c);
    for (const auto& r : result.constraints)
        require(r.state == ConstraintState::Pass, "equality passes necessary conditions");
    require(assessConstraints(result.constraints) == ConstraintFeasibility::NotExcluded, "necessary pass never proves feasible");
    near(*result.demand->averagePowerW, 10000);
    c.peakPowerW.data.value = 10000;
    result = evaluateNecessary(s, c);
    require(result.constraints[1].state == ConstraintState::Fail && result.constraints[1].execution == ConstraintExecution::Complete, "average power cannot replace peak");
    require(assessConstraints(result.constraints) == ConstraintFeasibility::Excluded, "valid physical fail excludes");
    c = capacity();
    c.tangentForceN.data.value = 1999;
    c.deliveredEnergyJ.data.value = 49999;
    result = evaluateNecessary(s, c);
    require(result.constraints[0].state == ConstraintState::Fail && result.constraints[2].state == ConstraintState::Fail, "force and energy below bounds fail");
    c = capacity();
    for (auto& mu : c.adhesion->friction)
        mu.data.value = .1;
    result = evaluateNecessary(s, c);
    near(*result.constraints[3].actual, 1000);
    require(result.constraints[3].state == ConstraintState::Fail, "H02 low adhesion");
    c = capacity();
    c.adhesion->activeContacts = std::array<bool, 4>{false, false, true, true};
    for (int i = 0; i < 4; ++i) {
        c.adhesion->normalLoadsN[i].data.value = i < 2 ? 3000 : 2000;
        c.adhesion->friction[i].data.value = .5;
    }
    result = evaluateNecessary(s, c);
    near(*result.constraints[3].actual, 2000);
    require(result.constraints[3].state == ConstraintState::Pass, "H03 driven subset only");
    c = capacity();
    for (auto& fy : c.adhesion->lateralForcesN)
        fy.data.value = 300;
    result = evaluateNecessary(s, c);
    near(*result.constraints[3].actual, 1600);
    require(result.constraints[3].state == ConstraintState::Fail, "H04 combined cap");
    s.resistanceN.data.value = 100;
    c = capacity();
    result = evaluateNecessary(s, c);
    near(result.demand->tangentForceN, 2100);
    near(result.demand->knownLossJ, 2500);
    near(result.demand->wheelWorkJ, 52500);
}
MetricTarget target() {
    return {"accelerationTime", "s", "flat", "elapsed", "REQ-038.4", TargetDirection::Minimize, TargetComparison::AtMost, input(5, "s").data, {}, true, {}};
}
MetricObservation observed(double value = 5) {
    return {"accelerationTime", "s", "flat", "elapsed", input(value, "s").data, ConstraintExecution::Complete, "", "", "", {}};
}
void unknownRequired() {
    const auto t = target();
    auto o = observed();
    o.scenarioId.clear();
    auto r = evaluateTarget(t, o);
    require(r.state == ConstraintState::Unknown && r.issue == ConstraintIssue::MissingInput, "missing scenario never acceleration pass");
    require(assessConstraints(std::array{r}) == ConstraintFeasibility::Undetermined, "required unknown never feasible");
    for (auto state : {ConstraintExecution::Failed, ConstraintExecution::Cancelled, ConstraintExecution::Partial, ConstraintExecution::Unsupported, ConstraintExecution::InvalidConfiguration}) {
        o = observed(100);
        o.execution = state;
        o.diagnostic = "upstream run not completed";
        r = evaluateTarget(t, o);
        require(r.state == ConstraintState::Unknown && r.execution == state, "execution failure not physical fail or stale result");
    }
    o = observed();
    o.inapplicableBasis = "EV-only capability";
    o.inapplicableReason = "ICE metric unavailable";
    r = evaluateTarget(t, o);
    require(r.state == ConstraintState::Inapplicable && assessConstraints(std::array{r}) == ConstraintFeasibility::Undetermined, "reason cannot bypass required");
    auto optional = t;
    optional.required = false;
    require(evaluateTarget(optional, o).state == ConstraintState::Inapplicable, "reasoned optional inapplicability");
    o.inapplicableReason = " ";
    require(evaluateTarget(optional, o).state == ConstraintState::Unknown, "blank reason rejected");
    auto s = scenario();
    s.initialSpeedMps.data = {};
    auto c = capacity();
    require(evaluateNecessary(s, c).constraints[0].state == ConstraintState::Unknown, "missing initial condition");
    s = scenario();
    s.assumptions.clear();
    require(evaluateNecessary(s, c).issue == ConstraintIssue::MissingInput, "no implicit force assumptions");
    for (double grade : {.75, -.75}) {
        s = scenario();
        s.gradeRiseRun.data.value = grade;
        const auto x = evaluateNecessary(s, c);
        require(x.execution == ConstraintExecution::Unsupported && x.issue == ConstraintIssue::UnsupportedDomain && !x.demand, "typed nonflat unsupported");
    }
    s = scenario();
    s.windMps.data.value = 1;
    require(evaluateNecessary(s, c).execution == ConstraintExecution::Unsupported, "wind assistance unsupported");
    c.adhesion.reset();
    r = evaluateNecessary(scenario(), c).constraints[3];
    require(r.state == ConstraintState::Unknown, "unknown load never inferred");
    auto cost = target();
    cost.metric = "cost";
    cost.unit = "CNY";
    cost.threshold = input(100, "CNY").data;
    cost.costBasis = CatalogPrice{input(100, "CNY").data, "CNY", "2026", "purchase"};
    o = {"cost", "CNY", "flat", "elapsed", input(90, "CNY").data, ConstraintExecution::Complete, "", "", "", {}};
    r = evaluateTarget(cost, o);
    require(r.state == ConstraintState::Unknown && r.issue == ConstraintIssue::MissingInput, "numeric cost without cost basis cannot win cost");
    require(r.diagnostic == "observation.costBasis", "missing cost basis must be diagnosed before reading metadata");
    o.costBasis = CatalogPrice{o.value, "CNY", "2026", "purchase"};
    require(evaluateTarget(cost, o).state == ConstraintState::Pass, "comparable known cost");
    for (int edit = 0; edit < 4; ++edit) {
        auto bad = o;
        if (edit == 0)
            bad.costBasis->currency = "USD";
        if (edit == 1)
            bad.costBasis->year = "2025";
        if (edit == 2)
            bad.costBasis->basis.clear();
        if (edit == 3)
            bad.value.source.reset();
        require(evaluateTarget(cost, bad).state == ConstraintState::Unknown, "price metadata missing/incomparable cannot win");
    }
    std::cout << "required unknown / missing cost / missing scenario / typed unsupported exercised\n";
}
void targetStates() {
    auto t = target();
    require(evaluateTarget(t, observed()).state == ConstraintState::Pass, "inclusive at most equality");
    require(evaluateTarget(t, observed(6)).state == ConstraintState::Fail, "completed physical fail");
    t.direction = TargetDirection::Maximize;
    t.comparison = TargetComparison::AtLeast;
    require(evaluateTarget(t, observed(6)).state == ConstraintState::Pass, "at least direction");
    t.comparison = TargetComparison::InclusiveRange;
    t.upper = 7;
    for (double v : {5., 7.})
        require(evaluateTarget(t, observed(v)).state == ConstraintState::Pass, "inclusive range endpoints");
    require(evaluateTarget(t, observed(8)).state == ConstraintState::Fail, "range exterior");
    auto o = observed();
    o.unit = "ms";
    require(evaluateTarget(t, o).issue == ConstraintIssue::InvalidUnits, "unit mismatch");
    t = target();
    t.unit.clear();
    require(evaluateTarget(t, observed()).execution == ConstraintExecution::InvalidConfiguration, "missing target units rejected");
    t = target();
    t.threshold.source->source = Source::Measured;
    require(evaluateTarget(t, observed()).issue == ConstraintIssue::MissingSource, "target must be assumed user requirement");
    t = target();
    o = observed();
    o.scenarioId = "other";
    require(evaluateTarget(t, o).issue == ConstraintIssue::ScenarioMismatch, "scenario binding");
    o = observed();
    o.statistic = "peak";
    require(evaluateTarget(t, o).state == ConstraintState::Unknown, "statistic binding");
    const auto valid = evaluateTarget(t, observed());
    require(assessConstraints(std::array{valid}) == ConstraintFeasibility::Feasible, "complete required observed metric feasible");
    require(assessConstraints({}) == ConstraintFeasibility::Undetermined, "empty assessment not feasible");
    for (auto provenance : {Source::OfficialSpec, Source::Measured, Source::Estimated, Source::Assumed, Source::Calibrated}) {
        o = observed();
        o.value.source->source = provenance;
        if (provenance == Source::Calibrated)
            o.value.source->calibration = CalibrationRecord{"independent fit", "fit", vehicle::common::sha256("fit"), {"fit-run"}, "holdout", vehicle::common::sha256("holdout"), {"holdout-run"}};
        require(evaluateTarget(t, o).state == ConstraintState::Pass, "five accepted observation provenances");
    }
}
void invalidInputs() {
    for (double value : {std::numeric_limits<double>::quiet_NaN(), std::numeric_limits<double>::infinity(), -std::numeric_limits<double>::infinity()}) {
        auto s = scenario();
        s.massKg.data.value = value;
        require(evaluateNecessary(s, capacity()).execution == ConstraintExecution::InvalidConfiguration, "nonfinite input refused");
        auto o = observed(value);
        const auto r = evaluateTarget(target(), o);
        require(r.state == ConstraintState::Unknown && r.execution == ConstraintExecution::Failed, "nonfinite output failed not physical fail");
    }
    for (double mass : {0., -1.}) {
        auto s = scenario();
        s.massKg.data.value = mass;
        require(evaluateNecessary(s, capacity()).issue == ConstraintIssue::InvalidInput, "nonpositive mass refused");
    }
    auto s = scenario(0, 2, -1);
    require(evaluateNecessary(s, capacity()).execution == ConstraintExecution::InvalidConfiguration, "negative duration refused");
    require(evaluateNecessary(scenario(1, -2, 2), capacity()).execution == ConstraintExecution::Unsupported, "reversal unsupported");
    auto c = capacity();
    c.tangentForceN.data.value = -1;
    require(evaluateNecessary(scenario(), c).constraints[0].execution == ConstraintExecution::InvalidConfiguration, "negative capacity refused");
    s = scenario();
    s.massKg.unit = "g";
    require(evaluateNecessary(s, c).issue == ConstraintIssue::InvalidUnits, "no implicit units");
    s = scenario();
    s.massKg.data.source.reset();
    require(evaluateNecessary(s, c).issue == ConstraintIssue::MissingSource, "no implicit provenance");
    s = scenario();
    s.massKg.data.value = 1e300;
    s.accelerationMps2.data.value = 1e300;
    require(evaluateNecessary(s, c).execution == ConstraintExecution::Failed, "derived overflow failed not physical fail");
    c = capacity();
    c.effort = TangentEffort::Braking;
    require(evaluateNecessary(scenario(), c).constraints[0].execution == ConstraintExecution::Unsupported, "braking capacity not drive supply");
    s = scenario(10, -2, 5);
    s.resistanceCoverage = ResistanceCoverage::NonnegativeAdditionalLosses;
    require(evaluateNecessary(s, c).execution == ConstraintExecution::Unsupported, "unknown additional losses cannot establish absorption lower bound");
    s = scenario();
    s.resistanceCoverage.reset();
    require(evaluateNecessary(s, c).issue == ConstraintIssue::MissingInput, "loss coverage must be explicit");
    c = capacity();
    c.adhesion->normalLoadsN[0].data.value = -1;
    require(evaluateNecessary(scenario(), c).constraints[3].execution == ConstraintExecution::InvalidConfiguration, "negative normal load refused");
    c = capacity();
    c.adhesion->friction[0].data.value = -.1;
    require(evaluateNecessary(scenario(), c).constraints[3].execution == ConstraintExecution::InvalidConfiguration, "negative friction refused");
    c = capacity();
    for (auto& n : c.adhesion->normalLoadsN)
        n.data.value = 0;
    require(evaluateNecessary(scenario(), c).constraints[3].state == ConstraintState::Fail, "zero load cannot support traction");
    s = scenario();
    s.resistanceN.data.value = -1;
    require(evaluateNecessary(s, c).execution == ConstraintExecution::InvalidConfiguration, "negative resistance refused");
}
} // namespace
int main(int argc, char** argv) {
    if (argc != 2)
        return 2;
    try {
        const std::string name = argv[1];
        if (name == "analytic_bounds")
            analyticBounds();
        else if (name == "unknown_required")
            unknownRequired();
        else if (name == "target_states")
            targetStates();
        else if (name == "invalid_inputs")
            invalidInputs();
        else
            return 2;
        std::cout << "prototype_constraints." << name << " passed\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
