#include "body.inc"
#include "corner.inc"
#include "signal-extension.inc"
#include "low-stiffness.inc"
#include "asymmetric.inc"
#include "driven.inc"
// Assumed engineering inputs for signal resolution, never measured EV parameters.
void priorityExcitation(app::PrototypeSessionDefinition& cfg, p::PowertrainDefinition& power,
                        unsigned mode) {
    auto& program = *cfg.mechanical.program;
    if (mode >= 201) {
        priorityExcitation(cfg, power, 69);
        bodyExcitation(cfg, power, mode);
        return;
    }
    if (mode >= 81) {
        priorityExcitation(cfg, power, 69);
        cornerExcitation(cfg, power, mode);
        return;
    }
    if (mode >= 67) {
        priorityExcitation(cfg, power, 31);
        signalExtension(cfg, power, mode);
        return;
    }
    if (mode >= 59) {
        priorityExcitation(cfg, power, 31);
        lowStiffnessExtension(cfg, power, mode);
        return;
    }
    if (mode >= 47) {
        priorityExcitation(cfg, power, 31);
        asymmetricExtension(cfg, power, mode);
        return;
    }
    if (mode >= 33) {
        drivenExcitation(cfg, power, mode);
        return;
    }
    const bool slow = mode == 23 || mode == 26 || mode == 30;
    const bool vertical = mode == 22 || mode == 25 || mode == 28 || mode == 31;
    const bool longRun = mode >= 29;
    const double speed = slow ? 1.35 : 6.2;
    auto setPulse = [&](f::TimeFunction& fn, const std::string& name, Site site,
                        const char* unit, double amplitude, double duration) {
        for (const auto& key : {"constant", "segments[0].startS", "segments[0].endS",
                               "segments[0].left.value", "segments[0].left.first",
                               "segments[0].left.second", "segments[0].right.value",
                               "segments[0].right.first", "segments[0].right.second"}) {
            program.quantitySources.erase(name + "." + key);
        }
        fn = {};
        fn.kind = f::FunctionKind::SinePowerPulse;
        fn.amplitude = amplitude;
        fn.startS = 0.;
        fn.durationS = duration;
        fn.power = 2;
        program.quantitySources[name + ".amplitude"] = source(unit, site);
        program.quantitySources[name + ".startS"] = source("s", site);
        program.quantitySources[name + ".durationS"] = source("s", site);
        program.quantitySources[name + ".power"] = source("1", site);
    };
    auto changeLinear = [](f::TimeFunction& fn, double offset, double slope) {
        fn.segments = {{0., 1., {offset, slope, 0.}, {offset + slope, slope, 0.}}};
    };
    cfg.initial.v[0].value = speed;
    cfg.initial.v[1].value = slow ? -.12 : .30;
    cfg.initial.v[2].value = slow ? -.21 : .48;
    cfg.initial.v[3].value = vertical ? .25 : -.13;
    cfg.initial.v[4].value = vertical ? .33 : -.2;
    cfg.initial.v[5].value = vertical ? -.34 : .29;
    cfg.thermal->heatCapacityJPerK = 24.;
    cfg.thermal->heatTransferCoefficientWPerK = 650.;
    cfg.battery->capacityC = 20.;
    cfg.battery->openCircuitVoltageV.y = {105., 135.};
    power.referenceSpeedRadS = 2 * speed / .32;
    power.speedGainNmPerRadS = mode == 24 || mode == 28 || mode == 32 ? -1.5 : .5;
    power.requestedTorqueNm = {{0.,1.},{14.,38.}};
    power.transmission.forwardEfficiency = mode == 27 ? .71 : .83;
    const double duration = longRun ? .045 : mode == 27 ? .018 : .024;
    for (unsigned i = 0; i < 4; ++i) {
        const std::string prefix = "wheels[" + std::to_string(i) + "].";
        auto& wheel = program.wheels[i];
        cfg.initial.v[6 + i].value = (vertical ? .22 : .10) * (i % 2 == 0 ? -1. : 1.);
        cfg.initial.v[10 + i].value = speed / .32 + (slow ? 1. : 2.) * std::array{.15, -.25, .6, -.55}[i];
        cfg.mechanical.wheels[i].radialDamperNspm.value = 120. + 25. * i;
        const double grade = (vertical ? .006 : .0025) * std::array{1., -.53, -.84, .66}[i];
        if (mode == 25 || mode == 28 || mode == 31) {
            changeLinear(wheel.roadHeightM, 0., 3.8 * grade);
        } else {
            setPulse(wheel.roadHeightM, prefix + "roadHeightM", {"W"}, "m", grade, duration);
        }
        const double surfaceSpeed = (slow ? .23 : .65) * std::array{1., -.68, .61, -.48}[i];
        if (mode == 24 || mode == 27 || mode == 32) {
            setPulse(wheel.roadTangentVelocityWorldMps[0], prefix + "roadTangentVelocityWorldMps[0]",
                     {"W"}, "m/s", surfaceSpeed, duration);
        } else {
            changeLinear(wheel.roadTangentVelocityWorldMps[0], surfaceSpeed, slow ? .8 : -.6);
        }
        wheel.brakeMagnitudeNm.constant = (slow ? 6. : 14.) + 2. * i;
        if (i < 2) {
            changeLinear(wheel.steerRad, std::array{-.105, -.128}[i], std::array{.22, .19}[i]);
            wheel.driveTorqueNm.amplitude = (slow ? 58. : 375.) * std::array{1., .68}[i];
            wheel.driveTorqueNm.durationS = duration;
        }
    }
    for (unsigned j = 0; j < 3; ++j) {
        const auto force = std::array{-1200., 2400., -2100.}[j];
        const auto moment = std::array{900., -750., 1150.}[j];
        if (mode == 21 || mode == 24 || mode == 27 || mode == 29 || mode == 32) {
            setPulse(program.aero.forceB[j], "aero.forceB[" + std::to_string(j) + "]", {"B", "S"},
                     "N", force, duration);
            setPulse(program.aero.momentAtPointBNm[j], "aero.momentAtPointBNm[" + std::to_string(j) + "]", {"B", "S"},
                     "N*m", moment, duration);
        } else {
            program.aero.forceB[j].constant = force;
            program.aero.momentAtPointBNm[j].constant = moment;
        }
    }
}
