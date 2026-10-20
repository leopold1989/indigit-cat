#pragma once
#include "contract.hpp"
#include "chrono/core/ChQuaternion.h"

namespace vehicle_adapter::detail {
// Wheel local Y is its spin axis. Both orientations map local coordinates to W.
inline double observeRoadWheelAngleBodyRad(const chrono::ChQuaternion<>& bodyToWorld,
                                           const chrono::ChQuaternion<>& wheelToWorld) {
    for (const auto& q : {bodyToWorld, wheelToWorld})
        validateUnitQuaternion({q.e0(), q.e1(), q.e2(), q.e3()});
    const auto axleWorld = wheelToWorld.Rotate(chrono::ChVector3d(0, 1, 0));
    const auto axleBody = bodyToWorld.RotateBack(axleWorld);
    return roadWheelAngleBodyRad({axleBody.x(), axleBody.y(), axleBody.z()});
}
} // namespace vehicle_adapter::detail
