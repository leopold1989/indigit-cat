#define main original_session_test_main
#include "prototype_session_tests.cpp"
#undef main
#include <iomanip>

namespace {
using namespace prototype_session_test;
constexpr double sampleStep = .004;
constexpr double horizon = .016;
constexpr std::array mechanicsNames{
    "x_m", "y_m", "yaw_rad", "z_s_m", "roll_rad", "pitch_rad", "z_u_fl_m", "z_u_fr_m", "z_u_rl_m", "z_u_rr_m",
    "wheel_angle_fl_rad", "wheel_angle_fr_rad", "wheel_angle_rl_rad", "wheel_angle_rr_rad",
    "vx_mps", "vy_mps", "yaw_radps", "vz_s_mps", "roll_radps", "pitch_radps", "vz_u_fl_mps", "vz_u_fr_mps",
    "vz_u_rl_mps", "vz_u_rr_mps", "wheel_spin_fl_radps", "wheel_spin_fr_radps", "wheel_spin_rl_radps",
    "wheel_spin_rr_radps", "drive_J", "aero_J", "road_tangent_J", "slip_J", "brake_J", "steer_J",
    "road_normal_J", "suspension_J", "radial_J", "absolute_external_J"};
constexpr std::array heatOwners{"powertrain-source", "transmission", "battery-ohmic"};

void sampleHeader(std::ostream& out) {
    out << "public_step,time_s,soc,temperature_K,temperature_rise_K,charge_C,dc_net_J,dc_draw_J,dc_return_J,ohmic_J,thermal_boundary_J";
    for (const auto* owner : heatOwners)
        out << ",heat_" << owner << "_J";
    for (const auto* name : mechanicsNames)
        out << ',' << name;
    out << ",normal_fl_N,normal_fr_N,normal_rl_N,normal_rr_N,mechanical_residual_J,mechanical_delta_energy_J,energy_total_J,energy_anchor_J,c_fl_m,c_fr_m,c_rl_m,c_rr_m,snapshot_sha256\n";
}

void sample(std::ostream& out, const app::PrototypeSnapshot& snap, const p::PrototypeDynamics& mechanical,
            double ambient, const f::FullStage& stage) {
    const auto& b = snap.electrical();
    const auto& t = snap.thermal();
    require(snap.timeS() == b.timeS && snap.timeS() == t.timeS &&
            snap.mechanical().configurationSha256 == mechanical.configurationSha256(), "state not at common time or identity");
    out << snap.acceptedSteps() << ',' << snap.timeS() << ',' << b.soc << ',' << t.temperatureK << ','
        << t.temperatureK - ambient << ',' << b.chargeOutC << ',' << b.dcNetJ << ',' << b.dcDrawJ << ','
        << b.dcReturnJ << ',' << b.ohmicLossJ << ',' << snap.thermalBoundaryHeatJ();
    for (const auto* name : heatOwners) {
        const auto heat = t.portHeatJ.find(name);
        out << ',' << (heat == t.portHeatJ.end() ? 0. : heat->second);
    }
    for (double value : snap.mechanical().y)
        out << ',' << value;
    for (double normal : stage.normalLoadN)
        out << ',' << normal;
    out << ',' << stage.energyResidualJ << ',' << stage.energyJ - snap.mechanical().E0J << ',' << stage.energyJ << ',' << snap.mechanical().E0J;
    for (double c : stage.kinematics.cM) out << ',' << c;
    out << ',' << snap.sha256() << '\n';
}

#include "joint_trace.inc"

// Assumed numerical stress case. No measured pack/cooling parameters.
app::PrototypeSessionDefinition transientDefinition() {
    auto config = definition();
    config.thermal->id = "assumed-a5-fast-thermal-node";
    config.thermal->heatCapacityJPerK = 1.;
    config.thermal->heatTransferCoefficientWPerK = 5000.;
    config.thermal->continuousTemperatureK = 340.;
    config.thermal->peakPowerW = 2500.;
    config.thermalInitial.temperatureK = 322.;
    config.battery->id = "assumed-a5-temperature-coupled-cell";
    config.battery->capacityC = 1.5;
    config.battery->resistanceTemperatureK = {300., 330.};
    config.battery->temperatureK = {300., 330.};
    config.battery->resistanceOhm = {.03, .03, .45, .45};
    return config;
}

unsigned variant = 0;
void run(unsigned divisor, const fs::path& outputDir, std::ostream& trialOut) {
    const std::string level = divisor == 1 ? "h" : "h" + std::to_string(divisor);
    auto config = transientDefinition();
    config.thermal->heatCapacityJPerK = 12.;
    config.thermal->heatTransferCoefficientWPerK = 2500.;
    config.battery->capacityC = .62;
    config.battery->resistanceOhm = {.03, .03, .75, .75};
    // Prescribed front-wheel pulse is an explicit external mechanical port;
    // the EDU and its battery remain on the rear axle.
    auto& program = *config.mechanical.program;
    for (unsigned j = 0; j < 2; ++j) {
        auto& drive = program.wheels[j].driveTorqueNm;
        drive = {};
        drive.kind = f::FunctionKind::SinePowerPulse;
        drive.amplitude = 500. - 100. * j;
        drive.startS = 0.;
        drive.durationS = .024;
        drive.power = 2;
        const auto key = "wheels[" + std::to_string(j) + "].driveTorqueNm.";
        program.quantitySources.erase(key + "constant");
        for (const auto& [suffix, unit] : {std::pair{"amplitude","N*m"}, {"startS","s"}, {"durationS","s"}, {"power","1"}})
            program.quantitySources[key + suffix] = source(unit);
    }
    if (variant >= 1 && variant <= 7) {
        const auto params = std::array{
            std::array{500.,400.,.024,20.,20.,.2},
            std::array{630.,510.,.024,20.,20.,.2},
            std::array{620.,510.,.023,19.8,20.2,.2},
            std::array{800.,670.,.029,20.,20.,.35},
            std::array{500.,400.,.026,20.8,20.7,.2},
            std::array{420.,350.,.022,19.1,19.4,.35},
            std::array{700.,570.,.021,20.4,20.6,.22},
            std::array{550.,480.,.026,20.2,20.4,.45},
        }.at(variant);
        for (unsigned j=0; j<2; ++j) {
            program.wheels[j].driveTorqueNm.amplitude = params[j];
            program.wheels[j].driveTorqueNm.durationS = params[2];
            config.initial.v[10+j].value = params[3+j];
        }
        config.initial.v[5].value = params[5];
    }
    config.stepS = sampleStep;
    config.endTimeS = horizon;
    const double ambient = config.thermal->boundaryTemperatureK;
    auto& solver = config.mechanical.solver.value();
    solver.initialInternalStepS = solver.maxInternalStepS = (variant == 8 ? .00025 : .004) / divisor;
    solver.resolutionDivisor = divisor;
    const p::PrototypeDynamics mechanical(config.mechanical);
    app::PrototypeInteractiveSession session(app::preparePrototype(std::move(config)), 5);
    const auto& identity = session.identity();
    std::ofstream out(outputDir / (level + ".csv"));
    out.exceptions(std::ios::failbit | std::ios::badbit);
    out << std::setprecision(17);
    sampleHeader(out);
    session.start();
    const auto initial = session.state().snapshot;
    const auto initialStage = mechanical.evaluate(initial->mechanical(), "joint-A5-initial-loads");
    sample(out, *initial, mechanical, ambient, initialStage);
    for (unsigned publicStep = 1; publicStep <= 4; ++publicStep) {
        const auto before = session.state().snapshot;
        const auto token = session.stepToken();
        require(token.targetTimeS == publicStep * sampleStep, "public comparison grid changed");
        const auto solved = session.evaluateStep(token);
        require(session.state().snapshot == before, "evaluation published before commit");
        session.commitStep(solved);
        const auto after = session.state().snapshot;
        require(after->timeS() == token.targetTimeS && after->acceptedSteps() == publicStep, "commit did not reach grid");
        observeTrialAndSample(trialOut, out, level, session, solved, *after, mechanical, ambient);
    }
    require(session.state().phase == app::PrototypeSessionPhase::Completed && session.state().recordingComplete &&
            session.state().recordedSamples == 5 && session.journal().sealed(), "public recording incomplete");
    std::ofstream journal(outputDir / (level + "-journal.csv"), std::ios::binary);
    journal.exceptions(std::ios::failbit | std::ios::badbit);
    journal << session.journal().bytes();
    for (const auto& recorded : session.journal().samples()) {
        const auto decoded = app::PrototypeSnapshot::fromCanonicalBytes(recorded->canonicalBytes());
        require(decoded->canonicalBytes() == recorded->canonicalBytes() && decoded->sha256() == recorded->sha256() &&
                decoded->solverTrace() == recorded->solverTrace(), "joint trace did not survive canonical journal decoding");
    }
    const auto last = session.state().snapshot;
    require(last->electrical().soc < initial->electrical().soc && last->thermal().temperatureK < initial->thermal().temperatureK &&
            last->mechanical().y[28] > 0, "fixture failed to exercise all three states");
    std::cerr << "level=" << level << " integrator=" << identity.integrator << " session_sha256="
              << identity.canonicalSha256 << " mechanical_sha256=" << identity.mechanicalSha256
              << " electrical_sha256=" << identity.electricalSha256 << " thermal_sha256=" << identity.thermalSha256
              << " initial_sha256=" << identity.initialSnapshotSha256 << " capability_sha256="
              << identity.capabilitySha256 << " source_sha256=" << identity.sourceSha256
              << " public_points=5 horizon_s=" << identity.endTimeS << " terminal=completed\n";
}
}  // namespace

#ifndef TASK16_ROLLBACK_DRIVER
int main(int argc, char** argv) {
    try {
        require(argc == 3 && fs::is_directory(argv[1]), "requires a preexisting empty output directory");
        const fs::path outputDir(argv[1]);
        variant = std::stoul(argv[2]);
        std::ofstream trialOut(outputDir / "actual-step-history.csv");
        trialOut.exceptions(std::ios::failbit | std::ios::badbit);
        trialOut << std::setprecision(17);
        std::cerr << std::setprecision(17);
        trialHeader(trialOut);
        for (unsigned divisor : {1u, 2u, 4u})
            run(divisor, outputDir, trialOut);
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
#endif
