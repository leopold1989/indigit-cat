#pragma once

#include "vehicle/manifest.hpp"
#include <functional>
#include <memory>
#include <string_view>

// REQ-023 / DES-014. Two independent experiments, one accepted-step transaction.
// Single owner, standard C++ only. No solver or thread is owned by the Qt view.
namespace vehicle::app {
struct PairRequest {
    RunRequest common;
    double dragAreaAM2 = .65, dragAreaBM2 = .65;
    std::string bodyA = "coupe", bodyB = "fastback";
    std::string sourceNote = "cli-options";
};
struct PairFrame {
    Snapshot a, b;
    std::optional<ExtendedSnapshot> extendedA, extendedB;
    std::uint64_t acceptedStep = 0, generation = 0;
    RunStatus status = RunStatus::Ready;
    double deltaSpeedMps = 0, deltaDistanceM = 0;
    std::string diagnostic;
};
struct PairLimits {
    std::size_t records = 60002, events = 60002;
};
namespace testing {
// Failure injection at existing transaction/I/O boundaries; never overrides
// solver state or returns synthetic successful snapshots.
struct PairHooks {
    std::function<void(char, std::uint64_t)> beforeSideStep;
    std::function<void(std::uint64_t)> beforeRecord;
};
using PairExportHook = std::function<void(std::string_view)>;
} // namespace testing
void validatePairRequests(const RunRequest& a, const RunRequest& b);
// Shared admission/assembly without allocating a complete historical recorder.
std::array<RunRequest, 2> preparePairRequests(const PairRequest& request);
class PairedExperiment {
  public:
    explicit PairedExperiment(PairRequest request, PairLimits limits = {}, testing::PairHooks hooks = {});
    ~PairedExperiment();
    PairedExperiment(const PairedExperiment&) = delete;
    PairedExperiment& operator=(const PairedExperiment&) = delete;
    void start();
    void pause();
    void step();
    void advance(); // Running: exactly one pair; no synthetic user Step event.
    void reset();
    const PairFrame& frame() const noexcept;
    const PairRequest& request() const noexcept;
    const RunRequest& requestA() const noexcept;
    const RunRequest& requestB() const noexcept;
    const std::vector<std::shared_ptr<const PairFrame>>& journal() const noexcept;
    const std::vector<AuditEvent>& events() const noexcept;
    std::size_t expectedRecords() const noexcept;

  private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};
// New directory only; actual accepted journal, never a runToCsv recomputation.
// comparison.json is the last logical completion marker. Not scientific validation.
void exportPairBundle(const PairedExperiment&, const std::filesystem::path& newDirectory,
                      std::string entryPoint = "desktop", const testing::PairExportHook& hook = {});
} // namespace vehicle::app
