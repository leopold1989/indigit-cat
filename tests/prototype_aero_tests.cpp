#include "vehicle/prototype_aero.hpp"
#include "vehicle/common/sha256.hpp"
#include <cmath>
#include <limits>
#include <iostream>
#include <sstream>
#include <string>

namespace {
namespace p = vehicle::prototype;
void require(bool ok, const std::string& message) {
    if (!ok)
        throw std::runtime_error(message);
}
void near(double actual, double expected) {
    if (!std::isfinite(actual) || std::abs(actual - expected) > 1e-10 * std::max(1.0, std::abs(expected))) {
        std::ostringstream stream;
        stream.precision(17);
        stream << "actual=" << actual << " expected=" << expected;
        throw std::runtime_error(stream.str());
    }
}
p::AeroCoefficients coefficients(double cx, double cy, double cz, double cmx, double cmy, double cmz) {
    p::AeroCoefficients value;
    value.cx = cx;
    value.cy = cy;
    value.cz = cz;
    value.cmx = cmx;
    value.cmy = cmy;
    value.cmz = cmz;
    return value;
}
p::AeroDefinition prescribed() {
    p::AeroDefinition definition;
    definition.provenance = vehicle::component::Source::Assumed;
    definition.qualityProfile = "fixture_only";
    definition.sourceToBody = {1, 0, 0, 0, -1, 0, 0, 0, -1};
    definition.sourcePoint = {0.5, 0.2, -0.8};
    definition.sourceCoefficients = coefficients(-0.5, 0.1, 0.2, 0.02, -0.03, 0.04);
    definition.densityKgM3 = 1.2;
    definition.speedMps = 20;
    definition.areaM2 = 2;
    definition.lengthM = 2;
    definition.domain.speedLo = 0;
    definition.domain.speedHi = 20;
    definition.domain.betaLo = -1;
    definition.domain.betaHi = 1;
    definition.domain.heightLo = 0;
    definition.domain.heightHi = 1;
    definition.motion.sprungCgB = {0, 0, 0.5};
    definition.motion.totalCgB = {0.1, 0, 0.6};
    definition.motion.velocityAtQB = {3, 1.012, 0.208};
    definition.motion.angularVelocityB = {0.01, -0.02, 0.03};
    definition.motion.totalCgVelocityB = {2.998, 1.002, 0.19};
    definition.motion.uniformWindB = {-17, 1.012, 0.208};
    definition.querySpeedMps = 20;
    return definition;
}
void seal(p::AeroDefinition& definition) {
    definition.bytes = p::canonicalAeroBytes(definition);
    definition.declaredHash = vehicle::common::sha256(definition.bytes);
}
p::GridHistory history(p::AeroCoefficients value, bool checkpointDrift) {
    p::GridHistory grid;
    grid.geometryHash = "assumed-fixture-geometry";
    grid.configHash = "assumed-fixture-config";
    grid.referencePoint = {0.5, 0.2, -0.8};
    grid.areaM2 = 2;
    grid.lengthM = 2;
    grid.densityKgM3 = 1.2;
    grid.records.resize(2000);
    for (int i = 0; i < 2000; ++i) {
        grid.records[static_cast<std::size_t>(i)].coefficient = value;
        if (checkpointDrift && i >= 1000)
            grid.records[static_cast<std::size_t>(i)].coefficient.cx = value.cx + 0.01;
        grid.records[static_cast<std::size_t>(i)].initialResidual = {1e-7, 1e-7, 1e-7, 1e-7, 1e-7, 1e-7};
        grid.records[static_cast<std::size_t>(i)].massImbalanceRatio = 0;
    }
    return grid;
}
p::AeroDefinition gridFixture(p::AeroCoefficients coarse, p::AeroCoefficients mid, p::AeroCoefficients fine, bool drift) {
    auto definition = prescribed();
    definition.kind = p::AeroRequestKind::GridQualifiedFixture;
    definition.sourceCoefficients = {};
    definition.grids = {history(coarse, drift), history(mid, drift), history(fine, drift)};
    return definition;
}
p::AeroEvaluation poison() {
    p::AeroEvaluation value;
    value.forceB = {12345.6, 12345.6, 12345.6};
    value.bodyPowerW = 12345.6;
    value.scientificValidated = true;
    return value;
}
void expectReject(const char* name, p::AeroDefinition definition, p::AeroErrorCode code) {
    auto kept = poison();
    try {
        kept = p::admitPrototypeAero(definition);
        throw std::runtime_error(std::string(name) + " admitted");
    } catch (const p::AeroError& error) {
        if (error.code() != code) {
            std::ostringstream stream;
            stream << name << " code=" << static_cast<int>(error.code()) << " path=" << error.path() << " expected=" << static_cast<int>(code);
            throw std::runtime_error(stream.str());
        }
    }
    require(kept.forceB.x == 12345.6 && kept.scientificValidated, std::string(name) + " wrote a fallback wrench");
}
void wrenchTransform() {
    auto w = prescribed();
    seal(w);
    const auto evaluation = p::admitPrototypeAero(w);
    near(evaluation.pointB.x, 0.5);
    near(evaluation.pointB.y, -0.2);
    near(evaluation.pointB.z, 0.8);
    near(evaluation.forceB.x, -240);
    near(evaluation.forceB.y, -48);
    near(evaluation.forceB.z, -96);
    near(evaluation.consumedMomentB.x, 19.2);
    near(evaluation.consumedMomentB.y, 28.8);
    near(evaluation.consumedMomentB.z, -38.4);
    near(evaluation.reportedMomentAtSprungCgB.x, 52.8);
    near(evaluation.reportedMomentAtSprungCgB.y, 4.8);
    near(evaluation.reportedMomentAtSprungCgB.z, -110.4);
    near(evaluation.reportedMomentAtTotalCgB.x, 48);
    near(evaluation.reportedMomentAtTotalCgB.y, 19.2);
    near(evaluation.reportedMomentAtTotalCgB.z, -105.6);
    near(evaluation.bodyPowerW, -790.08);
    near(evaluation.airReferencePowerW, -4801.536);
    near(evaluation.windTranslationPowerW, 4011.456);
    near(evaluation.totalCgSlipB.x, 0);
    near(evaluation.totalCgSlipB.y, 0);
    near(evaluation.totalCgSlipB.z, 0.012);
    near(evaluation.totalCgSlipPowerW, -1.152);
    near(evaluation.bodyPowerW, evaluation.airReferencePowerW + evaluation.windTranslationPowerW);
    require(evaluation.forceApplications == 1 && evaluation.momentApplications == 1, "wrench applied more than once");
    require(evaluation.momentReference == "Q", "moment was consumed away from Q");
    require(!evaluation.scientificValidated && !evaluation.realMapEligible, "assumed fixture was labeled scientific");
    require(evaluation.admission == "fixture_only_unvalidated", "admission label changed");
    auto repeated = w;
    repeated.repeatMomentTransfer = true;
    seal(repeated);
    expectReject("repeat_transfer", repeated, p::AeroErrorCode::DuplicateApplication);

    auto tail = prescribed();
    tail.sourceToBody = {1, 0, 0, 0, 1, 0, 0, 0, 1};
    tail.directForce = true;
    tail.directForceN = {100, 0, 0};
    tail.sourcePoint = {};
    tail.motion = {};
    tail.motion.velocityAtQB = {5, 0, 0};
    tail.motion.uniformWindB = {15, 0, 0};
    tail.speedMps = 5;
    tail.querySpeedMps = 5;
    seal(tail);
    const auto tailwind = p::admitPrototypeAero(tail);
    near(tailwind.forceB.x, 100);
    near(tailwind.bodyPowerW, 500);
    near(tailwind.airReferencePowerW, -1000);
    near(tailwind.windTranslationPowerW, 1500);
    require(tailwind.bodyPowerW > 0 && !tailwind.scientificValidated, "tailwind power sign was forced nonpositive");

    const auto fine = coefficients(-0.5, 0.1, 0.2, 0, -0.03, 0.04);
    auto mid = fine;
    mid.cx = -0.4995;
    mid.cmx = 0.0002;
    auto coarse = fine;
    coarse.cx = -0.498;
    coarse.cmx = 0.0008;
    auto grids = gridFixture(coarse, mid, fine, false);
    seal(grids);
    const auto admitted = p::admitPrototypeAero(grids);
    require(admitted.iterationEstablished && admitted.gridQualified && !admitted.scientificValidated, "converged fixture grid was not admitted as unvalidated");
    near(admitted.admittedSourceCoefficients.cx, -0.5);
    near(admitted.admittedSourceCoefficients.cmx, 0);
    near(admitted.forceB.x, -240);
    near(admitted.consumedMomentB.x, 0);
}
void rejectUnconverged() {
    const auto fine = coefficients(-0.5, 0.1, 0.2, 0.02, -0.03, 0.04);
    auto drifted = gridFixture(fine, fine, fine, true);
    seal(drifted);
    expectReject("checkpoint_despite_small_grid_gap", drifted, p::AeroErrorCode::IterationNotEstablished);

    auto coarse = coefficients(0, 0, 0, 0.001, 0, 0);
    auto mid = coefficients(0, 0, 0, 0.00025, 0, 0);
    auto rejected = gridFixture(coarse, mid, coefficients(0, 0, 0, 0, 0, 0), false);
    seal(rejected);
    expectReject("near_zero_scale_two_point_five_percent", rejected, p::AeroErrorCode::GridUnqualified);

    auto hashed = prescribed();
    seal(hashed);
    hashed.declaredHash = "0000000000000000000000000000000000000000000000000000000000000000";
    expectReject("wrong_hash", hashed, p::AeroErrorCode::InvalidHash);

    auto outside = prescribed();
    outside.querySpeedMps = 21;
    seal(outside);
    expectReject("outside_domain", outside, p::AeroErrorCode::OutsideDomain);

    auto missing = prescribed();
    missing.provenance.reset();
    missing.qualityProfile = "named-unapproved-profile";
    seal(missing);
    expectReject("missing_source_enum", missing, p::AeroErrorCode::MissingData);

    auto rotated = gridFixture(fine, fine, fine, true);
    rotated.sourceToBody[0] = std::numeric_limits<double>::quiet_NaN();
    seal(rotated);
    expectReject("nan_rotation", rotated, p::AeroErrorCode::InvalidFrame);

    auto real = prescribed();
    real.realPackage = true;
    seal(real);
    expectReject("real_package", real, p::AeroErrorCode::QualityProfileUnapproved);

    auto shear = prescribed();
    shear.motion.uniformWind = false;
    seal(shear);
    expectReject("sheared_wind", shear, p::AeroErrorCode::OutsideDomain);

    auto attitude = prescribed();
    attitude.queryRollRad = 0.001;
    seal(attitude);
    expectReject("unsupported_attitude", attitude, p::AeroErrorCode::UnsupportedAttitude);

    auto cell = prescribed();
    cell.domain.cellComplete = false;
    seal(cell);
    expectReject("missing_cell", cell, p::AeroErrorCode::OutsideDomain);
}
} // namespace

int main(int argc, char** argv) {
    try {
        if (argc != 2)
            return 2;
        const std::string name = argv[1];
        if (name == "wrench_transform")
            wrenchTransform();
        else if (name == "reject_unconverged")
            rejectUnconverged();
        else
            return 2;
        std::cout << "prototype_aero." << name << " PASS assumed_fixture_only=true scientific_validated=false\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
