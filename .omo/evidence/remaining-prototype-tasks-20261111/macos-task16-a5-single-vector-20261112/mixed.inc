void mixedExcitation(app::PrototypeSessionDefinition& cfg, p::PowertrainDefinition& power,
                     unsigned mode) {
    const unsigned k = mode - (mode < 299 ? 287 : 299);
    auto& prog = *cfg.mechanical.program;
    if (mode < 299) {
        cfg.initial.q[4].value = -std::array{.0038,.0041,.0048,.0052,.0057,.0062}[k/2];
        cfg.initial.v[5].value = (k%2 ? -.44 : .24);
        cfg.initial.v[3].value = k%2 ? -.17 : .31;
        prog.aero.momentAtPointBNm[1].constant = k%2 ? -1350. : 1350.;
        prog.aero.forceB[2].constant = k%2 ? -900. : -3500.;
        for (unsigned i=0;i<4;++i) {
            auto& tire = *cfg.mechanical.contact->wheels[i];
            w::bindCoefficient(tire,"PKY3",std::array{2.7,2.2,2.6,1.7}[i]);
            const double slope = k%2 ? .1 : .11;
            const double polarity = i%2 ? 1. : -1.;
            const f::TimeJet end{(k%2 ? -.003 : .005)+polarity*.002,0.,0.};
            prog.wheels[i].roadHeightM.segments = {{0.,.074,{0.,slope*polarity,0.},end},{.074,1.,end,end}};
            cfg.initial.v[6+i].value = (k%2 ? .12 : -.22) * std::array{1.,.92,.85,.81}[i];
        }
        return;
    }
    cfg.initial.q[4].value = .034;
    cfg.initial.q[5].value = k%2 ? -.029 : .028;
    cfg.initial.v[4].value = -.37;
    cfg.initial.v[5].value = k%2 ? .25 : -.25;
    cfg.initial.v[3].value = k%2 ? -.20 : .16;
    cfg.initial.v[1].value = .054;
    cfg.initial.v[2].value = k%2 ? -.07 : .055;
    prog.aero.forceB[2].constant = -2800.;
    prog.aero.momentAtPointBNm[0].constant = -950.;
    prog.aero.momentAtPointBNm[1].constant = k%2 ? 750. : -900.;
    for (unsigned i=0;i<4;++i) {
        const double roadRate = .025*(i%2 ? -1.:1.);
        auto& wh = prog.wheels[i];
        wh.roadHeightM.segments = {{0.,1.,{0.,roadRate,0.},{roadRate,roadRate,0.}}};
        *cfg.initial.q[6+i].value += std::array{-.002,.002,-.001,.001}[i];
        cfg.initial.v[6+i].value = std::array{-.26,.18,.14,-.16}[i];
    }
    const double road=2.1-std::array{.043,.050,.058,.067,.076,.088}[k/2];
    prog.wheels[1].roadTangentVelocityWorldMps[0].segments={{0.,1.,{road,4.85-road,0.},{4.85,4.85-road,0.}}};
    cfg.initial.v[11].value=(2.6-road)/.32+.41;
    power.speedGainNmPerRadS=0.;
}
