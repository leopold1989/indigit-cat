#pragma once

#include <array>
#include <stdexcept>
#include <string>
#include <string_view>

namespace vehicle::identity {

// DES-030: only implemented identities belong here. A physics change updates
// its whole contract in the same change; container versions are independent.
struct Contract {
    const char* model;
    const char* version;
    const char* csvSchema;
    const char* manifestSchema;
    const char* integrator;
    bool extended = false, grade = false, mapped = false;
};
inline constexpr const char* manifest1 = "vehicle-experiment-manifest-1";
inline constexpr const char* manifest2 = "vehicle-experiment-manifest-2";
inline constexpr const char* manifest3 = "vehicle-experiment-manifest-3";
inline constexpr const char* midpoint = "implicit-midpoint";
inline constexpr const char* dp54 = "Dormand_Prince_5_4_error_control_stiffness_microsteps_zero_events;load=contact_root_v1;contact=strict_positive_v1;ay=force_endpoint_v1;terminal=representable_v1";
inline constexpr Contract legacy{"legacy", "assumed-1d-v0.1", "longitudinal-demo-1", manifest1, midpoint};
inline constexpr Contract legacyGrade{"legacy", "assumed-1d-grade-v0.1", "longitudinal-grade-demo-1", manifest1, midpoint, false, true};
inline constexpr Contract extended{"extended", "assumed-fixed-split-slip-thermal-v0.8", "longitudinal-slip-thermal-8", manifest1, dp54, true};
inline constexpr Contract extendedGrade{"extended", "assumed-fixed-split-grade-slip-thermal-v0.5", "longitudinal-grade-slip-thermal-5", manifest1, dp54, true, true};
inline constexpr Contract mapped{"extended", "assumed-fixed-split-slip-thermal-aeromap-v0.5", "longitudinal-slip-thermal-aeromap-5", manifest2,
                                 "Dormand_Prince_5_4_error_control_stiffness_microsteps_zero_events;lateral_RK4_endpoint_hold_split;load=contact_root_v1;contact=strict_positive_v1;ay=force_endpoint_v1;terminal=representable_v1", true, false, true};
inline constexpr Contract dynamic{"dynamic", "exploratory-rwd-fixed-coupled-slip-fuel-dp54-v0.5", "dynamic-rwd-slip-fuel-5", manifest3,
                                  "shared_DP54_dynamic_fuel_compact_bound_public_grid_lateral_RK4_endpoint_split_v1;load=contact_root_v1;contact=strict_positive_v1;ay=force_endpoint_v1;terminal=representable_v1"};
inline constexpr const char* dynamicBackend = "cpp-shared-extended-dynamic";
inline constexpr const char* dynamicIntegration = "shared_DP54_real_stages_fixed_forward_coupling_public_atomic_commit;load=contact_root_v1;contact=strict_positive_v1;ay=force_endpoint_v1;terminal=representable_v1";
inline constexpr Contract dynamicRate{"dynamic", "exploratory-rwd-fixed-coupled-slip-direct-rate-v0.1", "dynamic-rwd-slip-direct-rate-1", manifest3,
                                      "shared_DP54_dynamic_fuel_compact_bound_public_grid_lateral_RK4_endpoint_split_v1;load=contact_root_v1;contact=strict_positive_v1;ay=force_endpoint_v1;terminal=representable_v1;fuel=direct_rate_bilinear_v1"};
inline constexpr const char* dynamicRateIntegration = "shared_DP54_real_stages_fixed_forward_coupling_public_atomic_commit;load=contact_root_v1;contact=strict_positive_v1;ay=force_endpoint_v1;terminal=representable_v1;fuel=direct_rate_bilinear_v1";
inline constexpr std::array current{legacy, legacyGrade, extended, extendedGrade, mapped, dynamic, dynamicRate};

inline void match(std::string_view field, std::string_view received, std::string_view supported) {
    if (received != supported)
        throw std::runtime_error("MixedIdentityContract: " + std::string(field) + " received=" + std::string(received) +
                                 " supported=" + std::string(supported));
}

inline const Contract& modelVersion(std::string_view model, std::string_view version) {
    std::string supported;
    for (const auto& c : current) {
        if (model != c.model)
            continue;
        if (version == c.version)
            return c;
        if (!supported.empty())
            supported += ',';
        supported += c.version;
    }
    throw std::runtime_error("UnsupportedModelVersion: model=" + std::string(model) + " received=" + std::string(version) +
                             " supported=" + (supported.empty() ? "none (model not implemented)" : supported));
}

inline const Contract& validate(std::string_view model, std::string_view version, std::string_view csvSchema,
                                std::string_view manifestSchema, std::string_view integrator) {
    const auto& c = modelVersion(model, version);
    match("csv_schema", csvSchema, c.csvSchema);
    match("manifest_schema", manifestSchema, c.manifestSchema);
    match("integrator", integrator, c.integrator);
    return c;
}

} // namespace vehicle::identity
