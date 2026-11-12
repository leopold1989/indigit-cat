#include "vehicle/prototype_application.hpp"
// allow: SIZE_OK - one atomic joint-solver/session ownership boundary; the task fixes this translation unit.
#include "vehicle/common/sha256.hpp"
#include "vehicle/prototype_recording.hpp"
#include <atomic>
#include <charconv>
#include <cmath>
#include <map>

namespace vehicle::app {
namespace {
void require(bool ok, const std::string& message) {
    if (!ok)
        throw std::invalid_argument("prototype session: " + message);
}
struct Encoding {
    std::map<std::string, std::string> fields;
    void text(std::string_view key, std::string_view value) { fields.emplace(std::string(key), std::string(value)); }
    void number(std::string_view key, double value) {
        if (!std::isfinite(value))
            throw std::invalid_argument("prototype session: nonfinite identity value");
        char buffer[64];
        auto result = std::to_chars(buffer, buffer + sizeof buffer, value == 0 ? 0 : value,
                                    std::chars_format::general, 17);
        require(result.ec == std::errc{}, "number encoding failed");
        text(key, {buffer, result.ptr});
    }
    std::string bytes(std::string_view schema) const {
        std::string result(schema);
        for (const auto& [key, value] : fields)
            result += std::to_string(key.size()) + ":" + key + std::to_string(value.size()) + ":" + value;
        return result;
    }
};
std::string snapshotBytes(const PrototypeSnapshot::Data& data) {
    Encoding e;
    e.text("steps", std::to_string(data.acceptedSteps));
    const auto& m = data.mechanical;
    e.text("configuration", m.configurationSha256);
    e.text("initial", m.initialStateSha256);
    for (const auto& [key, value] : std::initializer_list<std::pair<const char*, double>>{
             {"time", m.timeS}, {"E0", m.E0J}, {"Estatic", m.EstaticJ},
             {"excitation", m.excitationScaleJ}, {"anchor.time", m.anchor.time0S},
             {"anchor.excitation", m.anchor.excitationScale0J}})
        e.number(key, value);
    for (std::size_t i = 0; i < m.y.size(); ++i)
        e.number("y" + std::to_string(i), m.y[i]);
    for (std::size_t i = 0; i < 14; ++i) {
        e.number("q0." + std::to_string(i), m.anchor.q0[i]);
        e.number("v0." + std::to_string(i), m.anchor.v0[i]);
    }
    e.text("electrical.present", data.hasElectrical ? "1" : "0");
    const auto& b = data.electrical;
    for (const auto& [key, value] : std::initializer_list<std::pair<const char*, double>>{
             {"battery.time", b.timeS}, {"battery.soc", b.soc}, {"battery.charge", b.chargeOutC},
             {"battery.net", b.dcNetJ}, {"battery.draw", b.dcDrawJ}, {"battery.return", b.dcReturnJ},
             {"battery.ohmic", b.ohmicLossJ}})
        e.number(key, value);
    e.text("thermal.present", data.hasThermal ? "1" : "0");
    e.number("thermal.time", data.thermal.timeS);
    e.number("thermal.temperature", data.thermal.temperatureK);
    for (const auto& [owner, heat] : data.thermal.portHeatJ)
        e.number("thermal.port." + owner, heat);
    return e.bytes("prototype-snapshot-1");
}
class JointSolver final {
  public:
    explicit JointSolver(PrototypeSessionDefinition definition)
        : definition_(std::move(definition)), mechanical_(definition_.mechanical) {
        if (definition_.battery)
            battery_.emplace(*definition_.battery);
        if (definition_.thermal)
            thermal_.emplace(*definition_.thermal);
        require(definition_.mechanical.contact && definition_.mechanical.contact->assembly,
                "mechanical assembly missing");
        require(definition_.declaration.assembly().configurationSha256() ==
                    definition_.mechanical.contact->assembly->configurationSha256(),
                "declaration and mechanical assemblies differ");
        PrototypeSnapshot::Data initial;
        initial.mechanical = mechanical_.initialize(definition_.initial);
        initial.electrical = definition_.electricalInitial;
        initial.thermal = definition_.thermalInitial;
        initial.hasElectrical = battery_.has_value();
        initial.hasThermal = thermal_.has_value();
        validate(initial);
        initial_ = std::make_shared<const PrototypeSnapshot>(std::move(initial));
        freezeIdentity();
    }
    const PrototypeSessionDefinition& definition() const noexcept { return definition_; }
    const PrototypeFrozenIdentity& identity() const noexcept { return identity_; }
    std::shared_ptr<const PrototypeSnapshot> initial() const noexcept { return initial_; }
    std::shared_ptr<const PrototypeSnapshot> advance(const PrototypeSnapshot& accepted, double target) const {
        auto result = mechanical_.advance(accepted.mechanical(), {"public-step-" + std::to_string(accepted.acceptedSteps() + 1), target});
        require(result.outcome == component_suspension::Outcome::TargetReached && result.finalState.timeS == target,
                "mechanical stop boundary is not a completed public step");
        PrototypeSnapshot::Data next;
        next.acceptedSteps = accepted.acceptedSteps() + 1;
        next.mechanical = result.finalState;
        next.electrical = accepted.electrical();
        next.thermal = accepted.thermal();
        next.hasElectrical = accepted.hasElectrical();
        next.hasThermal = accepted.hasThermal();
        const auto& evaluation = result.endpointStage.inputs.stagePorts;
        const auto* shaft = evaluation && evaluation->shaft ? &*evaluation->shaft : nullptr;
        const double duration = target - accepted.timeS();
        double batteryHeatW = 0;
        if (battery_) {
            require(shaft && shaft->dcPowerW, "battery requires a same-stage DC port");
            const double dc = shaft->dcPowerW->value;
            const double temperature = thermal_ ? accepted.thermal().temperatureK : definition_.batteryTemperatureK;
            prototype::ElectricalInterval interval{temperature, duration, dc, std::nullopt};
            if (dc < 0) {
                require(shaft->batteryRegenerationSupported, "negative DC without admitted regeneration");
                prototype::RegenCommand regen;
                regen.negativeTorqueMapAdmitted = regen.regenRequired = true;
                regen.requestedAbsorptionPowerW = std::max(0., -shaft->wheelPowerW.value);
                regen.batteryPortPowerW = dc;
                interval.regen = regen;
            }
            batteryHeatW = battery_->solveCurrent(accepted.electrical().soc, temperature, dc).ohmicLossW;
            next.electrical = battery_->commit(accepted.electrical(), {interval});
        }
        if (thermal_) {
            std::vector<prototype::ThermalHeatPort> heat;
            auto add = [&](std::string owner, double power) {
                require(std::isfinite(power) && power >= 0, owner + " heat must be finite and nonnegative");
                heat.push_back({std::move(owner), power});
            };
            if (shaft) {
                if (shaft->sourceLossW)
                    add("powertrain-source", shaft->sourceLossW->value);
                add("transmission", shaft->gearLossW.value);
            }
            if (battery_)
                add("battery-ohmic", batteryHeatW);
            // Public-endpoint port coupling is explicit and unvalidated; no internal-stage accuracy claim.
            next.thermal = thermal_->commit(accepted.thermal(), {{duration, heat, true}});
        }
        if (battery_)
            require(next.electrical.timeS == target, "electrical/mechanical commit time mismatch");
        if (thermal_)
            require(next.thermal.timeS == target, "thermal/mechanical commit time mismatch");
        return std::make_shared<const PrototypeSnapshot>(std::move(next));
    }

