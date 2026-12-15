#pragma once

#include "vehicle/dynamic_recording.hpp"
#include <chrono>
#include <condition_variable>
#include <cstddef>
#include <cstdint>
#include <deque>
#include <filesystem>
#include <initializer_list>
#include <memory>
#include <mutex>
#include <optional>
#include <stop_token>
#include <string>
#include <thread>
#include <utility>
#include <vector>

namespace vehicle::desktop {
// Private desktop bridge. The worker owns each solver and journal. Readers
// receive copies of published values, or a reference to frozen configuration.
class SimulationSession {
  public:
    enum class Command { Start,
                         Pause,
                         Step,
                         Reset };
    struct Frame {
        Snapshot motion;
        std::optional<ExtendedSnapshot> extended;
        std::optional<app::DynamicSessionState> dynamic;
    };
    struct Recording {
        Frame frame;
        std::vector<Snapshot> records;
        std::vector<ExtendedSnapshot> extendedRecords;
        std::vector<app::AuditEvent> events;
    };
    struct PresentationView {
        Frame frame;
        std::string error;
        bool stable;
    };

    explicit SimulationSession(Config config, std::optional<ExtendedConfig> extended = {});
    explicit SimulationSession(app::PreparedDynamicRun&& prepared, std::size_t capacity = 60002,
                               const app::testing::DynamicJournalHook& hook = {});
    ~SimulationSession();

    void command(Command command);
    // Smoke-only queue scheduling seam: one mutex batch, no solver/state override.
    // Deliberately permits commands that become invalid after an earlier command.
    void queueBatchForSmoke(std::initializer_list<Command> batch);
    Snapshot snapshot() const;
    Frame frame() const;
    // Desktop-only read of already published values; the worker retains all
    // solver/recording ownership. A busy journal never blocks GUI refresh.
    std::optional<PresentationView> tryPresentation() const;
    std::string error() const;
    const Config& config() const;
    const std::optional<ExtendedConfig>& extendedConfig() const { return extendedConfig_; }
    bool isDynamic() const { return bool(dynamic_); }
    const DynamicFuelConfig& dynamicConfig() const { return dynamic_->configuration(); }
    const app::DynamicFrozenIdentity& dynamicIdentity() const { return dynamic_->identity(); }
    bool stable() const;
    void exportDynamic(const std::filesystem::path& path);
    std::vector<Snapshot> records() const;
    std::vector<ExtendedSnapshot> extendedRecords() const;
    Recording recording() const;
    // Opt-in operation-feedback instrumentation (ACCEPTANCE §3): for every
    // applied command, ms from command() enqueue to the publish of the state
    // at the next safe public-step boundary. Measurement only; never feeds
    // the solver.
    void setLatencyRecording(bool enabled);
    std::vector<double> latenciesMs() const;

  private:
    using CommandTime = std::chrono::steady_clock::time_point;
    using CommandQueue = std::deque<std::pair<Command, CommandTime>>;
    static constexpr std::size_t queueLimit = 32;

    bool stableLocked() const;
    void recordLatencyLocked(CommandTime issued);
    void publishDynamic();
    void runDynamic(std::stop_token stop);
    void audit(const Snapshot& snapshot, std::optional<Command> applied);
    void publish(const Snapshot& snapshot, bool record, std::optional<Command> applied = {});
    void publish(const ExtendedSnapshot& snapshot, bool record, std::optional<Command> applied = {});
    template <class Backend>
    void runBackend(Backend experiment, std::stop_token stop);
    void run(std::stop_token stop);

    const Config config_{};
    const std::optional<ExtendedConfig> extendedConfig_;
    std::unique_ptr<app::DynamicInteractiveSession> dynamic_;
    mutable std::mutex mutex_;
    std::condition_variable wake_;
    Frame latest_;
    std::vector<Snapshot> records_;
    std::vector<ExtendedSnapshot> extendedRecords_;
    std::vector<app::AuditEvent> events_;
    std::size_t commandsInFlight_ = 0;
    CommandQueue commands_;
    bool recordLatency_ = false;
    bool workerStopped_ = false;
    std::vector<double> latenciesMs_;
    std::string error_;
    std::jthread worker_;
};
} // namespace vehicle::desktop
