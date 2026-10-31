#include "vehicle/studio_assembly.hpp"
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>

using namespace vehicle::studio;
namespace {
void require(bool ok, const char* message) {
    if (!ok)
        throw std::runtime_error(message);
}
double norm(Vec v) {
    return std::sqrt(dot(v, v));
}
std::ofstream output(const std::filesystem::path& path) {
    std::ofstream out(path);
    out.exceptions(std::ios::failbit | std::ios::badbit);
    out << std::setprecision(17);
    return out;
}
template <class F>
void rejects(std::ofstream& log, const char* name, F call) {
    bool rejected = false;
    try {
        call();
    } catch (const std::invalid_argument& e) {
        rejected = true;
        log << name << ",rejected," << e.what() << '\n';
    }
    require(rejected, name);
}
} // namespace
int main(int argc, char** argv) {
    try {
        const std::filesystem::path root = argc > 1 ? argv[1] : "studio-assembly-qa";
        std::filesystem::create_directories(root / "happy");
        std::filesystem::create_directories(root / "failure");
        auto trajectory = output(root / "happy/trajectory.csv");
        trajectory << "mode,crankDegrees,cylinder,crankX,crankY,crankZ,wristX,wristY,wristZ,rodErrorM,intakeLiftM,exhaustLiftM,stroke\n";
        double maxRodError = 0, minValveGap = 1, minJournalGap = 1;
        std::size_t poses = 0;
        for (int mode = 0; mode < 4; ++mode) {
            AssemblyRequest request;
            request.mode = static_cast<EngineMode>(mode);
            for (int quarter = 0; quarter <= 2880; ++quarter) {
                request.crankRadians = quarter * pi / 720;
                const auto assembly = makeStudioAssembly(request);
                require(assembly.cylinders.has_value() && assembly.valves.size() == 16, "missing actual mechanism geometry");
                for (const auto& bound : assemblyClearances(assembly))
                    require(bound.lowerBoundM >= .001, "defined diagnostic non-contact clearance failed");
                for (int i = 0; i < 4; ++i) {
                    const auto p = assembly.cylinders->at(i);
                    const auto v = p.wristPin - p.crankPin;
                    const double error = std::abs(norm(v) - .16);
                    maxRodError = std::max(maxRodError, error);
                    require(error < 1e-12, "connecting rod failed closure");
                    require(std::abs(p.crankPin.x - cylinderX[i]) < 1e-12 && std::abs(p.wristPin.y) < 1e-12,
                            "joint left cylinder plane/slider axis");
                    require(std::abs(norm(p.crankPin - Vec{cylinderX[i], 0, .45}) - .045) < 1e-12, "crank circle failed");
                    const double relative = std::fmod(quarter / 4. - std::array<double, 4>{0, 540, 180, 360}[i] + 720, 720);
                    const auto expectedStroke = static_cast<Stroke>(static_cast<int>(relative / 180));
                    // At exact sector boundaries floating reduction can land one ULP to
                    // either side; probe the right-hand limit separately below.
                    if (std::fmod(relative, 180) > .01)
                        require(p.stroke == expectedStroke, "stroke/firing order failed");
                    const auto cue = teachingCue(p);
                    require(cue.intake == (p.intakeLift > 0) && cue.exhaust == (p.exhaustLift > 0), "cue not synchronized");
                    require(!(p.intakeLift > 0 && p.exhaustLift > 0), "unexpected teaching valve overlap");
                    for (const auto& valve : assembly.valves) {
                        if (valve.cylinder != i)
                            continue;
                        const double gap = valve.seat.z - (p.wristPin.z + .036);
                        minValveGap = std::min(minValveGap, gap);
                        require(gap >= .001, "valve penetrated piston crown");
                    }
                    for (const auto& journal : assembly.journals) {
                        const double gap = std::max({journal.a.x - p.crankPin.x, p.crankPin.x - journal.b.x, 0.}) - .012;
                        minJournalGap = std::min(minJournalGap, gap);
                        require(gap >= .001, "main shaft penetrated rod sweep");
                    }
                    trajectory << mode << ',' << quarter / 4. << ',' << i + 1 << ',' << p.crankPin.x << ',' << p.crankPin.y << ',' << p.crankPin.z
                               << ',' << p.wristPin.x << ',' << p.wristPin.y << ',' << p.wristPin.z << ',' << error << ',' << p.intakeLift << ',' << p.exhaustLift << ',' << strokeName(p.stroke) << '\n';
                    ++poses;
                }
            }
        }
        // Explicit keyframes, right-hand stroke events, and 720-degree closure.
        for (int degree : {0, 180, 360, 540, 720}) {
            const auto a = makeStudioAssembly({.crankRadians = degree * pi / 180});
            for (int i = 0; i < 4; ++i) {
                const auto p = a.cylinders->at(i), q = cylinderPose(i, (degree + 720) * pi / 180);
                require(norm(p.wristPin - q.wristPin) < 1e-12 && norm(p.crankPin - q.crankPin) < 1e-12, "720-degree keyframe failed closure");
            }
        }
        constexpr int order[]{0, 2, 3, 1};
        for (int event = 0; event < 4; ++event)
            require(cylinderPose(order[event], event * pi + 1e-6).stroke == Stroke::Power, "firing event failed");
        for (int rpm : {5, 15, 30}) {
            require(std::abs(advanceTeaching(0, 120. / rpm, rpm)) < 1e-12, "teaching clock lost 720 degree cycle");
            require(advanceTeaching(630, 0, rpm, true) == 0, "teaching step failed");
        }
        auto hoodLog = output(root / "happy/hood.csv");
        hoodLog << "hoodDegrees,maxRigidErrorM,hingeErrorM\n";
        const Vec hinge{1.02, 0, top(1.02, 0).z};
        double maxHoodError = 0;
        for (int quarter = 0; quarter <= 260; ++quarter) {
            const double degree = quarter / 4.;
            const auto transform = hoodTransform(degree);
            double maxError = 0;
            for (int x = 0; x <= 32; ++x)
                for (int y = 0; y <= 24; ++y) {
                    auto p = top(1.02 + 1.24 * x / 32., -.76 + 1.52 * y / 24.);
                    for (double depth : {0., -.012}) {
                        p.z += depth;
                        const double a = degree * pi / 180;
                        const auto delta = p - hinge;
                        const Vec expected = hinge + Vec{std::cos(a) * delta.x - std::sin(a) * delta.z, delta.y, std::sin(a) * delta.x + std::cos(a) * delta.z};
                        const auto moved = transform.apply(p);
                        require(norm(moved - expected) < 1e-12, "shared hood transform disagrees with independent rotation");
                        maxError = std::max(maxError, std::abs(norm(moved - hinge) - norm(p - hinge)));
                    }
                }
            const auto hingeError = norm(transform.apply(hinge) - hinge);
            require(hingeError < 1e-12 && maxError < 1e-12, "hood rigidity/hinge failed");
            maxHoodError = std::max(maxHoodError, maxError);
            hoodLog << degree << ',' << maxError << ',' << hingeError << '\n';
        }
        AssemblyRequest transformed;
        transformed.engineToBody = {{3, 2, 1}, {std::sqrt(.5), 0, 0, std::sqrt(.5)}};
        const auto shifted = makeStudioAssembly(transformed);
        require(norm(shifted.cylinders->at(0).crankPin - Vec{3, 3.5, 1.495}) < 1e-12, "engine-to-body rigid transform failed");
        AssemblyRequest engineering;
        engineering.kind = AssemblyKind::Engineering;
        requireEngineeringAssembly(makeStudioAssembly(engineering));
        const auto engineeringManifest = studioAssemblyManifest(makeStudioAssembly(engineering));
        const auto teachingManifest = studioAssemblyManifest(makeStudioAssembly());
        require(engineeringManifest != teachingManifest, "engineering/teaching identities collided");
        auto rejection = output(root / "failure/rejections.csv");
        rejection << "scenario,result,diagnostic\n";
        for (double length : {0., -.16, .045, std::numeric_limits<double>::quiet_NaN()})
            rejects(rejection, "invalid-rod-length", [&] { AssemblyRequest r; r.dimensions.rodLengthM=length; makeStudioAssembly(r); });
        rejects(rejection, "invalid-crank-radius", [] { AssemblyRequest r; r.dimensions.crankRadiusM=-.045; makeStudioAssembly(r); });
        rejects(rejection, "non-rigid-transform", [] { AssemblyRequest r; r.engineToBody.rotation={2,0,0,0}; makeStudioAssembly(r); });
        rejects(rejection, "non-finite-transform", [] { AssemblyRequest r; r.engineToBody.translation.x=std::numeric_limits<double>::infinity(); makeStudioAssembly(r); });
        rejects(rejection, "non-finite-phase", [] { AssemblyRequest r; r.crankRadians=std::numeric_limits<double>::quiet_NaN(); makeStudioAssembly(r); });
        rejects(rejection, "invalid-mode", [] { AssemblyRequest r; r.mode=static_cast<EngineMode>(4); makeStudioAssembly(r); });
        rejects(rejection, "hood-out-of-domain", [] { hoodTransform(65.01); });
        rejects(rejection, "engineering-open-hood", [&] { auto r=engineering; r.hoodDegrees=.25; makeStudioAssembly(r); });
        for (int mode : {1, 2, 3})
            rejects(rejection, "engineering-teaching-mode", [&] { auto r=engineering; r.mode=static_cast<EngineMode>(mode); makeStudioAssembly(r); });
        for (int rpm : {5, 15, 30})
            rejects(rejection, "teaching-clock-to-engineering-admission", [&] { AssemblyRequest r; r.crankRadians=advanceTeaching(0,1,rpm)*pi/180; requireEngineeringAssembly(makeStudioAssembly(r)); });
        rejects(rejection, "invalid-teaching-speed", [] { advanceTeaching(0, 1, 1000); });
        AssemblyRequest missing;
        missing.mechanismGeometryAvailable = false;
        const auto unavailable = makeStudioAssembly(missing);
        require(!unavailable.cylinders && unavailable.accessories.empty() && unavailable.journals.empty() && unavailable.valves.empty() && assemblyClearances(unavailable).empty(), "missing geometry manufactured fake solids");
        rejects(rejection, "missing-engineering-geometry", [&] { auto r=missing; r.kind=AssemblyKind::Engineering; requireEngineeringAssembly(makeStudioAssembly(r)); });
        // A valid linkage can still violate packaging. A longer rod must expose
        // a negative bound rather than inheriting the default assembly's PASS.
        AssemblyRequest colliding;
        colliding.dimensions.rodLengthM = .20;
        require(assemblyClearances(makeStudioAssembly(colliding)).front().lowerBoundM < 0, "long-rod collision hidden");
        rejects(rejection, "long-rod-engineering-admission", [&] { auto r=colliding; r.kind=AssemblyKind::Engineering; requireEngineeringAssembly(makeStudioAssembly(r)); });
        output(root / "failure/long-rod.manifest.json") << studioAssemblyManifest(makeStudioAssembly(colliding));
        output(root / "failure/missing.manifest.json") << studioAssemblyManifest(unavailable);
        output(root / "happy/engineering.manifest.json") << engineeringManifest;
        output(root / "happy/teaching.manifest.json") << teachingManifest;
        output(root / "happy/receipt.json") << "{\"passed\":true,\"phaseStepDegrees\":0.25,\"modes\":4,\"poses\":" << poses
                                            << ",\"maxRodErrorM\":" << maxRodError << ",\"minSampledValveGapM\":" << minValveGap
                                            << ",\"minCertifiedJournalGapM\":" << minJournalGap << ",\"maxHoodRigidErrorM\":" << maxHoodError
                                            << ",\"engine720SolidCollision\":\"UNKNOWN\",\"hoodPowerPackaging\":\"UNKNOWN\",\"solverReady\":false}";
        output(root / "failure/receipt.json") << "{\"passed\":true,\"rejectionsVerified\":true,\"missingGeometryNoFakeSolids\":true,\"longRodCollisionExposed\":true,\"solverReady\":false}";
        std::cout << "assembly: " << poses << " poses, four modes, closed linkage, valve/journal clearances, hood domain, identity/admission negatives passed; full solid/hood collision UNKNOWN\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
