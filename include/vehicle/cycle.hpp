#pragma once

#include <vector>

namespace vehicle::cycle {

struct SpeedTrace {
    std::vector<double> timeS, speedMps;
};

struct RoadLoad {
    double aN, bNsPerM, cNs2PerM2, equivalentMassKg;
};

struct CycleEnergy {
    double positiveJ, negativeJ, distanceM, durationS, positiveJPerM;
};

// REQ-003: prescribed forward speed on a flat road, SI throughout. The scalar
// wheel-end tractive force is along body +X; no spatial contact is resolved.
// Road load is A+B*v+C*v^2 for v>0, zero at rest; inertia is m_eq*a.
// Speed is linear on each interval. Integrate positive/negative power exactly
// after splitting at its roots. Negative energy is not actual regeneration.
// Inputs are read-only; no solver, fuel, charge or accumulated state is changed.
// A/B/C may be any finite values; equivalent mass must be finite and positive.
// Throws std::invalid_argument for invalid traces/parameters or zero distance,
// std::overflow_error if the calculation cannot produce finite double outputs.
CycleEnergy tractiveEnergy(const SpeedTrace& trace, const RoadLoad& roadLoad);

} // namespace vehicle::cycle
