#include "right-front.inc"
#include "low-speed.inc"
// Original assumed inputs, in SI. The primary changes are one wheel's
// vertical initial conditions and a smooth local road displacement.
void cornerExcitation(app::PrototypeSessionDefinition& cfg, p::PowertrainDefinition& power, unsigned mode) {
    if (mode >= 149) {
        rightFrontExcitation(cfg, power, mode);
        return;
    }
    if (mode >= 97) {
        lowSpeedExcitation(cfg, power, mode);
        return;
    }
    const auto k = mode - 81;
    const unsigned corner = k < 8 ? 2 : k < 12 ? 1 : 3;
    const double direction = k % 2 == 0 ? 1. : -1.;
    const double end = k % 4 < 2 ? .042 : .055;
    auto& program = *cfg.mechanical.program;
    auto& wheel = program.wheels[corner];
    const double amplitude = (k % 8 < 4 ? .0026 : .00185) * direction;
    const double startRate = (k % 8 < 4 ? .125 : .185) * direction;
    const f::TimeJet right{amplitude, 0., 0.};
    wheel.roadHeightM.segments = {{0.,end,{0.,startRate,0.},right},{end,1.,right,right}};
    const auto key = "wheels[" + std::to_string(corner) + "].roadHeightM.segments[1].";
    for (const auto& [field,unit] : {std::pair{"startS","s"},{"endS","s"},{"left.value","m"},
             {"left.first","m/s"},{"left.second","m/s^2"},{"right.value","m"},{"right.first","m/s"},{"right.second","m/s^2"}})
        program.quantitySources[key+field] = source(unit,{"W"});
    *cfg.initial.v[6 + corner].value += (k % 4 < 2 ? -.27 : -.43) * direction;
    *cfg.initial.q[6 + corner].value += (k % 4 < 2 ? -.0008 : .0010) * direction;
    if (k % 8 >= 4) {
        cfg.mechanical.wheels[corner].radialRateNpm.value = k % 4 < 2 ? 175000. : 225000.;
        cfg.mechanical.wheels[corner].radialDamperNspm.value = 140.;
    }
    if (k >= 8) {
        cfg.initial.v[2].value = direction * .56;
        program.aero.momentAtPointBNm[2].constant = direction * 2350.;
        power.speedGainNmPerRadS = direction * .62;
    }
}
