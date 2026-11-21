#pragma once

#include "vehicle/prototype_definition.hpp"
#include "vehicle/prototype_dynamics.hpp"
#include "vehicle/prototype_electrical.hpp"
#include "vehicle/prototype_thermal.hpp"
#include <functional>
#include <memory>
#include <stdexcept>
#include <string_view>

namespace vehicle::app {
inline constexpr std::string_view prototypeSessionSchema = "prototype-joint-session-1";
// Input JSON stays on session-1. A battery without a thermal module publishes this
// schema so the fixed temperature is inside the canonical identity, not the initial state.
inline constexpr std::string_view prototypeFixedTemperatureSessionSchema = "prototype-joint-session-2";
inline constexpr std::string_view prototypeJointIntegrator = "dormand-prince-54-prototype-joint-1";

// Engineering error budgets, not temperature/scientific acceptance thresholds.
struct PrototypeJointSettings {
    double relativeTolerance = 1e-8;
    double socAbsoluteTolerance = 1e-10;
    double temperatureAbsoluteToleranceK = 1e-7;
    double chargeAbsoluteToleranceC = 1e-6;
    double electricalWorkAbsoluteToleranceJ = 1e-6;
    double thermalWorkAbsoluteToleranceJ = 1e-6;
    double socRateScale = 1;
    double temperatureRateScaleK = 1;
};
enum class PrototypeTrialReason { Accepted,
                                  EmbeddedError,
                                  RateLimit,
                                  Failed };
struct PrototypeStepTrace {
    std::string trialId;
    double startTimeS{}, timeS{}, stepS{};
    double mechanicalErrorNorm{}, auxiliaryErrorNorm{}, errorNorm{}, ratePerS{};
    PrototypeTrialReason reason = PrototypeTrialReason::Failed;
    std::array<double, 7> stageTimesS{};
    unsigned completedStages{};
    bool operator==(const PrototypeStepTrace&) const = default;
};

struct PrototypeSessionDefinition {
    prototype::PrototypeDefinition declaration;
    component_suspension::FullDefinition mechanical;
    component_suspension::FullInitial initial;
    double stepS{}, endTimeS{};
    std::optional<prototype::BatteryDefinition> battery;
    prototype::ElectricalInventory electricalInitial;
    double batteryTemperatureK{};
    std::optional<prototype::ThermalDefinition> thermal;
    prototype::ThermalState thermalInitial;
    PrototypeJointSettings jointSolver;
};

struct PrototypeFrozenIdentity {
    std::string canonical, canonicalSha256, capabilitySha256, sourceSha256;
    std::string mechanicalSha256, electricalSha256, thermalSha256, initialSnapshotSha256;
    std::string integrator;
    double stepS{}, endTimeS{};
    // identitySchema is the canonical-byte prefix actually frozen. legacy* is the
    // exact session-1 encoding kept only for a fixed-temperature session; it is empty
    // when that historical variant does not exist.
    std::string identitySchema;
    std::string legacyCanonical, legacyCanonicalSha256;
    bool fixedTemperatureCanonical = false;
};

// Every instance owns const data. Worker/session publication shares this object,
// never a mutable solver or a caller-owned state buffer.
class PrototypeSnapshot final {
  public:
    struct Data {
        std::uint64_t acceptedSteps{};
        component_suspension::FullState mechanical;
        prototype::ElectricalInventory electrical;
        prototype::ThermalState thermal;
        bool hasElectrical = false, hasThermal = false;
        bool jointIntegrated = false;  // false only for archival snapshot-1 playback
        double thermalBoundaryHeatJ{}; // signed outward heat, integrated at the same stages
        std::vector<PrototypeStepTrace> solverTrace;
        bool operator==(const Data&) const = default;
    };
    explicit PrototypeSnapshot(Data);
    // Parses the exact canonical snapshot bytes used by recorded journals. The
    // reconstructed object must reproduce the same bytes and SHA-256.
    static std::shared_ptr<const PrototypeSnapshot>
    fromCanonicalBytes(std::string_view bytes);
    std::uint64_t acceptedSteps() const noexcept;
    double timeS() const noexcept;
    const component_suspension::FullState& mechanical() const noexcept;
    const prototype::ElectricalInventory& electrical() const noexcept;
    const prototype::ThermalState& thermal() const noexcept;
    bool hasElectrical() const noexcept;
    bool hasThermal() const noexcept;
    double thermalBoundaryHeatJ() const noexcept;
    const std::vector<PrototypeStepTrace>& solverTrace() const noexcept;
    std::array<double, 10> workJ() const noexcept;
    const std::string& canonicalBytes() const noexcept;
    const std::string& sha256() const noexcept;
    bool operator==(const PrototypeSnapshot&) const;

