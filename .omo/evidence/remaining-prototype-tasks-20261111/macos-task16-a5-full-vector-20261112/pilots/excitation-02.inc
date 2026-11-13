// Assumed test-only excitation. No model, solver or production changes.
void addExcitation(app::PrototypeSessionDefinition& config, unsigned mode) {
    auto& program = *config.mechanical.program;
    auto pulse = [&](f::TimeFunction& fcn, const std::string& key, const char* unit,
                     Site site, double amp, double duration, unsigned power) {
        program.quantitySources.erase(key + ".constant");
        fcn = {};
        fcn.kind = f::FunctionKind::SinePowerPulse;
        fcn.amplitude = amp;
        fcn.startS = 0.;
        fcn.durationS = duration;
        fcn.power = power;
        for (const auto& [field, u] : {std::pair{"amplitude",unit}, {"startS","s"},{"durationS","s"},{"power","1"}})
            program.quantitySources[key+"."+field] = source(u, site);
    };
    const double roadDuration = mode == 2 ? .027 : mode >= 3 ? .055 : .032;
    for (unsigned i=0; i<4; ++i) {
        const auto key = "wheels[" + std::to_string(i) + "].";
        auto& wheel = program.wheels[i];
        pulse(wheel.roadHeightM, key+"roadHeightM","m",{"W"},std::array{.0017,.0013,.0011,.0015}[i],roadDuration,2);
        pulse(wheel.roadTangentVelocityWorldMps[0],key+"roadTangentVelocityWorldMps[0]","m/s",{"W"},
              std::array{.6,.4,.35,.55}[i],mode >= 3 ? .048 : .026,2);
        wheel.brakeMagnitudeNm.constant = (mode == 2 ? 85. : mode == 4 ? 125. : 35.) + 7.*i;
        if (i<2) {
            auto& steer = wheel.steerRad;
            steer = {};
            steer.kind = f::FunctionKind::QuinticHermiteSegments;
            const double slope = i==0 ? .10 : .08;
            const double start = i==0 ? .028 : .021;
            steer.segments = {{0.,1.,{start,slope,0.},{start+slope,slope,0.}}};
            const auto sk = key+"steerRad";
            program.quantitySources.erase(sk+".constant");
            for (const auto& [field,unit] : {std::pair{"startS","s"},{"endS","s"},{"left.value","rad"},{"left.first","rad/s"},{"left.second","rad/s^2"},{"right.value","rad"},{"right.first","rad/s"},{"right.second","rad/s^2"}})
                program.quantitySources[sk+".segments[0]."+field]=source(unit);
        }
        config.mechanical.wheels[i].radialDamperNspm.value = 100.+20.*i;
    }
    program.aero.mode = f::AeroMode::PrescribedBodyFixedWrench;
    program.aero.referencePointId = "S";
    program.aero.pointB = parameter(c::Vector3{.4,.2,71./120},"m",{"B","S"});
    for (unsigned j=0;j<3;++j) {
        pulse(program.aero.forceB[j],"aero.forceB["+std::to_string(j)+"]","N",{"B","S"},
              std::array{-350.,500.,-340.}[j],mode >= 3 ? .048 : .026,2);
        pulse(program.aero.momentAtPointBNm[j],"aero.momentAtPointBNm["+std::to_string(j)+"]","N*m",{"B","S"},
              std::array{190.,-130.,160.}[j],mode >= 3 ? .048 : .026,2);
    }
    config.initial.v[1].value = .18;
    config.initial.v[2].value = .13;
    config.initial.v[3].value = .05;
    config.initial.v[4].value = -.18;
    config.initial.v[12].value = 19.2;
    config.initial.v[13].value = 21.1;
    if (mode>=3) {
        config.initial.v[1].value = .37;
        config.initial.v[2].value = .24;
        config.initial.v[6].value = -.55;
        config.initial.v[7].value = .23;
        config.initial.v[8].value = -.36;
        config.initial.v[9].value = .42;
        for (unsigned j=0;j<2;++j)
            program.wheels[j].driveTorqueNm.durationS = mode == 5 ? .035 : .027;
    }
    // A nonconstant rear EDU source-loss map removes the old constant rate.
    p::PowerMapDefinition map;
    map.id = "task18-edu";
    map.version = "assumed-1";
    map.kind = p::PowerMapKind::EduDcPower;
    map.source = source("rad/s;N*m;W", {"shaft-relative", "map-shaft", "power-map-1"}, 3);
    map.source.valueRangeSI = {{0, 400}, {0, 40}, {-20000, 20000}};
    map.sourceBytes = "Assumed numerical fixture: Pdc = 1.04*omega*T + 90 + 4*T";
    map.source.sourceHash = vehicle::common::sha256(map.sourceBytes);
    map.source.sourceReference = "inline:task18-assumed-dc-map";
    map.port = {"map-shaft", "housing", "positive source-to-load", "relative_to_named_housing", "brake output"};
    map.speedAxisRadS = {0, 400};
    map.torqueAxisNm = {0, 40};
    map.values = {90.,250.,90.,16890.};
    map.validCells = {true};
    map.positiveLimit = {map.speedAxisRadS, {40, 40}};
    map.fixedVoltageV = 350;
    map.includedLossIds = {"inverter-motor"};
    map.efficiencyNormalization = 1;
    p::PowertrainDefinition power;
    power.id = "task18-drive";
    power.version = "assumed-1";
    power.source = source("1");
    power.map = std::make_shared<const p::PowerMap>(map);
    power.transmission = {"equivalent-massless-fixed-share-1", 2, .9, {0, 0, .5, .5}, "external-gear"};
    power.requestedTorqueNm = {{0.,.023,1.},{13.,36.,36.}};
    if (mode>=3) {
        power.requestedTorqueNm = {{0.,.031,1.},{18.,37.,37.}};
        power.speedGainNmPerRadS = mode == 5 ? -.4 : .25;
    }
    power.speedGainNmPerRadS = 0;
    power.referenceSpeedRadS = 40;
    power.sourceLossMultiplier = 1;
    power.voltageV = p::PortTimeCurve{{0, 1}, {350, 350}};
    power.dcBoundaryPowerW = Range{0, 20000};
    power.mode = p::SourceMode::Lookup;
    power.allowDcReturn = false;
    config.mechanical.stagePorts = std::make_shared<const p::StagePortSet>(
        std::vector<std::shared_ptr<const p::StagePortProvider>>{std::make_shared<const p::PowertrainStagePort>(power)});
}
