#include "desktop_simulation_session.hpp"

#include <stdexcept>
#include <type_traits>

namespace vehicle::desktop {
using namespace std::chrono_literals;

namespace {
constexpr std::size_t demoRecordingLimit = 60002;
} // namespace

SimulationSession::SimulationSession(Config config, std::optional<ExtendedConfig> extended)
    : config_(config), extendedConfig_(std::move(extended)) {
    if (extendedConfig_)
        publish(ExtendedExperiment(*extendedConfig_).snapshot(), true);
    else
        publish(Experiment(config).snapshot(), true);
    // Reset creates a new frozen experiment and a new audit timeline.
    events_.push_back({0, 0, "Reset"});
    worker_ = std::jthread([this](std::stop_token stop) { run(stop); });
}

SimulationSession::SimulationSession(app::PreparedDynamicRun&& prepared, std::size_t capacity,
                                     const app::testing::DynamicJournalHook& hook)
    : dynamic_(std::make_unique<app::DynamicInteractiveSession>(std::move(prepared), capacity, hook)) {
    publishDynamic();
    worker_ = std::jthread([this](std::stop_token stop) { run(stop); });
}

SimulationSession::~SimulationSession() {
    // Change the wait predicate under the same mutex as wait()/wait_until().
    // Otherwise a notification between the predicate and blocking can be lost.
    {
        std::lock_guard lock(mutex_);
        worker_.request_stop();
    }
    wake_.notify_all();
    worker_.join();
}

void SimulationSession::command(Command command) {
    // Demo resets replace the session. Their audit contains only Start, Pause and Step.
    if (command == Command::Reset && !dynamic_)
        throw std::runtime_error("Reset requires a dynamic session");
    std::unique_lock lock(mutex_, std::defer_lock);
    if (command == Command::Reset) {
        if (!lock.try_lock())
            throw std::runtime_error("Reset rejected: command/solver in flight");
    } else
        lock.lock();
    if (workerStopped_)
        throw std::runtime_error("Worker stopped: replace session; reset cannot be processed");
    if (dynamic_ && command != Command::Reset && latest_.motion.status == RunStatus::Failed)
        throw std::runtime_error("Failed dynamic session: only reset is allowed");
    if (dynamic_ && command == Command::Step && !stableLocked())
        throw std::runtime_error("Single step requires a stable non-running boundary");
    if (command == Command::Reset && !stableLocked())
        throw std::runtime_error("Reset rejected: running/queued/in-flight commands");
    if (commands_.size() >= queueLimit)
        throw std::runtime_error("Command queue full");
    commands_.push_back({command, std::chrono::steady_clock::now()});
    wake_.notify_all();
}

void SimulationSession::queueBatchForSmoke(std::initializer_list<Command> batch) {
    std::lock_guard lock(mutex_);
    if (!dynamic_ || workerStopped_ || !stableLocked() || batch.size() > queueLimit)
        throw std::runtime_error("Smoke batch requires a stable dynamic boundary");
    for (const auto command : batch)
        commands_.push_back({command, std::chrono::steady_clock::now()});
    wake_.notify_all();
}

Snapshot SimulationSession::snapshot() const {
    std::lock_guard lock(mutex_);
    return latest_.motion;
}

SimulationSession::Frame SimulationSession::frame() const {
    std::lock_guard lock(mutex_);
    return latest_;
}

std::optional<SimulationSession::PresentationView> SimulationSession::tryPresentation() const {
    std::unique_lock lock(mutex_, std::try_to_lock);
    if (!lock.owns_lock())
        return std::nullopt;
    return PresentationView{latest_, error_, stableLocked()};
}

std::string SimulationSession::error() const {
    std::lock_guard lock(mutex_);
    return error_;
}

const Config& SimulationSession::config() const {
    if (dynamic_)
        throw std::runtime_error("Dynamic session has no demo solver configuration");
    return config_;
}

bool SimulationSession::stableLocked() const {
    return latest_.motion.status != RunStatus::Running && commands_.empty() && !commandsInFlight_;
}

bool SimulationSession::stable() const {
    std::unique_lock lock(mutex_, std::try_to_lock);
    return lock.owns_lock() && stableLocked();
}

void SimulationSession::exportDynamic(const std::filesystem::path& path) {
    std::unique_lock lock(mutex_, std::try_to_lock);
    if (!lock.owns_lock())
        throw std::runtime_error("Dynamic export rejected: command/solver in flight");
    if (!dynamic_ || !stableLocked())
        throw std::runtime_error("Dynamic export rejected: running/queued/in-flight commands");
    if (latest_.motion.status != RunStatus::Completed || !error_.empty())
        throw std::runtime_error("Dynamic export rejected: worker is not successfully Completed");
    dynamic_->exportCompleted(path);
}

std::vector<Snapshot> SimulationSession::records() const {
    std::lock_guard lock(mutex_);
    return records_;
}

std::vector<ExtendedSnapshot> SimulationSession::extendedRecords() const {
    std::lock_guard lock(mutex_);
    return extendedRecords_;
}

SimulationSession::Recording SimulationSession::recording() const {
    std::lock_guard lock(mutex_);
    if (!stableLocked())
        throw std::runtime_error("Export requires a stable paused/terminal boundary with no pending commands");
    if (latest_.motion.status == RunStatus::Failed || !error_.empty())
        throw std::runtime_error("Cannot export a failed solver session as replayable");
    return {latest_, records_, extendedRecords_, events_};
}

void SimulationSession::recordLatencyLocked(CommandTime issued) {
    if (recordLatency_)
        latenciesMs_.push_back(std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - issued).count());
}

