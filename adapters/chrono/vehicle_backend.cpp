#include "vehicle_backend.hpp"

#include <array>
#include <cmath>
#include <stdexcept>
#include <string>

#include "chrono/core/ChCoordsys.h"
#include "chrono/core/ChQuaternion.h"
#include "chrono/core/ChVector3.h"
#include "chrono/assets/ChColor.h"
#include "chrono/physics/ChContactMaterial.h"
#include "chrono/physics/ChSystemSMC.h"
#include "chrono_models/vehicle/bmw/BMW_E90.h"
#include "chrono_vehicle/ChSubsysDefs.h"
#include "chrono_vehicle/wheeled_vehicle/ChTire.h"
#include "chrono_vehicle/terrain/RigidTerrain.h"

using namespace chrono;
using namespace chrono::vehicle;

namespace vehicle_adapter {

namespace {

double wheelNormalLoad(ChWheeledVehicle& veh, int axle, VehicleSide side, ChTerrain& terrain) {
    auto tire = veh.GetTire(axle, side);
    if (!tire)
        return 0.0;
    const TerrainForce force = tire->ReportTireForce(&terrain);
    return force.force.z();  // +Z support; gravity acts on the chassis
}

}  // namespace

struct ChronoVehicleBackend::Impl {
    std::unique_ptr<chrono::vehicle::bmw::BMW_E90> model;
    std::unique_ptr<RigidTerrain> terrain;
    double lastSpeed = 0.0;
    double lastAccel = 0.0;
    std::size_t steps = 0;
};

ChronoVehicleBackend::ChronoVehicleBackend() : impl_(std::make_unique<Impl>()) {}

ChronoVehicleBackend::~ChronoVehicleBackend() = default;

void ChronoVehicleBackend::initialize() {
    auto& imp = *impl_;

    imp.model = std::make_unique<chrono::vehicle::bmw::BMW_E90>();
    imp.model->SetContactMethod(ChContactMethod::SMC);
    imp.model->SetChassisCollisionType(CollisionType::NONE);
    imp.model->SetChassisFixed(false);
    imp.model->SetInitPosition(ChCoordsys<>(ChVector3d(0.0, 0.0, 0.6)));
    imp.model->SetTireType(TireModelType::TMEASY);
    imp.model->SetTireStepSize(1e-3);
    imp.model->Initialize();

    imp.model->SetChassisVisualizationType(VisualizationType::NONE);
    imp.model->SetSuspensionVisualizationType(VisualizationType::NONE);
    imp.model->SetSteeringVisualizationType(VisualizationType::NONE);
    imp.model->SetWheelVisualizationType(VisualizationType::NONE);
    imp.model->SetTireVisualizationType(VisualizationType::NONE);

    imp.model->GetSystem()->SetCollisionSystemType(ChCollisionSystem::Type::BULLET);

    imp.terrain = std::make_unique<RigidTerrain>(imp.model->GetSystem());
    auto material = chrono_types::make_shared<ChContactMaterialSMC>();
    material->SetFriction(0.9f);
    material->SetRestitution(0.01f);
    material->SetYoungModulus(2e7f);
    material->SetPoissonRatio(0.3f);
    auto patch = imp.terrain->AddPatch(material, ChCoordsys<>(ChVector3d(0, 0, 0), QUNIT), 400.0, 40.0);
    patch->SetColor(ChColor(0.5f, 0.5f, 0.5f));
    imp.terrain->Initialize();
}

Snapshot ChronoVehicleBackend::step(double stepS, const DriverSchedule& schedule) {
    auto& imp = *impl_;
    if (!imp.model)
        throw std::runtime_error("ChronoVehicleBackend::step called before initialize()");

    auto& model = *imp.model;
    auto& veh = model.GetVehicle();
    const double time = veh.GetSystem()->GetChTime();

    // Scripted driver inputs (2-channel: throttle/brake, steering).
    DriverInputs inputs;
    inputs.m_throttle = 0.0;
    inputs.m_braking = 0.0;
    inputs.m_steering = 0.0;
    if (time >= schedule.throttleRampStartS) {
        const double ramp = schedule.throttleRampLengthS > 0.0
                                ? (time - schedule.throttleRampStartS) / schedule.throttleRampLengthS
                                : 1.0;
        inputs.m_throttle = schedule.throttleFull * std::min(1.0, std::max(0.0, ramp));
    }
    if (schedule.brakeStartS >= 0.0 && time >= schedule.brakeStartS)
        inputs.m_braking = schedule.brakeFull;
    if (schedule.steerStartS >= 0.0 && time >= schedule.steerStartS)
        inputs.m_steering = schedule.steerFull;

    imp.terrain->Synchronize(time);
    model.Synchronize(time, inputs, *imp.terrain);
    model.Advance(stepS);
    ++imp.steps;

    Snapshot snap;
    snap.timeS = veh.GetSystem()->GetChTime();

    const ChVector3d pos = veh.GetPos();
    const ChVector3d vel = veh.GetChassisBody()->GetPosDt();

    snap.positionXM = pos.x();
    snap.positionYM = pos.y();
    snap.speedMps = vel.x();
    const ChQuaternion<>& rot = veh.GetRot();
    const double q0 = rot.e0(), q1 = rot.e1(), q2 = rot.e2(), q3 = rot.e3();
    snap.yawRad = std::atan2(2.0 * (q0 * q3 + q1 * q2), 1.0 - 2.0 * (q2 * q2 + q3 * q3));

    const double dt = stepS > 0.0 ? stepS : 1e-3;
    snap.accelerationMps2 = (snap.speedMps - imp.lastSpeed) / dt;
    imp.lastSpeed = snap.speedMps;

    snap.wheels.resize(4);
    const std::array<std::pair<int, VehicleSide>, 4> wheels = {
        std::make_pair(0, LEFT), std::make_pair(0, RIGHT),
        std::make_pair(1, LEFT), std::make_pair(1, RIGHT)};
    for (std::size_t i = 0; i < wheels.size(); ++i) {
        const int axle = wheels[i].first;
        const VehicleSide side = wheels[i].second;
        snap.wheels[i].axleSpeedRadS = veh.GetSuspension(axle)->GetAxleSpeed(side);
        snap.wheels[i].normalLoadN = wheelNormalLoad(veh, axle, side, *impl_->terrain);
    }
    (void)imp.lastAccel;
    return snap;
}

double ChronoVehicleBackend::timeS() const {
    return impl_->model ? impl_->model->GetSystem()->GetChTime() : 0.0;
}

std::size_t ChronoVehicleBackend::stepCount() const {
    return impl_->steps;
}

}  // namespace vehicle_adapter
