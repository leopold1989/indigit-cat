// Copyright 2026 Simon Sagmeister
// SPDX-License-Identifier: Apache-2.0
// faithful port of OCD 94f8fb187fb0ed22bba1d809bd74f66d1ff75af4
// Source: lib/ocd_tire_models_cpp/include/ocd_tire_models_cpp/mf_52.hpp
#pragma once

#include <cmath>
#include <string>

namespace vehicle::tire {

// Full OCD parameter list; missing values remain non-finite and are rejected.
// No target-tire defaults. Names and order match the pinned source.
struct Parameters {
    double PCX1 = NAN, PDX1 = NAN, PDX2 = NAN, PDX3 = NAN, PEX1 = NAN, PEX2 = NAN,
           PEX3 = NAN, PEX4 = NAN, PKX1 = NAN, PKX2 = NAN, PKX3 = NAN, PHX1 = NAN,
           PHX2 = NAN, PVX1 = NAN, PVX2 = NAN, RBX1 = NAN, RBX2 = NAN, RBX3 = NAN,
           RCX1 = NAN, REX1 = NAN, REX2 = NAN, RHX1 = NAN, PTX1 = NAN, PTX2 = NAN, PTX3 = NAN;
    double PCY1 = NAN, PDY1 = NAN, PDY2 = NAN, PDY3 = NAN, PEY1 = NAN, PEY2 = NAN,
           PEY3 = NAN, PEY4 = NAN, PKY1 = NAN, PKY2 = NAN, PKY3 = NAN, PHY1 = NAN,
           PHY2 = NAN, PHY3 = NAN, PVY1 = NAN, PVY2 = NAN, PVY3 = NAN, PVY4 = NAN,
           RBY1 = NAN, RBY2 = NAN, RBY3 = NAN, RCY1 = NAN, REY1 = NAN, REY2 = NAN,
           RHY1 = NAN, RHY2 = NAN, RVY1 = NAN, RVY2 = NAN, RVY3 = NAN, RVY4 = NAN,
           RVY5 = NAN, RVY6 = NAN, PTY1 = NAN, PTY2 = NAN, PEY5 = NAN, PKY4 = NAN,
           PKY5 = NAN, PKY6 = NAN, PKY7 = NAN, PPY1 = NAN, PPY2 = NAN, PPY3 = NAN,
           PPY4 = NAN, PPY5 = NAN, RBY4 = NAN;
    double LFZO = NAN, LCX = NAN, LMUX = NAN, LEX = NAN, LKX = NAN, LHX = NAN,
           LVX = NAN, LGAX = NAN, LCY = NAN, LMUY = NAN, LEY = NAN, LKY = NAN,
           LKYG = NAN, LHY = NAN, LVY = NAN, LGAY = NAN, LTR = NAN, LRES = NAN,
           LGAZ = NAN, LXAL = NAN, LYKA = NAN, LVYKA = NAN, LS = NAN, LSGKP = NAN,
           LSGAL = NAN, LGYR = NAN, LMX = NAN, LVMX = NAN, LMY = NAN;
    double FNOMIN = NAN; // N
    // Unused: PDX3, PTX1-3, PHY3, PTY1-2, PPY1-5, LGAX, LGAY, LTR,
    // LRES, LGAZ, LS, LSGKP, LSGAL, LGYR, LMX, LVMX, LMY. Still validated.
};

struct TireModel {
    Parameters parameters;
    std::string provenance;                 // official_spec|measured|calibrated|estimated|assumed
    unsigned long long fileHashFnv1a64 = 0; // 64-bit byte identifier, not authentication
    std::string sourceFrame;                // original frame/side and explicit canonical conversion
    std::string sourceSchema;
};

struct Forces {
    double FxN = 0, FyN = 0;
};

bool isKnownProvenance(const std::string& provenance);
// Structural validation; throws std::invalid_argument. Evaluation also checks
// finite inputs/intermediates and every denominator before division.
void validate(const TireModel& model);

// DES-008: contact frame C, +X rolling heading, +Y left, +Z road normal.
// Forces on VEHICLE at contact reference P [N]; S0 evaluates, never applies.
// Fz [N] is positive normal-load magnitude, not another output force.
// Forward kinematics: kappa=(R_eff*omega-v_x)/v_x (dimensionless),
// alpha_public=atan2(-v_y,v_x) [rad]. gamma=atan2(a.n,a.e_y) [rad],
// axle a points nominally left; gamma>0 tilts wheel top toward -Y.
// Boundary converts alpha_MF=-alpha_public ONCE; outputs are not negated.
// Same canonical side for left/right; no implicit mirroring. Steer/body
// rotation, load sourcing and force application belong to future adapters.
Forces evaluate(const TireModel& model, double Fz, double kappa, double alpha_public, double gamma);

// Source-level functions for independent tests: alpha_MF, NOT public alpha.
double long_force_pure_slip(const TireModel& model, double Fz, double kappa);
double lat_force_pure_slip(const TireModel& model, double Fz, double alpha_MF, double gamma);
double long_force_combined_slip(const TireModel& model, double Fz, double kappa,
                                double alpha_MF, double Fx0, double gamma);
double lat_force_combined_slip(const TireModel& model, double Fz, double kappa,
                               double alpha_MF, double Fy0, double gamma);

} // namespace vehicle::tire
