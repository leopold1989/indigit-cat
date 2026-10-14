#include "vehicle/tire.hpp"

#include <cmath>
#include <string>
#include <stdexcept>
#include <iostream>
#include <sstream>

namespace {
using namespace vehicle::tire;

// Local helpers permit standalone verification without Qt/manifest builds.
void require(bool value, const std::string& message) {
    if (!value)
        throw std::runtime_error(message);
}

void near(double value, double expected, double tolerance = 1e-10, double scale = 1) {
    const double magnitude = std::abs(expected);
    const double divisor = magnitude > scale ? magnitude : scale;
    std::ostringstream message;
    message.precision(17);
    message << "normalized mismatch: " << value << " vs " << expected;
    require(std::isfinite(value) && std::abs(value - expected) / divisor <= tolerance,
            message.str());
}

template <class Error, class Function>
std::string rejects(Function function) {
    try {
        function();
    } catch (const Error& e) {
        return e.what();
    }
    throw std::runtime_error("expected explicit exception");
}

TireModel synthetic() {
    // Explicit OCD default values, assumed synthetic data, NOT a target tire.
    Parameters p{
        1.6, 1.5, -0.04, 0.1, 0.7, -0.17, 0.023, -0.14, 30.7, 0.27, 0.13,
        0, 0, 0, 0, 17.4, 12.9, 0, 1.1, 0, 0, 0.001, 0.75, 0.007, -0.013,
        1.5, 1.2, -0.09, 0.1, 0.1, -1.2, 0.05, -8.1, -75.5, 4.65, -0.6,
        0.003, -0.0006, 0.004, 0.04, -0.02, -0.97, -0.41,
        20.6, -23.5, 0.001, 1, 0, 0, -0.02, 0, 0.16, 0.03, 27.5, -29.7,
        0.03, 0, 3.8, 4.7, 0, 2, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        1, 1, 0.97, 1, 1, 1, 1, 1, 1, 0.97, 1, 1, 1, 1, 1, 1,
        1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1,
        3000};
    return {p, "assumed", 0, "DES-008 contact frame; synthetic canonical side",
            "OCD MF5.2 94f8fb187fb0ed22bba1d809bd74f66d1ff75af4 defaults"};
}

void analytic() {
    auto m = synthetic();
    auto& p = m.parameters;
    p.PHX1 = p.PHX2 = p.PHY1 = p.PHY2 = p.PHY3 = 0;
    p.PVX1 = p.PVX2 = p.PVY1 = p.PVY2 = p.PVY3 = p.PVY4 = 0;
    p.RHX1 = p.RHY1 = p.RHY2 = p.RVY1 = p.RVY2 = p.RVY3 = 0;
    p.PKY6 = p.PKY7 = 0;
    p.LFZO = 0.81;
    p.PKY4 = 1.7;
    p.PKY5 = 0.23;
    p.LKY = 0.92;
    constexpr double Fz = 4200, alpha_public = 1e-8, scale = 1; // N, declared before comparison
    for (double gamma : {0.0, 0.13}) {
        const double s = std::sin(gamma), F0 = p.LFZO * p.FNOMIN;
        const double Ky = p.PKY1 * F0 * (1 - p.PKY3 * std::abs(s)) *
                          std::sin(p.PKY4 * std::atan(Fz / ((p.PKY2 + p.PKY5 * s * s) * F0))) * p.LKY;
        const double alpha_MF = -alpha_public;
        const double Fy_raw = lat_force_pure_slip(m, Fz, alpha_MF, gamma);
        const double Fy = evaluate(m, Fz, 0, alpha_public, gamma).FyN;
        near(Fy_raw, Ky * alpha_MF, 1e-10, scale);
        near(Fy, -Ky * alpha_public, 1e-10, scale);
        require(Ky < 0 && Fy > 0, "positive public alpha must produce contact +Y");
        near(evaluate(m, Fz, 0, -alpha_public, gamma).FyN, -Fy, 1e-10, scale);
    }
    near(evaluate(m, Fz, 0, 0, 0).FxN, 0, 1e-10, scale);
    near(evaluate(m, Fz, 0, 0, 0).FyN, 0, 1e-10, scale);
}

void invalidInputs() {
    const auto m = synthetic();
    const double nan = NAN;
    const double inf = INFINITY;
    for (double Fz : {0.0, -1.0, nan, inf})
        rejects<std::invalid_argument>([&] { evaluate(m, Fz, 0, 0, 0); });
    for (double bad : {nan, inf}) {
        rejects<std::invalid_argument>([&] { evaluate(m, 3000, bad, 0, 0); });
        rejects<std::invalid_argument>([&] { evaluate(m, 3000, 0, bad, 0); });
        rejects<std::invalid_argument>([&] { evaluate(m, 3000, 0, 0, bad); });
        rejects<std::invalid_argument>([&] { long_force_pure_slip(m, 3000, bad); });
        rejects<std::invalid_argument>([&] { lat_force_pure_slip(m, 3000, bad, 0); });
        rejects<std::invalid_argument>([&] { long_force_combined_slip(m, 3000, 0, 0, bad, 0); });
        rejects<std::invalid_argument>([&] { lat_force_combined_slip(m, 3000, 0, 0, bad, 0); });
    }
    for (const std::string name : {"", "unknown", "Assumed"}) {
        auto bad = m;
        bad.provenance = name;
        rejects<std::invalid_argument>([&] { validate(bad); });
    }
    rejects<std::invalid_argument>([] { validate(TireModel{}); }); // missing is not zero/default
    for (auto member : {&Parameters::FNOMIN, &Parameters::LFZO, &Parameters::PCX1,
                        &Parameters::PDX1, &Parameters::PCY1, &Parameters::PDY1,
                        &Parameters::PKY1, &Parameters::PKY2}) {
        auto bad = m;
        bad.parameters.*member = 0;
        rejects<std::invalid_argument>([&] { evaluate(bad, 3000, 0, 0, 0); });
    }
    auto bad = m;
    bad.parameters.FNOMIN = -1;
    rejects<std::invalid_argument>([&] { validate(bad); });
    bad = m;
    bad.parameters.PDX3 = nan; // unused coefficients still must be finite
    rejects<std::invalid_argument>([&] { validate(bad); });
    bad = m;
    constexpr double gamma = 0.7;
    const double s2 = std::pow(std::sin(gamma), 2);
    bad.parameters.PKY5 = 1;
    bad.parameters.PKY2 = -s2;
    rejects<std::invalid_argument>([&] { evaluate(bad, 3000, 0, 0, gamma); });
    bad = m;
    bad.parameters.PDY3 = -1; // sin(pi/2) == 1: combined mu denominator exactly zero
    rejects<std::invalid_argument>([&] { evaluate(bad, 3000, 0, 0, std::acos(-1.0) / 2); });
    bad.parameters.PDY3 = 1; // pure Cy*Dy exactly zero
    rejects<std::invalid_argument>([&] { evaluate(bad, 3000, 0, 0, std::acos(-1.0) / 2); });
    const double max = std::nextafter(inf, 0.0);
    for (auto member : {&Parameters::LFZO, &Parameters::PKX3, &Parameters::PHX1,
                        &Parameters::PVY1, &Parameters::RHX1, &Parameters::RHY1}) {
        bad = m;
        bad.parameters.*member = max;
        rejects<std::invalid_argument>([&] { evaluate(bad, 6000, 0.1, 0.1, 0); });
    }
    bad = m;
    bad.parameters.PKX1 = max;
    rejects<std::invalid_argument>([&] { evaluate(bad, 3000, 0, 0, 0); });
    rejects<std::invalid_argument>([&] { evaluate(m, max, 0, 0, 0); });
}

void provenance() {
    for (const std::string name : {"official_spec", "measured", "calibrated", "estimated", "assumed"}) {
        auto m = synthetic();
        m.provenance = name; // literal recognition only; no claim about synthetic data source
        m.fileHashFnv1a64 = 123;
        validate(m);
        const TireModel copy = m;
        require(isKnownProvenance(copy.provenance) && copy.provenance == name, "provenance round-trip");
        require(copy.fileHashFnv1a64 == 123 && copy.sourceFrame == m.sourceFrame &&
                    copy.sourceSchema == m.sourceSchema,
                "source identity round-trip");
        const auto out = evaluate(copy, 3000, 0.02, 0.03, 0);
        require(std::isfinite(out.FxN) && std::isfinite(out.FyN), "finite evaluation");
        require(m.provenance == name, "evaluation must not mutate provenance");
    }
}
} // namespace

int main(int argc, char** argv) {
    try {
        if (argc == 1) {
            analytic();
            invalidInputs();
            provenance();
            std::cout << "analytic, invalid_inputs, provenance passed (UNVALIDATED tire)\n";
            return 0;
        }
        require(argc == 2, "expected zero arguments or one case name");
        const std::string name = argv[1];
        if (name == "analytic")
            analytic();
        else if (name == "invalid_inputs")
            invalidInputs();
        else if (name == "provenance")
            provenance();
        else
            throw std::invalid_argument("unknown case " + name);
        std::cout << name << " passed (UNVALIDATED tire)\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
