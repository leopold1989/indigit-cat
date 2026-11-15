#include "strict_json.hpp"
#include "workbench_recording.hpp"
#include "vehicle/common/io.hpp"
#include "vehicle/workbench_session.hpp"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <numbers>
#include <deque>
#include <iostream>
#include <map>
#include <string_view>
#include <type_traits>
#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <shellapi.h>
#endif

// allow: SIZE_OK — assignment owns this single std-only protocol entry point;
// native physics, lifecycle, JSON parsing and hashing remain in existing libraries.
namespace {
using namespace vehicle;
using namespace vehicle::app;
namespace j = vehicle::dynamic_io;
using J = j::Json;
using Clock = std::chrono::steady_clock;
constexpr std::size_t inputLimit = 65536, outputLimit = 4194304, replayLimit = 16777216;
constexpr const char* legacyProtocol = "workbench-worker-v1";
J object(std::initializer_list<std::pair<const std::string, J>> fields) {
    J out;
    out.object = fields;
    return out;
}
J null() {
    J out;
    out.kind = J::Kind::Null;
    return out;
}
struct ProtocolError : std::runtime_error {
    std::string code;
    ProtocolError(std::string c, const std::string& reason)
        : std::runtime_error(reason), code(std::move(c)) {}
};
[[noreturn]] void fail(const std::string& code, const std::string& reason) {
    throw ProtocolError(code, reason);
}
#ifdef _WIN32
std::vector<std::string> windowsArguments() {
    // Read the original Unicode command line: narrow CRT argv is code-page
    // encoded and MinGW wildcard expansion also consumes the '?' in \\?\ paths.
    int count = 0;
    std::unique_ptr<wchar_t*, decltype(&LocalFree)> wide(CommandLineToArgvW(GetCommandLineW(), &count), LocalFree);
    if (!wide)
        fail("InvalidLaunch", "cannot parse Windows command line");
    std::vector<std::string> arguments;
    for (int i = 0; i < count; ++i) {
        const auto size = WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, wide.get()[i], -1, nullptr, 0, nullptr, nullptr);
        if (!size)
            fail("InvalidLaunch", "launch argument is not valid Unicode");
        std::string text(size, '\0');
        if (WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, wide.get()[i], -1, text.data(), size, nullptr, nullptr) != size)
            fail("InvalidLaunch", "cannot encode launch argument");
        text.pop_back();
        arguments.push_back(std::move(text));
    }
    return arguments;
}
#endif
std::filesystem::path trustedConfigPath(const char* argument) {
    auto path = vehicle::common::utf8Path(argument);
#ifdef _WIN32
    if (path.native().starts_with(L"\\\\?\\"))
        return path;
    // Normalize ordinary Win32 spelling before opting into extended-length I/O.
    // The same owned path is retained for both hashing and native config loading.
    path = std::filesystem::absolute(path).lexically_normal().make_preferred();
    if (path.native().size() < 260)
        return path;
    const auto& native = path.native();
    return std::filesystem::path(native.starts_with(L"\\\\") ? L"\\\\?\\UNC\\" + native.substr(2) : L"\\\\?\\" + native);
#else
    return path;
#endif
}
const char* state(WorkbenchStatus s) {
    switch (s) {
    case WorkbenchStatus::Unprepared:
        return "unprepared";
    case WorkbenchStatus::Ready:
        return "ready";
    case WorkbenchStatus::Running:
        return "running";
    case WorkbenchStatus::Paused:
        return "paused";
    case WorkbenchStatus::Completed:
        return "completed";
    case WorkbenchStatus::Failed:
        return "failed";
    case WorkbenchStatus::Cancelled:
        return "cancelled";
    }
    fail("ExecutionFailed", "unknown native status");
}
const char* model(WorkbenchModel m) {
    switch (m) {
    case WorkbenchModel::Legacy:
        return "legacy";
    case WorkbenchModel::Extended:
        return "extended";
    case WorkbenchModel::Dynamic:
        return "dynamic";
    }
    fail("ExecutionFailed", "unknown native model");
}
const char* code(WorkbenchErrorCode c) {
    switch (c) {
    case WorkbenchErrorCode::InvalidInput:
        return "InvalidInput";
    case WorkbenchErrorCode::InvalidUnits:
        return "InvalidUnits";
    case WorkbenchErrorCode::UnsupportedCombination:
        return "UnsupportedCombination";
    case WorkbenchErrorCode::InvalidTransition:
        return "InvalidTransition";
    case WorkbenchErrorCode::StaleSequence:
        return "StaleSequence";
    case WorkbenchErrorCode::StaleGeneration:
        return "StaleGeneration";
    case WorkbenchErrorCode::StaleStep:
        return "StaleStep";
    case WorkbenchErrorCode::CapacityExceeded:
        return "ResourceExceeded";
    case WorkbenchErrorCode::ExecutionFailed:
        return "ExecutionFailed";
    }
    return "ExecutionFailed";
}
bool identifier(std::string_view id) {
    return !id.empty() && id.size() <= 128 &&
           id.find_first_not_of("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-") == std::string_view::npos;
}
bool digest(std::string_view hash) {
    return hash.size() == 64 && hash.find_first_not_of("0123456789abcdef") == std::string_view::npos;
}
J sampleNumber(double value, WorkbenchModel snapshotModel) {
    auto out = J::number(value);
    if (snapshotModel != WorkbenchModel::Dynamic && value == 0 && std::signbit(value))
        out.text = "-0.0";
    return out;
}
J motion(const Snapshot& s, WorkbenchModel snapshotModel) {
    J out;
#define NUMBER(F) out.object[#F] = sampleNumber(s.F, snapshotModel)
    NUMBER(timeS);
    NUMBER(positionM);
    NUMBER(speedMps);
    NUMBER(accelerationMps2);
    NUMBER(driveForceN);
    NUMBER(brakeForceN);
    NUMBER(aeroForceN);
    NUMBER(rollingForceN);
    NUMBER(normalForceN);
    NUMBER(gravityForceN);
    NUMBER(shaftSpeedRadS);
    NUMBER(shaftTorqueNm);
    NUMBER(wheelAngleRad);
    NUMBER(mechanicalPowerW);
    NUMBER(kineticEnergyJ);
    NUMBER(workJ);
    NUMBER(dissipatedEnergyJ);
    NUMBER(energyResidualJ);
    NUMBER(roadGrade);
    NUMBER(roadAngleRad);
    NUMBER(worldXPositionM);
    NUMBER(worldZPositionM);
    NUMBER(gravityAlongRoadForceN);
    NUMBER(potentialEnergyJ);
    NUMBER(domainReactionN);
#undef NUMBER
    return out;
}
J extended(const ExtendedSnapshot& s, Powertrain power, WorkbenchModel snapshotModel) {
    J out;
#define NUMBER(F) out.object[#F] = sampleNumber(s.F, snapshotModel)
    NUMBER(relativeAirSpeedMps);
    NUMBER(airDensityKgM3);
    NUMBER(sourcePowerW);
    NUMBER(driveTorqueNm);
    NUMBER(engineBrakeTorqueNm);
    NUMBER(frontDriveTorqueFraction);
    NUMBER(slipEnergyJ);
    NUMBER(brakeEnergyJ);
    NUMBER(rollingEnergyJ);
    NUMBER(engineBrakeEnergyJ);
    NUMBER(aeroWorkJ);
    NUMBER(sourceWorkJ);
    NUMBER(wheelKineticEnergyJ);
    NUMBER(mechanicalEnergyResidualJ);
    NUMBER(tireHeatInputJ);
    NUMBER(tireCoolingJ);
    NUMBER(thermalEnergyResidualJ);
    NUMBER(domainReactionN);
    NUMBER(lateralVelocityMps);
    NUMBER(yawRateRadS);
    NUMBER(lateralAccelerationMps2);
    NUMBER(pathRadiusM);
    NUMBER(headingRad);
    NUMBER(lateralPositionM);
    NUMBER(worldXPositionM);
    NUMBER(steerAngleRad);
#undef NUMBER
    out.object["internalSubsteps"] = J::integer(s.internalSubsteps);
    out.object["gearIndexApplicable"] = J::flag(s.gearIndexApplicable);
    out.object["gear"] = s.gearIndexApplicable ? sampleNumber(s.gear, snapshotModel) : null();
    const bool thermal = s.engineThermalAndBoostSupported && power == Powertrain::Combustion;
    out.object["engineThermalAndBoostSupported"] = J::flag(thermal);
    out.object["shiftPhase"] = s.gearIndexApplicable ? sampleNumber(static_cast<int>(s.shiftPhase), snapshotModel) : null();
#define THERMAL(F) out.object[#F] = thermal ? sampleNumber(s.F, snapshotModel) : null()
    THERMAL(boostFraction);
    THERMAL(engineTemperatureK);
    THERMAL(engineHeatInputW);
    THERMAL(engineCoolingW);
    THERMAL(engineTorqueFactor);
    THERMAL(engineHeatInputJ);
    THERMAL(engineCoolingJ);
#undef THERMAL
    std::vector<J> axles;
    for (const auto& a : s.axles) {
        J axle;
#define AXLE(F) axle.object[#F] = sampleNumber(a.F, snapshotModel)
        AXLE(wheelSpeedRadS);
        AXLE(wheelAngleRad);
        AXLE(longitudinalForceN);
        AXLE(normalForceN);
        AXLE(leftNormalForceN);
        AXLE(rightNormalForceN);
        AXLE(slipRatio);
        AXLE(slipVelocityMps);
        AXLE(slipPowerW);
        AXLE(tireTemperatureK);
        AXLE(effectiveFriction);
        AXLE(driveTorqueNm);
        AXLE(engineBrakeTorqueNm);
        AXLE(brakeTorqueNm);
        AXLE(rollingTorqueNm);
        AXLE(tireHeatInputW);
        AXLE(tireCoolingW);
#undef AXLE
        axles.push_back(std::move(axle));
    }
    out.object["axles"] = J::list(std::move(axles));
    out.object["slipPowerW"] = sampleNumber(s.axles[0].slipPowerW + s.axles[1].slipPowerW, snapshotModel);
    J fuel = null();
    if (const auto* f = std::get_if<std::shared_ptr<const DynamicFuelAvailable>>(&s.fuel)) {
        fuel = J{};
#define FUEL(F) fuel.object[#F] = sampleNumber((*f)->F, snapshotModel)
        FUEL(initialFuelKg);
        FUEL(remainingFuelKg);
        FUEL(consumedFuelKg);
        FUEL(accessoryEnergyJ);
        FUEL(transmissionLossJ);
        FUEL(shaftWorkJ);
        FUEL(engineWorkJ);
        FUEL(rearNetWorkJ);
        FUEL(intervalBeginS);
        FUEL(intervalEndS);
        FUEL(minimumInternalStepS);
#undef FUEL
        fuel.object["shaftPowerW"] = sampleNumber((*f)->endpoint.mechanical.shaftPowerW, snapshotModel);
        fuel.object["rearPowerW"] = sampleNumber((*f)->endpoint.mechanical.rearPowerW, snapshotModel);
        fuel.object["generation"] = J::integer((*f)->generation);
        fuel.object["rejectedTrials"] = J::integer((*f)->rejectedTrials);
        fuel.object["stageEvaluations"] = J::integer((*f)->stageEvaluations);
        fuel.object["fuelRateKgS"] = null();
        if (const auto* rate = std::get_if<vehicle::fuel::AvailableFuel>(&(*f)->endpoint.fuel))
            fuel.object["fuelRateKgS"] = sampleNumber(rate->fuelRateKgS, snapshotModel);
    }
    out.object["fuel"] = std::move(fuel);
    return out;
}
template <std::size_t N>
J numbers(const std::array<double, N>& input) {
    std::vector<J> values;
    for (double value : input)
        values.push_back(J::number(value));
    return J::list(std::move(values));
}
template <std::size_t N>
J numbers(const std::array<double, N>& input, WorkbenchModel snapshotModel) {
    std::vector<J> values;
    for (double value : input)
        values.push_back(sampleNumber(value, snapshotModel));
    return J::list(std::move(values));
}
J spatial(const WorkbenchSpatial& input, WorkbenchModel snapshotModel) {
    std::vector<J> forces;
    for (const auto& force : input.forces)
        forces.push_back(object({{"name", J::string(force.name)}, {"pointM", numbers(force.pointM, snapshotModel)}, {"vectorN", numbers(force.vectorN, snapshotModel)}}));
    return object({{"positionM", numbers(input.positionM, snapshotModel)}, {"quaternionWxyz", numbers(input.quaternionWxyz, snapshotModel)}, {"forces", J::list(std::move(forces))}});
}
J sample(const WorkbenchSnapshot& s) {
    std::vector<J> sides;
    for (const auto& side : s.sides) {
        std::vector<J> quantities;
        for (const auto& q : side.quantities)
            quantities.push_back(object({{"name", J::string(q.name)}, {"value", q.value ? sampleNumber(*q.value, s.model) : null()}, {"unit", J::string(q.unit)}, {"frame", J::string(q.frame)}, {"point", q.point ? J::string(*q.point) : null()}, {"pointUnavailableReason", J::string(q.pointUnavailableReason)}, {"meaning", J::string(q.meaning)}, {"unavailableReason", J::string(q.unavailableReason)}}));
        sides.push_back(object({{"id", J::string(side.id)},
                                {"powertrain", J::string(side.powertrain == Powertrain::Electric ? "electric" : "combustion")},
                                {"motion", motion(side.motion, s.model)},
                                {"display", object({{"speedKmh", sampleNumber(side.motion.speedMps * 3.6, s.model)},
                                                    {"shaftSpeedRpm", sampleNumber(side.motion.shaftSpeedRadS * 60 / (2 * std::numbers::pi_v<double>), s.model)}})},
                                {"spatial", spatial(side.spatial, s.model)},
                                {"extended", side.extended ? extended(*side.extended, side.powertrain, s.model) : null()},
                                {"quantities", J::list(std::move(quantities))}}));
    }
    return object({{"generation", J::integer(s.generation)}, {"acceptedStep", J::integer(s.acceptedStep)}, {"status", J::string(state(s.status))}, {"model", J::string(model(s.model))}, {"modelVersion", J::string(s.modelVersion)}, {"integrator", J::string(s.integrator)}, {"units", J::string(s.units)}, {"coordinates", J::string(s.coordinates)}, {"scientificStatus", J::string(s.scientificStatus)}, {"durable", J::flag(false)}, {"sides", J::list(std::move(sides))}});
}
struct ConfigFile {
    std::filesystem::path path;
    std::string hash;
};
struct Cached {
    std::uint64_t seq;
    std::string request, response;
};
J configuration(const WorkbenchRequest& request) {
    std::vector<J> sides;
    const auto add = [&](const RunRequest& run, const char* id) {
        J options;
        for (const auto& [key, value] : frozenOptions(run))
            options.object[key] = J::string(value);
        const auto& base = run.extendedModel ? run.extended.base : run.config;
        // frozenOptions omits flat grade for manifest compatibility; readback is explicit.
        options.object["--road-grade"] = J::string(j::exact(base.roadGrade));
        const auto parameters = object({{"totalMassKg", J::number(base.massKg + (run.extendedModel ? run.extended.payloadKg : 0))},
                                        {"evTorqueLimitNm", base.powertrain == Powertrain::Electric ? J::number(260) : null()},
                                        {"evPowerLimitW", base.powertrain == Powertrain::Electric ? J::number(90000) : null()},
                                        {"iceTorqueTableMaxNm", base.powertrain == Powertrain::Combustion ? J::number(run.extendedModel ? 390 : 220) : null()}});
        sides.push_back(object({{"id", J::string(id)}, {"options", std::move(options)}, {"parameters", parameters}}));
    };
    std::visit([&](const auto& input) {
        using T = std::decay_t<decltype(input)>;
        if constexpr (std::is_same_v<T, RunRequest>)
            add(input, "A");
        else if constexpr (std::is_same_v<T, PairRequest>) {
            const auto inputs = preparePairRequests(input);
            add(inputs[0], "A");
            add(inputs[1], "B");
        }
    },
               request.input);
    // Teaching descriptor mirrors Qt temperatureColor/thermalLegendImage.
    // It is static presentation metadata, never a physical temperature sample.
    const auto legend = object({{"source", J::string("src/vehicle_scene.cpp:temperatureColor/thermalLegendImage; teaching only, not calibrated or safety thresholds")},
                                {"tireRangeK", numbers(std::array<double, 2>{293.15, 373.15})},
                                {"engineRangeK", numbers(std::array<double, 2>{313.15, 393.15})},
                                {"rgb", J::list({numbers(std::array<double, 3>{.20, .65, .94}), numbers(std::array<double, 3>{.21, .79, .66}),
                                                 numbers(std::array<double, 3>{.98, .72, .25}), numbers(std::array<double, 3>{.96, .34, .27})})}});
    return object({{"sides", J::list(std::move(sides))}, {"dynamic", null()}, {"explanation", object({{"displayUnits", object({{"speedKmh", J::string("km/h")}, {"shaftSpeedRpm", J::string("rpm")}})}, {"thermalLegend", legend}, {"spatialReference", J::string("world SI; accepted lumped CG path coordinates; yaw and geometric road grade only; spatial.forces are projections of the SAME single load; unknown contacts omitted; mesh is not a CG/mass/inertia authority")}})}});
}
class Worker {
    const char* protocol;
    bool wantsRecording;
    std::optional<WorkbenchRequest> recordingRequest;
    std::vector<AuditEvent> recordingEvents;
    std::string recordingBytes, recordingHash, ackRecordingHash;
    std::string id;
    std::map<std::string, ConfigFile> configs;
    WorkbenchSession session{128};
    std::uint64_t sequence = 0, nativeSequence = 0, batchSequence = 0;
    std::uint64_t pendingBatch = 0, pendingFirst = 0, pendingLast = 0, lastAck = 0, ackGeneration = 0, ackStep = 0;
    std::string pendingHash, ackHash;
    std::vector<std::string> encodedSamples;
    std::deque<Cached> cache;
    std::size_t cacheBytes = 0;
    J acceptedConfiguration = null();
    void native(WorkbenchCommand command) {
        const auto f = session.snapshot();
        if (wantsRecording && f->model != WorkbenchModel::Dynamic && command != WorkbenchCommand::Advance &&
            command != WorkbenchCommand::Cancel && command != WorkbenchCommand::Reset && recordingEvents.size() >= 60002)
            fail("ResourceExceeded", "existing Qt audit event capacity exhausted");
        session.command(++nativeSequence, command, f->generation, f->acceptedStep);
        if (wantsRecording && session.snapshot()->model != WorkbenchModel::Dynamic) {
            const char* name = nullptr;
            switch (command) {
            case WorkbenchCommand::Start:
            case WorkbenchCommand::Resume:
                name = "Start";
                break;
            case WorkbenchCommand::Pause:
                name = "Pause";
                break;
            case WorkbenchCommand::SingleStep:
                name = "Step";
                break;
            case WorkbenchCommand::Reset:
                recordingEvents.clear();
                name = "Reset";
                break;
            case WorkbenchCommand::Advance:
            case WorkbenchCommand::Cancel:
                break;
            }
            if (name) {
                const auto actual = session.snapshot();
                recordingEvents.push_back({actual->sides.front().motion.timeS, actual->acceptedStep, name});
            }
        }
    }
    J envelope(std::uint64_t seq, const char* kind) const {
        const auto f = session.snapshot();
        return object({{"protocol", J::string(protocol)}, {"sessionId", J::string(id)}, {"seq", J::integer(seq)}, {"kind", J::string(kind)}, {"status", J::string(state(f->status))}, {"generation", J::integer(f->generation)}, {"acceptedStep", J::integer(f->acceptedStep)}, {"pendingSamples", J::integer(session.retainedSamples())}, {"durable", J::flag(false)}, {"scientificStatus", J::string("unvalidated")}});
    }
    void boundary(const J& input) const {
        if (input.at("expectedGeneration").uint64() != session.snapshot()->generation)
            fail("StaleGeneration", "expectedGeneration disagrees with native boundary");
        if (input.at("expectedAcceptedStep").uint64() != session.snapshot()->acceptedStep)
            fail("StaleStep", "expectedAcceptedStep disagrees with native boundary");
    }
    WorkbenchRequest request(const J& input) {
        if (input.at("units").str() != "SI")
            fail("InvalidUnits", "prepare requires SI");
        const auto name = input.at("model").str();
        if (name == "dynamic") {
            if (input.object.contains("parameters") || input.object.contains("paired"))
                fail("UnsupportedCombination", "dynamic accepts only approved configId");
            const auto configId = input.at("configId").str();
            const auto found = configs.find(configId);
            if (found == configs.end())
                fail("UnsafePath", "configId was not registered by trusted launcher");
            if (sha256File(found->second.path) != found->second.hash)
                fail("HashMismatch", "approved configuration bytes changed");
            return {DynamicWorkbenchInput{found->second.path, 0}, "SI"};
        }
        if (name != "legacy" && name != "extended")
            fail("UnknownModel", "unsupported native model");
        if (input.object.contains("configId"))
            fail("UnsupportedCombination", "configId is dynamic only");
        static const std::map<std::string, std::string> fields{
            {"durationS", "--duration"}, {"stepS", "--step-s"}, {"massKg", "--mass-kg"}, {"throttle", "--throttle"}, {"brake", "--brake"}, {"initialSpeedMps", "--initial-speed"}, {"windMps", "--wind"}, {"roadGrade", "--road-grade"}, {"dragAreaM2", "--drag-area-m2"}, {"ambientTemperatureK", "--ambient-k"}, {"roadTemperatureK", "--road-temperature-k"}, {"tirePressurePa", "--tire-pressure-pa"}, {"steerAngleRad", "--steer-rad"}, {"crossWindMps", "--crosswind"}, {"payloadKg", "--payload"}, {"altitudeM", "--altitude"}, {"accessoryPowerW", "--accessory"}, {"initialEngineTemperatureK", "--initial-engine-temperature-k"}, {"initialTireTemperatureK", "--initial-tire-temperature-k"}};
        const auto& parameters = input.at("parameters");
        if (parameters.kind != J::Kind::Object)
            fail("InvalidInput", "parameters must be an object");
        Options options{{"--model", name}};
        for (const auto& [key, value] : parameters.object) {
            if (key == "powertrain")
                options.emplace_back("--powertrain", value.str());
            else if (key == "road")
                options.emplace_back("--road", value.str());
            else {
                const auto field = fields.find(key);
                if (field == fields.end())
                    fail("UnknownField", "unknown SI parameter");
                options.emplace_back(field->second, j::exact(value.real()));
            }
        }
        auto common = parseOptions(options);
        const auto& timing = common.extendedModel ? common.extended.base : common.config;
        if (timing.durationS > 600 || timing.stepS < .0001 || timing.stepS > .01)
            fail("ResourceExceeded", "worker requires duration<=600s and public step in [0.0001,0.01]s");
        if (input.object.contains("paired")) {
            const auto& pair = input.at("paired");
            j::keys(pair, {"dragAreaAM2", "dragAreaBM2"});
            PairRequest p;
            p.common = std::move(common);
            p.dragAreaAM2 = pair.at("dragAreaAM2").real();
            p.dragAreaBM2 = pair.at("dragAreaBM2").real();
            return {std::move(p), "SI"};
        }
        return {std::move(common), "SI"};
    }
    J batch(std::uint64_t seq, Clock::time_point started) {
        const auto frames = session.journal(pendingFirst, 128);
        if (encodedSamples.empty())
            for (const auto& f : frames)
                encodedSamples.push_back(j::compact(sample(*f)));
        std::string payload = "[";
        for (const auto& encoded : encodedSamples) {
            if (payload.size() > 1)
                payload += ',';
            payload += encoded;
        }
        payload += ']';
        encodedSamples.clear();
        const auto hash = sha256(payload);
        auto out = envelope(seq, "batch");
        const double elapsed = std::chrono::duration<double, std::milli>(Clock::now() - started).count();
        if (elapsed > 20)
            fail("BatchDeadlineExceeded", "actual batch elapsedMs=" + j::exact(elapsed) + " exceeds 20; accepted prefix remains unacknowledged");
        pendingBatch = ++batchSequence;
        pendingLast = frames.back()->acceptedStep;
        pendingHash = hash;
        out.object["batchSequence"] = J::integer(pendingBatch);
        out.object["firstAcceptedStep"] = J::integer(frames.front()->acceptedStep);
        out.object["lastAcceptedStep"] = J::integer(pendingLast);
        out.object["sampleCount"] = J::integer(frames.size());
        out.object["elapsedMs"] = J::number(elapsed);
        out.object["payloadSha256"] = J::string(hash);
        out.object["samplesJson"] = J::string(payload);
        return out;
    }
    J recordingPage(const J& input, std::uint64_t seq) {
        if (!wantsRecording || !pendingBatch || !recordingRequest)
            fail("InvalidTransition", "recording requires an opt-in unacknowledged typed prefix");
        if (input.at("batchSequence").uint64() != pendingBatch || input.at("payloadSha256").str() != pendingHash)
            fail("IdentityMismatch", "recording scope does not match original P/B");
        const auto offset = input.at("offset").uint64(), limit = input.at("limit").uint64();
        if (limit != 65536)
            fail("ResourceExceeded", "v2 recording pages require exactly 65536 bytes");
        if (recordingBytes.empty()) {
            recordingBytes = j::compact(recording::supplement(*recordingRequest, session.journal(pendingFirst, 128), id, pendingBatch, pendingHash, recordingEvents));
            if (recordingBytes.size() > replayLimit)
                fail("ResourceExceeded", "recording supplement exceeds existing 16 MiB retention bound");
            recordingHash = sha256(recordingBytes);
            while (!cache.empty() && cacheBytes + recordingBytes.size() > replayLimit) {
                cacheBytes -= cache.front().request.size() + cache.front().response.size();
                cache.pop_front();
            }
        }
        if (offset >= recordingBytes.size() || offset % 65536 != 0)
            fail("ResourceExceeded", "recording page offset must address a nonempty aligned page");
        const auto end = std::min<std::uint64_t>(recordingBytes.size(), offset + limit);
        constexpr char digits[] = "0123456789abcdef";
        std::string hex;
        hex.reserve(2 * (end - offset));
        for (auto i = offset; i < end; ++i) {
            const auto c = static_cast<unsigned char>(recordingBytes[i]);
            hex += digits[c >> 4];
            hex += digits[c & 15];
        }
        auto out = envelope(seq, "recording");
        out.object["format"] = J::string("qt-csv-supplement-2");
        out.object["batchSequence"] = J::integer(pendingBatch);
        out.object["payloadSha256"] = J::string(pendingHash);
        out.object["supplementSha256"] = J::string(recordingHash);
        out.object["offset"] = J::integer(offset);
        out.object["nextOffset"] = end == recordingBytes.size() ? null() : J::integer(end);
        out.object["totalBytes"] = J::integer(recordingBytes.size());
        out.object["dataHex"] = J::string(std::move(hex));
        return out;
    }