void SimulationSession::setLatencyRecording(bool enabled) {
    std::lock_guard lock(mutex_);
    recordLatency_ = enabled;
    latenciesMs_.clear();
}

std::vector<double> SimulationSession::latenciesMs() const {
    std::lock_guard lock(mutex_);
    return latenciesMs_;
}

// Called with the mutex held or before the worker is launched.
void SimulationSession::publishDynamic() {
    const auto s = dynamic_->state();
    latest_ = Frame{s.snapshot.motion, s.snapshot, s};
    error_ = s.diagnostic;
}

void SimulationSession::runDynamic(std::stop_token stop) {
    std::unique_lock lock(mutex_);
    const auto discardCommandsOnFailure = [this] {
        if (latest_.motion.status == RunStatus::Failed)
            std::erase_if(commands_, [](const auto& queued) { return queued.first != Command::Reset; });
    };
    while (!stop.stop_requested()) {
        if (latest_.motion.status != RunStatus::Running && commands_.empty())
            wake_.wait(lock, [&] { return stop.stop_requested() || !commands_.empty(); });
        if (stop.stop_requested())
            return;
        while (!commands_.empty()) {
            const auto [command, issued] = commands_.front();
            commands_.pop_front();
            ++commandsInFlight_;
            bool commandFailed = false;
            try {
                switch (command) {
                case Command::Start:
                    dynamic_->start();
                    break;
                case Command::Pause:
                    dynamic_->pause();
                    break;
                case Command::Step:
                    if (latest_.motion.status == RunStatus::Running)
                        throw std::runtime_error("Single step requires non-running boundary");
                    dynamic_->step();
                    break;
                case Command::Reset:
                    dynamic_->reset();
                    break;
                }
            } catch (const std::exception& e) {
                commandFailed = true;
                // A rejected command must not kill the worker that owns Reset.
                // Publish actual domain/journal state before marking bridge failure.
                publishDynamic();
                if (latest_.motion.status == RunStatus::Running) {
                    dynamic_->pause();
                    publishDynamic();
                }
                error_ = std::string("Dynamic command failed: ") + e.what() +
                         (error_.empty() ? "" : "; " + error_);
                latest_.motion.status = RunStatus::Failed;
                latest_.extended->motion.status = RunStatus::Failed;
                latest_.dynamic->snapshot.motion.status = RunStatus::Failed;
                latest_.dynamic->recordingComplete = false;
                latest_.dynamic->diagnostic = error_;
            }
            // A command exception already published its failure; never overwrite it
            // with a success-shaped domain control state.
            if (!commandFailed)
                publishDynamic();
            --commandsInFlight_;
            discardCommandsOnFailure();
            recordLatencyLocked(issued);
        }
        if (latest_.motion.status == RunStatus::Running) {
            const auto deadline = std::chrono::steady_clock::now() + 10ms;
            for (int i = 0; i < 10 && latest_.motion.status == RunStatus::Running; ++i) {
                // Only this worker advances the live journal. The published Running
                // frame keeps reset and export disabled while readers can still
                // copy the previous complete frame or enqueue a pause.
                lock.unlock();
                dynamic_->step();
                lock.lock();
                publishDynamic();
                if (stop.stop_requested() || !commands_.empty())
                    break;
            }
            discardCommandsOnFailure();
            wake_.wait_until(lock, deadline, [&] { return stop.stop_requested() || !commands_.empty(); });
        }
    }
}

