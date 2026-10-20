#include "vehicle_backend_internal.hpp"
#include "wheel_observation.hpp"
#include <cmath>
#include <stdexcept>
#include "chrono/ChVersion.h"
#include "chrono/core/ChCoordsys.h"
#include "chrono/core/ChQuaternion.h"
#include "chrono/core/ChVector3.h"
#include "chrono/physics/ChContactMaterialSMC.h"
#include "chrono/physics/ChBodyAuxRef.h"
#include "chrono/physics/ChSystem.h"
#include "chrono/solver/ChIterativeSolver.h"
#include "chrono_models/vehicle/bmw/BMW_E90.h"
#include "chrono_vehicle/ChVehicleDataPath.h"
#include "chrono_vehicle/ChWorldFrame.h"
#include "chrono_vehicle/terrain/RigidTerrain.h"
#include "chrono_vehicle/wheeled_vehicle/ChTire.h"

namespace vehicle_adapter {
using namespace chrono;
using namespace chrono::vehicle;
namespace {
Vector3 vector(const ChVector3d& value) {
    return {value.x(), value.y(), value.z()};
}
constexpr std::array<std::pair<int, VehicleSide>, 4> wheelOrder{{{0, LEFT}, {0, RIGHT}, {1, LEFT}, {1, RIGHT}}};
void checkWheels(ChWheeledVehicle& vehicle) {
    if (vehicle.GetAxles().size() != 2)
        throw std::runtime_error("expected two E90 axles");
    for (auto [axle, side] : wheelOrder) {
        const auto axleObject = vehicle.GetAxles()[axle];
        if (!axleObject || !axleObject->m_suspension || axleObject->GetWheels().size() != 2)
            throw std::runtime_error("required axle/suspension/wheel list missing");
        const auto wheel = axleObject->GetWheels()[side];
        if (!wheel || !wheel->GetTire())
            throw std::runtime_error("required suspension/wheel/tire channel missing");
        detail::validateWheelPoint(vector(wheel->GetPos()));
    }
}
} // namespace
struct ChronoVehicleBackend::Impl::Model {
    std::unique_ptr<bmw::BMW_E90> vehicle;
    std::unique_ptr<RigidTerrain> terrain;
};
ChronoVehicleBackend::Impl::Impl() = default;
ChronoVehicleBackend::Impl::~Impl() = default;
void ChronoVehicleBackend::Impl::rebuildModel() {
    model.reset();
    if (!ChWorldFrame::IsISO())
        throw std::runtime_error("only ISO world (Z up) is supported");
    auto candidate = std::make_unique<Model>();
    candidate->vehicle = std::make_unique<bmw::BMW_E90>();
    auto& assembly = *candidate->vehicle;
    assembly.SetContactMethod(ChContactMethod::SMC);
    assembly.SetChassisCollisionType(CollisionType::NONE);
    assembly.SetChassisFixed(false);
    assembly.SetInitPosition(ChCoordsys<>(ChVector3d(0, 0, 0.6), QUNIT));
    assembly.SetTireType(TireModelType::TMEASY);
    assembly.SetTireStepSize(0.001);
    assembly.Initialize();
    assembly.SetChassisVisualizationType(VisualizationType::NONE);
    assembly.SetSuspensionVisualizationType(VisualizationType::NONE);
    assembly.SetSteeringVisualizationType(VisualizationType::NONE);
    assembly.SetWheelVisualizationType(VisualizationType::NONE);
    assembly.SetTireVisualizationType(VisualizationType::NONE);
    auto* system = assembly.GetSystem();
    system->SetTimestepperType(ChTimestepper::Type::EULER_IMPLICIT_LINEARIZED);
    system->SetSolverType(ChSolver::Type::BARZILAIBORWEIN);
    auto solver = std::dynamic_pointer_cast<ChIterativeSolver>(system->GetSolver());
    if (!solver)
        throw std::runtime_error("iterative solver unavailable");
    solver->SetMaxIterations(150);
    if (system->GetSolverType() != ChSolver::Type::BARZILAIBORWEIN ||
        system->GetTimestepperType() != ChTimestepper::Type::EULER_IMPLICIT_LINEARIZED ||
        solver->GetMaxIterations() != 150 || !std::isfinite(solver->GetTolerance()) || solver->GetTolerance() < 0)
        throw std::runtime_error("solver configuration mismatch");
    candidate->terrain = std::make_unique<RigidTerrain>(system);
    auto material = chrono_types::make_shared<ChContactMaterialSMC>();
    material->SetFriction(0.9f);
    material->SetRestitution(0.01f);
    material->SetYoungModulus(2e7f);
    material->SetPoissonRatio(0.3f);
    candidate->terrain->AddPatch(material, ChCoordsys<>(ChVector3d(0, 0, 0), QUNIT), detail::flatPatchLengthM, detail::flatPatchWidthM);
    candidate->terrain->Initialize();
    checkWheels(assembly.GetVehicle());
    if (system->GetChTime() != 0)
        throw std::runtime_error("initial backend time is not zero");
    modelMetadata = {CHRONO_VERSION, "BMW_E90/TMEASY", GetVehicleDataPath(),
                     "compiled E90/TMeasy model; no external data read with visualization NONE",
                     vector(assembly.GetVehicle().GetChassisBody()->GetFrameCOMToRef().GetPos()),
                     "EULER_IMPLICIT_LINEARIZED", "BARZILAIBORWEIN", solver->GetMaxIterations(), solver->GetTolerance()};
    for (double value : modelMetadata.chassisComOffsetBodyM)
        if (!std::isfinite(value))
            throw std::runtime_error("invalid chassis COM offset");
    model = std::move(candidate);
}
Kinematics ChronoVehicleBackend::Impl::readKinematics() const {
    auto& vehicle = model->vehicle->GetVehicle();
    if (!vehicle.GetChassisBody())
        throw std::runtime_error("required chassis body missing");
    Kinematics value;
    value.positionWorldM = vector(vehicle.GetPos());
    const auto velocity = vehicle.GetPointVelocity(ChVector3d(0));
    const auto rotation = vehicle.GetRot();
    value.velocityWorldMps = vector(velocity);
    value.velocityBodyMps = vector(rotation.RotateBack(velocity));
    value.quaternionBw = {rotation.e0(), rotation.e1(), rotation.e2(), rotation.e3()};
    value.speedNormMps = std::hypot(velocity.x(), velocity.y(), velocity.z());
    value.yawRad = std::atan2(2 * (rotation.e0() * rotation.e3() + rotation.e1() * rotation.e2()),
                              1 - 2 * (rotation.e2() * rotation.e2() + rotation.e3() * rotation.e3()));
    return value;
}
void ChronoVehicleBackend::Impl::advanceModel(const DriverRequest& request, double timeS, double stepS) {
    DriverInputs inputs{};
    inputs.m_clutch = 0;
    inputs.m_throttle = request.throttle;
    inputs.m_braking = request.braking;
    inputs.m_steering = request.steeringNormalized;
    model->terrain->Synchronize(timeS);
    model->vehicle->Synchronize(timeS, inputs, *model->terrain);
    model->vehicle->Advance(stepS);
}
Snapshot ChronoVehicleBackend::Impl::readModelSnapshot() const {
    Snapshot candidate;
    auto& vehicle = model->vehicle->GetVehicle();
    candidate.timeS = vehicle.GetSystem()->GetChTime();
    candidate.kinematics = readKinematics();
    checkWheels(vehicle);
    for (std::size_t i = 0; i < wheelOrder.size(); ++i) {
        const auto [axle, side] = wheelOrder[i];
        const auto report = vehicle.GetTire(axle, side)->ReportTireForce(model->terrain.get());
        const auto reportDiagnostic = detail::diagnoseTireReport(vector(report.force), vector(report.point), vector(report.moment), candidate.kinematics.positionWorldM);
        candidate.wheels[i].supportWorldZN = reportDiagnostic.supportWorldZN;
        candidate.wheels[i].tireMomentAboutRefWorldNm = reportDiagnostic.tireMomentAboutRefWorldNm;
        candidate.wheels[i].axleSpeedRadS = vehicle.GetSuspension(axle)->GetAxleSpeed(side);
        if (i < candidate.frontWheelAngleBodyRad.size()) {
            const auto wheelRotation = vehicle.GetAxles()[axle]->GetWheels()[side]->GetState().rot;
            candidate.frontWheelAngleBodyRad[i] = detail::observeRoadWheelAngleBodyRad(vehicle.GetRot(), wheelRotation);
        }
    }
    return candidate;
}
} // namespace vehicle_adapter
