// Blend the common and differential road components in the assumed EV fixture.
void combinedExcitation(app::PrototypeSessionDefinition& cfg, p::PowertrainDefinition& power,
                        unsigned mode) {
    auto& program = *cfg.mechanical.program;
    const unsigned k = mode - 401;
    const unsigned group = k / 8;
    const unsigned phase = k % 8;
    const double rollStart = std::array{.0035,.0041,.0047,.0053,.0059,.0065,.0071,.0077}[phase];
    const double rise = std::array{.0060,.0076,.0088}[group];
    const double amplitude = group == 1 ? -.0014 : .0016;
    const double width = std::array{.112,.122,.118}[group];
    cfg.initial.q[4].value = -rollStart;
    cfg.initial.v[3].value = group == 1 ? -.30 : .31;
    cfg.initial.v[4].value = group == 2 ? .29 : .38;
    cfg.initial.v[5].value = -.28 + .04*group;
    cfg.initial.v[1].value = .48 + .035*group;
    cfg.initial.v[2].value = .22 + .065*group;
    cfg.battery->capacityC = 65.;
    cfg.thermal->heatCapacityJPerK = 42.;
    cfg.thermal->heatTransferCoefficientWPerK = 450.;
    power.requestedTorqueNm = {{0.,1.},{16.,36.}};
    power.speedGainNmPerRadS = group == 2 ? -.38 : .26;
    power.transmission.forwardEfficiency = .71;
    power.sourceLossMultiplier = 1.48;
    for (unsigned j=0; j<4; ++j) {
        auto& wheel = program.wheels[j];
        auto& defs = cfg.mechanical.wheels[j];
        const double side = j%2 ? 1. : -1.;
        const double front = j<2 ? 1. : -1.;
        const double grade = group == 1 ? -.082 : .082;
        const f::TimeJet right{(group==1 ? -rise : rise) * std::array{1.,.94,.88,.87}[j] + amplitude*side + .0007*front,0.,0.};
        wheel.roadHeightM.segments = {{0.,width,{0.,grade+.036*side+.020*front,0.},right},{width,1.,right,right}};
        cfg.initial.v[6+j].value = (group==1 ? .23 : -.30) * std::array{1.,.92,.85,.81}[j] - .065*side;
        defs.springRateNpm.value = std::array{29200.,30400.,27000.,29000.}[j];
        defs.radialRateNpm.value = std::array{142000.,153000.,138000.,148000.}[j];
        defs.damperNspm.value = std::array{950.,1000.,800.,950.}[j];
        defs.radialDamperNspm.value = std::array{90.,130.,105.,110.}[j];
        auto& tire=*cfg.mechanical.contact->wheels[j];
        w::bindCoefficient(tire,"PKX1", group == 2 ? .72 : .62);
        w::bindCoefficient(tire,"PKY1", group == 2 ? -.82 : -.65);
        w::bindCoefficient(tire,"PKY3",std::array{2.7,2.2,2.6,1.7}[j]);
        if (j<2) {
            wheel.driveTorqueNm.durationS = .123;
            wheel.driveTorqueNm.amplitude = j==0 ? 210. : 170.;
        }
        wheel.brakeMagnitudeNm.constant = 7. + 2.*j;
    }
    program.aero.forceB[2].constant = group == 1 ? -1150. : -2900.;
    program.aero.momentAtPointBNm[0].constant = 350.;
    program.aero.momentAtPointBNm[1].constant = -850.;
    program.aero.momentAtPointBNm[2].constant = 1600.;
}