    J manifestPage(const J& input, std::uint64_t seq) {
        if (!wantsRecording || !recordingRequest || pendingBatch || !lastAck ||
            ackGeneration != session.snapshot()->generation || ackStep != session.snapshot()->acceptedStep)
            fail("AckRequired", "manifest requires the same fully ACKed native boundary");
        const auto bytes = recording::finalize(*recordingRequest, *session.snapshot(), id, lastAck, ackHash, input, recordingEvents);
        if (bytes.size() > replayLimit)
            fail("ResourceExceeded", "manifest exceeds existing retention bound");
        const auto offset = input.at("offset").uint64(), limit = input.at("limit").uint64();
        if (limit != 65536 || offset >= bytes.size() || offset % 65536 != 0)
            fail("ResourceExceeded", "invalid manifest page");
        const auto end = std::min<std::uint64_t>(bytes.size(), offset + limit);
        constexpr char digits[] = "0123456789abcdef";
        std::string hex;
        for (auto i = offset; i < end; ++i) {
            const auto c = static_cast<unsigned char>(bytes[i]);
            hex += digits[c >> 4];
            hex += digits[c & 15];
        }
        auto out = envelope(seq, "manifest");
        out.object["format"] = J::string("qt-csv-manifest-1");
        out.object["sideId"] = input.at("sideId");
        out.object["csvSha256"] = input.at("csvSha256");
        out.object["csvBytes"] = input.at("csvBytes");
        out.object["offset"] = J::integer(offset);
        out.object["nextOffset"] = end == bytes.size() ? null() : J::integer(end);
        out.object["totalBytes"] = J::integer(bytes.size());
        out.object["manifestSha256"] = J::string(sha256(bytes));
        out.object["dataHex"] = J::string(std::move(hex));
        return out;
    }

