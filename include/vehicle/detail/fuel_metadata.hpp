#pragma once

#include "vehicle/fuel.hpp"

// Internal shared source validation for S0 and its std-only mechanical bridge.
// Validates declarations/policy/identity/units, NOT source authenticity.
namespace vehicle::fuel::detail {
void validateMetadata(const Metadata& source, const char* siUnits, SourcePolicy policy,
                      const std::string& applicableIdentity);
}
