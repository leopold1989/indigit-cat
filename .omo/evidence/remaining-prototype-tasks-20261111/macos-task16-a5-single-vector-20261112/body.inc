#include "hybrid.inc"
#include "heave-attitude.inc"
#include "pitch-perturbation.inc"
#include "combined.inc"
#include "heave.inc"
#include "heave-var.inc"
#include "mixed.inc"
#include "camber.inc"
// Test-only assumed EV excitations. Preserve the production controller and
// capability boundaries. No physical validation follows from this fixture.
void bodyExcitation(app::PrototypeSessionDefinition& cfg, p::PowertrainDefinition& power, unsigned mode) {
    if (mode >= 461 && mode <= 490) {
        bodyExcitation(cfg, power, mode < 477 ? 289 : 311);
        hybridExcitation(cfg, power, mode);
        return;
    }
    if (mode >= 431 && mode <= 454) {
        bodyExcitation(cfg, power, mode % 2 ? 311 : 315);
        heaveAttitude(cfg, power, mode);
        return;
    }
    if (mode >= 491) {
        bodyExcitation(cfg, power, 417);
        pitchPerturbation(cfg, mode);
        return;
    }
    if (mode >= 401) {
        bodyExcitation(cfg, power, 289);
        combinedExcitation(cfg, power, mode);
        return;
    }
    if (mode >= 311) {
        bodyExcitation(cfg, power, 233);
        if (mode >= 331)
            heaveVariant(cfg, power, mode);
        else
            heaveExcitation(cfg, power, mode);
        return;
    }
    if (mode >= 287) {
        bodyExcitation(cfg, power, mode < 299 ? 275 : 209);
        mixedExcitation(cfg, power, mode);
        return;
    }
    if (mode >= 273) {
        bodyExcitation(cfg, power, 233);
        camberExcitation(cfg, power, mode);
        return;
    }
    auto& program = *cfg.mechanical.program;
    const unsigned i = mode - 201;
    const bool smooth = mode >= 225;
    const bool rear = !smooth && i >= 12;
    const unsigned corner = rear ? 3u : 1u;
    const double delta = std::array{.064,.069,.074,.079,.084,.089,.094,.099,.104,.109,.114,.119}[i%12];
    const double sign = i%2 ? 1. : -1.;
    const double speed = smooth ? (mode >= 233 ? 9.2 : 6.2) : 2.6;
    auto linear = [](f::TimeFunction& fn, double offset, double slope) {
        fn.segments = {{0.,1.,{offset,slope,0.},{offset+slope,slope,0.}}};
    };
    auto grade = [&](unsigned wheel, double first, double final, double duration) {
        auto& fn = program.wheels[wheel].roadHeightM;
        const f::TimeJet end{final,0.,0.};
        fn.segments = {{0.,duration,{0.,first,0.},end},{duration,1.,end,end}};
        const auto prefix = "wheels["+std::to_string(wheel)+"].roadHeightM.segments[1].";
        for (const auto& [field, unit] : {std::pair{"startS","s"},{"endS","s"},{"left.value","m"},
                 {"left.first","m/s"},{"left.second","m/s^2"},{"right.value","m"},{"right.first","m/s"},{"right.second","m/s^2"}})
            program.quantitySources[prefix+field] = source(unit,{"W"});
    };
    cfg.initial.v[0].value = speed;
    cfg.initial.v[1].value = smooth ? .22*sign : -.016;
    cfg.initial.v[2].value = smooth ? .32*sign : -.02;
    cfg.initial.v[3].value = smooth ? .16 : .025;
    cfg.initial.v[4].value = smooth ? .18*sign : -.03;
    cfg.initial.v[5].value = smooth ? -.20*sign : .015;
    cfg.battery->capacityC = smooth ? 48. : 22.;
    cfg.thermal->heatCapacityJPerK = 32.;
    cfg.thermal->heatTransferCoefficientWPerK = 500.;
    power.requestedTorqueNm = {{0.,1.},{smooth ? 11. : 2.,smooth ? 25. : 5.}};
    power.referenceSpeedRadS = 2 * speed / .32;
    power.speedGainNmPerRadS = 0.;
    for (unsigned j=0;j<4;++j) {
        auto& wheel = program.wheels[j];
        const double road = !smooth && j==corner ? speed - .50 - delta : 0.;
        const double slope = !smooth && j==corner ? 4.9 - road : 0.;
        linear(wheel.roadTangentVelocityWorldMps[0],road,slope);
        cfg.initial.v[10+j].value = (speed-road)/.32 + (!smooth && j==corner ? .49 : .07);
        cfg.initial.v[6+j].value = smooth ? std::array{-.22,.24,-.25,.26}[j]*sign : (j==corner ? -.10 : .04);
        if (!smooth && j==corner) {
            w::bindCoefficient(*cfg.mechanical.contact->wheels[j],"PKX1",.33);
            w::bindCoefficient(*cfg.mechanical.contact->wheels[j],"PKY1",-.30);
            cfg.mechanical.wheels[j].radialDamperNspm.value = 145.;
        }
        if (smooth) {
            const double polarity = mode >= 233 ? (j%2 ? 1. : -1.) : (j<2 ? 1. : -1.);
            const double shape = std::array{.0028,.0042,.0056,.0064}[i%4];
            grade(j,polarity*(.060+.018*(i%4)),polarity*shape,.065);
        } else {
            linear(wheel.roadHeightM,0.,std::array{.017,-.023,.025,-.020}[j]);
        }
        wheel.brakeMagnitudeNm.constant = !smooth && j==corner ? 0. : 3.;
        if (j<2) {
            const auto steer = j==0 ? .025 : -.012;
            linear(wheel.steerRad,steer,j==0 ? .042 : .036);
            wheel.driveTorqueNm.amplitude = smooth ? (j==0 ? 90. : 125.) : (j==corner ? 8. : 28.);
            wheel.driveTorqueNm.durationS = .078;
        }
    }
    program.aero.forceB[0].constant = smooth ? -1350. : -450.;
    program.aero.forceB[1].constant = smooth ? 2700.*sign : -120.;
    program.aero.forceB[2].constant = smooth ? -2550. : -280.;
    program.aero.momentAtPointBNm[2].constant = smooth ? sign*2200. : -65.;
    if (smooth) {
        program.aero.momentAtPointBNm[0].constant = sign*1450.;
        program.aero.momentAtPointBNm[1].constant = sign*1350.;
    }
}
