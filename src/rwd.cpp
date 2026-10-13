#include "vehicle/rwd.hpp"
#include "vehicle/detail/fuel_metadata.hpp"

#include <cmath>
#include <stdexcept>
#include <utility>

namespace vehicle::rwd {
namespace {

void require(bool condition, const char* message) {
    if (!condition)
        throw std::invalid_argument(std::string("rwd: ") + message);
}

void domain(bool condition, const char* message) {
    if (!condition)
        throw std::domain_error(std::string("rwd: ") + message);
}

double product(double a, double b) {
    const double value = a * b;
    domain(std::isfinite(value), "NumericProductOverflow");
    domain(a == 0 || b == 0 || value != 0, "NumericProductUnderflow");
    return value;
}

double quotient(double a, double b) {
    domain(b != 0, "NumericDivisionByZero");
    const double value = a / b;
    domain(std::isfinite(value), "NumericQuotientOverflow");
    domain(a == 0 || value != 0, "NumericQuotientUnderflow");
    return value;
}

bool nonempty(const std::string& text) {
    return text.find_first_not_of(" \t\r\n") != std::string::npos;
}

void scalar(const fuel::DeclaredScalar& s, const FixedRwdDefinition& d, bool efficiency) {
    fuel::detail::validateMetadata(s.source, "1", d.sourcePolicy, d.applicableIdentity);
    require(std::isfinite(s.value) && s.value > 0 && (!efficiency || s.value <= 1),
            "InvalidRatioOrEfficiency");
}

} // namespace

FixedRwdModel::FixedRwdModel(FixedRwdDefinition definition) {
    const auto& d = definition;
    require(nonempty(d.configurationId) && nonempty(d.applicableIdentity) && nonempty(d.modelVersion),
            "MissingModelIdentity");
    require(d.sourcePolicy == fuel::SourcePolicy::Scientific || d.sourcePolicy == fuel::SourcePolicy::Exploratory,
            "InvalidSourcePolicy");
    require(nonempty(d.gear.label), "MissingFixedGearLabel");
    fuel::detail::validateMetadata(d.gear.source, "1", d.sourcePolicy, d.applicableIdentity);
    scalar(d.gearRatio, d, false);
    scalar(d.finalDriveRatio, d, false);
    scalar(d.driveEfficiency, d, true);
    scalar(d.backdriveEfficiency, d, true);
    fuel::detail::validateMetadata(d.wheelSpeed.source, "1", d.sourcePolicy, d.applicableIdentity);
    require(d.wheelSpeed.capability == WheelSpeedCapability::ActualWithSlip ||
                d.wheelSpeed.capability == WheelSpeedCapability::ExplicitNoSlipConstraint,
            "UnsupportedWheelSpeedCapability");
    totalRatio_ = product(d.gearRatio.value, d.finalDriveRatio.value);
    definition_ = std::make_shared<const FixedRwdDefinition>(std::move(definition));
}

MechanicalEvaluation FixedRwdModel::resolve(const MechanicalQuery& q) const {
    const auto& d = *definition_;
    fuel::detail::validateMetadata(q.actualRearWheelOmegaRadS.source, "rad/s", d.sourcePolicy, d.applicableIdentity);
    domain(std::isfinite(q.actualRearWheelOmegaRadS.value) && q.actualRearWheelOmegaRadS.value >= 0,
           "InvalidActualRearWheelSpeed");
    const double torque = std::visit([&](const auto& port) {
        fuel::detail::validateMetadata(port.source, "N*m", d.sourcePolicy, d.applicableIdentity);
        domain(std::isfinite(port.torqueNm), "NonFiniteTorqueAuthority");
        return port.torqueNm;
    },
                                     q.torque);
    const Direction direction = torque > 0 ? Direction::Drive : torque < 0 ? Direction::Backdrive
                                                                           : Direction::Zero;
    const bool shaftAuthority = std::holds_alternative<ShaftTorque>(q.torque);
    const double rearOmega = q.actualRearWheelOmegaRadS.value;
    domain(rearOmega != 0 || direction == Direction::Zero, "UnsupportedStaticLoadedPort");
    const double shaftOmega = product(totalRatio_, rearOmega);
    double shaftTorque = 0, rearTorque = 0;
    std::optional<double> eta;
    if (direction != Direction::Zero) {
        eta = direction == Direction::Drive ? d.driveEfficiency.value : d.backdriveEfficiency.value;
        if (shaftAuthority) {
            shaftTorque = torque;
            // DES-003 fixed evaluation order; never form eta*G or G*Ts first.
            rearTorque = direction == Direction::Drive ? product(product(*eta, torque), totalRatio_)
                                                       : product(quotient(torque, *eta), totalRatio_);
        } else {
            rearTorque = torque;
            shaftTorque = direction == Direction::Drive ? quotient(quotient(torque, totalRatio_), *eta)
                                                        : product(quotient(torque, totalRatio_), *eta);
        }
    }
    const double ps = product(shaftTorque, shaftOmega), pr = product(rearTorque, rearOmega);
    const double loss = ps - pr;
    domain(std::isfinite(loss), "NumericLossOverflow");
    if (eta && *eta == 1)
        domain(ps == pr, "NumericallyUnresolvedLoss");
    domain(loss >= 0, "NegativeTransmissionLoss");
    std::optional<double> reported;
    if (eta) {
        domain(*eta == 1 ? ps == pr : loss > 0, "NumericallyUnresolvedLoss");
        reported = direction == Direction::Drive ? quotient(pr, ps) : quotient(ps, pr);
        domain(*reported > 0 && *reported <= 1, "InvalidReportedEfficiency");
    }
    return {definition_, q, direction, shaftAuthority ? Port::TransmissionInput : Port::RearAxleCombined,
            totalRatio_, shaftOmega, shaftTorque, rearTorque, 0, ps, pr,
            direction == Direction::Backdrive ? -pr : ps,
            direction == Direction::Backdrive ? -ps : pr, loss, eta, reported,
            fuel::ScientificValidation::Unvalidated};
}

RwdFuelBridge::RwdFuelBridge(FixedRwdModel mechanical, fuel::FuelModel fuel)
    : mechanical_(std::move(mechanical)), fuel_(std::move(fuel)) {
    require(mechanical_.definition().applicableIdentity == fuel_.definition().applicableIdentity,
            "BridgeApplicabilityMismatch");
    require(mechanical_.definition().sourcePolicy == fuel_.definition().sourcePolicy,
            "BridgeSourcePolicyMismatch");
}

FuelBridgeEvaluation RwdFuelBridge::evaluate(const FuelBridgeInput& input) const {
    auto mechanical = mechanical_.resolve(input.mechanical);
    const auto& idle = fuel_.definition().idleSpeedRadS;
    fuel::ExplicitOperatingPoint point{input.timeS, std::nullopt, mechanical.shaftOmegaRadS,
                                       mechanical.shaftTorqueNm, input.temperatureK, input.mode,
                                       input.source, input.accessory, input.dfcoControl};
    if (input.mode == fuel::Mode::DecoupledIdle) {
        domain(mechanical.shaftTorqueNm == 0, "InconsistentDecoupledIdlePort");
        if (idle)
            point.engineSpeedRadS = idle->value;
    } else if (input.mode == fuel::Mode::FiredCoupled || input.mode == fuel::Mode::Overrun) {
        if (idle)
            domain(mechanical.shaftOmegaRadS >= idle->value, "UnsupportedSubIdleCoupling");
        point.engineSpeedRadS = mechanical.shaftOmegaRadS;
    }
    auto result = fuel_.evaluate(point);
    // S0 validates all present fields first. With missing idle, a disconnected
    // engine speed cannot be invented. Translate that sole derived missing
    // field to its actual cause; missing caller context keeps S0's precedence.
    if (input.mode == fuel::Mode::DecoupledIdle && !idle &&
        point.timeS && point.temperatureK && point.source)
        result = fuel::UnavailableFuel{fuel::UnavailableReason::MissingIdleSpeed};
    return {std::move(mechanical), std::move(point), std::move(result)};
}

} // namespace vehicle::rwd
