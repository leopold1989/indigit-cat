void signalExtension(app::PrototypeSessionDefinition& cfg, p::PowertrainDefinition& power,
                     unsigned mode) {
    const unsigned k = mode - 67;
    auto& program = *cfg.mechanical.program;
    auto map = power.map->definition();
    map.sourceBytes = "Assumed diagnostic fixture: Pdc = 1.20*omega*T + 90 + 28*T";
    map.source.sourceHash = vehicle::common::sha256(map.sourceBytes);
    map.values = {90.,1210.,90.,20410.};
    map.source.valueRangeSI[2] = {-25000, 25000};
    power.map = std::make_shared<const p::PowerMap>(map);
    power.sourceLossMultiplier = 1.4;
    cfg.battery->capacityC = 26.;
    cfg.thermal->heatCapacityJPerK = 32.;
    cfg.thermal->heatTransferCoefficientWPerK = 500.;
    power.transmission.forwardEfficiency = .68;
    power.speedGainNmPerRadS = k % 2 ? -.8 : .45;
    const auto tilt = std::array{.20,-.24,.29,-.29}[k%4];
    cfg.initial.v[2].value = k < 4 ? .38 : -.48;
    cfg.initial.v[3].value = tilt;
    cfg.initial.v[4].value = .23 * (k % 2 ? -1 : 1);
    cfg.initial.v[5].value = .27 * (k < 4 ? 1 : -1);
    for (unsigned i = 0; i < 4; ++i) {
        auto& wh = program.wheels[i];
        const unsigned j = (i + k%4)%4;
        const double slope = std::array{.020,-.026,-.022,.028}[j];
        wh.roadHeightM.segments = {{0.,1.,{0.,slope,0.},{slope,slope,0.}}};
        cfg.initial.v[6+i].value = std::array{-.24,.23,.30,-.27}[j];
        *cfg.initial.v[10+i].value += i >= 2 ? std::array{.04,-.18,.71,-.87}[j] : 0.;
        if (i < 2) {
            wh.driveTorqueNm.durationS = k < 4 ? .039 : .035;
            *wh.driveTorqueNm.amplitude *= k%2 ? .81 : 1.12;
        }
    }
    program.aero.forceB[1].constant = k < 4 ? 1500. : -1300.;
    program.aero.momentAtPointBNm[2].constant = k%2 ? -2150. : 1900.;
}