void SimulationSession::audit(const Snapshot& snapshot, std::optional<Command> applied) {
    if (!applied)
        return;
    if (events_.size() >= demoRecordingLimit)
        throw std::runtime_error("Scientific audit recording capacity exceeded");
    constexpr const char* names[]{"Start", "Pause", "Step"};
    const auto size = extendedConfig_ ? extendedRecords_.size() : records_.size();
    events_.push_back({snapshot.timeS, static_cast<std::uint64_t>(size - 1),
                       names[static_cast<unsigned>(*applied)]});
    --commandsInFlight_;
}

void SimulationSession::publish(const Snapshot& snapshot, bool record, std::optional<Command> applied) {
    std::lock_guard lock(mutex_);
    latest_.motion = snapshot;
    if (record) {
        if (records_.size() >= demoRecordingLimit)
            throw std::runtime_error("Scientific recording capacity exceeded");
        records_.push_back(snapshot);
    }
    audit(snapshot, applied);
}

void SimulationSession::publish(const ExtendedSnapshot& snapshot, bool record, std::optional<Command> applied) {
    std::lock_guard lock(mutex_);
    latest_ = Frame{snapshot.motion, snapshot, {}};
    if (record) {
        if (extendedRecords_.size() >= demoRecordingLimit)
            throw std::runtime_error("Scientific recording capacity exceeded");
        extendedRecords_.push_back(snapshot);
    }
    audit(snapshot.motion, applied);
}

template <class Backend>
void SimulationSession::runBackend(Backend experiment, std::stop_token stop) {
    const auto motion = [&] {
        if constexpr (std::is_same_v<Backend, Experiment>)
            return experiment.snapshot();
        else
            return experiment.snapshot().motion;
    };
    while (!stop.stop_requested()) {
        CommandQueue commands;
        {
            std::unique_lock lock(mutex_);
            if (motion().status != RunStatus::Running && commands_.empty())
                wake_.wait(lock, [&] { return stop.stop_requested() || !commands_.empty(); });
            commands.swap(commands_);
            commandsInFlight_ += commands.size();
        }
        if (stop.stop_requested())
            break;
        for (const auto& [command, issued] : commands) {
            if (command == Command::Start)
                experiment.start();
            else if (command == Command::Pause) {
                if (motion().status == RunStatus::Running)
                    experiment.pause();
            } else if (motion().status != RunStatus::Running && motion().status != RunStatus::Completed) {
                experiment.step();
                publish(experiment.snapshot(), true);
            }
            publish(experiment.snapshot(), false, command);
            std::lock_guard lock(mutex_);
            recordLatencyLocked(issued);
        }
        if (motion().status == RunStatus::Running) {
            const auto deadline = std::chrono::steady_clock::now() + 10ms;
            for (int i = 0; i < 10 && motion().status == RunStatus::Running; ++i) {
                experiment.step();
                publish(experiment.snapshot(), true);
            }
            std::unique_lock lock(mutex_);
            wake_.wait_until(lock, deadline, [&] { return stop.stop_requested() || !commands_.empty(); });
        }
    }
}

void SimulationSession::run(std::stop_token stop) {
    try {
        if (dynamic_)
            runDynamic(stop);
        else if (extendedConfig_)
            runBackend(ExtendedExperiment(*extendedConfig_), stop);
        else
            runBackend(Experiment(config_), stop);
    } catch (const std::exception& error) {
        std::lock_guard lock(mutex_);
        // If publication/resources themselves fail, do not retry in a busy loop
        // or accept commands on a dead worker. A stable replacement is still safe.
        workerStopped_ = true;
        commands_.clear();
        commandsInFlight_ = 0;
        latest_.motion.status = RunStatus::Failed;
        if (latest_.extended)
            latest_.extended->motion.status = RunStatus::Failed;
        if (latest_.dynamic) {
            latest_.dynamic->snapshot.motion.status = RunStatus::Failed;
            latest_.dynamic->recordingComplete = false;
            latest_.dynamic->diagnostic = error.what();
        }
        error_ = error.what();
    }
}
} // namespace vehicle::desktop
