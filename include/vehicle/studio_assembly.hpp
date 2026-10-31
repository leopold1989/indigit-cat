#pragma once

#include "vehicle/studio_model.hpp"
#include <optional>
#include <string>
#include <vector>

namespace vehicle::studio {
inline constexpr const char* assemblyId = "original-i4-vehicle-assembly-v1";
inline constexpr double crankRadius = .045, rodLength = .16, crankZ = .45;
inline constexpr Vec cabinFloorCenter{-.455, 0, .43}, cabinFloorHalf{.895, .68, .045};
inline constexpr Vec dashboardCenter{.42, 0, .84}, dashboardHalf{.14, .68, .085};
inline constexpr Vec engineBlockCenter{1.155, 0, .59}, engineBlockHalf{.445, .165, .125};
inline constexpr Vec transmissionCenter{.59, 0, .53}, transmissionHalf{.11, .145, .12};
inline constexpr double firewallX = .61;
inline constexpr std::array<double, 4> cylinderX{1.50, 1.27, 1.04, .81};
inline constexpr std::array<double, 4> firingPhase{0, 3 * pi, pi, 2 * pi}; // 1-3-4-2

enum class Stroke { Power,
                    Exhaust,
                    Intake,
                    Compression };
struct CylinderPose {
    Vec crankPin, wristPin;
    double cyclePhase, intakeLift, exhaustLift, camAngle;
    Stroke stroke;
};
struct MechanismDimensions {
    double crankRadiusM = crankRadius, rodLengthM = rodLength, crankHeightM = crankZ;
};
double wrapCycle(double radians);
CylinderPose cylinderPose(int cylinder, double radians, MechanismDimensions dimensions = {});
double advanceTeaching(double degrees, double elapsedS, int rpm, bool step = false);
struct TeachingCue {
    bool intake, exhaust, ignition;
    double travel;
};
TeachingCue teachingCue(const CylinderPose&);
const char* strokeName(Stroke);

// Body coordinates, SI metres, right-handed Z up. Quaternion is [w,x,y,z].
struct AssemblyTransform {
    Vec translation;
    std::array<double, 4> rotation{1, 0, 0, 0};
    Vec apply(Vec) const;
};
AssemblyTransform hoodTransform(double degrees);
Vec openedHood(Vec, double degrees);
enum class AssemblyKind { Teaching,
                          Engineering };
enum class EngineMode { Assembled,
                        Inspection,
                        Cutaway,
                        Exploded };
struct AssemblyRequest {
    AssemblyKind kind = AssemblyKind::Teaching;
    EngineMode mode = EngineMode::Assembled;
    double crankRadians = 0, hoodDegrees = 0;
    MechanismDimensions dimensions;
    AssemblyTransform engineToBody;
    bool mechanismGeometryAvailable = true;
};
struct EngineLayout {
    double headLiftM = 0, coverLiftM = 0, sumpLiftM = 0;
    bool cutaway = false, coverVisible = true, sumpVisible = true;
};
EngineLayout engineLayout(EngineMode);
struct AccessoryPose {
    const char* id;
    Vec center;
    double radiusM, angleRadians;
};
struct CrankJournal {
    Vec a, b;
    double radiusM;
};
struct ValvePose {
    int cylinder;
    bool intake;
    Vec seat, stemEnd;
};
inline constexpr double pistonRadiusM = .061, pistonRingTubeM = .0018;
inline constexpr double pistonTopM = .036, valveSeatM = .729, valveTravelM = .009;
inline constexpr double boreRadiusM = .077, rodRadiusM = .012;
inline constexpr double journalHalfGapM = .062;
struct StudioAssembly {
    AssemblyRequest request;
    EngineLayout layout;
    AssemblyTransform hood;
    std::optional<std::array<CylinderPose, 4>> cylinders;
    std::vector<AccessoryPose> accessories;
    std::vector<CrankJournal> journals;
    std::vector<ValvePose> valves;
};
StudioAssembly makeStudioAssembly(const AssemblyRequest& = {});
// Teaching states can never enter the engineering-state boundary. Even admitted
// engineering geometry remains unvalidated and does not authorize a solver.
void requireEngineeringAssembly(const StudioAssembly&);
struct AssemblyClearance {
    const char* pair;
    double lowerBoundM;
};
// Analytic conservative bounds for these named non-contact pairs, all phases.
// These are assumed diagnostic clearances, not a complete solid collision audit.
std::vector<AssemblyClearance> assemblyClearances(const StudioAssembly&);
std::string studioAssemblyManifest(const StudioAssembly&);
} // namespace vehicle::studio
