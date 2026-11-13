void heaveExcitation(app::PrototypeSessionDefinition& cfg, p::PowertrainDefinition& power,
                     unsigned mode) {
    const unsigned i=mode-331;
    const double sign=i%2 ? -1.:1.;
    const bool coupled=i>=6;
    auto& prog=*cfg.mechanical.program;
    const double width=.125;
    cfg.initial.v[3].value=sign*(.36+.05*(i/2));
    cfg.initial.v[4].value=coupled ? -.27 : .05;
    cfg.initial.v[5].value=coupled ? .35 : .04;
    cfg.initial.v[2].value=coupled ? .42 : .06;
    cfg.initial.v[1].value=coupled ? .32 : .04;
    cfg.battery->capacityC=75.;
    cfg.thermal->heatCapacityJPerK=44.;
    cfg.thermal->heatTransferCoefficientWPerK=375.;
    const double scale=std::array{1.15,1.30,1.45,1.35,1.5,1.65,1.75,1.85}[i/2];
    for (unsigned j=0;j<4;++j) {
        auto& wh=prog.wheels[j];
        auto& def=cfg.mechanical.wheels[j];
        auto& tire=*cfg.mechanical.contact->wheels[j];
        w::bindCoefficient(tire,"PKX1",.62);
        w::bindCoefficient(tire,"PKY1",-.62);
        def.springRateNpm.value=std::array{36400.,36200.,32500.,34900.}[j];
        def.radialRateNpm.value=std::array{140000.,146000.,148000.,141000.}[j];
        def.damperNspm.value=std::array{950.,1000.,800.,950.}[j];
        def.radialDamperNspm.value=std::array{90.,130.,105.,110.}[j];
        const double mix=coupled ? std::array{1.,.85,.52,.61}[j] : std::array{1.,.94,.88,.87}[j];
        const f::TimeJet end{sign*.0075*mix*scale,0.,0.};
        wh.roadHeightM.segments={{0.,width,{0.,sign*.086*mix*scale,0.},end},{width,1.,end,end}};
        cfg.initial.v[6+j].value=-sign*.46*mix;
        *cfg.initial.q[6+j].value -= sign*.0025*mix;
        if(j<2){
            wh.driveTorqueNm.durationS=.133;
            wh.driveTorqueNm.amplitude= j==0 ? 130. : 170.;
        }
    }
    prog.aero.forceB[2].constant=sign*(-3800.)*scale;
    prog.aero.momentAtPointBNm[0].constant=coupled ? -1400. : 175.;
    prog.aero.momentAtPointBNm[1].constant=coupled ? 1500. : -190.;
    power.requestedTorqueNm={{0.,1.},{17.,30.}};
    power.speedGainNmPerRadS=.13;
}