    J dispatch(const J& input, std::uint64_t seq) {
        const auto op = input.at("op").str();
        j::keys(input, {"protocol", "sessionId", "seq", "op", "expectedGeneration", "expectedAcceptedStep"},
                {"units", "model", "parameters", "configId", "paired", "maxSamples", "batchSequence", "payloadSha256", "durable", "offset", "limit", "recordingSha256", "sideId", "csvFile", "csvBytes", "csvSha256"});
        // Operation-specific closed envelopes, before any native mutation.
        for (const auto& [key, value] : input.object) {
            (void)value;
            if (key == "units" || key == "model" || key == "parameters" || key == "configId" || key == "paired") {
                if (op != "prepare")
                    fail("UnknownField", "prepare-only field on another operation");
            } else if (key == "maxSamples") {
                if (op != "advance")
                    fail("UnknownField", "advance-only field on another operation");
            } else if (key == "batchSequence" || key == "payloadSha256" || key == "durable") {
                if (op != "ack" && !(wantsRecording && op == "recording" && key != "durable"))
                    fail("UnknownField", "ACK-only field on another operation");
            } else if (key == "offset" || key == "limit") {
                if (!wantsRecording || (op != "recording" && op != "manifest"))
                    fail("UnknownField", "recording page field on another operation");
            } else if (key == "recordingSha256") {
                if (!wantsRecording || op != "ack")
                    fail("UnknownField", "recording ACK field on another operation");
            } else if (key == "sideId" || key == "csvFile" || key == "csvBytes" || key == "csvSha256") {
                if (!wantsRecording || op != "manifest")
                    fail("UnknownField", "manifest-only field on another operation");
            }
        }
        boundary(input);
        if (op == "recording")
            return recordingPage(input, seq);
        if (op == "manifest")
            return manifestPage(input, seq);
        if (wantsRecording && pendingBatch && op != "ack")
            fail("AckRequired", "record and ACK original prefix before another operation");
        if (op == "ack") {
            const auto b = input.at("batchSequence").uint64();
            const auto hash = input.at("payloadSha256").str();
            const auto suppliedRecording = wantsRecording ? input.at("recordingSha256").str() : "";
            if (wantsRecording && suppliedRecording != (pendingBatch ? recordingHash : ackRecordingHash))
                fail("AckMismatch", "recording supplement hash differs");
            if (wantsRecording && pendingBatch && recordingBytes.empty())
                fail("AckRequired", "recording supplement has not been captured");
            if (!input.at("durable").bit())
                fail("RecordingFailed", "ACK requires caller-confirmed durable transaction");
            if (b == lastAck && b != 0 && hash == ackHash &&
                session.snapshot()->generation == ackGeneration && session.snapshot()->acceptedStep == ackStep) {
                auto out = envelope(seq, "ack");
                out.object["acknowledgedBatch"] = J::integer(b);
                if (wantsRecording)
                    out.object["recordingSha256"] = J::string(ackRecordingHash);
                return out;
            }
            if (!pendingBatch || b != pendingBatch || hash != pendingHash)
                fail("AckMismatch", "ACK does not match pending batch sequence and exact payload hash");
            session.releaseJournalPrefix(session.snapshot()->generation, pendingLast);
            ackRecordingHash = recordingHash;
            recordingBytes.clear();
            recordingHash.clear();
            lastAck = b;
            ackHash = hash;
            ackGeneration = session.snapshot()->generation;
            ackStep = session.snapshot()->acceptedStep;
            pendingBatch = 0;
            auto out = envelope(seq, "ack");
            out.object["acknowledgedBatch"] = J::integer(b);
            if (wantsRecording)
                out.object["recordingSha256"] = J::string(ackRecordingHash);
            return out;
        }
        if (op == "pause") {
            native(WorkbenchCommand::Pause);
            return envelope(seq, "status");
        }
        if (op == "configuration") {
            if (session.snapshot()->status == WorkbenchStatus::Unprepared)
                fail("InvalidTransition", "configuration requires native acceptance");
            auto out = envelope(seq, "configuration");
            out.object["configuration"] = acceptedConfiguration;
            return out;
        }
        if (session.retainedSamples())
            fail("AckRequired", "persist and ACK all pending samples before advancing, replacing or closing");
        const auto started = Clock::now();
        if (op == "prepare") {
            auto r = request(input);
            // Serialize the same typed request consumed below, including native
            // defaults and per-side pair expansion; never reflect browser JSON.
            auto frozen = configuration(r);
            if (wantsRecording)
                recordingRequest = r;
            session.prepare(++nativeSequence, std::move(r));
            if (session.snapshot()->dynamicIdentity) {
                const auto found = configs.find(input.at("configId").str());
                if (session.snapshot()->dynamicIdentity->rawSha256 != found->second.hash ||
                    sha256File(found->second.path) != found->second.hash)
                    fail("HashMismatch", "configuration changed during native prepare");
                const auto& identity = *session.snapshot()->dynamicIdentity;
                frozen.object["dynamic"] = object({{"rawSha256", J::string(identity.rawSha256)},
                                                   {"canonicalSha256", J::string(identity.canonicalSha256)},
                                                   {"canonicalJson", J::string(identity.canonical)},
                                                   {"configuration", j::parse(identity.canonical)}});
            }
            const auto snapshot = session.snapshot();
            frozen.object["model"] = J::string(model(snapshot->model));
            frozen.object["modelVersion"] = J::string(snapshot->modelVersion);
            frozen.object["integrator"] = J::string(snapshot->integrator);
            acceptedConfiguration = std::move(frozen);
            if (wantsRecording) {
                recordingEvents.clear();
                if (session.snapshot()->model != WorkbenchModel::Dynamic)
                    recordingEvents.push_back({0, 0, "Reset"});
            }
            pendingFirst = 0;
            auto out = batch(seq, started);
            out.object["configuration"] = acceptedConfiguration;
            return out;
        }
        if (op == "reset") {
            native(WorkbenchCommand::Reset);
            pendingFirst = 0;
            return batch(seq, started);
        }
        if (op == "close") {
            if (session.snapshot()->status == WorkbenchStatus::Unprepared)
                fail("InvalidTransition", "close requires a prepared session");
            if (session.snapshot()->status != WorkbenchStatus::Completed)
                native(WorkbenchCommand::Cancel);
            closed = true;
            return envelope(seq, "closed");
        }
        if (op != "advance" && op != "step")
            fail("UnknownOperation", "unsupported operation");
        std::uint64_t maximum = 1;
        if (op == "advance") {
            maximum = input.at("maxSamples").uint64();
            if (!maximum || maximum > 128)
                fail("ResourceExceeded", "maxSamples must be 1..128");
            switch (session.snapshot()->status) {
            case WorkbenchStatus::Ready:
                native(WorkbenchCommand::Start);
                break;
            case WorkbenchStatus::Paused:
                native(WorkbenchCommand::Resume);
                break;
            case WorkbenchStatus::Running:
                break;
            default:
                fail("InvalidTransition", "advance requires ready, paused or running session");
            }
        }
        pendingFirst = session.snapshot()->acceptedStep + 1;
        for (std::uint64_t n = 0; n < maximum; ++n) {
            native(op == "step" ? WorkbenchCommand::SingleStep : WorkbenchCommand::Advance);
            encodedSamples.push_back(j::compact(sample(*session.snapshot())));
            if (session.snapshot()->status == WorkbenchStatus::Completed ||
                std::chrono::duration<double, std::milli>(Clock::now() - started).count() >= 8)
                break; // Leave serialization time; measured overrun still fails.
        }
        return batch(seq, started);
    }

