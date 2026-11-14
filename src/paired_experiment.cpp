#include "vehicle/paired_experiment.hpp"
#include "vehicle/csv_writer.hpp"
#include "vehicle/extended_csv.hpp"
#include "vehicle/experiment_report.hpp"
#include "strict_json.hpp"
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <limits>
#include <locale>
#include <sstream>
#include <type_traits>
#include <variant>

namespace vehicle::app {
namespace {
using Backend = std::variant<Experiment, ExtendedExperiment>;
using Json = dynamic_io::Json;
namespace fs = std::filesystem;
const Config& base(const RunRequest& r) {
    return r.extendedModel ? r.extended.base : r.config;
}
std::uint64_t completionSteps(const Config& c) {
    const double count = std::ceil(c.durationS / c.stepS);
    if (!std::isfinite(count) || count < 1 || count >= static_cast<double>(std::numeric_limits<std::uint64_t>::max()))
        throw std::invalid_argument("paired duration/step has invalid accepted-step count");
    auto n = static_cast<std::uint64_t>(count);
    while (n && static_cast<double>(n - 1) * c.stepS >= c.durationS)
        --n;
    while (static_cast<double>(n) * c.stepS < c.durationS)
        ++n;
    return n;
}
bool bodyValid(std::string_view id) {
    return id == "coupe" || id == "fastback" || id == "track";
}
Backend backend(const RunRequest& r) {
    if (r.extendedModel)
        return ExtendedExperiment(r.extended);
    return Experiment(r.config);
}
void supported(const RunRequest& r) {
    if (r.stopAfterSteps)
        throw std::invalid_argument("paired input forbids stopAfterSteps");
    if (r.aeromap || r.extended.mappedAero)
        throw std::invalid_argument("paired mode does not support mapped AeroMap");
    if (r.extended.steerAngleRad != 0 || r.extended.crossWindMps != 0)
        throw std::invalid_argument("paired mode requires zero steerAngleRad and crossWindMps");
    for (const auto& [key, value] : r.frozenOptions)
        if (key == "--model" && value == "dynamic")
            throw std::invalid_argument("paired mode does not support dynamic");
}
template <class T>
void same(const char* field, const T& a, const T& b) {
    if (a != b) {
        std::ostringstream s;
        s.imbue(std::locale::classic());
        s << std::setprecision(17);
        s << "paired mismatch " << field << ": A=";
        if constexpr (std::is_enum_v<T>)
            s << static_cast<int>(a) << " B=" << static_cast<int>(b);
        else
            s << a << " B=" << b;
        throw std::invalid_argument(s.str());
    }
}
void compareBase(const Config& a, const Config& b) {
#define SAME(F) same(#F, a.F, b.F)
    SAME(powertrain);
    SAME(massKg);
    SAME(wheelRadiusM);
    SAME(rollingCoefficient);
    SAME(frictionCoefficient);
    SAME(airDensityKgM3);
    SAME(initialSpeedMps);
    SAME(durationS);
    SAME(stepS);
    SAME(throttle);
    SAME(brake);
    SAME(windMps);
    SAME(roadGrade);
#undef SAME
}
void compareExtended(const ExtendedConfig& a, const ExtendedConfig& b) {
#define SAME(F) same(#F, a.F, b.F)
    SAME(road);
    SAME(payloadKg);
    SAME(ambientTemperatureK);
    SAME(roadTemperatureK);
    SAME(altitudeM);
    SAME(tirePressurePa);
    SAME(accessoryPowerW);
    SAME(roofDragAreaM2);
    SAME(initialEngineTemperatureK);
    SAME(initialTireTemperatureK);
    SAME(tireHeatCapacityJPerK);
    SAME(engineHeatCapacityJPerK);
    SAME(tireGripOptimalTemperatureK);
    SAME(engineDerateTemperatureK);
    SAME(wheelInertiaKgM2);
    SAME(tireStiffnessN);
    SAME(slipRegularizationMps);
    SAME(turboRiseTimeS);
    SAME(turboFallTimeS);
    SAME(shiftDurationS);
    SAME(finalDriveRatio);
    SAME(wheelbaseM);
    SAME(cgHeightM);
    SAME(frontStaticLoadFraction);
    SAME(frontTrackM);
    SAME(rearTrackM);
    SAME(frontRollStiffnessFraction);
    SAME(steerAngleRad);
    SAME(crossWindMps);
    SAME(crossWindDragAreaM2);
    SAME(frontDriveTorqueFraction);
    SAME(lateralAssumed.massKg);
    SAME(lateralAssumed.yawInertiaKgM2);
    SAME(lateralAssumed.frontAxleToCgM);
    SAME(lateralAssumed.rearAxleToCgM);
    SAME(lateralAssumed.frontCorneringStiffnessNPerRad);
    SAME(lateralAssumed.rearCorneringStiffnessNPerRad);
    for (std::size_t i = 0; i < a.gearRatios.size(); ++i)
        same(("gearRatios[" + std::to_string(i) + "]").c_str(), a.gearRatios[i], b.gearRatios[i]);
#undef SAME
}
void finite(double v, const char* field) {
    if (!std::isfinite(v))
        throw std::runtime_error(std::string("nonfinite paired output ") + field);
}
void validateSnapshot(const Snapshot& s) {
#define FIN(F) finite(s.F, #F)
    FIN(timeS);
    FIN(positionM);
    FIN(speedMps);
    FIN(accelerationMps2);
    FIN(driveForceN);
    FIN(brakeForceN);
    FIN(aeroForceN);
    FIN(rollingForceN);
    FIN(normalForceN);
    FIN(gravityForceN);
    FIN(shaftSpeedRadS);
    FIN(shaftTorqueNm);
    FIN(wheelAngleRad);
    FIN(mechanicalPowerW);
    FIN(kineticEnergyJ);
    FIN(workJ);
    FIN(dissipatedEnergyJ);
    FIN(energyResidualJ);
    FIN(roadGrade);
    FIN(roadAngleRad);
    FIN(worldXPositionM);
    FIN(worldZPositionM);
    FIN(gravityAlongRoadForceN);
    FIN(potentialEnergyJ);
    FIN(domainReactionN);
#undef FIN
}
void validateSnapshot(const ExtendedSnapshot& s) {
    validateSnapshot(s.motion);
    if (!std::holds_alternative<FuelNotSelected>(s.fuel))
        throw std::runtime_error("paired dynamic snapshot unsupported");
#define FIN(F) finite(s.F, #F)
    FIN(relativeAirSpeedMps);
    FIN(airDensityKgM3);
    FIN(boostFraction);
    FIN(engineTemperatureK);
    FIN(engineHeatInputW);
    FIN(engineCoolingW);
    FIN(engineTorqueFactor);
    FIN(sourcePowerW);
    FIN(driveTorqueNm);
    FIN(engineBrakeTorqueNm);
    FIN(frontDriveTorqueFraction);
    FIN(slipEnergyJ);
    FIN(brakeEnergyJ);
    FIN(rollingEnergyJ);
    FIN(engineBrakeEnergyJ);
    FIN(aeroWorkJ);
    FIN(sourceWorkJ);
    FIN(wheelKineticEnergyJ);
    FIN(mechanicalEnergyResidualJ);
    FIN(tireHeatInputJ);
    FIN(tireCoolingJ);
    FIN(engineHeatInputJ);
    FIN(engineCoolingJ);
    FIN(thermalEnergyResidualJ);
    FIN(domainReactionN);
    FIN(lateralVelocityMps);
    FIN(yawRateRadS);
    FIN(lateralAccelerationMps2);
    FIN(pathRadiusM);
    FIN(headingRad);
    FIN(lateralPositionM);
    FIN(worldXPositionM);
    FIN(steerAngleRad);
#undef FIN
    for (const auto& a : s.axles) {
#define FIN(F) finite(a.F, #F)
        FIN(wheelSpeedRadS);
        FIN(wheelAngleRad);
        FIN(longitudinalForceN);
        FIN(normalForceN);
        FIN(leftNormalForceN);
        FIN(rightNormalForceN);
        FIN(slipRatio);
        FIN(slipVelocityMps);
        FIN(slipPowerW);
        FIN(tireTemperatureK);
        FIN(effectiveFriction);
        FIN(driveTorqueNm);
        FIN(engineBrakeTorqueNm);
        FIN(brakeTorqueNm);
        FIN(rollingTorqueNm);
        FIN(tireHeatInputW);
        FIN(tireCoolingW);
#undef FIN
    }
}
void sample(const Backend& backend, PairFrame& f, bool a) {
    std::visit([&](const auto& solver) {
        const auto s = solver.snapshot();
        validateSnapshot(s);
        if constexpr (std::is_same_v<std::decay_t<decltype(s)>, Snapshot>)
            (a ? f.a : f.b) = s;
        else {
            (a ? f.extendedA : f.extendedB) = s;
            (a ? f.a : f.b) = s.motion;
        }
    },
               backend);
}
std::string statusText(RunStatus s) {
    switch (s) {
    case RunStatus::Ready:
        return "ready";
    case RunStatus::Running:
        return "running";
    case RunStatus::Paused:
        return "paused";
    case RunStatus::Completed:
        return "completed";
    case RunStatus::Failed:
        return "failed";
    }
    throw std::runtime_error("unknown paired status");
}
Json optionJson(const Options& options, bool omitCdA) {
    Json out;
    for (const auto& [key, value] : options)
        if (!omitCdA || key != "--drag-area-m2")
            out.object.emplace(key, Json::string(value));
    return out;
}
void checkFileSize(const fs::path& file) {
    if (fs::file_size(file) > 64ULL * 1024 * 1024)
        throw std::runtime_error("paired CSV exceeds report byte limit");
    std::ifstream in(file, std::ios::binary);
    in.exceptions(std::ios::badbit);
    std::string line;
    std::size_t rows = 0;
    while (std::getline(in, line)) {
        if (line.size() > 64 * 1024)
            throw std::runtime_error("paired CSV exceeds report line limit");
        if (!line.empty() && line.front() != '#' && ++rows > 200001)
            throw std::runtime_error("paired CSV exceeds report row limit");
    }
}
} // namespace

void validatePairRequests(const RunRequest& a, const RunRequest& b) {
    supported(a);
    supported(b);
    same("extendedModel", a.extendedModel, b.extendedModel);
    compareBase(base(a), base(b));
    if (a.extendedModel)
        compareExtended(a.extended, b.extended);
    auto ao = frozenOptions(a), bo = frozenOptions(b);
    std::erase_if(ao, [](const auto& p) { return p.first == "--drag-area-m2"; });
    std::erase_if(bo, [](const auto& p) { return p.first == "--drag-area-m2"; });
    if (ao != bo)
        throw std::invalid_argument("paired canonical frozen options differ beyond dragAreaM2");
    const auto am = describe(a, "cli"), bm = describe(b, "cli");
    same("model", am.model, bm.model);
    same("modelVersion", am.modelVersion, bm.modelVersion);
    same("integrator", am.integrator, bm.integrator);
}
std::array<RunRequest, 2> preparePairRequests(const PairRequest& request) {
    supported(request.common);
    if (!bodyValid(request.bodyA) || !bodyValid(request.bodyB))
        throw std::invalid_argument("paired body must be coupe|fastback|track");
    if (request.sourceNote != "cli-options" && request.sourceNote != "frozen-single-session")
        throw std::invalid_argument("invalid paired sourceNote");
    auto a = request.common, b = request.common;
    if (a.extendedModel)
        a.config = b.config = a.extended.base;
    a.config.dragAreaM2 = request.dragAreaAM2;
    b.config.dragAreaM2 = request.dragAreaBM2;
    if (a.extendedModel) {
        a.extended.base = a.config;
        b.extended.base = b.config;
    }
    a.frozenOptions.clear();
    b.frozenOptions.clear();
    validatePairRequests(a, b);
    return {std::move(a), std::move(b)};
}
struct PairedExperiment::Impl {
    struct Backends {
        Backend a, b;
    };
    PairRequest request;
    RunRequest a, b;
    PairLimits limits;
    testing::PairHooks hooks;
    std::size_t expected = 0;
    std::unique_ptr<Backends> backends;
    std::shared_ptr<const PairFrame> latest;
    std::vector<std::shared_ptr<const PairFrame>> records;
    std::vector<AuditEvent> audit;
    Impl(PairRequest r, PairLimits l, testing::PairHooks h)
        : request(std::move(r)), limits(l), hooks(std::move(h)) {
        if (limits.records == 0 || limits.records > 60002 || limits.events == 0 || limits.events > 60002)
            throw std::invalid_argument("invalid paired journal/event limit");
        auto inputs = preparePairRequests(request);
        a = std::move(inputs[0]);
        b = std::move(inputs[1]);
        // Validate with the real backend before calculating grid/size limits.
        auto initial = std::make_unique<Backends>(Backends{backend(a), backend(b)});
        const auto count = completionSteps(base(a));
        const std::uint64_t byteRows = (64ULL * 1024 * 1024 - 64 * 1024) / (a.extendedModel ? 3072 : 1024);
        const auto maxRows = std::min<std::uint64_t>({limits.records, 200000, byteRows});
        if (count >= maxRows)
            throw std::invalid_argument("paired duration/step exceeds complete journal/report capacity; shorten duration or increase step explicitly");
        expected = static_cast<std::size_t>(count + 1);
        records.reserve(expected);
        audit.reserve(limits.events);
        auto f = std::make_shared<PairFrame>();
        sample(initial->a, *f, true);
        sample(initial->b, *f, false);
        records.push_back(f);
        audit.push_back({0, 0, "Reset"});
        latest = f;
        backends = std::move(initial);
    }
    void allowed() const {
        if (latest->status == RunStatus::Failed)
            throw std::logic_error("failed paired experiment: Reset required");
    }
    void fail(const std::string& text) {
        auto f = std::make_shared<PairFrame>(*latest);
        f->status = RunStatus::Failed;
        f->diagnostic = text;
        latest = std::move(f);
    }
    bool auditRoom() {
        if (audit.size() < limits.events)
            return true;
        fail("paired audit capacity exhausted at accepted step " + std::to_string(latest->acceptedStep));
        return false;
    }
    void control(const char* event, RunStatus status) {
        if (!auditRoom())
            return;
        auto candidate = std::make_unique<Backends>(*backends);
        const auto apply = [&](auto& solver) {
            if (std::string_view(event) == "Start")
                solver.start();
            else
                solver.pause();
        };
        std::visit(apply, candidate->a);
        std::visit(apply, candidate->b);
        auto f = std::make_shared<PairFrame>(*latest);
        f->status = status;
        sample(candidate->a, *f, true);
        sample(candidate->b, *f, false);
        AuditEvent e{f->a.timeS, f->acceptedStep, event};
        audit.push_back(std::move(e));
        backends.swap(candidate);
        latest = std::move(f);
    }
    void transact(bool userStep) {
        if (userStep && !auditRoom())
            return;
        const auto k = latest->acceptedStep + 1;
        std::string side = "preparation";
        try {
            if (records.size() >= limits.records || records.size() >= expected)
                throw std::runtime_error("paired journal capacity exhausted");
            auto candidate = std::make_unique<Backends>(*backends);
            side = "A";
            if (hooks.beforeSideStep)
                hooks.beforeSideStep('A', k);
            std::visit([](auto& s) { s.step(); }, candidate->a);
            side = "B";
            if (hooks.beforeSideStep)
                hooks.beforeSideStep('B', k);
            std::visit([](auto& s) { s.step(); }, candidate->b);
            auto f = std::make_shared<PairFrame>();
            f->acceptedStep = k;
            f->generation = latest->generation;
            side = "A snapshot";
            sample(candidate->a, *f, true);
            side = "B snapshot";
            sample(candidate->b, *f, false);
            side = "pair time/output";
            const auto& c = base(a);
            const double expectedTime = std::min(c.durationS, static_cast<double>(k) * c.stepS);
            if (f->a.timeS != expectedTime || f->b.timeS != expectedTime ||
                (f->a.status == RunStatus::Completed) != (f->b.status == RunStatus::Completed))
                throw std::runtime_error("accepted time or completion mismatch");
            f->status = f->a.status == RunStatus::Completed ? RunStatus::Completed : userStep ? RunStatus::Paused
                                                                                              : RunStatus::Running;
            f->deltaSpeedMps = f->a.speedMps - f->b.speedMps;
            f->deltaDistanceM = f->a.positionM - f->b.positionM;
            finite(f->deltaSpeedMps, "deltaSpeedMps");
            finite(f->deltaDistanceM, "deltaDistanceM");
            side = "journal preparation";
            if (hooks.beforeRecord)
                hooks.beforeRecord(k);
            std::optional<AuditEvent> event;
            if (userStep)
                event = AuditEvent{f->a.timeS, k, "Step"};
            // Both vectors are reserved; shared_ptr / AuditEvent moves do not throw.
            // No allocation, solver call or string work after this insertion.
            records.push_back(f);
            if (event)
                audit.push_back(std::move(*event));
            backends.swap(candidate);
            latest = std::move(f);
        } catch (const std::exception& e) {
            fail("paired " + side + " failed; attempt=" + std::to_string(k) + " last_t=" + dynamic_io::exact(latest->a.timeS) + " s: " + e.what());
        }
    }
};
PairedExperiment::PairedExperiment(PairRequest r, PairLimits l, testing::PairHooks h)
    : impl_(std::make_unique<Impl>(std::move(r), l, std::move(h))) {}
PairedExperiment::~PairedExperiment() = default;
void PairedExperiment::start() {
    auto& p = *impl_;
    p.allowed();
    if (p.latest->status == RunStatus::Completed)
        return;
    p.control("Start", RunStatus::Running);
}
void PairedExperiment::pause() {
    auto& p = *impl_;
    p.allowed();
    p.control("Pause", p.latest->status == RunStatus::Running ? RunStatus::Paused : p.latest->status);
}
void PairedExperiment::step() {
    auto& p = *impl_;
    p.allowed();
    if (p.latest->status == RunStatus::Running)
        throw std::logic_error("paired Step requires non-running boundary");
    if (p.latest->status != RunStatus::Completed)
        p.transact(true);
}
void PairedExperiment::advance() {
    auto& p = *impl_;
    p.allowed();
    if (p.latest->status == RunStatus::Completed)
        return;
    if (p.latest->status != RunStatus::Running)
        throw std::logic_error("paired advance requires Running");
    p.transact(false);
}
void PairedExperiment::reset() {
    if (impl_->latest->status == RunStatus::Running)
        throw std::logic_error("paired Reset requires stable non-running boundary");
    auto candidate = std::make_unique<Impl>(impl_->request, impl_->limits, impl_->hooks);
    auto f = std::make_shared<PairFrame>(*candidate->latest);
    f->generation = impl_->latest->generation + 1;
    candidate->records.front() = f;
    candidate->latest = f;
    impl_.swap(candidate);
}
const PairFrame& PairedExperiment::frame() const noexcept {
    return *impl_->latest;
}
const PairRequest& PairedExperiment::request() const noexcept {
    return impl_->request;
}
const RunRequest& PairedExperiment::requestA() const noexcept {
    return impl_->a;
}
const RunRequest& PairedExperiment::requestB() const noexcept {
    return impl_->b;
}
const std::vector<std::shared_ptr<const PairFrame>>& PairedExperiment::journal() const noexcept {
    return impl_->records;
}
const std::vector<AuditEvent>& PairedExperiment::events() const noexcept {
    return impl_->audit;
}
std::size_t PairedExperiment::expectedRecords() const noexcept {
    return impl_->expected;
}

void exportPairBundle(const PairedExperiment& pair, const fs::path& directory, std::string entryPoint, const testing::PairExportHook& hook) {
    const auto& f = pair.frame();
    if (f.status == RunStatus::Running || f.status == RunStatus::Failed || !f.diagnostic.empty())
        throw std::runtime_error("paired export requires stable Ready/Paused/Completed boundary");
    if (entryPoint != "cli" && entryPoint != "desktop")
        throw std::invalid_argument("invalid paired entry point");
    const auto target = fs::absolute(directory).lexically_normal();
    if (target.filename().empty() || !fs::is_directory(target.parent_path()))
        throw std::invalid_argument("paired output requires a new directory under an existing parent");
    std::vector<fs::path> owned;
    owned.reserve(6);
    const std::array<const char*, 6> names{"A.csv", "A.csv.manifest.json", "B.csv", "B.csv.manifest.json", "comparison.html", "comparison.json"};
    // Construct all ownership bookkeeping before acquiring a directory.
    const auto staging = target / (".building-" + std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
    std::array<fs::path, 6> staged, published;
    for (std::size_t i = 0; i < names.size(); ++i) {
        staged[i] = staging / names[i];
        published[i] = target / names[i];
    }
    if (!fs::create_directory(target))
        throw std::runtime_error("paired output directory already exists");
    bool stageOwned = false;
    try {
        if (!fs::create_directory(staging))
            throw std::runtime_error("paired private staging directory already exists");
        stageOwned = true;
        const auto file = [&](const char* name) {
            if (hook)
                hook(name);
            return staging / name;
        };
        const auto writeSide = [&](bool a) {
            const auto& original = a ? pair.requestA() : pair.requestB();
            const auto csv = file(a ? "A.csv" : "B.csv");
            if (original.extendedModel) {
                storage::ExtendedCsvWriter w(csv, original.extended);
                for (const auto& r : pair.journal())
                    w.write(*(a ? r->extendedA : r->extendedB));
                w.close();
            } else {
                storage::CsvWriter w(csv, original.config);
                for (const auto& r : pair.journal())
                    w.write(a ? r->a : r->b);
                w.close();
            }
            checkFileSize(csv);
            auto request = original;
            request.stopAfterSteps = f.acceptedStep;
            auto m = describe(request, entryPoint);
            m.events = pair.events();
            m.replayable = true;
            m.replayNote = "actual paired accepted-step journal; recomputation not performed; scientific_validation=unvalidated";
            attachCsv(m, csv);
            writeManifest(m, file(a ? "A.csv.manifest.json" : "B.csv.manifest.json"));
        };
        writeSide(true);
        writeSide(false);
        const auto html = file("comparison.html");
        writeExperimentReport({staging / "A.csv.manifest.json", staging / "B.csv.manifest.json", html});
        const auto model = describe(pair.requestA(), entryPoint);
        const auto& c = base(pair.requestA());
        Json out;
        auto& o = out.object;
        o["schema"] = Json::string("vehicle-paired-comparison-1");
        o["scientific_validation"] = Json::string("unvalidated");
        o["execution_status"] = Json::string(statusText(f.status));
        o["recording_status"] = Json::string(f.status == RunStatus::Completed ? "completed" : "partial (accepted-step boundary)");
        o["source"] = Json::string(pair.request().sourceNote);
        o["entry_point"] = Json::string(entryPoint);
        o["model"] = Json::string(model.model);
        o["model_version"] = Json::string(model.modelVersion);
        o["integrator"] = Json::string(model.integrator);
        o["step_s"] = Json::number(c.stepS);
        o["duration_s"] = Json::number(c.durationS);
        o["accepted_steps"] = Json::integer(f.acceptedStep);
        o["samples"] = Json::integer(pair.journal().size());
        o["generation"] = Json::integer(f.generation);
        o["start_time_s"] = Json::number(pair.journal().front()->a.timeS);
        o["end_time_s"] = Json::number(f.a.timeS);
        o["common_frozen_options_without_cda"] = optionJson(frozenOptions(pair.requestA()), true);
        o["delta_definition"] = Json::string("A-B");
        o["delta_speed_m_s"] = Json::number(f.deltaSpeedMps);
        o["delta_distance_m"] = Json::number(f.deltaDistanceM);
        o["coordinates"] = Json::string("SI; right-handed world Z up; body X forward,Y left; distance/speed along road tangent; independent experiments, no vehicle interaction");
        o["report_file"] = Json::string("comparison.html");
        o["report_sha256"] = Json::string(sha256File(html));
        for (bool a : {true, false}) {
            const std::string id = a ? "A" : "B", csv = id + ".csv", manifest = csv + ".manifest.json";
            Json side;
            auto& s = side.object;
            s["id"] = Json::string(id);
            s["body"] = Json::string(a ? pair.request().bodyA : pair.request().bodyB);
            s["display_geometry_version"] = Json::string("original-display-profile-1");
            s["real_vehicle_data"] = Json::string("缺失");
            s["drag_area_m2"] = Json::number(a ? pair.request().dragAreaAM2 : pair.request().dragAreaBM2);
            s["roof_drag_area_m2"] = pair.requestA().extendedModel ? Json::number(pair.requestA().extended.roofDragAreaM2) : Json::string("not applicable");
            s["units"] = Json::string("m^2");
            s["provenance"] = Json::string("assumed");
            s["calibration"] = Json::string("uncalibrated");
            s["source_reference"] = Json::string("手动假设参数；非厂家/CFD；外壳不推导阻力");
            s["csv_file"] = Json::string(csv);
            s["csv_sha256"] = Json::string(sha256File(staging / csv));
            s["manifest_file"] = Json::string(manifest);
            s["manifest_sha256"] = Json::string(sha256File(staging / manifest));
            o[id] = std::move(side);
        }
        const auto marker = file("comparison.json");
        std::ofstream stream;
        stream.exceptions(std::ios::failbit | std::ios::badbit);
        stream.open(marker, std::ios::binary);
        stream << dynamic_io::compact(out) << '\n';
        stream.close();
        // Atomic no-overwrite publication for each member. Register ownership
        // only after the hard link succeeds; never truncate a competing file.
        // The final marker is always published last.
        for (std::size_t i = 0; i < names.size(); ++i) {
            fs::create_hard_link(staged[i], published[i]);
            owned.push_back(std::move(published[i]));
        }
        for (const auto& path : staged)
            fs::remove(path);
        fs::remove(staging);
        stageOwned = false;
    } catch (const std::exception& e) {
        std::string cleanup;
        for (auto it = owned.rbegin(); it != owned.rend(); ++it) {
            std::error_code ec;
            fs::remove(*it, ec);
            if (ec)
                cleanup += "; cleanup failed: " + it->string() + ": " + ec.message();
        }
        if (stageOwned) {
            for (const auto& path : staged) {
                std::error_code ec;
                fs::remove(path, ec);
                if (ec)
                    cleanup += "; staging cleanup failed: " + path.string();
            }
            std::error_code ec;
            fs::remove(staging, ec);
            if (ec)
                cleanup += "; private staging directory retained: " + staging.string();
        }
        std::error_code ec;
        fs::remove(target, ec);
        if (ec)
            cleanup += "; new directory not removed (may contain unknown files): " + target.string();
        throw std::runtime_error(std::string("paired bundle incomplete: ") + e.what() + cleanup);
    }
}
} // namespace vehicle::app
