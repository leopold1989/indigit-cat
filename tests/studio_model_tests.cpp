#include "vehicle/studio_model.hpp"
#include "vehicle/studio_assembly.hpp"
#include "vehicle/studio_geometry.hpp"
#include <iostream>
#include <limits>
#include <string>

using namespace vehicle::studio;
void require(bool ok, const char* message) {
    if (!ok)
        throw std::runtime_error(message);
}
int main() {
    try {
        require(std::string(engineeringBodyId) != bodyId, "engineering repair reused display identity");
        require(studioGeometry().components.size() == 5, "shared geometry component coverage missing");
        require(std::string(engineId) == "original-i4-turbo-teaching-v2", "REQ-057 enriched teaching identity missing");
        for (int rpm : {5, 15, 30}) {
            require(std::abs(advanceTeaching(30, .1, rpm) - (30 + rpm * .6)) < 1e-12, "teaching RPM conversion incorrect");
            require(advanceTeaching(30, 0, rpm) == 30, "paused teaching phase drifted");
        }
        require(std::abs(advanceTeaching(719, .1, 30) - 17) < 1e-12, "teaching cycle failed to wrap");
        require(advanceTeaching(630, 0, 15, true) == 0, "90 degree single step failed to wrap");
        require(advanceTeaching(30, 0, 5, true) == 120, "single step depends on speed");
        require(advanceTeaching(30, 24, 5) == 30, "whole teaching cycle failed to return to phase");
        const auto intakeCue = teachingCue(cylinderPose(0, 2.5 * pi));
        require(intakeCue.intake && !intakeCue.exhaust && !intakeCue.ignition && intakeCue.travel == .5,
                "mid-intake marker does not follow the four-stroke cycle");
        require(teachingCue(cylinderPose(0, 0)).ignition && !teachingCue(cylinderPose(0, pi / 6)).ignition,
                "assumed 30 degree ignition window changed");
        for (int degree = 0; degree < 720; ++degree) {
            const auto pose = cylinderPose(0, degree * pi / 180);
            const auto cue = teachingCue(pose);
            require(cue.intake == (pose.intakeLift > 0) && cue.exhaust == (pose.exhaustLift > 0), "flow cue disagrees with valve event");
            require(cue.ignition == (pose.stroke == Stroke::Power && pose.cyclePhase < pi / 6), "ignition cue left assumed teaching window");
            require(cue.travel >= 0 && cue.travel <= 1, "cue travel out of bounds");
            require(teachingCue(cylinderPose(0, degree * pi / 180)).travel == cue.travel, "cue seek is not deterministic");
        }
        bool invalidClockRefused = false;
        try {
            advanceTeaching(30, .1, 12);
        } catch (const std::invalid_argument&) {
            invalidClockRefused = true;
        }
        require(invalidClockRefused, "unsupported teaching speed silently accepted");
        for (double elapsed : {-1., std::numeric_limits<double>::infinity(), std::numeric_limits<double>::quiet_NaN()}) {
            bool refused = false;
            try {
                advanceTeaching(30, elapsed, 15);
            } catch (const std::invalid_argument&) {
                refused = true;
            }
            require(refused, "invalid teaching elapsed time silently accepted");
        }
        // Link length is independently recovered from the returned joint positions.
        for (int degree = 0; degree <= 1440; ++degree)
            for (int i = 0; i < 4; ++i) {
                const auto p = cylinderPose(i, degree * pi / 180);
                const auto rod = p.wristPin - p.crankPin;
                require(std::abs(std::sqrt(dot(rod, rod)) - rodLength) < 1e-12, "connecting rod changed length");
                require(std::abs(p.crankPin.y * p.crankPin.y + std::pow(p.crankPin.z - crankZ, 2) - crankRadius * crankRadius) < 1e-12, "crank pin left circle");
                require(p.intakeLift >= 0 && p.intakeLift <= .009 && p.exhaustLift >= 0 && p.exhaustLift <= .009, "valve left assumed travel");
                require(!(p.intakeLift > 0 && p.exhaustLift > 0), "zero-overlap teaching valves overlap");
            }
        require(std::abs(cylinderPose(0, 0).wristPin.z - (crankZ + rodLength + crankRadius)) < 1e-12, "TDC incorrect");
        require(std::abs(cylinderPose(0, pi).wristPin.z - (crankZ + rodLength - crankRadius)) < 1e-12, "BDC incorrect");
        constexpr int order[]{0, 2, 3, 1};
        for (int i = 0; i < 4; ++i) {
            const auto p = cylinderPose(order[i], i * pi + .01);
            require(p.stroke == Stroke::Power && p.cyclePhase < .02, "firing order incorrect");
        }
        require(cylinderPose(0, 1.5 * pi).exhaustLift > .00899, "exhaust valve not open during exhaust");
        require(cylinderPose(0, 2.5 * pi).intakeLift > .00899, "intake valve not open during intake");
        require(std::abs(cylinderPose(0, 1).camAngle - .5) < 1e-12, "cam speed ratio incorrect");
        require(cylinderPose(0, 4 * pi + 1).wristPin.z == cylinderPose(0, 1).wristPin.z, "720 degree seek not deterministic");
        bool refused = false;
        try {
            cylinderPose(0, std::numeric_limits<double>::quiet_NaN());
        } catch (const std::invalid_argument&) {
            refused = true;
        }
        require(refused, "invalid phase silently became valid");
        // Curve station slopes/second derivatives are checked from sampled geometry.
        for (std::size_t i = 1; i + 1 < roofStations.size(); ++i) {
            const auto s = roofStations[i];
            const double e = 1e-5;
            require(std::abs(centerHeight(s.x) - s.z) < 1e-12, "roof station moved");
            const double left = (centerHeight(s.x) - centerHeight(s.x - e)) / e, right = (centerHeight(s.x + e) - centerHeight(s.x)) / e;
            require(std::abs(left - s.slope) < 1e-6 && std::abs(right - s.slope) < 1e-6, "roof tangent discontinuity");
            const double l2 = (centerHeight(s.x) - 2 * centerHeight(s.x - e) + centerHeight(s.x - 2 * e)) / (e * e);
            const double r2 = (centerHeight(s.x + 2 * e) - 2 * centerHeight(s.x + e) + centerHeight(s.x)) / (e * e);
            require(std::abs(l2 - r2) < .02, "roof curvature discontinuity");
        }
        for (int i = 0; i <= 470; ++i) {
            const double x = -2.35 + i * .01;
            require(width(x) > .7 && shoulder(x) > arch(x), "body side collapsed");
            for (int j = 0; j <= 40; ++j) {
                const auto p = top(x, -1 + j * .05);
                require(std::isfinite(p.z) && p.z < 1.6 && p.z > .65, "invalid body surface");
            }
        }
        // The rendered hood must stay tangent-continuous where its crown meets
        // the minimum height, not just at the auxiliary Hermite stations.
        double low = 1.7, high = 1.9;
        for (int i = 0; i < 50; ++i) {
            const double mid = (low + high) / 2;
            if (centerHeight(mid) - shoulder(mid) > .02)
                low = mid;
            else
                high = mid;
        }
        const double x = (low + high) / 2, e = 1e-5;
        const double left = (top(x, 0).z - top(x - e, 0).z) / e;
        const double right = (top(x + e, 0).z - top(x, 0).z) / e;
        require(std::abs(left - right) < 1e-4, "rendered hood crown has a tangent crease");
        require(cabinFloorCenter.x + cabinFloorHalf.x < transmissionCenter.x - transmissionHalf.x,
                "cabin floor intersects transmission envelope");
        require(dashboardCenter.x + dashboardHalf.x < firewallX - .015 &&
                    firewallX + .015 < engineBlockCenter.x - engineBlockHalf.x,
                "dashboard or engine intersects firewall");
        require(transmissionHalf.y < .18 && transmissionCenter.z + transmissionHalf.z < .68,
                "transmission does not clear firewall opening");
        const auto hinge = top(1.02, 0);
        const auto h = openedHood(hinge, 65);
        require(std::sqrt(dot(h - hinge, h - hinge)) < 1e-12, "hood hinge moved");
        const auto tip = top(2.26, 0), opened = openedHood(tip, 65);
        require(opened.z > tip.z + .9, "hood failed to open");
        require(std::abs(dot(opened - hinge, opened - hinge) - dot(tip - hinge, tip - hinge)) < 1e-12, "hood opening deformed geometry");
        require(std::string(bodyId).find("display") != std::string::npos && std::string(engineId).find("teaching") != std::string::npos, "asset identity ambiguous");
        std::cout << "studio geometry: C2 auxiliary profile, smooth hood crown, cabin clearance, hinge rigidity; I4: rod length, crank circle, 720-cycle, valves; teaching: RPM, step, wrap, deterministic cues, invalid input passed\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
