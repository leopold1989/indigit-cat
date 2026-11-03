#pragma once

#include "vehicle/dynamic_recording.hpp"
#include "vehicle/paired_experiment.hpp"
#include <array>
#include <memory>
#include <optional>
#include <stdexcept>
#include <variant>

namespace vehicle::app {
enum class WorkbenchModel { Legacy,
                            Extended,
                            Dynamic };
enum class WorkbenchStatus { Unprepared,
                             Ready,
                             Running,
                             Paused,
                             Completed,
                             Failed,
                             Cancelled };
enum class WorkbenchCommand { Start,
                              Pause,
                              Resume,
                              SingleStep,
                              Advance,
                              Reset,
                              Cancel };
enum class WorkbenchErrorCode {
    InvalidInput,
    InvalidUnits,
    UnsupportedCombination,
    InvalidTransition,
    StaleSequence,
    StaleGeneration,
    StaleStep,
    CapacityExceeded,
    ExecutionFailed
};
class WorkbenchError : public std::runtime_error {
  public:
    WorkbenchError(WorkbenchErrorCode code, const std::string& message);
    WorkbenchErrorCode code() const noexcept;

  private:
    WorkbenchErrorCode code_;
};
// Internal application input only. A service resolves owned artifact IDs before
// calling this boundary; filesystem paths are not a public network protocol.
struct DynamicWorkbenchInput {
    std::filesystem::path configuration;
    double roadGrade = 0; // Import precondition, not a dynamic solver field.
};
struct WorkbenchRequest {
    std::variant<RunRequest, DynamicWorkbenchInput, PairRequest> input;
    std::string units = "SI"; // No implicit display-unit conversion.
};
struct WorkbenchQuantity {
    std::string name;
    std::optional<double> value;
    std::string unit, frame;
    std::optional<std::string> point;
    std::string pointUnavailableReason;
    std::string meaning, unavailableReason;
};
// Native reduced-model references, not mesh-derived physical geometry.
struct WorkbenchForceProjection {
    std::string name;
    std::array<double, 3> pointM, vectorN;
};
struct WorkbenchSpatial {
    std::array<double, 3> positionM;
    std::array<double, 4> quaternionWxyz;
    std::vector<WorkbenchForceProjection> forces;
};
struct WorkbenchSideSnapshot {
    std::string id;
    Powertrain powertrain = Powertrain::Electric;
    bool mappedAeroSelected = false;
    Snapshot motion;
    WorkbenchSpatial spatial;
    // Exact native projection. Respect its support flags: dynamic engine heat,
    // boost and demo gear index are placeholders, not physical measurements.
    std::optional<ExtendedSnapshot> extended;
    // Actual dynamic accepted result before a manual control pause. Never a
    // relabelled public snapshot; bounded by the same retained journal window.
    std::optional<ExtendedSnapshot> acceptedRecording;
    std::vector<WorkbenchQuantity> quantities;
};
struct WorkbenchSnapshot {
    WorkbenchModel model = WorkbenchModel::Legacy;
    std::string modelVersion, integrator;
    std::uint64_t generation = 0, acceptedStep = 0, lastCommandSequence = 0;
    WorkbenchStatus status = WorkbenchStatus::Unprepared;
    std::string units = "SI";
    std::string coordinates = "right-handed world Z up; body X forward, Y left; grade uses road tangent/normal; flat extended uses body longitudinal velocity and yaw-only world path; scalar projections are not 3D wrenches";
    std::vector<WorkbenchSideSnapshot> sides;
    std::optional<DynamicFrozenIdentity> dynamicIdentity;
    std::string diagnostic;
    std::string scientificStatus = "unvalidated";
    bool durable = false; // Integration completion is never persistence confirmation.
};
// Synchronous single owner. Every call is serialized at a public-step boundary.
// Rendering holds const snapshots only and has no mutable solver access.
class WorkbenchSession {
  public:
    // Exact retained-sample capacity, including t=0. A full buffer rejects before
    // physics advances. There is no auto-drop, hidden run-length cap or backend
    // history: only current native state and this bounded window are retained.
    explicit WorkbenchSession(std::size_t journalCapacity);
    ~WorkbenchSession();
    WorkbenchSession(const WorkbenchSession&) = delete;
    WorkbenchSession& operator=(const WorkbenchSession&) = delete;
    void prepare(std::uint64_t commandSequence, WorkbenchRequest request);
    void command(std::uint64_t commandSequence, WorkbenchCommand command,
                 std::uint64_t expectedGeneration, std::uint64_t expectedAcceptedStep);
    std::shared_ptr<const WorkbenchSnapshot> snapshot() const noexcept;
    // Bounded pagination by absolute accepted-step number, not shifting offsets.
    // A request for a released prefix rejects explicitly.
    std::vector<std::shared_ptr<const WorkbenchSnapshot>> journal(
        std::uint64_t firstAcceptedStep, std::size_t maximumSamples) const;
    std::size_t retainedSamples() const noexcept;
    // The caller must first persist/confirm the prefix in its own durable layer.
    // This explicit memory release makes no ACK or persistence claim. Reset and
    // prepare also replace local history; a durable worker must confirm them
    // before publishing a reset/new run. Previously issued pointers stay valid.
    void releaseJournalPrefix(std::uint64_t generation, std::uint64_t throughAcceptedStep);

  private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};
} // namespace vehicle::app
