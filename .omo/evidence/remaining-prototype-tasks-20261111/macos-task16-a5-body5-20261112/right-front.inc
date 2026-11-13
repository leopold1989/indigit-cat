// Right-front bump paired with independent left/right moving road inputs.
void rightFrontExcitation(app::PrototypeSessionDefinition& cfg, p::PowertrainDefinition& power,
                          unsigned mode) {
    auto& program = *cfg.mechanical.program;
    const auto k = mode - 149;
    const auto direction = k % 2 ? -1. : 1.;
    const double end = k < 8 ? .038 : .043;
    const double amplitude = std::array{.0042,.0032,.0037,.0029}[(k/2)%4] * direction;
    const double rate = (k < 8 ? .12 : .16) * direction;
    const f::TimeJet right{amplitude,0.,0.};
    program.wheels[1].roadHeightM.segments = {{0.,end,{0.,rate,0.},right},{end,1.,right,right}};
    const std::string prefix = "wheels[1].roadHeightM.segments[1].";
    for (const auto& [field,unit] : {std::pair{"startS","s"},{"endS","s"},{"left.value","m"},{"left.first","m/s"},
             {"left.second","m/s^2"},{"right.value","m"},{"right.first","m/s"},{"right.second","m/s^2"}})
        program.quantitySources[prefix + field] = source(unit,{"W"});
    cfg.initial.v[2].value = k%4 < 2 ? .52 : -.50;
    cfg.initial.v[3].value = direction * .20;
    cfg.initial.v[4].value = k < 8 ? -.31 : .37;
    cfg.initial.v[5].value = k%4 < 2 ? .29 : -.32;
    cfg.initial.v[7].value = -direction * (k%4 < 2 ? .48 : .33);
    cfg.initial.v[9].value = direction * .31;
    *cfg.initial.q[7].value += direction * .00115;
    cfg.mechanical.wheels[1].radialRateNpm.value = k < 8 ? 200000. : 225000.;
    cfg.mechanical.wheels[1].radialDamperNspm.value = 75.;
    const double road = k%4 < 2 ? 1.16 : -.74;
    const double slope = k%4 < 2 ? 1.6 : -.65;
    program.wheels[1].roadTangentVelocityWorldMps[0].segments = {{0.,1.,{road,slope,0.},{road+slope,slope,0.}}};
    cfg.initial.v[11].value = (6.2-road)/.32 + direction * .95;
    program.aero.forceB[0].constant = -2600.;
    program.aero.forceB[2].constant = -3200.;
    program.aero.momentAtPointBNm[2].constant = cfg.initial.v[2].value.value() * 4000.;
    power.speedGainNmPerRadS = k%4 < 2 ? .41 : -.50;
}
