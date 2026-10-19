#pragma once
#include "contract.hpp"
namespace vehicle_adapter {
struct ChronoVehicleBackend::Impl {
    struct Model;
    std::unique_ptr<Model> model;
    Impl();
    ~Impl();
    void rebuildModel();
    Kinematics readKinematics() const;
    void advanceModel(const DriverRequest& inputs, double timeS, double stepS);
    Snapshot readModelSnapshot() const;
    ModelMetadata modelMetadata;
    BackendState state = BackendState::Created;
    std::optional<RunConfig> config;
    detail::Plan plan{};
    std::uint64_t runId = 0;
    std::optional<Kinematics> initial;
    std::optional<Snapshot> accepted;
    std::optional<Diagnostic> diagnostic;
    void rebuild(bool resetting);
};
} // namespace vehicle_adapter