  public:
    bool closed = false;
    Worker(std::string sessionId, std::map<std::string, ConfigFile> allowed, bool recordingV2)
        : protocol(recordingV2 ? "workbench-worker-v2" : legacyProtocol), wantsRecording(recordingV2), id(std::move(sessionId)), configs(std::move(allowed)) {}
    J hello() const {
        auto out = envelope(0, "hello");
        out.object["maxPendingSamples"] = J::integer(128);
        out.object["maxInputBytes"] = J::integer(inputLimit);
        out.object["maxOutputBytes"] = J::integer(outputLimit);
        out.object["maxBatchWallMs"] = J::integer(20);
        if (wantsRecording) {
            out.object["recordingFormat"] = J::string("qt-csv-supplement-2");
            out.object["recordingPageBytes"] = J::integer(65536);
            out.object["frameLimitBytes"] = J::integer(1048576);
        }
        return out;
    }
    std::string receive(const std::string& line) {
        const auto input = j::parse(line);
        if (input.at("protocol").str() != protocol || input.at("sessionId").str() != id)
            fail("IdentityMismatch", "protocol/session identity mismatch");
        const auto seq = input.at("seq").uint64();
        const auto canonical = j::compact(input);
        if (!seq)
            fail("StaleSequence", "seq must be positive");
        for (const auto& c : cache)
            if (c.seq == seq) {
                if (c.request != canonical)
                    fail("IdempotencyConflict", "same seq has different canonical input");
                return c.response;
            }
        if (seq <= sequence)
            fail("StaleSequence", "sequence is stale/outside bounded replay cache");
        auto response = j::compact(dispatch(input, seq));
        if (response.size() > (wantsRecording ? 1048574 : outputLimit))
            fail("ResourceExceeded", "output line exceeds bound");
        sequence = seq;
        cacheBytes += canonical.size() + response.size();
        cache.push_back({seq, canonical, response});
        while (cache.size() > 128 || cacheBytes + recordingBytes.size() > replayLimit) {
            cacheBytes -= cache.front().request.size() + cache.front().response.size();
            cache.pop_front();
        }
        return response;
    }
    J error(const std::string& errorCode, std::string reason) const {
        auto out = envelope(sequence, "error");
        out.object["status"] = J::string("failed");
        out.object["code"] = J::string(errorCode);
        out.object["reason"] = J::string(reason.substr(0, 1024));
        return out;
    }
};
void emit(const std::string& line) {
    std::cout << line << '\n'
              << std::flush;
    if (!std::cout)
        fail("TransportFailed", "stdout write failed");
}
std::string readLine() {
    std::string line;
    char c;
    while (std::cin.get(c)) {
        if (c == '\n')
            return line;
        if (line.size() == inputLimit)
            fail("ResourceExceeded", "input line exceeds 65536 bytes");
        line += c;
    }
    fail(line.empty() ? "UnexpectedEof" : "TruncatedInput", "stdin ended without explicit close and complete NDJSON line");
}
} // namespace
int main(int argc, char** argv) {
    std::unique_ptr<Worker> worker;
#ifdef _WIN32
    std::vector<std::string> arguments;
    std::vector<char*> argumentPointers;
#endif
    try {
#ifdef _WIN32
        arguments = windowsArguments();
        for (auto& argument : arguments)
            argumentPointers.push_back(argument.data());
        argc = static_cast<int>(arguments.size());
        argv = argumentPointers.data();
#endif
        if (argc < 3 || std::string_view(argv[1]) != "--session-id" || !identifier(argv[2]))
            fail("InvalidLaunch", "launch requires --session-id ID [--config ID PATH SHA256]");
        std::map<std::string, ConfigFile> configs;
        const bool recordingV2 = argc > 3 && std::string_view(argv[3]) == "--recording-v2";
        for (int i = recordingV2 ? 4 : 3; i < argc; i += 4) {
            if (argc - i < 4 || std::string_view(argv[i]) != "--config" || !identifier(argv[i + 1]) ||
                !digest(argv[i + 3]) || configs.size() == 16 ||
                !configs.emplace(argv[i + 1], ConfigFile{trustedConfigPath(argv[i + 2]), argv[i + 3]}).second)
                fail("InvalidLaunch", "invalid/duplicate/excess trusted config registration");
        }
        worker = std::make_unique<Worker>(argv[2], std::move(configs), recordingV2);
        emit(j::compact(worker->hello()));
        while (!worker->closed)
            emit(worker->receive(readLine()));
        return 0;
    } catch (const std::exception& e) {
        const auto* p = dynamic_cast<const ProtocolError*>(&e);
        const auto* w = dynamic_cast<const WorkbenchError*>(&e);
        const std::string errorCode = p ? p->code : w ? code(w->code())
                                                      : "InvalidInput";
        // A bounded single diagnostic, never input payload or an arbitrary path.
        std::cerr << "workbench_worker session=" << (worker ? argv[2] : "unbound") << " code=" << errorCode << '\n';
        const auto out = worker ? worker->error(errorCode, e.what()) : object({{"protocol", J::string(legacyProtocol)}, {"kind", J::string("error")}, {"code", J::string(errorCode)}, {"durable", J::flag(false)}, {"status", J::string("failed")}});
        std::cout << j::compact(out) << '\n'
                  << std::flush;
        return 2;
    }
}
