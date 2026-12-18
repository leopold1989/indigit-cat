#pragma once

// Assumed audit inputs. These are not measured vehicle data.
// The numbers are the double values passed to lateral::advance.

#include "linear_bicycle_reference.hpp"

#include <string>
#include <vector>

namespace p1in {

struct Plant {
    double massKg;
    double yawInertiaKgM2;
    double frontAxleToCgM;
    double rearAxleToCgM;
    double frontCorneringNPerRad;
    double rearCorneringNPerRad;
};

struct Interval {
    std::string id;
    Plant plant;
    double speedMps;
    double steerRad;
    double lateralForceN;
    double yawMomentNm;
    double lateralVelocity0Mps;
    double yawRate0RadS;
    double durationS;
    int substeps;
};

inline Plant baselinePlant() {
    return {1500.0, 2500.0, 1.4, 1.4, 120000.0, 120000.0};
}

// Coupled understeer: a*Cf != b*Cr and K > 0. Assumed.
inline Plant asymmetricPlant() {
    return {1500.0, 2500.0, 1.1, 1.7, 100000.0, 140000.0};
}

// Same cornering split as tests/lateral_tests.cpp oversteerCase. Assumed.
inline Plant oversteerPlant() {
    return {1500.0, 2500.0, 1.2, 1.5, 80000.0, 40000.0};
}

inline p1ref::Plant promote(const Plant& plant) {
    return {plant.massKg, plant.yawInertiaKgM2, plant.frontAxleToCgM, plant.rearAxleToCgM,
            plant.frontCorneringNPerRad, plant.rearCorneringNPerRad};
}

inline Interval interval(const std::string& id, Plant plant, double speedMps, double steerRad,
                         double lateralForceN, double yawMomentNm, double lateralVelocity0Mps,
                         double yawRate0RadS, double durationS, int substeps) {
    return {id, plant, speedMps, steerRad, lateralForceN, yawMomentNm, lateralVelocity0Mps,
            yawRate0RadS, durationS, substeps};
}

inline std::vector<Interval> baselineSubsteps() {
    const Plant plant = baselinePlant();
    const double totalS = 0.010;
    std::vector<Interval> rows;
    for (int count : {1, 2, 4, 10, 100}) {
        rows.push_back(interval("baseline_T10ms_n" + std::to_string(count), plant, 0.5, 0.0, 0.0, 0.0,
                                0.001, 0.0, totalS, count));
    }
    return rows;
}

inline std::vector<Interval> speedStepSweep() {
    const Plant plant = baselinePlant();
    const double speeds[] = {0.5, 0.6, 1.0, 5.0, 20.0};
    const double steps[] = {0.0001, 0.001, 0.0025, 0.005, 0.010};
    std::vector<Interval> rows;
    for (double speed : speeds) {
        for (double step : steps) {
            const std::string id = "sweep_vx" + std::to_string(speed) + "_h" + std::to_string(step);
            rows.push_back(interval(id, plant, speed, 0.0, 0.0, 0.0, 0.001, 0.0, step, 1));
        }
    }
    return rows;
}

inline std::vector<Interval> asymmetricCases() {
    const Plant plant = asymmetricPlant();
    std::vector<Interval> rows;
    for (int count : {1, 2, 4, 10, 100}) {
        rows.push_back(interval("asymmetric_vx0.5_T10ms_n" + std::to_string(count), plant, 0.5, 0.0, 0.0,
                                0.0, 0.001, 0.0002, 0.010, count));
    }
    rows.push_back(interval("asymmetric_vx5_h1ms", plant, 5.0, 0.0, 0.0, 0.0, 0.001, 0.0002, 0.001, 1));
    return rows;
}

inline std::vector<Interval> oversteerCases(double criticalSpeedMps) {
    const Plant plant = oversteerPlant();
    const double below = 0.6 * criticalSpeedMps;
    const double above = 1.5 * criticalSpeedMps;
    return {
        interval("oversteer_above_critical_h1ms", plant, above, 0.0, 0.0, 0.0, 0.0, 0.01, 0.001, 1),
        interval("oversteer_above_critical_h10ms", plant, above, 0.0, 0.0, 0.0, 0.0, 0.01, 0.010, 1),
        interval("oversteer_above_critical_T1s_h1ms", plant, above, 0.0, 0.0, 0.0, 0.0, 0.01, 1.0, 1000),
        interval("oversteer_above_critical_T1s_h10ms", plant, above, 0.0, 0.0, 0.0, 0.0, 0.01, 1.0, 100),
        interval("oversteer_below_critical_moderate_h10ms", plant, below, 0.0, 0.0, 0.0, 0.0, 0.01, 0.010, 1),
        interval("oversteer_below_critical_moderate_T1s_h1ms", plant, below, 0.0, 0.0, 0.0, 0.0, 0.01, 1.0, 1000),
        interval("oversteer_stable_but_stiff_vx0.5_h10ms", plant, 0.5, 0.0, 0.0, 0.0, 0.001, 0.0, 0.010, 1),
    };
}

inline std::vector<Interval> sanityIntervals() {
    return {interval("affine_sanity_vx5_h1ms", baselinePlant(), 5.0, 0.01, 50.0, -20.0, 0.001, 0.0001,
                     0.001, 1)};
}

// Two constant-input pieces. The second piece changes both speed and steer.
inline std::vector<Interval> piecewisePieces() {
    const Plant plant = baselinePlant();
    return {
        interval("piece_vx0.5_delta0", plant, 0.5, 0.0, 0.0, 0.0, 0.001, 0.0, 0.010, 1),
        interval("piece_vx5_delta0.01", plant, 5.0, 0.01, 0.0, 0.0, 0.0, 0.0, 0.010, 1),
    };
}

struct ChainPoint {
    std::string id;
    long double lateralVelocityMps;
    long double yawRateRadS;
    Interval piece;
};

// Exact chain. The second piece inherits the long-double end state, not a fresh zero.
inline std::vector<ChainPoint> piecewiseExactChain() {
    std::vector<ChainPoint> points;
    long double lateral = 0.001L;
    long double yaw = 0.0L;
    int index = 0;
    for (const auto& piece : piecewisePieces()) {
        ++index;
        const p1ref::State end = p1ref::exactAt(promote(piece.plant), piece.speedMps, piece.steerRad,
                                                piece.lateralForceN, piece.yawMomentNm,
                                                p1ref::State{lateral, yaw}, piece.durationS);
        ChainPoint point;
        point.id = "chain_piece" + std::to_string(index);
        point.lateralVelocityMps = end.lateralVelocityMps;
        point.yawRateRadS = end.yawRateRadS;
        point.piece = piece;
        point.piece.id = point.id;
        point.piece.lateralVelocity0Mps = static_cast<double>(lateral);
        point.piece.yawRate0RadS = static_cast<double>(yaw);
        points.push_back(point);
        lateral = end.lateralVelocityMps;
        yaw = end.yawRateRadS;
    }
    return points;
}

inline p1ref::State exactInterval(const Interval& row) {
    return p1ref::exactAt(promote(row.plant), row.speedMps, row.steerRad, row.lateralForceN,
                          row.yawMomentNm,
                          p1ref::State{row.lateralVelocity0Mps, row.yawRate0RadS}, row.durationS);
}

} // namespace p1in
