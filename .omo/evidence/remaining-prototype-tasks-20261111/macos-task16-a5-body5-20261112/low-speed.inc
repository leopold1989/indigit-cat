// Exercise the admitted low-speed denominator transition using a
// single moving road contact. No reverse velocity or branch bypass.
void lowSpeedExcitation(app::PrototypeSessionDefinition& cfg, p::PowertrainDefinition& power, unsigned mode) {
    auto& program = *cfg.mechanical.program;
    const bool shortRequests = mode >= 125;
    const auto requestedMode = mode;
    if (shortRequests)
        mode = 97 + (mode - 125) % 24;
    const bool soft = mode >= 113;
    const auto k = mode - (soft ? 113 : 97);
    const unsigned corner = soft ? (k < 6 ? 1 : 3) : (k < 4 ? 2 : k < 8 ? 1 : k < 12 ? 3 : 0);
    const double delta = shortRequests ? std::array{.012,.025,.040,.055,.07,.086}[((requestedMode-125)/4) % 6] : soft ? std::array{.025,.045,.060,.075,.09,.11}[k % 6] : std::array{.055,.085,.11,.14}[k % 4];
    const double speed = 2.6;
    const double momentBias = shortRequests ? 1. : 0.;
    const double yaw = std::array{.025,-.045,.055,-.02}[k % 4];
    cfg.initial.v[0].value = speed;
    cfg.initial.v[1].value = -.016;
    cfg.initial.v[2].value = yaw;
    cfg.initial.v[3].value = .025;
    cfg.initial.v[4].value = -.03;
    cfg.initial.v[5].value = .015;
    power.referenceSpeedRadS = 2 * speed / .32;
    power.speedGainNmPerRadS = 0.;
    power.requestedTorqueNm = {{0.,1.},{2.,5.}};
    cfg.battery->capacityC = 14.;
    for (unsigned i=0; i<4; ++i) {
        auto& wheel = program.wheels[i];
        const double road = i == corner ? speed - .50 - delta : 0.;
        const double slope = i == corner ? 4.9 - road : 0.;
        if (soft && i == corner) {
            w::bindCoefficient(*cfg.mechanical.contact->wheels[i], "PKX1", .33);
            w::bindCoefficient(*cfg.mechanical.contact->wheels[i], "PKY1", -.30);
            cfg.mechanical.wheels[i].radialDamperNspm.value = 145.;
        }
        const double neutral = (speed - road) / .32;
        cfg.initial.v[10+i].value = neutral + (i == corner ? (soft ? .49 : .28) : .07);
        cfg.initial.v[6+i].value = i == corner ? -.1 : .04;
        const double grade = std::array{.017,-.023,.025,-.020}[i];
        wheel.roadHeightM.segments = {{0.,1.,{0.,grade,0.},{grade,grade,0.}}};
        wheel.roadTangentVelocityWorldMps[0].segments = {{0.,1.,{road,slope,0.},{road+slope,slope,0.}}};
        wheel.brakeMagnitudeNm.constant = i == corner ? 0. : 3.;
        if (i < 2) {
            const double start = i==0 ? .025 : -.012;
            const double steerRate = i==0 ? .042 : .036;
            wheel.steerRad.segments = {{0.,1.,{start,steerRate,0.},{start+steerRate,steerRate,0.}}};
            wheel.driveTorqueNm.amplitude = i == corner ? 8. : 28.;
            wheel.driveTorqueNm.durationS = .043;
        }
    }
    program.aero.forceB[0].constant = -450.;
    program.aero.forceB[1].constant = -120.;
    program.aero.forceB[2].constant = -280.;
    program.aero.momentAtPointBNm[2].constant = k%2 ? -65. - 75.*momentBias : 55. + 75.*momentBias;
}
