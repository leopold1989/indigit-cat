#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <optional>
#include <string>

namespace vehicle_adapter {
using Vector3 = std::array<double, 3>;
struct Kinematics {
    Vector3 positionWorldM{};                       // Chassis REF origin O, not COM.
    Vector3 velocityWorldMps{};                     // Same point O and time as position.
    Vector3 velocityBodyMps{};                      // REF axes: X forward, Y left, Z up.
    std::array<double, 4> quaternionBw{1, 0, 0, 0}; // Body -> world [w,x,y,z].
    double speedNormMps = 0;
    double yawRad = 0;
};
struct WheelState {
    double axleSpeedRadS = 0;            // Suspension axle API convention, rad/s.
    double supportWorldZN = 0;           // Ground on wheel, W +Z, N, reported at wheel center.
    Vector3 tireMomentAboutRefWorldNm{}; // Diagnostic only, W, about chassis REF O at report time.
};
struct DriverSchedule {
    double throttleRampStartS = 1;
    double throttleRampLengthS = 1;
    double throttleFull = 0.6;
    double brakeStartS = -1; // Exactly -1 disables the event.
    double brakeFull = 0.8;
    double steerStartS = -1;
    double steeringNormalized = 0; // Unit 1, [-1,1], positive left; not a wheel angle.
};
struct RunConfig {
    double durationS = 5;
    double stepS = 0.001;
    DriverSchedule schedule;
};
struct DriverRequest {
    double throttle = 0;
    double braking = 0;
    double steeringNormalized = 0;
    double clutch = 0;
};
struct Snapshot {
    std::uint64_t runId = 0;
    std::size_t acceptedStep = 0;
    double timeS = 0;
    Kinematics kinematics;
    std::optional<double> duBodyDtMps2; // Accepted u_B difference; not inertial acceleration.
    double inputEvalTimeS = 0;
    DriverRequest inputs;
    double forceKinematicsTimeS = 0;
    double forceReportTimeS = 0;                    // post_advance_cached_tmeasy, not re-synchronized.
    std::array<WheelState, 4> wheels{};             // FL, FR, RL, RR.
    std::array<double, 2> frontWheelAngleBodyRad{}; // FL, FR; wheel plane in REF XY, modulo pi.
};
enum class BackendState { Created,
                          Ready,
                          Cancelled,
                          Failed };
struct Diagnostic {
    std::string phase;
    std::uint64_t runId = 0;
    std::size_t attemptedStep = 0;
    double lastAcceptedTimeS = 0;
    double attemptedTimeS = 0;
    std::string reason;
    std::optional<Snapshot> previousRunLastAccepted; // Only reset failure, old runId.
};
struct ModelMetadata {
    std::string backendVersion;
    std::string modelIdentity;
    std::string dataDirectory;
    std::string dataIdentity;
    Vector3 chassisComOffsetBodyM{}; // Model COM relative to REF, m; assumed.
    std::string timestepper;
    std::string solver;
    int solverMaxIterations = 0;
    double solverTolerance = 0;
};
// Concrete standalone backend; one serial owner, no reentrant/concurrent calls.
class ChronoVehicleBackend {
  public:
    ChronoVehicleBackend();
    ~ChronoVehicleBackend();
    ChronoVehicleBackend(const ChronoVehicleBackend&) = delete;
    ChronoVehicleBackend& operator=(const ChronoVehicleBackend&) = delete;
    void initialize(const RunConfig& config);
    Snapshot step();
    void cancel();
    void reset();
    BackendState state() const;
    std::optional<Kinematics> initialState() const;
    std::optional<Snapshot> lastAccepted() const;
    double timeS() const;
    std::size_t stepCount() const;
    std::optional<Diagnostic> diagnostic() const;
    ModelMetadata metadata() const;

  private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};
} // namespace vehicle_adapter
