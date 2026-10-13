#pragma once
#include "strict_json.hpp"
#include "vehicle/dynamic_fuel.hpp"

namespace vehicle::dynamic_io {
inline constexpr const char* configSchema = "vehicle-dynamic-fuel-config-1";
inline constexpr const char* canonicalFormat = "dynamic-config-canonical-1";
inline constexpr const char* syntheticIdentity = "des004-synthetic-only";
DynamicFuelConfig decodeConfig(const Json&);
Json encodeConfig(const DynamicFuelConfig&);
Json encodeMetadata(const fuel::Metadata&);
} // namespace vehicle::dynamic_io
