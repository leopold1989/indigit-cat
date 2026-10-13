#include "vehicle/rwd.hpp"

#include <algorithm>
#include <cmath>
#include <functional>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string_view>
#include <type_traits>

namespace {
using namespace vehicle::rwd;
namespace f = vehicle::fuel;
const double inf = std::numeric_limits<double>::infinity();
const double maximum = std::numeric_limits<double>::max();
const double denorm = std::numeric_limits<double>::denorm_min();

void require(bool ok, const std::string& message) {
    if (!ok)
        throw std::runtime_error(message);
}

// Frozen REQ-005 normalization/scales: 1 in each SI quantity, <= 1e-10.
// Subnormal tests instead assert exact representability/nonzero classification.
void near(double actual, double expected, const std::string& message) {
    require(std::isfinite(actual) && std::abs(actual - expected) / std::max(1.0, std::abs(expected)) <= 1e-10,
            message);
}

template <class Exception, class F>
void throws(F action, std::string_view reason = {}) {
    try {
        action();
    } catch (const Exception& e) {
        require(reason.empty() || std::string_view(e.what()).find(reason) != std::string_view::npos,
                "wrong failure reason: " + std::string(e.what()));
        return;
    }
    throw std::runtime_error("expected explicit failure: " + std::string(reason));
}

f::Metadata source(std::string units) {
    return {f::Provenance::Assumed, "DES-003 synthetic oracle; not vehicle data", "synthetic-data-v1",
            "synthetic-only", units, units, "2026-10-13", "original synthetic fixture",
            "assumed mathematical domain only", "synthetic/no-file"};
}

FixedRwdDefinition definition(double g = 1.25, double final = 4, double eta = 0.875) {
    return {"rwd-instance-v1", "synthetic-only", "fixed-rwd-test-v1", f::SourcePolicy::Exploratory, {"synthetic-fixed-gear", source("1")}, {g, source("1")}, {final, source("1")}, {eta, source("1")}, {eta, source("1")}, {WheelSpeedCapability::ActualWithSlip, source("1")}};
}

std::vector<f::Metadata*> mechanicalSources(FixedRwdDefinition& d) {
    return {&d.gear.source, &d.gearRatio.source, &d.finalDriveRatio.source,
            &d.driveEfficiency.source, &d.backdriveEfficiency.source, &d.wheelSpeed.source};
}

f::FuelModelDefinition fuelDefinition() {
    auto mapSource = source("rad/s;N*m;K;kg/J");
    mapSource.originalUnits = "rad/s;N*m;K;g/kWh";
    return {"fuel-instance-v1", "synthetic-only", f::SourcePolicy::Exploratory,
            f::DeclaredScalar{67, source("rad/s")},
            f::BsfcMap{{125}, {51.4}, {0.417 / 3600000}, {300, 400}, f::MapStation::EngineBrakeOutputBeforeExternalAccessories, mapSource},
            f::IdleMap{67, {0, 425, 850}, {0.0003, 0.0007, 0.0012}, {300, 400}, source("rad/s;W;K;kg/s")},
            f::DfcoRule{{67, 256}, {-8192, 0}, {0, 850}, {300, 400}, true, source("rad/s;W;K;1")}};
}

std::vector<f::Metadata*> fuelSources(f::FuelModelDefinition& d) {
    return {&d.idleSpeedRadS->source, &d.bsfc->source, &d.idle->source, &d.dfco->source};
}

MechanicalQuery query(double torque = 48, bool shaft = true, double speed = 25) {
    TorqueAuthority authority = shaft ? TorqueAuthority{ShaftTorque{torque, source("N*m")}}
                                      : TorqueAuthority{RearTorque{torque, source("N*m")}};
    return {{speed, source("rad/s")}, authority};
}

FuelBridgeInput input(double torque = 48, bool shaft = true, double speed = 25) {
    return {query(torque, shaft, speed), 0, 350, f::Mode::FiredCoupled,
            source("s;rad/s;N*m;K"),
            f::AccessoryInput{425, f::AccessoryOwnership::ExternalCrankshaftMechanical, source("W")},
            f::DfcoControl{true, source("1")}};
}

RwdFuelBridge bridge() {
    return {FixedRwdModel(definition()), f::FuelModel(fuelDefinition())};
}

f::AvailableFuel available(const f::FuelEvaluation& e) {
    const auto* value = std::get_if<f::AvailableFuel>(&e);
    require(value != nullptr, "expected available fuel");
    return *value;
}

void unavailable(const f::FuelEvaluation& e, f::UnavailableReason reason) {
    const auto* value = std::get_if<f::UnavailableFuel>(&e);
    require(value && value->reason == reason, "exact unavailable reason, no numeric default");
}

void oracle(const MechanicalEvaluation& e, Direction direction, double ts, double tr, double ps, double pr) {
    require(e.direction == direction && e.frontTransmissionTorqueNm == 0, "direction and exact RWD ownership");
    require(e.scientificValidation == f::ScientificValidation::Unvalidated, "not vehicle validation");
    near(e.totalRatio, 5, "g*f");
    near(e.shaftOmegaRadS, 125, "actual rear speed kinematics");
    near(e.shaftTorqueNm, ts, "shaft torque");
    near(e.rearTorqueNm, tr, "rear torque");
    near(e.shaftPowerW, ps, "shaft T*omega");
    near(e.rearPowerW, pr, "rear T*omega");
    near(e.lossPowerW, 750, "unique loss");
    require(e.inputEfficiency && e.reportedEfficiency, "active efficiencies available");
    near(*e.inputEfficiency, 0.875, "input efficiency");
    near(*e.reportedEfficiency, 0.875, "reported from recorded power");
    near(e.inputPowerW, 6000, "directional input magnitude");
    near(e.outputPowerW, 5250, "directional output magnitude");
}

void driveAuthorities() {
    const FixedRwdModel model(definition());
    const auto shaft = model.resolve(query()), rear = model.resolve(query(210, false));
    oracle(shaft, Direction::Drive, 48, 210, 6000, 5250);
    oracle(rear, Direction::Drive, 48, 210, 6000, 5250);
    require(shaft.authority == Port::TransmissionInput && rear.authority == Port::RearAxleCombined, "single authority station");
    auto d = definition();
    d.backdriveEfficiency.value = 0.25; // unused direction does not affect drive
    oracle(FixedRwdModel(d).resolve(query()), Direction::Drive, 48, 210, 6000, 5250);
}

void backdriveAuthorities() {
    const FixedRwdModel model(definition());
    oracle(model.resolve(query(-42)), Direction::Backdrive, -42, -240, -5250, -6000);
    oracle(model.resolve(query(-240, false)), Direction::Backdrive, -42, -240, -5250, -6000);
    const double wrongRearTorque = -183.75, wrongLoss = -5250 - wrongRearTorque * 25;
    near(wrongLoss, -656.25, "independent wrong backdrive formula has negative loss");
    require(model.resolve(query(-42)).rearTorqueNm != wrongRearTorque, "never etaB*G*Ts");
    auto d = definition();
    d.driveEfficiency.value = 0.25;
    oracle(FixedRwdModel(d).resolve(query(-42)), Direction::Backdrive, -42, -240, -5250, -6000);
}

void slipCapability() {
    const auto e = FixedRwdModel(definition()).resolve(query());
    const double v = 6, radius = 0.375, frontSpeed = 5;
    near(e.shaftOmegaRadS, 125, "actual rear with slip");
    require(e.shaftOmegaRadS != 5 * v / radius, "v/R proxy 80 forbidden");
    require(e.shaftOmegaRadS != 5 * (0.35 * frontSpeed + 0.65 * 25), "weighted proxy 90 forbidden");
    auto d = definition();
    d.wheelSpeed.capability = WheelSpeedCapability::ExplicitNoSlipConstraint;
    near(FixedRwdModel(d).resolve(query()).shaftOmegaRadS, 125, "explicit no-slip still consumes declared actual speed");
    for (auto capability : {WheelSpeedCapability::Unknown, WheelSpeedCapability::DisplayOnly,
                            static_cast<WheelSpeedCapability>(99)}) {
        d.wheelSpeed.capability = capability;
        throws<std::invalid_argument>([&] { FixedRwdModel m(d); }, "UnsupportedWheelSpeedCapability");
    }
}

void strictConfiguration() {
    for (auto member : {&FixedRwdDefinition::gearRatio, &FixedRwdDefinition::finalDriveRatio,
                        &FixedRwdDefinition::driveEfficiency, &FixedRwdDefinition::backdriveEfficiency})
        for (double value : {0., -1., std::nan(""), inf, -inf}) {
            auto d = definition();
            (d.*member).value = value;
            throws<std::invalid_argument>([&] { FixedRwdModel m(d); }, "InvalidRatioOrEfficiency");
        }
    for (auto member : {&FixedRwdDefinition::driveEfficiency, &FixedRwdDefinition::backdriveEfficiency}) {
        auto d = definition();
        (d.*member).value = std::nextafter(1., inf);
        throws<std::invalid_argument>([&] { FixedRwdModel m(d); }, "InvalidRatioOrEfficiency");
        (d.*member).value = denorm; // legal config, no invented efficiency floor
        FixedRwdModel tiny(d);
        require(tiny.resolve(query(0)).direction == Direction::Zero, "valid tiny eta on zero query");
    }
    for (auto member : {&FixedRwdDefinition::configurationId, &FixedRwdDefinition::applicableIdentity,
                        &FixedRwdDefinition::modelVersion}) {
        auto d = definition();
        d.*member = " ";
        throws<std::invalid_argument>([&] { FixedRwdModel m(d); }, "MissingModelIdentity");
    }
    auto d = definition();
    d.gear.label.clear();
    throws<std::invalid_argument>([&] { FixedRwdModel m(d); }, "MissingFixedGearLabel");
    d = definition();
    d.sourcePolicy = static_cast<f::SourcePolicy>(99);
    throws<std::invalid_argument>([&] { FixedRwdModel m(d); }, "InvalidSourcePolicy");
    throws<std::domain_error>([] { FixedRwdModel m(definition(maximum, 2)); }, "NumericProductOverflow");
    throws<std::domain_error>([] { FixedRwdModel m(definition(denorm, 0.5)); }, "NumericProductUnderflow");
}

void strictQuery() {
    const FixedRwdModel model(definition());
    for (double speed : {std::nextafter(0., -inf), -1., std::nan(""), inf, -inf})
        throws<std::domain_error>([&] { model.resolve(query(0, true, speed)); }, "InvalidActualRearWheelSpeed");
    for (bool shaft : {true, false}) {
        for (double torque : {std::nan(""), inf, -inf})
            throws<std::domain_error>([&] { model.resolve(query(torque, shaft)); }, "NonFiniteTorqueAuthority");
        for (double torque : {1., -1., denorm, -denorm})
            throws<std::domain_error>([&] { model.resolve(query(torque, shaft, 0)); }, "UnsupportedStaticLoadedPort");
        for (double zero : {0., -0.})
            for (double speed : {0., 25.}) {
                const auto e = model.resolve(query(zero, shaft, speed));
                require(e.direction == Direction::Zero && e.lossPowerW == 0 &&
                            e.shaftTorqueNm == 0 && e.rearTorqueNm == 0 &&
                            e.frontTransmissionTorqueNm == 0 && !e.inputEfficiency && !e.reportedEfficiency,
                        "signed zero never divides power; mechanical zero supported");
            }
    }
}

void numericExtremes() {
    const FixedRwdModel ideal(definition(1, 1, 1));
    for (bool shaft : {true, false}) {
        for (double sign : {1., -1.}) {
            throws<std::domain_error>([&] { ideal.resolve(query(sign * denorm, shaft, 0.5)); }, "NumericProductUnderflow");
            const auto tiny = ideal.resolve(query(sign * (2 * denorm), shaft, 0.5));
            require(tiny.direction == (sign > 0 ? Direction::Drive : Direction::Backdrive) &&
                        tiny.shaftPowerW == sign * denorm && tiny.rearPowerW == sign * denorm &&
                        tiny.lossPowerW == 0 && tiny.reportedEfficiency == 1,
                    "finite nonzero subnormal powers remain active");
        }
    }
    const FixedRwdModel two(definition(2, 1, 0.5));
    throws<std::domain_error>([&] { two.resolve(query(0, true, maximum)); }, "NumericProductOverflow");
    const auto huge = two.resolve(query(maximum, true, 0.25));
    require(huge.rearTorqueNm == maximum && huge.shaftPowerW == maximum * 0.5 &&
                huge.rearPowerW == maximum * 0.25 && huge.lossPowerW > 0,
            "eta*Ts then G avoids spurious G*Ts overflow");
    near(*huge.reportedEfficiency, 0.5, "huge finite recorded ratio");
    // Mandatory intermediate failures, even if a different reordering recovers.
    throws<std::domain_error>([&] { two.resolve(query(denorm, false, 1)); }, "NumericQuotientUnderflow");
    const FixedRwdModel half(definition(0.5, 1, 0.25));
    throws<std::domain_error>([&] { half.resolve(query(-maximum, false, 0.5)); }, "NumericQuotientOverflow");
    throws<std::domain_error>([&] { half.resolve(query(-maximum * 0.5, true, 0.5)); }, "NumericQuotientOverflow");
    throws<std::domain_error>([&] { two.resolve(query(denorm, true, 1)); }, "NumericProductUnderflow");
    throws<std::domain_error>([&] { two.resolve(query(-maximum, true, 0.25)); }, "NumericQuotientOverflow");
}

void lossResolution() {
    const FixedRwdModel ideal(definition(1, 1, 1));
    for (bool shaft : {true, false})
        for (double torque : {2., -2.}) {
            const auto e = ideal.resolve(query(torque, shaft, 4));
            require(e.shaftPowerW == torque * 4 && e.rearPowerW == torque * 4 &&
                        e.lossPowerW == 0 && e.reportedEfficiency == 1,
                    "exact ideal conservative baseline");
        }
    const FixedRwdModel tinyLoss(definition(1, 1, 0.5));
    for (const auto& q : {query(4 * denorm, true, 1), query(2 * denorm, false, 1),
                          query(-2 * denorm, true, 1), query(-4 * denorm, false, 1)}) {
        const auto e = tinyLoss.resolve(q);
        require(e.lossPowerW == 2 * denorm && e.lossPowerW > 0 && e.reportedEfficiency == 0.5,
                "representable subnormal loss allowed without epsilon");
    }
    const FixedRwdModel unresolved(definition(1, 1, std::nextafter(1., 0.)));
    for (bool shaft : {true, false})
        for (double torque : {2 * denorm, -2 * denorm})
            throws<std::domain_error>([&] { unresolved.resolve(query(torque, shaft, 0.5)); }, "NumericallyUnresolvedLoss");
    // Positive rounding residual cannot be rebranded as ideal dissipation.
    const FixedRwdModel roundedIdeal(definition(3, 1, 1));
    require((0.1 * (3 * 0.7)) != ((0.1 * 3) * 0.7), "rounding adversary is not exact");
    throws<std::domain_error>([&] { roundedIdeal.resolve(query(-0.1, true, 0.7)); }, "NumericallyUnresolvedLoss");
    throws<std::domain_error>([&] { roundedIdeal.resolve(query(0.1, true, 0.7)); }, "NumericallyUnresolvedLoss");
    const FixedRwdModel negativeRoundedLoss(definition(3, 1, std::nextafter(1., 0.)));
    throws<std::domain_error>([&] { negativeRoundedLoss.resolve(query(0.1, true, 0.7)); }, "NegativeTransmissionLoss");
}

void metadataPolicy() {
    for (std::size_t i = 0; i < 6; ++i)
        for (auto field : {&f::Metadata::sourceReference, &f::Metadata::modelVersion, &f::Metadata::applicableIdentity,
                           &f::Metadata::originalUnits, &f::Metadata::siUnits, &f::Metadata::extractionDate,
                           &f::Metadata::licenseStatus, &f::Metadata::uncertainty, &f::Metadata::dataIdentity}) {
            auto d = definition();
            mechanicalSources(d)[i]->*field = " ";
            throws<std::invalid_argument>([&] { FixedRwdModel m(d); });
        }
    for (std::size_t i = 0; i < 6; ++i) {
        auto d = definition();
        mechanicalSources(d)[i]->applicableIdentity = "other-year-market-trim";
        throws<std::invalid_argument>([&] { FixedRwdModel m(d); }, "source contradicts");
        d = definition();
        mechanicalSources(d)[i]->provenance = static_cast<f::Provenance>(99);
        throws<std::invalid_argument>([&] { FixedRwdModel m(d); }, "invalid provenance");
    }
    const auto bound = bridge();
    auto rearQuery = input(210, false);
    std::get<RearTorque>(rearQuery.mechanical.torque).source.siUnits = "W";
    throws<std::invalid_argument>([&] { bound.evaluate(rearQuery); }, "incompatible SI units");
    for (auto modify : std::vector<std::function<void(FuelBridgeInput&)>>{
             [](auto& q) { q.mechanical.actualRearWheelOmegaRadS.source.siUnits = "rpm"; },
             [](auto& q) { std::get<ShaftTorque>(q.mechanical.torque).source.siUnits = "W"; },
             [](auto& q) { std::get<ShaftTorque>(q.mechanical.torque).source.sourceReference.clear(); },
             [](auto& q) { q.source->applicableIdentity = "other"; },
             [](auto& q) { q.accessory->source.siUnits = "kW"; },
             [](auto& q) { q.dfcoControl->source.sourceReference.clear(); }}) {
        auto q = input(0); // zero/unavailable cannot bypass source checks
        modify(q);
        throws<std::invalid_argument>([&] { bound.evaluate(q); });
    }
    auto fd = fuelDefinition();
    fd.applicableIdentity = "other";
    for (auto* m : fuelSources(fd))
        m->applicableIdentity = "other";
    throws<std::invalid_argument>([&] {
        RwdFuelBridge b{FixedRwdModel(definition()), f::FuelModel(fd)};
    },
                                  "BridgeApplicabilityMismatch");

    auto scientificDefinition = definition();
    scientificDefinition.sourcePolicy = f::SourcePolicy::Scientific;
    for (auto* m : mechanicalSources(scientificDefinition))
        m->provenance = f::Provenance::Measured;
    throws<std::invalid_argument>([&] {
        RwdFuelBridge b{FixedRwdModel(scientificDefinition), f::FuelModel(fuelDefinition())};
    },
                                  "BridgeSourcePolicyMismatch");
    for (std::size_t i = 0; i < 6; ++i)
        for (auto provenance : {f::Provenance::Estimated, f::Provenance::Assumed}) {
            auto d = scientificDefinition;
            mechanicalSources(d)[i]->provenance = provenance;
            throws<std::invalid_argument>([&] { FixedRwdModel m(d); }, "SourcePolicyRejectsEstimatedOrAssumed");
        }
    fd = fuelDefinition();
    fd.sourcePolicy = f::SourcePolicy::Scientific;
    for (auto* m : fuelSources(fd))
        m->provenance = f::Provenance::Measured;
    const RwdFuelBridge scientific{FixedRwdModel(scientificDefinition), f::FuelModel(fd)};
    auto measuredInput = input();
    measuredInput.mechanical.actualRearWheelOmegaRadS.source.provenance =
        std::get<ShaftTorque>(measuredInput.mechanical.torque).source.provenance =
            measuredInput.source->provenance = measuredInput.accessory->source.provenance =
                measuredInput.dfcoControl->source.provenance = f::Provenance::Measured;
    require(available(scientific.evaluate(measuredInput).fuel).scientificValidation == f::ScientificValidation::Unvalidated,
            "source permission is not authenticity or validation");
    for (auto provenance : {f::Provenance::Estimated, f::Provenance::Assumed})
        for (auto modify : std::vector<std::function<void(FuelBridgeInput&)>>{
                 [=](auto& q) { q.mechanical.actualRearWheelOmegaRadS.source.provenance = provenance; },
                 [=](auto& q) { std::get<ShaftTorque>(q.mechanical.torque).source.provenance = provenance; },
                 [=](auto& q) { q.source->provenance = provenance; },
                 [=](auto& q) { q.accessory->source.provenance = provenance; },
                 [=](auto& q) { q.dfcoControl->source.provenance = provenance; }}) {
            auto q = measuredInput;
            modify(q);
            throws<std::invalid_argument>([&] { scientific.evaluate(q); }, "SourcePolicyRejectsEstimatedOrAssumed");
        }
    // A measured operating point never launders assumed mechanical inputs.
    const auto mixed = bound.evaluate(measuredInput);
    require(mixed.mechanical.configuration->gear.source == source("1") &&
                mixed.mechanical.configuration->gearRatio.source == source("1") &&
                mixed.mechanical.configuration->finalDriveRatio.source == source("1") &&
                mixed.mechanical.configuration->driveEfficiency.source == source("1") &&
                mixed.mechanical.configuration->backdriveEfficiency.source == source("1") &&
                mixed.mechanical.configuration->wheelSpeed.source == source("1") &&
                mixed.mechanical.query.actualRearWheelOmegaRadS.source == measuredInput.mechanical.actualRearWheelOmegaRadS.source &&
                std::get<ShaftTorque>(mixed.mechanical.query.torque).source == std::get<ShaftTorque>(measuredInput.mechanical.torque).source,
            "full mechanical metadata remains independent from measured S0 source");
    auto unavailableInput = measuredInput;
    unavailableInput.accessory.reset();
    const auto missing = bound.evaluate(unavailableInput);
    unavailable(missing.fuel, f::UnavailableReason::MissingAccessory);
    require(missing.mechanical.configuration == mixed.mechanical.configuration, "unavailable keeps complete mechanical configuration");
    for (auto provenance : {f::Provenance::OfficialSpec, f::Provenance::Measured, f::Provenance::Calibrated,
                            f::Provenance::Estimated, f::Provenance::Assumed}) {
        auto d = definition();
        d.gear.source.provenance = provenance;
        require(FixedRwdModel(d).resolve(query()).scientificValidation == f::ScientificValidation::Unvalidated,
                "all five classes exploratory, no source authentication");
    }
}

void sourceFreeze() {
    auto d = definition();
    auto fd = fuelDefinition();
    FixedRwdModel model(d);
    f::FuelModel fuel(fd);
    RwdFuelBridge bound(model, fuel);
    d.gearRatio.value = 10;
    d.gear.label = "edited";
    d.gearRatio.source.sourceReference = "edited reference";
    fd.bsfc->bsfcKgJ[0] = 1;
    model = FixedRwdModel(definition(1, 1, 1));
    fuel = f::FuelModel(fd);
    auto q = input();
    const auto first = bound.evaluate(q);
    q.mechanical.actualRearWheelOmegaRadS.value = 30;
    q.mechanical.actualRearWheelOmegaRadS.source.dataIdentity = "edited query";
    require(first.mechanical.configuration->gearRatio.value == 1.25 &&
                first.mechanical.configuration->gear.label == "synthetic-fixed-gear" &&
                first.mechanical.query.actualRearWheelOmegaRadS.value == 25 &&
                first.mechanical.query.actualRearWheelOmegaRadS.source.dataIdentity == "synthetic/no-file",
            "immutable definition and owned original query");
    near(available(first.fuel).fuelRateKgS, 0.417 * 6425 / 3600000, "fuel model copy frozen too");
    const auto second = bound.evaluate(input());
    require(second.operatingPoint == first.operatingPoint && available(second.fuel) == available(first.fuel),
            "repeat pure evaluation identical");
    require(first.mechanical.configuration == second.mechanical.configuration, "same frozen mechanical instance");
    const auto another = bridge().evaluate(input());
    require(first.mechanical.configuration != another.mechanical.configuration &&
                first.mechanical.configuration->configurationId == another.mechanical.configuration->configurationId,
            "labels do not grant frozen instance identity");
    static_assert(std::variant_size_v<TorqueAuthority> == 2);
    static_assert(std::is_same_v<decltype(first.mechanical.configuration)::element_type, const FixedRwdDefinition>);
    static_assert(std::is_same_v<decltype(bound.fuelModel()), const f::FuelModel&>);
}

void bridgeOracle() {
    const auto bound = bridge();
    for (const auto& q : {input(), input(210, false)}) {
        const auto e = bound.evaluate(q);
        oracle(e.mechanical, Direction::Drive, 48, 210, 6000, 5250);
        require(e.operatingPoint.shaftTorqueNm == 48 && e.operatingPoint.engineSpeedRadS == 125 &&
                    e.operatingPoint.shaftSpeedRadS == 125 && e.operatingPoint.mode == f::Mode::FiredCoupled,
                "S0 shaft station is not engine torque 51.4");
        const auto fuel = available(e.fuel);
        near(fuel.enginePowerW, 6425, "accessory added once");
        near(fuel.engineTorqueNm, 51.4, "map station before external accessory");
        near(fuel.fuelRateKgS, 0.417 * 6425 / 3600000, "independent DES fuel oracle");
        require(fuel.branch == f::Branch::Bsfc && fuel.scientificValidation == f::ScientificValidation::Unvalidated,
                "original S0 branch, unvalidated");
    }
    auto detached = bound.evaluate(input());
    detached.mechanical.shaftTorqueNm = 51.4;
    detached.operatingPoint.shaftTorqueNm = 51.4;
    require(bound.evaluate(input()).operatingPoint.shaftTorqueNm == 48, "cached/caller-composed resolution has no authority");
}

void bridgeZeroIdle() {
    const auto bound = bridge();
    auto q = input(0);
    q.accessory->powerW = 0;
    auto e = bound.evaluate(q);
    require(e.mechanical.direction == Direction::Zero && !e.mechanical.reportedEfficiency, "zero mechanical port");
    unavailable(e.fuel, f::UnavailableReason::NonPositiveEnginePower);
    q.accessory->powerW = 425;
    throws<std::domain_error>([&] { bound.evaluate(q); }, "MapOutOfDomain");
    auto fd = fuelDefinition();
    fd.bsfc->torqueAxisNm = {3.4};
    const auto lowLoad = RwdFuelBridge(FixedRwdModel(definition()), f::FuelModel(fd)).evaluate(q);
    near(available(lowLoad.fuel).engineTorqueNm, 3.4, "positive accessory engine torque on zero shaft torque");
    near(available(lowLoad.fuel).fuelRateKgS, 0.417 * 425 / 3600000, "no pseudo-zero fuel");
    q.mode = f::Mode::DecoupledIdle;
    for (double speed : {0., 6., 25.}) {
        q.mechanical.actualRearWheelOmegaRadS.value = speed;
        const auto idle = bound.evaluate(q);
        require(idle.operatingPoint.engineSpeedRadS == 67 && idle.operatingPoint.shaftSpeedRadS == 5 * speed &&
                    idle.operatingPoint.shaftTorqueNm == 0 && available(idle.fuel).branch == f::Branch::Idle,
                "decoupled idle independent engine and actual shaft speeds");
        near(available(idle.fuel).fuelRateKgS, 0.0007, "separate idle consumption");
    }
    q = input(48);
    q.mode = f::Mode::DecoupledIdle;
    throws<std::domain_error>([&] { bound.evaluate(q); }, "InconsistentDecoupledIdlePort");
    q = input(0, true, 0);
    for (auto mode : {f::Mode::FiredCoupled, f::Mode::Overrun}) {
        q.mode = mode;
        throws<std::domain_error>([&] { bound.evaluate(q); }, "UnsupportedSubIdleCoupling");
    }
    throws<std::domain_error>([&] { bound.evaluate(input(1, true, 0)); }, "UnsupportedStaticLoadedPort");
    const RwdFuelBridge ideal(FixedRwdModel(definition(1, 1, 1)), f::FuelModel(fuelDefinition()));
    q = input(0, true, std::nextafter(67., 0.));
    throws<std::domain_error>([&] { ideal.evaluate(q); }, "UnsupportedSubIdleCoupling");
    q = input(0, true, 67);
    q.mode = f::Mode::Overrun;
    q.accessory->powerW = 0;
    unavailable(ideal.evaluate(q).fuel, f::UnavailableReason::NoApplicableDfco);
}

void bridgeDfcoUnavailable() {
    auto q = input(-42);
    const auto bound = bridge();
    const auto negative = bound.evaluate(q);
    oracle(negative.mechanical, Direction::Backdrive, -42, -240, -5250, -6000);
    unavailable(negative.fuel, f::UnavailableReason::NonPositiveEnginePower);
    q.mode = f::Mode::Overrun;
    const auto dfco = available(bound.evaluate(q).fuel);
    require(dfco.branch == f::Branch::ExplicitDfco && dfco.fuelRateKgS == 0, "only explicit DFCO is zero fuel");
    near(dfco.enginePowerW, -4825, "negative engine power plus accessory");
    q.dfcoControl.reset();
    unavailable(bound.evaluate(q).fuel, f::UnavailableReason::MissingDfcoControl);
    q = input(-42);
    q.mode = f::Mode::Overrun;
    q.dfcoControl->throttleClosed = false;
    unavailable(bound.evaluate(q).fuel, f::UnavailableReason::NoApplicableDfco);
    auto fd = fuelDefinition();
    fd.dfco.reset();
    unavailable(RwdFuelBridge(FixedRwdModel(definition()), f::FuelModel(fd)).evaluate(q).fuel,
                f::UnavailableReason::NoApplicableDfco);
    fd = fuelDefinition();
    fd.bsfc.reset();
    unavailable(RwdFuelBridge(FixedRwdModel(definition()), f::FuelModel(fd)).evaluate(input()).fuel,
                f::UnavailableReason::MissingBsfcMap);
    fd = fuelDefinition();
    fd.idle.reset();
    q = input(0);
    q.mode = f::Mode::DecoupledIdle;
    unavailable(RwdFuelBridge(FixedRwdModel(definition()), f::FuelModel(fd)).evaluate(q).fuel,
                f::UnavailableReason::MissingIdleMap);
    fd = fuelDefinition();
    fd.idleSpeedRadS.reset();
    const RwdFuelBridge noIdle{FixedRwdModel(definition()), f::FuelModel(fd)};
    unavailable(noIdle.evaluate(input()).fuel, f::UnavailableReason::MissingIdleSpeed);
    const auto missingIdle = noIdle.evaluate(q);
    require(!missingIdle.operatingPoint.engineSpeedRadS, "no invented idle engine speed");
    unavailable(missingIdle.fuel, f::UnavailableReason::MissingIdleSpeed);
    auto malformed = q;
    malformed.accessory->powerW = std::nan("");
    throws<std::domain_error>([&] { noIdle.evaluate(malformed); }, "invalid accessory power");
    malformed = q;
    malformed.source->siUnits = "wrong";
    throws<std::invalid_argument>([&] { noIdle.evaluate(malformed); }, "incompatible SI units");
    q.timeS.reset();
    unavailable(noIdle.evaluate(q).fuel, f::UnavailableReason::MissingOperatingInput);
    for (auto modify : std::vector<std::function<void(FuelBridgeInput&)>>{
             [](auto& p) { p.timeS.reset(); }, [](auto& p) { p.temperatureK.reset(); },
             [](auto& p) { p.mode.reset(); }, [](auto& p) { p.source.reset(); }}) {
        q = input();
        modify(q);
        unavailable(bound.evaluate(q).fuel, f::UnavailableReason::MissingOperatingInput);
    }
    q = input();
    q.accessory.reset();
    unavailable(bound.evaluate(q).fuel, f::UnavailableReason::MissingAccessory);
    for (double speed : {0.0, -0.0}) {
        q = input(0);
        q.mechanical.actualRearWheelOmegaRadS.value = speed;
        q.mode.reset();
        const auto missingMode = bound.evaluate(q);
        require(!missingMode.operatingPoint.engineSpeedRadS, "missing mode must not invent engine speed");
        unavailable(missingMode.fuel, f::UnavailableReason::MissingOperatingInput);
        q.mode = static_cast<f::Mode>(-1);
        throws<std::invalid_argument>([&] { bound.evaluate(q); }, "invalid operating mode");
    }
    // Negative shaft torque can still require positive fuel with an accessory.
    fd = fuelDefinition();
    fd.bsfc->torqueAxisNm = {3.05}; // (-43.75 + 425)/125
    q = input(-0.35);
    const auto accessoryDriven = RwdFuelBridge(FixedRwdModel(definition()), f::FuelModel(fd)).evaluate(q);
    require(accessoryDriven.mechanical.direction == Direction::Backdrive, "direction is torque, not engine power");
    near(available(accessoryDriven.fuel).enginePowerW, 381.25, "accessory can turn engine power positive");
}

void bridgeStrictDomain() {
    const auto bound = bridge();
    auto q = input();
    q.mechanical.actualRearWheelOmegaRadS.value = std::nextafter(25., inf);
    throws<std::domain_error>([&] { bound.evaluate(q); }, "MapOutOfDomain");
    for (double temperature : {std::nextafter(300., 0.), std::nextafter(400., inf)}) {
        q = input();
        q.temperatureK = temperature;
        throws<std::domain_error>([&] { bound.evaluate(q); }, "BsfcThermalOutOfDomain");
    }
    // Binary-exact ideal ratios preserve torque/speed one-ULP perturbations.
    auto fd = fuelDefinition();
    fd.bsfc = f::BsfcMap{{128, 256}, {32, 64}, {1e-7, 1e-7, 1e-7, 1e-7}, {300, 400}, f::MapStation::EngineBrakeOutputBeforeExternalAccessories, source("rad/s;N*m;K;kg/J")};
    const RwdFuelBridge exact(FixedRwdModel(definition(1, 1, 1)), f::FuelModel(fd));
    for (bool shaft : {true, false}) {
        for (double torque : {32., 64.})
            for (double speed : {128., 256.}) {
                q = input(torque, shaft, speed);
                q.accessory->powerW = 0;
                available(exact.evaluate(q).fuel);
            }
        for (double torque : {std::nextafter(32., 0.), std::nextafter(64., inf)}) {
            q = input(torque, shaft, 128);
            q.accessory->powerW = 0;
            throws<std::domain_error>([&] { exact.evaluate(q); }, "MapOutOfDomain");
        }
        for (double speed : {std::nextafter(128., 0.), std::nextafter(256., inf)}) {
            q = input(32, shaft, speed);
            q.accessory->powerW = 0;
            throws<std::domain_error>([&] { exact.evaluate(q); }, "MapOutOfDomain");
        }
    }
    for (auto modify : std::vector<std::function<void(FuelBridgeInput&)>>{
             [](auto& p) { p.timeS = std::nan(""); },
             [](auto& p) { p.temperatureK = inf; },
             [](auto& p) { p.accessory->powerW = -1; },
             [](auto& p) { p.accessory->powerW = std::nan(""); },
             [](auto& p) { p.accessory->ownership = f::AccessoryOwnership::Independent; }}) {
        q = input();
        modify(q);
        throws<std::domain_error>([&] { bound.evaluate(q); });
    }
    q = input();
    q.mode = static_cast<f::Mode>(99);
    throws<std::invalid_argument>([&] { bound.evaluate(q); }, "invalid operating mode");
}

void heldAtomicity() {
    const auto bound = bridge();
    f::FuelLedger ledger(bound.fuelModel(), {0, 0.093, source("kg")}, {f::Mode::FiredCoupled, f::Mode::Overrun});
    const auto before = ledger.snapshot();
    const auto evaluation = bound.evaluate(input());
    const auto trial = ledger.makeHeldTrial(evaluation.operatingPoint, 2);
    const auto alternate = ledger.makeHeldTrial(bound.evaluate(input()).operatingPoint, 1);
    near(trial.deltaFuelKg(), 2 * 0.417 * 6425 / 3600000, "existing ledger held oracle");
    near(trial.deltaAccessoryEnergyJ(), 850, "existing ledger accessory oracle");
    require(ledger.snapshot() == before, "pure bridge/repeated fuel trials preserve every accepted field");
    auto bad = input();
    bad.mechanical.actualRearWheelOmegaRadS.value = 0;
    throws<std::domain_error>([&] { bound.evaluate(bad); }, "UnsupportedStaticLoadedPort");
    require(ledger.snapshot() == before, "failed mechanical trial preserves fuel");
    ledger.commit(trial);
    const auto accepted = ledger.snapshot();
    require(accepted.generation == 1 && accepted.timeS == 2 &&
                accepted.acceptedInterval->operatingPoint == evaluation.operatingPoint,
            "accepted once by S0");
    near(accepted.consumedFuelKg, 2 * 0.417 * 6425 / 3600000, "accepted mass");
    near(accepted.accessoryEnergyJ, 850, "accepted mechanical accessory energy");
    bound.evaluate(input());
    throws<std::domain_error>([&] { ledger.commit(trial); }, "StaleFuelTrial");
    throws<std::domain_error>([&] { ledger.commit(alternate); }, "StaleFuelTrial");
    require(ledger.snapshot() == accepted, "reevaluation/duplicate/stale cannot debit again");
    bad = input(-42);
    bad.mode = f::Mode::Overrun;
    bad.timeS = 2;
    bad.dfcoControl->throttleClosed = false;
    throws<std::domain_error>([&] { ledger.makeHeldTrial(bound.evaluate(bad).operatingPoint, 4); }, "UnavailableFuelInterval");
    require(ledger.snapshot() == accepted, "unavailable held trial cannot become zero fuel");
    bad.dfcoControl->throttleClosed = true;
    const auto dfco = ledger.makeHeldTrial(bound.evaluate(bad).operatingPoint, 4);
    require(ledger.snapshot() == accepted, "DFCO trial does not change branch history");
    ledger.commit(dfco);
    require(ledger.snapshot().consumedFuelKg == accepted.consumedFuelKg &&
                ledger.snapshot().acceptedInterval->evaluation.branch == f::Branch::ExplicitDfco,
            "accepted explicit DFCO consumes no fuel");
    near(ledger.snapshot().accessoryEnergyJ, 1700, "accessory held during DFCO too");
    // This test intentionally fixes the bridge. S0 does NOT check mechanical
    // configuration/torque transactions; there is no new ledger in this slice.
}

struct Case {
    std::string_view name;
    void (*run)();
};
constexpr Case cases[]{
    {"drive_authorities", driveAuthorities}, {"backdrive_authorities", backdriveAuthorities}, {"slip_capability", slipCapability}, {"strict_configuration", strictConfiguration}, {"strict_query", strictQuery}, {"numeric_extremes", numericExtremes}, {"loss_resolution", lossResolution}, {"metadata_policy", metadataPolicy}, {"source_freeze", sourceFreeze}, {"bridge_oracle", bridgeOracle}, {"bridge_zero_idle", bridgeZeroIdle}, {"bridge_dfco_unavailable", bridgeDfcoUnavailable}, {"bridge_strict_domain", bridgeStrictDomain}, {"held_atomicity", heldAtomicity}};
} // namespace

int main(int argc, char** argv) {
    try {
        require(argc == 2, "usage: vehicle_rwd_tests <case>");
        for (const auto& test : cases)
            if (test.name == argv[1]) {
                test.run();
                std::cout << "PASS rwd." << test.name << '\n';
                return 0;
            }
        throw std::invalid_argument("unknown rwd test case");
    } catch (const std::exception& e) {
        std::cerr << "FAIL: " << e.what() << '\n';
        return 1;
    }
}
