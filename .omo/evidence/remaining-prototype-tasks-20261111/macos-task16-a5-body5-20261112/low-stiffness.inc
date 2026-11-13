void lowStiffnessExtension(app::PrototypeSessionDefinition& cfg, p::PowertrainDefinition& power,
                           unsigned mode) {
    const auto group = mode - 59;
    const auto bias = group % 4;
    auto& program = *cfg.mechanical.program;
    cfg.initial.v[1].value = group % 2 ? -.50 : .42;
    cfg.initial.v[2].value = group < 4 ? -.62 : .64;
    cfg.initial.v[3].value = .18;
    cfg.initial.v[4].value = group % 2 ? -.38 : .33;
    cfg.initial.v[5].value = group < 4 ? .42 : -.39;
    cfg.battery->capacityC = 36.;
    cfg.thermal->heatCapacityJPerK = 30.;
    cfg.thermal->heatTransferCoefficientWPerK = 410.;
    power.requestedTorqueNm = {{0.,.037,1.},{6.,31.,31.}};
    power.speedGainNmPerRadS = group % 2 ? -1.3 : 1.1;
    power.transmission.forwardEfficiency = group % 2 ? .60 : .71;
    power.sourceLossMultiplier = group < 4 ? 1.9 : 1.55;
    for (unsigned i = 0; i < 4; ++i) {
        const unsigned j = (i+bias)%4;
        auto& wh = program.wheels[i];
        auto& defs = cfg.mechanical.wheels[i];
        auto& tire = *cfg.mechanical.contact->wheels[i];
        w::bindCoefficient(tire, "PKX1", std::array{.68,.86,.74,.76}[j]);
        w::bindCoefficient(tire, "PKY1", -std::array{.76,.62,.73,.65}[j]);
        defs.springRateNpm.value = std::array{18200.,20100.,19700.,18500.}[j];
        defs.radialRateNpm.value = std::array{127000.,143000.,139000.,130000.}[j];
        defs.damperNspm.value = std::array{900.,770.,930.,820.}[j];
        defs.radialDamperNspm.value = 95. + 35. * j;
        cfg.initial.v[6+i].value = std::array{-.29,.24,.32,-.33}[j];
        cfg.initial.v[10+i].value = 6.2/.32 + std::array{.13,-.67,.95,-.56}[j];
        const auto slope = std::array{.028,-.028,-.025,.027}[j];
        wh.roadHeightM.segments = {{0.,1.,{0.,slope,0.},{slope,slope,0.}}};
        const auto roadX = std::array{.38,-.37,.41,-.44}[j];
        const auto roadSlope = std::array{-1.1,.8,-.6,1.1}[j];
        wh.roadTangentVelocityWorldMps[0].segments = {{0.,1.,{roadX,roadSlope,0.},{roadX+roadSlope,roadSlope,0.}}};
        wh.brakeMagnitudeNm.constant = std::array{10.,23.,29.,16.}[j];
        if (i < 2) {
            wh.driveTorqueNm.durationS = .036;
            wh.driveTorqueNm.amplitude = i == 0 ? 390. : 430.;
        }
    }
    program.aero.forceB[0].constant = group < 4 ? -1150. : -3700.;
    program.aero.forceB[1].constant = group % 2 ? -3900. : 4400.;
    program.aero.forceB[2].constant = -3400.;
    program.aero.momentAtPointBNm[2].constant = group % 2 ? 3100. : -2300.;
}
