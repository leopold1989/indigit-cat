#pragma once
#include "strict_json.hpp"
#include "vehicle/dynamic_fuel.hpp"

namespace vehicle::dynamic_io {
inline constexpr const char* configSchema = "vehicle-dynamic-fuel-config-1";
inline constexpr const char* canonicalFormat = "dynamic-config-canonical-1";
inline constexpr const char* syntheticIdentity = "des004-synthetic-only";
inline constexpr const char* rateConfigSchema = "vehicle-dynamic-fuel-config-2";
inline constexpr const char* genericRateIdentity = "generic-rwd-epa-honda-l15b7-tier2-rate-v1";
inline const char* schemaFor(const DynamicFuelConfig& c) {
    return c.fuelModel.directRate ? rateConfigSchema : configSchema;
}
DynamicFuelConfig decodeConfig(const Json&);
Json encodeConfig(const DynamicFuelConfig&);
Json encodeMetadata(const fuel::Metadata&);
} // namespace vehicle::dynamic_io
