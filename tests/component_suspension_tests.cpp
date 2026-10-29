// DES033 sections 9.1/9.2: assumed SI mathematical fixtures, not a vehicle baseline.
// The task11 oracle functions below remain independent of the production solver.
#include "vehicle/component_suspension.hpp"
#include "vehicle/component_dynamics.hpp"
#include "vehicle/common/sha256.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <filesystem>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <chrono>
#include <limits>
#include <sstream>
#include <type_traits>
#include <future>
#include <syncstream>

// Stage-A diagnostics: the build supplies the source HEAD (short, as VERSION.txt records it).
#ifndef VEHICLE_SOURCE_HEAD
#define VEHICLE_SOURCE_HEAD unknown
#endif
#define VEHICLE_TEXT_(x) #x
#define VEHICLE_TEXT(x) VEHICLE_TEXT_(x)

namespace {
using Vec = std::array<double, 3>;
using Four = std::array<double, 4>;
constexpr double tolerance = 1e-10;
constexpr double gravityMps2 = 9.80665, sprungKg = 1400, unsprungKg = 50, totalKg = 1600;
constexpr double ksNpm = 40000, csNspm = 2000, ktNpm = 200000, ctNspm = 0, installationM = .5;
constexpr double loadedM = .30, effectiveM = .32, spinInertiaKgM2 = 2, rotorKg = 45, rotorTransverseKgM2 = 1;
constexpr Vec sprungM{1. / 35, 0, 41. / 70}, totalCgM{0, 0, .55};
constexpr std::array<Vec, 4> contactM{{{1.2, .8, 0}, {1.2, -.8, 0}, {-1.6, .75, 0}, {-1.6, -.75, 0}}};
constexpr Four crossMode{1, -1, -1, 1};
constexpr std::array<std::string_view, 14> coordinates{"XG", "YG", "psi", "zS", "phi", "theta", "zU_FL", "zU_FR", "zU_RL", "zU_RR", "chi_FL", "chi_FR", "chi_RL", "chi_RR"};
int mutationCount = 0;
void require(bool ok, const std::string& why) {
    if (!ok)
        throw std::runtime_error(why);
}
double normalized(double actual, double expected) {
    require(std::isfinite(actual) && std::isfinite(expected), "non-finite oracle quantity");
    return std::abs(actual - expected) / std::max(1., std::abs(expected));
}
// DES033 predeclares a 1-SI-unit scale for each quantity; zero residuals use the same gate.
void near(const std::string& name, double actual, double expected, std::string_view unit) {
    const auto error = normalized(actual, expected);
    std::cout << "check=" << name << " actual=" << actual << " expected=" << expected << " unit=" << unit << " normalized_error=" << error << '\n';
    require(error <= tolerance, "oracle mismatch: " + name);
}
template <class Restore>
void mutation(const std::string& name, double residual, double expected, std::string_view unit, Restore restore) {
    near("mutation_expected_" + name, residual, expected, unit);
    const double error = normalized(residual, 0);
    require(error > tolerance, "mutation was not rejected: " + name);
    std::cout << "mutation=" << name << " residual=" << residual << " expected=" << expected << " unit=" << unit << " scale=1 threshold=1e-10 rejected=true\n";
    ++mutationCount;
    near("restored_" + name, restore(), 0, unit);
}
Vec add(Vec a, Vec b) {
    return {a[0] + b[0], a[1] + b[1], a[2] + b[2]};
}
Vec sub(Vec a, Vec b) {
    return {a[0] - b[0], a[1] - b[1], a[2] - b[2]};
}
Vec mul(Vec a, double s) {
    return {a[0] * s, a[1] * s, a[2] * s};
}
double dot(Vec a, Vec b) {
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
}
Vec cross(Vec a, Vec b) {
    return {a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]};
}
void nearVec(const std::string& name, Vec actual, Vec expected, std::string_view unit) {
    for (std::size_t j = 0; j < 3; ++j)
        near(name + "." + std::to_string(j), actual[j], expected[j], unit);
}
double sum(Four v) {
    return v[0] + v[1] + v[2] + v[3];
}
double firstMoment(Four loads, std::size_t axis) {
    double value = 0;
    for (std::size_t i = 0; i < 4; ++i)
        value += contactM[i][axis] * loads[i];
    return value;
}
double crossLoad(Four v) {
    return v[0] - v[1] - v[2] + v[3];
}
// Test-local bounded elimination of four independent equilibrium equations, not task12 code.
Four preloadN(double crossTargetN) {
    std::array<Four, 4> a{};
    Four rhs{sprungKg * gravityMps2, sprungKg * gravityMps2 * sprungM[0], 0, crossTargetN};
    for (std::size_t i = 0; i < 4; ++i) {
        a[0][i] = 1;
        a[1][i] = contactM[i][0];
        a[2][i] = contactM[i][1];
        a[3][i] = crossMode[i];
        rhs[3] -= crossMode[i] * unsprungKg * gravityMps2;
    }
    for (std::size_t r = 0; r < 4; ++r) {
        double scale = 0;
        for (double v : a[r])
            scale = std::max(scale, std::abs(v));
        for (auto& v : a[r])
            v /= scale;
        rhs[r] /= scale;
    }
    for (std::size_t col = 0; col < 4; ++col) {
        std::size_t pivot = col;
        for (std::size_t r = col + 1; r < 4; ++r)
            if (std::abs(a[r][col]) > std::abs(a[pivot][col]))
                pivot = r;
        require(std::abs(a[pivot][col]) > 1e-12, "singular independent equilibrium fixture");
        std::swap(a[col], a[pivot]);
        std::swap(rhs[col], rhs[pivot]);
        for (std::size_t r = col + 1; r < 4; ++r) {
            const double factor = a[r][col] / a[col][col];
            for (std::size_t j = col; j < 4; ++j)
                a[r][j] -= factor * a[col][j];
            rhs[r] -= factor * rhs[col];
        }
    }
    Four f{};
    for (std::size_t r = 4; r-- > 0;) {
        double rhsValue = rhs[r];
        for (std::size_t j = r + 1; j < 4; ++j)
            rhsValue -= a[r][j] * f[j];
        f[r] = rhsValue / a[r][r];
    }
    return f;
}
Four normalN(Four f) {
    for (auto& v : f)
        v += unsprungKg * gravityMps2;
    return f;
}
void equilibrium(Four f, double crossTarget) {
    const auto n = normalN(f);
    near("sprung_force_residual", sum(f) - sprungKg * gravityMps2, 0, "N");
    near("preload_pitch_residual", firstMoment(f, 0) - sprungKg * gravityMps2 * sprungM[0], 0, "N*m");
    near("preload_roll_residual", firstMoment(f, 1), 0, "N*m");
    near("total_support_residual", sum(n) - totalKg * gravityMps2, 0, "N");
    near("total_pitch_residual", firstMoment(n, 0), 0, "N*m");
    near("total_roll_residual", firstMoment(n, 1), 0, "N*m");
    near("cross_preload_residual", crossLoad(n) - crossTarget, 0, "N");
}
void staticLoadOracle(std::string_view inject = {}) {
    const Four expectedF{1597083. / 400, 1597083. / 400, 1148779. / 400, 1148779. / 400};
    const Four expectedN{112076. / 25, 112076. / 25, 84057. / 25, 84057. / 25};
    const Four expectedE{.0998176875, .0998176875, .0717986875, .0717986875};
    const Four expectedD{.0224152, .0224152, .0168114, .0168114};
    auto f = preloadN(0);
    if (inject == "total-as-sprung")
        for (auto& value : f)
            value += unsprungKg * gravityMps2;
    const auto n = normalN(f);
    double elasticJ = 0;
    for (std::size_t i = 0; i < 4; ++i) {
        const auto id = std::to_string(i);
        near("f0_" + id, f[i], expectedF[i], "N");
        near("N0_" + id, n[i], expectedN[i], "N");
        near("e0_" + id, f[i] / ksNpm, expectedE[i], "m");
        near("d0_" + id, n[i] / ktNpm, expectedD[i], "m");
        near("unsprung_force_residual_" + id, n[i] - f[i] - unsprungKg * gravityMps2, 0, "N");
        require(f[i] > 0 && n[i] > 0 && f[i] / ksNpm <= .20 && n[i] / ktNpm <= .12 * loadedM && installationM > 0, "static fixture outside DES033 domain");
        elasticJ += .5 * f[i] * f[i] / ksNpm + .5 * n[i] * n[i] / ktNpm;
        std::cout << "static wheel=" << i << " N0=" << n[i] << " f0=" << f[i] << " e0=" << f[i] / ksNpm << " d0=" << n[i] / ktNpm << '\n';
    }
    equilibrium(f, 0);
    near("total_support", sum(n), 15690.64, "N");
    near("sprung_support", sum(f), 13729.31, "N");
    near("unsprung_weight", 4 * unsprungKg * gravityMps2, 1961.33, "N");
    near("front_support", n[0] + n[1], 8966.08, "N");
    near("rear_support", n[2] + n[3], 6724.56, "N");
    near("sprung_first_moment", firstMoment(f, 0), 392.266, "N*m");
    const double gravityJ = gravityMps2 * (sprungKg * sprungM[2] + 4 * unsprungKg * loadedM);
    near("gravity_energy", gravityJ, 8629.852, "J");
    near("Eref", gravityJ + elasticJ, 9391.609762782813, "J");
    near("stator_mass", unsprungKg - rotorKg, 5, "kg");
    near("stator_locked_axial_inertia", 2 - spinInertiaKgM2, 0, "kg*m^2");
    near("stator_locked_transverse_inertia", 1 - rotorTransverseKgM2, 0, "kg*m^2");
    near("explicit_zero_radial_damping", ctNspm, 0, "N*s/m");
    const auto forceRestored = [&] { return sum(normalN(preloadN(0))) - 15690.64; };
    mutation("total_mass_as_sprung", (totalKg + 4 * unsprungKg) * gravityMps2 - sum(n), 1961.33, "N", forceRestored);
    const Four equal{3922.66, 3922.66, 3922.66, 3922.66};
    near("equal_corner_force_residual", sum(equal) - sum(n), 0, "N");
    mutation("equal_corner_pitch", firstMoment(equal, 0), -3138.128, "N*m", [&] { return firstMoment(n, 0); });
    for (std::size_t i = 0; i < 4; ++i)
        mutation("f_equals_N_unsprung_" + std::to_string(i), n[i] - n[i] - unsprungKg * gravityMps2, -490.3325, "N", [&] { return n[i] - f[i] - unsprungKg * gravityMps2; });
    mutation("f_equals_N_sprung", sum(n) - sprungKg * gravityMps2, 1961.33, "N", [&] { return sum(f) - sprungKg * gravityMps2; });
    const Four deletedPreload{};
    mutation("missing_spring_preload", sum(deletedPreload) - sprungKg * gravityMps2, -13729.31, "N", [&] { return sum(f) - sprungKg * gravityMps2; });
    mutation("missing_radial_preload", sum(deletedPreload) - totalKg * gravityMps2, -15690.64, "N", forceRestored);
    Vec massMoment{};
    for (auto p : contactM)
        massMoment = add(massMoment, mul(add(p, Vec{0, 0, loadedM}), unsprungKg));
    nearVec("correct_mass_moment", sub(add(mul(sprungM, sprungKg), massMoment), mul(totalCgM, totalKg)), {0, 0, 0}, "kg*m");
    const auto wrongCg = sub(add(mul(totalCgM, sprungKg), massMoment), mul(totalCgM, totalKg));
    mutation("total_CG_as_sprung_x", wrongCg[0], -40, "kg*m", [&] { return sprungKg * sprungM[0] + massMoment[0]; });
    mutation("total_CG_as_sprung_z", wrongCg[2], -50, "kg*m", [&] { return sprungKg * sprungM[2] + massMoment[2] - totalKg * totalCgM[2]; });
    const Four nullMode{100, -100, -320. / 3, 320. / 3};
    near("cross_mode_force", sum(nullMode), 0, "N");
    near("cross_mode_pitch", firstMoment(nullMode, 0), 0, "N*m");
    near("cross_mode_roll", firstMoment(nullMode, 1), 0, "N*m");
    auto wrongCross = n;
    for (std::size_t i = 0; i < 4; ++i)
        wrongCross[i] += nullMode[i];
    mutation("unrequested_cross_preload", crossLoad(wrongCross), 1240. / 3, "N", [&] { return crossLoad(n); });
    const auto requestedF = preloadN(1240. / 3);
    for (std::size_t i = 0; i < 4; ++i)
        near("requested_cross_delta_" + std::to_string(i), requestedF[i] - f[i], nullMode[i], "N");
    equilibrium(requestedF, 1240. / 3);
    equilibrium(preloadN(0), 0);
}
void ownershipOracle(std::string_view inject = {}) {
    const Vec wheel{1.2, .8, loadedM}, point{1.2, .8, 0}, axle{0, 1, 0};
    const Vec velocity{10, 0, .04}, carrier{.1, .2, .3}, road{0, 0, .02}, force{1000, 200, 0};
    constexpr double relativeSpin = 32, normal = 4000, drive = 40, brake = 10;
    const double qAxial = dot(axle, carrier), omega = relativeSpin + qAxial;
    const auto arm = sub(point, wheel), rotor = add(carrier, mul(axle, relativeSpin));
    const auto transport = add(sub(velocity, road), cross(sub(carrier, mul(axle, qAxial)), arm));
    const auto geom = cross(arm, force), couple = mul(axle, (loadedM - effectiveM) * force[0]);
    const auto mw = add(geom, couple);
    near("qAxial", qAxial, .2, "rad/s");
    near("absolute_omega", omega, 32.2, "rad/s");
    nearVec("transport", transport, {10, .03, .02}, "m/s");
    nearVec("Mgeom_W", geom, {60, -300, 0}, "N*m");
    nearVec("Cp", couple, {0, -20, 0}, "N*m");
    nearVec("MW", mw, {60, -320, 0}, "N*m");
    const double tau = dot(axle, mw);
    const auto contactPower = [&] { return dot(force, velocity) + dot(mw, carrier) + tau * relativeSpin; };
    const double dissipation = force[0] * (effectiveM * omega - transport[0]) - force[1] * transport[1];
    const auto restoredPower = [&] { return contactPower() + dissipation; };
    near("tauSpin", tau, -320, "N*m");
    near("Ft_dot_vW", dot(force, velocity), 10000, "W");
    near("MW_dot_carrier", dot(mw, carrier), -58, "W");
    near("tau_dot_relative_spin", tau * relativeSpin, -10240, "W");
    near("Pcontact", contactPower(), -298, "W");
    near("Dslip", dissipation, 298, "W");
    near("Proad_tangent", dot(force, road), 0, "W");
    near("contact_power_residual", restoredPower(), 0, "W");
    const auto material = add(velocity, cross(rotor, arm));
    const double materialPower = dot(force, sub(material, road)), couplePower = dot(couple, rotor);
    nearVec("vMaterial", material, {.34, .03, .04}, "m/s");
    near("material_tangential_power", materialPower, 346, "W");
    near("couple_power", couplePower, -644, "W");
    near("material_power_path", materialPower + couplePower, -298, "W");
    const auto normalForce = Vec{0, 0, normal};
    nearVec("MS_tangent", cross(sub(point, sprungM), force), {820. / 7, -4100. / 7, -3960. / 7}, "N*m");
    nearVec("MS_force", cross(sub(point, sprungM), add(force, normalForce)), {23220. / 7, -36900. / 7, -3960. / 7}, "N*m");
    nearVec("MS_complete", add(cross(sub(point, sprungM), add(force, normalForce)), couple), {23220. / 7, -37040. / 7, -3960. / 7}, "N*m");
    const auto mg = add(cross(sub(point, totalCgM), add(force, normalForce)), couple);
    nearVec("MG_complete", mg, {3310, -5370, -560}, "N*m");
    constexpr double ldot = -.06, elasticForce = 3000;
    const double springForce = elasticForce + csNspm * ldot;
    const auto upper = add(wheel, Vec{0, 0, installationM});
    const auto upperVelocity = sub(add(velocity, cross(carrier, sub(upper, wheel))), Vec{0, 0, ldot});
    nearVec("upper_velocity", upperVelocity, {10.1, -.05, .10}, "m/s");
    const double springPair = springForce * (upperVelocity[2] - velocity[2]);
    const double springRate = elasticForce * ldot, springD = csNspm * ldot * ldot;
    const double normalPower = normal * velocity[2], radialRate = normal * (road[2] - velocity[2]), roadPower = normal * road[2];
    near("spring_force", springForce, 2880, "N");
    near("spring_pair_power", springPair, 172.8, "W");
    near("spring_storage_rate", springRate, -180, "W");
    near("spring_dissipation", springD, 7.2, "W");
    near("spring_power_residual", springPair + springRate + springD, 0, "W");
    near("normal_power", normalPower, 160, "W");
    near("radial_storage_rate", radialRate, -80, "W");
    near("road_normal_power", roadPower, 80, "W");
    near("normal_power_residual", normalPower + radialRate - roadPower, 0, "W");
    nearVec("spring_internal_force", add(Vec{0, 0, springForce}, Vec{0, 0, -springForce}), {0, 0, 0}, "N");
    nearVec("spring_internal_moment", add(cross(upper, Vec{0, 0, springForce}), cross(wheel, Vec{0, 0, -springForce})), {0, 0, 0}, "N*m");
    const double driveRotor = drive * omega, driveCarrier = -drive * qAxial;
    const double brakeRotor = -brake * omega, brakeCarrier = brake * qAxial;
    near("drive_rotor_power", driveRotor, 1288, "W");
    near("drive_carrier_power", driveCarrier, -8, "W");
    near("drive_relative_port", driveRotor + driveCarrier, 1280, "W");
    near("brake_rotor_power", brakeRotor, -322, "W");
    near("brake_carrier_power", brakeCarrier, 2, "W");
    near("brake_relative_port", brakeRotor + brakeCarrier, -320, "W");
    const double kineticRate = springPair + normalPower + contactPower() + drive * relativeSpin - brake * relativeSpin;
    const double mechanicalRate = kineticRate + springRate + radialRate;
    const double externalRate = drive * relativeSpin + roadPower - brake * relativeSpin - dissipation - springD;
    near("non_gravity_kinetic_rate", kineticRate, 994.8, "W");
    near("mechanical_energy_rate", mechanicalRate, 734.8, "W");
    near("external_minus_loss_rate", externalRate, 734.8, "W");
    near("mechanical_budget_residual", mechanicalRate - externalRate, 0, "W");
    const double lockedK = .5 * (carrier[0] * carrier[0] + 2 * carrier[1] * carrier[1] + carrier[2] * carrier[2]);
    const double spinK = .5 * spinInertiaKgM2 * relativeSpin * relativeSpin, crossK = spinInertiaKgM2 * relativeSpin * qAxial;
    const double absoluteRotorK = .5 * (rotorTransverseKgM2 * (rotor[0] * rotor[0] + rotor[2] * rotor[2]) + spinInertiaKgM2 * rotor[1] * rotor[1]);
    near("locked_K", lockedK, .09, "J");
    near("relative_spin_K", spinK, 1024, "J");
    near("spin_carrier_cross_K", crossK, 12.8, "J");
    near("angular_K", lockedK + spinK + crossK, 1036.89, "J");
    near("absolute_rotor_K", absoluteRotorK, 1036.89, "J");
    std::array<double, 14> benchVelocity{};
    benchVelocity[5] = .2;
    benchVelocity[10] = relativeSpin;
    require(coordinates[5] == "theta" && coordinates[10] == "chi_FL", "14q relative-spin indexing");
    const double p = benchVelocity[5], s = benchVelocity[10];
    near("bench_K_block", .5 * (12 * p * p + 4 * p * s + 2 * s * s), .5 * 10 * p * p + .5 * 2 * (p + s) * (p + s), "J");
    constexpr double carrierInertia = 10, rotorInertia = 2, torque = 40;
    const double pitchAcceleration = -torque / carrierInertia, relativeAcceleration = torque / rotorInertia - pitchAcceleration;
    near("bench_pitch_acceleration", pitchAcceleration, -4, "rad/s^2");
    near("bench_relative_acceleration", relativeAcceleration, 24, "rad/s^2");
    near("bench_absolute_acceleration", pitchAcceleration + relativeAcceleration, 20, "rad/s^2");
    near("bench_total_momentum_residual", 12 * pitchAcceleration + 2 * relativeAcceleration, 0, "N*m");
    near("bench_spin_equation_residual", 2 * pitchAcceleration + 2 * relativeAcceleration - torque, 0, "N*m");
    mutation("omit_Cp_keep_tau", dot(force, velocity) + dot(geom, carrier) + tau * relativeSpin + dissipation, 4, "W", restoredPower);
    mutation("omit_Cp_total_My", geom[1] - mw[1], 20, "N*m", [&] { return mw[1] + 320; });
    mutation("geometric_spin_torque", dot(force, velocity) + dot(mw, carrier) - loadedM * force[0] * relativeSpin + dissipation, 640, "W", restoredPower);
    mutation("omit_material_Cp_power", materialPower + dissipation, 644, "W", restoredPower);
    const double wrongD = force[0] * (effectiveM * relativeSpin - transport[0]) - force[1] * transport[1];
    near("wrong_relative_slip_D", wrongD, 234, "W");
    mutation("relative_spin_for_slip", contactPower() + wrongD, -64, "W", restoredPower);
    mutation("duplicate_spin_external_My", add(mg, mul(axle, tau))[1] - mg[1], -320, "N*m", [&] { return mg[1] + 5370; });
    mutation("omit_spin_cross_K", lockedK + spinK - absoluteRotorK, -12.8, "J", [&] { return lockedK + spinK + crossK - absoluteRotorK; });
    mutation("omit_drive_countertorque", driveRotor - drive * relativeSpin, 8, "W", [&] { return driveRotor + driveCarrier - drive * relativeSpin; });
    mutation("omit_brake_countertorque", brakeRotor + brake * relativeSpin, -2, "W", [&] { return brakeRotor + brakeCarrier + brake * relativeSpin; });
    mutation("omit_both_countertorques", driveRotor + brakeRotor - (drive - brake) * relativeSpin, 6, "W", [&] { return driveRotor + driveCarrier + brakeRotor + brakeCarrier - (drive - brake) * relativeSpin; });
    mutation("spring_upper_only_power", springForce * upperVelocity[2] + springRate + springD, 115.2, "W", [&] { return springPair + springRate + springD; });
    mutation("spring_upper_only_force", springForce, 2880, "N", [&] { return springForce - springForce; });
    mutation("road_speed_as_normal_power", roadPower + radialRate - roadPower, -80, "W", [&] { return normalPower + radialRate - roadPower; });
    mutation("duplicate_Cp_heat", (dissipation + couplePower) - dissipation, -644, "W", restoredPower);
    const double uncoupledPitchAcceleration = 0, uncoupledSpinAcceleration = torque / rotorInertia;
    near("uncoupled_pitch_acceleration", uncoupledPitchAcceleration, 0, "rad/s^2");
    near("uncoupled_relative_acceleration", uncoupledSpinAcceleration, 20, "rad/s^2");
    mutation("omit_cross_mass_momentum", 12 * uncoupledPitchAcceleration + 2 * uncoupledSpinAcceleration, 40, "N*m", [&] { return 12 * pitchAcceleration + 2 * relativeAcceleration; });
    const double deltaFrontN = -totalCgM[2] * force[0] / (1.2 + 1.6), deltaRearN = -deltaFrontN;
    const Four transfer{deltaFrontN / 2, deltaFrontN / 2, deltaRearN / 2, deltaRearN / 2};
    near("double_transfer_front", deltaFrontN, -1375. / 7, "N");
    near("double_transfer_rear", deltaRearN, 1375. / 7, "N");
    near("double_transfer_force_residual", sum(transfer), 0, "N");
    near("double_transfer_roll_residual", firstMoment(transfer, 1), 0, "N*m");
    double extraPower = 0;
    for (std::size_t i = 0; i < 4; ++i)
        extraPower += transfer[i] * (-contactM[i][0] * .2);
    mutation("double_transfer_pitch", -firstMoment(transfer, 0), 550, "N*m", [&] { return mg[1] + 5370; });
    mutation("double_transfer_power", extraPower, 110, "W", restoredPower);
    if (inject == "double-transfer") {
        std::cout << "injected=double-transfer expected_rejection=OwnershipViolation quantity=extra_pitch_moment\n";
        near("injected_double_transfer_pitch", -firstMoment(transfer, 0), 0, "N*m");
    }
    near("restored_contact_budget_final", restoredPower(), 0, "W");
    near("restored_mechanical_budget_final", mechanicalRate - externalRate, 0, "W");
    std::cout << "coordinates=14 vertical=7 bench=theta_chi_only relative_source_power=Tdrive*s_relative\n";
}
} // namespace
namespace full_test {
namespace c = vehicle::component;
namespace wc = vehicle::wheel_contact;
namespace f = vehicle::component_suspension;
using c::Parameter;
using c::Range;
using c::Tensor3;
using c::Vector3;
constexpr auto sourceBytes = "DES037 B assumed mathematical fixture v1: a=b1.4 tf=tr1.6 h.55 ms1200 mu50x4 Is500,1800,2000 Iu1,2,1 J2 mr45 Jp1 d0 Rloaded.30 Reff.32 gravity9.80665 ks40000 cs2000 kt200000 ct0 L.5 C0=0 T300 p240000; A: a1.2 b1.6 rear1.5 ms1400. B-mode cs0; ks48000/cs2400/h.605 variants. Z100 complete OCD coefficients explicit below, 29L=1, FNOMIN1000, PCX1 PCY1 PDX1 PDY1 PKX1 PKY2 PKY4 RBX1 RBY1 RCX1 RCY1=1 except PKY4=2 PKY1=-1; rest0. DES037 programs/tolerances and finite domain assumed, real data missing.";
c::SourceRecord source(const std::string& id, const std::string& unit, const std::string& domain,
                       std::string frame = "B", std::string point = "quantity_definition", std::size_t count = 1) {
    c::SourceRecord s;
    s.source = c::Source::Assumed;
    s.sourceReference = "inline:DES037-B-Z";
    s.sourceHash = vehicle::common::sha256(sourceBytes);
    s.applicableIdentity = id;
    s.sourceVersion = "DES037-fixture-1";
    s.originalUnits = s.siUnits = unit;
    s.conversionReference = "identity SI";
    s.frame = std::move(frame);
    s.referencePoint = std::move(point);
    s.quantityDefinition = "explicit assumed mathematical fixture";
    s.extractionDate = "2026-10-23";
    s.licenseStatus = "original mathematical assumption";
    s.uncertainty = "missing";
    s.domainReference = domain;
    s.valueRangeSI.assign(count, {-1e100, 1e100});
    s.fixedConstraint = "DES033 guided balanced rotor, unvalidated";
    return s;
}
template <class T>
Parameter<T> param(T v, std::string unit, const std::string& id = "DES037-B", std::string domain = "full-1", std::string frame = "B", std::string point = "quantity_definition") {
    std::size_t count = 1;
    if constexpr (!std::is_same_v<T, double>)
        count = v.size();
    auto s = source(id, unit, domain, frame, point, count);
    if constexpr (std::is_same_v<T, double>)
        s.valueRangeSI = {{v, v}};
    else
        for (std::size_t j = 0; j < count; ++j)
            s.valueRangeSI[j] = {v[j], v[j]};
    return {v, s};
}
c::ComponentVehicle component(bool fixtureA = false, double height = .55, bool offset = false) {
    c::VehicleDefinition d;
    d.identity = "DES037-B";
    d.configurationId = fixtureA ? "A" : "B";
    d.loadingId = "mathematical-fixed";
    d.definitionSchema = c::definitionSchema;
    d.geometryContract = c::geometryContract;
    d.massContract = c::massContract;
    d.domain = c::ParameterDomain{"geometry", "1", d.identity, d.loadingId, c::SourcePolicy::Exploratory, "math fixture", "flat", std::array<double, 4>{0, 0, 0, 0}, "zero reference", "no real data", true, {}};
    auto p = [&]<class T>(std::string path, T value, std::string unit, std::string point = "quantity_definition") {auto x=param(value,unit,d.identity,"geometry/1","B",point);d.domain->ranges[path]=x.source->valueRangeSI;return x; };
    d.geometry.aM = p("geometry.aM", fixtureA ? 1.2 : 1.4, "m");
    d.geometry.bM = p("geometry.bM", fixtureA ? 1.6 : 1.4, "m");
    d.geometry.frontTrackM = p("geometry.frontTrackM", 1.6, "m");
    d.geometry.rearTrackM = p("geometry.rearTrackM", fixtureA ? 1.5 : 1.6, "m");
    d.geometry.totalCgHeightM = p("geometry.totalCgHeightM", height, "m");
    d.mass.sprungKg = p("mass.sprungKg", fixtureA ? 1400. : 1200., "kg");
    d.mass.sprungInertiaAtCgKgM2 = p("mass.sprungInertiaAtCgKgM2", Tensor3{500, 0, 0, 0, 1800, 0, 0, 0, 2000}, "kg*m^2", "S0");
    for (std::size_t i = 0; i < 4; ++i) {
        auto s = "wheels[" + std::to_string(i) + "].";
        auto& w = d.wheels[i];
        w.unsprungKg = p(s + "unsprungKg", 50., "kg");
        w.loadedRadiusM = p(s + "loadedRadiusM", .3, "m");
        w.effectiveRadiusM = p(s + "effectiveRadiusM", .32, "m");
        w.unsprungCgFromCenterM = p(s + "unsprungCgFromCenterM", offset ? Vector3{.02, .01, 0} : Vector3{}, "m", "W_" + std::to_string(i));
        w.lockedInertiaAtUnsprungCgKgM2 = p(s + "lockedInertiaAtUnsprungCgKgM2", offset ? Tensor3{3, 0, 0, 0, 3, 0, 0, 0, 3} : Tensor3{1, 0, 0, 0, 2, 0, 0, 0, 1}, "kg*m^2", "U0_" + std::to_string(i));
        w.spinInertiaKgM2 = p(s + "spinInertiaKgM2", 2., "kg*m^2", "W_" + std::to_string(i) + "_axis_positive_Y");
    }
    return c::ComponentVehicle(d);
}
wc::ContactDefinition contact(bool a = false, double height = .55, bool offset = false) {
    wc::ContactDefinition d;
    d.schema = wc::configSchema;
    d.configurationId = "B-Z";
    d.component = component(a, height, offset);
    d.lowSpeedContract = wc::lowSpeedContract;
    d.kinematicsContract = wc::kinematicsContract;
    d.radiusWrenchContract = wc::radiusWrenchContract;
    d.vEpsilonMps = param(.5, "m/s", "DES037-B", "contact-contract/1", "C", "contact_reference_line");
    d.kinematicsSource = source("DES037-B", "1", "contact-contract/1");
    d.radiusClosureSource = d.kinematicsSource;
    const std::string zero = "PDX2 PDX3 PEX1 PEX2 PEX3 PEX4 PKX2 PKX3 PHX1 PHX2 PVX1 PVX2 RBX2 RBX3 REX1 REX2 RHX1 PTX1 PTX2 PTX3 PDY2 PDY3 PEY1 PEY2 PEY3 PEY4 PKY3 PHY1 PHY2 PHY3 PVY1 PVY2 PVY3 PVY4 RBY2 RBY3 REY1 REY2 RHY1 RHY2 RVY1 RVY2 RVY3 RVY4 RVY5 RVY6 PTY1 PTY2 PEY5 PKY5 PKY6 PKY7 PPY1 PPY2 PPY3 PPY4 PPY5 RBY4";
    const std::string one = "PCX1 PDX1 PKX1 RBX1 RCX1 PCY1 PDY1 PKY2 RBY1 RCY1 LFZO LCX LMUX LEX LKX LHX LVX LGAX LCY LMUY LEY LKY LKYG LHY LVY LGAY LTR LRES LGAZ LXAL LYKA LVYKA LS LSGKP LSGAL LGYR LMX LVMX LMY";
    for (std::size_t i = 0; i < 4; ++i) {
        wc::TireDefinition t;
        t.wheelId = static_cast<c::WheelId>(i);
        t.identity = "DES032-Z";
        t.model = vehicle::tire::TireModel{};
        t.model->provenance = "assumed";
        t.model->sourceFrame = wc::canonicalSide;
        t.model->sourceSchema = wc::coefficientConvention;
        t.coefficientConvention = wc::coefficientConvention;
        t.canonicalSide = wc::canonicalSide;
        t.installationWheelIds = {c::WheelId::FL, c::WheelId::FR, c::WheelId::RL, c::WheelId::RR};
        for (auto [names, value] : {std::pair{zero, 0.}, std::pair{one, 1.}, std::pair{std::string("PKY1"), -1.}, std::pair{std::string("PKY4"), 2.}, std::pair{std::string("FNOMIN"), 1000.}}) {
            std::istringstream stream(names);
            std::string n;
            while (stream >> n)
                wc::bindCoefficient(t, n, value);
        }
        t.source = source(t.identity, std::string(wc::coefficientConvention), "Z/1", "C", "P", 100);
        t.domain = wc::ContactDomain{"Z", "1", t.identity, "DES032-Z", "assumed", Range{100, 10000}, Range{0, 60}, Range{-10, 10}, Range{-200, 200}, Range{-2, 2}, Range{-.6, .6}, Range{-.3, .3}, Range{280, 350}, Range{180000, 300000}, Range{.1, .6}, Range{.1, .6}};
        d.wheels[i] = t;
    }
    return d;
}
f::TimeFunction constant(double v = 0) {
    f::TimeFunction f;
    f.kind = f::FunctionKind::Constant;
    f.constant = v;
    return f;
}
f::TimeFunction pulse(double a, double duration, unsigned power) {
    f::TimeFunction f;
    f.kind = f::FunctionKind::SinePowerPulse;
    f.amplitude = a;
    f.startS = 0;
    f.durationS = duration;
    f.power = power;
    return f;
}
void bindFunction(f::FullDefinition& d, const std::string& path, const f::TimeFunction& f, const std::string& unit, std::string frame = "B", std::string point = "quantity_definition") {
    auto put = [&](const std::string& n, double v, const std::string& u) {auto s=source("DES037-B",u,"full-1",frame,point);s.valueRangeSI={{v,v}};d.program->quantitySources[path+"."+n]=s; };
    if (*f.kind == f::FunctionKind::Constant)
        put("constant", *f.constant, unit);
    else if (*f.kind == f::FunctionKind::SinePowerPulse) {
        put("amplitude", *f.amplitude, unit);
        put("startS", *f.startS, "s");
        put("durationS", *f.durationS, "s");
        put("power", *f.power, "1");
    } else
        for (std::size_t i = 0; i < f.segments.size(); ++i) {
            auto p = "segments[" + std::to_string(i) + "].";
            const auto& s = f.segments[i];
            put(p + "startS", s.startS, "s");
            put(p + "endS", s.endS, "s");
            for (auto [n, j] : {std::pair{"left", s.left}, std::pair{"right", s.right}}) {
                put(p + n + ".value", j.value, unit);
                put(p + n + ".first", j.first, unit + "/s");
                put(p + n + ".second", j.second, unit + "/s^2");
            }
        }
}
void bindProgram(f::FullDefinition& d) {
    auto& p = *d.program;
    p.quantitySources.clear();
    for (auto n : {"timeS.lo", "timeS.hi"}) {
        auto s = source("DES037-B", "s", "full-1", "W");
        double v = std::string_view(n) == "timeS.lo" ? p.timeS->lo : p.timeS->hi;
        s.valueRangeSI = {{v, v}};
        p.quantitySources[n] = s;
    }
    for (std::size_t i = 0; i < 4; ++i) {
        auto s = "wheels[" + std::to_string(i) + "].";
        auto& w = p.wheels[i];
        bindFunction(d, s + "steerRad", w.steerRad, "rad");
        bindFunction(d, s + "driveTorqueNm", w.driveTorqueNm, "N*m");
        bindFunction(d, s + "brakeMagnitudeNm", w.brakeMagnitudeNm, "N*m");
        bindFunction(d, s + "roadHeightM", w.roadHeightM, "m", "W");
        for (std::size_t j = 0; j < 2; ++j)
            bindFunction(d, s + "roadTangentVelocityWorldMps[" + std::to_string(j) + "]", w.roadTangentVelocityWorldMps[j], "m/s", "W");
    }
    if (*p.aero.mode == f::AeroMode::PrescribedBodyFixedWrench)
        for (std::size_t j = 0; j < 3; ++j) {
            bindFunction(d, "aero.forceB[" + std::to_string(j) + "]", p.aero.forceB[j], "N", "B", p.aero.referencePointId);
            bindFunction(d, "aero.momentAtPointBNm[" + std::to_string(j) + "]", p.aero.momentAtPointBNm[j], "N*m", "B", p.aero.referencePointId);
        }
}
f::FullDefinition definition(double damping = 2000, double stiffness = 40000, bool a = false, double height = .55, bool offset = false) {
    f::FullDefinition d;
    d.schema = f::configSchema;
    d.configurationId = "DES037-full-assumed";
    d.kinematicsContract = f::kinematicsContract;
    d.massContract = f::massContract;
    d.suspensionContract = f::suspensionContract;
    d.rotorContract = f::rotorContract;
    d.otherMechanicalLosses = "explicitly-disabled-1";
    d.contact = contact(a, height, offset);
    d.kinematicsSource = d.massSource = d.suspensionSource = d.rotorSource = source("DES037-B", "1", "full-1");
    d.gravityMps2 = param(9.80665, "m/s^2", "DES037-B", "full-1", "W");
    d.crossPreloadN = param(0., "N");
    d.ownership = {"state_radial", "wheel_center_carrier_spin_projection", "eliminated_audit_only", "absent", "disabled"};
    for (std::size_t i = 0; i < 4; ++i) {
        auto& w = d.wheels[i];
        w.wheelId = static_cast<c::WheelId>(i);
        w.springRateNpm = param(stiffness, "N/m");
        w.damperNspm = param(damping, "N*s/m");
        w.radialRateNpm = param(200000., "N/m");
        w.radialDamperNspm = param(0., "N*s/m");
        w.installationLengthM = param(.5, "m");
        w.rotorMassKg = param(offset ? 25. : 45., "kg");
        w.rotorTransverseInertiaKgM2 = param(1., "kg*m^2");
        w.temperatureK = param(300., "K");
        w.pressurePa = param(240000., "Pa");
    }
    f::FullDomain dom;
    dom.version = "full-1";
    dom.source = source("DES037-B", "1", "full-1", "B/W");
    dom.timeS = Range{0, 10};
    for (std::size_t i = 0; i < 14; ++i) {
        dom.q[i] = Range{-10000, 10000};
        dom.v[i] = Range{-200, 200};
    }
    for (auto i : {0, 1}) {
        dom.q[i] = Range{-1000, 1000};
        dom.v[i] = Range{-60, 60};
    }
    for (auto i : {3, 6, 7, 8, 9}) {
        dom.q[i] = Range{0, 2};
        dom.v[i] = Range{-2, 2};
    }
    for (auto i : {4, 5}) {
        dom.q[i] = Range{-.08, .08};
        dom.v[i] = Range{-1, 1};
    }
    dom.v[2] = Range{-1.5, 1.5};
    for (std::size_t i = 0; i < 4; ++i) {
        dom.lM[i] = Range{-.08, .08};
        dom.ldotMps[i] = Range{-2, 2};
        dom.springCompressionM[i] = Range{0, .2};
        dom.radialCompressionM[i] = Range{0, .036};
        dom.currentRadiusM[i] = Range{.1, .6};
        dom.normalLoadN[i] = Range{100, 10000};
        dom.spinRelativeRadS[i] = Range{-200, 200};
    }
    dom.steerRad = Range{-.15, .15};
    dom.steerRateRadS = Range{-.5, .5};
    dom.steerAccelerationRadS2 = Range{-2, 2};
    dom.roadHeightM = Range{-.03, .03};
    dom.roadRateMps = Range{-.5, .5};
    dom.roadTangentVelocityMps = Range{-5, 5};
    dom.driveTorqueNm = Range{-1000, 1000};
    dom.brakeMagnitudeNm = Range{0, 1000};
    dom.aeroForceComponentN = dom.aeroMomentComponentNm = Range{-10000, 10000};
    d.domain = dom;
    f::FullDP54Settings s;
    s.integratorContract = f::integratorContract;
    s.source = source("DES037-B", "1", "full-1", "B/W");
    s.relativeTolerance = 1e-7;
    s.positionAbsoluteToleranceM = 1e-9;
    s.angleAbsoluteToleranceRad = 1e-10;
    s.linearVelocityAbsoluteToleranceMps = 1e-8;
    s.angularVelocityAbsoluteToleranceRadS = 1e-8;
    s.workAbsoluteToleranceJ = 1e-7;
    s.initialInternalStepS = s.maxInternalStepS = .001;
    s.safetyFactor = .9;
    s.minimumFactor = .1;
    s.maximumFactor = 2;
    s.maxTrials = 4096;
    s.maxConsecutiveRejected = 20;
    s.resolutionDivisor = 1;
    s.rateTimeScaleS = s.rateCoordinateScaleM = s.rateCoordinateScaleRad = 1;
    s.rateLinearVelocityScaleMps = s.rateAngularVelocityScaleRadS = 100;
    s.eventSpinToleranceRadS = 1e-8;
    s.eventTimeToleranceS = 1e-10;
    s.eventMaxIterations = 64;
    s.scratchLimitBytes = 8388608;
    s.trialLimitBytes = 2097152;
    d.solver = s;
    f::FullProgram p;
    p.version = f::programContract;
    p.source = source("DES037-B", "1", "full-1", "B/W");
    p.timeS = Range{0, 10};
    p.aero.mode = f::AeroMode::Disabled;
    for (auto& w : p.wheels) {
        w.steerRad = w.driveTorqueNm = w.brakeMagnitudeNm = w.roadHeightM = constant();
        w.roadTangentVelocityWorldMps = {constant(), constant()};
    }
    d.program = p;
    bindProgram(d);
    return d;
}
void tight(f::FullDefinition& d) {
    d.solver->relativeTolerance = 1e-10;
    d.solver->positionAbsoluteToleranceM = 1e-13;
    d.solver->angleAbsoluteToleranceRad = 1e-14;
    d.solver->linearVelocityAbsoluteToleranceMps = d.solver->angularVelocityAbsoluteToleranceRadS = 1e-11;
    d.solver->workAbsoluteToleranceJ = 1e-10;
}
f::FullInitial initial(const f::SevenVerticalVehicle& m, bool moving = false, double modeAmplitude = 0) {
    f::FullInitial s;
    s.mode = moving || modeAmplitude != 0 ? f::InitialMode::CheckedDynamic : f::InitialMode::ReferenceEquilibrium;
    s.timeS = param(0., "s", "DES037-B", "full-1", "W", "initial_state");
    s.excitationScaleJ = param(modeAmplitude != 0 ? 1.666852041348261 : 1., "J", "DES037-B", "full-1", "W", "initial_state");
    const auto& g = m.definition().contact->component->geometry();
    for (std::size_t i = 0; i < 14; ++i) {
        double q = 0, v = 0;
        bool length = i == 0 || i == 1 || i == 3 || (i >= 6 && i < 10);
        if (i == 3)
            q = g.sprungCgM.value[2] + modeAmplitude;
        if (i >= 6 && i < 10)
            q = g.unsprungCgM[i - 6][2] + .17059704707229228 * modeAmplitude;
        if (moving) {
            if (i == 0)
                v = 3.2;
            if (i >= 10)
                v = 10;
        }
        s.q[i] = param(q, length ? "m" : "rad", "DES037-B", "full-1", "W", "initial_state");
        s.v[i] = param(v, length ? "m/s" : "rad/s", "DES037-B", "full-1", "W", "initial_state");
    }
    return s;
}
void setInitial(Parameter<double>& p, double v) {
    p.value = v;
    p.source->valueRangeSI = {{v, v}};
}
void close(double actual, double expected, double tol = 1e-10, double scale = 1, const std::string& why = "full oracle") {
    if (!std::isfinite(actual) || std::abs(actual - expected) > tol * std::max(scale, std::abs(expected))) {
        std::ostringstream s;
        s << std::setprecision(17) << why << " actual=" << actual << " expected=" << expected;
        throw std::runtime_error(s.str());
    }
}
void costTrial() {
    auto d = definition();
    f::SevenVerticalVehicle m(d);
    auto s = m.initialize(initial(m, true));
    auto start = std::chrono::steady_clock::now();
    auto e = m.evaluate(s, "short-cost");
    double h = std::min(1e-6, .1 / e.RfastPerS);
    auto t = m.trial(s, h, "short-trial");
    auto elapsed = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
    std::cout << "configuration=" << m.configurationSha256() << " initial=" << s.initialStateSha256 << " stage_plus_trial_wall_s=" << elapsed << " h=" << h << " Rfast=" << e.RfastPerS << " error=" << t.errorNorm << " energy=" << e.energyJ << " powerResidual=" << e.powerResidualW << " forceResidual=" << e.forceResidualN << " angularResidual=" << e.angularMomentumResidualNm << "\n";
    close(e.normalLoadN[0], 3432.3275);
    close(e.massMatrix[5 * 18 + 5], 21871. / 12);
    close(e.massMatrix[5 * 18 + 10], 2);
    require(t.errorNorm <= 1, "short trial error");
}
struct Sample {
    double time{}, energy{}, residual{};
    std::array<double, 38> y{};
    std::array<double, 4> N{};
};
struct Run {
    std::vector<Sample> samples;
    unsigned accepted{}, rejected{}, trials{};
    double minH = 1, maxH = 0, wall{}, maxResidual{};
};
Run integrate(const f::SevenVerticalVehicle& m, f::FullState state, double duration, double sampleStep, const std::string& label) {
    auto start = std::chrono::steady_clock::now();
    Run run;
    unsigned n = static_cast<unsigned>(std::llround(duration / sampleStep));
    auto save = [&](const f::FullState& s, const f::FullStage& e) {run.samples.push_back({s.timeS,e.energyJ,e.energyResidualJ,s.y,e.normalLoadN});run.maxResidual=std::max(run.maxResidual,std::abs(e.energyResidualJ)/std::max({1.,s.excitationScaleJ,s.y[37]}));close(e.energyResidualJ,0,.001,std::max({1.,s.excitationScaleJ,s.y[37]}),"full work budget");for(std::size_t i=0;i<4;++i)close(e.normalLoadN[i],e.contact.wheels[i].normalLoadN); };
    save(state, m.evaluate(state, label + "/start"));
    for (unsigned i = 1; i <= n; ++i) {
        double target = i * sampleStep;
        auto out = m.advance(state, {label + "/" + std::to_string(i), target});
        require(out.outcome == f::Outcome::TargetReached, "unexpected stop boundary");
        require(out.finalState.timeS == target, "exact sample boundary");
        run.accepted += out.acceptedInternalSteps;
        run.rejected += out.rejectedTrials;
        run.trials += out.totalTrials;
        run.minH = std::min(run.minH, out.minInternalStepS);
        run.maxH = std::max(run.maxH, out.maxInternalStepS);
        state = out.finalState;
        save(state, out.endpointStage);
        if (i % 50 == 0 || i == n)
            std::osyncstream(std::cout) << std::setprecision(17) << "run_progress=" << label << " config=" << m.configurationSha256()
                                        << " sample=" << i << "/" << n << " time_s=" << state.timeS
                                        << " accepted=" << run.accepted << " rejected=" << run.rejected << " trials=" << run.trials
                                        << " wall_s=" << std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count() << std::endl;
    }
    run.wall = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
    std::osyncstream(std::cout) << "run=" << label << " config=" << m.configurationSha256() << " initial=" << state.initialStateSha256 << " samples=" << run.samples.size() << " accepted=" << run.accepted << " rejected=" << run.rejected << " trials=" << run.trials << " min_h=" << run.minH << " max_h=" << run.maxH << " mean_h=" << duration / run.accepted << " wall_s=" << run.wall << " budget_normalized_max=" << run.maxResidual << std::endl;
    return run;
}
template <class F>
f::FullError expect(f::ErrorCode code, const std::string& path, F action, std::optional<c::WheelId> wheel = {}) {
    try {
        action();
    } catch (const f::FullError& e) {
        require(e.code() == code, "wrong error code " + std::string(f::errorCodeName(e.code())) + " expected " + std::string(f::errorCodeName(code)));
        require(e.fieldPath() == path, "wrong error field " + e.fieldPath() + " expected " + path);
        if (wheel)
            require(e.wheelId() == wheel, "wrong wheel context");
        std::cout << "typed_failure=" << f::errorCodeName(e.code()) << " field=" << e.fieldPath() << " private_accepted=" << e.context().uncommittedAcceptedInternalSteps << " private_time=" << e.context().uncommittedCandidateTimeS.value_or(-1) << std::endl;
        return e;
    }
    throw std::runtime_error("expected typed failure absent: " + path);
}
void initialAnchors() {
    {
        f::SevenVerticalVehicle a(definition(2000, 40000, true));
        auto s = a.initialize(initial(a));
        auto e = a.evaluate(s, "A-static");
        for (std::size_t i = 0; i < 4; ++i) {
            close(a.preload().normalLoadN[i], i < 2 ? 4483.04 : 3362.28);
            close(a.preload().springForceN[i], i < 2 ? 3992.7075 : 2871.9475);
        }
        close(e.energyJ, 9391.609762782813);
    }
    for (double sign : {1., -1.}) {
        auto d = definition();
        f::SevenVerticalVehicle m(d);
        auto i = initial(m, true);
        for (std::size_t w = 0; w < 4; ++w)
            setInitial(i.v[10 + w], (1 + sign / 9) * 3.2 / .32);
        auto s = m.initialize(i);
        auto e = m.evaluate(s, "traction-anchor");
        for (std::size_t w = 0; w < 4; ++w) {
            close(e.contact.wheels[w].forceC.FxN, sign * 379.0371638136628);
            close(e.normalLoadN[w], 3432.3275);
            close(e.acceleration[10 + w], sign * -60.43706235412341);
        }
        close(e.acceleration[0], sign * 1.082963325181894);
        close(e.acceleration[5], sign * -.2088838560626385);
        std::cout << "anchor=traction sign=" << sign << " ax=" << e.acceleration[0] << " pitch=" << e.acceleration[5] << std::endl;
    }
    {
        auto d = definition();
        d.program->wheels[0].steerRad = d.program->wheels[1].steerRad = constant(.02);
        bindProgram(d);
        f::SevenVerticalVehicle m(d);
        auto s = m.initialize(initial(m, true));
        auto e = m.evaluate(s, "fixed-left-anchor");
        close(e.contact.wheels[0].forceC.FxN, .6864426409921408);
        close(e.contact.wheels[0].forceC.FyN, 10.74202324780044);
        close(e.acceleration[1], .01536228978906387);
        close(e.acceleration[2], .01192951188057257);
        close(e.acceleration[4], .02279430560706466);
        close(e.acceleration[5], -.00005938300068438854);
        std::cout << "anchor=finite_steer roll=" << e.acceleration[4] << " pitch=" << e.acceleration[5] << std::endl;
    }
    {
        auto d = definition();
        d.domain->timeS = Range{0, .1};
        d.program->timeS = Range{0, .1};
        f::TimeFunction t;
        t.kind = f::FunctionKind::QuinticHermiteSegments;
        t.segments = {{0, .1, {0, .1, 1}, {.015, .2, 1}}};
        d.program->wheels[0].steerRad = d.program->wheels[1].steerRad = t;
        bindProgram(d);
        f::SevenVerticalVehicle m(d);
        auto s = m.initialize(initial(m, true));
        auto e = m.evaluate(s, "servo-anchor");
        close(e.acceleration[4], .007713321549092079);
        close(e.acceleration[2], -.000792393026941363);
        close(e.steerTorqueNm[0], .9992076069730587);
        close(e.steerTorqueNm[2], -.000792393026941363);
        close(e.ledgerPowerW[5], .1998415213946118);
        std::cout << "anchor=servo power=" << e.ledgerPowerW[5] << std::endl;
    }
}
void modeCost() {
    auto d = definition(0);
    f::SevenVerticalVehicle m(d);
    auto s = m.initialize(initial(m, false, .005));
    auto begin = std::chrono::steady_clock::now();
    auto e = m.evaluate(s, "mode-cost");
    auto evaluated = std::chrono::steady_clock::now();
    auto a = m.advance(s, {"short-mode-cost", .002});
    double evalTime = std::chrono::duration<double>(evaluated - begin).count(), advanceTime = std::chrono::duration<double>(std::chrono::steady_clock::now() - evaluated).count();
    std::cout << "mode_cost Rfast=" << e.RfastPerS << " evaluate_s=" << evalTime << " advance_0p002_s=" << advanceTime << " accepted=" << a.acceptedInternalSteps << " max_h=" << a.maxInternalStepS << " min_h=" << a.minInternalStepS << " projected_10s_wall=" << advanceTime * 5000 << " projected_divisor4_wall=" << advanceTime * 20000 << std::endl;
}
void staticEquilibrium() {
    initialAnchors();
    f::SevenVerticalVehicle m(definition());
    auto start = m.initialize(initial(m));
    auto r = integrate(m, start, 10, .02, "static10");
    for (const auto& s : r.samples) {
        for (std::size_t j = 0; j < 38; ++j)
            close(s.y[j], start.y[j]);
        for (double n : s.N)
            close(n, 3432.3275);
    }
    close(r.samples.front().energy, 8101.695949673813);
}
void modeCheck(const Run& r, double amplitude = .005, double lambda = 110.58706039036103) {
    double omega = std::sqrt(lambda), ratio = 1 - .0075 * lambda;
    for (const auto& s : r.samples) {
        double z = amplitude * std::cos(omega * s.time), v = -amplitude * omega * std::sin(omega * s.time);
        close(s.y[3] - 71. / 120, z, .001, amplitude, "mode z");
        close(s.y[17], v, .001, amplitude * omega, "mode velocity");
        for (std::size_t i = 0; i < 4; ++i) {
            close(s.y[6 + i] - .3, ratio * z, .001, amplitude, "mode unsprung");
            close(s.y[20 + i], ratio * v, .001, amplitude * omega, "mode unsprung velocity");
            close(s.N[i], 3432.3275 - 200000 * ratio * z, .001, 1, "mode normal");
        }
        close(s.energy, r.samples.front().energy, .001, 1.666852041348261, "mode excitation energy");
    }
}
void linearResponse() {
    struct Gain {
        double ks, cs, theta, normal;
    };
    for (auto g : {Gain{40000, 2000, -5.110295475939452e-7, -.03125343416504861}, Gain{48000, 2000, -5.106320935918451e-7, -.03174012074283601}, Gain{40000, 2400, -5.074402371545264e-7, -.03550571199917735}}) {
        for (double signedEpsilon : {.1, .05, .025, -.1, -.05, -.025}) {
            auto d = definition(g.cs, g.ks);
            tight(d);
            for (auto& w : d.program->wheels) {
                if (signedEpsilon > 0)
                    w.driveTorqueNm = constant(signedEpsilon);
                else
                    w.brakeMagnitudeNm = constant(-signedEpsilon);
            }
            bindProgram(d);
            f::SevenVerticalVehicle m(d);
            auto s = m.initialize(initial(m, true));
            auto a = m.advance(s, {"linear-series", .02});
            const auto& y = a.finalState.y;
            close(y[5] / signedEpsilon, g.theta, .001, 1e-8, "independent series theta gain");
            close((a.endpointStage.normalLoadN[0] - 3432.3275) / signedEpsilon, g.normal, .001, .001, "independent series normal gain");
            if (g.ks == 40000 && g.cs == 2000) {
                close((y[14] - 3.2) / signedEpsilon, 6.87435089829315e-5, .001, 1e-6, "series du gain");
                close(y[19] / signedEpsilon, -5.342744274060136e-5, .001, 1e-6, "series pitch rate");
                close((y[6] - .3) / signedEpsilon, 1.562671708252431e-7, .001, 1e-9, "series front z");
                close((y[8] - .3) / signedEpsilon, -1.562671708252431e-7, .001, 1e-9, "series rear z");
                close((a.endpointStage.omegaAbsoluteRadS[0] - 10) / signedEpsilon, .006150363496955837, .001, 1e-4, "series absolute spin");
            }
            std::cout << "series ks=" << g.ks << " cs=" << g.cs << " signed_epsilon=" << signedEpsilon << " theta_gain=" << y[5] / signedEpsilon << " N_gain=" << (a.endpointStage.normalLoadN[0] - 3432.3275) / signedEpsilon << std::endl;
        }
    }
}
Run driveRun(double sign, double duration = 2, unsigned divisor = 1, bool tightened = false) {
    auto d = definition();
    if (tightened)
        tight(d);
    d.solver->maxInternalStepS = d.solver->initialInternalStepS = .004 / divisor;
    d.solver->resolutionDivisor = divisor;
    for (auto& w : d.program->wheels) {
        if (sign > 0)
            w.driveTorqueNm = pulse(80, 2, 4);
        else
            w.brakeMagnitudeNm = pulse(80, 2, 4);
    }
    bindProgram(d);
    f::SevenVerticalVehicle m(d);
    auto i = initial(m, true);
    for (std::size_t w = 0; w < 4; ++w)
        setInitial(i.v[10 + w], (1 + sign / 9) * 3.2 / .32);
    return integrate(m, m.initialize(i), duration, .02, "drive-sign" + std::to_string(sign) + "-r" + std::to_string(divisor));
}
void accelBrake() {
    initialAnchors();
    linearResponse();
    auto plus = driveRun(1), minus = driveRun(-1);
    require(plus.samples[1].y[5] < 0 && minus.samples[1].y[5] > 0, "opposite initial pitch response");
    bool feedback = false;
    for (std::size_t i = 1; i < plus.samples.size(); ++i)
        feedback = feedback || std::abs(plus.samples[i].N[0] - 3432.3275) > 1;
    require(feedback, "normal load must feed back from radial states");
    auto high = definition(2000, 40000, false, .605);
    f::SevenVerticalVehicle m(high);
    auto s = m.initialize(initial(m, true));
    auto e = m.evaluate(s, "changed-CG");
    close(e.massMatrix[5 * 18 + 5] - 8, 1800 + (1200. * 200 / 1400) * std::pow(.3 - (1400 * .605 - 200 * .3) / 1200, 2));
    require(std::abs(e.massMatrix[5 * 18 + 5] - 21871. / 12) > 1, "CG changes actual mass matrix");
}
void compareMirror(const Run& left, const Run& right) {
    require(left.samples.size() == right.samples.size(), "mirror sample count");
    constexpr std::array<std::size_t, 4> swap{1, 0, 3, 2};
    for (std::size_t k = 0; k < left.samples.size(); ++k) {
        const auto& a = left.samples[k];
        const auto& b = right.samples[k];
        for (std::size_t j = 0; j < 38; ++j) {
            std::size_t other = j;
            double sign = 1;
            if (j < 28) {
                auto q = j % 14;
                auto block = j >= 14 ? 14u : 0u;
                if (q == 1 || q == 2 || q == 4)
                    sign = -1;
                if (q >= 6 && q < 10)
                    other = block + 6 + swap[q - 6];
                if (q >= 10)
                    other = block + 10 + swap[q - 10];
            }
            close(a.y[j], sign * b.y[other], .001, 1, "complete mirror state/work");
        }
        for (std::size_t i = 0; i < 4; ++i)
            close(a.N[i], b.N[swap[i]], .001, 1, "mirror radial N");
    }
}
void leftRight() {
    initialAnchors();
    for (bool pulsed : {false, true}) {
        std::array<Run, 2> runs;
        for (std::size_t sign = 0; sign < 2; ++sign) {
            auto d = definition();
            for (auto i : {0, 1})
                d.program->wheels[i].steerRad = pulsed ? pulse(sign == 0 ? .02 : -.02, 2, 4) : constant(sign == 0 ? .02 : -.02);
            bindProgram(d);
            f::SevenVerticalVehicle m(d);
            runs[sign] = integrate(m, m.initialize(initial(m, true)), pulsed ? 2 : .02, .02, pulsed ? "steer-pulse" : "steer-fixed");
        }
        compareMirror(runs[0], runs[1]);
    }
    auto d = definition();
    d.domain->timeS = Range{0, .1};
    d.program->timeS = Range{0, .1};
    f::TimeFunction t;
    t.kind = f::FunctionKind::QuinticHermiteSegments;
    t.segments = {{0, .1, {0, .1, 1}, {.015, .2, 1}}};
    for (auto i : {0, 1})
        d.program->wheels[i].steerRad = t;
    bindProgram(d);
    f::SevenVerticalVehicle m(d);
    auto r = integrate(m, m.initialize(initial(m, true)), .1, .02, "servo-work");
    require(r.samples.back().y[33] != 0, "Wsteer integrated");
}
void singleBump() {
    std::array<Run, 2> r;
    for (std::size_t side = 0; side < 2; ++side) {
        auto d = definition();
        d.program->wheels[side].roadHeightM = pulse(.005, .4, 2);
        bindProgram(d);
        f::SevenVerticalVehicle m(d);
        auto s = m.initialize(initial(m, true));
        auto e = m.evaluate(s, "bump-initial");
        for (double a : e.acceleration)
            close(a, 0);
        r[side] = integrate(m, s, 1, .002, "single-bump" + std::to_string(side));
        require(r[side].samples[1].N[side] > 3432.3275, "radial causality");
        require(std::abs(r[side].samples.back().y[34]) > 0, "signed road normal work");
    }
    compareMirror(r[0], r[1]);
    double previous = 1e100;
    for (double t : {.004, .002, .001}) {
        auto d = definition();
        tight(d);
        d.program->wheels[0].roadHeightM = pulse(.005, .4, 2);
        bindProgram(d);
        f::SevenVerticalVehicle m(d);
        auto s = m.initialize(initial(m, true));
        auto a = m.advance(s, {"bump-short", t});
        double ratio = (a.endpointStage.normalLoadN[0] - 3432.3275) / (t * t), error = std::abs(ratio - 61685.02750680848);
        require(error < previous, "bump Taylor N trend");
        previous = error;
        double u = (a.finalState.y[6] - .3) / std::pow(t, 4), z = (a.finalState.y[3] - 71. / 120) / std::pow(t, 5);
        std::cout << "bump_t=" << t << " N/t2=" << ratio << " zU/t4=" << u << " zS/t5=" << z << " exact_limits=61685.02750680848,102.8083791780141,34.26945972600471" << std::endl;
        require(u > 0 && z >= 0, "bump high-order response");
    }
    close(.01 * (4005 + 1000), 50.05);
    close(.5 * 200000 * (.03 * .03 - .02 * .02), 50);
    close(500 * .01 * .01, .05);
}
void coupledEnergy() {
    auto d = definition(0);
    f::SevenVerticalVehicle mode(d);
    auto a = integrate(mode, mode.initialize(initial(mode, false, .005)), 10, .02, "conservative-mode");
    modeCheck(a);
    auto damped = definition();
    f::SevenVerticalVehicle full(damped);
    auto i = initial(full, true);
    setInitial(i.q[4], .001);
    setInitial(i.q[5], -.001);
    auto b = integrate(full, full.initialize(i), 10, .02, "open-dissipative");
    require(b.samples.back().y[35] > 0 && b.samples.back().y[31] > 0, "suspension/slip dissipations integrated");
}
void refinement() {
    auto level = [](unsigned divisor, bool driven) {if(driven)return driveRun(1,10,divisor,true);auto d=definition(0);tight(d);d.solver->initialInternalStepS=d.solver->maxInternalStepS=.004/divisor;d.solver->resolutionDivisor=divisor;f::SevenVerticalVehicle m(d);auto r=integrate(m,m.initialize(initial(m,false,.005)),10,.02,"refine-mode-r"+std::to_string(divisor));modeCheck(r);return r; };
    for (bool driven : {false, true}) {
        std::array<std::future<Run>, 3> jobs;
        for (unsigned i = 0; i < 3; ++i)
            jobs[i] = std::async(std::launch::async, level, 1u << i, driven);
        std::array<Run, 3> r;
        for (std::size_t i = 0; i < 3; ++i)
            r[i] = jobs[i].get();
        require(r[0].accepted < r[1].accepted && r[1].accepted < r[2].accepted, "three actual resolutions must differ");
        require(r[0].maxH > r[1].maxH && r[1].maxH > r[2].maxH, "actual h refinement must be demonstrated");
        double maxDiff = 0;
        for (std::size_t k = 0; k < r[1].samples.size(); ++k) {
            for (std::size_t j = 0; j < 38; ++j) {
                auto x = r[1].samples[k].y[j], y = r[2].samples[k].y[j];
                close(x, y, .01, 1, "last two physical/work levels");
                maxDiff = std::max(maxDiff, std::abs(x - y) / std::max(1., std::abs(y)));
            }
            for (std::size_t j = 0; j < 4; ++j)
                close(r[1].samples[k].N[j], r[2].samples[k].N[j], .01, 1, "last two N levels");
        }
        std::cout << "refinement driven=" << driven << " last_two_max=" << maxDiff << " actual_counts=" << r[0].accepted << "," << r[1].accepted << "," << r[2].accepted << " order=not_claimed_roundoff_or_nonmonotone" << std::endl;
    }
}
void liftRejected() {
    auto d = definition();
    d.program->wheels[0].roadHeightM = constant(-.02);
    bindProgram(d);
    f::SevenVerticalVehicle m(d);
    auto i = initial(m, true);
    expect(f::ErrorCode::LiftUnsupported, "wheels[0].radialCompressionM", [&] { m.initialize(i); }, c::WheelId::FL);
    close(.0171616375 - .02, -.0028383625);
    close(3432.3275 - 4000, -567.6725);
    f::SevenVerticalVehicle legal(definition());
    close(legal.evaluate(legal.initialize(initial(legal)), "recovered").normalLoadN[0], 3432.3275);
}
void travelLimit() {
    f::SevenVerticalVehicle m(definition());
    auto i = initial(m, true);
    setInitial(i.q[3], 71. / 120 - .081);
    expect(f::ErrorCode::TravelLimit, "wheels[0].lM", [&] { m.initialize(i); }, c::WheelId::FL);
    close(m.evaluate(m.initialize(initial(m)), "recovery").normalLoadN[0], 3432.3275);
}
void angleDomain() {
    f::SevenVerticalVehicle m(definition());
    auto i = initial(m, true);
    setInitial(i.q[4], .080001);
    expect(f::ErrorCode::AngleDomain, "q[4]", [&] { m.initialize(i); });
    close(m.evaluate(m.initialize(initial(m)), "recovery").acceleration[4], 0);
}
void doubleTransferGuard() {
    auto d = definition();
    d.ownership.oldTransfer = "enabled";
    expect(f::ErrorCode::OwnershipViolation, "ownership", [&] { f::SevenVerticalVehicle m(d); });
    d = definition();
    d.ownership.normal = "state_radial+prescribed";
    expect(f::ErrorCode::OwnershipViolation, "ownership", [&] { f::SevenVerticalVehicle m(d); });
    ownershipOracle();
}
void atomicFailure() {
    auto d = definition(0);
    d.solver->maxTrials = 1;
    d.solver->initialInternalStepS = 1e-6;
    f::SevenVerticalVehicle m(d);
    auto s = m.initialize(initial(m, false, .005));
    const auto original = s;
    const auto bytes = m.canonicalBytes();
    auto previous = m.evaluate(s, "previous");
    std::vector<f::FullState> journal{s};
    const auto oldJournal = journal;
    auto trial = m.trial(s, 1e-6, "independent-prefix");
    require(trial.errorNorm <= 1 && !trial.event, "private prefix must be legal");
    close(trial.y5[3] - 71. / 120, .005 * std::cos(10.516038245953704e-6), 1e-10, 1, "prefix analytic cos");
    auto error = expect(f::ErrorCode::StepExhausted, "solver.maxTrials", [&] {auto result=m.advance(s,{"late-failure",.002});journal.push_back(result.finalState); });
    require(error.context().uncommittedAcceptedInternalSteps == 1 && error.context().uncommittedCandidateTimeS.value_or(0) > 0, "must fail after accepted private prefix");
    require(s == original && journal == oldJournal && bytes == m.canonicalBytes(), "whole request immutable");
    auto after = m.evaluate(s, "previous");
    require(previous.rhs == after.rhs && previous.contact.wheels[0].normalLoadN == after.contact.wheels[0].normalLoadN, "previous result unchanged");
    auto recovered = m.advance(s, {"legal-recovery", 1e-6});
    require(recovered.finalState.timeS == 1e-6, "recovery reaches target");
    auto bad = s;
    bad.y[5] = std::numeric_limits<double>::quiet_NaN();
    expect(f::ErrorCode::NonFiniteInput, "state.y[5]", [&] { m.evaluate(bad, "nan"); });
    bad = s;
    bad.configurationSha256 = std::string(64, 'a');
    expect(f::ErrorCode::ConfigurationMismatch, "state.configurationSha256", [&] { m.evaluate(bad, "hash"); });
    bad = s;
    bad.E0J += 1;
    expect(f::ErrorCode::ConfigurationMismatch, "state.E0J", [&] { m.evaluate(bad, "tampered-energy"); });
    require(s == original && journal == oldJournal, "recovery/failures never mutate caller");
}
std::vector<const f::PointMotion*> points(const f::FullKinematics& k) {
    std::vector<const f::PointMotion*> p{&k.S, &k.O, &k.G};
    for (std::size_t i = 0; i < 4; ++i) {
        p.push_back(&k.U[i]);
        p.push_back(&k.W[i]);
        p.push_back(&k.springUpper[i]);
    }
    if (k.Q)
        p.push_back(&*k.Q);
    return p;
}
void derivativeDiagnostics() {
    for (bool offset : {false, true}) {
        auto d = definition(2000, 40000, false, .55, offset);
        d.program->wheels[0].steerRad = constant(.03);
        bindProgram(d);
        f::SevenVerticalVehicle model(d);
        auto ini = initial(model, true);
        setInitial(ini.q[4], .01);
        setInitial(ini.q[5], -.02);
        auto state = model.initialize(ini);
        auto baseline = model.deriveKinematics(state, "derivative-base");
        auto pbase = points(baseline);
        std::size_t count = pbase.size() * 3;
        auto at = [&](std::array<double, 18> perturb, std::array<double, 18> rates) {auto changed=d;auto s=state;bool newProgram=false;for(std::size_t j=0;j<14;++j){s.y[j]+=perturb[j];s.y[14+j]+=rates[j];}for(std::size_t j=0;j<4;++j){double angle=(j==0?.03:0)+perturb[14+j];if(perturb[14+j]!=0||rates[14+j]!=0){newProgram=true;if(rates[14+j]==0)changed.program->wheels[j].steerRad=constant(angle);else{f::TimeFunction fn;fn.kind=f::FunctionKind::QuinticHermiteSegments;fn.segments={{0,10,{angle,rates[14+j],0},{angle+10*rates[14+j],rates[14+j],0}}};changed.program->wheels[j].steerRad=fn;changed.domain->timeS=Range{0,.1};changed.program->timeS=Range{0,.1};fn.segments={{0,.1,{angle,rates[14+j],0},{angle+.1*rates[14+j],rates[14+j],0}}};changed.program->wheels[j].steerRad=fn;}}}
            if(!newProgram)return model.deriveKinematics(s,"derivative-query");bindProgram(changed);f::SevenVerticalVehicle m(changed);auto i=initial(m,true);for(std::size_t j=0;j<14;++j){setInitial(i.q[j],s.y[j]);setInitial(i.v[j],s.y[14+j]);}auto fresh=m.initialize(i);return m.deriveKinematics(fresh,"derivative-query"); };
        auto extract = [&](const f::FullKinematics& k, bool bias = false) {std::vector<double> r;for(auto p:points(k))for(std::size_t j=0;j<3;++j)r.push_back(bias?(*p->accelerationBiasWorldMps2)[j]:p->positionWorldM[j]);return r; };
        std::array<std::vector<double>, 18> pureBias;
        std::array<double, 18> zero{};
        constexpr double speed = .1;
        for (std::size_t i = 0; i < 18; ++i) {
            auto rates = zero;
            rates[i] = speed;
            pureBias[i] = extract(at(zero, rates), true);
        }
        auto baseValues = extract(baseline);
        double maxFirst = 0, maxSecond = 0;
        unsigned firstAxes = 0, mixedPairs = 0;
        for (std::size_t i = 0; i < 18; ++i) {
            std::array<std::vector<double>, 3> first, second;
            for (unsigned level = 0; level < 3; ++level) {
                double h = std::ldexp(1., -7 - static_cast<int>(level));
                auto a = zero, b = zero;
                a[i] = h;
                b[i] = -h;
                auto plus = extract(at(a, zero)), minus = extract(at(b, zero));
                first[level].resize(count);
                second[level].resize(count);
                for (std::size_t j = 0; j < count; ++j) {
                    first[level][j] = (plus[j] - minus[j]) / (2 * h);
                    second[level][j] = (plus[j] - 2 * baseValues[j] + minus[j]) / (h * h);
                }
            }
            for (std::size_t j = 0; j < count; ++j) {
                double r1 = (4 * first[2][j] - first[1][j]) / 3, r2 = (4 * second[2][j] - second[1][j]) / 3;
                double expected1 = pbase[j / 3]->linearJacobianWorld[(j % 3) * 18 + i], expected2 = pureBias[i][j] / (speed * speed);
                maxFirst = std::max(maxFirst, std::abs(r1 - expected1));
                maxSecond = std::max(maxSecond, std::abs(r2 - expected2));
                close(r1, expected1, 1e-8, 1, "kinematic first Richardson");
                close(r2, expected2, 1e-7, 1, "kinematic diagonal Hessian Richardson");
            }
            ++firstAxes;
            for (std::size_t k = i + 1; k < 18; ++k) {
                auto rates = zero;
                rates[i] = rates[k] = speed;
                auto bothBias = extract(at(zero, rates), true);
                std::array<std::vector<double>, 3> mixed;
                for (unsigned level = 0; level < 3; ++level) {
                    double h = std::ldexp(1., -7 - static_cast<int>(level));
                    std::array<std::vector<double>, 4> v;
                    for (unsigned corner = 0; corner < 4; ++corner) {
                        auto p = zero;
                        p[i] = (corner & 1) ? h : -h;
                        p[k] = (corner & 2) ? h : -h;
                        v[corner] = extract(at(p, zero));
                    }
                    mixed[level].resize(count);
                    for (std::size_t j = 0; j < count; ++j)
                        mixed[level][j] = (v[3][j] - v[2][j] - v[1][j] + v[0][j]) / (4 * h * h);
                }
                for (std::size_t j = 0; j < count; ++j) {
                    double actual = (4 * mixed[2][j] - mixed[1][j]) / 3, expected = (bothBias[j] - pureBias[i][j] - pureBias[k][j]) / (2 * speed * speed);
                    maxSecond = std::max(maxSecond, std::abs(actual - expected));
                    close(actual, expected, 1e-7, 1, "kinematic mixed Hessian Richardson");
                }
                ++mixedPairs;
            }
        }
        std::cout << "derivative offset=" << offset << " axes=" << firstAxes << " mixed=" << mixedPairs << " first_max=" << maxFirst << " Hessian_max=" << maxSecond << " h=2^-7,2^-8,2^-9" << std::endl;
        require(firstAxes == 18 && mixedPairs == 153, "complete derivative directions");
        auto e = model.evaluate(state, "jacobian-base");
        std::array<double, 3> errors{};
        for (std::size_t column = 0; column < 28; ++column) {
            std::array<std::array<double, 28>, 3> fd{};
            for (unsigned level = 0; level < 3; ++level) {
                double h = std::ldexp(1., -7 - static_cast<int>(level));
                auto plus = state, minus = state;
                plus.y[column] += h;
                minus.y[column] -= h;
                auto ep = model.evaluate(plus, "jacobian-fd-plus"), em = model.evaluate(minus, "jacobian-fd-minus");
                for (std::size_t row = 0; row < 28; ++row)
                    fd[level][row] = (ep.rhs[row] - em.rhs[row]) / (2 * h);
            }
            for (std::size_t row = 0; row < 28; ++row) {
                double expected = e.mechanicalJacobian[row * 28 + column];
                for (unsigned level = 0; level < 3; ++level)
                    errors[level] = std::max(errors[level], std::abs(fd[level][row] - expected) / std::max(1., std::abs(expected)));
            }
        }
        std::cout << "local_jacobian_diagnostic offset=" << offset << " scaled_max_errors=" << errors[0] << "," << errors[1] << "," << errors[2] << " not_a_new_scientific_gate=true" << std::endl;
        require(errors[2] < errors[0], "full Jacobian FD refinement trend");
    }
    auto d = definition(2000, 40000, false, .55, true);
    f::SevenVerticalVehicle m(d);
    auto s = m.initialize(initial(m, true));
    auto k = m.deriveKinematics(s, "offset-reference");
    close(k.S.linearJacobianWorld[14], 1. / 2800);
    close(k.S.linearJacobianWorld[18 + 14], -1. / 1400);
    close(100 * k.S.linearJacobianWorld[14] * .1, 1. / 280);
}
void momentumCancellation() {
    // Captured binary64 stage states at 9a31c23 and eac9330, assumed DES037-B fixtures.
    // The original evaluator rejects the first pair; eac9330 rejects the later pair.
    for (unsigned captured = 0; captured < 4; ++captured) {
        const bool driven = captured % 2 == 0;
        auto d = definition();
        if (driven) {
            tight(d);
            d.solver->maxInternalStepS = d.solver->initialInternalStepS = .004;
            d.solver->resolutionDivisor = 1;
            for (auto& w : d.program->wheels)
                w.driveTorqueNm = pulse(80, 2, 4);
            bindProgram(d);
        }
        f::SevenVerticalVehicle m(d);
        auto i = initial(m, true);
        if (driven) {
            for (std::size_t w = 0; w < 4; ++w)
                setInitial(i.v[10 + w], (1. + 1. / 9) * 3.2 / .32);
        } else {
            setInitial(i.q[4], .001);
            setInitial(i.q[5], -.001);
        }
        auto s = m.initialize(i);
        if (driven) {
            s.timeS = 6.327813923993075;
            s.y = {23.06140973541407, -1.4906399339122113e-16, -1.6996011378367042e-17, 0.5916666666546643, -1.3217428877928724e-17, -2.4076026920271027e-11, 0.3000000000045297, 0.3000000000045297, 0.29999999998843074, 0.29999999998843074, 72.66139977885884, 72.66139977885884, 72.63614285336993, 72.63614285336993, 3.726192154095513, -4.7263120944588126e-17, 1.2830220541286689e-20, -1.8637746077283804e-10, 2.648505811297216e-17, -1.8461349210727723e-10, -2.0059842733244236e-11, -2.0059478050338802e-11, -1.2188126190668176e-11, -1.2187786080151669e-11, 11.644350481947297, 11.644350481947297, 11.644350481947297, 11.644350481947297, 2728.3961457876517, 0.0, 0.0, 128.5020564044229, 0.0, 0.0, 0.0, 0.20207883849226313, 0.0, 2728.3961457876517};
        } else {
            s.timeS = 7.264639063417554;
            s.y = {23.246858224707374, 0.0012325036171495613, 6.0927349394579906e-05, 0.5916666666666639, 5.7185295038668275e-08, 1.5747684868203012e-13, 0.30000000753717054, 0.29999999246279196, 0.3000000075372079, 0.2999999924628295, 72.64449932299176, 72.64480187170527, 72.64449965207109, 72.64480220211638, 3.200000000049546, 0.00018261432105441385, 7.956055841027073e-07, 1.0473582381986403e-13, -1.5731876124626656e-08, -1.9700681917006845e-12, -2.0884187964143703e-09, 2.0896649297244275e-09, -2.0896603160709696e-09, 2.088421234762007e-09, 9.999998008689381, 10.00000202404519, 9.999998008689381, 10.00000202404519, 0.0, 0.0, 0.0, 0.002254394829382466, 0.0, 0.0, 0.0, 0.202288701992612, 0.0, 0.0};
        }
        if (captured == 2) {
            s.timeS = 7.051912700668487;
            s.y = {25.759540915855048, -1.8620238693451575e-16, -1.7185193702493836e-17, 0.591666666662525, -4.569674273804939e-17, -1.1589785033356112e-13, 0.29999999999901145, 0.2999999999990115, 0.29999999999984306, 0.29999999999984306, 81.09305971769882, 81.09305971769882, 81.06780279220992, 81.06780279220992, 3.7261921540997296, -4.358601657814926e-17, 1.3740792759348565e-18, 2.1605093204783574e-11, -3.1080879131975235e-16, 4.165540920268848e-11, -1.3162091248126846e-12, -1.31937121326276e-12, 1.4600041722297175e-11, 1.4600245108387278e-11, 11.644350481485539, 11.644350481485539, 11.644350481485539, 11.644350481485539, 2728.3961457876517, 0.0, 0.0, 128.5020564044229, 0.0, 0.0, 0.0, 0.20207883849226313, 0.0, 2728.3961457876517};
        }
        if (captured == 3) {
            s.timeS = 9.611706044535874;
            s.y = {30.757472563598334, 0.001674233324109838, 6.20157322072092e-05, 0.5916666666666639, 2.7138431623750734e-08, -2.2972896394765125e-16, 0.3000000035655332, 0.29999999643446684, 0.30000000356553325, 0.2999999964344667, 96.11516642605878, 96.1154744677267, 96.1151667551381, 96.11547479813781, 3.1999999994373627, 0.00019257605688214458, 2.402275010989921e-07, 6.931639536207364e-14, -9.489881654648173e-09, 8.827641661868627e-16, -1.2500489204517494e-09, 1.2500517360988425e-09, -1.2500546773085212e-09, 1.2500546152801142e-09, 9.99999941013578, 10.000000622530528, 9.99999941013578, 10.000000622530528, 0.0, 0.0, 0.0, 0.0022545245785177558, 0.0, 0.0, 0.0, 0.20228870199401433, 0.0, 0.0};
        }
        const auto before = s;
        auto e = m.evaluate(s, driven ? "captured-driven-r1" : "captured-open-dissipative");
        require(s.timeS == before.timeS && s.y == before.y, "captured stage evaluation mutated state");
        close(e.angularMomentumResidualNm, 0, 1e-10, 1, "captured fixed-world-origin moment");
        close(e.forceResidualN, 0, 1e-10, 1, "captured world force");
        std::cout << std::setprecision(17) << "captured_momentum index=" << captured << " driven=" << driven << " time=" << s.timeS
                  << " angular_residual_Nm=" << e.angularMomentumResidualNm << " force_residual_N=" << e.forceResidualN << '\n';
    }
}
bool dispatch(std::string_view name) {
    if (name == "momentum_cancellation") {
        momentumCancellation();
        return true;
    }
    if (name == "initial_anchors")
        initialAnchors();
    else if (name == "derivative_diagnostics")
        derivativeDiagnostics();
    else if (name == "linear_response")
        linearResponse();
    else if (name == "mode_cost")
        modeCost();
    else if (name == "static_equilibrium")
        staticEquilibrium();
    else if (name == "accel_brake")
        accelBrake();
    else if (name == "left_right")
        leftRight();
    else if (name == "single_bump")
        singleBump();
    else if (name == "coupled_energy")
        coupledEnergy();
    else if (name == "refinement")
        refinement();
    else if (name == "lift_rejected")
        liftRejected();
    else if (name == "travel_limit")
        travelLimit();
    else if (name == "angle_domain")
        angleDomain();
    else if (name == "double_transfer_guard")
        doubleTransferGuard();
    else if (name == "atomic_failure")
        atomicFailure();
    else
        return false;
    return true;
}
} // namespace full_test
namespace {
// Stage-A failure reporting: the harness labels identify this selector and executable, and the
// bounded first-failure records (one per failing worker thread) are printed on failure only.
std::string executableIdentity(const char* argv0) {
    namespace fs = std::filesystem;
    std::error_code error;
    const fs::path path = fs::absolute(fs::path(argv0 == nullptr ? "" : argv0), error);
    if (error)
        return "unknown";
    std::string hash = "unavailable";
    try {
        hash = vehicle::common::sha256File(path);
    } catch (const std::exception&) {
        hash = "unreadable";
    }
    return path.string() + " sha256=" + hash;
}
std::string numberText(const std::optional<double>& value) {
    if (!value)
        return "unknown";
    std::ostringstream text;
    text << std::setprecision(17) << *value;
    return text.str();
}
void printFirstFailureRecords() {
    const auto records = vehicle::component_suspension::firstFailureRecords();
    std::cout << std::setprecision(17) << "diag_first_failure_records=" << records.size() << '\n';
    for (std::size_t r = 0; r < records.size(); ++r) {
        const auto& record = records[r];
        const auto& balance = record.balance;
        std::cout << "diag_record=" << r << " selector=" << record.selector << " source_head=" << record.sourceHead
                  << " executable=" << record.executableIdentity << " configuration=" << record.configurationSha256
                  << " scenario=" << record.requestId << " trial=" << record.trialId << " stage=" << record.stageId
                  << " divisor=" << (record.divisor ? std::to_string(*record.divisor) : std::string("unknown"))
                  << " time_s=" << numberText(record.timeS) << " h_s=" << numberText(record.stepS)
                  << " step_captured=" << (record.stepCaptured ? 1 : 0)
                  << " accepted=" << record.acceptedInternalSteps << " rejected=" << record.rejectedTrials
                  << " trials=" << record.totalTrials << " worker_thread=" << record.workerThread
                  << " failing_axis=" << balance.failingAxis << " force_failed=" << (balance.forceFailed ? 1 : 0)
                  << " angular_failed=" << (balance.angularFailed ? 1 : 0) << '\n';
        for (unsigned channel = 0; channel < 2; ++channel) {
            const auto& axes = channel == 0 ? balance.force : balance.angularMomentum;
            for (std::size_t axis = 0; axis < axes.size(); ++axis) {
                const auto& a = axes[axis];
                std::cout << "diag_axis=" << r << " channel=" << (channel == 0 ? "force" : "angularMomentum")
                          << " axis=" << axis << " lhs=" << a.lhs << " rhs=" << a.rhs << " residual=" << a.residual
                          << " scale=" << a.scale << " threshold=" << a.threshold << " ratio=" << a.exceedanceRatio
                          << " exceeded=" << (a.exceeded ? 1 : 0) << '\n';
            }
        }
    }
}
} // namespace
int main(int argc, char** argv) {
    if (argc != 2 && argc != 4)
        return 2;
    const std::string_view mode = argv[1];
    const std::string_view inject = argc == 4 ? argv[3] : "";
    if (argc == 4 && (std::string_view(argv[2]) != "--inject" || !((mode == "static_load_oracle" && inject == "total-as-sprung") || (mode == "ownership_oracle" && inject == "double-transfer"))))
        return 2;
    try {
        vehicle::component_suspension::setDiagnosticHarness(
            {std::string(mode) + (inject.empty() ? "" : "/" + std::string(inject)),
             VEHICLE_TEXT(VEHICLE_SOURCE_HEAD), executableIdentity(argv[0])});
        std::cout << std::setprecision(17) << "contract=DES033-9/DES037 provenance=assumed validation=UNVALIDATED scale=1_SI tolerance=1e-10\n";
        if (mode == "static_load_oracle")
            staticLoadOracle(inject);
        else if (mode == "ownership_oracle")
            ownershipOracle(inject);
        else if (mode == "manual_oracle") {
            staticLoadOracle();
            ownershipOracle();
        } else if (mode == "cost_trial")
            full_test::costTrial();
        else if (full_test::dispatch(mode)) {
        } else
            return 2;
        std::cout << "oracle_pass=true selector=" << mode << " mutations_rejected=" << mutationCount << '\n';
        return 0;
    } catch (const std::exception& error) {
        std::cerr << "oracle_failure=" << error.what() << '\n';
        printFirstFailureRecords();
        return 1;
    }
}
