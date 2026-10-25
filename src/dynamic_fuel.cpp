#include "vehicle/dynamic_fuel.hpp"
#include "vehicle/detail/fuel_metadata.hpp"
#include "vehicle/detail/positive_bound.hpp"
#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>

namespace vehicle {
namespace {
void require(bool ok, const char* reason) {
    if (!ok)
        throw std::invalid_argument(std::string("dynamic fuel: ") + reason);
}
void finite(double x) {
    require(std::isfinite(x), "NonFiniteConfigurationOrBound");
}
void positive(double x) {
    finite(x);
    require(x > 0, "RequiredPositiveParameter");
}
void range(fuel::Range r) {
    finite(r.lo);
    finite(r.hi);
    require(r.lo > 0 && r.hi >= r.lo, "InvalidPositiveCompactDomain");
}
void inside(double x, fuel::Range r) {
    finite(x);
    require(x >= r.lo && x <= r.hi, "InitialStateOutsideCompactDomain");
}
void axis(const std::vector<double>& a, bool speed) {
    require(a.size() >= 2, "MechanicalMapRequiresTwoNodesPerAxis");
    for (std::size_t i = 0; i < a.size(); ++i) {
        finite(a[i]);
        require((speed ? a[i] > 0 : a[i] >= 0 && a[i] <= 1) &&
                    (!i || a[i] > a[i - 1]),
                "InvalidMechanicalMapAxis");
    }
}
std::pair<std::size_t, double> cell(const std::vector<double>& a, double x) {
    if (!std::isfinite(x) || x < a.front() || x > a.back())
        throw std::domain_error("dynamic fuel: MechanicalMapOutOfDomain");
    auto i = std::min(static_cast<std::size_t>(std::upper_bound(a.begin(), a.end(), x) - a.begin() - 1), a.size() - 2);
    return {i, (x - a[i]) / (a[i + 1] - a[i])};
}
} // namespace

double evaluateNetMechanicalMap(const NetMechanicalMap& m, double w, double u, double temp) {
    require(m.speedAxisRadS.size() >= 2 && m.controlAxis.size() >= 2 &&
                m.speedAxisRadS.size() <= std::numeric_limits<std::size_t>::max() / m.controlAxis.size() &&
                m.torqueNm.size() == m.speedAxisRadS.size() * m.controlAxis.size(),
            "IncompleteMechanicalMap");
    if (!std::isfinite(temp) || temp < m.temperatureK.lo || temp > m.temperatureK.hi)
        throw std::domain_error("dynamic fuel: MechanicalThermalOutOfDomain");
    const auto [i, x] = cell(m.speedAxisRadS, w);
    const auto [j, y] = cell(m.controlAxis, u);
    auto node = [&](std::size_t s, std::size_t c) { return m.torqueNm[s * m.controlAxis.size() + c]; };
    const double out = std::lerp(std::lerp(node(i, j), node(i, j + 1), y),
                                 std::lerp(node(i + 1, j), node(i + 1, j + 1), y), x);
    if (!std::isfinite(out))
        throw std::domain_error("dynamic fuel: NonFiniteMechanicalTorque");
    return out;
}

DynamicNumericalBound validateDynamicFuel(const DynamicFuelConfig& d) {
    require(!d.configurationId.empty() && !d.applicableIdentity.empty(), "MissingConfigurationIdentity");
    require(d.sourcePolicy == fuel::SourcePolicy::Exploratory, "ExploratoryOnly");
    const auto metadata = [&](const fuel::Metadata& s, const char* units) {
        fuel::detail::validateMetadata(s, units, d.sourcePolicy, d.applicableIdentity);
    };
    metadata(d.chassis.source, "kg;m;m^2;1;s;K;m;Pa;J/K;kg*m^2;N;m/s;rad;kg*m^2;N/rad");
    metadata(d.initial.source, "m;m/s;rad/s;rad;K;rad;m;m/s;rad/s");
    metadata(d.numerics.source, "m/s;rad/s;K;s;kg;J;1");
    metadata(d.mechanicalMap.source, "rad/s;1;N*m;K");
    metadata(d.inventory.source, "kg");
    metadata(d.accessory.source, "W");
    require(d.transmission.applicableIdentity == d.applicableIdentity &&
                d.fuelModel.applicableIdentity == d.applicableIdentity &&
                d.transmission.sourcePolicy == d.sourcePolicy && d.fuelModel.sourcePolicy == d.sourcePolicy,
            "ConfigurationIdentityOrPolicyMismatch");
    rwd::RwdFuelBridge bridge{rwd::FixedRwdModel(d.transmission), fuel::FuelModel(d.fuelModel)};
    require(d.transmission.wheelSpeed.capability == rwd::WheelSpeedCapability::ActualWithSlip, "ActualSlipWheelSpeedRequired");
    require(d.fuelModel.idleSpeedRadS.has_value(), "MissingIdleSpeed");
    require(d.mode == fuel::Mode::FiredCoupled || d.mode == fuel::Mode::Overrun, "FixedForwardCoupledOnly");
    require(!d.fuelModel.directRate || d.mode == fuel::Mode::FiredCoupled, "DirectRateRequiresPositiveFiredMode");
    require(d.mode != fuel::Mode::FiredCoupled || d.fuelModel.bsfc.has_value() || d.fuelModel.directRate.has_value(), "MissingBsfcMap");
    require(d.mode != fuel::Mode::Overrun || (d.fuelModel.dfco && d.dfcoControl), "MissingDfcoRuleOrControl");
    require(d.accessory.ownership == fuel::AccessoryOwnership::ExternalCrankshaftMechanical, "MechanicalAccessoryRequired");
    finite(d.accessory.powerW);
    require(d.accessory.powerW >= 0, "InvalidAccessoryPower");
    finite(d.inventory.fuelKg);
    require(d.inventory.fuelKg >= 0 && d.inventory.timeS == 0, "InvalidInitialInventory");
    const auto& c = d.chassis;
    const auto& b = c.base;
    const auto& n = d.numerics;
    for (double x : {b.massKg, b.wheelRadiusM, c.wheelInertiaKgM2, c.tireStiffnessN,
                     c.slipRegularizationMps, c.tireHeatCapacityJPerK, c.tirePressurePa,
                     c.wheelbaseM, c.frontTrackM, c.rearTrackM, b.durationS, b.stepS,
                     c.ambientTemperatureK, c.roadTemperatureK, c.tireGripOptimalTemperatureK,
                     n.maxInternalStepS, n.fuelAtolKg, n.workAtolJ, n.relativeTolerance})
        positive(x);
    for (double x : {b.dragAreaM2, b.rollingCoefficient, b.frictionCoefficient, b.throttle, b.brake,
                     b.windMps, c.altitudeM, c.cgHeightM, c.frontStaticLoadFraction, c.frontRollStiffnessFraction,
                     c.steerAngleRad, c.crossWindMps, c.crossWindDragAreaM2})
        finite(x);
    require(b.dragAreaM2 >= 0 && b.rollingCoefficient >= 0 && b.frictionCoefficient > 0 &&
                b.throttle >= 0 && b.throttle <= 1 && b.brake >= 0 && b.brake <= 1 &&
                c.cgHeightM >= 0 && c.frontStaticLoadFraction > 0 && c.frontStaticLoadFraction < 1 &&
                c.frontRollStiffnessFraction >= 0 && c.frontRollStiffnessFraction <= 1 &&
                c.crossWindDragAreaM2 >= 0 && c.altitudeM >= -500 && c.altitudeM <= 5000 &&
                c.ambientTemperatureK >= 223.15 && c.ambientTemperatureK <= 333.15 &&
                b.durationS <= 3600 && b.stepS >= .0001 && b.stepS <= .01 &&
                std::ceil(b.durationS / b.stepS) <= 36000000,
            "InvalidChassisOrResourceDomain");
    lateral::validate(c.lateralAssumed.parameters(), n.speedMps.lo);
    // Lateral mass is explicit, not silently replaced with a default.
    require(c.lateralAssumed.massKg == b.massKg, "LateralMassMismatch");
    range(n.speedMps);
    range(n.frontOmegaRadS);
    range(n.rearOmegaRadS);
    range(n.tireTemperatureK);
    require(n.speedMps.hi <= 200 && n.frontOmegaRadS.hi <= 10000 && n.rearOmegaRadS.hi <= 10000 &&
                n.tireTemperatureK.lo >= 200 && n.tireTemperatureK.hi <= 550,
            "CompactDomainOutsideCommonPhysicsDomain");
    for (double x : n.scales)
        positive(x);
    const auto& i = d.initial;
    inside(i.speedMps, n.speedMps);
    inside(i.frontOmegaRadS, n.frontOmegaRadS);
    inside(i.rearOmegaRadS, n.rearOmegaRadS);
    inside(i.frontTemperatureK, n.tireTemperatureK);
    inside(i.rearTemperatureK, n.tireTemperatureK);
    for (double x : {i.positionM, i.frontAngleRad, i.rearAngleRad, i.engineMapTemperatureK,
                     i.headingRad, i.worldXM, i.worldYM, i.lateral.lateralVelocityMps, i.lateral.yawRateRadS})
        finite(x);
    require(i.positionM >= 0 && i.engineMapTemperatureK >= 200 && i.engineMapTemperatureK <= 550, "InvalidInitialPositionOrThermalState");
    const auto& m = d.mechanicalMap;
    axis(m.speedAxisRadS, true);
    axis(m.controlAxis, false);
    range(m.temperatureK);
    require(m.station == fuel::MapStation::EngineBrakeOutputBeforeExternalAccessories, "InvalidNetMechanicalStation");
    require(m.speedAxisRadS.size() <= std::numeric_limits<std::size_t>::max() / m.controlAxis.size() &&
                m.torqueNm.size() == m.speedAxisRadS.size() * m.controlAxis.size(),
            "IncompleteMechanicalMap");
    for (double x : m.torqueNm)
        finite(x);
    const double G = d.transmission.gearRatio.value * d.transmission.finalDriveRatio.value;
    finite(G * n.rearOmegaRadS.lo);
    finite(G * n.rearOmegaRadS.hi);
    require(G * n.rearOmegaRadS.lo > d.fuelModel.idleSpeedRadS->value, "CompactDomainMustBeStrictlyAboveIdle");
    // Map may be narrower than compact feedback domain: each actual stage is
    // still strictly checked. The bound uses only map-covered evaluations.
    evaluateNetMechanicalMap(m, G * i.rearOmegaRadS, b.throttle, i.engineMapTemperatureK);

    const double mass = b.massKg, R = b.wheelRadiusM, I = c.wheelInertiaKgM2, K = c.tireStiffnessN;
    const double mu = b.frictionCoefficient, C = c.tireHeatCapacityJPerK;
    const double rho = 101325 * std::pow(1 - 2.25577e-5 * c.altitudeM, 5.25588) / (287.05 * c.ambientTemperatureK);
    namespace ub = detail::bound;
    const double air = std::max(ub::absDifference(n.speedMps.lo, b.windMps), ub::absDifference(n.speedMps.hi, b.windMps));
    const double aeroSlope = ub::mul(ub::mul(rho, b.dragAreaM2), air);
    const double aeroMax = ub::mul(.5, ub::mul(aeroSlope, air));
    const double q = ub::div(c.cgHeightM, c.wheelbaseM);
    const double weight = ub::mul(mass, 9.80665);
    const double transferMax = ub::mul(q, ub::add(ub::mul(mu, weight), aeroMax));
    const std::array<double, 2> fractions{c.frontStaticLoadFraction, ub::up(1 - c.frontStaticLoadFraction)};
    const std::array<double, 2> stat{ub::mul(weight, fractions[0]), ub::mul(weight, fractions[1])};
    const double weightLower = ub::lower(mass * 9.80665);
    const double staticLower = ub::lower(weightLower * std::min(c.frontStaticLoadFraction, ub::lower(1 - c.frontStaticLoadFraction)));
    require(staticLower > transferMax, "CompactDomainCannotGuaranteePositiveAxleLoads");
    const double minLoad = ub::difference(staticLower, transferMax);
    const double feedback = ub::mul(2, ub::mul(q, mu));
    require(feedback < 1, "LoadUniquenessNotProven");
    const double d0 = ub::difference(1, feedback);
    using Grad = std::array<double, 5>;
    std::array<Grad, 2> velocity{}, fixedLoadForce{}, force{}, passive{};
    std::array<double, 2> smax{}, fmax{}, nmax{};
    const double qmin = std::max(n.speedMps.lo, c.slipRegularizationMps);
    const double gripSlope = ub::div(.55, 45);
    const std::array<fuel::Range, 2> wheels{n.frontOmegaRadS, n.rearOmegaRadS};
    for (std::size_t a = 0; a < 2; ++a) {
        // Both envelopes of R*omega are needed before taking an absolute
        // difference: cancellation must not shrink the slip-velocity bound.
        const double low = ub::lower(R * wheels[a].lo), high = ub::mul(R, wheels[a].hi);
        smax[a] = std::max(ub::absDifference(low, n.speedMps.hi), ub::absDifference(high, n.speedMps.lo));
        velocity[a][0] = 1;
        velocity[a][1 + a] = R;
        fixedLoadForce[a][0] = ub::mul(K, ub::add(ub::div(1, qmin), ub::div(ub::div(smax[a], qmin), qmin)));
        fixedLoadForce[a][1 + a] = ub::mul(K, ub::div(R, qmin));
        nmax[a] = ub::add(stat[a], transferMax);
        fixedLoadForce[a][3 + a] = ub::mul(ub::mul(mu, nmax[a]), gripSlope);
    }
    Grad load{};
    for (std::size_t j = 0; j < 5; ++j)
        load[j] = ub::div(ub::mul(q, ub::add(fixedLoadForce[0][j], fixedLoadForce[1][j])), d0);
    const double resistance = ub::add(ub::mul(b.brake, mu), ub::div(ub::mul(b.rollingCoefficient, 240000), c.tirePressurePa));
    for (std::size_t a = 0; a < 2; ++a) {
        fmax[a] = ub::mul(mu, nmax[a]);
        for (std::size_t j = 0; j < 5; ++j) {
            force[a][j] = ub::add(fixedLoadForce[a][j], ub::mul(mu, load[j]));
            passive[a][j] = ub::mul(ub::mul(resistance, R), ub::add(load[j], j == 1 + a ? ub::div(ub::mul(nmax[a], R), .1) : 0));
        }
    }
    double torqueSlope = 0;
    for (std::size_t s = 1; s < m.speedAxisRadS.size(); ++s)
        for (std::size_t u = 0; u < m.controlAxis.size(); ++u)
            torqueSlope = std::max(torqueSlope, ub::div(ub::absDifference(m.torqueNm[s * m.controlAxis.size() + u], m.torqueNm[(s - 1) * m.controlAxis.size() + u]), ub::difference(m.speedAxisRadS[s], m.speedAxisRadS[s - 1])));
    const double gearing = ub::mul(d.transmission.gearRatio.value, d.transmission.finalDriveRatio.value);
    const double mapRearSlope = ub::mul(gearing, ub::mul(gearing, torqueSlope));
    const double accessoryRearSlope = ub::div(ub::div(d.accessory.powerW, n.rearOmegaRadS.lo), n.rearOmegaRadS.lo);
    const double efficiencyAmplification = std::max(d.transmission.driveEfficiency.value, ub::div(1, d.transmission.backdriveEfficiency.value));
    const double rearSlope = ub::mul(efficiencyAmplification, ub::add(mapRearSlope, accessoryRearSlope));
    const double ambientOffset = std::max(ub::absDifference(n.tireTemperatureK.lo, c.ambientTemperatureK),
                                          ub::absDifference(n.tireTemperatureK.hi, c.ambientTemperatureK));
    std::array<Grad, 5> jac{};
    for (std::size_t j = 0; j < 5; ++j) {
        jac[0][j] = ub::div(ub::add(ub::add(force[0][j], force[1][j]), j == 0 ? aeroSlope : 0), mass);
        for (std::size_t a = 0; a < 2; ++a) {
            jac[1 + a][j] = ub::div(ub::add(ub::add(ub::mul(R, force[a][j]), passive[a][j]), a == 1 && j == 2 ? rearSlope : 0), I);
            const double heat = ub::mul(.8, ub::add(ub::mul(smax[a], force[a][j]), ub::mul(fmax[a], velocity[a][j])));
            const double speedCooling = j == 0 ? ub::mul(ub::div(5, ub::sqrtLower(n.speedMps.lo)), ambientOffset) : 0;
            const double temperatureCooling = j == 3 + a ? ub::add(55, ub::mul(10, ub::sqrtUpper(n.speedMps.hi))) : 0;
            jac[3 + a][j] = ub::div(ub::add(ub::add(heat, speedCooling), temperatureCooling), C);
        }
    }
    DynamicNumericalBound out{{}, 0, 0, minLoad};
    for (std::size_t row = 0; row < 5; ++row) {
        for (std::size_t j = 0; j < 5; ++j)
            out.weightedRowSums[row] = ub::add(out.weightedRowSums[row], ub::div(ub::mul(jac[row][j], n.scales[j]), n.scales[row]));
        out.LPerS = std::max(out.LPerS, out.weightedRowSums[row]);
    }
    // The rate ceiling is a heuristic, not a DP54 stability-region proof.
    out.maxStepS = std::min(n.maxInternalStepS, out.LPerS == 0 ? n.maxInternalStepS : ub::lower(.8 / out.LPerS));
    positive(out.maxStepS);
    return out;
}
} // namespace vehicle
