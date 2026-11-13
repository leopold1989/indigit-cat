#include "priority-excitation.inc"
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
    if (mode>=6) {
        for (unsigned i=0;i<4;++i) {
            const auto key = "wheels["+std::to_string(i)+"].";
            auto& wheel = program.wheels[i];
            auto linear = [&](f::TimeFunction& fn, const std::string& name, const char* unit, double intercept, double slope) {
                for (const char* x : {"amplitude","durationS","power","startS"}) program.quantitySources.erase(name+"."+x);
                fn={}; fn.kind=f::FunctionKind::QuinticHermiteSegments;
                fn.segments={{0.,1.,{intercept,slope,0.},{intercept+slope,slope,0.}}};
                const std::string u(unit);
                for (const auto& [field,quantity] : std::initializer_list<std::pair<const char*,std::string>>{
                    {"startS","s"},{"endS","s"},{"left.value",u},{"left.first",u+"/s"},{"left.second",u+"/s^2"},
                    {"right.value",u},{"right.first",u+"/s"},{"right.second",u+"/s^2"}})
                    program.quantitySources[name+".segments[0]."+field]=source(quantity,{"W"});
            };
            linear(wheel.roadHeightM,key+"roadHeightM","m",0.,std::array{.018,-.016,.021,-.014}[i]);
            linear(wheel.roadTangentVelocityWorldMps[0],key+"roadTangentVelocityWorldMps[0]","m/s",
                   std::array{.17,-.22,.13,-.16}[i],std::array{.4,-.3,.6,-.2}[i]);
            if (i<2) {
                program.wheels[i].driveTorqueNm.durationS = mode==7 ? .031 : .022;
                program.wheels[i].driveTorqueNm.amplitude = std::array{680.,515.}[i];
            }
            wheel.brakeMagnitudeNm.constant = (mode==8 ? 100. : 18.)+4.*i;
            config.mechanical.wheels[i].radialDamperNspm.value = 240.+35.*i;
        }
        for (unsigned j=0;j<3;++j) {
            auto useConstant = [&](f::TimeFunction& fn, const std::string& name, const char* unit, double value) {
                for (const char* x : {"amplitude","durationS","power","startS"}) program.quantitySources.erase(name+"."+x);
                fn=constant(value);
                program.quantitySources[name+".constant"]=source(unit,{"B","S"});
            };
            useConstant(program.aero.forceB[j],"aero.forceB["+std::to_string(j)+"]","N",std::array{-300.,430.,-260.}[j]);
            useConstant(program.aero.momentAtPointBNm[j],"aero.momentAtPointBNm["+std::to_string(j)+"]","N*m",std::array{190.,-90.,100.}[j]);
        }
        power.requestedTorqueNm = {{0.,1.},{27.,34.}};
        power.speedGainNmPerRadS = mode == 9 ? -1. : mode == 8 ? .65 : .1;
        config.thermal->heatCapacityJPerK = mode==9 ? 4. : 12.;
        config.thermal->heatTransferCoefficientWPerK = mode==9 ? 1200. : 2500.;
    }
    if (mode>=10) {
        config.battery->capacityC = 2.4;
        config.initial.v[1].value = mode==12 ? -.64 : .58;
        config.initial.v[2].value = mode==12 ? -.44 : .50;
        config.initial.v[3].value = .42;
        config.initial.v[4].value = .48;
        config.initial.v[5].value = .5;
        config.initial.v[6].value = -.23;
        config.initial.v[7].value = .31;
        config.initial.v[8].value = -.21;
        config.initial.v[9].value = .23;
        config.initial.v[12].value = 18.5;
        config.initial.v[13].value = 21.8;
        const double length = mode==11 ? .063 : .085;
        for (unsigned j=0;j<2;++j) {
            program.wheels[j].driveTorqueNm.amplitude = std::array{210.,175.}[j];
            program.wheels[j].driveTorqueNm.durationS = length;
        }
        power.requestedTorqueNm = {{0.,1.},{22.,34.}};
        power.speedGainNmPerRadS = mode==12 ? -.7 : .28;
        config.thermal->heatCapacityJPerK = 8.;
        config.thermal->heatTransferCoefficientWPerK = 1500.;
    }
    if (mode>=13) {
        config.initial.v[3].value = -.12;
        config.initial.v[4].value = .22;
        config.initial.v[5].value = .14;
        config.initial.v[6].value = -.16;
        config.initial.v[7].value = .20;
        config.initial.v[8].value = -.14;
        config.initial.v[9].value = .18;
        config.initial.v[2].value = mode==15 ? -.3 : .30;
        config.battery->capacityC = 1.8;
        for (unsigned j=0;j<2;++j) {
            program.wheels[j].driveTorqueNm.amplitude = std::array{180.,155.}[j];
            program.wheels[j].driveTorqueNm.durationS = mode==14 ? .072 : .100;
        }
        power.speedGainNmPerRadS = mode==15 ? -1.2 : .33;
        if (mode==14) {
            power.requestedTorqueNm = {{0.,.065,1.},{20.,35.,35.}};
        }
    }
    if (mode>=16) {
        config.initial.v[0].value = mode==18 ? 16. : 12.;
        config.initial.v[1].value = mode==17 ? -.42 : .52;
        config.initial.v[2].value = mode==17 ? -.5 : .45;
        config.initial.v[3].value = .22;
        config.initial.v[4].value = .14;
        config.initial.v[5].value = -.15;
        const double spin = mode==18 ? 50. : 37.5;
        for (unsigned j=0;j<4;++j) {
            config.initial.v[10+j].value = spin + std::array{.1,.8,-.6,1.2}[j];
            program.wheels[j].brakeMagnitudeNm.constant = 45.+7.*j;
            if (j<2) {
                const double slope = j==0 ? .26 : .24;
                program.wheels[j].steerRad.segments = {{0.,1.,{-.13,slope,0.},{-.13+slope,slope,0.}}};
                program.wheels[j].driveTorqueNm.durationS = mode==17 ? .028 : .024;
                program.wheels[j].driveTorqueNm.amplitude = std::array{550.,465.}[j];
            }
        }
        power.requestedTorqueNm = {{0.,1.},{mode==18 ? 13. : 19.,27.}};
        power.referenceSpeedRadS = spin*2;
        power.speedGainNmPerRadS = mode==17 ? -.5 : .4;
        config.battery->capacityC = 1.9;
    }
    if (mode >= 21)
        priorityExcitation(config, power, mode);
    config.mechanical.stagePorts = std::make_shared<const p::StagePortSet>(
        std::vector<std::shared_ptr<const p::StagePortProvider>>{std::make_shared<const p::PowertrainStagePort>(power)});
}
