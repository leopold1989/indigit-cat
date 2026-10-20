#include "contract.hpp"
#include "wheel_observation.hpp"
#include "chrono/core/ChCoordsys.h"
#include "chrono/core/ChQuaternion.h"
#include "chrono/core/ChVector3.h"
#include "chrono/physics/ChBodyAuxRef.h"
#include "chrono/physics/ChContactMaterialSMC.h"
#include "chrono/physics/ChUpdateFlags.h"
#include "chrono_models/vehicle/bmw/BMW_E90.h"
#include "chrono_vehicle/ChVehicleDataPath.h"
#include "chrono_vehicle/ChWorldFrame.h"
#include "chrono_vehicle/terrain/RigidTerrain.h"
#include <cmath>
#include <iostream>
#include <limits>
#include <numbers>
#include <stdexcept>

namespace {
void require(bool condition, const char* message) {
    if (!condition)
        throw std::runtime_error(message);
}
void near(double actual, double expected) {
    if (!std::isfinite(actual) || std::abs(actual - expected) / std::max(1.0, std::abs(expected)) > 1e-10)
        throw std::runtime_error("frame arithmetic exceeds 1e-10, scale 1 SI");
}
} // namespace

int main() {
    try {
        using namespace chrono;
        using namespace chrono::vehicle;
        require(ChWorldFrame::IsISO(), "ISO world required");
        const double root = std::sqrt(0.5);
        const ChQuaternion<> yawHalfPi(root, 0, 0, root);
        const ChVector3d worldVelocity(2, 10, 1);
        const auto bodyVelocity = yawHalfPi.RotateBack(worldVelocity);
        near(bodyVelocity.x(), 10);
        near(bodyVelocity.y(), -2);
        near(bodyVelocity.z(), 1);
        const auto roundtrip = yawHalfPi.Rotate(bodyVelocity);
        near(roundtrip.x(), 2);
        near(roundtrip.y(), 10);
        near(roundtrip.z(), 1);
        const ChQuaternion<> negative(-root, 0, 0, -root);
        near(negative.RotateBack(worldVelocity).x(), 10);
        near(std::hypot(worldVelocity.x(), worldVelocity.y(), worldVelocity.z()), std::sqrt(105.0));
        near(std::atan2(2 * (yawHalfPi.e0() * yawHalfPi.e3() + yawHalfPi.e1() * yawHalfPi.e2()),
                        1 - 2 * (yawHalfPi.e2() * yawHalfPi.e2() + yawHalfPi.e3() * yawHalfPi.e3())),
             std::numbers::pi / 2);

        bmw::BMW_E90 assembly;
        assembly.SetContactMethod(ChContactMethod::SMC);
        assembly.SetChassisCollisionType(CollisionType::NONE);
        assembly.SetChassisFixed(false);
        assembly.SetInitPosition(ChCoordsys<>(ChVector3d(0, 0, 0.6), QUNIT));
        assembly.SetTireType(TireModelType::TMEASY);
        assembly.SetTireStepSize(0.001);
        assembly.Initialize();
        auto& vehicle = assembly.GetVehicle();
        const auto referencePosition = vehicle.GetPos();
        near(referencePosition.x(), 0);
        near(referencePosition.y(), 0);
        near(referencePosition.z(), 0.6);
        const auto referenceVelocity = vehicle.GetPointVelocity(ChVector3d(0));
        near(referenceVelocity.x(), 0);
        near(referenceVelocity.y(), 0);
        near(referenceVelocity.z(), 0);
        const auto rotation = vehicle.GetRot();
        near(rotation.e0(), 1);
        near(rotation.e1(), 0);
        near(rotation.e2(), 0);
        near(rotation.e3(), 0);
        const auto comOffset = vehicle.GetChassisBody()->GetFrameCOMToRef().GetPos();
        require(std::isfinite(comOffset.x()) && std::isfinite(comOffset.y()) && std::isfinite(comOffset.z()), "finite COM offset");
        const auto bodyFromWorld = rotation.RotateBack(referenceVelocity);
        near(bodyFromWorld.x(), 0);
        near(bodyFromWorld.y(), 0);
        near(bodyFromWorld.z(), 0);

        auto chassis = vehicle.GetChassisBody();
        require(chassis.get() != nullptr, "chassis body present");
        const ChVector3d comVelocity(3.0, -4.0, 1.5);
        const ChVector3d angularVelocity(0.2, -0.5, 1.7);
        const double yawAngle = 0.7;
        const ChQuaternion<> yawRotation(std::cos(yawAngle / 2), 0, 0, std::sin(yawAngle / 2));
        const ChVector3d refPosition(1.2, -0.3, 0.6);
        chassis->SetFrameRefToAbs(ChFrame<>(refPosition, yawRotation));
        chassis->SetPosDt(comVelocity);
        chassis->SetAngVelParent(angularVelocity);
        chassis->Update(0.0, UpdateFlags::UPDATE_ALL);
        const auto pointVelocity = vehicle.GetPointVelocity(ChVector3d(0));
        const ChVector3d refOrigin = chassis->GetFrameRefToAbs().GetPos();
        const ChVector3d comOrigin = chassis->GetPos();
        const ChVector3d lever = refOrigin - comOrigin;
        const ChVector3d comVelocityRead = chassis->GetPosDt();
        const ChVector3d angularVelocityRead = chassis->GetAngVelParent();
        const ChVector3d expectedPointVelocity = comVelocityRead + Vcross(angularVelocityRead, lever);
        near(pointVelocity.x(), expectedPointVelocity.x());
        near(pointVelocity.y(), expectedPointVelocity.y());
        near(pointVelocity.z(), expectedPointVelocity.z());
        const auto comOffsetInRef = chassis->GetFrameCOMToRef().GetPos();
        const ChVector3d expectedComLever = vehicle.GetRot().Rotate(comOffsetInRef);
        near(comOrigin.x() - refOrigin.x(), expectedComLever.x());
        near(comOrigin.y() - refOrigin.y(), expectedComLever.y());
        near(comOrigin.z() - refOrigin.z(), expectedComLever.z());
        const ChVector3d probe(1.0, 2.0, 3.0);
        const auto rotatedQ = yawRotation.Rotate(probe);
        const ChQuaternion<> negated(-yawRotation.e0(), -yawRotation.e1(), -yawRotation.e2(), -yawRotation.e3());
        const auto rotatedNegQ = negated.Rotate(probe);
        near(rotatedQ.x(), rotatedNegQ.x());
        near(rotatedQ.y(), rotatedNegQ.y());
        near(rotatedQ.z(), rotatedNegQ.z());

        for (const auto& bodyRotation : {QUNIT, QuatFromAngleZ(std::numbers::pi / 2),
                                         QuatFromAngleZ(0.7) * QuatFromAngleY(-0.2) * QuatFromAngleX(0.1)}) {
            chassis->SetFrameRefToAbs(ChFrame<>(refPosition, bodyRotation));
            for (auto side : {LEFT, RIGHT}) {
                const double deltaRad = side == LEFT ? 0.2 : -0.3;
                auto wheel = vehicle.GetAxles()[0]->GetWheels()[side];
                for (double spinRad : {0.0, 1.1, -2.4}) {
                    const auto wheelRotation = bodyRotation * QuatFromAngleZ(deltaRad) * QuatFromAngleY(spinRad);
                    for (double sign : {1.0, -1.0}) {
                        wheel->GetSpindle()->SetRot(wheelRotation * sign);
                        const auto observedWheel = wheel->GetState().rot;
                        const auto observedBody = vehicle.GetRot();
                        near(vehicle_adapter::detail::observeRoadWheelAngleBodyRad(observedBody, observedWheel), deltaRad);
                        const ChQuaternion<> negatedBody(-observedBody.e0(), -observedBody.e1(), -observedBody.e2(), -observedBody.e3());
                        near(vehicle_adapter::detail::observeRoadWheelAngleBodyRad(negatedBody, observedWheel), deltaRad);
                    }
                }
            }
        }
        for (const auto& invalidRotation : {ChQuaternion<>(2, 0, 0, 0), ChQuaternion<>(std::numeric_limits<double>::quiet_NaN(), 0, 0, 0), ChQuaternion<>(std::numeric_limits<double>::infinity(), 0, 0, 0)}) {
            bool rejected = false;
            try {
                vehicle_adapter::detail::observeRoadWheelAngleBodyRad(QUNIT, invalidRotation);
            } catch (const std::exception&) {
                rejected = true;
            }
            require(rejected, "invalid wheel quaternion must fail before rotation");
        }
        bool degenerateRejected = false;
        try {
            auto wheel = vehicle.GetAxles()[0]->GetWheels()[LEFT];
            wheel->GetSpindle()->SetRot(QuatFromAngleX(std::numbers::pi / 2));
            vehicle_adapter::detail::observeRoadWheelAngleBodyRad(QUNIT, wheel->GetState().rot);
        } catch (const std::exception&) {
            degenerateRejected = true;
        }
        require(degenerateRejected, "vertical real wheel axle must reject its XY projection");

        vehicle_adapter::ChronoVehicleBackend backend;
        vehicle_adapter::RunConfig config;
        config.durationS = 1.0;
        config.stepS = 0.001;
        config.schedule.throttleFull = 0;
        config.schedule.throttleRampStartS = 0;
        backend.initialize(config);
        require(!backend.lastAccepted() && backend.initialState().has_value(), "initial state publication");
        const auto plan = vehicle_adapter::detail::validateConfig(config);
        for (std::size_t i = 0; i < plan.steps; ++i)
            backend.step();
        const auto final = *backend.lastAccepted();
        for (const auto& wheel : final.wheels) {
            require(std::isfinite(wheel.supportWorldZN), "finite flat static support");
            require(wheel.supportWorldZN > 0, "flat static support must be positive world Z");
        }
        std::cout << "PASS real Chrono frame REF + flat static positive support; not scientific validation\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
