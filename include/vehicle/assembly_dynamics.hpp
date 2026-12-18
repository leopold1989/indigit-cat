#pragma once

#include "vehicle/extended.hpp"
#include "vehicle/prototype_definition.hpp"

namespace vehicle::prototype {
// Fixed, assumed flat-road screening run. Only locked mass properties, wheel
// geometry, spin inertias and drive family enter the reduced Extended model.
// Does not grant full prototype runtime admission or resolve aerodynamic data.
// Returns a validated Ready experiment, with no mutable configuration alias.
ExtendedExperiment makeAssemblyPreview(const PrototypeDefinition& definition);
} // namespace vehicle::prototype
