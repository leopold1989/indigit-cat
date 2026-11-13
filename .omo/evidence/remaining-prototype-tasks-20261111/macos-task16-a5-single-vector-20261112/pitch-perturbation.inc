void pitchPerturbation(app::PrototypeSessionDefinition& cfg, unsigned mode) {
    const unsigned k=mode-491;
    auto& prog=*cfg.mechanical.program;
    cfg.initial.v[5].value=std::array{-.36,-.27,-.16,.07}[k/4];
    const double moment=std::array{-1450.,-900.,-400.,350.}[k%4];
    prog.aero.momentAtPointBNm[1].constant=moment;
}
