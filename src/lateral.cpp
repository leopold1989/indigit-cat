#include "vehicle/lateral.hpp"

#include <cmath>
#include <stdexcept>
#include <string>

namespace vehicle::lateral {

namespace {

void requirePositive(double value, const char* name) {
    if (!std::isfinite(value) || value <= 0.0) {
        throw std::invalid_argument(std::string(name) + " must be finite and positive");
    }
}

double finiteResult(double value, const char* name) {
    if (!std::isfinite(value)) {
        throw std::runtime_error(std::string(name) + " is non-finite");
    }
    return value;
}

bool finiteState(const State& s) {
    return std::isfinite(s.lateralVelocityMps) && std::isfinite(s.yawRateRadS);
}

void checkCandidate(const State& s) {
    if (!finiteState(s)) {
        throw std::runtime_error("lateral RK4 candidate state is non-finite");
    }
}

// Parameters are validated by the public entry point.
double computeUndersteerGradient(const Parameters& p) {
    const double wheelbase = finiteResult(p.frontAxleToCgM + p.rearAxleToCgM, "wheelbase");
    return finiteResult((p.massKg / wheelbase) *
                            (p.rearAxleToCgM / p.frontCorneringStiffnessNPerRad -
                             p.frontAxleToCgM / p.rearCorneringStiffnessNPerRad),
                        "understeer gradient");
}

double steadyDenominator(const Parameters& p, double speedMps) {
    const double wheelbase = p.frontAxleToCgM + p.rearAxleToCgM;
    const double k = computeUndersteerGradient(p);
    return finiteResult(wheelbase + k * speedMps * speedMps, "steady-state denominator");
}

struct Rate {
    double dLateralVelocity;
    double dYawRate;
};

Rate derivatives(const Parameters& p, double speedMps, double steerRad, const State& s,
                 const ExternalInput& input) {
    const double a = p.frontAxleToCgM;
    const double b = p.rearAxleToCgM;
    // Slip angles at each axle (Rajamani, Vehicle Dynamics and Control, ch. 2).
    const double alphaFront = steerRad - (s.lateralVelocityMps + a * s.yawRateRadS) / speedMps;
    const double alphaRear = (b * s.yawRateRadS - s.lateralVelocityMps) / speedMps;
    const double forceFront = p.frontCorneringStiffnessNPerRad * alphaFront;
    const double forceRear = p.rearCorneringStiffnessNPerRad * alphaRear;
    const Rate rate{
        (forceFront + forceRear) / p.massKg - speedMps * s.yawRateRadS +
            input.lateralForceN / p.massKg,
        (a * forceFront - b * forceRear) / p.yawInertiaKgM2 +
            input.yawMomentNm / p.yawInertiaKgM2,
    };
    if (!std::isfinite(forceFront) || !std::isfinite(forceRear) ||
        !std::isfinite(rate.dLateralVelocity) || !std::isfinite(rate.dYawRate)) {
        throw std::runtime_error("lateral force or derivative is non-finite");
    }
    return rate;
}

} // namespace

void validate(const Parameters& p, double speedMps) {
    requirePositive(p.massKg, "massKg");
    requirePositive(p.yawInertiaKgM2, "yawInertiaKgM2");
    requirePositive(p.frontAxleToCgM, "frontAxleToCgM");
    requirePositive(p.rearAxleToCgM, "rearAxleToCgM");
    requirePositive(p.frontCorneringStiffnessNPerRad, "frontCorneringStiffnessNPerRad");
    requirePositive(p.rearCorneringStiffnessNPerRad, "rearCorneringStiffnessNPerRad");
    if (!std::isfinite(speedMps) || speedMps < minimumSpeedMps) {
        throw std::invalid_argument("speedMps must be finite and at least minimumSpeedMps");
    }
}

double understeerGradient(const Parameters& p) {
    validate(p, minimumSpeedMps);
    return computeUndersteerGradient(p);
}

double steadyStateYawGain(const Parameters& p, double speedMps) {
    validate(p, speedMps);
    const double denominator = steadyDenominator(p, speedMps);
    if (denominator == 0.0) {
        throw std::domain_error("steady-state equilibrium is singular");
    }
    return finiteResult(speedMps / denominator, "steady-state yaw gain");
}

double steadyStateRadiusM(const Parameters& p, double speedMps, double steerRad) {
    validate(p, speedMps);
    if (!std::isfinite(steerRad) || steerRad == 0.0) {
        throw std::invalid_argument("steerRad must be finite and non-zero for a finite radius");
    }
    const double denominator = steadyDenominator(p, speedMps);
    if (denominator == 0.0) {
        throw std::domain_error("steady-state equilibrium is singular");
    }
    return finiteResult(denominator / steerRad, "steady-state radius");
}

bool isStableAtSpeed(const Parameters& p, double speedMps) {
    validate(p, speedMps);
    return steadyDenominator(p, speedMps) > 0.0;
}

AdvanceStages advanceWithStages(const Parameters& p, const State& s, double speedMps, double steerRad,
                                double stepS, const ExternalInput& input) {
    validate(p, speedMps);
    requirePositive(stepS, "stepS");
    if (!std::isfinite(steerRad)) {
        throw std::invalid_argument("steerRad must be finite");
    }
    if (!std::isfinite(input.lateralForceN) || !std::isfinite(input.yawMomentNm)) {
        throw std::invalid_argument("external lateral input must be finite");
    }
    if (!finiteState(s)) {
        throw std::invalid_argument("lateral state must be finite");
    }
    const Rate k1 = derivatives(p, speedMps, steerRad, s, input);
    const State s2{s.lateralVelocityMps + 0.5 * stepS * k1.dLateralVelocity,
                   s.yawRateRadS + 0.5 * stepS * k1.dYawRate};
    checkCandidate(s2);
    const Rate k2 = derivatives(p, speedMps, steerRad, s2, input);
    const State s3{s.lateralVelocityMps + 0.5 * stepS * k2.dLateralVelocity,
                   s.yawRateRadS + 0.5 * stepS * k2.dYawRate};
    checkCandidate(s3);
    const Rate k3 = derivatives(p, speedMps, steerRad, s3, input);
    const State s4{s.lateralVelocityMps + stepS * k3.dLateralVelocity,
                   s.yawRateRadS + stepS * k3.dYawRate};
    checkCandidate(s4);
    const Rate k4 = derivatives(p, speedMps, steerRad, s4, input);
    const State endpoint{
        s.lateralVelocityMps + stepS / 6.0 * (k1.dLateralVelocity + 2.0 * k2.dLateralVelocity + 2.0 * k3.dLateralVelocity + k4.dLateralVelocity),
        s.yawRateRadS + stepS / 6.0 * (k1.dYawRate + 2.0 * k2.dYawRate + 2.0 * k3.dYawRate + k4.dYawRate),
    };
    checkCandidate(endpoint);
    return {endpoint, {s, s2, s3, s4}};
}

State advance(const Parameters& p, const State& s, double speedMps, double steerRad,
              double stepS, const ExternalInput& input) {
    return advanceWithStages(p, s, speedMps, steerRad, stepS, input).endpoint;
}

} // namespace vehicle::lateral