  private:
    struct Impl;
    std::shared_ptr<const Impl> impl_;
};

class PreparedPrototypeRun;
class PrototypeJournal;
class PrototypeInteractiveSession;
PreparedPrototypeRun preparePrototype(PrototypeSessionDefinition);

class PreparedPrototypeRun final {
  public:
    PreparedPrototypeRun(PreparedPrototypeRun&&) noexcept;
    PreparedPrototypeRun& operator=(PreparedPrototypeRun&&) noexcept;
    ~PreparedPrototypeRun();
    PreparedPrototypeRun(const PreparedPrototypeRun&) = delete;
    const PrototypeFrozenIdentity& identity() const;
    const PrototypeSessionDefinition& configuration() const;
    // Admits one recorded identity. Current fixed-temperature bytes must match
    // session-2, including battery.fixedTemperature.K. Historical bytes are admitted
    // only when backend, canonical bytes and configuration_sha256 all match the
    // exact session-1 encoding. A failed current match is never retried as legacy.
    void admitRecordedIdentity(std::string_view backend, std::string_view canonicalBytes,
                               std::string_view configurationSha256);

  private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
    explicit PreparedPrototypeRun(std::unique_ptr<Impl>);
    friend PreparedPrototypeRun preparePrototype(PrototypeSessionDefinition);
    friend class PrototypeInteractiveSession;
};

enum class PrototypeSessionPhase { Prepared,
                                   Running,
                                   Paused,
                                   Completed,
                                   Failed,
                                   Cancelled };
struct PrototypeJointFailure {
    std::string code, path, stageId;
    double timeS{};
    unsigned acceptedInternalSteps{};
    std::shared_ptr<const PrototypeSnapshot> privatePrefix; // uncommitted diagnostic only
    std::vector<PrototypeStepTrace> trace;
};
enum class PrototypeSessionErrorCode { InvalidState,
                                       StaleSnapshot,
                                       SolverFailure,
                                       RecordingFailure,
                                       IncompleteRecording };
class PrototypeSessionError final : public std::runtime_error {
  public:
    PrototypeSessionError(PrototypeSessionErrorCode, const std::string&);
    PrototypeSessionErrorCode code() const noexcept { return code_; }

  private:
    PrototypeSessionErrorCode code_;
};
struct PrototypeSessionState {
    PrototypeSessionPhase phase = PrototypeSessionPhase::Prepared;
    std::shared_ptr<const PrototypeSnapshot> snapshot, lastRecorded;
    std::size_t recordedSamples{};
    std::uint64_t sessionId{}, epoch{};
    bool recordingFailed = false, recordingComplete = false;
    std::string diagnostic;
    std::shared_ptr<const PrototypeJointFailure> jointFailure;
};
struct PrototypeStepToken {
    std::uint64_t sessionId{}, epoch{}, acceptedSteps{};
    std::string parentSha256;
    double targetTimeS{};
};
struct PrototypeWorkerSnapshot {
    PrototypeStepToken token;
    std::shared_ptr<const PrototypeSnapshot> snapshot;
};
namespace testing {
// Runs immediately before a journal write. No solver inputs or results are mutable.
using PrototypeJournalHook = std::function<void(std::uint64_t)>;
} // namespace testing

// Public commands are serialized by the caller. A worker may evaluate a ticket,
// but only commitStep publishes it, and only at the same epoch and parent hash.
class PrototypeInteractiveSession final {
  public:
    PrototypeInteractiveSession(PreparedPrototypeRun&&, std::size_t recordingCapacity);
    PrototypeInteractiveSession(PreparedPrototypeRun&&, std::size_t recordingCapacity,
                                const testing::PrototypeJournalHook&);
    ~PrototypeInteractiveSession();
    PrototypeInteractiveSession(const PrototypeInteractiveSession&) = delete;
    PrototypeInteractiveSession& operator=(const PrototypeInteractiveSession&) = delete;
    const PrototypeFrozenIdentity& identity() const;
    const PrototypeSessionDefinition& configuration() const;
    PrototypeSessionState state() const;
    const PrototypeJournal& journal() const;
    void start();
    void pause();
    void step();
    void reset();
    void complete();
    void cancel();
    PrototypeStepToken stepToken() const;
    PrototypeWorkerSnapshot evaluateStep(const PrototypeStepToken&);
    void commitStep(const PrototypeWorkerSnapshot&);

  private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};
} // namespace vehicle::app
