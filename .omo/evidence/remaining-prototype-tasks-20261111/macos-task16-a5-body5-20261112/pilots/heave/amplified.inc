// Distinct assumed body fixtures. The moving-road group changes the
// orientation coupling; the heave group has no low-speed crossing.
void amplifiedBodyExcitation(app::PrototypeSessionDefinition& cfg, p::PowertrainDefinition& power,
                              unsigned mode) {
    auto& prog = *cfg.mechanical.program;
    auto linear = [](f::TimeFunction& fn, double offset, double slope) {
        fn.segments = {{0.,1.,{offset,slope,0.},{offset+slope,slope,0.}}};
    };
    const unsigned k = (mode - 241) % 16;
    const double sign = k % 2 ? -1. : 1.;
    if (mode < 257) {
        const double offset = 2.1 - std::array{.016,.024,.035,.047,.055,.063,.071,.079}[k/2];
        linear(prog.wheels[1].roadTangentVelocityWorldMps[0],offset,4.8-offset);
        cfg.initial.v[11].value = (2.6-offset)/.32 + .39;
        cfg.initial.v[1].value = sign*.028;
        cfg.initial.v[2].value = sign*.046;
        cfg.initial.v[3].value = .12;
        cfg.initial.v[4].value = sign*.23;
        cfg.initial.v[5].value = sign*.28;
        prog.aero.forceB[2].constant = -1400.;
        prog.aero.momentAtPointBNm[0].constant = 400.*sign;
        prog.aero.momentAtPointBNm[1].constant = 700.*sign;
        prog.aero.momentAtPointBNm[2].constant = 320.*sign;
        for (unsigned i=0;i<4;++i)
            cfg.initial.v[6+i].value = std::array{-.13,-.15,.15,-.16}[i];
    } else {
        cfg.initial.v[3].value = k < 8 ? .33 : -.36;
        cfg.initial.v[4].value = sign*.10;
        cfg.initial.v[5].value = sign*.14;
        const double strength = std::array{.090,.108,.126,.143,.165,.186,.208,.220}[k/2];
        for (unsigned i=0;i<4;++i) {
            const double multiplier = std::array{1.,.93,.90,.84}[i];
            const double duration = .076;
            const f::TimeJet end{(k < 8 ? .009 : -.008)*multiplier,0.,0.};
            auto& wheel=prog.wheels[i];
            wheel.roadHeightM.segments = {{0.,duration,{0.,(k<8?1.:-1.)*strength*multiplier,0.},end},{duration,1.,end,end}};
            cfg.initial.v[6+i].value = (k < 8 ? -.34 : .32)*multiplier;
            cfg.mechanical.wheels[i].radialDamperNspm.value = 310. + 20.*i;
            cfg.mechanical.wheels[i].radialRateNpm.value = 165000. + 8000.*i;
        }
        prog.aero.forceB[2].constant = k < 8 ? -3200. : 1400.;
        prog.aero.momentAtPointBNm[0].constant = sign*400.;
        prog.aero.momentAtPointBNm[1].constant = sign*500.;
        power.speedGainNmPerRadS = sign*.20;
    }
}
