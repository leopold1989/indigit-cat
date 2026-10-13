#include "vehicle/dynamic_fuel.hpp"
#include "vehicle/detail/fuel_metadata.hpp"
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
    require(d.mode != fuel::Mode::FiredCoupled || d.fuelModel.bsfc.has_value(), "MissingBsfcMap");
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
    const double air = std::max(std::abs(n.speedMps.lo - b.windMps), std::abs(n.speedMps.hi - b.windMps));
    const double aeroMax = .5 * rho * b.dragAreaM2 * air * air, aeroSlope = rho * b.dragAreaM2 * air;
    const double transferMax = c.cgHeightM / c.wheelbaseM * (mu * mass * 9.80665 + aeroMax);
    const std::array<double, 2> stat{mass * 9.80665 * c.frontStaticLoadFraction, mass * 9.80665 * (1 - c.frontStaticLoadFraction)};
    const double minLoad = std::min(stat[0], stat[1]) - transferMax;
    for (double x : {rho, air, aeroMax, aeroSlope, transferMax, stat[0], stat[1], minLoad})
        finite(x);
    require(minLoad > 0, "CompactDomainCannotGuaranteePositiveAxleLoads");
    using Grad = std::array<double, 5>;
    std::array<Grad, 2> slip{}, velocity{}, statGrad{}, force{}, passive{};
    std::array<double, 2> smax{}, fmax{};
    const double qmin = std::max(n.speedMps.lo, c.slipRegularizationMps);
    const double gripSlope = .55 * std::sqrt(2 / std::exp(1.0)) / 45;
    const std::array<fuel::Range, 2> wheels{n.frontOmegaRadS, n.rearOmegaRadS};
    for (std::size_t a = 0; a < 2; ++a) {
        smax[a] = std::max(std::abs(R * wheels[a].lo - n.speedMps.hi), std::abs(R * wheels[a].hi - n.speedMps.lo));
        velocity[a][0] = 1;
        velocity[a][1 + a] = R;
        slip[a][0] = 1 / qmin + smax[a] / qmin / qmin;
        slip[a][1 + a] = R / qmin;
        for (std::size_t j = 0; j < 5; ++j)
            statGrad[a][j] = K * slip[a][j];
        statGrad[a][3 + a] += mu * stat[a] * gripSlope;
    }
    Grad load{};
    for (std::size_t j = 0; j < 5; ++j)
        load[j] = c.cgHeightM / c.wheelbaseM * (statGrad[0][j] + statGrad[1][j] + (j == 0 ? aeroSlope : 0));
    const double resistance = b.brake * mu + b.rollingCoefficient * 240000 / c.tirePressurePa;
    for (std::size_t a = 0; a < 2; ++a) {
        const double nmax = stat[a] + transferMax;
        fmax[a] = mu * nmax;
        for (std::size_t j = 0; j < 5; ++j) {
            force[a][j] = K * slip[a][j] + mu * load[j] + (j == 3 + a ? mu * nmax * gripSlope : 0);
            passive[a][j] = resistance * R * (load[j] + (j == 1 + a ? nmax * R / .1 : 0));
        }
    }
    double torqueSlope = 0;
    for (std::size_t s = 1; s < m.speedAxisRadS.size(); ++s)
        for (std::size_t u = 0; u < m.controlAxis.size(); ++u)
            torqueSlope = std::max(torqueSlope, std::abs(m.torqueNm[s * m.controlAxis.size() + u] - m.torqueNm[(s - 1) * m.controlAxis.size() + u]) / (m.speedAxisRadS[s] - m.speedAxisRadS[s - 1]));
    // Cancel G analytically in the accessory derivative. Forming G*w*w can
    // overflow and silently turn a real accessory feedback into zero.
    const double mapRearSlope = G * (G * torqueSlope);
    const double accessoryRearSlope = d.accessory.powerW / n.rearOmegaRadS.lo / n.rearOmegaRadS.lo;
    const double efficiencyAmplification = std::max(d.transmission.driveEfficiency.value, 1 / d.transmission.backdriveEfficiency.value);
    const double rearSlope = efficiencyAmplification * (mapRearSlope + accessoryRearSlope);
    for (double x : {torqueSlope, mapRearSlope, accessoryRearSlope, efficiencyAmplification, rearSlope})
        finite(x);
    require((torqueSlope == 0 || mapRearSlope != 0) &&
                (d.accessory.powerW == 0 || accessoryRearSlope != 0),
            "NumericBoundDerivativeUnderflow");
    const double ambientOffset = std::max(std::abs(n.tireTemperatureK.lo - c.ambientTemperatureK),
                                          std::abs(n.tireTemperatureK.hi - c.ambientTemperatureK));
    std::array<Grad, 5> jac{};
    for (std::size_t j = 0; j < 5; ++j) {
        jac[0][j] = (force[0][j] + force[1][j] + (j == 0 ? aeroSlope : 0)) / mass;
        for (std::size_t a = 0; a < 2; ++a) {
            jac[1 + a][j] = (R * force[a][j] + passive[a][j] + (a == 1 && j == 2 ? rearSlope : 0)) / I;
            jac[3 + a][j] = (.8 * (smax[a] * force[a][j] + fmax[a] * velocity[a][j]) +
                             (j == 0 ? 5 / std::sqrt(n.speedMps.lo) * ambientOffset : 0) +
                             (j == 3 + a ? 55 + 10 * std::sqrt(n.speedMps.hi) : 0)) /
                            C;
        }
    }
    DynamicNumericalBound out{{}, 0, 0, minLoad};
    for (std::size_t row = 0; row < 5; ++row) {
        for (std::size_t j = 0; j < 5; ++j) {
            finite(jac[row][j]);
            const double term = jac[row][j] * n.scales[j] / n.scales[row];
            finite(term);
            require(jac[row][j] == 0 || term != 0, "NumericBoundScaleUnderflow");
            out.weightedRowSums[row] += term;
        }
        finite(out.weightedRowSums[row]);
        out.weightedRowSums[row] = std::nextafter(out.weightedRowSums[row], std::numeric_limits<double>::infinity());
        out.LPerS = std::max(out.LPerS, out.weightedRowSums[row]);
    }
    finite(out.LPerS);
    out.maxStepS = std::min(n.maxInternalStepS, out.LPerS == 0 ? n.maxInternalStepS : .8 / out.LPerS);
    positive(out.maxStepS);
    return out;
}
} // namespace vehicle
