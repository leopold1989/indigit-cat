#pragma once
#include "vehicle/component_vehicle.hpp"
#include <compare>

// Supplier metadata only: no assembly geometry, force model, solver or storage IO.
namespace vehicle::prototype {
enum class ComponentKind { Body,
                           Ice,
                           ElectricDrive,
                           Battery,
                           Transmission,
                           Suspension,
                           Tire,
                           Brake,
                           Aero,
                           Thermal };
enum class ParameterId {
    MassKg,
    PeakPowerW,
    ContinuousPowerW,
    PeakTorqueNm,
    EnergyJ,
    ChargeC,
    VoltageV,
    ResistanceOhm,
    HeatCapacityJK,
    ConductanceWK,
    Ratio,
    Efficiency,
    SpringRateNm,
    DampingNsM,
    RadiusM,
    FrictionCoefficient
};
std::string_view kindName(ComponentKind kind);
std::string_view parameterName(ParameterId id);
std::string_view parameterUnit(ParameterId id);
struct ModelKey {
    std::string modelId, version;
    auto operator<=>(const ModelKey&) const = default;
};
struct CatalogDomain {
    std::string id, version, purpose, limitations;
};
struct CatalogParameter {
    std::string unit; // Exact SI unit, including when data.value is missing.
    component::Parameter<double> data;
};
struct CatalogPrice {
    component::Parameter<double> amount; // Missing is not zero/free.
    std::string currency, year, basis;   // Comparable only when all three match.
};
struct ComponentModel {
    ModelKey key;
    std::optional<ComponentKind> kind;
    CatalogDomain domain;
    std::map<ParameterId, CatalogParameter> parameters; // MassKg is required and >0.
    CatalogPrice price;
};
struct ComponentInstance {
    std::string instanceId;
    ModelKey model;
};
class ComponentCatalog final {
  public:
    // Each batch commits atomically. Duplicate (modelId,version) is an error even
    // for identical data; a new version is allowed but cannot change model kind.
    void importModels(const std::vector<ComponentModel>& models);
    // Many distinct instances may reference one model/version. Instance IDs are
    // globally unique and cannot be imported twice; referenced models must exist.
    void importInstances(const std::vector<ComponentInstance>& instances);
    const ComponentModel& model(const ModelKey& key) const;
    const ComponentInstance& instance(std::string_view instanceId) const;
    std::vector<ModelKey> findModels(ComponentKind kind) const;
    // Ascending price, stable ModelKey tie break. Any missing/incomparable price
    // rejects the request; no currency conversion or inflation assumptions.
    std::vector<ModelKey> costOrder(ComponentKind kind) const;
    std::string modelSha256(const ModelKey& key) const;
    std::string canonicalBytes() const;
    std::string sha256() const;
    // Versioned canonical memory representation, not a JSON/file adapter.
    // Rejects malformed, noncanonical, oversized (>16 MiB) or invalid records.
    static ComponentCatalog fromCanonical(std::string_view bytes);

  private:
    std::map<ModelKey, ComponentModel> models_;
    std::map<std::string, ComponentInstance, std::less<>> instances_;
};
} // namespace vehicle::prototype
