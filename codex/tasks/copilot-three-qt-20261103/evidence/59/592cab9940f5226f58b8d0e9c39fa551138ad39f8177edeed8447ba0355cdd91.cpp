#include "vehicle/workbench_session.hpp"
#include "vehicle/dynamic_application.hpp"
#include "vehicle/csv_writer.hpp"
#include "vehicle/extended_csv.hpp"
#include "dynamic_config.hpp"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <iterator>
#include <limits>
#include <thread>
#include <type_traits>

namespace {
using namespace vehicle;
using namespace vehicle::app;
namespace fs = std::filesystem;
namespace json = vehicle::dynamic_io;
fs::path evidence;
std::ofstream assertions;
std::size_t checks = 0, compared = 0;
double maximumDifference = 0;
void check(bool ok, const std::string& text) {
    ++checks;
    if (!ok)
        throw std::runtime_error(text);
}
void passed(const char* name) {
    assertions << name << "\tPASS\t" << checks << '\n';
    assertions.flush();
    std::cout << "PASS " << name << '\n';
}
std::string read(const fs::path& file) {
    std::ifstream in(file, std::ios::binary);
    check(bool(in), "cannot read artifact: " + file.string());
    return {std::istreambuf_iterator<char>(in), {}};
}
void write(const fs::path& file, const std::string& text) {
    std::ofstream out(file, std::ios::binary);
    out.exceptions(std::ios::failbit | std::ios::badbit);
    out << text;
    out.close();
}
template <class F>
void rejects(WorkbenchErrorCode code, F action) {
    try {
        action();
    } catch (const WorkbenchError& e) {
        check(e.code() == code, "incorrect typed rejection: " + std::string(e.what()));
        check(!std::string(e.what()).empty(), "empty typed diagnostic");
        return;
    }
    throw std::runtime_error("expected typed session rejection");
}
void send(WorkbenchSession& s, WorkbenchCommand command) {
    const auto f = s.snapshot();
    s.command(f->lastCommandSequence + 1, command, f->generation, f->acceptedStep);
}
RunRequest request(bool extended, Powertrain power = Powertrain::Combustion, double grade = 0) {
    RunRequest r;
    r.extendedModel = extended;
    r.config.powertrain = power;
    r.config.durationS = .0135;
    r.config.roadGrade = grade;
    r.extended = assumedExtendedDemo(power);
    r.extended.base = r.config;
    return r;
}
const DynamicFuelAvailable& fuelState(const ExtendedSnapshot& s) {
    return *std::get<std::shared_ptr<const DynamicFuelAvailable>>(s.fuel);
}
std::vector<double> values(const Snapshot& s) {
    return {s.timeS, s.positionM, s.speedMps, s.accelerationMps2,
            s.driveForceN, s.brakeForceN, s.aeroForceN, s.rollingForceN,
            s.normalForceN, s.gravityForceN, s.shaftSpeedRadS, s.shaftTorqueNm,
            s.wheelAngleRad, s.mechanicalPowerW, s.kineticEnergyJ, s.workJ,
            s.dissipatedEnergyJ, s.energyResidualJ, s.roadGrade, s.roadAngleRad,
            s.worldXPositionM, s.worldZPositionM, s.gravityAlongRoadForceN,
            s.potentialEnergyJ, s.domainReactionN};
}
std::vector<double> values(const ExtendedSnapshot& s) {
    auto v = values(s.motion);
    const auto add = [&](double x) { v.push_back(x); };
#define ADD(F) add(static_cast<double>(s.F))
    ADD(engineThermalAndBoostSupported);
    ADD(relativeAirSpeedMps);
    ADD(airDensityKgM3);
    ADD(gear);
    ADD(gearIndexApplicable);
    ADD(shiftPhase);
    ADD(boostFraction);
    ADD(engineTemperatureK);
    ADD(engineHeatInputW);
    ADD(engineCoolingW);
    ADD(engineTorqueFactor);
    ADD(sourcePowerW);
    ADD(driveTorqueNm);
    ADD(engineBrakeTorqueNm);
    ADD(frontDriveTorqueFraction);
    ADD(slipEnergyJ);
    ADD(brakeEnergyJ);
    ADD(rollingEnergyJ);
    ADD(engineBrakeEnergyJ);
    ADD(aeroWorkJ);
    ADD(sourceWorkJ);
    ADD(wheelKineticEnergyJ);
    ADD(mechanicalEnergyResidualJ);
    ADD(tireHeatInputJ);
    ADD(tireCoolingJ);
    ADD(engineHeatInputJ);
    ADD(engineCoolingJ);
    ADD(thermalEnergyResidualJ);
    ADD(domainReactionN);
    ADD(lateralVelocityMps);
    ADD(yawRateRadS);
    ADD(lateralAccelerationMps2);
    ADD(pathRadiusM);
    ADD(headingRad);
    ADD(lateralPositionM);
    ADD(worldXPositionM);
    ADD(steerAngleRad);
    ADD(internalSubsteps);
#undef ADD
    for (const auto& a : s.axles) {
#define ADD(F) add(a.F)
        ADD(wheelSpeedRadS);
        ADD(wheelAngleRad);
        ADD(longitudinalForceN);
        ADD(normalForceN);
        ADD(leftNormalForceN);
        ADD(rightNormalForceN);
        ADD(slipRatio);
        ADD(slipVelocityMps);
        ADD(slipPowerW);
        ADD(tireTemperatureK);
        ADD(effectiveFriction);
        ADD(driveTorqueNm);
        ADD(engineBrakeTorqueNm);
        ADD(brakeTorqueNm);
        ADD(rollingTorqueNm);
        ADD(tireHeatInputW);
        ADD(tireCoolingW);
#undef ADD
    }
    if (std::holds_alternative<std::shared_ptr<const DynamicFuelAvailable>>(s.fuel)) {
        const auto& f = fuelState(s);
#define ADD(F) add(static_cast<double>(f.F))
        ADD(initialFuelKg);
        ADD(remainingFuelKg);
        ADD(consumedFuelKg);
        ADD(accessoryEnergyJ);
        ADD(transmissionLossJ);
        ADD(shaftWorkJ);
        ADD(engineWorkJ);
        ADD(rearNetWorkJ);
        ADD(intervalBeginS);
        ADD(intervalEndS);
        ADD(generation);
        ADD(rejectedTrials);
        ADD(stageEvaluations);
        ADD(minimumInternalStepS);
        ADD(coverage);
#undef ADD
        const auto& p = f.endpoint.mechanical;
        add(p.shaftPowerW);
        add(p.shaftTorqueNm);
        add(p.shaftOmegaRadS);
        add(p.rearPowerW);
        add(p.rearTorqueNm);
        add(p.frontTransmissionTorqueNm);
        add(std::get<fuel::AvailableFuel>(f.endpoint.fuel).fuelRateKgS);
        for (const auto& trial : f.audit) {
            add(trial.beginS);
            add(trial.hS);
            add(trial.error);
            add(trial.accepted);
            for (const auto& stage : trial.stages) {
                add(stage.timeS);
                add(stage.speedMps);
                add(stage.rearOmegaRadS);
                add(stage.fuelRateKgS);
                for (double d : stage.derivatives)
                    add(d);
            }
            for (double d : trial.fifthIncrement)
                add(d);
            for (double d : trial.fourthIncrement)
                add(d);
        }
    }
    return v;
}
void compare(const std::vector<double>& actual, const std::vector<double>& expected,
             std::size_t step, std::ofstream& out) {
    check(actual.size() == expected.size(), "native sample projection width mismatch");
    for (std::size_t i = 0; i < actual.size(); ++i) {
        check(std::isfinite(actual[i]) && std::isfinite(expected[i]), "nonfinite sample comparison");
        const double d = std::abs(actual[i] - expected[i]) / std::max({1., std::abs(actual[i]), std::abs(expected[i])});
        maximumDifference = std::max(maximumDifference, d);
        ++compared;
        out << step << '\t' << i << '\t' << actual[i] << '\t' << expected[i] << '\t' << d << '\n';
        check(d <= 1e-6, "normalized native/application sample difference exceeds 1e-6");
    }
}
const WorkbenchQuantity& quantity(const WorkbenchSideSnapshot& s, const std::string& name) {
    const auto i = std::find_if(s.quantities.begin(), s.quantities.end(), [&](const auto& q) { return q.name == name; });
    check(i != s.quantities.end(), "missing explanatory quantity: " + name);
    return *i;
}
void parity() {
    for (bool extended : {false, true})
        for (auto power : {Powertrain::Combustion, Powertrain::Electric})
            for (double grade : {0., .1, -.1}) {
                const auto r = request(extended, power, grade);
                const std::string name = std::string(extended ? "extended" : "legacy") +
                                         (power == Powertrain::Electric ? "-ev" : "-ice") + (grade == 0 ? "-flat" : grade > 0 ? "-up"
                                                                                                                              : "-down");
                WorkbenchSession s(32);
                s.prepare(1, {r, "SI"});
                auto original = s.snapshot();
                send(s, WorkbenchCommand::Start);
                while (s.snapshot()->status == WorkbenchStatus::Running)
                    send(s, WorkbenchCommand::Advance);
                const auto frames = s.journal(0, 32);
                check(frames.size() == 15 && s.snapshot()->status == WorkbenchStatus::Completed, "short final public step parity");
                const auto application = evidence / "happy" / (name + "-application.csv");
                const auto session = evidence / "happy" / (name + "-session.csv");
                runToCsv(r, application);
                if (extended) {
                    storage::ExtendedCsvWriter csv(session, r.extended);
                    for (const auto& frame : frames)
                        csv.write(*frame->sides[0].extended);
                    csv.close();
                } else {
                    storage::CsvWriter csv(session, r.config);
                    for (const auto& frame : frames)
                        csv.write(frame->sides[0].motion);
                    csv.close();
                }
                check(read(application) == read(session), "all serialized application/session columns must agree exactly");
                check(original->acceptedStep == 0 && original->sides[0].motion.timeS == 0, "immutable initial snapshot changed");
                check(!s.snapshot()->durable && s.snapshot()->scientificStatus == "unvalidated", "unpersisted run presented as confirmed");
                const auto& side = frames.back()->sides[0];
                const auto& spatial = side.spatial;
                check(spatial.positionM[0] == (extended && side.motion.roadGrade == 0 ? side.extended->worldXPositionM : side.motion.worldXPositionM) &&
                          spatial.positionM[2] == side.motion.worldZPositionM,
                      "spatial reference differs from native CG path");
                double quaternionNorm = 0;
                for (double v : spatial.quaternionWxyz)
                    quaternionNorm += v * v;
                check(std::abs(quaternionNorm - 1) < 1e-12, "native body-to-world orientation is not unit");
                check(spatial.forces.size() == 3, "only resolved CG-reference projections may be published");
                const auto& gravity = spatial.forces[0];
                check(gravity.name == "gravityWorldZForceN" && gravity.pointM == spatial.positionM &&
                          gravity.vectorN == std::array<double, 3>{0, 0, side.motion.gravityForceN},
                      "gravity projection lost its actual native point/load");
                const auto& contact = quantity(side, extended ? "frontContactForceN" : "driveForceN");
                check(contact.value && !contact.point && !contact.pointUnavailableReason.empty(), "unresolved contact point invented");
                check(!quantity(side, "aeroForceZ").value && !quantity(side, "aeroForceZ").unavailableReason.empty(), "unsupported 3D force became zero");
                check(!quantity(side, "fuelConsumedKg").value, "demo fuel invented");
                if (extended && power == Powertrain::Electric)
                    check(!quantity(side, "engineTemperatureK").value, "EV engine thermal state invented");
                send(s, WorkbenchCommand::Reset);
                check(s.snapshot()->generation == original->generation + 1 && s.retainedSamples() == 1, "reset public generation/journal");
            }
    passed("single_application_csv_parity_12_model_power_grade_cases");
    auto rate = json::parse(read(fs::path(VEHICLE_DYNAMIC_DATA) / "dynamic-d1.json"));
    const auto identities = [&](auto&& self, json::Json& value) -> void {
        if (value.kind == json::Json::Kind::Object)
            for (auto& [key, child] : value.object) {
                if (key == "applicableIdentity")
                    child = json::Json::string(json::genericRateIdentity);
                else
                    self(self, child);
            }
    };
    identities(identities, rate);
    rate.object["schema"] = json::Json::string(json::rateConfigSchema);
    auto& model = rate.object["fuelModel"];
    auto map = model.object.at("bsfc");
    model.object.erase("bsfc");
    map.object.erase("bsfcKgJ");
    map.object["fuelRateKgS"] = json::Json::list({json::Json::number(.001), json::Json::number(.002), json::Json::number(.003), json::Json::number(.005)});
    map.object["source"].object["originalUnits"] = json::Json::string("rad/s;N*m;K;kg/s");
    map.object["source"].object["siUnits"] = json::Json::string("rad/s;N*m;K;kg/s");
    model.object["directRate"] = std::move(map);
    const auto rateInput = evidence / "happy" / "dynamic-direct-rate.json";
    write(rateInput, json::compact(rate));
    for (const auto& input : {fs::path(VEHICLE_DYNAMIC_DATA) / "dynamic-d1.json", fs::path(VEHICLE_DYNAMIC_DATA) / "dynamic-d2.json", rateInput}) {
        auto prepared = prepareDynamic(input);
        const auto reference = runDynamicToMemory(prepared.configuration(), 256);
        check(reference.execution == RunStatus::Completed && reference.recording == MemoryRecordingStatus::Complete, "application memory reference incomplete");
        WorkbenchSession s(256);
        s.prepare(1, {DynamicWorkbenchInput{input, 0}, "SI"});
        const auto initial = s.snapshot();
        std::ofstream out(evidence / "happy" / (input.filename().string() + "-samples.tsv"));
        out.exceptions(std::ios::badbit | std::ios::failbit);
        out << std::setprecision(17) << "step\tcolumn\tsession\tapplication\tnormalized_difference\n";
        compare(values(*s.snapshot()->sides[0].extended), values(reference.samples[0]), 0, out);
        for (std::size_t i = 1; i < reference.samples.size(); ++i) {
            if (i % 3 == 0) {
                send(s, WorkbenchCommand::Resume);
                send(s, WorkbenchCommand::Advance);
                if (s.snapshot()->status == WorkbenchStatus::Running)
                    send(s, WorkbenchCommand::Pause);
            } else
                send(s, WorkbenchCommand::SingleStep);
            compare(values(*s.snapshot()->sides[0].extended), values(reference.samples[i]), i, out);
        }
        check(s.snapshot()->status == WorkbenchStatus::Completed && s.retainedSamples() == reference.samples.size(), "dynamic exact complete journal");
        check(s.snapshot()->modelVersion == dynamicContract(prepared.configuration()).version, "dynamic model identity lost");
        check(!quantity(s.snapshot()->sides[0], "engineTemperatureK").value &&
                  !quantity(s.snapshot()->sides[0], "chemicalEnergyResidualJ").value,
              "dynamic unavailable state fabricated");
        check(initial->sides[0].extended->motion.timeS == 0 && fuelState(*initial->sides[0].extended).generation == 0, "immutable fuel snapshot mutated");
        send(s, WorkbenchCommand::Reset);
        compare(values(*s.snapshot()->sides[0].extended), values(reference.samples[0]), 0, out);
        check(s.snapshot()->dynamicIdentity->rawSha256 == prepared.identity().rawSha256, "dynamic frozen source identity changed on reset");
    }
    passed("dynamic_d1_d2_direct_rate_all_public_samples_and_stage_audit_parity");
    for (bool extended : {false, true})
        for (auto power : {Powertrain::Electric, Powertrain::Combustion}) {
            PairRequest r;
            r.common = request(extended, power, .1);
            r.dragAreaAM2 = .4;
            r.dragAreaBM2 = .9;
            PairedExperiment reference(r);
            WorkbenchSession s(32);
            s.prepare(1, {r, "SI"});
            std::ofstream out(evidence / "happy" / (std::string("pair-") + (extended ? "extended" : "legacy") + (power == Powertrain::Electric ? "-ev.tsv" : "-ice.tsv")));
            out << std::setprecision(17);
            for (std::size_t i = 0; i < 15; ++i) {
                const auto f = s.snapshot();
                if (extended) {
                    compare(values(*f->sides[0].extended), values(*reference.frame().extendedA), i, out);
                    compare(values(*f->sides[1].extended), values(*reference.frame().extendedB), i, out);
                } else {
                    compare(values(f->sides[0].motion), values(reference.frame().a), i, out);
                    compare(values(f->sides[1].motion), values(reference.frame().b), i, out);
                }
                if (i != 14) {
                    reference.step();
                    send(s, WorkbenchCommand::SingleStep);
                }
            }
        }
    passed("paired_legacy_extended_both_powertrains_every_public_sample");
}
void lifecycleAndValidation() {
    for (int model = 0; model < 3; ++model) {
        WorkbenchSession s(32);
        WorkbenchRequest r{request(model == 1), "SI"};
        if (model == 2)
            r.input = DynamicWorkbenchInput{fs::path(VEHICLE_DYNAMIC_DATA) / "dynamic-d1.json", 0};
        s.prepare(1, r);
        send(s, WorkbenchCommand::Start);
        const auto running = s.snapshot();
        rejects(WorkbenchErrorCode::InvalidTransition, [&] { send(s, WorkbenchCommand::Reset); });
        check(s.snapshot() == running, "running reset rejection mutated state");
        send(s, WorkbenchCommand::Pause);
        const auto paused = s.snapshot();
        const auto journal = s.journal(0, 32);
        std::this_thread::sleep_for(std::chrono::milliseconds(5));
        for (int i = 0; i < 1000; ++i)
            check(s.snapshot() == paused, "render read advanced/recreated state");
        rejects(WorkbenchErrorCode::InvalidTransition, [&] { send(s, WorkbenchCommand::Advance); });
        check(s.snapshot() == paused && s.journal(0, 32) == journal, "paused advance changed accepted journal");
        send(s, WorkbenchCommand::SingleStep);
        const auto first = s.snapshot();
        check(first->acceptedStep == 1 && first->status == WorkbenchStatus::Paused, "manual public step not safe");
        if (model == 2) {
            const auto& side = first->sides.front();
            check(side.acceptedRecording.has_value() && side.acceptedRecording->motion.status == RunStatus::Running,
                  "manual accepted result was not captured before actual control pause");
            check(values(*side.extended) == values(*side.acceptedRecording), "recording capture changed physics/fuel/heat");
            check(&fuelState(*side.extended) == &fuelState(*side.acceptedRecording), "capture recomputed fuel state");
        }
        rejects(WorkbenchErrorCode::StaleSequence, [&] { s.command(first->lastCommandSequence, WorkbenchCommand::SingleStep, first->generation, 0); });
        rejects(WorkbenchErrorCode::StaleStep, [&] { s.command(first->lastCommandSequence + 1, WorkbenchCommand::SingleStep, first->generation, 0); });
        rejects(WorkbenchErrorCode::StaleGeneration, [&] { s.command(first->lastCommandSequence + 1, WorkbenchCommand::SingleStep, first->generation - 1, 1); });
        check(s.snapshot() == first && s.retainedSamples() == 2, "duplicate/stale delivery advanced twice");
        auto invalid = r;
        invalid.units = "km/h";
        rejects(WorkbenchErrorCode::InvalidUnits, [&] { s.prepare(first->lastCommandSequence + 1, invalid); });
        auto nan = request(false);
        nan.config.massKg = std::numeric_limits<double>::quiet_NaN();
        rejects(WorkbenchErrorCode::InvalidInput, [&] { s.prepare(first->lastCommandSequence + 1, {nan, "SI"}); });
        rejects(WorkbenchErrorCode::UnsupportedCombination, [&] { s.prepare(first->lastCommandSequence + 1, {DynamicWorkbenchInput{fs::path(VEHICLE_DYNAMIC_DATA) / "dynamic-d1.json", .1}, "SI"}); });
        PairRequest unsupported;
        unsupported.common.frozenOptions = {{"--model", "dynamic"}};
        rejects(WorkbenchErrorCode::UnsupportedCombination, [&] { s.prepare(first->lastCommandSequence + 1, {unsupported, "SI"}); });
        unsupported.common = request(true);
        unsupported.common.extended.crossWindMps = 1;
        rejects(WorkbenchErrorCode::UnsupportedCombination, [&] { s.prepare(first->lastCommandSequence + 1, {unsupported, "SI"}); });
        auto grade = request(true, Powertrain::Combustion, .1);
        grade.extended.steerAngleRad = .01;
        rejects(WorkbenchErrorCode::UnsupportedCombination, [&] { s.prepare(first->lastCommandSequence + 1, {grade, "SI"}); });
        check(s.snapshot() == first && s.retainedSamples() == 2 && s.journal(0, 32).back() == first, "invalid input changed accepted journal");
        send(s, WorkbenchCommand::Resume);
        send(s, WorkbenchCommand::Advance);
        send(s, WorkbenchCommand::Cancel);
        check(s.snapshot()->status == WorkbenchStatus::Cancelled && s.snapshot()->acceptedStep == 2, "cancel unsafe public boundary");
        rejects(WorkbenchErrorCode::InvalidTransition, [&] { send(s, WorkbenchCommand::Resume); });
        const auto cancelled = s.snapshot();
        send(s, WorkbenchCommand::Reset);
        check(s.snapshot()->acceptedStep == 0 && s.snapshot()->generation == cancelled->generation + 1 && s.retainedSamples() == 1 && first->acceptedStep == 1, "reset stale snapshot/history safety");
    }
    passed("pause_clock_stationary_invalid_units_nan_dynamic_grade_duplicates_no_journal_mutation");
}
void failures() {
    auto j = json::parse(read(fs::path(VEHICLE_DYNAMIC_DATA) / "dynamic-d1.json"));
    j.object["inventory"].object["fuelKg"] = json::Json::number(1e-15);
    auto input = evidence / "failure" / "insufficient-fuel.json";
    write(input, json::compact(j));
    WorkbenchSession s(32);
    s.prepare(1, {DynamicWorkbenchInput{input, 0}, "SI"});
    const auto before = s.snapshot();
    rejects(WorkbenchErrorCode::ExecutionFailed, [&] { send(s, WorkbenchCommand::SingleStep); });
    check(s.snapshot()->status == WorkbenchStatus::Failed && !s.snapshot()->diagnostic.empty() && s.retainedSamples() == 1 && s.journal(0, 32).front() == before, "fuel rejection altered journal");
    check(&fuelState(*s.snapshot()->sides[0].extended) == &fuelState(*before->sides[0].extended), "fuel rejection committed inventory");
    write(evidence / "failure" / "fuel-rejection.txt", s.snapshot()->diagnostic);
    send(s, WorkbenchCommand::Reset);
    j = json::parse(read(fs::path(VEHICLE_DYNAMIC_DATA) / "dynamic-d1.json"));
    auto& chassis = j.object["chassis"].object;
    chassis["cgHeightM"] = json::Json::number(.4);
    chassis["steerAngleRad"] = json::Json::number(.8);
    for (const char* key : {"frontCorneringStiffnessNPerRad", "rearCorneringStiffnessNPerRad"})
        chassis["lateralAssumed"].object[key] = json::Json::number(1e6);
    j.object["initial"].object["lateral"].object["lateralVelocityMps"] = json::Json::number(3.2);
    input = evidence / "failure" / "contact.json";
    write(input, json::compact(j));
    s.prepare(s.snapshot()->lastCommandSequence + 1, {DynamicWorkbenchInput{input, 0}, "SI"});
    send(s, WorkbenchCommand::Start);
    for (int i = 0; i < 3; ++i)
        send(s, WorkbenchCommand::Advance);
    const auto accepted = s.snapshot();
    const auto journal = s.journal(0, 32);
    check(fuelState(*accepted->sides[0].extended).consumedFuelKg > 0, "regression needs real accepted fuel/energy prefix");
    rejects(WorkbenchErrorCode::ExecutionFailed, [&] { send(s, WorkbenchCommand::Advance); });
    check(s.snapshot()->diagnostic.find("NonPositiveWheelLoad") != std::string::npos && s.snapshot()->diagnostic.find("RK4 k4") != std::string::npos, "wrong contact failure phase");
    check(s.journal(0, 32) == journal && s.snapshot()->acceptedStep == 3 && values(*s.snapshot()->sides[0].extended) == values(*accepted->sides[0].extended) &&
              &fuelState(*s.snapshot()->sides[0].extended) == &fuelState(*accepted->sides[0].extended),
          "rejected public candidate committed fuel, heat, losses or motion");
    write(evidence / "failure" / "contact-rejection.txt", s.snapshot()->diagnostic);
    passed("fuel_inventory_and_post_fuel_contact_rejection_atomicity");
    // Two real extended candidates: A can complete this step while B exits the
    // thermal domain. Neither side may be published after B fails.
    auto r = request(true, Powertrain::Electric);
    r.extended.base.durationS = 2;
    r.extended.base.throttle = 1;
    r.extended.base.wheelRadiusM = .1;
    r.extended.tireHeatCapacityJPerK = 100;
    r.extended.initialTireTemperatureK = 473.15;
    PairRequest pair;
    pair.common = r;
    pair.dragAreaAM2 = 0;
    pair.dragAreaBM2 = 1;
    WorkbenchSession p(4096);
    p.prepare(1, {pair, "SI"});
    bool failed = false;
    for (int i = 0; i < 2000; ++i) {
        auto old = p.snapshot();
        try {
            send(p, WorkbenchCommand::SingleStep);
        } catch (const WorkbenchError& error) {
            check(error.code() == WorkbenchErrorCode::ExecutionFailed, "unexpected pair failure");
            check(p.snapshot()->acceptedStep == old->acceptedStep && p.journal(0, 4096).back() == old &&
                      values(*p.snapshot()->sides[0].extended) == values(*old->sides[0].extended) &&
                      values(*p.snapshot()->sides[1].extended) == values(*old->sides[1].extended),
                  "half-pair public commit");
            write(evidence / "failure" / "pair-thermal-rejection.txt", p.snapshot()->diagnostic);
            failed = true;
            break;
        }
    }
    check(failed, "pair thermal rejection not reached");
    passed("paired_public_candidate_thermal_rejection_atomicity");
}
void boundedHistory() {
    WorkbenchSession s(4);
    auto r = request(false);
    r.config.durationS = 600;
    s.prepare(1, {r, "SI"});
    send(s, WorkbenchCommand::Start);
    for (int i = 0; i < 3; ++i)
        send(s, WorkbenchCommand::Advance);
    const auto full = s.snapshot();
    rejects(WorkbenchErrorCode::CapacityExceeded, [&] { send(s, WorkbenchCommand::Advance); });
    check(s.snapshot() == full && s.retainedSamples() == 4, "full window advanced/dropped sample");
    const auto held = s.journal(0, 2);
    s.releaseJournalPrefix(full->generation, 1);
    rejects(WorkbenchErrorCode::StaleStep, [&] { s.journal(0, 1); });
    rejects(WorkbenchErrorCode::StaleStep, [&] { s.releaseJournalPrefix(full->generation, 4); });
    rejects(WorkbenchErrorCode::StaleGeneration, [&] { s.releaseJournalPrefix(full->generation + 1, 2); });
    for (int i = 0; i < 1000; ++i) {
        const auto page = s.journal(s.snapshot()->acceptedStep - 1, 2);
        check(page.size() == 2 && page.back() == s.snapshot(), "bounded exact journal pagination");
        s.releaseJournalPrefix(s.snapshot()->generation, s.snapshot()->acceptedStep - 1);
        send(s, WorkbenchCommand::Advance);
        check(s.retainedSamples() == 2, "backend accumulates released history");
    }
    check(held.front()->acceptedStep == 0 && held.back()->acceptedStep == 1 && s.snapshot()->acceptedStep == 1003, "released immutable prefix changed");
    write(evidence / "happy" / "bounded-history.txt", "capacity=4; duration=600s; step=0.001s; accepted=1003; retained=2; no automatic drops; caller explicitly releases confirmed prefix; full 600s performance not measured\n");
    // Pair assembly has no old complete-recorder row limit. Only the native
    // domain and the explicit retained window constrain this session.
    PairRequest pair;
    pair.common = request(true);
    pair.common.extended.base.durationS = 600;
    WorkbenchSession p(4);
    p.prepare(1, {pair, "SI"});
    check(p.snapshot()->sides.size() == 2, "600s pair silently limited by old recorder capacity");
    passed("bounded_window_backpressure_explicit_prefix_release_no_600s_admission_cap");
}
} // namespace
int main(int argc, char** argv) {
    try {
        check(argc == 2, "artifact directory required");
        evidence = fs::absolute(argv[1]);
        fs::create_directories(evidence / "happy");
        fs::create_directories(evidence / "failure");
        assertions.open(evidence / "assertions.tsv");
        assertions.exceptions(std::ios::badbit | std::ios::failbit);
        assertions << "scenario\tverdict\tcumulative_assertions\n";
        static_assert(std::is_same_v<decltype(std::declval<const WorkbenchSession&>().snapshot()), std::shared_ptr<const WorkbenchSnapshot>>);
        parity();
        lifecycleAndValidation();
        failures();
        boundedHistory();
        std::ofstream summary(evidence / "summary.txt");
        summary.exceptions(std::ios::badbit | std::ios::failbit);
        summary << "PASS workbench.session\nassertions=" << checks << "\nnumericComparisons=" << compared << "\nmaximumNormalizedDifference=" << maximumDifference << "\nscientificStatus=unvalidated\ndurable=false\n";
        std::cout << "PASS workbench.session assertions=" << checks << " numericComparisons=" << compared << " maxNormalizedDifference=" << maximumDifference << '\n';
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
