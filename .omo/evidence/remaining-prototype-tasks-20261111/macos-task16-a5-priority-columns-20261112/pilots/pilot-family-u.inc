// Apply one predeclared perturbation family to the longer asymmetric case.
void asymmetricExtension(app::PrototypeSessionDefinition& cfg, p::PowertrainDefinition& power,
                         unsigned mode) {
    auto& prog = *cfg.mechanical.program;
    const unsigned group = mode - 47;
    const unsigned bias = group % 4;
    const bool reverseYaw = group >= 4 && group < 8;
    const bool highTorque = group >= 8;
    const double speed = group == 6 || group == 9 ? 4.8 : group == 11 ? 9.2 : 6.2;
    cfg.initial.v[0].value = speed;
    cfg.initial.v[1].value = reverseYaw ? -.55 : .36;
    cfg.initial.v[2].value = reverseYaw ? -.72 : .62;
    cfg.initial.v[3].value = .22;
    cfg.initial.v[4].value = bias % 2 ? -.40 : .31;
    cfg.initial.v[5].value = bias < 2 ? .44 : -.44;
    for (unsigned i = 0; i < 4; ++i) {
        auto& wh = prog.wheels[i];
        const unsigned j = (i + bias) % 4;
        const double grade = std::array{.026,-.028,.029,-.025}[j];
        wh.roadHeightM.segments = {{0.,1.,{0.,grade,0.},{grade,grade,0.}}};
        cfg.initial.v[6 + i].value = std::array{-.34,.39,.33,-.33}[j];
        cfg.initial.v[10 + i].value = speed / .32 + std::array{.40,-.7,.72,-.57}[j];
        cfg.mechanical.wheels[i].radialRateNpm.value = std::array{171000.,160000.,159000.,175000.}[j];
        cfg.mechanical.wheels[i].springRateNpm.value = std::array{32000.,35000.,31500.,36500.}[j];
        cfg.mechanical.wheels[i].damperNspm.value = std::array{1200.,1450.,1350.,1220.}[j];
        wh.brakeMagnitudeNm.constant = std::array{8.,12.,15.,22.}[j];
        if (i < 2) {
            wh.driveTorqueNm.durationS = highTorque ? .038 : .041;
            wh.driveTorqueNm.amplitude = highTorque ? (i == 0 ? 510. : 230.) : (i == 0 ? 260. : 370.);
        }
    }
    prog.aero.forceB[0].constant = -2000.;
    prog.aero.forceB[1].constant = reverseYaw ? -4700. : 4100.;
    prog.aero.forceB[2].constant = -3200.;
    prog.aero.momentAtPointBNm[2].constant = reverseYaw ? 2800. : -2900.;
    power.referenceSpeedRadS = 2 * speed / .32;
    power.speedGainNmPerRadS = highTorque ? -1.1 : bias % 2 ? -1.6 : 1.55;
    power.requestedTorqueNm = {{0.,.035,1.},{highTorque ? 12. : 8.,bias < 2 ? 33. : 27.,bias < 2 ? 33. : 27.}};
    power.transmission.forwardEfficiency = bias % 2 ? .59 : .72;
    power.sourceLossMultiplier = highTorque ? 1.95 : 1.40;
    cfg.battery->capacityC = 42.;
}
