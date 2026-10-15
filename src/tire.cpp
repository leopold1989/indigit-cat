// Copyright 2026 Simon Sagmeister
// SPDX-License-Identifier: Apache-2.0
// faithful port of OCD 94f8fb187fb0ed22bba1d809bd74f66d1ff75af4
// Source: lib/ocd_tire_models_cpp/src/mf_52.cpp:18-112.
// Faithful steady-state port, not a specification re-derivation. Added only
// explicit domain/finite guards and DES-008 public/contact-frame boundary.
#include "vehicle/tire.hpp"

#include <stdexcept>

namespace vehicle::tire {
static_assert(sizeof(unsigned long long) == 8, "tire: file hash requires 64-bit storage");
namespace {
double finite(double value) {
    if (!std::isfinite(value))
        throw std::invalid_argument("tire: non-finite input, coefficient or intermediate");
    return value;
}

double denominator(double value) {
    finite(value);
    if (value == 0)
        throw std::invalid_argument("tire: zero denominator");
    return value;
}

double loadDeviation(const TireModel& model, double Fz) {
    validate(model);
    finite(Fz);
    if (!(Fz > 0))
        throw std::invalid_argument("tire: Fz must be positive");
    const double F0 = denominator(model.parameters.LFZO * model.parameters.FNOMIN);
    return finite(finite(Fz - F0) / F0);
}

// Same operation order as OCD; guard arguments before atan can hide Inf.
double phase(double B, double C, double E, double u) {
    const double Bu = finite(B * u);
    return finite(C * std::atan(finite(Bu - finite(E * finite(Bu - std::atan(Bu))))));
}
} // namespace

bool isKnownProvenance(const std::string& p) {
    return p == "official_spec" || p == "measured" || p == "calibrated" || p == "estimated" ||
           p == "assumed";
}

void validate(const TireModel& model) {
    const auto& p = model.parameters;
    for (double v : {p.PCX1, p.PDX1, p.PDX2, p.PDX3, p.PEX1, p.PEX2, p.PEX3, p.PEX4,
                     p.PKX1, p.PKX2, p.PKX3, p.PHX1, p.PHX2, p.PVX1, p.PVX2, p.RBX1,
                     p.RBX2, p.RBX3, p.RCX1, p.REX1, p.REX2, p.RHX1, p.PTX1, p.PTX2, p.PTX3,
                     p.PCY1, p.PDY1, p.PDY2, p.PDY3, p.PEY1, p.PEY2, p.PEY3, p.PEY4,
                     p.PKY1, p.PKY2, p.PKY3, p.PHY1, p.PHY2, p.PHY3, p.PVY1, p.PVY2,
                     p.PVY3, p.PVY4, p.RBY1, p.RBY2, p.RBY3, p.RCY1, p.REY1, p.REY2,
                     p.RHY1, p.RHY2, p.RVY1, p.RVY2, p.RVY3, p.RVY4, p.RVY5, p.RVY6,
                     p.PTY1, p.PTY2, p.PEY5, p.PKY4, p.PKY5, p.PKY6, p.PKY7,
                     p.PPY1, p.PPY2, p.PPY3, p.PPY4, p.PPY5, p.RBY4,
                     p.LFZO, p.LCX, p.LMUX, p.LEX, p.LKX, p.LHX, p.LVX, p.LGAX,
                     p.LCY, p.LMUY, p.LEY, p.LKY, p.LKYG, p.LHY, p.LVY, p.LGAY,
                     p.LTR, p.LRES, p.LGAZ, p.LXAL, p.LYKA, p.LVYKA, p.LS,
                     p.LSGKP, p.LSGAL, p.LGYR, p.LMX, p.LVMX, p.LMY, p.FNOMIN})
        finite(v);
    if (!(p.FNOMIN > 0))
        throw std::invalid_argument("tire: FNOMIN must be positive");
    denominator(p.LFZO * p.FNOMIN);
    if (!isKnownProvenance(model.provenance))
        throw std::invalid_argument("tire: provenance must be official_spec|measured|calibrated|estimated|assumed");
}

double long_force_pure_slip(const TireModel& model, double Fz, double kappa) {
    finite(kappa);
    const auto& p = model.parameters;
    const double dfz = loadDeviation(model, Fz);
    const double S_H_x = finite((p.PHX1 + p.PHX2 * dfz) * p.LHX);
    const double S_V_x = finite(Fz * (p.PVX1 + p.PVX2 * dfz) * p.LVX * p.LMUX);
    const double kappa_x = finite(kappa + S_H_x);
    const double C_x = finite(p.PCX1 * p.LCX);
    const double mu_x = finite((p.PDX1 + p.PDX2 * dfz) * p.LMUX);
    const double D_x = finite(mu_x * Fz);
    const double E_x = finite((p.PEX1 + p.PEX2 * dfz + p.PEX3 * finite(std::pow(dfz, 2))) *
                              (1.0 - p.PEX4 * std::copysign(1.0, kappa_x)) * p.LEX);
    const double K_x = finite(Fz * (p.PKX1 + p.PKX2 * dfz) *
                              finite(std::exp(finite(p.PKX3 * dfz))) * p.LKX);
    const double B_x = finite(K_x / denominator(C_x * D_x));
    return finite(D_x * std::sin(phase(B_x, C_x, E_x, kappa_x)) + S_V_x);
}

double lat_force_pure_slip(const TireModel& model, double Fz, double alpha_MF, double gamma) {
    finite(alpha_MF);
    const double gamma_s = std::sin(finite(gamma));
    const auto& p = model.parameters;
    const double dfz = loadDeviation(model, Fz);
    const double F_z_o_a = denominator(p.LFZO * p.FNOMIN);
    const double K_y_g_o = finite(Fz * (p.PKY6 + p.PKY7 * dfz) * p.LKYG);
    const double S_V_y_g = finite(Fz * (p.PVY3 + p.PVY4 * dfz) * gamma_s * p.LKYG * p.LMUY);
    const double S_V_y = finite(Fz * (p.PVY1 + p.PVY2 * dfz) * p.LVY * p.LMUY + S_V_y_g);
    const double K_y = denominator(
        p.PKY1 * F_z_o_a * (1.0 - p.PKY3 * std::abs(gamma_s)) *
        std::sin(finite(p.PKY4 * std::atan(finite(Fz / denominator(
                                                           (p.PKY2 + p.PKY5 * std::pow(gamma_s, 2)) * F_z_o_a))))) *
        p.LKY);
    const double S_H_y = finite((p.PHY1 + p.PHY2 * dfz) * p.LHY +
                                finite(K_y_g_o * gamma_s - S_V_y_g) / K_y);
    const double C_y = finite(p.PCY1 * p.LCY);
    const double mu_y = finite(((p.PDY1 + p.PDY2 * dfz) *
                                (1.0 - p.PDY3 * std::pow(gamma_s, 2))) *
                               p.LMUY);
    const double D_y = finite(mu_y * Fz);
    const double B_y = finite(K_y / denominator(C_y * D_y));
    const double alpha_y = finite(alpha_MF + S_H_y);
    const double E_y = finite((p.PEY1 + p.PEY2 * dfz) *
                              (1.0 + p.PEY5 * std::pow(gamma_s, 2) -
                               (p.PEY3 + p.PEY4 * gamma_s) * std::copysign(1.0, alpha_y)) *
                              p.LEY);
    return finite(D_y * std::sin(phase(B_y, C_y, E_y, alpha_y)) + S_V_y);
}

double long_force_combined_slip(const TireModel& model, double Fz, double kappa,
                                double alpha_MF, double Fx0, double gamma) {
    finite(kappa);
    finite(alpha_MF);
    finite(Fx0);
    const double gamma_s = std::sin(finite(gamma));
    const auto& p = model.parameters;
    const double dfz = loadDeviation(model, Fz);
    const double S_H_x_a = p.RHX1;
    const double E_x_a = finite(p.REX1 + p.REX2 * dfz);
    const double C_x_a = p.RCX1;
    const double B_x_a = finite((p.RBX1 + p.RBX3 * std::pow(gamma_s, 2)) *
                                std::cos(std::atan(finite(p.RBX2 * kappa))) * p.LXAL);
    const double alpha_S = finite(alpha_MF + S_H_x_a);
    const double G_x_a_o = denominator(std::cos(phase(B_x_a, C_x_a, E_x_a, S_H_x_a)));
    const double G_x_a = finite(std::cos(phase(B_x_a, C_x_a, E_x_a, alpha_S)) / G_x_a_o);
    return finite(G_x_a * Fx0);
}

double lat_force_combined_slip(const TireModel& model, double Fz, double kappa,
                               double alpha_MF, double Fy0, double gamma) {
    finite(kappa);
    finite(alpha_MF);
    finite(Fy0);
    const double gamma_s = std::sin(finite(gamma));
    const auto& p = model.parameters;
    const double dfz = loadDeviation(model, Fz);
    // Source asymmetry is intentional: pure multiplies, combined divides.
    const double mu_y = finite((finite(p.PDY1 + p.PDY2 * dfz) /
                                denominator(1.0 + p.PDY3 * std::pow(gamma_s, 2))) *
                               p.LMUY);
    const double D_V_y_k = finite(mu_y * Fz * (p.RVY1 + p.RVY2 * dfz + p.RVY3 * gamma_s) *
                                  std::cos(std::atan(finite(p.RVY4 * alpha_MF))));
    const double S_V_y_k = finite(D_V_y_k * std::sin(finite(p.RVY5 * std::atan(finite(p.RVY6 * kappa)))) * p.LVYKA);
    const double S_H_y_k = finite(p.RHY1 + p.RHY2 * dfz);
    const double E_y_k = finite(p.REY1 + p.REY2 * dfz);
    const double C_y_k = p.RCY1;
    const double B_y_k = finite((p.RBY1 + p.RBY4 * std::pow(gamma_s, 2)) *
                                std::cos(std::atan(finite(p.RBY2 * finite(alpha_MF - p.RBY3)))) * p.LYKA);
    const double kappa_S = finite(kappa + S_H_y_k);
    const double G_y_k_o = denominator(std::cos(phase(B_y_k, C_y_k, E_y_k, S_H_y_k)));
    const double G_y_k = finite(std::cos(phase(B_y_k, C_y_k, E_y_k, kappa_S)) / G_y_k_o);
    return finite(G_y_k * Fy0 + S_V_y_k);
}

Forces evaluate(const TireModel& model, double Fz, double kappa, double alpha_public, double gamma) {
    // All public inputs checked before any force-law division.
    finite(Fz);
    finite(kappa);
    finite(alpha_public);
    finite(gamma);
    const double alpha_MF = -alpha_public;
    const double Fx0 = long_force_pure_slip(model, Fz, kappa);
    const double Fy0 = lat_force_pure_slip(model, Fz, alpha_MF, gamma);
    return {long_force_combined_slip(model, Fz, kappa, alpha_MF, Fx0, gamma),
            lat_force_combined_slip(model, Fz, kappa, alpha_MF, Fy0, gamma)};
}
} // namespace vehicle::tire
