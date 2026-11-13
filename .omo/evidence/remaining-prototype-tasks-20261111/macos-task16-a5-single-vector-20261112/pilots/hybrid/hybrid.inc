void hybridExcitation(app::PrototypeSessionDefinition& cfg, p::PowertrainDefinition& power,
                      unsigned mode) {
    const bool fromHeave=mode>=477;
    const unsigned j=mode-(fromHeave?477:461);
    const double span=std::array{.0945,.098,.104,.112}[j/4];
    const double blend=std::array{.14,.28,.42,.56}[j%4];
    auto& prog=*cfg.mechanical.program;
    if (fromHeave) {
        cfg.initial.q[4].value=-std::array{.0041,.0051,.0061,.0071}[j%4];
        cfg.initial.v[4].value=.25+.035*(j/4);
        cfg.initial.v[5].value=-.24;
        cfg.initial.v[1].value=.33;
        cfg.initial.v[2].value=.22;
        prog.aero.momentAtPointBNm[1].constant=-650.;
        prog.aero.momentAtPointBNm[2].constant=1500.;
    } else {
        cfg.initial.v[3].value=.32*blend-.17*(1.-blend);
        prog.aero.forceB[2].constant=-900.-2300.*blend;
    }
    for (unsigned i=0;i<4;++i) {
        const auto side=i%2?1.:-1.;
        auto& wh=prog.wheels[i];
        auto& tire=*cfg.mechanical.contact->wheels[i];
        const double asym=fromHeave?(.0009+.0008*(j/4))*side : .002*side;
        const double common=fromHeave ? .006+.001*(j%4) : -.003+.018*blend;
        const f::TimeJet end{common+asym,0.,0.};
        const double first=fromHeave ? .0688+.02*side : .10*side+.0688*blend;
        wh.roadHeightM.segments={{0.,span,{0.,first,0.},end},{span,1.,end,end}};
        if (fromHeave) {
            const double offset=std::array{.13,-.22,.17,-.30}[i];
            wh.roadTangentVelocityWorldMps[0].segments={{0.,1.,{offset,0.,0.},{offset,0.,0.}}};
            cfg.initial.v[10+i].value=(9.2-offset)/.32+std::array{.10,-.18,.38,-.40}[i];
            w::bindCoefficient(tire,"PKY3",std::array{2.7,2.2,2.6,1.7}[i]);
        } else {
            cfg.initial.v[6+i].value=(.12-.43*blend)*std::array{1.,.92,.85,.81}[i];
        }
        if(i<2)wh.driveTorqueNm.durationS=.125;
    }
    if(!fromHeave)cfg.battery->capacityC=60.;
    power.requestedTorqueNm={{0.,1.},{14.,31.}};
}
