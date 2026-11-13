// Second family: asymmetric compliant suspension and stronger independently
// sourced rear shaft/body/road excitations in the admitted assumed domain.
void drivenExcitation(app::PrototypeSessionDefinition& cfg, p::PowertrainDefinition& power,
                      unsigned mode) {
    auto& prog = *cfg.mechanical.program;
    const bool longer = mode >= 40;
    const unsigned group = (mode - 33) % 7;
    const bool soft = group == 0 || group == 1 || group == 3 || group == 5;
    const bool highSpeed = group == 2 || group == 5;
    const bool lower = group == 3;
    const double speed = highSpeed ? 15. : lower ? 4. : 7.6;
    const double width = longer ? .040 : .0185;
    auto pulse = [&](f::TimeFunction& fn, const std::string& key, const char* unit, Site site,
                     double amplitude, double duration, unsigned n) {
        for (const auto* k : {"constant", "amplitude", "startS", "durationS", "power",
                              "segments[0].startS", "segments[0].endS", "segments[0].left.value",
                              "segments[0].left.first", "segments[0].left.second", "segments[0].right.value",
                              "segments[0].right.first", "segments[0].right.second"})
            prog.quantitySources.erase(key + "." + k);
        fn = {};
        fn.kind = f::FunctionKind::SinePowerPulse;
        fn.amplitude = amplitude;
        fn.startS = 0.;
        fn.durationS = duration;
        fn.power = n;
        prog.quantitySources[key + ".amplitude"] = source(unit, site);
        prog.quantitySources[key + ".startS"] = source("s", site);
        prog.quantitySources[key + ".durationS"] = source("s", site);
        prog.quantitySources[key + ".power"] = source("1", site);
    };
    cfg.initial.v[0].value = speed;
    cfg.initial.v[1].value = group % 2 ? -.42 : .37;
    cfg.initial.v[2].value = group % 2 ? -.64 : .62;
    cfg.initial.v[3].value = -.08;
    cfg.initial.v[4].value = -.32;
    cfg.initial.v[5].value = .35;
    cfg.battery->capacityC = 35.;
    cfg.battery->openCircuitVoltageV.y = {100., 135.};
    cfg.thermal->heatCapacityJPerK = 30.;
    cfg.thermal->heatTransferCoefficientWPerK = 600.;
    power.referenceSpeedRadS = 2 * speed / .32;
    power.speedGainNmPerRadS = group == 3 ? 1.1 : group == 6 ? -2. : -.9;
    power.transmission.forwardEfficiency = group == 1 || group == 6 ? .62 : .76;
    power.requestedTorqueNm = {{0.,longer ? .035 : .018,1.},{group == 3 ? 4. : 7.,33.,33.}};
    power.sourceLossMultiplier = group == 0 || group == 2 ? 1.85 : 1.35;
    for (unsigned i = 0; i < 4; ++i) {
        auto& wheel = prog.wheels[i];
        const auto k = "wheels[" + std::to_string(i) + "].";
        auto& defs = cfg.mechanical.wheels[i];
        if (soft) {
            defs.springRateNpm.value = std::array{28000.,30000.,25000.,26500.}[i];
            defs.radialRateNpm.value = std::array{142000.,157000.,147000.,131000.}[i];
            defs.damperNspm.value = std::array{850.,930.,790.,880.}[i];
        }
        defs.radialDamperNspm.value = 140. + 32. * i;
        cfg.initial.v[6 + i].value = std::array{-.29,.34,.26,-.28}[i];
        cfg.initial.v[10 + i].value = speed / .32 + std::array{.25,.9,-1.2,1.4}[i] * (lower ? .7 : 1.4);
        wheel.brakeMagnitudeNm.constant = std::array{35.,72.,25.,49.}[i] * (lower ? .5 : 1.);
        if (i < 2) {
            const double start = group % 2 ? -.13 : .115;
            const double slope = group % 2 ? .19 : -.19;
            wheel.steerRad.segments = {{0.,1.,{start,slope,0.},{start+slope,slope,0.}}};
            wheel.driveTorqueNm.amplitude = (lower ? 90. : 350.) * std::array{1.,.66}[i];
            wheel.driveTorqueNm.durationS = width;
        }
        const double road = width * .060 * std::array{1.,-.72,-.48,.83}[i];
        pulse(wheel.roadHeightM, k+"roadHeightM", "m", {"W"}, road, width, 2);
        pulse(wheel.roadTangentVelocityWorldMps[0], k+"roadTangentVelocityWorldMps[0]", "m/s", {"W"},
              std::array{1.8,-1.1,1.3,-1.4}[i] * (lower ? .47 : 1.), width, group == 4 ? 4u : 2u);
    }
    for (unsigned j = 0; j < 3; ++j) {
        const auto force = std::array{-2600.,4100.,-2600.}[j] * (lower ? .45 : 1.);
        const auto moment = std::array{800.,-2100.,2900.}[j] * (lower ? .45 : 1.);
        pulse(prog.aero.forceB[j], "aero.forceB["+std::to_string(j)+"]", "N", {"B","S"}, force, width, 2);
        pulse(prog.aero.momentAtPointBNm[j], "aero.momentAtPointBNm["+std::to_string(j)+"]", "N*m", {"B","S"},
              moment, width, 2);
    }
}
