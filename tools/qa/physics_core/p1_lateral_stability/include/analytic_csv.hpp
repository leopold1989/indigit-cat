#pragma once

#include "scenarios.hpp"

#include <cmath>
#include <iomanip>
#include <ostream>
#include <sstream>

namespace p1out {

inline std::string sci(long double value) {
    std::ostringstream out;
    out.setf(std::ios::scientific);
    out << std::setprecision(16) << static_cast<double>(value);
    return out.str();
}

inline void writeAnalyticRow(std::ostream& out, const p1in::Interval& row) {
    const p1ref::Plant plant = p1in::promote(row.plant);
    const p1ref::Affine system = p1ref::affineSystem(plant, row.speedMps, row.steerRad, row.lateralForceN,
                                                     row.yawMomentNm);
    const p1ref::EigenPair eig = p1ref::eigenvalues(system);
    const p1ref::State exact = p1in::exactInterval(row);
    const long double fullStep = row.durationS;
    const long double substep = row.durationS / static_cast<long double>(row.substeps);
    out << row.id << ',' << sci(exact.lateralVelocityMps) << ',' << sci(exact.yawRateRadS) << ','
        << sci(eig.first.real()) << ',' << sci(eig.first.imag()) << ',' << sci(eig.second.real()) << ','
        << sci(eig.second.imag()) << ',' << sci(eig.trace) << ',' << sci(eig.determinant) << ','
        << sci(eig.discriminant) << ',' << sci(p1ref::rk4SpectralRadius(eig, substep)) << ','
        << sci(p1ref::rk4SpectralRadius(eig, fullStep)) << ','
        << (p1ref::asymptoticallyStable(eig) ? "stable" : "unstable") << ','
        << p1ref::decayingModeSubsteps(eig, fullStep) << '\n';
}

inline void writeAnalyticCsv(std::ostream& out) {
    out << "id,vy_exact_mps,r_exact_rad_s,lambda1_re,lambda1_im,lambda2_re,lambda2_im,trace,det,"
           "discriminant,rk4_radius_substep,rk4_radius_full_duration,continuous,n_min_decaying\n";
    const long double critical = p1ref::criticalSpeedMps(p1in::promote(p1in::oversteerPlant()));
    for (const auto& row : p1in::baselineSubsteps()) {
        writeAnalyticRow(out, row);
    }
    for (const auto& row : p1in::speedStepSweep()) {
        writeAnalyticRow(out, row);
    }
    for (const auto& row : p1in::asymmetricCases()) {
        writeAnalyticRow(out, row);
    }
    for (const auto& row : p1in::oversteerCases(static_cast<double>(critical))) {
        writeAnalyticRow(out, row);
    }
    for (const auto& row : p1in::sanityIntervals()) {
        writeAnalyticRow(out, row);
    }
    for (const auto& point : p1in::piecewiseExactChain()) {
        p1in::Interval row = point.piece;
        row.id = point.id;
        const p1ref::Plant plant = p1in::promote(row.plant);
        const p1ref::Affine system = p1ref::affineSystem(plant, row.speedMps, row.steerRad, row.lateralForceN,
                                                         row.yawMomentNm);
        const p1ref::EigenPair eig = p1ref::eigenvalues(system);
        out << point.id << ',' << sci(point.lateralVelocityMps) << ',' << sci(point.yawRateRadS) << ','
            << sci(eig.first.real()) << ',' << sci(eig.first.imag()) << ',' << sci(eig.second.real()) << ','
            << sci(eig.second.imag()) << ',' << sci(eig.trace) << ',' << sci(eig.determinant) << ','
            << sci(eig.discriminant) << ',' << sci(p1ref::rk4SpectralRadius(eig, row.durationS)) << ','
            << sci(p1ref::rk4SpectralRadius(eig, row.durationS)) << ','
            << (p1ref::asymptoticallyStable(eig) ? "stable" : "unstable") << ','
            << p1ref::decayingModeSubsteps(eig, row.durationS) << '\n';
    }
}

} // namespace p1out
