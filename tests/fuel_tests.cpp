#include "vehicle/fuel.hpp"

#include <algorithm>
#include <cmath>
#include <functional>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>
#include <string_view>
#include <type_traits>

namespace {
using namespace vehicle::fuel;

void require(bool ok, const std::string& message) {
    if (!ok)
        throw std::runtime_error(message);
}

// REQ-005 frozen normalized error <= 1e-10, all SI physical scales fixed at 1
// before execution. Oracles never call production conversion/lookup/accounting.
void near(double actual, double expected, const std::string& message) {
    require(std::isfinite(actual) && std::abs(actual - expected) / std::max(1.0, std::abs(expected)) <= 1e-10,
            message + ": actual=" + std::to_string(actual) + " expected=" + std::to_string(expected));
}

template <class Exception, class F>
void throws(F action, const std::string& message) {
    try {
        action();
    } catch (const Exception&) {
        return;
    }
    throw std::runtime_error("expected exception: " + message);
}

Metadata source(std::string units) {
    return {Provenance::Assumed, "DES-002 synthetic fixture; not vehicle data", "S0-test-v1",
            "synthetic-only", units, units, "2026-10-13", "original synthetic fixture",
            "assumed test domain only; no vehicle accuracy claim", "synthetic-v1/no-file"};
}

FuelModelDefinition fixture() {
    // DES-002 independent hand fixture, not EVD-003 or extended demo parameters.
    auto bsfcSource = source("rad/s;N*m;K;kg/J");
    bsfcSource.originalUnits = "rad/s;N*m;K;g/kWh";
    return {"synthetic-config-v1", "synthetic-only", SourcePolicy::Exploratory,
            DeclaredScalar{67, source("rad/s")},
            BsfcMap{{125}, {51.4}, {0.417 / 3600000}, {300, 400}, MapStation::EngineBrakeOutputBeforeExternalAccessories, bsfcSource},
            IdleMap{67, {0, 425, 850}, {0.0003, 0.0007, 0.0012}, {300, 400}, source("rad/s;W;K;kg/s")},
            DfcoRule{{67, 256}, {-8192, 0}, {0, 850}, {300, 400}, true, source("rad/s;W;K;1")}};
}

ExplicitOperatingPoint point() {
    return {0, 125, 125, 48, 350, Mode::FiredCoupled, source("s;rad/s;N*m;K"),
            AccessoryInput{425, AccessoryOwnership::ExternalCrankshaftMechanical, source("W")},
            DfcoControl{true, source("1")}};
}

InitialFuel initial(double kg = 0.093) {
    return {0, kg, source("kg")};
}

AvailableFuel available(const FuelEvaluation& e) {
    const auto* value = std::get_if<AvailableFuel>(&e);
    require(value != nullptr, "fuel must be available");
    return *value;
}

void unavailable(const FuelEvaluation& e, UnavailableReason reason) {
    const auto* value = std::get_if<UnavailableFuel>(&e);
    require(value && value->reason == reason, "exact unavailable reason without numeric value");
}

FuelModelDefinition gridFixture() {
    auto d = fixture();
    d.bsfc = BsfcMap{{100, 150, 200}, {30, 60, 90}, {1e-7, 3e-7, 5e-7, 2e-7, 6e-7, 10e-7, 7e-7, 11e-7, 19e-7}, {300, 400}, MapStation::EngineBrakeOutputBeforeExternalAccessories, source("rad/s;N*m;K;kg/J")};
    return d;
}

ExplicitOperatingPoint gridPoint(double speed, double torque) {
    auto p = point();
    p.engineSpeedRadS = p.shaftSpeedRadS = speed;
    p.shaftTorqueNm = torque;
    p.accessory->powerW = 0;
    return p;
}

void handOracle() {
    auto d = fixture();
    FuelModel model(d);
    d.bsfc->bsfcKgJ[0] = 1; // constructor froze a copy, no live editing
    const auto p = point();
    const auto e = available(model.evaluate(p));
    near(e.shaftPowerW, 6000, "shaft T*omega");
    near(e.enginePowerW, 6425, "mechanical accessory unique path");
    near(e.engineTorqueNm, 51.4, "engine map station torque");
    near(e.fuelRateKgS, 0.417 * 6425 / 3600000, "independent hand mass rate");
    require(e.branch == Branch::Bsfc && e.sources.size() == 4, "BSFC branch and sources");
    require(e.scientificValidation == ScientificValidation::Unvalidated, "never scientific validation");
    FuelLedger ledger(model, initial(), {Mode::FiredCoupled});
    const auto t = ledger.makeHeldTrial(p, 2);
    near(t.deltaFuelKg(), 2 * 0.417 * 6425 / 3600000, "independent held mass");
    near(t.deltaAccessoryEnergyJ(), 850, "held accessory energy");
    ledger.commit(t);
    const auto s = ledger.snapshot();
    near(s.initialFuelKg, 0.093, "explicit inventory");
    near(s.consumedFuelKg, 2 * 0.417 * 6425 / 3600000, "accepted mass");
    near(s.remainingFuelKg, 0.093 - 2 * 0.417 * 6425 / 3600000, "remaining inventory");
    near(s.accessoryEnergyJ, 850, "accessory not also converted to fuel");
}

void bilinear() {
    const FuelModel model(gridFixture());
    const double speeds[]{100, 150, 200}, torques[]{30, 60, 90};
    const double expected[][3]{{1, 3, 5}, {2, 6, 10}, {7, 11, 19}};
    for (int i = 0; i < 3; ++i)
        for (int j = 0; j < 3; ++j)
            near(available(model.evaluate(gridPoint(speeds[i], torques[j]))).fuelRateKgS,
                 expected[i][j] * 1e-7 * speeds[i] * torques[j], "every grid node");
    near(available(model.evaluate(gridPoint(125, 45))).fuelRateKgS,
         (1 + 3 + 2 + 6) * 1e-7 / 4 * 125 * 45, "independent four-corner midpoint");
    near(available(model.evaluate(gridPoint(110, 36))).fuelRateKgS,
         (0.64 * 1 + 0.16 * 3 + 0.16 * 2 + 0.04 * 6) * 1e-7 * 110 * 36, "non-midpoint weights");
    near(available(model.evaluate(gridPoint(175, 75))).fuelRateKgS,
         (6 + 10 + 11 + 19) * 1e-7 / 4 * 175 * 75, "second cell");
    near(available(model.evaluate(gridPoint(125, 90))).fuelRateKgS,
         (5 + 10) * 1e-7 / 2 * 125 * 90, "outer edge");
    near(available(model.evaluate(gridPoint(150, 45))).fuelRateKgS,
         (2 + 6) * 1e-7 / 2 * 150 * 45, "internal edge");
    auto d = gridFixture();
    d.bsfc->speedAxisRadS = {128};
    d.bsfc->torqueAxisNm = {30, 60};
    d.bsfc->bsfcKgJ = {1e-7, 3e-7};
    near(available(FuelModel(d).evaluate(gridPoint(128, 45))).fuelRateKgS, 2e-7 * 128 * 45, "singleton speed axis");
    d.bsfc->speedAxisRadS = {128, 256};
    d.bsfc->torqueAxisNm = {45};
    near(available(FuelModel(d).evaluate(gridPoint(192, 45))).fuelRateKgS, 2e-7 * 192 * 45, "singleton torque axis");
}

void strictDomain() {
    auto d = gridFixture();
    // Powers of two preserve torque one-ULP perturbations through T*omega/omega.
    d.bsfc->speedAxisRadS = {128, 256};
    d.bsfc->torqueAxisNm = {32, 64};
    d.bsfc->bsfcKgJ = {1e-7, 2e-7, 3e-7, 4e-7};
    const FuelModel model(d);
    for (double s : {128., 256.})
        for (double t : {32., 64.})
            require(available(model.evaluate(gridPoint(s, t))).fuelRateKgS > 0, "exact boundary allowed");
    const double inf = std::numeric_limits<double>::infinity();
    for (double s : {std::nextafter(128., 0.), std::nextafter(256., inf)})
        throws<std::domain_error>([&] { model.evaluate(gridPoint(s, 32)); }, "speed one ULP outside");
    for (double t : {std::nextafter(32., 0.), std::nextafter(64., inf)})
        throws<std::domain_error>([&] { model.evaluate(gridPoint(128, t)); }, "torque one ULP outside");
    for (double temperature : {300., 400.}) {
        auto p = gridPoint(128, 32);
        p.temperatureK = temperature;
        available(model.evaluate(p));
    }
    for (double temperature : {std::nextafter(300., 0.), std::nextafter(400., inf)}) {
        auto p = gridPoint(128, 32);
        p.temperatureK = temperature;
        throws<std::domain_error>([&] { model.evaluate(p); }, "thermal one ULP outside");
    }
    const FuelModel singleton(fixture());
    auto p = point();
    p.shaftTorqueNm = std::nextafter(48., inf);
    throws<std::domain_error>([&] { singleton.evaluate(p); }, "single point is not an inferred domain");
    p = point();
    p.engineSpeedRadS = p.shaftSpeedRadS = std::nextafter(125., inf);
    throws<std::domain_error>([&] { singleton.evaluate(p); }, "single speed one ULP outside");
    d.sourcePolicy = SourcePolicy::Scientific;
    for (auto* m : {&d.idleSpeedRadS->source, &d.bsfc->source, &d.idle->source, &d.dfco->source})
        m->provenance = Provenance::Measured;
    auto q = gridPoint(std::nextafter(128., 0.), 32);
    q.source->provenance = q.accessory->source.provenance = q.dfcoControl->source.provenance = Provenance::Measured;
    throws<std::domain_error>([&] { FuelModel(d).evaluate(q); }, "scientific also rejects strictly");
}

ExplicitOperatingPoint idlePoint(double power = 425) {
    auto p = point();
    p.mode = Mode::DecoupledIdle;
    p.engineSpeedRadS = 67;
    p.shaftSpeedRadS = 30; // disconnected shaft can rotate independently
    p.shaftTorqueNm = 0;
    p.accessory->powerW = power;
    return p;
}

void idle() {
    auto d = fixture();
    d.bsfc.reset(); // idle never relies on BSFC, even at positive engine power
    const FuelModel model(d);
    const double power[]{0, 425, 850}, rates[]{0.0003, 0.0007, 0.0012};
    for (int i = 0; i < 3; ++i) {
        const auto e = available(model.evaluate(idlePoint(power[i])));
        near(e.fuelRateKgS, rates[i], "independent idle nodes");
        near(e.enginePowerW, power[i], "idle accessory station");
        require(e.branch == Branch::Idle, "separate idle branch");
    }
    near(available(model.evaluate(idlePoint(212.5))).fuelRateKgS, 0.0005, "idle linear midpoint");
    near(available(model.evaluate(idlePoint(637.5))).fuelRateKgS, 0.00095, "idle second cell");
    throws<std::domain_error>([&] { model.evaluate(idlePoint(std::nextafter(850., 1000.))); }, "idle strict accessory boundary");
    auto p = idlePoint();
    p.temperatureK = std::nextafter(400., 500.);
    throws<std::domain_error>([&] { model.evaluate(p); }, "idle strict thermal boundary");
    p = idlePoint();
    p.engineSpeedRadS = std::nextafter(67., 100.);
    throws<std::domain_error>([&] { model.evaluate(p); }, "idle speed exact declaration");
    p = idlePoint();
    p.shaftTorqueNm = 1;
    throws<std::domain_error>([&] { model.evaluate(p); }, "disconnected torque must be zero");
}

ExplicitOperatingPoint overrunPoint() {
    auto p = gridPoint(128, -32);
    p.mode = Mode::Overrun;
    p.accessory->powerW = 425;
    return p;
}

void dfco() {
    const FuelModel model(fixture());
    auto p = overrunPoint();
    const auto e = available(model.evaluate(p));
    require(e.branch == Branch::ExplicitDfco && e.fuelRateKgS == 0 && e.sources.size() == 5, "only explicit DFCO gives zero");
    near(e.enginePowerW, -3671, "negative actual mechanical power retained");
    near(e.engineTorqueNm, -3671. / 128, "DFCO does not generate engine braking torque");
    auto d = fixture();
    d.dfco.reset();
    unavailable(FuelModel(d).evaluate(p), UnavailableReason::NoApplicableDfco);
    p.dfcoControl.reset();
    unavailable(model.evaluate(p), UnavailableReason::MissingDfcoControl);
    p = overrunPoint();
    p.dfcoControl->throttleClosed = false;
    unavailable(model.evaluate(p), UnavailableReason::NoApplicableDfco);
    for (auto modify : std::vector<std::function<void(ExplicitOperatingPoint&)>>{
             [](auto& q) { q.engineSpeedRadS = q.shaftSpeedRadS = std::nextafter(256., 300.); },
             [](auto& q) { q.shaftTorqueNm = -100; },
             [](auto& q) { q.accessory->powerW = std::nextafter(850., 1000.); },
             [](auto& q) { q.temperatureK = std::nextafter(300., 0.); },
             [](auto& q) { q.temperatureK = std::nextafter(400., 500.); },
             [](auto& q) { q.shaftTorqueNm = 0; }}) {
        auto q = overrunPoint();
        modify(q);
        unavailable(model.evaluate(q), UnavailableReason::NoApplicableDfco);
    }
    p = overrunPoint();
    p.engineSpeedRadS = p.shaftSpeedRadS = 67;
    unavailable(model.evaluate(p), UnavailableReason::NoApplicableDfco); // equal idle != > idle
    p = overrunPoint();
    p.shaftTorqueNm = 0;
    p.accessory->powerW = 0;
    require(available(model.evaluate(p)).fuelRateKgS == 0, "zero power explicitly covered DFCO");
    p.mode = Mode::FiredCoupled;
    unavailable(model.evaluate(p), UnavailableReason::NonPositiveEnginePower);
    p = gridPoint(256, -32); // exact rule speed/power/thermal/accessory boundaries
    p.mode = Mode::Overrun;
    p.temperatureK = 400;
    require(available(model.evaluate(p)).fuelRateKgS == 0, "DFCO exact boundaries");
    FuelLedger ledger(model, initial(), {Mode::Overrun});
    auto trial = ledger.makeHeldTrial(overrunPoint(), 2);
    require(ledger.snapshot().generation == 0, "DFCO trial not committed");
    ledger.commit(trial);
    require(ledger.snapshot().acceptedInterval->evaluation.branch == Branch::ExplicitDfco, "accepted DFCO marker");
    require(ledger.snapshot().remainingFuelKg == 0.093 && ledger.snapshot().consumedFuelKg == 0, "DFCO inventory unchanged");
    near(ledger.snapshot().accessoryEnergyJ, 850, "DFCO still records mechanical accessory");
}

void missing() {
    const auto p = point();
    auto d = fixture();
    d.bsfc.reset();
    unavailable(FuelModel(d).evaluate(p), UnavailableReason::MissingBsfcMap);
    d = fixture();
    d.idle.reset();
    unavailable(FuelModel(d).evaluate(idlePoint()), UnavailableReason::MissingIdleMap);
    d = fixture();
    d.idleSpeedRadS.reset();
    unavailable(FuelModel(d).evaluate(p), UnavailableReason::MissingIdleSpeed);
    const FuelModel model(fixture());
    auto q = p;
    q.accessory.reset();
    unavailable(model.evaluate(q), UnavailableReason::MissingAccessory);
    for (auto modify : std::vector<std::function<void(ExplicitOperatingPoint&)>>{
             [](auto& x) { x.timeS.reset(); }, [](auto& x) { x.engineSpeedRadS.reset(); },
             [](auto& x) { x.shaftSpeedRadS.reset(); }, [](auto& x) { x.shaftTorqueNm.reset(); },
             [](auto& x) { x.temperatureK.reset(); }, [](auto& x) { x.mode.reset(); },
             [](auto& x) { x.source.reset(); }}) {
        q = p;
        modify(q);
        unavailable(model.evaluate(q), UnavailableReason::MissingOperatingInput);
    }
    q = gridPoint(128, 0);
    unavailable(model.evaluate(q), UnavailableReason::NonPositiveEnginePower);
    q.shaftTorqueNm = -10;
    unavailable(model.evaluate(q), UnavailableReason::NonPositiveEnginePower);
    unavailable(model.evaluate({}), UnavailableReason::MissingOperatingInput);
}

void metadataValidation() {
    auto d = fixture();
    for (auto field : {&Metadata::sourceReference, &Metadata::modelVersion, &Metadata::applicableIdentity,
                       &Metadata::originalUnits, &Metadata::siUnits, &Metadata::extractionDate,
                       &Metadata::licenseStatus, &Metadata::uncertainty, &Metadata::dataIdentity}) {
        d = fixture();
        d.bsfc->source.*field = " ";
        throws<std::invalid_argument>([&] { FuelModel m(d); }, "every required metadata field");
    }
    d = fixture();
    d.bsfc->source.provenance = static_cast<Provenance>(99);
    throws<std::invalid_argument>([&] { FuelModel m(d); }, "invalid provenance enum");
    d = fixture();
    d.bsfc->source.siUnits = "g/kWh";
    throws<std::invalid_argument>([&] { FuelModel m(d); }, "no internal non-SI units");
    d = fixture();
    d.idle->idleSpeedRadS = 68;
    throws<std::invalid_argument>([&] { FuelModel m(d); }, "contradictory idle metadata");
    d = fixture();
    d.dfco->source.applicableIdentity = "different-year-market";
    throws<std::invalid_argument>([&] { FuelModel m(d); }, "contradictory applicability");
    d = fixture();
    d.sourcePolicy = SourcePolicy::Scientific;
    throws<std::invalid_argument>([&] { FuelModel m(d); }, "scientific rejects assumed");
    for (auto* s : {&d.idleSpeedRadS->source, &d.bsfc->source, &d.idle->source, &d.dfco->source})
        s->provenance = Provenance::Measured;
    d.bsfc->source.provenance = Provenance::Estimated;
    throws<std::invalid_argument>([&] { FuelModel m(d); }, "scientific rejects estimated too");
    d.bsfc->source.provenance = Provenance::Measured;
    const FuelModel scientific(d);
    auto p = point();
    throws<std::invalid_argument>([&] { scientific.evaluate(p); }, "operating sources also governed");
    p.source->provenance = p.accessory->source.provenance = p.dfcoControl->source.provenance = Provenance::Measured;
    p.accessory->source.provenance = Provenance::Estimated;
    throws<std::invalid_argument>([&] { scientific.evaluate(p); }, "scientific rejects accessory source");
    p.accessory->source.provenance = Provenance::Measured;
    p.dfcoControl->source.provenance = Provenance::Assumed;
    throws<std::invalid_argument>([&] { scientific.evaluate(p); }, "scientific rejects supplied control source");
    p.dfcoControl->source.provenance = Provenance::Measured;
    require(available(scientific.evaluate(p)).scientificValidation == ScientificValidation::Unvalidated,
            "source permission does not validate science");
    for (auto provenance : {Provenance::OfficialSpec, Provenance::Measured, Provenance::Calibrated,
                            Provenance::Estimated, Provenance::Assumed}) {
        d = fixture();
        d.bsfc->source.provenance = provenance;
        available(FuelModel(d).evaluate(point()));
    }
}

void invalidInput() {
    for (auto modify : std::vector<std::function<void(FuelModelDefinition&)>>{
             [](auto& d) { d.configurationId.clear(); },
             [](auto& d) { d.applicableIdentity.clear(); },
             [](auto& d) { d.sourcePolicy = static_cast<SourcePolicy>(99); },
             [](auto& d) { d.idleSpeedRadS->value = 0; },
             [](auto& d) { d.idleSpeedRadS->value = std::nan(""); },
             [](auto& d) { d.bsfc->speedAxisRadS.clear(); },
             [](auto& d) { d.bsfc->speedAxisRadS = {125, 125}; },
             [](auto& d) { d.bsfc->torqueAxisNm = {60, 30}; },
             [](auto& d) { d.bsfc->torqueAxisNm[0] = -1; },
             [](auto& d) { d.bsfc->speedAxisRadS[0] = std::numeric_limits<double>::infinity(); },
             [](auto& d) { d.bsfc->bsfcKgJ.clear(); },
             [](auto& d) { d.bsfc->bsfcKgJ[0] = 0; },
             [](auto& d) { d.bsfc->bsfcKgJ[0] = std::nan(""); },
             [](auto& d) { d.bsfc->station = static_cast<MapStation>(99); },
             [](auto& d) { d.bsfc->temperatureK = {400, 300}; },
             [](auto& d) { d.idle->temperatureK = {0, 400}; },
             [](auto& d) { d.idle->accessoryAxisW = {0, 0}; },
             [](auto& d) { d.idle->fuelRateKgS[0] = -1; },
             [](auto& d) { d.idle->fuelRateKgS.pop_back(); },
             [](auto& d) { d.dfco->speedRadS.lo = -1; },
             [](auto& d) { d.dfco->enginePowerW.hi = 1; },
             [](auto& d) { d.dfco->accessoryPowerW.lo = -1; },
             [](auto& d) { d.dfco->temperatureK.hi = std::numeric_limits<double>::infinity(); }}) {
        auto d = fixture();
        modify(d);
        throws<std::invalid_argument>([&] { FuelModel m(d); }, "malformed definition");
    }
    const FuelModel model(fixture());
    for (auto member : {&ExplicitOperatingPoint::timeS, &ExplicitOperatingPoint::engineSpeedRadS,
                        &ExplicitOperatingPoint::shaftSpeedRadS, &ExplicitOperatingPoint::shaftTorqueNm,
                        &ExplicitOperatingPoint::temperatureK})
        for (double bad : {std::nan(""), std::numeric_limits<double>::infinity(), -std::numeric_limits<double>::infinity()}) {
            auto p = point();
            p.*member = bad;
            throws<std::domain_error>([&] { model.evaluate(p); }, "all operating inputs finite");
        }
    for (auto modify : std::vector<std::function<void(ExplicitOperatingPoint&)>>{
             [](auto& p) { p.timeS = -1; }, [](auto& p) { p.engineSpeedRadS = 0; },
             [](auto& p) { p.shaftSpeedRadS = -1; }, [](auto& p) { p.temperatureK = 0; },
             [](auto& p) { p.accessory->powerW = -1; },
             [](auto& p) { p.accessory->powerW = std::nan(""); },
             [](auto& p) { p.accessory->powerW = std::numeric_limits<double>::infinity(); },
             [](auto& p) { p.accessory->ownership = AccessoryOwnership::FuelChemical; },
             [](auto& p) { p.accessory->ownership = AccessoryOwnership::Independent; },
             [](auto& p) { p.engineSpeedRadS = p.shaftSpeedRadS = std::nextafter(67., 0.); },
             [](auto& p) { p.engineSpeedRadS = 126; }}) {
        auto p = point();
        modify(p);
        throws<std::domain_error>([&] { model.evaluate(p); }, "illegal/unsupported operating input");
    }
    auto p = point();
    p.mode = static_cast<Mode>(99);
    throws<std::invalid_argument>([&] { model.evaluate(p); }, "invalid mode enum");
    p = point();
    p.source->sourceReference.clear();
    throws<std::invalid_argument>([&] { model.evaluate(p); }, "missing operating provenance");
}

void heldAtomicity() {
    const FuelModel model(fixture());
    FuelLedger ledger(model, initial(), {Mode::FiredCoupled, Mode::DecoupledIdle, Mode::Overrun});
    const auto before = ledger.snapshot();
    const auto p = point();
    auto trial = ledger.makeHeldTrial(p, 2);
    auto other = ledger.makeHeldTrial(p, 1);
    available(model.evaluate(p));
    require(ledger.snapshot() == before, "two trials/evaluation/discard preserve every accepted field");
    {
        auto discarded = ledger.makeHeldTrial(p, 0.5);
        require(discarded.baseGeneration() == 0, "independent discardable trial");
    }
    require(ledger.snapshot() == before, "destroyed trial has no side effect");
    ledger.commit(trial);
    const auto accepted = ledger.snapshot();
    require(accepted.generation == 1 && accepted.timeS == 2 &&
                accepted.coverage == Coverage::CompleteHeldIntervals && accepted.acceptedInterval->operatingPoint == p,
            "all accepted identity/coverage/context fields");
    require(accepted.acceptedInterval->evaluation == trial.evaluation(), "accepted branch/source/port snapshot");
    throws<std::domain_error>([&] { ledger.commit(trial); }, "duplicate commit");
    throws<std::domain_error>([&] { ledger.commit(other); }, "stale alternate trial");
    require(ledger.snapshot() == accepted, "stale/duplicate preserves all fields");
    available(model.evaluate(p));
    require(ledger.snapshot() == accepted, "evaluation after commit cannot debit");
    auto q = idlePoint();
    q.timeS = 2;
    ledger.commit(ledger.makeHeldTrial(q, 4));
    near(ledger.snapshot().consumedFuelKg, 2 * 0.417 * 6425 / 3600000 + 0.0014, "second branch accepted once");
    require(ledger.snapshot().generation == 2 && ledger.snapshot().acceptedInterval->evaluation.branch == Branch::Idle, "idle accepted branch");
    auto copy = ledger.snapshot();
    copy.consumedFuelKg = 999;
    require(ledger.snapshot().consumedFuelKg != 999, "caller owns only a detached snapshot");
}

void candidateIdentity() {
    static_assert(!std::is_default_constructible_v<FuelTrial>);
    static_assert(!std::is_aggregate_v<FuelTrial>);
    static_assert(!std::is_copy_constructible_v<FuelLedger>);
    static_assert(!std::is_move_constructible_v<FuelLedger>);
    static_assert(std::is_same_v<decltype(std::declval<FuelTrial>().evaluation()), const AvailableFuel&>);
    const FuelModel model(fixture());
    FuelLedger a(model, initial(), {Mode::FiredCoupled});
    FuelLedger b(model, initial(), {Mode::FiredCoupled});
    const auto t = a.makeHeldTrial(point(), 2);
    const auto before = b.snapshot();
    throws<std::domain_error>([&] { b.commit(t); }, "same configuration different ledger");
    require(b.snapshot() == before, "foreign ledger unchanged");
    auto d = fixture();
    d.bsfc->bsfcKgJ[0] *= 2; // deliberately same public label, different frozen config
    FuelLedger c(FuelModel(d), initial(), {Mode::FiredCoupled});
    const auto beforeC = c.snapshot();
    throws<std::domain_error>([&] { c.commit(t); }, "changed config with identical string id");
    require(c.snapshot() == beforeC, "foreign config unchanged");
    FuelLedger sameLabel(FuelModel(fixture()), initial(), {Mode::FiredCoupled});
    throws<std::domain_error>([&] { sameLabel.commit(t); }, "independently frozen config rejected too");
    auto duplicateHandle = t;
    a.commit(duplicateHandle);
    const auto accepted = a.snapshot();
    throws<std::domain_error>([&] { a.commit(t); }, "copy does not confer new authority");
    require(a.snapshot() == accepted, "duplicated handle preserves all fields");
}

void failureAtomicity() {
    FuelLedger ledger(FuelModel(fixture()), initial(), {Mode::FiredCoupled, Mode::DecoupledIdle, Mode::Overrun});
    ledger.commit(ledger.makeHeldTrial(point(), 2));
    const auto before = ledger.snapshot();
    for (auto modify : std::vector<std::function<void(ExplicitOperatingPoint&)>>{
             [](auto& p) { p.timeS = std::nextafter(2., 3.); }, // no continuity epsilon
             [](auto& p) { p.timeS = std::nextafter(2., 1.); },
             [](auto& p) { p.accessory.reset(); },
             [](auto& p) { p.shaftTorqueNm = 50; }, // outside singleton map
             [](auto& p) { p.shaftTorqueNm = std::nan(""); },
             [](auto& p) { p.accessory->ownership = AccessoryOwnership::Independent; },
             [](auto& p) { p.engineSpeedRadS = p.shaftSpeedRadS = 66; },
             [](auto& p) { p.source->siUnits.clear(); }}) {
        auto p = point();
        p.timeS = 2;
        modify(p);
        throws<std::exception>([&] { ledger.makeHeldTrial(p, 4); }, "failed trial");
        require(ledger.snapshot() == before, "every field preserved after failed trial");
    }
    auto p = point();
    p.timeS = 2;
    for (double end : {2., 1., std::nan(""), std::numeric_limits<double>::infinity(), std::numeric_limits<double>::max(), 1000.}) {
        throws<std::domain_error>([&] { ledger.makeHeldTrial(p, end); }, "interval/overflow/exhaustion failure");
        require(ledger.snapshot() == before, "failed accounting leaves every accepted field");
    }
    p = overrunPoint();
    p.timeS = 2;
    p.dfcoControl->throttleClosed = false;
    throws<std::domain_error>([&] { ledger.makeHeldTrial(p, 4); }, "unavailable cannot be committed as zero");
    require(ledger.snapshot() == before, "unavailable leaves every accepted field");
    auto d = fixture();
    d.bsfc->bsfcKgJ[0] = std::numeric_limits<double>::max();
    throws<std::domain_error>([&] { FuelModel(d).evaluate(point()); }, "fuel rate overflow");
    p = point();
    p.shaftTorqueNm = std::numeric_limits<double>::max();
    throws<std::domain_error>([&] { FuelModel(fixture()).evaluate(p); }, "shaft power overflow");
    p = point();
    p.shaftTorqueNm = std::numeric_limits<double>::max() / 128;
    p.engineSpeedRadS = p.shaftSpeedRadS = 128;
    p.accessory->powerW = std::numeric_limits<double>::max();
    throws<std::domain_error>([&] { FuelModel(fixture()).evaluate(p); }, "accessory sum overflow");

    // Large but finite first interval, followed by cumulative accessory overflow.
    d = fixture();
    d.idle->accessoryAxisW = {1e308};
    d.idle->fuelRateKgS = {0.0001};
    FuelLedger huge(FuelModel(d), initial(), {Mode::DecoupledIdle});
    auto q = idlePoint(1e308);
    huge.commit(huge.makeHeldTrial(q, 1));
    const auto hugeBefore = huge.snapshot();
    q.timeS = 1;
    throws<std::domain_error>([&] { huge.makeHeldTrial(q, 2); }, "cumulative energy overflow");
    require(huge.snapshot() == hugeBefore, "overflow preserves accumulated fields");
    FuelLedger tiny(FuelModel(fixture()), initial(), {Mode::FiredCoupled});
    const auto tinyBefore = tiny.snapshot();
    throws<std::domain_error>([&] { tiny.makeHeldTrial(point(), std::nextafter(0., 1.)); }, "underflow is not zero fuel");
    require(tiny.snapshot() == tinyBefore, "underflow atomic");
    const double exactInventory = 2 * (0.417 / 3600000 * 6425);
    FuelLedger empty(FuelModel(fixture()), initial(exactInventory), {Mode::FiredCoupled});
    empty.commit(empty.makeHeldTrial(point(), 2));
    require(empty.snapshot().remainingFuelKg == 0, "exact depletion permitted without negative fuel");
    const auto depleted = empty.snapshot();
    p = point();
    p.timeS = 2;
    throws<std::domain_error>([&] { empty.makeHeldTrial(p, 3); }, "depleted inventory fails");
    require(empty.snapshot() == depleted, "depletion failure atomic");
}

void initialization() {
    for (auto modify : std::vector<std::function<void(FuelModelDefinition&)>>{
             [](auto& d) { d.idleSpeedRadS.reset(); }, [](auto& d) { d.bsfc.reset(); },
             [](auto& d) { d.idle.reset(); }, [](auto& d) { d.dfco.reset(); }}) {
        auto d = fixture();
        modify(d);
        throws<std::invalid_argument>([&] { FuelLedger l(FuelModel(d), initial(), {Mode::FiredCoupled, Mode::DecoupledIdle, Mode::Overrun}); },
                                      "full requested fuel modes require all maps");
    }
    const FuelModel model(fixture());
    for (double kg : {-1., std::nan(""), std::numeric_limits<double>::infinity()})
        throws<std::invalid_argument>([&] { FuelLedger l(model, initial(kg), {Mode::FiredCoupled}); }, "invalid initial inventory");
    auto init = initial();
    init.timeS = std::nan("");
    throws<std::invalid_argument>([&] { FuelLedger l(model, init, {Mode::FiredCoupled}); }, "invalid initial time");
    init = initial();
    init.source.sourceReference.clear();
    throws<std::invalid_argument>([&] { FuelLedger l(model, init, {Mode::FiredCoupled}); }, "initial fuel source required");
    throws<std::invalid_argument>([&] { FuelLedger l(model, initial(), {}); }, "required modes explicit");
    throws<std::invalid_argument>([&] { FuelLedger l(model, initial(), {Mode::FiredCoupled, Mode::FiredCoupled}); }, "duplicate modes");
    throws<std::invalid_argument>([&] { FuelLedger l(model, initial(), {static_cast<Mode>(99)}); }, "invalid requested mode");
    FuelLedger idleOnly(model, initial(), {Mode::DecoupledIdle});
    throws<std::domain_error>([&] { idleOnly.makeHeldTrial(point(), 2); }, "undeclared mode rejected");
    FuelLedger zero(model, initial(0), {Mode::Overrun});
    zero.commit(zero.makeHeldTrial(overrunPoint(), 2));
    require(zero.snapshot().consumedFuelKg == 0, "explicit zero inventory supports explicit DFCO only");
    init = initial();
    init.timeS = 7;
    FuelLedger nonzeroTime(model, init, {Mode::FiredCoupled});
    auto p = point();
    p.timeS = 7;
    nonzeroTime.commit(nonzeroTime.makeHeldTrial(p, 9));
    require(nonzeroTime.snapshot().timeS == 9 && nonzeroTime.snapshot().generation == 1, "explicit nonzero initial time");
}

struct Case {
    std::string_view name;
    void (*run)();
};
constexpr Case cases[]{{"hand_oracle", handOracle}, {"bilinear", bilinear}, {"strict_domain", strictDomain}, {"idle", idle}, {"dfco", dfco}, {"unavailable", missing}, {"metadata", metadataValidation}, {"invalid_input", invalidInput}, {"held_atomicity", heldAtomicity}, {"candidate_identity", candidateIdentity}, {"failure_atomicity", failureAtomicity}, {"initialization", initialization}};
} // namespace

int main(int argc, char** argv) {
    try {
        require(argc == 2, "usage: vehicle_fuel_tests <case>");
        for (const auto& test : cases)
            if (test.name == argv[1]) {
                test.run();
                std::cout << "PASS fuel." << test.name << '\n';
                return 0;
            }
        throw std::invalid_argument("unknown fuel test case");
    } catch (const std::exception& e) {
        std::cerr << "FAIL: " << e.what() << '\n';
        return 1;
    }
}
