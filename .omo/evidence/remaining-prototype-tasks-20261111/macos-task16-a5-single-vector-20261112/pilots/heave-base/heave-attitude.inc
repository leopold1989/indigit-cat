// Retain the heave backbone. Introduce a small differential profile and
// a later lateral input, so that common-mode and attitude response coexist.
void heaveAttitude(app::PrototypeSessionDefinition& cfg, p::PowertrainDefinition& power,
                   unsigned mode) {
    const unsigned k=mode-431;
    const unsigned group=k/8;
    const double initRoll=-std::array{.0028,.0039,.0051,.0063,.0075,.0087,.0099,.0111}[k%8];
    auto& prog=*cfg.mechanical.program;
    cfg.initial.q[4].value=initRoll;
    cfg.initial.v[4].value=group==2 ? .31 : .24;
    cfg.initial.v[5].value=group==1 ? -.18 : -.06;
    cfg.initial.v[1].value=group==2 ? .40 : .29;
    cfg.initial.v[2].value=group==1 ? .20 : .13;
    prog.aero.forceB[1].constant=group==1 ? 1350. : 1000.;
    prog.aero.momentAtPointBNm[0].constant=group==2 ? 380. : 235.;
    prog.aero.momentAtPointBNm[1].constant=group==1 ? -725. : -380.;
    prog.aero.momentAtPointBNm[2].constant=group==2 ? 1350. : 730.;
    power.requestedTorqueNm={{0.,1.},{13.,32.}};
    power.speedGainNmPerRadS=group==2 ? -.22 : .19;
    for (unsigned i=0;i<4;++i) {
        auto& wh=prog.wheels[i];
        auto& tire=*cfg.mechanical.contact->wheels[i];
        const double sign=i%2 ? 1. : -1.;
        const double offset=std::array{.13,-.22,.17,-.30}[i];
        wh.roadTangentVelocityWorldMps[0].segments={{0.,1.,{offset,.13*sign,0.},{offset+.13*sign,.13*sign,0.}}};
        cfg.initial.v[10+i].value=(9.2-offset)/.32 + std::array{.07,-.09,.32,-.18}[i];
        w::bindCoefficient(tire,"PKY3",std::array{2.7,2.2,2.6,1.7}[i]);
        wh.roadHeightM.segments[0].left.first += sign*.012*(group+1);
        auto end=wh.roadHeightM.segments[0].right;
        end.value+=sign*.00042*(group+1);
        wh.roadHeightM.segments[0].right=end;
        wh.roadHeightM.segments[1].left=wh.roadHeightM.segments[1].right=end;
    }
}
