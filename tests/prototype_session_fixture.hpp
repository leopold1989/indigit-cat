#pragma once
#include "vehicle/prototype_application.hpp"

namespace prototype_session_test {
vehicle::app::PrototypeSessionDefinition definition();
void require(bool, const std::string&);
void finish(vehicle::app::PrototypeInteractiveSession&);
void jointQuadrature();
void jointAuxiliaryRejection();
void jointLateMechanicalRollback();
void jointStageLimits();
void jointSnapshotCompatibility();
void fixedTemperatureIdentity();
} // namespace prototype_session_test