  private:
    void validate(const PrototypeSnapshot::Data& initial) const {
        const double time = initial.mechanical.timeS;
        require(std::isfinite(definition_.stepS) && definition_.stepS > 0 && std::isfinite(definition_.endTimeS) &&
                    definition_.endTimeS > time && definition_.endTimeS <= definition_.mechanical.domain->timeS->hi &&
                    definition_.endTimeS <= definition_.mechanical.program->timeS->hi,
                "invalid public step/end time");
        if (battery_) {
            const auto& b = initial.electrical;
            for (double value : {b.timeS, b.soc, b.chargeOutC, b.dcNetJ, b.dcDrawJ, b.dcReturnJ, b.ohmicLossJ})
                require(std::isfinite(value), "nonfinite initial battery inventory");
            require(b.timeS == time && b.dcDrawJ >= 0 && b.dcReturnJ >= 0 && b.ohmicLossJ >= 0 &&
                        b.soc >= battery_->definition().soc.lo && b.soc <= battery_->definition().soc.hi,
                    "initial battery inventory outside its domain");
            const double temperature = thermal_ ? initial.thermal.temperatureK : definition_.batteryTemperatureK;
            require(std::isfinite(temperature), "battery temperature missing");
            (void)battery_->openCircuitVoltage(b.soc);
            (void)battery_->resistance(b.soc, temperature);
        }
        if (thermal_) {
            const auto& t = initial.thermal;
            require(t.timeS == time && t.temperatureK >= thermal_->definition().temperatureK.lo &&
                        t.temperatureK <= thermal_->definition().temperatureK.hi,
                    "initial thermal state outside its domain");
            for (const auto& [owner, heat] : t.portHeatJ)
                require(!owner.empty() && std::isfinite(heat) && heat >= 0, "invalid initial heat inventory");
        }
    }
    void freezeIdentity() {
        Encoding sources, frozen;
        sources.text("declaration", definition_.declaration.canonicalBytes());
        sources.text("mechanical", mechanical_.canonicalBytes());
        frozen.text("declaration", definition_.declaration.canonicalBytes());
        frozen.text("mechanical", mechanical_.canonicalBytes());
        for (int electrical = 0; electrical < 2; ++electrical) {
            const bool present = electrical == 0 ? battery_.has_value() : thermal_.has_value();
            const std::string bytes = electrical == 0 ? (battery_ ? battery_->canonicalBytes() : "") : (thermal_ ? thermal_->canonicalBytes() : "");
            const std::string key = electrical == 0 ? "battery" : "thermal";
            sources.text(key, present ? bytes : "absent");
            frozen.text(key, present ? bytes : "absent");
        }
        identity_.capabilitySha256 = definition_.declaration.configurationSha256();
        identity_.sourceSha256 = common::sha256(sources.bytes("prototype-source-bindings-1"));
        identity_.mechanicalSha256 = mechanical_.configurationSha256();
        identity_.electricalSha256 = battery_ ? battery_->configurationSha256() : "";
        identity_.thermalSha256 = thermal_ ? thermal_->configurationSha256() : "";
        identity_.initialSnapshotSha256 = initial_->sha256();
        identity_.integrator = definition_.mechanical.solver->integratorContract;
        identity_.stepS = definition_.stepS;
        identity_.endTimeS = definition_.endTimeS;
        frozen.text("sources", identity_.sourceSha256);
        frozen.text("initial", identity_.initialSnapshotSha256);
        frozen.number("step", identity_.stepS);
        frozen.number("end", identity_.endTimeS);
        identity_.canonical = frozen.bytes(std::string(prototypeSessionSchema));
        identity_.canonicalSha256 = common::sha256(identity_.canonical);
    }
    PrototypeSessionDefinition definition_;
    prototype::PrototypeDynamics mechanical_;
    std::optional<prototype::BatteryModel> battery_;
    std::optional<prototype::ThermalModel> thermal_;
    std::shared_ptr<const PrototypeSnapshot> initial_;
    PrototypeFrozenIdentity identity_;
};
std::uint64_t nextSessionId() {
    static std::atomic<std::uint64_t> sequence{0};
    return sequence.fetch_add(1, std::memory_order_relaxed) + 1;
}
} // namespace
struct PrototypeSnapshot::Impl {
    explicit Impl(Data value) : data(std::move(value)), canonical(snapshotBytes(data)), hash(common::sha256(canonical)) {}
    Data data;
    std::string canonical, hash;
};
PrototypeSnapshot::PrototypeSnapshot(Data data) : impl_(std::make_shared<const Impl>(std::move(data))) {}
std::shared_ptr<const PrototypeSnapshot>
PrototypeSnapshot::fromCanonicalBytes(std::string_view bytes) {
    constexpr std::string_view schema = "prototype-snapshot-1";
    require(bytes.starts_with(schema), "snapshot bytes have the wrong schema");
    std::map<std::string, std::string> fields;
    std::size_t offset = schema.size();
    const auto length = [&](std::size_t start) {
        const auto colon = bytes.find(':', start);
        require(colon != std::string_view::npos, "snapshot field length is truncated");
        std::size_t value = 0;
        const auto parsed =
            std::from_chars(bytes.data() + start, bytes.data() + colon, value);
        require(parsed.ec == std::errc{} &&
                    parsed.ptr == bytes.data() + colon &&
                    colon > start,
                "snapshot field length is invalid");
        return std::pair{value, colon + 1};
    };
    while (offset < bytes.size()) {
        const auto [keySize, keyStart] = length(offset);
        require(keySize > 0 && keyStart <= bytes.size() &&
                    keySize <= bytes.size() - keyStart,
                "snapshot field key is truncated");
        const std::string key(bytes.substr(keyStart, keySize));
        offset = keyStart + keySize;
        const auto [valueSize, valueStart] = length(offset);
        require(valueStart <= bytes.size() &&
                    valueSize <= bytes.size() - valueStart,
                "snapshot field value is truncated");
        const std::string value(bytes.substr(valueStart, valueSize));
        require(fields.emplace(key, value).second,
                "snapshot field is duplicated");
        offset = valueStart + valueSize;
    }
    const auto text = [&](std::string_view key) -> const std::string& {
        const auto found = fields.find(std::string(key));
        require(found != fields.end(), "snapshot field is missing");
        return found->second;
    };
    const auto number = [&](std::string_view key) {
        const auto& value = text(key);
        double parsed = 0;
        const auto result = std::from_chars(
            value.data(), value.data() + value.size(), parsed);
        require(result.ec == std::errc{} &&
                    result.ptr == value.data() + value.size() &&
                    std::isfinite(parsed),
                "snapshot number is invalid");
        return parsed;
    };
    const auto integer = [&](std::string_view key) {
        const auto& value = text(key);
        std::uint64_t parsed = 0;
        const auto result = std::from_chars(
            value.data(), value.data() + value.size(), parsed);
        require(result.ec == std::errc{} &&
                    result.ptr == value.data() + value.size(),
                "snapshot integer is invalid");
        return parsed;
    };
    const auto present = [&](std::string_view key) {
        const auto& value = text(key);
        require(value == "0" || value == "1",
                "snapshot presence flag is invalid");
        return value == "1";
    };

    Data data;
    data.acceptedSteps = integer("steps");
    data.mechanical.configurationSha256 = text("configuration");
    data.mechanical.initialStateSha256 = text("initial");
    data.mechanical.timeS = number("time");
    data.mechanical.E0J = number("E0");
    data.mechanical.EstaticJ = number("Estatic");
    data.mechanical.excitationScaleJ = number("excitation");
    data.mechanical.anchor.time0S = number("anchor.time");
    data.mechanical.anchor.excitationScale0J =
        number("anchor.excitation");
    for (std::size_t i = 0; i < data.mechanical.y.size(); ++i)
        data.mechanical.y[i] = number("y" + std::to_string(i));
    for (std::size_t i = 0; i < data.mechanical.anchor.q0.size(); ++i) {
        data.mechanical.anchor.q0[i] = number("q0." + std::to_string(i));
        data.mechanical.anchor.v0[i] = number("v0." + std::to_string(i));
    }
    data.hasElectrical = present("electrical.present");
    data.electrical.timeS = number("battery.time");
    data.electrical.soc = number("battery.soc");
    data.electrical.chargeOutC = number("battery.charge");
    data.electrical.dcNetJ = number("battery.net");
    data.electrical.dcDrawJ = number("battery.draw");
    data.electrical.dcReturnJ = number("battery.return");
    data.electrical.ohmicLossJ = number("battery.ohmic");
    data.hasThermal = present("thermal.present");
    data.thermal.timeS = number("thermal.time");
    data.thermal.temperatureK = number("thermal.temperature");
    constexpr std::string_view heatPrefix = "thermal.port.";
    for (const auto& [key, value] : fields) {
        if (!key.starts_with(heatPrefix))
            continue;
        require(key.size() > heatPrefix.size(),
                "snapshot thermal port owner is empty");
        double heat = 0;
        const auto result =
            std::from_chars(value.data(), value.data() + value.size(), heat);
        require(result.ec == std::errc{} &&
                    result.ptr == value.data() + value.size() &&
                    std::isfinite(heat),
                "snapshot thermal port heat is invalid");
        data.thermal.portHeatJ.emplace(key.substr(heatPrefix.size()), heat);
    }
    auto result = std::make_shared<const PrototypeSnapshot>(std::move(data));
    require(result->canonicalBytes() == bytes,
            "snapshot bytes are not canonical");
    return result;
}
std::uint64_t PrototypeSnapshot::acceptedSteps() const noexcept { return impl_->data.acceptedSteps; }
double PrototypeSnapshot::timeS() const noexcept { return impl_->data.mechanical.timeS; }
const component_suspension::FullState& PrototypeSnapshot::mechanical() const noexcept { return impl_->data.mechanical; }
const prototype::ElectricalInventory& PrototypeSnapshot::electrical() const noexcept { return impl_->data.electrical; }
const prototype::ThermalState& PrototypeSnapshot::thermal() const noexcept { return impl_->data.thermal; }
bool PrototypeSnapshot::hasElectrical() const noexcept { return impl_->data.hasElectrical; }
bool PrototypeSnapshot::hasThermal() const noexcept { return impl_->data.hasThermal; }
std::array<double, 10> PrototypeSnapshot::workJ() const noexcept {
    std::array<double, 10> result{};
    std::copy_n(impl_->data.mechanical.y.begin() + 28, 10, result.begin());
    return result;
}
const std::string& PrototypeSnapshot::canonicalBytes() const noexcept { return impl_->canonical; }
const std::string& PrototypeSnapshot::sha256() const noexcept { return impl_->hash; }
bool PrototypeSnapshot::operator==(const PrototypeSnapshot& other) const { return canonicalBytes() == other.canonicalBytes(); }
struct PreparedPrototypeRun::Impl {
    explicit Impl(std::unique_ptr<JointSolver> value) : solver(std::move(value)), identity(solver->identity()) {}
    std::unique_ptr<JointSolver> solver;
    PrototypeFrozenIdentity identity;
    bool used = false;
};
PreparedPrototypeRun::PreparedPrototypeRun(std::unique_ptr<Impl> impl) : impl_(std::move(impl)) {}
PreparedPrototypeRun::PreparedPrototypeRun(PreparedPrototypeRun&&) noexcept = default;
PreparedPrototypeRun& PreparedPrototypeRun::operator=(PreparedPrototypeRun&&) noexcept = default;
PreparedPrototypeRun::~PreparedPrototypeRun() = default;
const PrototypeFrozenIdentity& PreparedPrototypeRun::identity() const {
    require(bool(impl_), "moved preparation");
    return impl_->identity;
}
const PrototypeSessionDefinition& PreparedPrototypeRun::configuration() const {
    require(bool(impl_), "moved preparation");
    return impl_->solver->definition();
}
PreparedPrototypeRun preparePrototype(PrototypeSessionDefinition definition) {
    try {
        return PreparedPrototypeRun(std::make_unique<PreparedPrototypeRun::Impl>(std::make_unique<JointSolver>(std::move(definition))));
    } catch (const std::exception& e) {
        throw std::invalid_argument("preparePrototype: " + std::string(e.what()));
    }
}
PrototypeSessionError::PrototypeSessionError(PrototypeSessionErrorCode code, const std::string& message)
    : std::runtime_error(message), code_(code) {}
struct PrototypeInteractiveSession::Impl {
    static JointSolver& selectSolver(PreparedPrototypeRun& prepared) {
        require(prepared.impl_ && !prepared.impl_->used, "preparation consumed");
        return *prepared.impl_->solver;
    }
    Impl(PreparedPrototypeRun&& value, std::size_t size, testing::PrototypeJournalHook journalHook)
        : prepared(std::move(value)), solver(selectSolver(prepared)), capacity(size), sessionId(nextSessionId()), hook(std::move(journalHook)) {
        require(capacity > 0, "recording capacity zero");
        accepted = solver.initial();
        journal = std::make_unique<PrototypeJournal>(prepared.identity(), capacity, hook);
        journal->append(accepted);
        prepared.impl_->used = true;
    }
    void active() const {
        if (phase != PrototypeSessionPhase::Prepared && phase != PrototypeSessionPhase::Running && phase != PrototypeSessionPhase::Paused)
            throw PrototypeSessionError(PrototypeSessionErrorCode::InvalidState, "prototype session is not active");
    }
    void current(const PrototypeStepToken& token) const {
        if (token.sessionId != sessionId || token.epoch != epoch || token.acceptedSteps != accepted->acceptedSteps() ||
            token.parentSha256 != accepted->sha256())
            throw PrototypeSessionError(PrototypeSessionErrorCode::StaleSnapshot, "stale prototype worker snapshot");
    }
    void fail(const std::exception& error, bool recording) {
        phase = PrototypeSessionPhase::Failed;
        recordingFailed = recording;
        diagnostic = error.what();
    }
    const PrototypeFrozenIdentity& identity() const { return prepared.identity(); }
    PreparedPrototypeRun prepared;
    JointSolver& solver;
    std::size_t capacity;
    std::uint64_t sessionId, epoch = 1;
    testing::PrototypeJournalHook hook;
    std::unique_ptr<PrototypeJournal> journal;
    std::shared_ptr<const PrototypeSnapshot> accepted;
    PrototypeSessionPhase phase = PrototypeSessionPhase::Prepared;
    bool recordingFailed = false;
    std::string diagnostic;
};
PrototypeInteractiveSession::PrototypeInteractiveSession(PreparedPrototypeRun&& p, std::size_t c)
    : PrototypeInteractiveSession(std::move(p), c, {}) {}
PrototypeInteractiveSession::PrototypeInteractiveSession(PreparedPrototypeRun&& p, std::size_t c,
                                                         const testing::PrototypeJournalHook& h)
    : impl_(std::make_unique<Impl>(std::move(p), c, h)) {}
PrototypeInteractiveSession::~PrototypeInteractiveSession() = default;
const PrototypeFrozenIdentity& PrototypeInteractiveSession::identity() const { return impl_->prepared.identity(); }
const PrototypeSessionDefinition& PrototypeInteractiveSession::configuration() const { return impl_->prepared.configuration(); }
const PrototypeJournal& PrototypeInteractiveSession::journal() const { return *impl_->journal; }
PrototypeSessionState PrototypeInteractiveSession::state() const {
    const auto& samples = impl_->journal->samples();
    return {impl_->phase, impl_->accepted, samples.back(), samples.size(), impl_->sessionId, impl_->epoch,
            impl_->recordingFailed,
            impl_->phase == PrototypeSessionPhase::Completed && impl_->journal->sealed() &&
                samples.size() == impl_->accepted->acceptedSteps() + 1,
            impl_->diagnostic};
}
void PrototypeInteractiveSession::start() {
    if (impl_->phase == PrototypeSessionPhase::Completed)
        return;
    impl_->active();
    impl_->phase = PrototypeSessionPhase::Running;
}
void PrototypeInteractiveSession::pause() {
    if (impl_->phase == PrototypeSessionPhase::Completed)
        return;
    impl_->active();
    if (impl_->phase == PrototypeSessionPhase::Running)
        impl_->phase = PrototypeSessionPhase::Paused;
}
PrototypeStepToken PrototypeInteractiveSession::stepToken() const {
    impl_->active();
    return {impl_->sessionId, impl_->epoch, impl_->accepted->acceptedSteps(), impl_->accepted->sha256(),
            std::min(impl_->identity().endTimeS, impl_->accepted->timeS() + impl_->identity().stepS)};
}
PrototypeWorkerSnapshot PrototypeInteractiveSession::evaluateStep(const PrototypeStepToken& token) {
    impl_->active();
    impl_->current(token);
    try {
        return {token, impl_->solver.advance(*impl_->accepted, token.targetTimeS)};
    } catch (const std::exception& e) {
        impl_->fail(e, false);
        throw PrototypeSessionError(PrototypeSessionErrorCode::SolverFailure, e.what());
    }
}
void PrototypeInteractiveSession::commitStep(const PrototypeWorkerSnapshot& worker) {
    impl_->current(worker.token);
    impl_->active();
    if (!worker.snapshot || worker.snapshot->acceptedSteps() != impl_->accepted->acceptedSteps() + 1 ||
        worker.snapshot->timeS() != worker.token.targetTimeS)
        throw PrototypeSessionError(PrototypeSessionErrorCode::InvalidState, "worker snapshot does not match its ticket");
    if (worker.snapshot->mechanical().configurationSha256 != impl_->identity().mechanicalSha256 ||
        worker.snapshot->mechanical().initialStateSha256 != impl_->accepted->mechanical().initialStateSha256 ||
        worker.snapshot->hasElectrical() != impl_->accepted->hasElectrical() ||
        worker.snapshot->hasThermal() != impl_->accepted->hasThermal())
        throw PrototypeSessionError(PrototypeSessionErrorCode::InvalidState, "worker snapshot identity differs from the session");
    try {
        impl_->journal->append(worker.snapshot, worker.snapshot->timeS() == impl_->identity().endTimeS);
    } catch (const std::exception& e) {
        impl_->fail(e, true);
        throw PrototypeSessionError(PrototypeSessionErrorCode::RecordingFailure, e.what());
    }
    impl_->accepted = worker.snapshot;
    if (impl_->accepted->timeS() == impl_->identity().endTimeS)
        impl_->phase = PrototypeSessionPhase::Completed;
    else if (impl_->phase != PrototypeSessionPhase::Running)
        impl_->phase = PrototypeSessionPhase::Paused;
}
void PrototypeInteractiveSession::step() {
    if (impl_->phase == PrototypeSessionPhase::Completed)
        return;
    commitStep(evaluateStep(stepToken()));
}
void PrototypeInteractiveSession::reset() {
    try {
        auto replacement = std::make_unique<PrototypeJournal>(impl_->identity(), impl_->capacity, impl_->hook);
        replacement->append(impl_->solver.initial());
        impl_->journal = std::move(replacement);
        impl_->accepted = impl_->solver.initial();
        ++impl_->epoch;
        impl_->phase = PrototypeSessionPhase::Prepared;
        impl_->recordingFailed = false;
        impl_->diagnostic.clear();
    } catch (const std::exception& e) {
        impl_->fail(e, true);
        throw PrototypeSessionError(PrototypeSessionErrorCode::RecordingFailure, e.what());
    }
}
void PrototypeInteractiveSession::complete() {
    if (impl_->phase == PrototypeSessionPhase::Completed)
        return;
    impl_->active();
    if (impl_->accepted->timeS() != impl_->identity().endTimeS || !impl_->journal->sealed())
        throw PrototypeSessionError(PrototypeSessionErrorCode::IncompleteRecording, "prototype run has no complete accepted journal");
    impl_->phase = PrototypeSessionPhase::Completed;
}
void PrototypeInteractiveSession::cancel() {
    if (impl_->phase == PrototypeSessionPhase::Completed || impl_->phase == PrototypeSessionPhase::Cancelled)
        return;
    ++impl_->epoch;
    impl_->phase = PrototypeSessionPhase::Cancelled;
}
} // namespace vehicle::app
