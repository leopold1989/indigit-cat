#include "vehicle/road.hpp"
#include "vehicle/extended.hpp"
#include "vehicle/manifest.hpp"
#include "aero_import.hpp"

#include <algorithm>
#include <cmath>
#include <fstream>
#include <iterator>
#include <filesystem>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>

namespace {
void require(bool b, const char* m) {
    if (!b)
        throw std::runtime_error(m);
}
void near(double a, double b, double tol = 1e-10) {
    require(std::isfinite(a) && std::abs(a - b) <= tol * std::max(1., std::abs(b)), "grade oracle mismatch");
}
vehicle::Config smooth(double grade) {
    vehicle::Config c;
    c.roadGrade = grade;
    c.throttle = 0;
    c.brake = 0;
    c.dragAreaM2 = 0;
    c.rollingCoefficient = 0;
    c.durationS = 2;
    c.stepS = .01;
    return c;
}
void geometry() {
    for (double grade : {0., -.3, -.1, .1, .3}) {
        const vehicle::ConstantGradeRoad r(grade);
        const auto t = r.tangent(), n = r.normal(), p = r.point(20, .5);
        near(t[0] * n[0] + t[2] * n[2], 0);
        near(t[0] * t[0] + t[2] * t[2], 1);
        near(p[2] - .5 * n[2], grade * (p[0] - .5 * n[0]));
        near(r.angleRad(), std::atan(grade));
    }
}
void downhill() {
    auto c = smooth(-.1);
    vehicle::Experiment e(c);
    e.advance(200);
    const auto s = e.snapshot();
    const vehicle::ConstantGradeRoad r(c.roadGrade);
    const double a = -vehicle::standardGravity * r.sinAngle();
    near(s.speedMps, a * c.durationS);
    near(s.positionM, .5 * a * c.durationS * c.durationS);
    near(s.normalForceN, c.massKg * vehicle::standardGravity * r.cosAngle());
    near(s.gravityForceN, -c.massKg * vehicle::standardGravity);
    near(s.kineticEnergyJ + s.potentialEnergyJ, 0, 1e-7);
    near(s.energyResidualJ, 0, 1e-7);
    near(s.workJ, 0);
    near(s.domainReactionN, 0);
}
void uphillStop() {
    auto c = smooth(.1);
    c.initialSpeedMps = 1;
    vehicle::Experiment e(c);
    e.advance(200);
    auto s = e.snapshot();
    const double a = vehicle::standardGravity * vehicle::ConstantGradeRoad(c.roadGrade).sinAngle();
    near(s.speedMps, 0);
    near(s.positionM, .5 / a);
    near(s.domainReactionN, c.massKg * a);
    near(s.energyResidualJ, 0, 1e-7);
    near(s.workJ, 0);
    near(s.dissipatedEnergyJ, 0);
    c.initialSpeedMps = 0;
    vehicle::Experiment held(c);
    held.advance(200);
    near(held.snapshot().positionM, 0);
    near(held.snapshot().domainReactionN, c.massKg * a);
    c = smooth(-.1);
    c.brake = 1;
    vehicle::Experiment brake(c);
    brake.advance(200);
    near(brake.snapshot().speedMps, 0);
    near(brake.snapshot().domainReactionN, 0);
}
void invalid() {
    auto signedZero = vehicle::assumedExtendedDemo(vehicle::Powertrain::Electric);
    signedZero.base.roadGrade = -0.0;
    vehicle::ExtendedExperiment normalized(signedZero);
    require(!std::signbit(normalized.config().base.roadGrade), "extended negative-zero grade not normalized");
    for (double g : {-.30001, .30001, std::numeric_limits<double>::infinity(), std::numeric_limits<double>::quiet_NaN()}) {
        bool rejected = false;
        try {
            vehicle::Experiment e(smooth(g));
        } catch (const std::invalid_argument&) {
            rejected = true;
        }
        require(rejected, "invalid grade accepted");
    }
    for (int i = 0; i < 2; ++i) {
        auto c = vehicle::assumedExtendedDemo(vehicle::Powertrain::Electric);
        c.base.roadGrade = .1;
        if (i == 0)
            c.steerAngleRad = .01;
        else
            c.crossWindMps = 1;
        bool rejected = false;
        try {
            vehicle::ExtendedExperiment e(c);
        } catch (const std::invalid_argument&) {
            rejected = true;
        }
        require(rejected, "unsupported grade combination accepted");
    }
    auto mapped = vehicle::assumedExtendedDemo(vehicle::Powertrain::Electric);
    mapped.base.roadGrade = .1;
    mapped.mappedAero = vehicle::MappedAeroConfig{vehicle::aero::importAeroMap(VEHICLE_PLANAR_MAP), vehicle::aero::LookupPolicy::Exploratory, .15};
    bool mapRejected = false;
    try {
        vehicle::ExtendedExperiment e(mapped);
    } catch (const std::invalid_argument& error) {
        mapRejected = std::string(error.what()).find("roadGrade") != std::string::npos;
    }
    require(mapRejected, "nonzero grade with mappedAero accepted");
    auto lifted = vehicle::assumedExtendedDemo(vehicle::Powertrain::Electric);
    lifted.base.roadGrade = .3;
    lifted.cgHeightM = 2;
    lifted.wheelbaseM = 1;
    lifted.frontStaticLoadFraction = .05;
    bool loadRejected = false;
    try {
        vehicle::ExtendedExperiment e(lifted);
    } catch (const std::runtime_error& error) {
        loadRejected = std::string(error.what()).find("road_contact") != std::string::npos && std::string(error.what()).find("NonPositiveAxleLoad") != std::string::npos;
    }
    require(loadRejected, "nonpositive grade axle load did not fail explicitly");
}
void extended() {
    for (double grade : {-.1, .1}) {
        auto c = vehicle::assumedExtendedDemo(vehicle::Powertrain::Electric);
        c.base = smooth(grade);
        c.base.initialSpeedMps = 10;
        c.base.durationS = .2;
        c.initialTireTemperatureK = c.tireGripOptimalTemperatureK;
        vehicle::ExtendedExperiment e(c);
        const auto initial = e.snapshot();
        near(initial.axles[0].normalForceN, (c.base.massKg + c.payloadKg) * vehicle::standardGravity * vehicle::ConstantGradeRoad(grade).cosAngle() * c.frontStaticLoadFraction);
        e.advance(20);
        const auto s = e.snapshot();
        const vehicle::ConstantGradeRoad road(grade);
        const double mass = c.base.massKg + c.payloadKg;
        near(s.axles[0].normalForceN + s.axles[1].normalForceN, mass * vehicle::standardGravity * road.cosAngle());
        near(s.motion.potentialEnergyJ, mass * vehicle::standardGravity * s.motion.positionM * road.sinAngle());
        near(s.motion.worldXPositionM, road.point(s.motion.positionM, c.cgHeightM)[0]);
        near(s.domainReactionN, s.motion.domainReactionN);
        require(std::abs(s.mechanicalEnergyResidualJ) < .001, "extended grade energy budget");
    }
}
void recording() {
    namespace a = vehicle::app;
    const auto dir = std::filesystem::temp_directory_path() / "vehicle-grade-recording";
    std::filesystem::create_directories(dir);
    for (const std::string model : {"legacy", "extended"})
        for (const std::string grade : {"-.1", ".1"}) {
            const auto request = a::parseOptions({{"--model", model}, {"--road-grade", grade}, {"--duration", ".02"}, {"--initial-speed", "5"}});
            const auto csv = dir / (model + grade + ".csv");
            a::runToCsv(request, csv);
            auto m = a::describe(request, "cli");
            m.replayable = true;
            a::attachCsv(m, csv);
            const auto path = a::manifestPathFor(csv);
            a::writeManifest(m, path);
            require(a::replay(path).passed, "grade frozen replay mismatch");
            const auto original = m;
            for (auto& option : m.options)
                if (option.first == "--road-grade")
                    option.second = ".2";
            a::writeManifest(m, path);
            require(!a::replay(path).passed, "changed grade not detected");
            m = original;
            std::erase_if(m.options, [](const auto& o) { return o.first == "--road-grade"; });
            a::writeManifest(m, path);
            bool rejected = false;
            try {
                (void)a::replay(path);
            } catch (const std::exception&) {
                rejected = true;
            }
            require(rejected, "grade identity without grade accepted");
            std::filesystem::remove(path);
            std::filesystem::remove(csv);
        }
    auto flat = a::describe(a::parseOptions({{"--road-grade", "0"}}), "cli");
    require(flat.modelVersion == "assumed-1d-v0.1", "explicit flat changed identity");
    for (const auto& o : flat.options)
        require(o.first != "--road-grade", "zero grade should preserve old frozen options");
    bool duplicate = false;
    try {
        (void)a::parseOptions({{"--road-grade", ".1"}, {"--road-grade", ".1"}});
    } catch (const std::invalid_argument&) {
        duplicate = true;
    }
    require(duplicate, "duplicate grade accepted");
}

} // namespace
int main(int argc, char** argv) {
    try {
        require(argc == 2, "choose grade check");
        const std::string name = argv[1];
        if (name == "geometry")
            geometry();
        else if (name == "downhill")
            downhill();
        else if (name == "uphill_stop")
            uphillStop();
        else if (name == "invalid")
            invalid();
        else if (name == "extended")
            extended();
        else if (name == "recording")
            recording();
        else
            throw std::runtime_error("unknown check");
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
