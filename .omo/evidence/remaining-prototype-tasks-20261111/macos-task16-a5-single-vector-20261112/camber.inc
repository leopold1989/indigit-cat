// Uneven-road roll crosses the admitted absolute-camber tire response.
void camberExcitation(app::PrototypeSessionDefinition& cfg, p::PowertrainDefinition& power, unsigned mode) {
    const unsigned i=mode-273;
    const double start=-std::array{.003,.0045,.006,.0075,.009,.011,.013}[i/2];
    const double sign=i%2 ? -1.:1.;
    auto& prog=*cfg.mechanical.program;
    cfg.initial.q[4].value=sign*start;
    cfg.initial.v[4].value=sign*.38;
    cfg.initial.v[5].value=-sign*.28;
    cfg.initial.v[3].value=.20;
    cfg.initial.v[1].value=sign*.52;
    cfg.initial.v[2].value=sign*.28;
    for (unsigned j=0;j<4;++j) {
        auto& def=*cfg.mechanical.contact->wheels[j];
        w::bindCoefficient(def,"PKY3",j%2 ? 1.7 : 2.3);
        auto& wh=prog.wheels[j];
        const double offset=std::array{.14,-.23,.32,-.38}[j];
        wh.roadTangentVelocityWorldMps[0].segments={{0.,1.,{offset,0.,0.},{offset,0.,0.}}};
        cfg.initial.v[10+j].value=(9.2-offset)/.32+std::array{.1,-.2,.4,-.5}[j];
    }
    prog.aero.forceB[1].constant=sign*1800.;
    prog.aero.forceB[2].constant=-2200.;
    prog.aero.momentAtPointBNm[0].constant=sign*500.;
    prog.aero.momentAtPointBNm[1].constant=-sign*900.;
    prog.aero.momentAtPointBNm[2].constant=sign*1500.;
    power.speedGainNmPerRadS=sign*.24;
}
