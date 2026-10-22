// DES033 sections 9.1/9.2: assumed SI mathematical fixtures, not a vehicle baseline.
// These independent oracles deliberately do not link a production suspension/MF solver.
#include <algorithm>
#include <array>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <string>
#include <string_view>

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
int main(int argc, char** argv) {
    if (argc != 2 && argc != 4)
        return 2;
    const std::string_view mode = argv[1];
    const std::string_view inject = argc == 4 ? argv[3] : "";
    if (argc == 4 && (std::string_view(argv[2]) != "--inject" || !((mode == "static_load_oracle" && inject == "total-as-sprung") || (mode == "ownership_oracle" && inject == "double-transfer"))))
        return 2;
    try {
        std::cout << std::setprecision(17) << "contract=DES033-9 fixture=A provenance=assumed validation=mathematical-only task12=NOT-IMPLEMENTED scale=1_SI tolerance=1e-10\n";
        if (mode == "static_load_oracle")
            staticLoadOracle(inject);
        else if (mode == "ownership_oracle")
            ownershipOracle(inject);
        else if (mode == "manual_oracle") {
            staticLoadOracle();
            ownershipOracle();
        } else
            return 2;
        std::cout << "oracle_pass=true selector=" << mode << " mutations_rejected=" << mutationCount << '\n';
        return 0;
    } catch (const std::exception& error) {
        std::cerr << "oracle_failure=" << error.what() << '\n';
        return 1;
    }
}
