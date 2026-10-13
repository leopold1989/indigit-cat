#pragma once

// AeroMap contract (W1 D4). Pure domain types and lookup; no file I/O, Qt or
// CFD. Maps are produced offline (CFD/wind tunnel) and imported by an adapter
// (adapters/aero). The extended consumer optionally applies planar Fx/Fy/Mz.
// Nothing here runs CFD.
//
// Frame: body, X forward, Y left, Z up (adapters convert other frames).
// Coefficients are signed force/moment on the vehicle in that frame:
//   F = q * A_ref * [Cx, Cy, Cz],  M_ref = q * A_ref * L_ref * [CMx, CMy, CMz],
//   q = 0.5 * rho * |v_rel|^2,     M_CG = M_ref + r_ref x F  (r_ref from CG).
// v_rel = vehicle velocity relative to air (vehicle - air), body frame.
// Axes: speed |v_rel| [m/s], aero slip beta = atan2(v_rel_y, v_rel_x) [rad], ride height [m] (+ road-up clearance). Pitch/roll axes need a
// versioned schema extension (validity is declared now, lookup rejects
// non-zero attitude in Scientific mode).

#include <array>
#include <cstdint>
#include <string>
#include <vector>

namespace vehicle::aero {

struct Coefficients {
    double cx = 0, cy = 0, cz = 0, cmx = 0, cmy = 0, cmz = 0;
};

struct Range {
    double lo = 0, hi = 0;
};

struct Validity {
    Range speedMps, betaRad, rideHeightM, pitchRad, rollRad;
};

struct AeroMap {
    std::vector<double> speedAxisMps, betaAxisRad, rideHeightAxisM; // strictly increasing
    // Row-major [speed][beta][rideHeight].
    std::vector<Coefficients> coefficients;
    double referenceAreaM2 = 0;
    double referenceLengthM = 0;
    std::array<double, 3> momentReferencePointBodyM{}; // from CG, body frame
    Validity validity;
    std::string provenance; // official_spec|measured|calibrated|estimated|assumed
    std::string sourceReference;
    std::string qualityEvidenceReference;
    std::uint64_t fileHashFnv1a64 = 0; // identifier of imported bytes, not authentication
    std::string sourceFrame;           // as declared in the file, before conversion
    std::string sourceSchema;          // from the same adapter parse as the grid
};

enum class LookupPolicy { Scientific,
                          Exploratory };

struct Query {
    double speedMps = 0, betaRad = 0, rideHeightM = 0, pitchRad = 0, rollRad = 0;
};

enum WarningFlag : unsigned {
    NoWarning = 0,
    SpeedClamped = 1u << 0,
    BetaClamped = 1u << 1,
    RideHeightClamped = 1u << 2,
    AttitudeOutsideValidity = 1u << 3,
};

struct Lookup {
    Coefficients coefficients;
    unsigned warnings = NoWarning;
};

struct BodyWrench {
    std::array<double, 3> forceN{};       // body frame, on vehicle
    std::array<double, 3> momentAtCgNm{}; // body frame, about CG
};

bool isKnownProvenance(const std::string& provenance);
// Throws std::invalid_argument on any structural/contract violation.
void validate(const AeroMap& map);
// Scientific: any axis outside the declared validity domain throws
// std::domain_error (never extrapolates). Exploratory: clamps to the domain
// and reports warning flags. Interpolation is trilinear.
Lookup lookup(const AeroMap& map, const Query& query, LookupPolicy policy);
BodyWrench bodyWrench(const AeroMap& map, const Coefficients& c, double airDensityKgM3,
                      double relativeSpeedMps);

} // namespace vehicle::aero
