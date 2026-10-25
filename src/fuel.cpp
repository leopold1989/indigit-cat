#include "vehicle/fuel.hpp"
#include "vehicle/detail/fuel_metadata.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>
#include <utility>

namespace vehicle::fuel {
namespace {

void require(bool condition, const char* message) {
    if (!condition)
        throw std::invalid_argument(std::string("fuel: ") + message);
}

void domain(bool condition, const char* message) {
    if (!condition)
        throw std::domain_error(std::string("fuel: ") + message);
}

} // namespace

namespace detail {
void validateMetadata(const Metadata& m, const char* units, SourcePolicy policy, const std::string& identity) {
    switch (m.provenance) {
    case Provenance::OfficialSpec:
    case Provenance::Measured:
    case Provenance::Calibrated:
        break;
    case Provenance::Estimated:
    case Provenance::Assumed:
        require(policy == SourcePolicy::Exploratory, "SourcePolicyRejectsEstimatedOrAssumed");
        break;
    default:
        require(false, "invalid provenance");
    }
    for (const auto* text : {&m.sourceReference, &m.modelVersion, &m.applicableIdentity,
                             &m.originalUnits, &m.extractionDate, &m.licenseStatus,
                             &m.uncertainty, &m.dataIdentity})
        require(text->find_first_not_of(" \t\r\n") != std::string::npos, "missing source metadata");
    require(m.siUnits == units, "missing or incompatible SI units");
    require(m.applicableIdentity == identity, "source contradicts model applicability identity");
}
} // namespace detail

namespace {
using detail::validateMetadata;

void range(const Range& r, double minimum, const char* message) {
    require(std::isfinite(r.lo) && std::isfinite(r.hi) && r.lo >= minimum && r.lo <= r.hi, message);
}

void positiveRange(const Range& r, const char* message) {
    range(r, 0, message);
    require(r.lo > 0, message);
}

bool contains(const Range& r, double x) {
    return x >= r.lo && x <= r.hi;
}

void axis(const std::vector<double>& xs, bool positive) {
    require(!xs.empty(), "empty map axis");
    for (std::size_t i = 0; i < xs.size(); ++i) {
        require(std::isfinite(xs[i]) && (positive ? xs[i] > 0 : xs[i] >= 0), "invalid map axis node");
        require(i == 0 || xs[i] > xs[i - 1], "map axis must strictly increase");
    }
}

void positiveNodes(const std::vector<double>& xs) {
    for (double x : xs)
        require(std::isfinite(x) && x > 0, "map consumption nodes must be finite and positive");
}

void validate(const FuelModelDefinition& d) {
    require(d.configurationId.find_first_not_of(" \t\r\n") != std::string::npos, "missing configuration identity");
    require(d.applicableIdentity.find_first_not_of(" \t\r\n") != std::string::npos, "missing applicability identity");
    require(d.sourcePolicy == SourcePolicy::Scientific || d.sourcePolicy == SourcePolicy::Exploratory, "invalid source policy");
    require(!(d.bsfc && d.directRate), "ambiguous BSFC and direct fuel-rate maps");
    if (d.idleSpeedRadS) {
        validateMetadata(d.idleSpeedRadS->source, "rad/s", d.sourcePolicy, d.applicableIdentity);
        require(std::isfinite(d.idleSpeedRadS->value) && d.idleSpeedRadS->value > 0, "invalid idle speed");
    }
    if (d.bsfc) {
        const auto& m = *d.bsfc;
        validateMetadata(m.source, "rad/s;N*m;K;kg/J", d.sourcePolicy, d.applicableIdentity);
        require(m.station == MapStation::EngineBrakeOutputBeforeExternalAccessories, "unsupported BSFC station/accessory boundary");
        axis(m.speedAxisRadS, true);
        axis(m.torqueAxisNm, true);
        require(m.speedAxisRadS.size() <= std::numeric_limits<std::size_t>::max() / m.torqueAxisNm.size(), "grid size overflow");
        require(m.bsfcKgJ.size() == m.speedAxisRadS.size() * m.torqueAxisNm.size(), "incomplete BSFC grid");
        positiveNodes(m.bsfcKgJ);
        positiveRange(m.temperatureK, "invalid BSFC thermal domain");
    }
    if (d.idle) {
        const auto& m = *d.idle;
        validateMetadata(m.source, "rad/s;W;K;kg/s", d.sourcePolicy, d.applicableIdentity);
        require(std::isfinite(m.idleSpeedRadS) && m.idleSpeedRadS > 0, "invalid idle map speed");
        require(!d.idleSpeedRadS || m.idleSpeedRadS == d.idleSpeedRadS->value, "idle map contradicts declared idle speed");
        axis(m.accessoryAxisW, false);
        require(m.fuelRateKgS.size() == m.accessoryAxisW.size(), "incomplete idle map");
        positiveNodes(m.fuelRateKgS);
        positiveRange(m.temperatureK, "invalid idle thermal domain");
    }
    if (d.directRate) {
        const auto& m = *d.directRate;
        validateMetadata(m.source, "rad/s;N*m;K;kg/s", d.sourcePolicy, d.applicableIdentity);
        require(m.station == MapStation::EngineBrakeOutputBeforeExternalAccessories, "unsupported direct-rate station/accessory boundary");
        axis(m.speedAxisRadS, true);
        axis(m.torqueAxisNm, true);
        require(m.speedAxisRadS.size() <= std::numeric_limits<std::size_t>::max() / m.torqueAxisNm.size(), "grid size overflow");
        require(m.fuelRateKgS.size() == m.speedAxisRadS.size() * m.torqueAxisNm.size(), "incomplete direct-rate grid");
        positiveNodes(m.fuelRateKgS);
        positiveRange(m.temperatureK, "invalid direct-rate thermal domain");
    }
    if (d.dfco) {
        const auto& r = *d.dfco;
        validateMetadata(r.source, "rad/s;W;K;1", d.sourcePolicy, d.applicableIdentity);
        positiveRange(r.speedRadS, "invalid DFCO speed domain");
        range(r.enginePowerW, -std::numeric_limits<double>::max(), "invalid DFCO power domain");
        require(r.enginePowerW.hi <= 0, "DFCO power must be nonpositive");
        range(r.accessoryPowerW, 0, "invalid DFCO accessory domain");
        positiveRange(r.temperatureK, "invalid DFCO thermal domain");
    }
}

struct Cell {
    std::size_t lo, hi;
    double weight;
};

Cell locate(const std::vector<double>& xs, double x) {
    // Exact boundaries, including singletons. No epsilon, clamp or extrapolation.
    domain(x >= xs.front() && x <= xs.back(), "MapOutOfDomain");
    if (xs.size() == 1)
        return {0, 0, 0};
    const auto upper = std::upper_bound(xs.begin(), xs.end(), x);
    const auto lo = std::min(static_cast<std::size_t>(upper - xs.begin() - 1), xs.size() - 2);
    return {lo, lo + 1, (x - xs[lo]) / (xs[lo + 1] - xs[lo])};
}

double bsfc(const BsfcMap& m, double speed, double torque, double temperature) {
    domain(contains(m.temperatureK, temperature), "BsfcThermalOutOfDomain");
    const auto s = locate(m.speedAxisRadS, speed), t = locate(m.torqueAxisNm, torque);
    const auto node = [&](std::size_t i, std::size_t j) { return m.bsfcKgJ[i * m.torqueAxisNm.size() + j]; };
    return std::lerp(std::lerp(node(s.lo, t.lo), node(s.lo, t.hi), t.weight),
                     std::lerp(node(s.hi, t.lo), node(s.hi, t.hi), t.weight), s.weight);
}

double idleRate(const IdleMap& m, double accessory, double temperature) {
    domain(contains(m.temperatureK, temperature), "IdleThermalOutOfDomain");
    const auto a = locate(m.accessoryAxisW, accessory);
    return std::lerp(m.fuelRateKgS[a.lo], m.fuelRateKgS[a.hi], a.weight);
}

double directRate(const DirectFuelRateMap& m, double speed, double torque, double temperature) {
    domain(contains(m.temperatureK, temperature), "DirectRateThermalOutOfDomain");
    const auto s = locate(m.speedAxisRadS, speed), t = locate(m.torqueAxisNm, torque);
    const auto node = [&](std::size_t i, std::size_t j) { return m.fuelRateKgS[i * m.torqueAxisNm.size() + j]; };
    return std::lerp(std::lerp(node(s.lo, t.lo), node(s.lo, t.hi), t.weight),
                     std::lerp(node(s.hi, t.lo), node(s.hi, t.hi), t.weight), s.weight);
}

double product(double a, double b) {
    const double value = a * b;
    domain(std::isfinite(value), "numeric product overflow");
    domain(a == 0 || b == 0 || value != 0, "numeric product underflow");
    return value;
}

double sum(double a, double b) {
    const double value = a + b;
    domain(std::isfinite(value), "numeric sum overflow");
    return value;
}

void validMode(Mode m) {
    require(m == Mode::FiredCoupled || m == Mode::DecoupledIdle || m == Mode::Overrun, "invalid operating mode");
}

} // namespace

FuelModel::FuelModel(FuelModelDefinition definition) {
    validate(definition);
    definition_ = std::make_shared<const FuelModelDefinition>(std::move(definition));
}

FuelEvaluation FuelModel::evaluate(const ExplicitOperatingPoint& p) const {
    const auto& d = *definition_;
    // Validate even present fields in an otherwise incomplete diagnostic query.
    for (const auto* v : {&p.timeS, &p.engineSpeedRadS, &p.shaftSpeedRadS, &p.shaftTorqueNm, &p.temperatureK})
        if (*v)
            domain(std::isfinite(**v), "non-finite operating input");
    if (p.timeS)
        domain(*p.timeS >= 0, "negative operating time");
    if (p.engineSpeedRadS)
        domain(*p.engineSpeedRadS > 0, "nonpositive engine speed");
    if (p.shaftSpeedRadS)
        domain(*p.shaftSpeedRadS >= 0, "negative shaft speed");
    if (p.temperatureK)
        domain(*p.temperatureK > 0, "nonpositive temperature");
    if (p.mode)
        validMode(*p.mode);
    if (p.source)
        validateMetadata(*p.source, "s;rad/s;N*m;K", d.sourcePolicy, d.applicableIdentity);
    if (p.accessory) {
        validateMetadata(p.accessory->source, "W", d.sourcePolicy, d.applicableIdentity);
        domain(std::isfinite(p.accessory->powerW) && p.accessory->powerW >= 0, "invalid accessory power");
        domain(p.accessory->ownership == AccessoryOwnership::ExternalCrankshaftMechanical, "UnsupportedAccessoryOwnership");
    }
    if (p.dfcoControl)
        validateMetadata(p.dfcoControl->source, "1", d.sourcePolicy, d.applicableIdentity);
    if (!p.timeS || !p.engineSpeedRadS || !p.shaftSpeedRadS || !p.shaftTorqueNm || !p.temperatureK || !p.mode || !p.source)
        return UnavailableFuel{UnavailableReason::MissingOperatingInput};
    if (!d.idleSpeedRadS)
        return UnavailableFuel{UnavailableReason::MissingIdleSpeed};
    if (!p.accessory)
        return UnavailableFuel{UnavailableReason::MissingAccessory};

    const double engineSpeed = *p.engineSpeedRadS, shaftSpeed = *p.shaftSpeedRadS;
    const double idle = d.idleSpeedRadS->value, accessory = p.accessory->powerW;
    if (*p.mode == Mode::DecoupledIdle) {
        domain(engineSpeed == idle && *p.shaftTorqueNm == 0, "inconsistent decoupled idle port");
    } else {
        domain(shaftSpeed >= idle, "UnsupportedSubIdleCoupling");
        domain(engineSpeed == shaftSpeed, "inconsistent coupled speed");
    }
    const double shaftPower = product(*p.shaftTorqueNm, shaftSpeed);
    const double enginePower = sum(shaftPower, accessory);
    const double engineTorque = enginePower / engineSpeed;
    domain(std::isfinite(engineTorque) && (enginePower == 0 || engineTorque != 0), "engine torque overflow/underflow");
    AvailableFuel out{0, Branch::Bsfc, shaftPower, enginePower, engineTorque, {*p.source, d.idleSpeedRadS->source, p.accessory->source}, ScientificValidation::Unvalidated};
    if (*p.mode == Mode::FiredCoupled) {
        if (!(enginePower > 0 && engineTorque > 0))
            return UnavailableFuel{UnavailableReason::NonPositiveEnginePower};
        if (!d.bsfc && !d.directRate)
            return UnavailableFuel{UnavailableReason::MissingBsfcMap};
        if (d.directRate) {
            out.fuelRateKgS = directRate(*d.directRate, engineSpeed, engineTorque, *p.temperatureK);
            out.branch = Branch::DirectRate;
            out.sources.push_back(d.directRate->source);
        } else {
            out.fuelRateKgS = product(bsfc(*d.bsfc, engineSpeed, engineTorque, *p.temperatureK), enginePower);
            out.sources.push_back(d.bsfc->source);
        }
    } else if (*p.mode == Mode::DecoupledIdle) {
        if (!d.idle)
            return UnavailableFuel{UnavailableReason::MissingIdleMap};
        out.fuelRateKgS = idleRate(*d.idle, accessory, *p.temperatureK);
        out.branch = Branch::Idle;
        out.sources.push_back(d.idle->source);
    } else {
        if (!d.dfco)
            return UnavailableFuel{UnavailableReason::NoApplicableDfco};
        if (!p.dfcoControl)
            return UnavailableFuel{UnavailableReason::MissingDfcoControl};
        const auto& r = *d.dfco;
        if (!(engineSpeed > idle && enginePower <= 0 && contains(r.speedRadS, engineSpeed) &&
              contains(r.enginePowerW, enginePower) && contains(r.accessoryPowerW, accessory) &&
              contains(r.temperatureK, *p.temperatureK) && p.dfcoControl->throttleClosed == r.requiredThrottleClosed))
            return UnavailableFuel{UnavailableReason::NoApplicableDfco};
        out.branch = Branch::ExplicitDfco;
        out.sources.push_back(r.source);
        out.sources.push_back(p.dfcoControl->source);
    }
    domain(std::isfinite(out.fuelRateKgS) &&
               (out.branch == Branch::ExplicitDfco ? out.fuelRateKgS == 0 : out.fuelRateKgS > 0),
           "invalid computed fuel rate");
    return out;
}

FuelTrial::FuelTrial(std::shared_ptr<const int> owner, std::shared_ptr<const FuelModelDefinition> configuration,
                     std::uint64_t generation, ExplicitOperatingPoint point, double endTimeS,
                     AvailableFuel evaluation, double deltaFuelKg, double deltaAccessoryEnergyJ)
    : owner_(std::move(owner)), configuration_(std::move(configuration)), generation_(generation),
      point_(std::move(point)), endTimeS_(endTimeS), evaluation_(std::move(evaluation)),
      deltaFuelKg_(deltaFuelKg), deltaAccessoryEnergyJ_(deltaAccessoryEnergyJ) {}

FuelLedger::FuelLedger(FuelModel model, InitialFuel initial, std::vector<Mode> requiredModes)
    : model_(std::move(model)), requiredModes_(std::move(requiredModes)), owner_(std::make_shared<const int>(0)) {
    const auto& d = model_.definition();
    require(std::isfinite(initial.timeS) && initial.timeS >= 0 &&
                std::isfinite(initial.fuelKg) && initial.fuelKg >= 0,
            "invalid explicit initial fuel/time");
    validateMetadata(initial.source, "kg", d.sourcePolicy, d.applicableIdentity);
    require(d.idleSpeedRadS.has_value(), "required idle speed missing");
    require(!requiredModes_.empty(), "required operating modes must be explicit");
    for (std::size_t i = 0; i < requiredModes_.size(); ++i) {
        const auto m = requiredModes_[i];
        validMode(m);
        require(std::find(requiredModes_.begin(), requiredModes_.begin() + i, m) == requiredModes_.begin() + i, "duplicate required mode");
        require(m != Mode::FiredCoupled || d.bsfc.has_value() || d.directRate.has_value(), "required fuel consumption map missing");
        require(m != Mode::DecoupledIdle || d.idle.has_value(), "required idle map missing");
        require(m != Mode::Overrun || d.dfco.has_value(), "required DFCO rule missing");
    }
    accepted_ = std::make_shared<const FuelAccountingState>(
        FuelAccountingState{d.configurationId, 0, initial.timeS, initial.fuelKg, initial.fuelKg, 0, 0,
                            std::move(initial.source), std::nullopt, Coverage::NotStarted, ScientificValidation::Unvalidated});
}

FuelTrial FuelLedger::makeHeldTrial(const ExplicitOperatingPoint& point, double endTimeS) const {
    const auto& s = *accepted_;
    domain(point.timeS && *point.timeS == s.timeS, "NonContinuousHeldInterval");
    domain(std::isfinite(endTimeS) && endTimeS > s.timeS, "held interval must strictly advance");
    domain(s.generation < std::numeric_limits<std::uint64_t>::max(), "generation overflow");
    domain(point.mode && std::find(requiredModes_.begin(), requiredModes_.end(), *point.mode) != requiredModes_.end(), "undeclared held mode");
    const auto result = model_.evaluate(point);
    const auto* available = std::get_if<AvailableFuel>(&result);
    domain(available != nullptr, "UnavailableFuelInterval");
    const double dt = endTimeS - s.timeS;
    domain(std::isfinite(dt) && dt > 0, "invalid held duration");
    const double fuel = product(available->fuelRateKgS, dt);
    const double energy = product(point.accessory->powerW, dt);
    const double consumed = sum(s.consumedFuelKg, fuel), accessory = sum(s.accessoryEnergyJ, energy);
    domain(fuel <= s.remainingFuelKg && consumed <= s.initialFuelKg, "FuelExhausted");
    domain(fuel == 0 || (consumed > s.consumedFuelKg && s.initialFuelKg - consumed < s.remainingFuelKg),
           "fuel increment lost to roundoff");
    domain(energy == 0 || accessory > s.accessoryEnergyJ, "accessory increment lost to roundoff");
    return FuelTrial(owner_, model_.definition_, s.generation, point, endTimeS, *available, fuel, energy);
}

void FuelLedger::commit(const FuelTrial& trial) {
    domain(trial.configuration_ == model_.definition_, "ForeignFuelConfiguration");
    domain(trial.owner_ == owner_, "ForeignFuelLedger");
    domain(trial.generation_ == accepted_->generation, "StaleFuelTrial");
    // Re-evaluate the frozen configuration and original point. No caller-supplied
    // delta or available result is trusted; all validation precedes publication.
    const auto checked = makeHeldTrial(trial.point_, trial.endTimeS_);
    const auto& s = *accepted_;
    const double consumed = sum(s.consumedFuelKg, checked.deltaFuelKg_);
    auto next = std::make_shared<const FuelAccountingState>(
        FuelAccountingState{s.configurationId, s.generation + 1, checked.endTimeS_,
                            s.initialFuelKg, s.initialFuelKg - consumed, consumed,
                            sum(s.accessoryEnergyJ, checked.deltaAccessoryEnergyJ_), s.initialFuelSource,
                            AcceptedInterval{s.timeS, checked.endTimeS_, checked.point_, checked.evaluation_},
                            Coverage::CompleteHeldIntervals, ScientificValidation::Unvalidated});
    accepted_ = std::move(next); // noexcept publication after every check/allocation
}

} // namespace vehicle::fuel
