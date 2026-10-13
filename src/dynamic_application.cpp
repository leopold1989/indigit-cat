#include "vehicle/dynamic_application.hpp"
#include <stdexcept>

namespace vehicle::app {
DynamicMemoryRun runDynamicToMemory(DynamicFuelConfig config, std::size_t capacity) {
    ExtendedExperiment experiment(std::move(config));
    DynamicMemoryRun result{RunStatus::Ready, MemoryRecordingStatus::Incomplete, experiment.snapshot(), {}, {}};
    bool recording = false;
    try {
        recording = true;
        result.samples.reserve(capacity);
        if (!capacity)
            throw std::runtime_error("dynamic memory recording: capacity zero");
        result.samples.push_back(experiment.snapshot());
        recording = false;
        experiment.start();
        while (experiment.snapshot().motion.status != RunStatus::Completed) {
            experiment.step();
            result.lastAccepted = experiment.snapshot();
            recording = true;
            if (result.samples.size() == capacity)
                throw std::runtime_error("dynamic memory recording: capacity exhausted; accepted step retained");
            result.samples.push_back(result.lastAccepted);
            recording = false;
        }
        result.execution = RunStatus::Completed;
        result.recording = MemoryRecordingStatus::Complete;
    } catch (const std::exception& e) {
        result.execution = experiment.snapshot().motion.status;
        result.lastAccepted = experiment.snapshot();
        result.recording = recording ? MemoryRecordingStatus::Failed : MemoryRecordingStatus::Incomplete;
        result.diagnostic = e.what();
    }
    return result;
}
} // namespace vehicle::app
