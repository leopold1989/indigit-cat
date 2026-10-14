#pragma once
#include "vehicle/manifest.hpp"
#include <functional>
#include <stdexcept>

// Shared application/file boundary. Domain headers have no filesystem types.
namespace vehicle::app {
inline constexpr const char* dynamicCsvSchema = "dynamic-rwd-slip-fuel-1";
inline constexpr const char* dynamicBackend = "cpp-shared-extended-dynamic";
inline constexpr const char* dynamicIntegrator =
    "shared_DP54_dynamic_fuel_compact_bound_public_grid_lateral_RK4_endpoint_split_v1";
inline constexpr const char* dynamicManifestSchema = "vehicle-experiment-manifest-3";
enum class DynamicEntryPoint { Cli,
                               Desktop };
struct DynamicFrozenIdentity {
    std::string path, rawSha256, canonical, canonicalSha256;
    std::uint64_t rawBytes, canonicalBytes;
};
class PreparedDynamicRun {
  public:
    PreparedDynamicRun(PreparedDynamicRun&&) noexcept;
    PreparedDynamicRun& operator=(PreparedDynamicRun&&) noexcept;
    ~PreparedDynamicRun();
    PreparedDynamicRun(const PreparedDynamicRun&) = delete;
    const DynamicFrozenIdentity& identity() const;
    const DynamicFuelConfig& configuration() const;

  private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
    explicit PreparedDynamicRun(std::unique_ptr<Impl>);
    friend PreparedDynamicRun prepareDynamic(const std::filesystem::path&);
    friend struct DynamicRecorder;
    friend class DynamicInteractiveSession;
};
PreparedDynamicRun prepareDynamic(const std::filesystem::path&);
RunSummary runDynamicToCsv(PreparedDynamicRun&, const std::filesystem::path&,
                           DynamicEntryPoint = DynamicEntryPoint::Cli);
struct DynamicSessionState {
    ExtendedSnapshot snapshot;
    ExtendedSnapshot lastAccepted;
    std::optional<ExtendedSnapshot> lastRecorded;
    std::size_t recordedSamples;
    bool recordingFailed;
    bool recordingComplete;
    std::string diagnostic;
};
namespace testing {
// Fault injection immediately before a scientific journal append, never in a
// solver evaluation. Production does not supply a hook.
using DynamicJournalHook = std::function<void(std::uint64_t)>;
enum class DynamicIoPhase { InitialWrite,
                            AcceptedWrite,
                            Flush,
                            Close,
                            Hash,
                            ManifestWrite,
                            ManifestPublish,
                            FailureWrite };
using DynamicIoHook = std::function<void(DynamicIoPhase, std::uint64_t)>;
} // namespace testing
// Single-thread owner; the Qt bridge serializes commands at public boundaries.
// No mutable solver/journal or caller-supplied scientific samples escape.
class DynamicInteractiveSession {
  public:
    DynamicInteractiveSession(PreparedDynamicRun&&, std::size_t recordingCapacity);
    DynamicInteractiveSession(PreparedDynamicRun&&, std::size_t recordingCapacity,
                              const testing::DynamicJournalHook&);
    ~DynamicInteractiveSession();
    DynamicInteractiveSession(const DynamicInteractiveSession&) = delete;
    DynamicInteractiveSession& operator=(const DynamicInteractiveSession&) = delete;
    const DynamicFuelConfig& configuration() const;
    const DynamicFrozenIdentity& identity() const;
    DynamicSessionState state() const;
    void start();
    void pause();
    void step();
    void reset();
    RunSummary exportCompleted(const std::filesystem::path&,
                               DynamicEntryPoint = DynamicEntryPoint::Desktop);
    RunSummary exportCompleted(const std::filesystem::path&, DynamicEntryPoint,
                               const testing::DynamicIoHook&);

  private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};
ReplayResult replayDynamic(const std::filesystem::path&);
class DynamicReplayError : public std::runtime_error {
  public:
    using std::runtime_error::runtime_error;
};

// Narrow fault seam: only named storage operations, no solver/default override.
// Empty in production. The test-only overload uses the identical recording path.
namespace testing {
RunSummary runDynamicToCsv(PreparedDynamicRun&, const std::filesystem::path&, const DynamicIoHook&);
} // namespace testing
} // namespace vehicle::app
